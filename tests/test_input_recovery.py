import asyncio
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros.adapter_hid import keyboard_request, touch_request
from mirros.control import control_lock
from mirros.input_health import dispatch_input, input_status
from mirros.adapter_http import orientation_connection


def server_fixture():
    return SimpleNamespace(_hid_lock=asyncio.Lock(), _uhs=SimpleNamespace(close=AsyncMock()),
                           _indigo=SimpleNamespace(close=AsyncMock()), _kb_service_id=None)


class InputRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_fallback_reports_failed_touch_instead_of_queueing_false_success(self):
        from pymobiledevice3.remote.core_device.screen_stream import ScreenStreamServer
        server = SimpleNamespace(_refuse_request=lambda headers: None, _read_body=ScreenStreamServer._read_body,
                                 _handle_touch=AsyncMock(return_value=(503, b'Input connection reset.')))
        body = b'{"type":"contact","x":100,"y":200}'
        reader = asyncio.StreamReader()
        reader.feed_data(b'POST /touch HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        reader.feed_eof()
        output = []
        writer = SimpleNamespace(write=output.append, drain=AsyncMock(), close=lambda: None)
        await orientation_connection(server, reader, writer, AsyncMock())
        server._handle_touch.assert_awaited_once_with(body)
        self.assertIn(b'503 Service Unavailable', b''.join(output))

    async def test_first_click_after_idle_reopens_handles_before_sending(self):
        server = server_fixture()
        old = server._uhs
        server._mirros_input_last_success = time.monotonic() - 60
        events = []

        async def send(current, body):
            self.assertIsNone(current._uhs)
            old.close.assert_awaited_once()
            events.append(json.loads(body)['type'])
            current._uhs = SimpleNamespace(close=AsyncMock())
            return 200, b'ok'

        code, _ = await touch_request(server, b'{"type":"contact","x":100,"y":200}', send)
        self.assertEqual(code, 200)
        self.assertEqual(events, ['contact'])
        self.assertEqual(input_status(server)['resets'], 1)

    async def test_stalled_input_is_bounded_and_next_gesture_works_without_replay(self):
        server = server_fixture()
        old = server._uhs
        calls = []

        async def send(current, body):
            calls.append(body)
            if current._uhs is old:
                await asyncio.Event().wait()
            current._uhs = SimpleNamespace(close=AsyncMock())
            return 200, b'ok'

        with patch('mirros.input_health.INPUT_TIMEOUT_SECONDS', .02):
            code, _ = await dispatch_input(server, b'first', send)
        self.assertEqual(code, 503)
        self.assertIsNone(server._uhs)
        code, _ = await dispatch_input(server, b'second', send)
        self.assertEqual(code, 200)
        self.assertEqual(calls, [b'first', b'second'])
        stats = input_status(server)
        self.assertEqual(stats['timeouts'], 1)
        self.assertEqual(stats['consecutive_failures'], 0)
        self.assertEqual(stats['resets'], 1)

    async def test_long_held_touch_does_not_refresh_mid_gesture(self):
        server = server_fixture()
        server._mirros_contact = (100, 200)
        server._mirros_input_last_success = time.monotonic() - 60
        send = AsyncMock(return_value=(200, b'ok'))
        await dispatch_input(server, b'move', send, new_gesture=True)
        server._uhs.close.assert_not_awaited()
        self.assertEqual(input_status(server)['resets'], 0)

    async def test_keyboard_expiry_waits_for_touch_dispatch_to_finish(self):
        server = server_fixture()
        server._kb_service_id = 321
        server._uhs.send_keyboard = AsyncMock()
        old = server._uhs
        real_sleep = asyncio.sleep
        timer_started = asyncio.Event()

        async def fast_lease(delay):
            if delay == 5:
                timer_started.set()
            else:
                await real_sleep(delay)

        lock = control_lock(server)
        await lock.acquire()
        with patch('mirros.adapter_hid.asyncio.sleep', fast_lease):
            await keyboard_request(server, b'{"usages":[4]}', AsyncMock(return_value=(200, b'ok')))
            await timer_started.wait()
            await real_sleep(0)
            old.close.assert_not_awaited()
            lock.release()
            await asyncio.wait_for(server._mirros_keyboard_lease, 1)
        old.close.assert_awaited_once()
        self.assertIsNone(server._uhs)

    async def test_backboardd_unauthenticated_touch_log_detection_and_recovery(self):
        from mirros.adapter_media import is_unauthenticated_touch_log
        from mirros.input_health import recover_touch_auth

        real_msg = (
            "ignoring digitizer event for display <main> from unsupported service: "
            "(<BKIOHIDService: 0xe00007503bb8dc0; senderID: 0x74F71430000482; "
            "eventSource: externalAccessory; primaryUsagePage: 0x0; primaryUsage: 0x0; serviceStatus: matched>)"
        )
        self.assertTrue(is_unauthenticated_touch_log('/usr/libexec/backboardd', real_msg))
        self.assertFalse(is_unauthenticated_touch_log('/usr/libexec/cameracaptured', real_msg))
        self.assertFalse(is_unauthenticated_touch_log('/usr/libexec/backboardd', 'EDR SetDisplayBrightness'))

        server = server_fixture()
        server._touch_service_id = 257
        order = []

        async def fresh(force=False):
            order.append(('fresh', force, server._uhs, server._touch_service_id))

        async def ensure_hid():
            order.append(('ensure_hid',))
            server._uhs = SimpleNamespace(close=AsyncMock())
            server._touch_service_id = 257

        server._ensure_fresh_stream = fresh
        server._ensure_hid = ensure_hid

        first = await recover_touch_auth(server, settle=0, cooldown=4.0)
        second = await recover_touch_auth(server, settle=0, cooldown=4.0)
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(order, [('fresh', True, None, None), ('ensure_hid',)])
        stats = input_status(server)
        self.assertEqual(stats['auth_recoveries'], 1)
        self.assertEqual(stats['resets'], 1)
        self.assertEqual(stats['last_reset_reason'], 'backboardd_unauthenticated')


if __name__ == '__main__':
    unittest.main()
