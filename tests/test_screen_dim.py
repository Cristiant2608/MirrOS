import asyncio
import json
import unittest
from unittest.mock import patch

from mirros.adapter import orientation_connection
from mirros.diagnostics import ALLOWED_ERROR_CODES, clear_diagnostic_errors, collect_report
from mirros.screen_dim import (
    DEFAULT_DIM_SHORTCUT,
    DEFAULT_RESTORE_SHORTCUT,
    HID_KEY_A,
    HID_KEY_BACKSPACE,
    HID_KEY_SPACE,
    HID_MOD_LGUI,
    HID_MOD_LSHIFT,
    apply_screen_dim,
    char_to_hid_usages,
    get_screen_dim_state,
    restore_screen_dim,
    run_ios_shortcut_via_spotlight,
    sanitize_shortcut_name,
)


class FakeUHS:
    def __init__(self, fail_on_call=None):
        self.events = []
        self.touches = []
        self.fail_on_call = fail_on_call

    async def send_keyboard(self, kb_id, usages):
        self.events.append((kb_id, list(usages)))
        if self.fail_on_call is not None and len(self.events) == self.fail_on_call:
            raise RuntimeError('HID write failed')

    async def send_touchscreen(self, state, x, y, *, service_id):
        self.touches.append((state, x, y, service_id))


class FakeServer:
    def __init__(self, uhs=None):
        self._uhs = uhs or FakeUHS()
        self._kb_service_id = 42
        self._hid_lock = asyncio.Lock()
        self._mirros_serve_task = None
        self.ensure_kb_calls = 0

    async def _ensure_keyboard(self):
        self.ensure_kb_calls += 1

    def _refuse_request(self, _headers):
        return None


class FakeWriter:
    def __init__(self):
        self.data = bytearray()
        self.closed = False

    def write(self, chunk):
        self.data.extend(chunk)

    async def drain(self):
        return None

    def close(self):
        self.closed = True


async def _http_call(server, method: str, path: str, body=None, extra_headers=''):
    raw_body = json.dumps(body).encode('utf-8') if body is not None else b''
    headers = f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n{extra_headers}Content-Length: {len(raw_body)}\r\n\r\n'.encode('latin-1')
    reader = asyncio.StreamReader()
    reader.feed_data(headers + raw_body)
    reader.feed_eof()
    writer = FakeWriter()

    async def _fallback(_server, _reader, _writer):
        raise AssertionError('Should be handled by MIRROS_ROUTES')

    await orientation_connection(server, reader, writer, _fallback)
    raw = bytes(writer.data)
    head, _, payload = raw.partition(b'\r\n\r\n')
    status_line = head.split(b'\r\n', 1)[0].decode('latin-1')
    return status_line, payload


class ScreenDimTests(unittest.TestCase):
    def setUp(self):
        clear_diagnostic_errors()

    def test_sanitize_shortcut_name(self):
        self.assertEqual(sanitize_shortcut_name('  MirrOS   Dim  ', 'Fallback'), 'MirrOS Dim')
        self.assertEqual(sanitize_shortcut_name('', 'Fallback'), 'Fallback')
        self.assertEqual(sanitize_shortcut_name(None, 'Fallback'), 'Fallback')
        self.assertEqual(sanitize_shortcut_name('x' * 81, 'Fallback'), 'Fallback')

    def test_char_to_hid_usages(self):
        self.assertEqual(char_to_hid_usages('a'), [0x04])
        self.assertEqual(char_to_hid_usages('M'), [HID_MOD_LSHIFT, 0x04 + (ord('M') - ord('A'))])
        self.assertEqual(char_to_hid_usages(' '), [HID_KEY_SPACE])
        self.assertEqual(char_to_hid_usages('0'), [0x27])
        self.assertEqual(char_to_hid_usages('5'), [0x22])
        self.assertIsNone(char_to_hid_usages('!'))

    def test_spotlight_sequence_and_key_release(self):
        from pymobiledevice3.remote.core_device.hid_service import TOUCHSCREEN_STATE_CONTACT, TOUCHSCREEN_STATE_RELEASE
        server = FakeServer()
        with patch('mirros.screen_dim.press_home_indigo', return_value=True) as home:
            asyncio.run(run_ios_shortcut_via_spotlight(
                server, 'Hi', key_delay=0, home_delay=0, spotlight_delay=0, match_delay=0, post_delay=0,
            ))
        home.assert_awaited_once_with(server)
        # First touches swipe down to open Spotlight; last two tap the Top Hit card
        swipe_touches = server._uhs.touches[:-2]
        tap_touches = server._uhs.touches[-2:]
        self.assertGreater(swipe_touches[-1][2], swipe_touches[0][2])
        self.assertEqual(swipe_touches[-1][0], TOUCHSCREEN_STATE_RELEASE)
        self.assertEqual(tap_touches[0][:3], (TOUCHSCREEN_STATE_CONTACT, 32768, 13800))
        self.assertEqual(tap_touches[1][:3], (TOUCHSCREEN_STATE_RELEASE, 32768, 13800))
        usages = [u for _, u in server._uhs.events]
        self.assertIn([HID_MOD_LGUI, HID_KEY_A], usages)
        self.assertIn([HID_KEY_BACKSPACE], usages)
        # Must always release all keys at the end
        self.assertEqual(usages[-1], [])

    def test_spotlight_releases_keys_on_error(self):
        server = FakeServer(uhs=FakeUHS(fail_on_call=2))
        with patch('mirros.screen_dim.press_home_indigo', return_value=True), self.assertRaises(RuntimeError):
            asyncio.run(run_ios_shortcut_via_spotlight(
                server, 'MirrOS Dim', key_delay=0, home_delay=0, spotlight_delay=0, match_delay=0, post_delay=0,
            ))
        # Final call in finally block clears held keys
        self.assertEqual(server._uhs.events[-1][1], [])

    def test_apply_is_idempotent_and_restore_clears_state(self):
        server = FakeServer()
        calls = []

        async def fake_run(_server, name):
            calls.append(name)

        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight', side_effect=fake_run):
            first = asyncio.run(apply_screen_dim(server))
            second = asyncio.run(apply_screen_dim(
                server, dim_shortcut='Other Dim', restore_shortcut='Other Restore'
            ))
            self.assertEqual(first['status'], 'ok')
            self.assertTrue(first['active'])
            self.assertTrue(second.get('alreadyActive'))
            self.assertEqual(second['restoreShortcut'], DEFAULT_RESTORE_SHORTCUT)
            self.assertEqual(calls, [DEFAULT_DIM_SHORTCUT])

            restored = asyncio.run(restore_screen_dim(server, reason='manual'))
            self.assertEqual(restored['status'], 'ok')
            self.assertFalse(restored['active'])
            self.assertEqual(calls, [DEFAULT_DIM_SHORTCUT, DEFAULT_RESTORE_SHORTCUT])

            skipped = asyncio.run(restore_screen_dim(server, reason='session_end'))
            self.assertTrue(skipped.get('skipped'))
            self.assertEqual(len(calls), 2)

            forced = asyncio.run(restore_screen_dim(server, reason='manual', force=True))
            self.assertEqual(forced['status'], 'ok')
            self.assertEqual(len(calls), 3)

    def test_http_routes_and_session_end_restores_before_canceling(self):
        server = FakeServer()
        events = []

        async def fake_run(_server, name):
            events.append(('shortcut', name))

        async def run_scenario():
            with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight', side_effect=fake_run):
                status, body = await _http_call(server, 'GET', '/screen-dim')
                self.assertIn('200 OK', status)
                self.assertFalse(json.loads(body)['active'])

                status, body = await _http_call(server, 'POST', '/screen-dim', {'action': 'invalid'})
                self.assertIn('400 Bad Request', status)

                status, body = await _http_call(server, 'POST', '/screen-dim', {'action': 'dim'})
                self.assertIn('200 OK', status)
                self.assertTrue(json.loads(body)['active'])
                self.assertTrue(get_screen_dim_state(server)['active'])

                class DummyTask:
                    def cancel(self):
                        events.append(('cancel',))

                server._mirros_serve_task = DummyTask()
                status, body = await _http_call(server, 'POST', '/session/end')
                self.assertIn('200 OK', status)
                self.assertEqual(body, b'ok')
                self.assertFalse(get_screen_dim_state(server)['active'])
                # Wait past 0.1s call_later
                await asyncio.sleep(0.15)
                self.assertEqual(
                    events,
                    [('shortcut', DEFAULT_DIM_SHORTCUT), ('shortcut', DEFAULT_RESTORE_SHORTCUT), ('cancel',)],
                )

        asyncio.run(run_scenario())

    def test_disabled_disconnect_restore_does_not_send_shortcut(self):
        server = FakeServer()
        server._mirros_dim_active = True
        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight') as shortcut:
            status, _ = asyncio.run(_http_call(
                server, 'POST', '/session/end', extra_headers='X-MirrOS-Restore: 0\r\n'
            ))
            self.assertIn('200 OK', status)
            shortcut.assert_not_awaited()
            self.assertTrue(server._mirros_session_ending)

    def test_error_records_diagnostic_and_preserves_active_on_disconnect(self):
        self.assertIn('screen_dim_failed', ALLOWED_ERROR_CODES)
        self.assertIn('screen_restore_failed', ALLOWED_ERROR_CODES)
        server = FakeServer()

        async def boom(_server, _name):
            raise TimeoutError('timed out')

        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight', side_effect=boom):
            res = asyncio.run(apply_screen_dim(server))
            self.assertEqual(res['status'], 'error')
            self.assertFalse(res['active'])

            server._mirros_dim_active = True
            res_restore = asyncio.run(restore_screen_dim(server, reason='session_end'))
            self.assertEqual(res_restore['status'], 'error')
            self.assertTrue(server._mirros_dim_active)

        codes = [item['code'] for item in collect_report()['recent_errors']]
        self.assertIn('screen_dim_failed', codes)
        self.assertIn('screen_restore_failed', codes)

    def test_silent_hid_brightness_skips_spotlight_when_indigo_available(self):
        from mirros.screen_dim import (
            HID_PAGE_CONSUMER,
            HID_USAGE_BRIGHTNESS_DOWN,
            HID_USAGE_BRIGHTNESS_UP,
            adjust_brightness_via_hid,
        )

        class FakeIndigo:
            def __init__(self):
                self.buttons = []

            async def send_button(self, page, usage, state):
                self.buttons.append((page, usage, state))

        server = FakeServer()
        server._indigo = FakeIndigo()

        async def ensure_hid():
            return None

        server._ensure_hid = ensure_hid
        self.assertTrue(asyncio.run(adjust_brightness_via_hid(server, 'down', steps=3, step_delay=0)))
        self.assertEqual(len(server._indigo.buttons), 6)
        self.assertTrue(all(p == HID_PAGE_CONSUMER and u == HID_USAGE_BRIGHTNESS_DOWN for p, u, _ in server._indigo.buttons))

        server._indigo.buttons.clear()
        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight', side_effect=AssertionError('should not use Spotlight')):
            dim_res = asyncio.run(apply_screen_dim(server))
            self.assertEqual(dim_res['status'], 'ok')
            self.assertTrue(dim_res['active'])
            self.assertTrue(any(u == HID_USAGE_BRIGHTNESS_DOWN for _, u, _ in server._indigo.buttons))

            server._indigo.buttons.clear()
            restore_res = asyncio.run(restore_screen_dim(server, reason='manual'))
            self.assertEqual(restore_res['status'], 'ok')
            self.assertFalse(restore_res['active'])
            self.assertTrue(any(u == HID_USAGE_BRIGHTNESS_UP for _, u, _ in server._indigo.buttons))

    def test_silent_hid_restore_matches_saved_hardware_brightness(self):
        from mirros.screen_dim import HID_USAGE_BRIGHTNESS_UP, apply_screen_dim, restore_screen_dim

        class FakeIndigo:
            def __init__(self):
                self.buttons = []

            async def send_button(self, page, usage, state):
                self.buttons.append((page, usage, state))

        server = FakeServer()
        server._indigo = FakeIndigo()

        async def ensure_hid():
            return None

        server._ensure_hid = ensure_hid
        # Simulate starting at 38000 -> dimmed to 14000 -> closed-loop batches reaching 37200.
        with patch('mirros.screen_dim.read_hardware_brightness', side_effect=[38000, 14000, 22000, 30000, 37200]):
            dim_res = asyncio.run(apply_screen_dim(server))
            self.assertEqual(dim_res['status'], 'ok')
            self.assertEqual(server._mirros_dim_saved_brightness, 38000)

            server._indigo.buttons.clear()
            restore_res = asyncio.run(restore_screen_dim(server, reason='manual'))
            self.assertEqual(restore_res['status'], 'ok')
            up_presses = sum(1 for _, u, _ in server._indigo.buttons if u == HID_USAGE_BRIGHTNESS_UP) // 2
            self.assertEqual(up_presses, 6)
            self.assertIsNone(server._mirros_dim_saved_brightness)


if __name__ == '__main__':
    unittest.main()
