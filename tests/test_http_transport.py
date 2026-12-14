"""Exercise the wire contract independently of the iPhone services."""

import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from mirros.adapter import check_backend_contract, orientation_connection
from mirros.http_transport import MAX_BODY, MAX_HEADERS


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def submit(self, data, refusal=None):
        self.server = SimpleNamespace(_refuse_request=Mock(return_value=refusal), _hid_queue=asyncio.Queue(),
                                      _handle_key=AsyncMock(return_value=(200, b'ok')))
        self.reader = asyncio.StreamReader()
        self.reader.feed_data(data)
        self.reader.feed_eof()
        writer = SimpleNamespace(write=Mock(), drain=AsyncMock(), close=Mock(), wait_closed=AsyncMock())
        fallback = AsyncMock()
        await orientation_connection(self.server, self.reader, writer, fallback)
        fallback.assert_not_awaited()
        writer.close.assert_called_once()
        writer.write.assert_called_once()
        return writer.write.call_args.args[0]

    async def test_hid_uses_local_reader_up_to_limit(self):
        body = b'x' * MAX_BODY
        response = await self.submit(b'POST /key HTTP/1.1\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
        self.assertIn(b'200 OK', response)
        self.server._handle_key.assert_awaited_once_with(body)
        self.assertTrue(self.server._hid_queue.empty())

    async def test_ambiguous_incomplete_or_oversized_posts_never_queue_input(self):
        cases = (
            (b'Content-Length: 2\r\ncontent-length: 0\r\n\r\n{}', b'400'),
            (b'Content-Length: -1\r\n\r\n', b'400'),
            (b'Content-Length: 3\r\n\r\n{}', b'400'),
            (b'Transfer-Encoding: chunked\r\n\r\n', b'400'),
            (b'X-Test: ' + b'x' * MAX_HEADERS + b'\r\n\r\n', b'400'),
            (b'Host: localhost\r\n', b'400'),
            (b'Content-Length: %d\r\n\r\n' % (MAX_BODY + 1), b'413'),
        )
        for wire, code in cases:
            with self.subTest(prefix=wire[:40]):
                response = await self.submit(b'POST /touch HTTP/1.1\r\n' + wire)
                self.assertTrue(response.startswith(b'HTTP/1.1 ' + code))
                self.assertTrue(self.server._hid_queue.empty())

    async def test_control_upgrade_preserves_websocket_headers_and_releases_owner(self):
        with patch('mirros.adapter.release_input', new_callable=AsyncMock) as release:
            response = await self.submit(
                b'GET /control HTTP/1.1\r\nHost: localhost\r\n'
                b'Connection: Upgrade\r\nUpgrade: websocket\r\n'
                b'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n'
                b'Sec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: mirros-control-v1\r\n\r\n'
            )
        self.assertTrue(response.startswith(b'HTTP/1.1 101 '))
        self.assertIn(b'sec-websocket-protocol: mirros-control-v1', response.lower())
        release.assert_awaited_once_with(self.server)
        self.assertIsNone(self.server._mirros_control_owner)

    async def test_policy_applies_before_post_body_and_websocket_upgrade(self):
        denial = b'HTTP/1.1 401 Unauthorized\r\nConnection: close\r\n\r\n'
        for method in (b'POST /key', b'GET /control'):
            with self.subTest(method=method), patch('mirros.control.serve_control') as upgrade:
                response = await self.submit(method + b' HTTP/1.1\r\nContent-Length: 2\r\n\r\n{}', denial)
                self.assertEqual(response, denial)
                self.assertEqual(await self.reader.read(), b'{}')
                self.assertTrue(self.server._hid_queue.empty())
                upgrade.assert_not_called()


class ViewerContractTests(unittest.TestCase):
    def test_upstream_javascript_template_is_optional(self):
        from pymobiledevice3.remote.core_device import screen_stream
        module = SimpleNamespace(ScreenStreamServer=screen_stream.ScreenStreamServer,
                                 read_pasteboard=screen_stream.read_pasteboard)
        check_backend_contract(module)
