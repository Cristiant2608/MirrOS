"""Unit tests for GET /lock-state, GET /apps/icon, IconService caching/reconnect, and push orientation fast-path."""

import asyncio
from collections import OrderedDict
import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from mirros.adapter_device import (
    ICON_CACHE_MAX_SIZE,
    close_icon_service,
    fetch_device_app_icon,
    read_orientation,
)
from mirros.adapter_http import orientation_connection
from mirros.device_monitors import start_device_monitors, stop_device_monitors


PNG_FIXTURE = b'\x89PNG\r\n\x1a\nfake-png-payload'


async def _send_http_request(server, raw_request: bytes):
    reader = asyncio.StreamReader()
    reader.feed_data(raw_request)
    reader.feed_eof()
    writer = SimpleNamespace(write=Mock(), drain=AsyncMock(), close=Mock())
    original = AsyncMock()
    await orientation_connection(server, reader, writer, original)
    original.assert_not_awaited()
    raw_response = b''.join(call.args[0] for call in writer.write.call_args_list)
    head, _, body = raw_response.partition(b'\r\n\r\n')
    return head, body


class LockStateHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_lock_state_default(self):
        server = SimpleNamespace(_refuse_request=Mock(return_value=None))
        head, body = await _send_http_request(server, b'GET /lock-state HTTP/1.1\r\nHost: localhost\r\n\r\n')
        self.assertIn(b'HTTP/1.1 200 OK', head)
        self.assertIn(b'Content-Type: application/json', head)
        self.assertEqual(
            json.loads(body.decode('utf-8')),
            {
                'lockScreenVisible': None,
                'standByVisible': None,
                'supported': False,
                'updatedAt': None,
            },
        )

    async def test_get_lock_state_populated(self):
        server = SimpleNamespace(
            _refuse_request=Mock(return_value=None),
            _mirros_lock_state={
                'lockScreenVisible': True,
                'standByVisible': False,
                'supported': True,
                'updatedAt': 1700000000.5,
            },
        )
        head, body = await _send_http_request(server, b'GET /lock-state HTTP/1.1\r\nHost: localhost\r\n\r\n')
        self.assertIn(b'HTTP/1.1 200 OK', head)
        self.assertEqual(
            json.loads(body.decode('utf-8')),
            {
                'lockScreenVisible': True,
                'standByVisible': False,
                'supported': True,
                'updatedAt': 1700000000.5,
            },
        )


class AppIconHttpTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_app_icon_success_and_cache_hit(self):
        fetch_calls = []

        class FakeIconService:
            def __init__(self, rsd):
                self.rsd = rsd
                self.connected = False
                self.closed = False

            async def connect(self):
                self.connected = True

            async def fetch_icon(self, **kwargs):
                fetch_calls.append(kwargs)
                return SimpleNamespace(png_data=PNG_FIXTURE)

            async def close(self):
                self.closed = True

        server = SimpleNamespace(_refuse_request=Mock(return_value=None), _rsd=object())
        with patch('pymobiledevice3.remote.core_device.icon_service.IconService', FakeIconService):
            head1, body1 = await _send_http_request(
                server,
                b'GET /apps/icon?bundle_id=com.apple.Preferences HTTP/1.1\r\nHost: localhost\r\n\r\n',
            )
            head2, body2 = await _send_http_request(
                server,
                b'GET /apps/icon?bundle_id=com.apple.Preferences HTTP/1.1\r\nHost: localhost\r\n\r\n',
            )

        self.assertIn(b'HTTP/1.1 200 OK', head1)
        self.assertIn(b'Content-Type: image/png', head1)
        self.assertIn(b'Cache-Control: public, max-age=3600', head1)
        self.assertEqual(body1, PNG_FIXTURE)
        self.assertEqual(body2, PNG_FIXTURE)
        self.assertEqual(len(fetch_calls), 1)
        self.assertEqual(
            fetch_calls[0],
            {
                'bundle_identifier': 'com.apple.Preferences',
                'width': 60.0,
                'height': 60.0,
                'scale': 2.0,
            },
        )

    async def test_get_app_icon_invalid_bundle_id_returns_400(self):
        server = SimpleNamespace(_refuse_request=Mock(return_value=None), _rsd=object())
        too_long = 'a' * 256
        invalid_requests = [
            b'GET /apps/icon HTTP/1.1\r\nHost: localhost\r\n\r\n',
            b'GET /apps/icon?bundle_id= HTTP/1.1\r\nHost: localhost\r\n\r\n',
            b'GET /apps/icon?bundle_id=%20%20 HTTP/1.1\r\nHost: localhost\r\n\r\n',
            b'GET /apps/icon?bundle_id=com.foo%20bar HTTP/1.1\r\nHost: localhost\r\n\r\n',
            f'GET /apps/icon?bundle_id={too_long} HTTP/1.1\r\nHost: localhost\r\n\r\n'.encode('ascii'),
        ]
        for req in invalid_requests:
            with self.subTest(request=req):
                head, body = await _send_http_request(server, req)
                self.assertIn(b'HTTP/1.1 400 Bad Request', head)
                self.assertEqual(json.loads(body.decode('utf-8'))['status'], 'error')

    async def test_get_app_icon_missing_returns_404(self):
        server = SimpleNamespace(_refuse_request=Mock(return_value=None), _rsd=object())
        with patch('mirros.adapter_device.fetch_device_app_icon', new=AsyncMock(return_value=None)):
            head, body = await _send_http_request(
                server,
                b'GET /apps/icon?bundle_id=com.example.missing HTTP/1.1\r\nHost: localhost\r\n\r\n',
            )
        self.assertIn(b'HTTP/1.1 404 Not Found', head)
        self.assertEqual(json.loads(body.decode('utf-8'))['status'], 'error')


class FetchDeviceAppIconTests(unittest.IsolatedAsyncioTestCase):
    async def test_reconnect_and_retry_once_on_failure(self):
        instances = []

        class FlakyIconService:
            def __init__(self, rsd):
                self.rsd = rsd
                self.closed = False
                self.attempt_index = len(instances)
                instances.append(self)

            async def connect(self):
                pass

            async def fetch_icon(self, **kwargs):
                if self.attempt_index == 0:
                    raise ConnectionResetError('dropped')
                return SimpleNamespace(png_data=PNG_FIXTURE)

            async def close(self):
                self.closed = True

        server = SimpleNamespace(_rsd=object())
        with patch('pymobiledevice3.remote.core_device.icon_service.IconService', FlakyIconService):
            data = await fetch_device_app_icon(server, 'com.example.app')

        self.assertEqual(data, PNG_FIXTURE)
        self.assertEqual(len(instances), 2)
        self.assertTrue(instances[0].closed)
        self.assertFalse(instances[1].closed)
        self.assertIs(server._mirros_icon_service, instances[1])

        await close_icon_service(server)
        self.assertTrue(instances[1].closed)
        self.assertIsNone(server._mirros_icon_service)

    async def test_double_failure_returns_none_cleanly(self):
        class BrokenIconService:
            def __init__(self, rsd):
                self.rsd = rsd

            async def connect(self):
                pass

            async def fetch_icon(self, **kwargs):
                raise RuntimeError('icon service unavailable')

            async def close(self):
                pass

        server = SimpleNamespace(_rsd=object())
        with patch('pymobiledevice3.remote.core_device.icon_service.IconService', BrokenIconService):
            result = await fetch_device_app_icon(server, 'com.example.broken')
        self.assertIsNone(result)
        self.assertIsNone(getattr(server, '_mirros_icon_service', None))

    async def test_lru_cache_eviction_and_recency(self):
        fetch_calls = []

        class CountingIconService:
            def __init__(self, rsd):
                self.rsd = rsd

            async def connect(self):
                pass

            async def fetch_icon(self, *, bundle_identifier, **kwargs):
                fetch_calls.append(bundle_identifier)
                return SimpleNamespace(png_data=f'png:{bundle_identifier}'.encode('utf-8'))

            async def close(self):
                pass

        server = SimpleNamespace(_rsd=object())
        with patch('pymobiledevice3.remote.core_device.icon_service.IconService', CountingIconService):
            # Populate ICON_CACHE_MAX_SIZE entries: app.0 .. app.127
            for i in range(ICON_CACHE_MAX_SIZE):
                data = await fetch_device_app_icon(server, f'com.test.app{i}')
                self.assertEqual(data, f'png:com.test.app{i}'.encode('utf-8'))
            self.assertEqual(len(server._mirros_icon_cache), ICON_CACHE_MAX_SIZE)
            self.assertIsInstance(server._mirros_icon_cache, OrderedDict)

            # Touch app0 so app1 becomes the least recently used
            cached_zero = await fetch_device_app_icon(server, 'com.test.app0')
            self.assertEqual(cached_zero, b'png:com.test.app0')
            self.assertEqual(len(fetch_calls), ICON_CACHE_MAX_SIZE)

            # Insert one more entry -> app1 should be evicted, app0 retained
            await fetch_device_app_icon(server, 'com.test.overflow')
            self.assertEqual(len(server._mirros_icon_cache), ICON_CACHE_MAX_SIZE)
            self.assertIn('com.test.app0', server._mirros_icon_cache)
            self.assertNotIn('com.test.app1', server._mirros_icon_cache)
            self.assertIn('com.test.overflow', server._mirros_icon_cache)


class PushOrientationFastPathTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_orientation_uses_push_fast_path_without_springboard(self):
        springboard_ctor = Mock(side_effect=AssertionError('SpringBoard should not be polled'))
        server = SimpleNamespace(
            _rsd=object(),
            _mirros_display_monitor_active=True,
            _mirros_last_orientation='landscapeRight',
        )
        with patch('pymobiledevice3.services.springboard.SpringBoardServicesService', springboard_ctor):
            orientation = await read_orientation(server)
        self.assertEqual(orientation, 'landscapeRight')
        springboard_ctor.assert_not_called()

    async def test_read_orientation_falls_back_to_springboard_when_monitor_inactive(self):
        class FakeSpringBoard:
            def __init__(self, rsd):
                self.rsd = rsd

            async def connect(self):
                pass

            async def get_interface_orientation(self):
                return 3  # landscapeLeft

            async def close(self):
                pass

        server = SimpleNamespace(
            _rsd=object(),
            _mirros_display_monitor_active=False,
            _mirros_last_orientation='portrait',
        )
        with patch('pymobiledevice3.services.springboard.SpringBoardServicesService', FakeSpringBoard):
            orientation = await read_orientation(server)
        self.assertEqual(orientation, 'landscapeLeft')
        self.assertEqual(server._mirros_last_orientation, 'landscapeLeft')

    async def test_display_monitor_sets_active_flag_while_running_and_clears_on_stop(self):
        ready = asyncio.Event()
        hold = asyncio.Event()

        class FakeDeviceInfoService:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def standby_state_updates(self):
                await hold.wait()
                if False:
                    yield {}

            async def display_info_updates(self):
                yield {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot90'}]}
                ready.set()
                await hold.wait()

        server = SimpleNamespace(_rsd=object())
        with patch('pymobiledevice3.remote.core_device.device_info.DeviceInfoService', FakeDeviceInfoService):
            start_device_monitors(server)
            await asyncio.wait_for(ready.wait(), timeout=2.0)
            self.assertTrue(server._mirros_display_monitor_active)
            self.assertEqual(server._mirros_last_orientation, 'landscapeRight')

            await stop_device_monitors(server)
            self.assertFalse(server._mirros_display_monitor_active)


if __name__ == '__main__':
    unittest.main()
