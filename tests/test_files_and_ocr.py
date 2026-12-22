"""Unit tests for Wave 5B Safe AFC File Transfer and Optional Screen OCR."""

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros import files as mirros_files
from mirros import ocr as mirros_ocr
from mirros.adapter_http import orientation_connection
from mirros.security import BootstrapTokenGate


class _FakeWriter:
    def __init__(self):
        self.buffer = bytearray()
        self.closed = False

    def write(self, data: bytes):
        self.buffer.extend(data)

    async def drain(self):
        pass

    def close(self):
        self.closed = True


def _make_reader(raw: bytes) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(raw)
    reader.feed_eof()
    return reader


def _parse_http_response(raw: bytes):
    head, _, body = raw.partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    status_code = int(lines[0].split(' ', 2)[1])
    headers = {}
    for line in lines[1:]:
        name, _, val = line.partition(':')
        headers[name.strip().lower()] = val.strip()
    return status_code, headers, body


def _make_server(token_gate=None):
    return SimpleNamespace(
        _refuse_request=lambda headers: None,
        _mirros_token_gate=token_gate,
        _mirros_media_paused=False,
        _rsd=SimpleNamespace(),
    )


class _FakeAfcNotFound(Exception):
    pass


_FakeAfcNotFound.__name__ = 'AfcFileNotFoundError'


class _FakeAfcService:
    """In-memory mock of pymobiledevice3.services.afc.AfcService."""

    def __init__(self, entries=None, contents=None):
        self.entries = entries or {}
        self.contents = contents or {}
        self.created_dirs = []
        self.written = {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def listdir(self, path: str):
        if path not in self.entries:
            raise _FakeAfcNotFound(f'Missing dir: {path}')
        return list(self.entries[path])

    async def stat(self, path: str):
        if path in self.entries:
            return {'st_ifmt': 'S_IFDIR', 'st_size': 0}
        if path in self.contents:
            val = self.contents[path]
            size = val if isinstance(val, int) else len(val)
            return {'st_ifmt': 'S_IFREG', 'st_size': size}
        raise _FakeAfcNotFound(f'Missing path: {path}')

    async def get_file_contents(self, path: str) -> bytes:
        if path not in self.contents:
            raise _FakeAfcNotFound(f'Missing file: {path}')
        val = self.contents[path]
        return b'x' * val if isinstance(val, int) else val

    async def makedirs(self, path: str):
        self.created_dirs.append(path)
        self.entries.setdefault(path, [])

    async def set_file_contents(self, path: str, data: bytes):
        self.written[path] = data
        self.contents[path] = data


class PathAndFilenameSanitizationTests(unittest.TestCase):
    def test_sanitize_afc_path_normalizes_valid_paths(self):
        self.assertEqual(mirros_files.sanitize_afc_path(''), '/')
        self.assertEqual(mirros_files.sanitize_afc_path('/'), '/')
        self.assertEqual(mirros_files.sanitize_afc_path('Downloads'), '/Downloads')
        self.assertEqual(mirros_files.sanitize_afc_path('//Downloads/'), '/Downloads')
        self.assertEqual(mirros_files.sanitize_afc_path('/Downloads//sub/./photo.jpg'), '/Downloads/sub/photo.jpg')

    def test_sanitize_afc_path_rejects_traversal_and_invalid_chars(self):
        for bad in (
            '..',
            '../etc',
            '/Downloads/../DCIM',
            '/Downloads/sub/../../secret',
            '/Downloads/file\x00.txt',
            '/Downloads/file\r\n.txt',
            '\\Downloads\\foo',
            None,
            123,
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mirros_files.sanitize_afc_path(bad)

    def test_sanitize_filename_strips_separators_and_caps_length(self):
        self.assertEqual(mirros_files.sanitize_filename('report.pdf'), 'report.pdf')
        self.assertEqual(mirros_files.sanitize_filename('folder/sub/photo.png'), 'photo.png')
        self.assertEqual(mirros_files.sanitize_filename('C:\\Users\\demo\\notes.txt'), 'notes.txt')

        long_name = 'a' * 220 + '.png'
        sanitized = mirros_files.sanitize_filename(long_name)
        self.assertEqual(len(sanitized), 180)
        self.assertTrue(sanitized.endswith('.png'))

        long_no_ext = 'b' * 220
        self.assertEqual(len(mirros_files.sanitize_filename(long_no_ext)), 180)

    def test_sanitize_filename_rejects_invalid_names(self):
        for bad in ('', '   ', '.', '..', '/', 'foo/..', 'foo/.', 'a\x00b.txt', 'a\nb.txt', None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mirros_files.sanitize_filename(bad)


class AfcOperationsTests(unittest.TestCase):
    def test_list_afc_dir_sorts_dirs_first_and_caps_at_250(self):
        many_files = [f'file_{i:03d}.txt' for i in range(260)]
        afc = _FakeAfcService(
            entries={
                '/Downloads': ['zebra.txt', 'AlphaDir', 'beta.png', 'betaDir'] + many_files,
                '/Downloads/AlphaDir': [],
                '/Downloads/betaDir': [],
            },
            contents={
                '/Downloads/zebra.txt': b'hello',
                '/Downloads/beta.png': b'12345678',
                **{f'/Downloads/{name}': b'x' for name in many_files},
            },
        )
        server = _make_server()

        with patch('pymobiledevice3.services.afc.AfcService', return_value=afc):
            result = asyncio.run(mirros_files.list_afc_dir(server, '/Downloads'))

        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['path'], '/Downloads')
        self.assertEqual(len(result['entries']), 250)
        self.assertEqual(result['entries'][0], {'name': 'AlphaDir', 'path': '/Downloads/AlphaDir', 'isDir': True, 'size': 0})
        self.assertEqual(result['entries'][1], {'name': 'betaDir', 'path': '/Downloads/betaDir', 'isDir': True, 'size': 0})
        self.assertEqual(result['entries'][2], {'name': 'beta.png', 'path': '/Downloads/beta.png', 'isDir': False, 'size': 8})

    def test_read_afc_file_success_and_limits(self):
        afc = _FakeAfcService(
            entries={'/Downloads': ['hello.txt', 'huge.bin', 'sub'], '/Downloads/sub': []},
            contents={
                '/Downloads/hello.txt': b'hello world',
                '/Downloads/huge.bin': mirros_files.MAX_TRANSFER_BYTES + 1,
            },
        )
        server = _make_server()

        with patch('pymobiledevice3.services.afc.AfcService', return_value=afc):
            name, data = asyncio.run(mirros_files.read_afc_file(server, '/Downloads/hello.txt'))
            self.assertEqual((name, data), ('hello.txt', b'hello world'))

            with self.assertRaises(mirros_files.FileTooLargeError):
                asyncio.run(mirros_files.read_afc_file(server, '/Downloads/huge.bin'))

            with self.assertRaises(IsADirectoryError):
                asyncio.run(mirros_files.read_afc_file(server, '/Downloads/sub'))

            with self.assertRaises(FileNotFoundError):
                asyncio.run(mirros_files.read_afc_file(server, '/Downloads/missing.txt'))

    def test_write_afc_file_creates_downloads_and_enforces_restrictions(self):
        afc = _FakeAfcService(entries={}, contents={})
        server = _make_server()

        with patch('pymobiledevice3.services.afc.AfcService', return_value=afc):
            result = asyncio.run(mirros_files.write_afc_file(server, '../nested/hello.txt', b'payload'))
            self.assertEqual(result, {'status': 'ok', 'path': '/Downloads/hello.txt', 'size': 7})
            self.assertEqual(afc.created_dirs, ['/Downloads'])
            self.assertEqual(afc.written['/Downloads/hello.txt'], b'payload')

            # Subpath under /Downloads is allowed
            sub_result = asyncio.run(
                mirros_files.write_afc_file(server, 'doc.pdf', b'pdf', directory='/Downloads/Docs')
            )
            self.assertEqual(sub_result, {'status': 'ok', 'path': '/Downloads/Docs/doc.pdf', 'size': 3})

            # Outside /Downloads is rejected
            for bad_dir in ('/', '/DCIM', '/DownloadsEvil', '/Downloads/../DCIM'):
                with self.subTest(bad_dir=bad_dir):
                    with self.assertRaises(ValueError):
                        asyncio.run(mirros_files.write_afc_file(server, 'a.txt', b'x', directory=bad_dir))

            # Exceeding MAX_TRANSFER_BYTES is rejected
            with self.assertRaises(mirros_files.FileTooLargeError):
                asyncio.run(
                    mirros_files.write_afc_file(server, 'big.bin', b'x' * (mirros_files.MAX_TRANSFER_BYTES + 1))
                )


class OcrTests(unittest.TestCase):
    def test_extract_text_missing_tesseract(self):
        with patch('mirros.ocr.shutil.which', return_value=None):
            result = asyncio.run(mirros_ocr.extract_text_from_image_bytes(b'\x89PNG\r\n\x1a\n'))
        self.assertEqual(
            result,
            {
                'status': 'error',
                'reason': 'tesseract_missing',
                'message': 'Install tesseract-ocr to enable Screen OCR.',
            },
        )

    def test_extract_text_success(self):
        calls = []

        class _FakeProc:
            returncode = 0

            async def communicate(self, input=None):
                self.received = input
                return b'  Hello MirrOS  \n', b''

        async def fake_exec(*args, **kwargs):
            calls.append(args)
            return _FakeProc()

        with patch('mirros.ocr.shutil.which', return_value='/usr/bin/tesseract'), \
             patch('mirros.ocr.asyncio.create_subprocess_exec', side_effect=fake_exec):
            result = asyncio.run(mirros_ocr.extract_text_from_image_bytes(b'PNGDATA', lang='eng+spa'))

        self.assertEqual(result, {'status': 'ok', 'text': 'Hello MirrOS'})
        self.assertEqual(calls, [('/usr/bin/tesseract', 'stdin', 'stdout', '-l', 'eng+spa')])

    def test_extract_text_falls_back_to_eng_when_spa_missing(self):
        calls = []

        class _FailSpaProc:
            returncode = 1

            async def communicate(self, input=None):
                return b'', b"Error opening data file /usr/share/tesseract-ocr/spa.traineddata\nFailed loading language 'spa'"

        class _OkEngProc:
            returncode = 0

            async def communicate(self, input=None):
                return b'Fallback English Text\n', b''

        async def fake_exec(*args, **kwargs):
            calls.append(args)
            return _FailSpaProc() if len(calls) == 1 else _OkEngProc()

        with patch('mirros.ocr.shutil.which', return_value='/usr/bin/tesseract'), \
             patch('mirros.ocr.asyncio.create_subprocess_exec', side_effect=fake_exec):
            result = asyncio.run(mirros_ocr.extract_text_from_image_bytes(b'PNGDATA', lang='eng+spa'))

        self.assertEqual(result, {'status': 'ok', 'text': 'Fallback English Text'})
        self.assertEqual(
            calls,
            [
                ('/usr/bin/tesseract', 'stdin', 'stdout', '-l', 'eng+spa'),
                ('/usr/bin/tesseract', 'stdin', 'stdout', '-l', 'eng'),
            ],
        )

    def test_capture_screen_ocr_uses_screen_capture_service_in_memory(self):
        captured_args = []

        class _FakeScreenCapture:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def capture_screenshot(self, display_unique_id=None, requested_format='png'):
                captured_args.append(requested_format)
                return {'image': b'\x89PNG\r\n\x1a\nfake', 'imageFormat': 'png'}

        server = _make_server()
        with patch('mirros.ocr.shutil.which', return_value='/usr/bin/tesseract'), \
             patch('pymobiledevice3.remote.core_device.screen_capture_service.ScreenCaptureService', _FakeScreenCapture), \
             patch('mirros.ocr.extract_text_from_image_bytes', new=AsyncMock(return_value={'status': 'ok', 'text': 'Screen text'})):
            result = asyncio.run(mirros_ocr.capture_screen_ocr(server))

        self.assertEqual(captured_args, ['png'])
        self.assertEqual(result, {'status': 'ok', 'text': 'Screen text'})


class HttpFilesAndOcrEndpointsTests(unittest.TestCase):
    def test_get_files_endpoint_success_400_and_503(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            with patch(
                'mirros.files.list_afc_dir',
                new=AsyncMock(return_value={'status': 'ok', 'path': '/Downloads', 'entries': []}),
            ):
                writer = _FakeWriter()
                req = b'GET /files?path=/Downloads HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body)['path'], '/Downloads')

            # Traversal -> 400
            writer = _FakeWriter()
            req = b'GET /files?path=/Downloads/../secret HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 400)

            # AFC failure -> 503
            with patch('mirros.files.list_afc_dir', new=AsyncMock(side_effect=RuntimeError('afc down'))):
                writer = _FakeWriter()
                req = b'GET /files?path=/Downloads HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, _ = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)

        asyncio.run(run())

    def test_get_files_download_endpoint_200_400_404_413(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            # 200 OK
            with patch('mirros.files.read_afc_file', new=AsyncMock(return_value=('note.txt', b'hello'))):
                writer = _FakeWriter()
                req = b'GET /files/download?path=/Downloads/note.txt HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, headers, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(headers['content-type'], 'application/octet-stream')
                self.assertEqual(headers['content-disposition'], 'attachment; filename="note.txt"')
                self.assertEqual(body, b'hello')

            # Missing path -> 400
            writer = _FakeWriter()
            req = b'GET /files/download HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 400)

            # Not found -> 404
            with patch('mirros.files.read_afc_file', new=AsyncMock(side_effect=FileNotFoundError('missing'))):
                writer = _FakeWriter()
                req = b'GET /files/download?path=/Downloads/nope.txt HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, _ = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 404)

            # Too large -> 413
            with patch('mirros.files.read_afc_file', new=AsyncMock(side_effect=mirros_files.FileTooLargeError('too big'))):
                writer = _FakeWriter()
                req = b'GET /files/download?path=/Downloads/huge.bin HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, _ = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 413)

        asyncio.run(run())

    def test_post_files_upload_supports_over_64kb_and_rejects_over_25mb_and_unauth(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            # 100 KB upload (larger than http_transport.MAX_BODY = 64 KB) succeeds
            payload = b'A' * (100 * 1024)
            mock_write = AsyncMock(return_value={'status': 'ok', 'path': '/Downloads/large.bin', 'size': len(payload)})
            with patch('mirros.files.write_afc_file', new=mock_write):
                writer = _FakeWriter()
                req = (
                    f'POST /files/upload?name=large.bin HTTP/1.1\r\n'
                    f'Host: 127.0.0.1:8080\r\n'
                    f'Content-Length: {len(payload)}\r\n\r\n'
                ).encode() + payload
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body)['size'], len(payload))
                mock_write.assert_awaited_once_with(server, 'large.bin', payload, directory='/Downloads')

            # > 25 MB rejected with 413 before reading body
            writer = _FakeWriter()
            too_big = mirros_files.MAX_TRANSFER_BYTES + 1
            req = (
                f'POST /files/upload?name=huge.bin HTTP/1.1\r\n'
                f'Host: 127.0.0.1:8080\r\n'
                f'Content-Length: {too_big}\r\n\r\n'
            ).encode()
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 413)

            # Missing name -> 400
            writer = _FakeWriter()
            req = b'POST /files/upload HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 3\r\n\r\nabc'
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 400)

            # Token gate blocks unauthorized upload with 403
            gated_server = _make_server(token_gate=BootstrapTokenGate(ttl_seconds=60.0))
            writer = _FakeWriter()
            req = b'POST /files/upload?name=a.txt HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 3\r\n\r\nabc'
            await orientation_connection(gated_server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 403)

        asyncio.run(run())

    def test_post_ocr_endpoint_200_and_503(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            with patch('mirros.ocr.capture_screen_ocr', new=AsyncMock(return_value={'status': 'ok', 'text': 'Hello'})):
                writer = _FakeWriter()
                req = b'POST /ocr HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 0\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body), {'status': 'ok', 'text': 'Hello'})

            with patch(
                'mirros.ocr.capture_screen_ocr',
                new=AsyncMock(return_value={'status': 'error', 'reason': 'tesseract_missing', 'message': 'Install tesseract-ocr to enable Screen OCR.'}),
            ):
                writer = _FakeWriter()
                req = b'POST /ocr HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 0\r\n\r\n'
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)['reason'], 'tesseract_missing')

        asyncio.run(run())


if __name__ == '__main__':
    unittest.main()
