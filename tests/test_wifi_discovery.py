"""Unit tests for opt-in local Wi-Fi discovery, Wi-Fi pairing enablement, and CLI flags."""

import asyncio
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros.cli import main
from mirros.device import (
    enable_wifi_cli,
    enable_wifi_connections,
    inspect_connected_devices,
    inspect_device,
    list_connected_devices,
)
from mirros.runner import run_mirros


class WifiDiscoveryTests(unittest.TestCase):
    def test_address_probe_prefers_ipv4_before_ipv6_and_closes_discovery_connection(self):
        from mirros.wifi_tunnel import discover_remote_pairing_devices
        ipv6 = SimpleNamespace(full_ip='fe80::1%12')
        ipv4 = SimpleNamespace(full_ip='192.0.2.1')
        answer = SimpleNamespace(addresses=[ipv6, ipv4], port=49152)
        service = SimpleNamespace(connect=AsyncMock(), close=AsyncMock(), hostname=ipv4.full_ip,
                                  remote_identifier='target', port=49152)

        async def browse(**kwargs):
            yield answer

        with patch('pymobiledevice3.remote.tunnel_service.iter_remote_pair_records_by_identifier', return_value=[
            ('target', None, {'peer_alt_irk': b'a' * 16})]), \
             patch('pymobiledevice3.bonjour.iter_browse_remotepairing', browse), \
             patch('pymobiledevice3.remote.tunnel_service._match_remote_pair_record', return_value='target'), \
             patch('pymobiledevice3.remote.tunnel_service.RemotePairingTunnelService', return_value=service) as create:
            result = asyncio.run(discover_remote_pairing_devices('target'))
        create.assert_called_once_with('target', ipv4.full_ip, 49152)
        service.connect.assert_awaited_once_with(autopair=False)
        service.close.assert_awaited_once()
        self.assertEqual(result[0]['udid'], 'target')

    def test_failed_ipv4_connection_is_closed_before_ipv6_fallback(self):
        from mirros.wifi_tunnel import get_paired_wifi_services
        failed = SimpleNamespace(connect=AsyncMock(side_effect=OSError('offline')), close=AsyncMock())
        connected = SimpleNamespace(connect=AsyncMock(), close=AsyncMock())

        async def browse(**kwargs):
            yield SimpleNamespace(addresses=[SimpleNamespace(full_ip='fe80::1%12'),
                                             SimpleNamespace(full_ip='192.0.2.1')], port=49152)

        with patch('pymobiledevice3.remote.tunnel_service.iter_remote_pair_records_by_identifier', return_value=[
            ('target', None, {'peer_alt_irk': b'a' * 16})]), \
             patch('pymobiledevice3.bonjour.iter_browse_remotepairing', browse), \
             patch('pymobiledevice3.remote.tunnel_service._match_remote_pair_record', return_value='target'), \
             patch('pymobiledevice3.remote.tunnel_service.RemotePairingTunnelService', side_effect=[failed, connected]):
            result = asyncio.run(get_paired_wifi_services('target'))
        self.assertEqual(result, [connected])
        failed.close.assert_awaited_once()
        connected.close.assert_not_awaited()

    def test_remote_pairing_failure_is_not_reported_as_wifi_ready(self):
        lockdown = SimpleNamespace(paired=True, set_enable_wifi_connections=AsyncMock())
        ctx = AsyncMock()
        ctx.__aenter__.return_value = lockdown
        with patch('pymobiledevice3.lockdown.create_using_usbmux', new=AsyncMock(return_value=ctx)), \
             patch('mirros.wifi_tunnel.pair_remote_wifi_over_usb', new=AsyncMock(side_effect=TimeoutError('fixture'))):
            with self.assertRaises(TimeoutError):
                asyncio.run(enable_wifi_connections('usb-fixture'))


    def test_list_connected_devices_default_ignores_network_devices(self):
        devices = [
            SimpleNamespace(serial="usb-1", connection_type="USB"),
            SimpleNamespace(serial="wifi-1", connection_type="Network"),
        ]
        with patch("pymobiledevice3.usbmux.list_devices", new=AsyncMock(return_value=devices)):
            self.assertEqual(list_connected_devices(), ["usb-1"])

    def test_list_connected_devices_include_wifi_returns_network_and_deduplicates_preferring_usb(self):
        devices = [
            SimpleNamespace(serial="shared-1", connection_type="Network"),
            SimpleNamespace(serial="wifi-only", connection_type="Network"),
            SimpleNamespace(serial="shared-1", connection_type="USB"),
            SimpleNamespace(serial="usb-only", connection_type="USB"),
            SimpleNamespace(serial="usb-only", connection_type="Network"),
        ]
        with patch("pymobiledevice3.usbmux.list_devices", new=AsyncMock(return_value=devices)), \
             patch("mirros.wifi_tunnel.discover_remote_pairing_devices", new=AsyncMock(return_value=[])):
            result = list_connected_devices(include_wifi=True)
        self.assertEqual(result, ["shared-1", "wifi-only", "usb-only"])

    def test_inspect_connected_devices_default_stays_usb_only(self):
        devices = [
            SimpleNamespace(serial="usb-1", connection_type="USB"),
            SimpleNamespace(serial="wifi-1", connection_type="Network"),
        ]
        lockdown = SimpleNamespace(
            paired=True,
            all_values={"DeviceName": "USB iPhone"},
            product_version="18.1",
            has_developer_mode=False,
        )
        ctx = AsyncMock()
        ctx.__aenter__.return_value = lockdown
        with patch("pymobiledevice3.usbmux.list_devices", new=AsyncMock(return_value=devices)), \
             patch("pymobiledevice3.lockdown.create_using_usbmux", new=AsyncMock(return_value=ctx)) as create_mock:
            infos = asyncio.run(inspect_connected_devices(reveal_developer_mode=False))
        self.assertEqual(len(infos), 1)
        self.assertEqual(infos[0]["udid"], "usb-1")
        self.assertEqual(infos[0]["connection_type"], "USB")
        create_mock.assert_awaited_once_with(serial="usb-1", autopair=False, connection_type="USB")

    def test_inspect_connected_devices_include_wifi_preserves_connection_type_and_prefers_usb(self):
        devices = [
            SimpleNamespace(serial="dup-1", connection_type="Network"),
            SimpleNamespace(serial="wifi-only", connection_type="Network"),
            SimpleNamespace(serial="dup-1", connection_type="USB"),
        ]

        async def fake_create(**kwargs):
            serial = kwargs["serial"]
            lockdown = SimpleNamespace(
                paired=True,
                all_values={"DeviceName": f"Phone {serial}"},
                product_version="18.2",
                has_developer_mode=False,
            )
            ctx = AsyncMock()
            ctx.__aenter__.return_value = lockdown
            return ctx

        with patch("pymobiledevice3.usbmux.list_devices", new=AsyncMock(return_value=devices)), \
             patch("pymobiledevice3.lockdown.create_using_usbmux", new=AsyncMock(side_effect=fake_create)) as create_mock, \
             patch("mirros.wifi_tunnel.discover_remote_pairing_devices", new=AsyncMock(return_value=[])):
            infos = asyncio.run(inspect_connected_devices(reveal_developer_mode=False, include_wifi=True))

        self.assertEqual(len(infos), 2)
        by_udid = {info["udid"]: info for info in infos}
        self.assertEqual(by_udid["dup-1"]["connection_type"], "USB")
        self.assertEqual(by_udid["wifi-only"]["connection_type"], "Network")

        calls = create_mock.await_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].kwargs, {"serial": "dup-1", "autopair": False, "connection_type": "USB"})
        self.assertEqual(calls[1].kwargs, {"serial": "wifi-only", "autopair": False, "connection_type": "Network"})

    def test_inspect_device_records_connection_type_for_network(self):
        lockdown = SimpleNamespace(
            paired=True,
            all_values={"DeviceName": "Wi-Fi iPhone"},
            product_version="18.0",
            has_developer_mode=False,
        )
        ctx = AsyncMock()
        ctx.__aenter__.return_value = lockdown
        with patch("pymobiledevice3.lockdown.create_using_usbmux", new=AsyncMock(return_value=ctx)) as create_mock:
            info = asyncio.run(inspect_device("wifi-udid", reveal_developer_mode=False, connection_type="Network"))
        self.assertEqual(info["connection_type"], "Network")
        self.assertEqual(info["name"], "Wi-Fi iPhone")
        create_mock.assert_awaited_once_with(serial="wifi-udid", autopair=False, connection_type="Network")

    def test_enable_wifi_connections_invokes_set_enable_wifi_connections_true(self):
        lockdown = SimpleNamespace(
            paired=True,
            set_enable_wifi_connections=AsyncMock(),
        )
        ctx = AsyncMock()
        ctx.__aenter__.return_value = lockdown
        with patch("pymobiledevice3.lockdown.create_using_usbmux", new=AsyncMock(return_value=ctx)) as create_mock, \
             patch("mirros.wifi_tunnel.pair_remote_wifi_over_usb", new=AsyncMock(return_value=True)) as pair:
            ok = asyncio.run(enable_wifi_connections("usb-udid"))
            pair.assert_awaited_once_with(lockdown)
        self.assertTrue(ok)
        create_mock.assert_awaited_once_with(serial="usb-udid", autopair=False, connection_type="USB")
        lockdown.set_enable_wifi_connections.assert_awaited_once_with(True)

    def test_enable_wifi_connections_returns_false_when_unpaired(self):
        lockdown = SimpleNamespace(
            paired=False,
            set_enable_wifi_connections=AsyncMock(),
        )
        ctx = AsyncMock()
        ctx.__aenter__.return_value = lockdown
        with patch("pymobiledevice3.lockdown.create_using_usbmux", new=AsyncMock(return_value=ctx)):
            ok = asyncio.run(enable_wifi_connections("unpaired-udid"))
        self.assertFalse(ok)
        lockdown.set_enable_wifi_connections.assert_not_awaited()

    def test_enable_wifi_cli_enables_single_usb_device(self):
        with patch("mirros.device.check_usbmuxd_socket", return_value=True), \
             patch("mirros.device.list_connected_devices", return_value=["usb-1"]), \
             patch("mirros.device.enable_wifi_connections", new=AsyncMock(return_value=True)) as enable_mock, \
             patch("builtins.print"):
            self.assertEqual(enable_wifi_cli(), 0)
            enable_mock.assert_awaited_once_with("usb-1")

    def test_enable_wifi_cli_rejects_multiple_devices_without_udid(self):
        with patch("mirros.device.check_usbmuxd_socket", return_value=True), \
             patch("mirros.device.list_connected_devices", return_value=["usb-1", "usb-2"]), \
             patch("builtins.print") as mock_print:
            self.assertEqual(enable_wifi_cli(), 1)
            printed = " ".join(str(c.args[0]) for c in mock_print.call_args_list if c.args)
            self.assertIn("--udid", printed)


class WifiCliAndRunnerTests(unittest.TestCase):
    def test_cli_wifi_flag_passes_include_wifi_to_runner(self):
        with patch.object(sys, "argv", ["mirros", "--wifi"]), \
             patch("mirros.cli.run_mirros", return_value=0) as mock_runner, \
             patch("sys.exit") as mock_exit:
            main()
            mock_runner.assert_called_once()
            self.assertTrue(mock_runner.call_args.kwargs["include_wifi"])
            mock_exit.assert_called_once_with(0)

    def test_cli_default_include_wifi_is_false(self):
        with patch.object(sys, "argv", ["mirros"]), \
             patch("mirros.cli.run_mirros", return_value=0) as mock_runner, \
             patch("sys.exit") as mock_exit:
            main()
            mock_runner.assert_called_once()
            self.assertFalse(mock_runner.call_args.kwargs["include_wifi"])
            mock_exit.assert_called_once_with(0)

    def test_cli_enable_wifi_dispatch(self):
        with patch.object(sys, "argv", ["mirros", "--enable-wifi", "-u", "usb-1"]), \
             patch("mirros.device.enable_wifi_cli", return_value=0) as mock_enable, \
             patch("mirros.cli.run_mirros") as mock_runner, \
             patch("sys.exit") as mock_exit:
            main()
            mock_enable.assert_called_once_with(udid="usb-1")
            mock_runner.assert_not_called()
            mock_exit.assert_called_once_with(0)

    def test_cli_accepts_pt_fr_de_lang_choices(self):
        for lang in ("pt", "fr", "de"):
            with patch.object(sys, "argv", ["mirros", "--lang", lang]), \
                 patch("mirros.cli.run_mirros", return_value=0) as mock_runner, \
                 patch("sys.exit") as mock_exit:
                main()
                mock_runner.assert_called_once()
                self.assertEqual(mock_runner.call_args.kwargs["lang"], lang)
                mock_exit.assert_called_once_with(0)

    def test_runner_passes_include_wifi_when_enabled_and_preserves_zero_arg_default(self):
        with patch("mirros.runner.list_device_connections", return_value={"wifi-1": "Network"}) as mock_list, \
             patch("mirros.runner.device_instructions"), \
             patch("mirros.runner.prepare_device", return_value=False) as mock_prepare, \
             patch("builtins.print"):
            self.assertEqual(run_mirros(include_wifi=True), 1)
            mock_list.assert_called_once_with(include_wifi=True)
            self.assertEqual(mock_prepare.call_args.kwargs, {"connection_type": "Network"})

        with patch("mirros.runner.list_connected_devices", return_value=["usb-1"]) as mock_list, \
             patch("mirros.runner.device_instructions"), \
             patch("mirros.runner.prepare_device", return_value=False), \
             patch("builtins.print"):
            self.assertEqual(run_mirros(), 1)
            mock_list.assert_called_once_with()

    def test_runner_url_forwards_pt_fr_de_lang(self):
        with patch("mirros.runner.list_connected_devices", return_value=["test-device"]), \
             patch("mirros.runner.device_instructions"), \
             patch("mirros.runner.prepare_device", return_value=True), \
             patch("mirros.runner.get_available_port", return_value=8080), \
             patch("mirros.runner.wait_for_server", return_value=False), \
             patch("mirros.runner.start_process", return_value=None), \
             patch("mirros.runner.stop_server"), \
             patch("builtins.print") as mock_print:
            code = run_mirros(port=8080, lang="pt")
            self.assertEqual(code, 1)
            print_calls = [c.args[0] for c in mock_print.call_args_list if c.args]
            url_line = next((s for s in print_calls if "http://127.0.0.1:8080/" in s), None)
            self.assertIsNotNone(url_line)
            self.assertIn("lang=pt", url_line)

    def test_wifi_uses_native_remote_pairing_without_a_usb_daemon(self):
        from mirros.runner import build_server_command
        args = build_server_command(8080, True, True, "paired-phone", connection_type="Wi-Fi")
        self.assertIn("--remotepairing", args)
        self.assertNotIn("--userspace", args)

    def test_manual_wifi_requires_existing_record_and_closes_verification_service(self):
        from mirros.wifi_tunnel import verify_wifi_endpoint
        from pymobiledevice3.remote import userspace_tunnel as tunnel

        service = SimpleNamespace(close=AsyncMock())
        provider = SimpleNamespace(service=service)
        with patch.object(tunnel, "_resolve_remotepairing_record", return_value="phone") as resolve, \
             patch.object(tunnel, "_create_remotepairing_tunnel_provider", new=AsyncMock(return_value=provider)) as create:
            result = asyncio.run(verify_wifi_endpoint("192.168.10.7", 49152))
            resolve.assert_called_once_with(None, browse=False)
            create.assert_awaited_once_with("phone", ("192.168.10.7", 49152))
            service.close.assert_awaited_once()
            self.assertEqual(result["udid"], "phone")
            self.assertTrue(result["paired"])

    def test_manual_wifi_rejects_non_lan_addresses_before_any_connection(self):
        from mirros.wifi_tunnel import verify_wifi_endpoint

        for ip in ("not-an-ip", "8.8.8.8", "127.0.0.1", "::1", "0.0.0.0", "ff02::1"):
            with self.subTest(ip=ip), self.assertRaises(ValueError):
                asyncio.run(verify_wifi_endpoint(ip, 49152))

    def test_desktop_userspace_usb_never_falls_back_to_wifi(self):
        from mirros import wifi_tunnel
        from pymobiledevice3.remote import userspace_tunnel as tunnel

        no_usb = tunnel.UserspaceTunnelUnavailableError("unplugged")
        with patch.object(wifi_tunnel, "_tunnel_patched", False), \
             patch.object(tunnel, "_create_no_root_tunnel_provider", new=AsyncMock(side_effect=no_usb)) as provider, \
             patch.object(tunnel, "create_using_usbmux", new=AsyncMock()) as lockdown, \
             patch.object(tunnel, "_create_remotepairing_tunnel_provider", new=AsyncMock()) as wifi:
            wifi_tunnel.install_wifi_userspace_fallback(usb_only=True)
            asyncio.run(tunnel.create_using_usbmux(serial="phone"))
            lockdown.assert_awaited_once_with(connection_type="USB", serial="phone")
            with self.assertRaises(tunnel.UserspaceTunnelUnavailableError):
                asyncio.run(tunnel._create_no_root_tunnel_provider("phone", False))
            provider.assert_awaited_once_with("phone", False, remotepairing_fallback=False)
            wifi.assert_not_awaited()

    def test_wifi_tunnel_prefers_ipv4_and_deduplicates_remote_pairing(self):
        from mirros.wifi_tunnel import _pick_preferred_service, discover_remote_pairing_devices

        ipv6 = SimpleNamespace(remote_identifier="iphone-1", hostname="fe80::1%eno1", port=49152, close=AsyncMock())
        ipv4 = SimpleNamespace(remote_identifier="iphone-1", hostname="192.168.10.64", port=49152, close=AsyncMock())
        self.assertIs(_pick_preferred_service([ipv6, ipv4]), ipv4)

        with patch(
            "mirros.wifi_tunnel.get_paired_wifi_services",
            new=AsyncMock(return_value=[ipv6, ipv4]),
        ):
            found = asyncio.run(discover_remote_pairing_devices())
        ipv4.close.assert_awaited_once()
        ipv6.close.assert_awaited_once()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["udid"], "iphone-1")
        self.assertEqual(found[0]["hostname"], "192.168.10.64")
        self.assertEqual(found[0]["connection"], "Wi-Fi")

    def test_inspect_connected_devices_falls_back_to_remote_pairing_when_usbmux_fails(self):
        rp_dev = [{"udid": "wifi-rp-1", "hostname": "192.168.10.64", "port": 49153, "connection": "Wi-Fi"}]
        with patch("pymobiledevice3.usbmux.list_devices", new=AsyncMock(side_effect=OSError("no usbmuxd"))), \
             patch("mirros.wifi_tunnel.discover_remote_pairing_devices", new=AsyncMock(return_value=rp_dev)):
            infos = asyncio.run(inspect_connected_devices(reveal_developer_mode=False, include_wifi=True))
        self.assertEqual(len(infos), 1)
        self.assertEqual(infos[0]["udid"], "wifi-rp-1")
        self.assertEqual(infos[0]["port"], 49153)
        self.assertEqual(infos[0]["connection"], "Wi-Fi")
        self.assertEqual(infos[0]["state"], "ready")

    def test_windows_dnssd_parsers_and_fallback_matching(self):
        from mirros.wifi_tunnel import (
            _browse_remotepairing_windows_dnssd,
            _parse_dnssd_instances,
            _parse_dnssd_lookup,
        )

        browse_out = (
            "Browsing for _remotepairing._tcp.local.\n"
            "11:18:51.636  Add     2 23 local.                    _remotepairing._tcp.      324CA98B-21CC-41F9-8A8E-2DAD04B72900\n"
            "11:18:51.700  Add     2 23 local.                    _remotepairing._tcp.      324CA98B-21CC-41F9-8A8E-2DAD04B72900\n"
        )
        self.assertEqual(_parse_dnssd_instances(browse_out), ["324CA98B-21CC-41F9-8A8E-2DAD04B72900"])

        lookup_out = (
            "Lookup 324CA98B-21CC-41F9-8A8E-2DAD04B72900._remotepairing._tcp.local.\n"
            "11:19:40.330  324CA98B-21CC-41F9-8A8E-2DAD04B72900._remotepairing._tcp.local. "
            "can be reached at iPhone-Mateo.local.:49152 (interface 23)\n"
            " identifier=324CA98B-21CC-41F9-8A8E-2DAD04B72900 authTag=Kh2T+bMC ver=26 minVer=8 flags=0\n"
        )
        host, port, props = _parse_dnssd_lookup(lookup_out)
        self.assertEqual(host, "iPhone-Mateo.local")
        self.assertEqual(port, 49152)
        self.assertEqual(props["authTag"], "Kh2T+bMC")

        async def fake_capture(args, timeout, *, stop_when=None):
            return browse_out if args[0] == "-B" else lookup_out

        async def run():
            import socket
            loop = asyncio.get_running_loop()
            fake_infos = [
                (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fe80::1", 49152, 0, 23)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.10.68", 49152)),
            ]
            with (
                patch("mirros.wifi_tunnel.sys.platform", "win32"),
                patch("mirros.wifi_tunnel.shutil.which", return_value="C:\\Windows\\System32\\dns-sd.exe"),
                patch("mirros.wifi_tunnel._run_dnssd_capture", side_effect=fake_capture),
                patch("pymobiledevice3.remote.tunnel_service._match_remote_pair_record", return_value="UDID-1"),
                patch.object(loop, "getaddrinfo", new=AsyncMock(return_value=fake_infos)),
            ):
                return await _browse_remotepairing_windows_dnssd({"UDID-1": b"0" * 16})

        candidates = asyncio.run(run())
        self.assertEqual(candidates, {"UDID-1": [("fe80::1%23", 49152), ("192.168.10.68", 49152)]})


if __name__ == "__main__":
    unittest.main()
