import asyncio
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from mirros.brightness import marker, remember, restore_wifi
from mirros.screen_dim import apply_screen_dim, restore_screen_dim


class BrightnessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, MIRROS_BRIGHTNESS_DIR=folder.name, PYMOBILEDEVICE3_UDID='phone')
        env.start()
        self.addCleanup(env.stop)

    def test_crash_and_failed_session_end_retain_custom_shortcut(self):
        server = SimpleNamespace()

        async def shortcut(_server, name):
            self.assertEqual(marker().read_text(), 'My Restore')
            if name == 'My Restore':
                raise ConnectionError('USB disconnected')

        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight', side_effect=shortcut):
            asyncio.run(apply_screen_dim(server, restore_shortcut='My Restore'))
            result = asyncio.run(restore_screen_dim(server, reason='session_end'))
        self.assertTrue(result['active'])
        self.assertEqual(marker().read_text(), 'My Restore')
        self.assertFalse(marker('other').exists())
        with patch('mirros.screen_dim.run_ios_shortcut_via_spotlight'):
            asyncio.run(restore_screen_dim(server))
        self.assertFalse(marker().exists())

    def test_wifi_only_restores_authenticated_target_and_releases_hid(self):
        remember('My Restore')
        target = SimpleNamespace(udid='other')
        tunnel = MagicMock()
        tunnel.__aenter__.return_value = target
        server = SimpleNamespace(_stop_hid=AsyncMock())
        with (
            patch('mirros.adapter.configure_viewer'),
            patch('pymobiledevice3.remote.userspace_tunnel.UserspaceRsdTunnel', return_value=tunnel) as factory,
            patch('pymobiledevice3.remote.core_device.screen_stream.ScreenStreamServer', return_value=server) as screen,
            patch('mirros.screen_dim.run_ios_shortcut_via_spotlight') as shortcut,
        ):
            self.assertFalse(asyncio.run(restore_wifi('other')))
            factory.assert_not_called()
            self.assertFalse(asyncio.run(restore_wifi('phone')))
            screen.assert_not_called()
            self.assertTrue(marker().exists())
            target.udid = 'phone'
            self.assertTrue(asyncio.run(restore_wifi('phone')))
            factory.assert_called_with(serial='phone', autopair=False, remotepairing=True)
            shortcut.assert_awaited_once_with(server, 'My Restore')
            server._stop_hid.assert_awaited_once()
            self.assertFalse(marker().exists())
