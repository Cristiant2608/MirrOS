import asyncio
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from mirros import wifi_tunnel


class TestWifiDiagnostics(unittest.TestCase):
    def test_returns_copy_of_status(self):
        orig = dict(wifi_tunnel._wifi_status)
        try:
            wifi_tunnel._wifi_status = {"status": "found", "device_count": 1}
            snapshot = wifi_tunnel.wifi_diagnostics()
            snapshot["status"] = "mutated"
            self.assertEqual(wifi_tunnel._wifi_status["status"], "found")
        finally:
            wifi_tunnel._wifi_status = orig


class TestDnssdParsing(unittest.TestCase):
    def test_parse_dnssd_instances_deduplicates(self):
        output = "\n".join([
            "Browsing for _remotepairing._tcp.local.",
            "10:00:00.000  Add  3  12 local.  _remotepairing._tcp.  DeviceA",
            "10:00:00.001  Add  2  12 local.  _remotepairing._tcp.  DeviceA",
            "10:00:00.002  Add  2  12 local.  _remotepairing._tcp.  DeviceB",
            "10:00:00.003  Rmv  0  12 local.  _remotepairing._tcp.  DeviceC",
        ])
        self.assertEqual(wifi_tunnel._parse_dnssd_instances(output), ["DeviceA", "DeviceB"])

    def test_parse_dnssd_instances_empty(self):
        self.assertEqual(wifi_tunnel._parse_dnssd_instances(""), [])

    def test_parse_dnssd_lookup_valid(self):
        output = "\n".join([
            "Lookup DeviceA._remotepairing._tcp.local.",
            "DeviceA._remotepairing._tcp.local. can be reached at iphone.local.:49152 (interface 12)",
            " authTag=abc123 identifier=UDID-123 extra=val",
        ])
        self.assertEqual(
            wifi_tunnel._parse_dnssd_lookup(output),
            ("iphone.local", 49152, {"authTag": "abc123", "identifier": "UDID-123", "extra": "val"}),
        )

    def test_parse_dnssd_lookup_without_reach_returns_none(self):
        self.assertIsNone(wifi_tunnel._parse_dnssd_lookup("authTag=abc123 identifier=UDID-123"))
        self.assertIsNone(wifi_tunnel._parse_dnssd_lookup(""))


class TestPickPreferredService(unittest.TestCase):
    def test_prefers_ipv4_over_ipv6(self):
        ipv6 = SimpleNamespace(hostname="fe80::1%en0", port=49152)
        ipv4 = SimpleNamespace(hostname="192.168.1.42", port=49152)
        self.assertIs(wifi_tunnel._pick_preferred_service([ipv6, ipv4]), ipv4)

    def test_falls_back_to_first_when_only_ipv6(self):
        first = SimpleNamespace(hostname="fe80::1%en0", port=49152)
        second = SimpleNamespace(hostname="fe80::2%en0", port=49153)
        self.assertIs(wifi_tunnel._pick_preferred_service([first, second]), first)

    def test_handles_empty_hostname(self):
        first = SimpleNamespace(hostname="", port=1)
        second = SimpleNamespace(hostname="10.0.0.5", port=2)
        self.assertIs(wifi_tunnel._pick_preferred_service([first, second]), second)


class TestVerifyWifiEndpoint(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_invalid_hosts_and_ports(self):
        invalid_cases = [
            ("127.0.0.1", 49152),
            ("::1", 49152),
            ("8.8.8.8", 49152),
            ("224.0.0.1", 49152),
            ("0.0.0.0", 49152),
            ("192.168.1.10", 0),
            ("192.168.1.10", -5),
            ("192.168.1.10", 65536),
            ("not-an-ip", 49152),
        ]
        for host, port in invalid_cases:
            with self.subTest(host=host, port=port):
                with self.assertRaises(ValueError):
                    await wifi_tunnel.verify_wifi_endpoint(host, port)

    async def test_accepts_private_endpoint_and_closes_provider(self):
        fake_provider = SimpleNamespace(service=SimpleNamespace(close=AsyncMock()))
        fake_userspace = types.ModuleType("pymobiledevice3.remote.userspace_tunnel")
        fake_userspace._resolve_remotepairing_record = MagicMock(return_value="UDID-1")
        fake_userspace._create_remotepairing_tunnel_provider = AsyncMock(return_value=fake_provider)

        import contextlib
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(sys.modules, {"pymobiledevice3.remote.userspace_tunnel": fake_userspace}))
            remote_pkg = sys.modules.get("pymobiledevice3.remote")
            if remote_pkg is not None:
                stack.enter_context(patch.object(remote_pkg, "userspace_tunnel", fake_userspace, create=True))
            result = await wifi_tunnel.verify_wifi_endpoint("192.168.1.25", 49152, udid="UDID-1")

        self.assertEqual(
            result,
            {
                "udid": "UDID-1",
                "hostname": "192.168.1.25",
                "port": 49152,
                "connection": "Wi-Fi",
                "name": "iPhone (Wi-Fi)",
                "paired": True,
            },
        )
        fake_userspace._resolve_remotepairing_record.assert_called_once_with("UDID-1", browse=False)
        fake_userspace._create_remotepairing_tunnel_provider.assert_awaited_once_with("UDID-1", ("192.168.1.25", 49152))
        fake_provider.service.close.assert_awaited_once()


class TestWindowsDnssdGuards(unittest.IsolatedAsyncioTestCase):
    async def test_run_dnssd_capture_returns_empty_when_binary_missing(self):
        with patch("mirros.wifi_tunnel.shutil.which", return_value=None):
            self.assertEqual(await wifi_tunnel._run_dnssd_capture(["-B"], timeout=0.1), "")

    async def test_browse_windows_dnssd_returns_empty_on_non_win32(self):
        with patch("mirros.wifi_tunnel.sys.platform", "linux"):
            self.assertEqual(await wifi_tunnel._browse_remotepairing_windows_dnssd({"u": b"0" * 16}), {})

    async def test_browse_windows_dnssd_returns_empty_when_binary_missing(self):
        with patch("mirros.wifi_tunnel.sys.platform", "win32"), patch("mirros.wifi_tunnel.shutil.which", return_value=None):
            self.assertEqual(await wifi_tunnel._browse_remotepairing_windows_dnssd({"u": b"0" * 16}), {})


class TestPatchSrptools(unittest.TestCase):
    def test_decodes_hex_bytes_of_double_hash_length_and_falls_back(self):
        received = []

        class FakeSRPClientSession:
            def __init__(self):
                self._key_proof_hash = b"\x01\x02\x03\x04"

            def verify_proof(self, key_proof, *, base64: bool = False) -> bool:
                received.append((key_proof, base64))
                return True

        fake_srp_mod = types.ModuleType("srptools")
        fake_srp_mod.SRPClientSession = FakeSRPClientSession

        orig_patched = wifi_tunnel._srp_patched
        try:
            wifi_tunnel._srp_patched = False
            with patch.dict(sys.modules, {"srptools": fake_srp_mod}):
                wifi_tunnel.patch_srptools_verify_proof()
                # Second call is a no-op
                wifi_tunnel.patch_srptools_verify_proof()

            session = FakeSRPClientSession()
            self.assertTrue(session.verify_proof(b"01020304", base64=True))
            self.assertTrue(session.verify_proof(b"\xff" * 8))
            self.assertTrue(session.verify_proof(b"short"))
            self.assertEqual(received, [("01020304", True), (b"\xff" * 8, False), (b"short", False)])
        finally:
            wifi_tunnel._srp_patched = orig_patched


class TestDiscoverRemotePairingDevices(unittest.IsolatedAsyncioTestCase):
    async def test_groups_prefers_ipv4_closes_services_and_updates_diagnostics(self):
        orig_status = dict(wifi_tunnel._wifi_status)
        svc_v6 = SimpleNamespace(remote_identifier="UDID-A", hostname="fe80::1%en0", port=5000, close=AsyncMock())
        svc_v4 = SimpleNamespace(remote_identifier="UDID-A", hostname="192.168.1.10", port=5001, close=AsyncMock())
        svc_no_id = SimpleNamespace(remote_identifier=None, hostname="192.168.1.99", port=5002, close=AsyncMock())

        try:
            with patch("mirros.wifi_tunnel.get_paired_wifi_services", new=AsyncMock(return_value=[svc_v6, svc_v4, svc_no_id])):
                result = await wifi_tunnel.discover_remote_pairing_devices()

            self.assertEqual(result, [{"udid": "UDID-A", "hostname": "192.168.1.10", "port": 5001, "connection": "Wi-Fi"}])
            self.assertEqual(wifi_tunnel.wifi_diagnostics()["status"], "found")
            self.assertEqual(wifi_tunnel.wifi_diagnostics()["device_count"], 1)
            svc_v6.close.assert_awaited_once()
            svc_v4.close.assert_awaited_once()
            svc_no_id.close.assert_awaited_once()
        finally:
            wifi_tunnel._wifi_status = orig_status

    async def test_not_found_diagnostics(self):
        orig_status = dict(wifi_tunnel._wifi_status)
        try:
            with patch("mirros.wifi_tunnel.get_paired_wifi_services", new=AsyncMock(return_value=[])):
                result = await wifi_tunnel.discover_remote_pairing_devices()
            self.assertEqual(result, [])
            self.assertEqual(wifi_tunnel.wifi_diagnostics()["status"], "not_found")
        finally:
            wifi_tunnel._wifi_status = orig_status

    async def test_timeout_and_failure_diagnostics(self):
        orig_status = dict(wifi_tunnel._wifi_status)
        try:
            with patch("mirros.wifi_tunnel.get_paired_wifi_services", new=AsyncMock(side_effect=asyncio.TimeoutError())):
                with self.assertRaises(asyncio.TimeoutError):
                    await wifi_tunnel.discover_remote_pairing_devices()
            self.assertEqual(wifi_tunnel.wifi_diagnostics()["status"], "timeout")

            with patch("mirros.wifi_tunnel.get_paired_wifi_services", new=AsyncMock(side_effect=RuntimeError("boom"))):
                with self.assertRaises(RuntimeError):
                    await wifi_tunnel.discover_remote_pairing_devices()
            self.assertEqual(wifi_tunnel.wifi_diagnostics()["status"], "failed")
        finally:
            wifi_tunnel._wifi_status = orig_status


class TestInstallWifiUserspaceFallback(unittest.IsolatedAsyncioTestCase):
    def _make_fake_modules(self):
        class DeviceNotFoundError(Exception):
            pass

        class NoDeviceConnectedError(Exception):
            pass

        class ConnectionFailedToUsbmuxdError(Exception):
            pass

        class UserspaceTunnelUnavailableError(Exception):
            pass

        fake_exc = types.ModuleType("pymobiledevice3.exceptions")
        fake_exc.DeviceNotFoundError = DeviceNotFoundError
        fake_exc.NoDeviceConnectedError = NoDeviceConnectedError
        fake_exc.ConnectionFailedToUsbmuxdError = ConnectionFailedToUsbmuxdError

        fake_userspace = types.ModuleType("pymobiledevice3.remote.userspace_tunnel")
        fake_userspace.UserspaceTunnelUnavailableError = UserspaceTunnelUnavailableError
        fake_userspace.create_using_usbmux = MagicMock(name="create_using_usbmux")
        fake_userspace._create_no_root_tunnel_provider = AsyncMock(return_value="usb-provider")
        fake_userspace._create_remotepairing_tunnel_provider = AsyncMock(return_value="wifi-provider")
        return fake_exc, fake_userspace

    async def test_usb_only_disables_fallback_and_pins_connection_type(self):
        import contextlib
        fake_exc, fake_userspace = self._make_fake_modules()
        orig_flag = wifi_tunnel._tunnel_patched
        try:
            wifi_tunnel._tunnel_patched = False
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.dict(sys.modules, {
                    "pymobiledevice3.exceptions": fake_exc,
                    "pymobiledevice3.remote.userspace_tunnel": fake_userspace,
                }))
                remote_pkg = sys.modules.get("pymobiledevice3.remote")
                if remote_pkg is not None:
                    stack.enter_context(patch.object(remote_pkg, "userspace_tunnel", fake_userspace, create=True))
                stack.enter_context(patch("mirros.wifi_tunnel.patch_srptools_verify_proof"))
                orig_provider = fake_userspace._create_no_root_tunnel_provider
                wifi_tunnel.install_wifi_userspace_fallback(usb_only=True)
                res = await fake_userspace._create_no_root_tunnel_provider("UDID-1", False, remotepairing_fallback=True)
            self.assertEqual(res, "usb-provider")
            orig_provider.assert_awaited_once_with("UDID-1", False, remotepairing_fallback=False)
            self.assertEqual(fake_userspace.create_using_usbmux.keywords, {"connection_type": "USB"})
        finally:
            wifi_tunnel._tunnel_patched = orig_flag

    async def test_fallback_respects_remotepairing_flag(self):
        import contextlib
        fake_exc, fake_userspace = self._make_fake_modules()
        fake_userspace._create_no_root_tunnel_provider = AsyncMock(side_effect=fake_exc.DeviceNotFoundError("no usb"))
        orig_flag = wifi_tunnel._tunnel_patched
        try:
            wifi_tunnel._tunnel_patched = False
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.dict(sys.modules, {
                    "pymobiledevice3.exceptions": fake_exc,
                    "pymobiledevice3.remote.userspace_tunnel": fake_userspace,
                }))
                remote_pkg = sys.modules.get("pymobiledevice3.remote")
                if remote_pkg is not None:
                    stack.enter_context(patch.object(remote_pkg, "userspace_tunnel", fake_userspace, create=True))
                stack.enter_context(patch("mirros.wifi_tunnel.patch_srptools_verify_proof"))
                wifi_tunnel.install_wifi_userspace_fallback(usb_only=False)
                res = await fake_userspace._create_no_root_tunnel_provider("UDID-2", True, remotepairing_fallback=True)
                self.assertEqual(res, "wifi-provider")
                fake_userspace._create_remotepairing_tunnel_provider.assert_awaited_once_with("UDID-2")

                with self.assertRaises(fake_exc.DeviceNotFoundError):
                    await fake_userspace._create_no_root_tunnel_provider("UDID-2", True, remotepairing_fallback=False)
        finally:
            wifi_tunnel._tunnel_patched = orig_flag


if __name__ == "__main__":
    unittest.main()
