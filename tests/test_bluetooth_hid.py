"""Unit tests for cross-platform Bluetooth HID controller abstraction."""

import json
import math
import subprocess
import unittest
from types import SimpleNamespace

from mirros.bluetooth_hid import (
    BluetoothHidController,
    BluetoothHidSession,
    BluezL2capTransport,
    HID_PSM_CONTROL,
    HID_PSM_INTERRUPT,
    clamp_relative_delta,
    detect_bluetooth_hid_backend,
    encode_hid_keyboard_report,
    encode_hid_mouse_report,
    frame_hid_input_report,
    list_paired_bluetooth_devices,
)


class DetectBluetoothHidBackendTests(unittest.TestCase):
    def test_linux_bluez_available_and_never_leaks_mac_address(self):
        captured_calls = []
        secret_mac = "AA:BB:CC:DD:EE:FF"

        def fake_which(name):
            self.assertEqual(name, "bluetoothctl")
            return "/usr/bin/bluetoothctl"

        def fake_run(cmd, **kwargs):
            captured_calls.append((cmd, kwargs))
            return SimpleNamespace(
                returncode=0,
                stdout=f"Controller {secret_mac} workstation-bt [default]\n",
                stderr="",
            )

        result = detect_bluetooth_hid_backend(
            platform="linux",
            which_fn=fake_which,
            run_fn=fake_run,
        )

        self.assertEqual(
            result,
            {
                "available": True,
                "backend": "bluez",
                "adapterPresent": True,
                "assistiveTouchRequired": True,
                "reason": None,
            },
        )
        self.assertEqual(len(captured_calls), 1)
        cmd, kwargs = captured_calls[0]
        self.assertEqual(cmd, ["/usr/bin/bluetoothctl", "list"])
        self.assertIs(kwargs["shell"], False)
        self.assertLessEqual(kwargs["timeout"], 2.0)

        serialized = json.dumps(result)
        self.assertNotIn(secret_mac, serialized)
        self.assertNotIn("workstation-bt", serialized)

    def test_linux_bluez_missing_bluetoothctl(self):
        called = False

        def fake_run(*args, **kwargs):
            nonlocal called
            called = True
            raise AssertionError("run_fn must not be called when bluetoothctl is missing")

        result = detect_bluetooth_hid_backend(
            platform="linux",
            which_fn=lambda _name: None,
            run_fn=fake_run,
        )

        self.assertFalse(called)
        self.assertEqual(
            result,
            {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "bluetoothctl_missing",
            },
        )

    def test_linux_bluez_no_adapter_present(self):
        result = detect_bluetooth_hid_backend(
            platform="linux",
            which_fn=lambda _name: "/usr/bin/bluetoothctl",
            run_fn=lambda _cmd, **_kw: SimpleNamespace(
                returncode=0,
                stdout="No default controller available\n",
                stderr="",
            ),
        )

        self.assertEqual(
            result,
            {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "no_bluetooth_adapter",
            },
        )

    def test_linux_bluez_timeout_and_error_never_leak_mac(self):
        secret_mac = "11:22:33:44:55:66"

        def raise_timeout(_cmd, **_kw):
            raise subprocess.TimeoutExpired(cmd=["bluetoothctl", "list"], timeout=2.0)

        timeout_result = detect_bluetooth_hid_backend(
            platform="linux",
            which_fn=lambda _name: "/usr/bin/bluetoothctl",
            run_fn=raise_timeout,
        )
        self.assertEqual(timeout_result["available"], False)
        self.assertEqual(timeout_result["backend"], "bluez")
        self.assertEqual(timeout_result["adapterPresent"], False)
        self.assertEqual(timeout_result["reason"], "bluetoothctl_timeout")

        def fail_with_mac_in_stderr(_cmd, **_kw):
            return SimpleNamespace(
                returncode=1,
                stdout="",
                stderr=f"Failed to access controller {secret_mac}",
            )

        err_result = detect_bluetooth_hid_backend(
            platform="linux",
            which_fn=lambda _name: "/usr/bin/bluetoothctl",
            run_fn=fail_with_mac_in_stderr,
        )
        self.assertEqual(err_result["available"], False)
        self.assertEqual(err_result["reason"], "bluez_unavailable")
        self.assertNotIn(secret_mac, json.dumps(err_result))

    def test_windows_winrt_backend_detection(self):
        ready = detect_bluetooth_hid_backend(platform="win32")
        self.assertEqual(
            ready,
            {
                "available": True,
                "backend": "winrt-ble",
                "adapterPresent": None,
                "assistiveTouchRequired": True,
                "reason": None,
            },
        )

        unsupported = detect_bluetooth_hid_backend(platform="win32", winrt_supported=False)
        self.assertEqual(
            unsupported,
            {
                "available": False,
                "backend": "winrt-ble",
                "adapterPresent": None,
                "assistiveTouchRequired": True,
                "reason": "winrt_ble_unsupported",
            },
        )

    def test_macos_and_other_platforms_unsupported(self):
        for plat in ("darwin", "freebsd14", ""):
            result = detect_bluetooth_hid_backend(platform=plat)
            self.assertEqual(
                result,
                {
                    "available": False,
                    "backend": "unsupported",
                    "adapterPresent": None,
                    "assistiveTouchRequired": True,
                    "reason": "unsupported_platform",
                },
            )


class ClampRelativeDeltaTests(unittest.TestCase):
    def test_clamps_bounds_and_rounds_floats(self):
        self.assertEqual(clamp_relative_delta(0, 0), (0, 0))
        self.assertEqual(clamp_relative_delta(12.4, -12.6), (12, -13))
        self.assertEqual(clamp_relative_delta(999.0, -999.0), (127, -127))
        self.assertEqual(clamp_relative_delta(50, -50, limit=20), (20, -20))

    def test_rejects_booleans_non_finite_and_invalid_limits(self):
        invalid_pairs = [
            (True, 0),
            (0, False),
            (math.nan, 0),
            (0, math.inf),
            (-math.inf, 1),
            ("10", 0),
            (None, 0),
        ]
        for dx, dy in invalid_pairs:
            with self.subTest(dx=dx, dy=dy):
                with self.assertRaises(ValueError):
                    clamp_relative_delta(dx, dy)

        for bad_limit in (True, -1, 128, 12.5):
            with self.subTest(limit=bad_limit):
                with self.assertRaises(ValueError):
                    clamp_relative_delta(1, 1, limit=bad_limit)


class HidReportEncodingTests(unittest.TestCase):
    def test_encode_hid_mouse_report_layout_masking_and_clamping(self):
        self.assertEqual(encode_hid_mouse_report(0, 0, 0, 0), b"\x00\x00\x00\x00")
        # Buttons masked to 0x07 (0xFF -> 0x07); signed bytes packed little-endian
        report = encode_hid_mouse_report(0xFF, 200, -200, -3)
        self.assertEqual(len(report), 4)
        self.assertEqual(report, bytes([0x07, 127, 0x81, 0xFD]))

        # Negative and positive values within range
        self.assertEqual(encode_hid_mouse_report(0x01, -1, 1, 127), bytes([0x01, 0xFF, 0x01, 0x7F]))

        with self.assertRaises(ValueError):
            encode_hid_mouse_report(True, 0, 0)
        with self.assertRaises(ValueError):
            encode_hid_mouse_report(0, 0, 0, wheel=math.nan)

    def test_encode_hid_keyboard_report_layout_padding_and_truncation(self):
        # Empty release report
        self.assertEqual(encode_hid_keyboard_report(0, []), b"\x00" * 8)

        # Modifiers masked to 0xFF, 2 keys padded to 6
        report = encode_hid_keyboard_report(0x102, [0x04, 0x05])
        self.assertEqual(len(report), 8)
        self.assertEqual(report, bytes([0x02, 0x00, 0x04, 0x05, 0x00, 0x00, 0x00, 0x00]))

        # Deduplicates and caps at 6 simultaneous keys, ignores zero padding in input
        many = encode_hid_keyboard_report(0x01, [0x00, 0x04, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A])
        self.assertEqual(many, bytes([0x01, 0x00, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09]))

        # Validation errors
        with self.assertRaises(ValueError):
            encode_hid_keyboard_report(True, [0x04])
        with self.assertRaises(ValueError):
            encode_hid_keyboard_report(0, [True])
        with self.assertRaises(ValueError):
            encode_hid_keyboard_report(0, [256])
        with self.assertRaises(ValueError):
            encode_hid_keyboard_report(0, [-1])
        with self.assertRaises(ValueError):
            encode_hid_keyboard_report(0, "abc")


class BluetoothHidControllerTests(unittest.TestCase):
    def _make_available_controller(self):
        return BluetoothHidController(
            backend_info={
                "available": True,
                "backend": "bluez",
                "adapterPresent": True,
                "assistiveTouchRequired": True,
                "reason": None,
            }
        )

    def test_controller_lifecycle_and_disconnect_release_safety(self):
        ctrl = self._make_available_controller()
        initial = ctrl.status()
        self.assertFalse(initial["connected"])
        self.assertIsNone(initial["pairedDevice"])
        self.assertFalse(initial["assistiveTouchCalibrated"])
        self.assertTrue(initial["available"])
        self.assertTrue(initial["assistiveTouchRequired"])

        connected = ctrl.connect("iPhone 15 Pro", assistive_touch_calibrated=True)
        self.assertTrue(connected["connected"])
        self.assertEqual(connected["pairedDevice"], "iPhone 15 Pro")
        self.assertTrue(connected["assistiveTouchCalibrated"])

        # Press mouse button and keyboard keys
        mouse_down = ctrl.mouse_report(0x01, 10, -5, 0)
        key_down = ctrl.keyboard_report(0x02, [0x04])
        self.assertEqual(mouse_down[0], 0x01)
        self.assertEqual(key_down[0], 0x02)
        self.assertEqual(key_down[2], 0x04)

        # Disconnect must return all-zero mouse + keyboard release reports
        release = ctrl.disconnect()
        self.assertEqual(release["mouse"], b"\x00\x00\x00\x00")
        self.assertEqual(release["keyboard"], b"\x00\x00\x00\x00\x00\x00\x00\x00")

        after = ctrl.status()
        self.assertFalse(after["connected"])
        self.assertEqual(after["pairedDevice"], "iPhone 15 Pro")
        self.assertFalse(after["assistiveTouchCalibrated"])

        # Disconnect with forget=True clears pairedDevice
        ctrl.disconnect(forget=True)
        self.assertIsNone(ctrl.status()["pairedDevice"])

    def test_reset_release_report_clears_stuck_inputs_without_disconnecting(self):
        ctrl = self._make_available_controller()
        ctrl.connect("iPhone")
        ctrl.mouse_report(0x07, 5, 5, 1)
        ctrl.keyboard_report(0x05, [0x04, 0x05])

        release = ctrl.reset_release_report()
        self.assertEqual(release, {"mouse": b"\x00" * 4, "keyboard": b"\x00" * 8})
        self.assertTrue(ctrl.connected)

    def test_connect_rejected_when_backend_unavailable(self):
        ctrl = BluetoothHidController(platform="darwin")
        self.assertFalse(ctrl.status()["available"])
        with self.assertRaises(RuntimeError):
            ctrl.connect("iPhone")


class BluetoothTransportAndSessionTests(unittest.TestCase):
    def test_frame_hid_input_report(self):
        self.assertEqual(frame_hid_input_report(0x01, b"\x01\x02\x03\x04"), b"\xa1\x01\x01\x02\x03\x04")
        self.assertEqual(frame_hid_input_report(0x02, b"\x00" * 8), b"\xa1\x02" + b"\x00" * 8)
        with self.assertRaises(ValueError):
            frame_hid_input_report(256, b"\x00")

    def test_list_paired_devices_redacts_mac_addresses(self):
        stdout = "Device AA:BB:CC:DD:EE:FF Test iPhone\nDevice 11:22:33:44:55:66 iPad\n"
        devices = list_paired_bluetooth_devices(
            platform="linux",
            which_fn=lambda name: "/usr/bin/bluetoothctl" if name == "bluetoothctl" else None,
            run_fn=lambda *a, **kw: SimpleNamespace(returncode=0, stdout=stdout),
        )
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0]["name"], "Test iPhone")
        self.assertTrue(devices[0]["id"].startswith("dev-"))
        self.assertNotIn("AA:BB:CC:DD:EE:FF", str(devices))
        self.assertNotIn("11:22:33:44:55:66", str(devices))

    def test_bluez_l2cap_transport_opens_frames_and_closes(self):
        created = []

        class FakeSock:
            def __init__(self):
                self.connected_to = None
                self.sent = []
                self.closed = False
                self.timeout = None
                created.append(self)

            def settimeout(self, t):
                self.timeout = t

            def connect(self, addr):
                self.connected_to = addr

            def send(self, data):
                self.sent.append(data)

            def close(self):
                self.closed = True

        transport = BluezL2capTransport(socket_factory=FakeSock)
        transport.open("AA:BB:CC:DD:EE:FF")
        self.assertTrue(transport.is_open)
        self.assertEqual(created[0].connected_to, ("AA:BB:CC:DD:EE:FF", HID_PSM_CONTROL))
        self.assertEqual(created[1].connected_to, ("AA:BB:CC:DD:EE:FF", HID_PSM_INTERRUPT))

        transport.send_mouse(b"\x01\x05\xfb\x00")
        transport.send_keyboard(b"\x02\x00\x04\x00\x00\x00\x00\x00")
        self.assertEqual(created[1].sent[0], b"\xa1\x01\x01\x05\xfb\x00")
        self.assertEqual(created[1].sent[1], b"\xa1\x02\x02\x00\x04\x00\x00\x00\x00\x00")

        transport.close()
        self.assertFalse(transport.is_open)
        self.assertTrue(created[0].closed)
        self.assertTrue(created[1].closed)

    def test_session_connect_send_and_guaranteed_release_on_disconnect(self):
        sent_mouse = []
        sent_kbd = []

        class FakeTransport:
            def __init__(self):
                self._open = False

            @property
            def is_open(self):
                return self._open

            def open(self, addr=None):
                self._open = True

            def send_mouse(self, report):
                sent_mouse.append(report)

            def send_keyboard(self, report):
                sent_kbd.append(report)

            def close(self):
                self._open = False

        stdout_ctrl = "Controller AA:BB:CC:DD:EE:FF Host [default]\n"
        stdout_dev = "Device 11:22:33:44:55:66 Test iPhone\n"

        def fake_run(cmd, **kw):
            if cmd[1] == "list":
                return SimpleNamespace(returncode=0, stdout=stdout_ctrl)
            return SimpleNamespace(returncode=0, stdout=stdout_dev)

        transport = FakeTransport()
        session = BluetoothHidSession(
            transport=transport,
            platform="linux",
            which_fn=lambda name: "/usr/bin/bluetoothctl" if name == "bluetoothctl" else None,
            run_fn=fake_run,
        )
        snap = session.status(include_devices=True)
        self.assertEqual(snap["mode"], "coredevice")
        self.assertEqual(len(snap["pairedDevices"]), 1)

        dev_id = snap["pairedDevices"][0]["id"]
        connected_snap = session.connect("Test iPhone", device_id=dev_id, assistive_touch_calibrated=True)
        self.assertEqual(connected_snap["mode"], "bluetooth")
        self.assertTrue(connected_snap["transportReady"])
        self.assertTrue(connected_snap["assistiveTouchCalibrated"])

        session.send_mouse(1, 200, -200, 0)
        session.send_keyboard(2, [4])
        self.assertEqual(sent_mouse[-1], encode_hid_mouse_report(1, 127, -127, 0))
        self.assertEqual(sent_kbd[-1], encode_hid_keyboard_report(2, [4]))

        after = session.disconnect()
        self.assertEqual(after["mode"], "coredevice")
        self.assertFalse(after["transportReady"])
        self.assertEqual(sent_mouse[-1], b"\x00" * 4)
        self.assertEqual(sent_kbd[-1], b"\x00" * 8)


if __name__ == "__main__":
    unittest.main()
