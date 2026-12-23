import sys
import types
import unittest
from collections import OrderedDict
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from mirros import adapter_device


def _async_cm(target):
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=target)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestAppearanceAndTextSize(unittest.IsolatedAsyncioTestCase):
    async def test_set_ios_style_rejects_invalid(self):
        res = await adapter_device.set_ios_style(SimpleNamespace(_rsd=object()), "sepia")
        self.assertEqual(res["status"], "error")

    async def test_set_ios_style_accepts_valid(self):
        cfg = SimpleNamespace(set_user_interface_style=AsyncMock())
        cfg_mod = types.ModuleType("pymobiledevice3.remote.core_device.configuration_service")
        cfg_mod.ConfigurationService = MagicMock(return_value=_async_cm(cfg))
        with patch.dict(sys.modules, {"pymobiledevice3.remote.core_device.configuration_service": cfg_mod}):
            res = await adapter_device.set_ios_style(SimpleNamespace(_rsd=object()), "dark")
        self.assertEqual(res, {"status": "ok", "style": "dark"})
        cfg.set_user_interface_style.assert_awaited_once_with("dark")

    async def test_set_ios_style_records_diagnostic_on_error(self):
        cfg_mod = types.ModuleType("pymobiledevice3.remote.core_device.configuration_service")
        cfg_mod.ConfigurationService = MagicMock(side_effect=RuntimeError("boom"))
        diag_mod = types.ModuleType("mirros.diagnostics")
        diag_mod.record_diagnostic_error = MagicMock()
        with patch.dict(sys.modules, {
            "pymobiledevice3.remote.core_device.configuration_service": cfg_mod,
            "mirros.diagnostics": diag_mod,
        }):
            res = await adapter_device.set_ios_style(SimpleNamespace(_rsd=object()), "light")
        self.assertEqual(res["status"], "error")
        diag_mod.record_diagnostic_error.assert_called_once_with("style_failed")

    async def test_set_device_text_size_validation(self):
        for bad in (None, 123, "", "huge", "LARGE"):
            with self.subTest(bad=bad):
                res = await adapter_device.set_device_text_size(SimpleNamespace(_rsd=object()), bad)
                self.assertEqual(res["status"], "error")

    async def test_set_device_text_size_success_and_error(self):
        cfg = SimpleNamespace(set_device_text_size=AsyncMock())
        cfg_mod = types.ModuleType("pymobiledevice3.remote.core_device.configuration_service")
        cfg_mod.ConfigurationService = MagicMock(return_value=_async_cm(cfg))
        with patch.dict(sys.modules, {"pymobiledevice3.remote.core_device.configuration_service": cfg_mod}):
            res = await adapter_device.set_device_text_size(SimpleNamespace(_rsd=object()), adapter_device.VALID_TEXT_SIZES[0])
        self.assertEqual(res, {"status": "ok", "size": adapter_device.VALID_TEXT_SIZES[0]})

        cfg_mod.ConfigurationService = MagicMock(side_effect=RuntimeError("nope"))
        diag_mod = types.ModuleType("mirros.diagnostics")
        diag_mod.record_diagnostic_error = MagicMock()
        with patch.dict(sys.modules, {
            "pymobiledevice3.remote.core_device.configuration_service": cfg_mod,
            "mirros.diagnostics": diag_mod,
        }):
            res = await adapter_device.set_device_text_size(SimpleNamespace(_rsd=object()), "large")
        self.assertEqual(res["status"], "error")
        diag_mod.record_diagnostic_error.assert_called_once_with("text_size_failed")


class TestLaunchAndListApps(unittest.IsolatedAsyncioTestCase):
    async def test_launch_device_app_rejects_invalid_bundle_ids(self):
        for bad in ("", "   ", "com.example app", "a" * 256, None):
            with self.subTest(bad=bad):
                res = await adapter_device.launch_device_app(SimpleNamespace(_rsd=object()), bad)
                self.assertEqual(res["status"], "error")

    async def test_launch_device_app_auto_pauses_media_for_sensor_apps(self):
        sensor_id = next(iter(adapter_device.SENSOR_BUNDLE_IDS))
        server = SimpleNamespace(_rsd=object(), _mirros_media_paused=False)
        app_svc = SimpleNamespace(launch_application=AsyncMock())
        app_mod = types.ModuleType("pymobiledevice3.remote.core_device.app_service")
        app_mod.AppServiceService = MagicMock(return_value=_async_cm(app_svc))

        async def fake_set_media(srv, paused, reason=""):
            srv._mirros_media_paused = paused

        with patch.dict(sys.modules, {"pymobiledevice3.remote.core_device.app_service": app_mod}), \
             patch("mirros.adapter_device.set_media_state", side_effect=fake_set_media) as mock_media:
            res = await adapter_device.launch_device_app(server, f"  {sensor_id}  ")

        self.assertEqual(res, {"status": "ok", "bundle_id": sensor_id, "media_paused": True})
        mock_media.assert_awaited_once_with(server, True, reason="auto_sensor")
        app_svc.launch_application.assert_awaited_once_with(sensor_id, kill_existing=False)

    async def test_launch_device_app_records_diagnostic_on_error(self):
        server = SimpleNamespace(_rsd=object(), _mirros_media_paused=False)
        app_mod = types.ModuleType("pymobiledevice3.remote.core_device.app_service")
        app_mod.AppServiceService = MagicMock(side_effect=RuntimeError("failed"))
        diag_mod = types.ModuleType("mirros.diagnostics")
        diag_mod.record_diagnostic_error = MagicMock()
        with patch.dict(sys.modules, {
            "pymobiledevice3.remote.core_device.app_service": app_mod,
            "mirros.diagnostics": diag_mod,
        }):
            res = await adapter_device.launch_device_app(server, "com.example.app")
        self.assertEqual(res["status"], "error")
        diag_mod.record_diagnostic_error.assert_called_once_with("app_launch_failed")

    async def test_list_device_apps_sorts_case_insensitively(self):
        svc = SimpleNamespace(get_apps=AsyncMock(return_value={
            "com.example.z": {"CFBundleDisplayName": "Zebra", "CFBundleShortVersionString": "1.2"},
            "com.example.a": {"CFBundleName": "apple", "CFBundleVersion": "9"},
            "com.example.m": {},
        }))
        mod = types.ModuleType("pymobiledevice3.services.installation_proxy")
        mod.InstallationProxyService = MagicMock(return_value=_async_cm(svc))
        with patch.dict(sys.modules, {"pymobiledevice3.services.installation_proxy": mod}):
            result = await adapter_device.list_device_apps(SimpleNamespace(_rsd=object()))
        self.assertEqual(result, [
            {"bundle_id": "com.example.a", "name": "apple", "version": "9"},
            {"bundle_id": "com.example.m", "name": "com.example.m", "version": ""},
            {"bundle_id": "com.example.z", "name": "Zebra", "version": "1.2"},
        ])


class TestIconCache(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_invalid_ids_and_missing_rsd(self):
        server = SimpleNamespace(_rsd=None)
        for bad in ("", "com.a b", "x" * 256, None):
            self.assertIsNone(await adapter_device.fetch_device_app_icon(server, bad))
        self.assertIsNone(await adapter_device.fetch_device_app_icon(server, "com.example.app"))

    async def test_caches_and_evicts_lru_entries(self):
        server = SimpleNamespace(_rsd=object())
        icon_service = SimpleNamespace(
            connect=AsyncMock(),
            close=AsyncMock(),
            fetch_icon=AsyncMock(return_value=SimpleNamespace(png_data=b"PNG")),
        )
        icon_mod = types.ModuleType("pymobiledevice3.remote.core_device.icon_service")
        icon_mod.IconService = MagicMock(return_value=icon_service)

        with patch.dict(sys.modules, {"pymobiledevice3.remote.core_device.icon_service": icon_mod}):
            # Pre-fill cache to max size
            server._mirros_icon_cache = OrderedDict((f"com.app.{i}", b"x") for i in range(adapter_device.ICON_CACHE_MAX_SIZE))
            # Touch first item so it becomes MRU
            hit = await adapter_device.fetch_device_app_icon(server, "com.app.0")
            self.assertEqual(hit, b"x")
            # Insert a new item; com.app.1 should be evicted, com.app.0 retained
            data = await adapter_device.fetch_device_app_icon(server, "com.app.new")
            self.assertEqual(data, b"PNG")
            self.assertEqual(len(server._mirros_icon_cache), adapter_device.ICON_CACHE_MAX_SIZE)
            self.assertIn("com.app.0", server._mirros_icon_cache)
            self.assertNotIn("com.app.1", server._mirros_icon_cache)
            self.assertIn("com.app.new", server._mirros_icon_cache)

    async def test_retries_once_and_closes_stale_service_on_rsd_change(self):
        rsd1, rsd2 = object(), object()
        stale_svc = SimpleNamespace(close=AsyncMock())
        server = SimpleNamespace(_rsd=rsd2, _mirros_icon_service=stale_svc, _mirros_icon_service_rsd=rsd1)

        new_svc = SimpleNamespace(
            connect=AsyncMock(),
            close=AsyncMock(),
            fetch_icon=AsyncMock(side_effect=[RuntimeError("transient"), SimpleNamespace(png_data=b"OK")]),
        )
        icon_mod = types.ModuleType("pymobiledevice3.remote.core_device.icon_service")
        icon_mod.IconService = MagicMock(return_value=new_svc)

        with patch.dict(sys.modules, {"pymobiledevice3.remote.core_device.icon_service": icon_mod}):
            data = await adapter_device.fetch_device_app_icon(server, "com.example.retry")
        self.assertEqual(data, b"OK")
        stale_svc.close.assert_awaited_once()
        new_svc.close.assert_awaited_once()
        self.assertEqual(new_svc.fetch_icon.await_count, 2)


class TestLockdownModelAndBattery(unittest.IsolatedAsyncioTestCase):
    def test_get_lockdown_client_precedence(self):
        a, b, c, d = SimpleNamespace(id="a"), SimpleNamespace(id="b"), SimpleNamespace(id="c"), SimpleNamespace(get_value=AsyncMock())
        self.assertIs(adapter_device.get_lockdown_client(SimpleNamespace(_lockdown=a, lockdown=b, _rsd=d)), a)
        self.assertIs(adapter_device.get_lockdown_client(SimpleNamespace(lockdown=b, _rsd=d)), b)
        self.assertIs(adapter_device.get_lockdown_client(SimpleNamespace(_rsd=SimpleNamespace(_lockdown=c, get_value=AsyncMock()))), c)
        self.assertIs(adapter_device.get_lockdown_client(SimpleNamespace(_rsd=d)), d)
        self.assertIsNone(adapter_device.get_lockdown_client(SimpleNamespace()))

    def test_product_type_to_name(self):
        self.assertEqual(adapter_device.product_type_to_name(""), "")
        lockdown_mod = types.ModuleType("pymobiledevice3.lockdown")
        lockdown_mod.IRECV_DEVICES = [SimpleNamespace(product_type="iPhone15,2", display_name="iPhone 14 Pro")]
        with patch.dict(sys.modules, {"pymobiledevice3.lockdown": lockdown_mod}):
            self.assertEqual(adapter_device.product_type_to_name("iPhone15,2"), "iPhone 14 Pro")
            self.assertEqual(adapter_device.product_type_to_name("Unknown99,1"), "Unknown99,1")

    async def test_get_device_model_caching_and_lookup(self):
        cached = SimpleNamespace(_mirros_device_model="Cached Phone")
        self.assertEqual(await adapter_device.get_device_model(cached), "Cached Phone")

        with_display = SimpleNamespace(_lockdown=SimpleNamespace(display_name="iPhone 15"))
        self.assertEqual(await adapter_device.get_device_model(with_display), "iPhone 15")
        self.assertEqual(with_display._mirros_device_model, "iPhone 15")

        lockdown = SimpleNamespace(all_values={}, get_value=AsyncMock(return_value="iPhone16,1"))
        server = SimpleNamespace(_lockdown=lockdown)
        with patch("mirros.adapter_device.product_type_to_name", return_value="iPhone 15 Pro"):
            self.assertEqual(await adapter_device.get_device_model(server), "iPhone 15 Pro")
        self.assertEqual(server._mirros_product_type, "iPhone16,1")
        self.assertEqual(await adapter_device.get_device_model(SimpleNamespace()), "")

    async def test_get_battery_info_fallback_normalization_and_cache(self):
        fallback = {"capacity": None, "charging": False, "connected": False}
        self.assertEqual(await adapter_device.get_battery_info(SimpleNamespace()), fallback)

        lockdown = SimpleNamespace(get_value=AsyncMock(return_value={
            "BatteryCurrentCapacity": 82,
            "BatteryIsCharging": True,
            "ExternalConnected": True,
        }))
        server = SimpleNamespace(_lockdown=lockdown)

        clock = [100.0]
        with patch("mirros.adapter_device.time.monotonic", side_effect=lambda: clock[0]):
            first = await adapter_device.get_battery_info(server)
            clock[0] = 110.0
            second = await adapter_device.get_battery_info(server)
            clock[0] = 120.0
            lockdown.get_value.return_value = "not-a-dict"
            third = await adapter_device.get_battery_info(server)

        self.assertEqual(first, {"capacity": 82, "charging": True, "connected": True})
        self.assertEqual(second, first)
        self.assertEqual(third, fallback)
        self.assertEqual(lockdown.get_value.await_count, 2)


class TestOrientationAndClosers(unittest.IsolatedAsyncioTestCase):
    async def test_read_orientation_uses_cache_when_monitor_or_aod_or_paused(self):
        for attrs in (
            {"_mirros_display_monitor_active": True, "_mirros_last_orientation": "landscapeLeft"},
            {"_mirros_display_mode": "aod", "_mirros_last_orientation": "portraitUpsideDown"},
            {"_mirros_media_paused": True, "_mirros_last_orientation": "landscapeRight"},
        ):
            server = SimpleNamespace(**attrs)
            self.assertEqual(await adapter_device.read_orientation(server), attrs["_mirros_last_orientation"])

    async def test_read_orientation_maps_value_and_retries(self):
        svc = SimpleNamespace(
            connect=AsyncMock(),
            close=AsyncMock(),
            get_interface_orientation=AsyncMock(side_effect=[RuntimeError("blip"), 3]),
        )
        sb_mod = types.ModuleType("pymobiledevice3.services.springboard")
        sb_mod.SpringBoardServicesService = MagicMock(return_value=svc)
        server = SimpleNamespace(_rsd=object())
        with patch.dict(sys.modules, {"pymobiledevice3.services.springboard": sb_mod}):
            result = await adapter_device.read_orientation(server)
        self.assertEqual(result, "landscapeLeft")
        self.assertEqual(server._mirros_last_orientation, "landscapeLeft")
        svc.close.assert_awaited_once()

    async def test_close_helpers_swallow_errors_and_clear_state(self):
        broken = SimpleNamespace(close=AsyncMock(side_effect=RuntimeError("close error")))
        server = SimpleNamespace(
            _mirros_springboard=broken,
            _mirros_springboard_rsd=object(),
            _mirros_icon_service=broken,
            _mirros_icon_service_rsd=object(),
        )
        await adapter_device.close_orientation(server)
        await adapter_device.close_icon_service(server)
        self.assertIsNone(server._mirros_springboard)
        self.assertIsNone(server._mirros_springboard_rsd)
        self.assertIsNone(server._mirros_icon_service)
        self.assertIsNone(server._mirros_icon_service_rsd)


if __name__ == "__main__":
    unittest.main()
