"""Unit tests for mirros.input_health bounded HID dispatch and recovery."""

import asyncio
import time
import unittest
from types import SimpleNamespace

from mirros.input_health import (
    IDLE_REFRESH_SECONDS,
    dispatch_input,
    input_status,
    recover_touch_auth,
    reset_input,
)


class _FakeService:
    def __init__(self):
        self.closed = False
        self.keyboard_calls = []

    async def send_keyboard(self, kb_id, keys):
        self.keyboard_calls.append((kb_id, keys))

    async def close(self):
        self.closed = True


def _make_server():
    return SimpleNamespace(
        _hid_lock=asyncio.Lock(),
        _uhs=_FakeService(),
        _indigo=_FakeService(),
        _kb_service_id=1,
        _touch_service_id=2,
        _mirros_contact=None,
        _mirros_contact_at=None,
        _mirros_keys_held=False,
        _mirros_input_stats={},
        _mirros_input_last_success=None,
        _mirros_media_paused=False,
        _mirros_display_mode='dual',
    )


class InputHealthTests(unittest.IsolatedAsyncioTestCase):
    async def test_reset_input_clears_handles_and_releases_keyboard(self):
        server = _make_server()
        uhs, indigo = server._uhs, server._indigo

        await reset_input(server, 'test_reset')

        self.assertIsNone(server._uhs)
        self.assertIsNone(server._indigo)
        self.assertIsNone(server._kb_service_id)
        self.assertIsNone(server._touch_service_id)
        self.assertTrue(uhs.closed)
        self.assertTrue(indigo.closed)
        self.assertEqual(uhs.keyboard_calls, [(1, [])])
        snap = input_status(server)
        self.assertEqual(snap['resets'], 1)
        self.assertEqual(snap['last_reset_reason'], 'test_reset')
        self.assertFalse(snap['hid_connected'])

    async def test_dispatch_input_success_and_idle_refresh(self):
        server = _make_server()
        server._mirros_input_last_success = time.monotonic() - (IDLE_REFRESH_SECONDS + 5)

        async def ok_handler(_srv, _body):
            return 200, b'ok'

        code, body = await dispatch_input(server, b'{}', ok_handler, new_gesture=True)
        self.assertEqual((code, body), (200, b'ok'))
        self.assertEqual(server._mirros_input_stats['resets'], 1)
        self.assertEqual(server._mirros_input_stats['last_reset_reason'], 'idle_refresh')
        self.assertEqual(server._mirros_input_stats['consecutive_failures'], 0)

    async def test_dispatch_input_failure_resets_and_returns_503(self):
        server = _make_server()

        async def boom(_srv, _body):
            raise RuntimeError('pipe broken')

        code, _body = await dispatch_input(server, b'{}', boom)
        self.assertEqual(code, 503)
        self.assertEqual(server._mirros_input_stats['failures'], 1)
        self.assertEqual(server._mirros_input_stats['last_error'], 'hid_transport_failed')
        self.assertIsNone(server._uhs)

    async def test_recover_touch_auth_respects_paused_aod_and_cooldown(self):
        server = _make_server()
        server._mirros_media_paused = True
        self.assertFalse(await recover_touch_auth(server, settle=0))

        server._mirros_media_paused = False
        server._mirros_display_mode = 'aod'
        self.assertFalse(await recover_touch_auth(server, settle=0))

        server._mirros_display_mode = 'dual'
        called = []

        async def fake_fresh(force=False):
            called.append(('fresh', force))

        async def fake_hid():
            called.append(('hid', True))

        server._ensure_fresh_stream = fake_fresh
        server._ensure_hid = fake_hid

        server._mirros_touch_auth_recovery_at = -100.0
        self.assertTrue(await recover_touch_auth(server, settle=0, cooldown=60))
        self.assertFalse(await recover_touch_auth(server, settle=0, cooldown=60))
        self.assertEqual(called, [('fresh', True), ('hid', True)])


if __name__ == '__main__':
    unittest.main()
