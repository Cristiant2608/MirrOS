import io
import json
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.error import URLError

from mirros import apps


def _make_fake_response(payload: dict):
    resp = MagicMock()
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestListAppsCli(unittest.TestCase):
    def _run_with_stubs(self, *, usbmux_ok=True, devices=None, devices_exc=None, apps_data=None, apps_exc=None, udid=None):
        fake_device_mod = types.ModuleType("mirros.device")
        fake_device_mod.check_usbmuxd_socket = MagicMock(return_value=usbmux_ok)
        if devices_exc is not None:
            fake_device_mod.list_connected_devices = MagicMock(side_effect=devices_exc)
        else:
            fake_device_mod.list_connected_devices = MagicMock(return_value=[] if devices is None else devices)

        mock_lockdown = MagicMock()
        mock_lockdown.__aenter__ = AsyncMock(return_value=mock_lockdown)
        mock_lockdown.__aexit__ = AsyncMock(return_value=False)

        mock_service = MagicMock()
        mock_service.__aenter__ = AsyncMock(return_value=mock_service)
        mock_service.__aexit__ = AsyncMock(return_value=False)
        if apps_exc is not None:
            mock_service.get_apps = AsyncMock(side_effect=apps_exc)
        else:
            mock_service.get_apps = AsyncMock(return_value={} if apps_data is None else apps_data)

        fake_lockdown_mod = types.ModuleType("pymobiledevice3.lockdown")
        fake_lockdown_mod.create_using_usbmux = AsyncMock(return_value=mock_lockdown)

        fake_install_mod = types.ModuleType("pymobiledevice3.services.installation_proxy")
        fake_install_mod.InstallationProxyService = MagicMock(return_value=mock_service)

        fake_modules = {
            "mirros.device": fake_device_mod,
            "pymobiledevice3.lockdown": fake_lockdown_mod,
            "pymobiledevice3.services.installation_proxy": fake_install_mod,
        }
        buf = io.StringIO()
        with patch.dict(sys.modules, fake_modules), redirect_stdout(buf):
            code = apps.list_apps_cli(udid=udid)
        return code, buf.getvalue(), fake_lockdown_mod.create_using_usbmux

    def test_usbmuxd_unavailable_returns_error(self):
        code, output, _ = self._run_with_stubs(usbmux_ok=False)
        self.assertEqual(code, 1)
        self.assertIn("usbmuxd", output)

    def test_usb_query_error_returns_error(self):
        code, output, _ = self._run_with_stubs(devices_exc=RuntimeError("boom"))
        self.assertEqual(code, 1)
        self.assertIn("RuntimeError", output)

    def test_no_devices_returns_error(self):
        code, output, _ = self._run_with_stubs(devices=[])
        self.assertEqual(code, 1)
        self.assertIn("No iPhone detected", output)

    def test_missing_requested_udid_returns_error(self):
        code, output, _ = self._run_with_stubs(devices=["dev-1"], udid="dev-2")
        self.assertEqual(code, 1)
        self.assertIn("dev-2 not found", output)
        self.assertIn("dev-1", output)

    def test_multiple_devices_without_udid_returns_error(self):
        code, output, _ = self._run_with_stubs(devices=["dev-1", "dev-2"])
        self.assertEqual(code, 1)
        self.assertIn("Multiple devices found", output)

    def test_empty_apps_returns_zero(self):
        code, output, create_mux = self._run_with_stubs(devices=["dev-1"], apps_data={})
        self.assertEqual(code, 0)
        self.assertIn("No user applications found", output)
        create_mux.assert_awaited_once_with(serial="dev-1")

    def test_sorts_and_formats_apps(self):
        apps_data = {
            "com.example.zeta": {"CFBundleDisplayName": "Zeta", "CFBundleShortVersionString": "2.1"},
            "com.example.alpha": {"CFBundleName": "alpha", "CFBundleVersion": "42"},
            "com.example.beta": {},
        }
        code, output, create_mux = self._run_with_stubs(
            devices=["dev-1", "dev-2"],
            udid="dev-2",
            apps_data=apps_data,
        )
        self.assertEqual(code, 0)
        create_mux.assert_awaited_once_with(serial="dev-2")
        self.assertIn("3 applications found", output)
        idx_alpha = output.index("alpha (v42)")
        idx_beta = output.index("com.example.beta")
        idx_zeta = output.index("Zeta (v2.1)")
        self.assertLess(idx_alpha, idx_beta)
        self.assertLess(idx_beta, idx_zeta)

    def test_fetch_exception_returns_error(self):
        code, output, _ = self._run_with_stubs(devices=["dev-1"], apps_exc=RuntimeError("timeout"))
        self.assertEqual(code, 1)
        self.assertIn("timeout", output)


class TestAppSwitcherCli(unittest.TestCase):
    def test_success_default_port_and_method(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", return_value=_make_fake_response({"status": "ok"})) as mock_open, redirect_stdout(buf):
            code = apps.app_switcher_cli()
        self.assertEqual(code, 0)
        req = mock_open.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:8080/app-switcher")
        self.assertIn("gesture", buf.getvalue())

    def test_success_custom_port_and_method(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", return_value=_make_fake_response({"status": "ok", "method": "hid"})) as mock_open, redirect_stdout(buf):
            code = apps.app_switcher_cli(port=9191)
        self.assertEqual(code, 0)
        req = mock_open.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:9191/app-switcher")
        self.assertIn("hid", buf.getvalue())

    def test_error_status_returns_one(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", return_value=_make_fake_response({"status": "error", "message": "busy"})), redirect_stdout(buf):
            code = apps.app_switcher_cli(port=8081)
        self.assertEqual(code, 1)
        self.assertIn("busy", buf.getvalue())

    def test_network_error_returns_one(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", side_effect=URLError("refused")), redirect_stdout(buf):
            code = apps.app_switcher_cli(port=8082)
        self.assertEqual(code, 1)
        self.assertIn("8082", buf.getvalue())


class TestLaunchAppCli(unittest.TestCase):
    def test_success_strips_bundle_id_and_uses_custom_port(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", return_value=_make_fake_response({"status": "ok", "bundle_id": "com.apple.mobilesafari"})) as mock_open, redirect_stdout(buf):
            code = apps.launch_app_cli("  com.apple.mobilesafari  ", port=8899)
        self.assertEqual(code, 0)
        req = mock_open.call_args.args[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:8899/apps/launch")
        self.assertEqual(json.loads(req.data.decode("utf-8")), {"bundle_id": "com.apple.mobilesafari"})
        self.assertIn("com.apple.mobilesafari", buf.getvalue())

    def test_error_status_returns_one(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", return_value=_make_fake_response({"status": "error", "message": "not installed"})), redirect_stdout(buf):
            code = apps.launch_app_cli("com.example.missing")
        self.assertEqual(code, 1)
        self.assertIn("not installed", buf.getvalue())

    def test_network_error_returns_one(self):
        buf = io.StringIO()
        with patch("mirros.apps.urlopen", side_effect=URLError("down")), redirect_stdout(buf):
            code = apps.launch_app_cli("com.example.app", port=9000)
        self.assertEqual(code, 1)
        self.assertIn("9000", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
