import asyncio
import logging
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros.device_monitors import (
    ORIENTATION_MAP,
    extract_primary_orientation,
    get_lock_state,
    maybe_redim_on_unlock,
    start_device_monitors,
    stop_device_monitors,
)


def _make_fake_service(*, standby_events=None, display_events=None, standby_error=None, display_error=None,
                       has_standby=True, has_display=True):
    """Build a mock DeviceInfoService async context manager."""

    class FakeDeviceInfoService:
        def __init__(self, rsd):
            self.rsd = rsd
            self.closed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            self.closed = True
            return False

    if has_standby:
        async def standby_state_updates(self):
            if standby_error is not None:
                raise standby_error
            if standby_events is None:
                await asyncio.Event().wait()
                return
            for item in standby_events:
                if isinstance(item, BaseException):
                    raise item
                yield item

        FakeDeviceInfoService.standby_state_updates = standby_state_updates

    if has_display:
        async def display_info_updates(self):
            if display_error is not None:
                raise display_error
            if display_events is None:
                await asyncio.Event().wait()
                return
            for item in display_events:
                if isinstance(item, BaseException):
                    raise item
                yield item

        FakeDeviceInfoService.display_info_updates = display_info_updates

    return FakeDeviceInfoService


class DeviceMonitorsTests(unittest.IsolatedAsyncioTestCase):
    def test_get_lock_state_default_and_copy(self):
        server = SimpleNamespace()
        state = get_lock_state(server)
        self.assertEqual(
            state,
            {
                'lockScreenVisible': None,
                'standByVisible': None,
                'supported': False,
                'updatedAt': None,
            },
        )
        server._mirros_lock_state = {
            'lockScreenVisible': True,
            'standByVisible': False,
            'supported': True,
            'updatedAt': 1234.5,
        }
        copied = get_lock_state(server)
        copied['lockScreenVisible'] = False
        self.assertTrue(server._mirros_lock_state['lockScreenVisible'])

    def test_extract_primary_orientation_mapping(self):
        self.assertEqual(
            ORIENTATION_MAP,
            {
                'rot0': 'portrait',
                'rot90': 'landscapeRight',
                'rot180': 'portraitUpsideDown',
                'rot270': 'landscapeLeft',
            },
        )
        for raw, expected in ORIENTATION_MAP.items():
            snapshot = {
                'displays': [
                    {'displayId': 3, 'primary': False, 'external': True, 'currentOrientation': 'rot180'},
                    {'displayId': 1, 'primary': True, 'currentOrientation': raw},
                ],
            }
            self.assertEqual(extract_primary_orientation(snapshot), expected)

        # Fallback to displayId == 1 when primary flag is absent
        self.assertEqual(
            extract_primary_orientation({'displays': [{'displayId': 1, 'currentOrientation': 'rot270'}]}),
            'landscapeLeft',
        )

        # Invalid or unknown payloads return None
        for bad in (None, {}, {'displays': []}, {'displays': [{'displayId': 3, 'currentOrientation': 'rot0'}]},
                    {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot45'}]}):
            self.assertIsNone(extract_primary_orientation(bad))

    async def test_standby_and_display_streams_update_state_and_deduplicate(self):
        standby_events = [
            {'lockScreenVisible': False, 'standByVisible': False},
            {'lockScreenVisible': False, 'standByVisible': False},  # duplicate, ignored for callback
            {'lockScreenVisible': True, 'standByVisible': False},
            {'lockScreenVisible': True, 'standByVisible': True},
            {'lockScreenVisible': False, 'standByVisible': False},
        ]
        display_events = [
            {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot0'}]},
            {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot0'}]},  # duplicate
            {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot90'}]},
            {'displays': [{'displayId': 3, 'primary': False, 'currentOrientation': 'rot180'}]},  # non-primary
            {'displays': [{'displayId': 1, 'primary': True, 'currentOrientation': 'rot270'}]},
        ]
        fake_cls = _make_fake_service(standby_events=standby_events, display_events=display_events)

        server = SimpleNamespace(_rsd=object())
        lock_changes = []
        orientations = []

        async def on_lock(state):
            lock_changes.append((state['lockScreenVisible'], state['standByVisible'], state['supported']))

        def on_orient(value):
            orientations.append(value)

        with patch('pymobiledevice3.remote.core_device.device_info.DeviceInfoService', fake_cls):
            tasks = start_device_monitors(server, on_lock_change=on_lock, on_orientation_change=on_orient)
            self.assertEqual(len(tasks), 2)
            await asyncio.gather(*tasks)

        self.assertEqual(
            lock_changes,
            [
                (False, False, True),
                (True, False, True),
                (True, True, True),
                (False, False, True),
            ],
        )
        self.assertEqual(orientations, ['portrait', 'landscapeRight', 'landscapeLeft'])
        self.assertEqual(server._mirros_last_orientation, 'landscapeLeft')

        final_state = get_lock_state(server)
        self.assertFalse(final_state['lockScreenVisible'])
        self.assertFalse(final_state['standByVisible'])
        self.assertTrue(final_state['supported'])
        self.assertIsInstance(final_state['updatedAt'], float)

    async def test_graceful_degradation_when_unsupported_or_disconnected(self):
        for fake_cls in (
            _make_fake_service(
                standby_error=RuntimeError('feature not implemented'),
                display_error=ConnectionResetError('disconnect'),
            ),
            _make_fake_service(has_standby=False, has_display=False),
        ):
            server = SimpleNamespace(_rsd=object())
            with self.assertNoLogs('mirros.device_monitors', level=logging.WARNING):
                with patch('pymobiledevice3.remote.core_device.device_info.DeviceInfoService', fake_cls):
                    tasks = start_device_monitors(server)
                    await asyncio.gather(*tasks)
            state = get_lock_state(server)
            self.assertFalse(state['supported'])
            self.assertIsNone(state['lockScreenVisible'])
            self.assertIsNone(state['standByVisible'])
            self.assertIsNone(state['updatedAt'])

    async def test_clean_cancellation_via_stop_device_monitors(self):
        fake_cls = _make_fake_service(standby_events=None, display_events=None)
        server = SimpleNamespace(_rsd=object())

        with patch('pymobiledevice3.remote.core_device.device_info.DeviceInfoService', fake_cls):
            tasks = start_device_monitors(server)
            await asyncio.sleep(0)
            # Calling start again while running should not spawn duplicates
            same_tasks = start_device_monitors(server)
            self.assertEqual(tasks, same_tasks)

            await stop_device_monitors(server)

        for task in tasks:
            self.assertTrue(task.done())
        self.assertEqual(server._mirros_device_monitor_tasks, [])

    async def test_start_without_rsd_is_noop(self):
        server = SimpleNamespace(_rsd=None)
        tasks = start_device_monitors(server)
        self.assertEqual(tasks, [])
        self.assertFalse(get_lock_state(server)['supported'])

    async def test_maybe_redim_on_unlock_triggers_and_debounces(self):
        server = SimpleNamespace(
            _mirros_dim_active=True,
            _mirros_dim_shortcut='MirrOS Dim',
            _mirros_restore_shortcut='MirrOS Restore',
        )
        apply_mock = AsyncMock(return_value={'status': 'ok', 'active': True})

        with patch('mirros.screen_dim.apply_screen_dim', apply_mock):
            # Non-matching transitions do nothing
            self.assertIsNone(maybe_redim_on_unlock(server, False, False, delay_seconds=0))
            self.assertIsNone(maybe_redim_on_unlock(server, True, True, delay_seconds=0))
            self.assertIsNone(maybe_redim_on_unlock(server, None, False, delay_seconds=0))

            # Matching transition triggers background task
            task = maybe_redim_on_unlock(server, True, False, debounce_seconds=5.0, delay_seconds=0)
            self.assertIsNotNone(task)
            # Immediate second call is debounced (in-flight and within window)
            self.assertIsNone(maybe_redim_on_unlock(server, True, False, debounce_seconds=5.0, delay_seconds=0))
            await task

            # Still debounced after completion within debounce window
            self.assertIsNone(maybe_redim_on_unlock(server, True, False, debounce_seconds=5.0, delay_seconds=0))

            # Allowed once debounce window has elapsed
            server._mirros_last_redim_t -= 10.0
            task2 = maybe_redim_on_unlock(server, True, False, debounce_seconds=5.0, delay_seconds=0)
            self.assertIsNotNone(task2)
            await task2

        self.assertEqual(apply_mock.await_count, 2)
        apply_mock.assert_awaited_with(
            server,
            dim_shortcut='MirrOS Dim',
            restore_shortcut='MirrOS Restore',
            force=True,
        )

    async def test_maybe_redim_on_unlock_skipped_when_dim_inactive_or_ending(self):
        apply_mock = AsyncMock()
        with patch('mirros.screen_dim.apply_screen_dim', apply_mock):
            server_off = SimpleNamespace(_mirros_dim_active=False)
            self.assertIsNone(maybe_redim_on_unlock(server_off, True, False, delay_seconds=0))

            server_ending = SimpleNamespace(_mirros_dim_active=True, _mirros_session_ending=True)
            self.assertIsNone(maybe_redim_on_unlock(server_ending, True, False, delay_seconds=0))

        apply_mock.assert_not_awaited()

    async def test_standby_unlock_transition_triggers_redim_automatically(self):
        standby_events = [
            {'lockScreenVisible': True, 'standByVisible': True},
            {'lockScreenVisible': False, 'standByVisible': False},
        ]
        fake_cls = _make_fake_service(standby_events=standby_events, display_events=[])
        server = SimpleNamespace(_rsd=object(), _mirros_dim_active=True)
        apply_mock = AsyncMock(return_value={'status': 'ok', 'active': True})

        with (
            patch('pymobiledevice3.remote.core_device.device_info.DeviceInfoService', fake_cls),
            patch('mirros.device_monitors.REDIM_SETTLE_DELAY_SECONDS', 0.0),
            patch('mirros.screen_dim.apply_screen_dim', apply_mock),
        ):
            tasks = start_device_monitors(server)
            await asyncio.gather(*tasks)
            redim_task = getattr(server, '_mirros_redim_task', None)
            if redim_task is not None:
                await redim_task

        apply_mock.assert_awaited_once()
        self.assertTrue(apply_mock.call_args.kwargs['force'])


if __name__ == '__main__':
    unittest.main()
