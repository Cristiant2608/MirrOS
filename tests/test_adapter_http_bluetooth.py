"""Integration tests for /bluetooth/* routes and token gating in adapter_http."""

import asyncio
import json
import unittest
from types import SimpleNamespace

from mirros.adapter_http import orientation_connection
from mirros.bluetooth_hid import BluetoothHidController, BluetoothHidSession
from mirros.security import BootstrapTokenGate


class _FakeWriter:
    def __init__(self):
        self.buf = bytearray()
        self.closed = False

    def write(self, data: bytes):
        self.buf.extend(data)

    async def drain(self):
        return None

    def close(self):
        self.closed = True

    def parse(self):
        head, _, body = bytes(self.buf).partition(b'\r\n\r\n')
        status_line = head.split(b'\r\n', 1)[0].decode('latin-1')
        code = int(status_line.split(' ', 2)[1])
        return code, json.loads(body.decode('utf-8')) if body else None


class _FakeReader:
    def __init__(self, raw: bytes):
        self._data = raw
        self._pos = 0

    async def readline(self) -> bytes:
        if self._pos >= len(self._data):
            return b''
        nl = self._data.find(b'\n', self._pos)
        if nl == -1:
            chunk = self._data[self._pos:]
            self._pos = len(self._data)
            return chunk
        chunk = self._data[self._pos:nl + 1]
        self._pos = nl + 1
        return chunk

    async def readexactly(self, n: int) -> bytes:
        if self._pos + n > len(self._data):
            raise asyncio.IncompleteReadError(self._data[self._pos:], n)
        chunk = self._data[self._pos:self._pos + n]
        self._pos += n
        return chunk


def _make_server(token_gate=None):
    ctrl = BluetoothHidController(
        backend_info={
            'available': True,
            'backend': 'bluez',
            'adapterPresent': True,
            'assistiveTouchRequired': True,
            'reason': None,
        }
    )
    session = BluetoothHidSession(controller=ctrl, transport=None, platform='linux')
    return SimpleNamespace(
        _refuse_request=lambda _headers: None,
        _mirros_token_gate=token_gate,
        _mirros_bt_session=session,
    )


async def _send(server, method: str, path: str, payload=None, cookie: str | None = None):
    body = json.dumps(payload).encode('utf-8') if payload is not None else b''
    headers = [f'{method} {path} HTTP/1.1', 'Host: 127.0.0.1']
    if cookie:
        headers.append(f'Cookie: {cookie}')
    if body:
        headers.append('Content-Type: application/json')
        headers.append(f'Content-Length: {len(body)}')
    raw = ('\r\n'.join(headers) + '\r\n\r\n').encode('latin-1') + body
    reader = _FakeReader(raw)
    writer = _FakeWriter()

    async def _orig(*_a):
        raise AssertionError('unexpected upstream passthrough')

    await orientation_connection(server, reader, writer, _orig)
    return writer.parse()


class AdapterHttpBluetoothRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_bluetooth_lifecycle_endpoints(self):
        server = _make_server()

        code, snap = await _send(server, 'GET', '/bluetooth/status')
        self.assertEqual(code, 200)
        self.assertEqual(snap['mode'], 'coredevice')
        self.assertFalse(snap['connected'])

        code, err = await _send(server, 'POST', '/bluetooth/connect', {'deviceName': '   '})
        self.assertEqual(code, 400)
        self.assertEqual(err['status'], 'error')

        code, connected = await _send(server, 'POST', '/bluetooth/connect', {'deviceName': 'Test iPhone'})
        self.assertEqual(code, 200)
        self.assertEqual(connected['mode'], 'bluetooth')
        self.assertTrue(connected['connected'])

        code, cal = await _send(server, 'POST', '/bluetooth/calibrate', {'calibrated': True})
        self.assertEqual(code, 200)
        self.assertTrue(cal['assistiveTouchCalibrated'])

        code, mouse = await _send(server, 'POST', '/bluetooth/mouse', {'buttons': 1, 'dx': 10, 'dy': -10})
        self.assertEqual(code, 200)
        self.assertEqual(mouse['bytes'], 4)

        code, kbd = await _send(server, 'POST', '/bluetooth/keyboard', {'modifiers': 2, 'usages': [4]})
        self.assertEqual(code, 200)
        self.assertEqual(kbd['bytes'], 8)

        code, after = await _send(server, 'POST', '/bluetooth/disconnect', {'forget': False})
        self.assertEqual(code, 200)
        self.assertFalse(after['connected'])
        self.assertEqual(after['mode'], 'coredevice')

    async def test_bluetooth_route_requires_session_cookie_when_auth_enabled(self):
        gate = BootstrapTokenGate(bootstrap_token='secret-boot')
        server = _make_server(token_gate=gate)

        code, err = await _send(server, 'GET', '/bluetooth/status')
        self.assertEqual(code, 403)
        self.assertEqual(err['status'], 'error')

    async def test_resolve_web_asset_allows_safe_chunks_and_blocks_traversal(self):
        from mirros.adapter_http import _resolve_web_asset

        self.assertEqual(
            _resolve_web_asset(b'/assets/AppsModal-ABC123.js'),
            ('web/assets/AppsModal-ABC123.js', b'application/javascript; charset=utf-8'),
        )
        self.assertEqual(
            _resolve_web_asset(b'/assets/chunk.css'),
            ('web/assets/chunk.css', b'text/css; charset=utf-8'),
        )
        self.assertIsNone(_resolve_web_asset(b'/assets/../secret.js'))
        self.assertIsNone(_resolve_web_asset(b'/assets/sub/file.js'))
        self.assertIsNone(_resolve_web_asset(b'/assets/file.html'))


if __name__ == '__main__':
    unittest.main()
