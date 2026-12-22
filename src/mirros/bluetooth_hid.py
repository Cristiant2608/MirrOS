"""Cross-platform Bluetooth HID controller abstraction (BlueZ Linux / WinRT Windows).

Provides safe, read-only backend readiness detection, standard USB/BLE HID
boot-protocol mouse and keyboard report encoding, relative delta clamping,
and a stateful controller with guaranteed zero-report release on disconnect.
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import socket
import struct
import subprocess
import sys
from collections.abc import Callable, Sequence
from typing import Any, Protocol

_BLUEZ_TIMEOUT_SECONDS = 2.0
_BLUEZ_CONTROLLER_RE = re.compile(
    r"^Controller\s+[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b"
)
_BLUEZ_DEVICE_RE = re.compile(
    r"^Device\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+(.+?)\s*$"
)
_HID_MOUSE_STRUCT = struct.Struct("<Bbbb")
_HID_KEYBOARD_STRUCT = struct.Struct("<BB6B")
_HID_DELTA_MAX = 127
_HID_MOUSE_BUTTON_MASK = 0x07
_HID_MODIFIER_MASK = 0xFF
_HID_KEYBOARD_MAX_KEYS = 6
HID_PSM_CONTROL = 0x0011
HID_PSM_INTERRUPT = 0x0013
HID_DATA_INPUT_PREFIX = b"\xa1"
HID_REPORT_ID_MOUSE = 0x01
HID_REPORT_ID_KEYBOARD = 0x02


class BluetoothHidTransport(Protocol):
    """Minimal transport interface for sending framed HID reports."""

    @property
    def is_open(self) -> bool: ...

    def open(self, device_address: str | None = None) -> None: ...

    def send_mouse(self, report: bytes) -> None: ...

    def send_keyboard(self, report: bytes) -> None: ...

    def close(self) -> None: ...


def frame_hid_input_report(report_id: int, payload: bytes) -> bytes:
    """Wrap a raw boot-protocol HID report in a Bluetooth HIDP DATA|INPUT frame."""
    if not isinstance(report_id, int) or isinstance(report_id, bool) or not (0 <= report_id <= 0xFF):
        raise ValueError("report_id must be an integer in 0..255.")
    if not isinstance(payload, (bytes, bytearray)):
        raise ValueError("payload must be bytes.")
    return HID_DATA_INPUT_PREFIX + bytes((report_id,)) + bytes(payload)


def _redact_device_id(address: str) -> str:
    """Return a stable opaque ID derived from a Bluetooth address without exposing the MAC."""
    digest = hashlib.sha256(address.upper().encode("utf-8")).hexdigest()[:8]
    return f"dev-{digest}"


def list_paired_bluetooth_devices(
    *,
    platform: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
) -> list[dict[str, str]]:
    """List paired Bluetooth devices without ever returning raw MAC addresses.

    Returns ``[{"id": "dev-xxxxxxxx", "name": "..."}, ...]``.
    """
    target_platform = (sys.platform if platform is None else str(platform)).strip().lower()
    if not target_platform.startswith("linux"):
        return []
    bluetoothctl = which_fn("bluetoothctl")
    if not bluetoothctl:
        return []
    try:
        proc = run_fn(
            [bluetoothctl, "devices", "Paired"],
            capture_output=True,
            text=True,
            timeout=_BLUEZ_TIMEOUT_SECONDS,
            shell=False,
            check=False,
        )
    except Exception:
        return []
    if getattr(proc, "returncode", 1) != 0:
        return []
    raw_out = getattr(proc, "stdout", "") or ""
    text = raw_out.decode("utf-8", errors="replace") if isinstance(raw_out, bytes) else str(raw_out)
    devices: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for line in text.splitlines():
        match = _BLUEZ_DEVICE_RE.match(line.strip())
        if not match:
            continue
        mac, name = match.group(1), match.group(2).strip()
        dev_id = _redact_device_id(mac)
        if dev_id in seen_ids:
            continue
        seen_ids.add(dev_id)
        devices.append({"id": dev_id, "name": name or "Bluetooth Device"})
    return devices


def _resolve_paired_address(
    identifier: str,
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
) -> str | None:
    """Resolve an opaque device ID or display name to a MAC locally without returning it to callers."""
    target = (identifier or "").strip()
    if not target:
        return None
    bluetoothctl = which_fn("bluetoothctl")
    if not bluetoothctl:
        return None
    try:
        proc = run_fn(
            [bluetoothctl, "devices", "Paired"],
            capture_output=True,
            text=True,
            timeout=_BLUEZ_TIMEOUT_SECONDS,
            shell=False,
            check=False,
        )
    except Exception:
        return None
    if getattr(proc, "returncode", 1) != 0:
        return None
    raw_out = getattr(proc, "stdout", "") or ""
    text = raw_out.decode("utf-8", errors="replace") if isinstance(raw_out, bytes) else str(raw_out)
    for line in text.splitlines():
        match = _BLUEZ_DEVICE_RE.match(line.strip())
        if not match:
            continue
        mac, name = match.group(1), match.group(2).strip()
        if target == _redact_device_id(mac) or target.lower() == name.lower():
            return mac
    return None


class BluezL2capTransport:
    """Linux BlueZ L2CAP HID transport (PSM 0x11 control / 0x13 interrupt)."""

    def __init__(self, socket_factory: Callable[..., Any] | None = None) -> None:
        self._socket_factory = socket_factory
        self._ctrl_sock: Any = None
        self._intr_sock: Any = None

    @staticmethod
    def is_supported() -> bool:
        return hasattr(socket, "AF_BLUETOOTH") and hasattr(socket, "BTPROTO_L2CAP")

    @property
    def is_open(self) -> bool:
        return self._intr_sock is not None

    def open(self, device_address: str | None = None) -> None:
        if not device_address:
            raise ValueError("A paired Bluetooth device address is required to open L2CAP HID.")
        if self._socket_factory is None and not self.is_supported():
            raise RuntimeError("BlueZ L2CAP sockets are not supported on this platform.")
        factory = self._socket_factory or (
            lambda: socket.socket(socket.AF_BLUETOOTH, socket.SOCK_SEQPACKET, socket.BTPROTO_L2CAP)
        )
        ctrl = None
        intr = None
        try:
            ctrl = factory()
            ctrl.settimeout(_BLUEZ_TIMEOUT_SECONDS)
            ctrl.connect((device_address, HID_PSM_CONTROL))
            intr = factory()
            intr.settimeout(_BLUEZ_TIMEOUT_SECONDS)
            intr.connect((device_address, HID_PSM_INTERRUPT))
            self._ctrl_sock = ctrl
            self._intr_sock = intr
        except Exception as exc:
            for sock in (intr, ctrl):
                if sock is not None:
                    try:
                        sock.close()
                    except Exception:
                        pass
            raise RuntimeError(f"Failed to open BlueZ L2CAP HID channel ({type(exc).__name__}).") from None

    def send_mouse(self, report: bytes) -> None:
        if self._intr_sock is None:
            raise RuntimeError("Bluetooth HID transport is not open.")
        self._intr_sock.send(frame_hid_input_report(HID_REPORT_ID_MOUSE, report))

    def send_keyboard(self, report: bytes) -> None:
        if self._intr_sock is None:
            raise RuntimeError("Bluetooth HID transport is not open.")
        self._intr_sock.send(frame_hid_input_report(HID_REPORT_ID_KEYBOARD, report))

    def close(self) -> None:
        for sock in (self._intr_sock, self._ctrl_sock):
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass
        self._intr_sock = None
        self._ctrl_sock = None


def _has_bluez_adapter(stdout: str | bytes | None) -> bool:
    """Return True if ``bluetoothctl list`` output reports at least one controller."""
    if not stdout:
        return False
    text = stdout.decode("utf-8", errors="replace") if isinstance(stdout, bytes) else str(stdout)
    for raw_line in text.splitlines():
        if _BLUEZ_CONTROLLER_RE.match(raw_line.strip()):
            return True
    return False


def _is_winrt_ble_supported(platform_override: str | None) -> bool:
    """Check WinRT BLE HID readiness without mutating system Bluetooth state."""
    if platform_override is None and hasattr(sys, "getwindowsversion"):
        try:
            return int(sys.getwindowsversion().major) >= 10
        except Exception:
            return False
    return True


def detect_bluetooth_hid_backend(
    *,
    platform: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
    winrt_supported: bool | None = None,
) -> dict[str, Any]:
    """Detect Bluetooth HID backend readiness for the current or specified platform.

    On Linux, checks for ``bluetoothctl`` in PATH and runs ``bluetoothctl list``
    with a bounded 2-second timeout and ``shell=False``. Raw controller names
    and MAC addresses are never returned.
    """
    target_platform = (sys.platform if platform is None else str(platform)).strip().lower()

    if target_platform.startswith("linux"):
        bluetoothctl = which_fn("bluetoothctl")
        if not bluetoothctl:
            return {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "bluetoothctl_missing",
            }
        try:
            proc = run_fn(
                [bluetoothctl, "list"],
                capture_output=True,
                text=True,
                timeout=_BLUEZ_TIMEOUT_SECONDS,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "bluetoothctl_timeout",
            }
        except Exception:
            return {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "bluetoothctl_failed",
            }

        returncode = getattr(proc, "returncode", 1)
        if returncode != 0:
            return {
                "available": False,
                "backend": "bluez",
                "adapterPresent": False,
                "assistiveTouchRequired": True,
                "reason": "bluez_unavailable",
            }

        adapter_present = _has_bluez_adapter(getattr(proc, "stdout", ""))
        return {
            "available": adapter_present,
            "backend": "bluez",
            "adapterPresent": adapter_present,
            "assistiveTouchRequired": True,
            "reason": None if adapter_present else "no_bluetooth_adapter",
        }

    if target_platform == "win32" or target_platform.startswith("win"):
        ready = (
            bool(winrt_supported)
            if winrt_supported is not None
            else _is_winrt_ble_supported(platform)
        )
        return {
            "available": ready,
            "backend": "winrt-ble",
            "adapterPresent": None,
            "assistiveTouchRequired": True,
            "reason": None if ready else "winrt_ble_unsupported",
        }

    return {
        "available": False,
        "backend": "unsupported",
        "adapterPresent": None,
        "assistiveTouchRequired": True,
        "reason": "unsupported_platform",
    }


def _clamp_signed_axis(value: float, limit: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number, not {type(value).__name__}.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be a finite number.")
    rounded = int(round(numeric))
    if rounded > limit:
        return limit
    if rounded < -limit:
        return -limit
    return rounded


def clamp_relative_delta(dx: float, dy: float, limit: int = _HID_DELTA_MAX) -> tuple[int, int]:
    """Clamp relative HID mouse deltas to ``[-limit, limit]`` (default ``-127..127``).

    Rejects booleans, non-numeric inputs, NaN, and infinities with ``ValueError``.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or not (0 <= limit <= _HID_DELTA_MAX):
        raise ValueError(f"limit must be an integer between 0 and {_HID_DELTA_MAX}.")
    return (
        _clamp_signed_axis(dx, limit, "dx"),
        _clamp_signed_axis(dy, limit, "dy"),
    )


def encode_hid_mouse_report(buttons: int, dx: int | float, dy: int | float, wheel: int | float = 0) -> bytes:
    """Pack a standard 4-byte boot-protocol HID mouse report (``<Bbbb``).

    ``buttons`` is masked to ``0x07`` (left/right/middle); ``dx``, ``dy``, and
    ``wheel`` are clamped to signed 8-bit HID range ``-127..127``.
    """
    if isinstance(buttons, bool) or not isinstance(buttons, int):
        raise ValueError("buttons must be an integer bitmask.")
    clamped_dx, clamped_dy = clamp_relative_delta(dx, dy, limit=_HID_DELTA_MAX)
    clamped_wheel = _clamp_signed_axis(wheel, _HID_DELTA_MAX, "wheel")
    return _HID_MOUSE_STRUCT.pack(
        buttons & _HID_MOUSE_BUTTON_MASK,
        clamped_dx,
        clamped_dy,
        clamped_wheel,
    )


def encode_hid_keyboard_report(modifiers: int, usages: Sequence[int] | None) -> bytes:
    """Pack a standard 8-byte boot-protocol HID keyboard report (``<BB6B``).

    ``modifiers`` is masked to ``0xFF``. Up to 6 unique non-zero key usage IDs
    (``0x01..0xFF``) are included; remaining slots are zero-padded.
    """
    if isinstance(modifiers, bool) or not isinstance(modifiers, int):
        raise ValueError("modifiers must be an integer bitmask.")
    if usages is None:
        raw_usages: Sequence[int] = ()
    elif isinstance(usages, (str, bytes, bytearray)):
        raise ValueError("usages must be a sequence of integer HID usage codes.")
    else:
        raw_usages = usages

    keys: list[int] = []
    seen: set[int] = set()
    for usage in raw_usages:
        if isinstance(usage, bool) or not isinstance(usage, int):
            raise ValueError("Each HID keyboard usage must be an integer in 0..255.")
        if not (0 <= usage <= 0xFF):
            raise ValueError("Each HID keyboard usage must be an integer in 0..255.")
        if usage == 0 or usage in seen:
            continue
        seen.add(usage)
        keys.append(usage)
        if len(keys) == _HID_KEYBOARD_MAX_KEYS:
            break

    while len(keys) < _HID_KEYBOARD_MAX_KEYS:
        keys.append(0)

    return _HID_KEYBOARD_STRUCT.pack(modifiers & _HID_MODIFIER_MASK, 0, *keys)


class BluetoothHidController:
    """Stateful cross-platform Bluetooth HID controller abstraction."""

    def __init__(
        self,
        *,
        backend_info: dict[str, Any] | None = None,
        platform: str | None = None,
        which_fn: Callable[[str], str | None] = shutil.which,
        run_fn: Callable[..., Any] = subprocess.run,
        winrt_supported: bool | None = None,
    ) -> None:
        self._backend_info = (
            dict(backend_info)
            if backend_info is not None
            else detect_bluetooth_hid_backend(
                platform=platform,
                which_fn=which_fn,
                run_fn=run_fn,
                winrt_supported=winrt_supported,
            )
        )
        self.connected: bool = False
        self.pairedDevice: str | None = None
        self.assistiveTouchCalibrated: bool = False
        self._active_buttons: int = 0
        self._active_modifiers: int = 0
        self._active_usages: list[int] = []

    def connect(self, device_name: str, *, assistive_touch_calibrated: bool = False) -> dict[str, Any]:
        """Mark the controller connected to a paired iOS device."""
        if not self._backend_info.get("available", False):
            raise RuntimeError(
                f"Bluetooth HID backend unavailable ({self._backend_info.get('reason') or 'unknown'})."
            )
        if not isinstance(device_name, str) or not device_name.strip():
            raise ValueError("device_name must be a non-empty string.")
        if not isinstance(assistive_touch_calibrated, bool):
            raise ValueError("assistive_touch_calibrated must be a boolean.")
        self.connected = True
        self.pairedDevice = device_name.strip()
        self.assistiveTouchCalibrated = assistive_touch_calibrated
        return self.status()

    def set_assistive_touch_calibrated(self, calibrated: bool) -> dict[str, Any]:
        """Update AssistiveTouch pointer calibration state."""
        if not isinstance(calibrated, bool):
            raise ValueError("calibrated must be a boolean.")
        self.assistiveTouchCalibrated = calibrated
        return self.status()

    def mouse_report(
        self,
        buttons: int,
        dx: int | float,
        dy: int | float,
        wheel: int | float = 0,
    ) -> bytes:
        """Encode a boot-protocol mouse report and record active button state."""
        report = encode_hid_mouse_report(buttons, dx, dy, wheel)
        self._active_buttons = report[0]
        return report

    def keyboard_report(self, modifiers: int, usages: Sequence[int] | None) -> bytes:
        """Encode a boot-protocol keyboard report and record active key state."""
        report = encode_hid_keyboard_report(modifiers, usages)
        self._active_modifiers = report[0]
        self._active_usages = [code for code in report[2:] if code != 0]
        return report

    def reset_release_report(self) -> dict[str, bytes]:
        """Return all-zero mouse and keyboard release reports and clear pressed state."""
        self._active_buttons = 0
        self._active_modifiers = 0
        self._active_usages = []
        return {
            "mouse": encode_hid_mouse_report(0, 0, 0, 0),
            "keyboard": encode_hid_keyboard_report(0, []),
        }

    def disconnect(self, *, forget: bool = False) -> dict[str, bytes]:
        """Disconnect cleanly and return all-zero release reports to prevent stuck inputs."""
        release_reports = self.reset_release_report()
        self.connected = False
        self.assistiveTouchCalibrated = False
        if forget:
            self.pairedDevice = None
        return release_reports

    def status(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of backend readiness and controller state."""
        return {
            "available": bool(self._backend_info.get("available", False)),
            "backend": self._backend_info.get("backend", "unsupported"),
            "adapterPresent": self._backend_info.get("adapterPresent"),
            "assistiveTouchRequired": bool(self._backend_info.get("assistiveTouchRequired", True)),
            "reason": self._backend_info.get("reason"),
            "connected": self.connected,
            "pairedDevice": self.pairedDevice,
            "assistiveTouchCalibrated": self.assistiveTouchCalibrated,
        }


class BluetoothHidSession:
    """High-level optional Bluetooth HID session combining controller state and transport."""

    def __init__(
        self,
        *,
        controller: BluetoothHidController | None = None,
        transport: BluetoothHidTransport | None = None,
        platform: str | None = None,
        which_fn: Callable[[str], str | None] = shutil.which,
        run_fn: Callable[..., Any] = subprocess.run,
    ) -> None:
        self._platform = platform
        self._which_fn = which_fn
        self._run_fn = run_fn
        self._controller = controller or BluetoothHidController(
            platform=platform,
            which_fn=which_fn,
            run_fn=run_fn,
        )
        self._transport = transport
        self._last_error: str | None = None

    def connect(
        self,
        device_name: str,
        *,
        device_id: str | None = None,
        assistive_touch_calibrated: bool = False,
        open_transport: bool = True,
    ) -> dict[str, Any]:
        """Connect the optional Bluetooth HID session and open transport when available."""
        self._last_error = None
        status = self._controller.connect(
            device_name,
            assistive_touch_calibrated=assistive_touch_calibrated,
        )
        if open_transport and self._transport is not None:
            address = _resolve_paired_address(
                device_id or device_name,
                which_fn=self._which_fn,
                run_fn=self._run_fn,
            )
            if address is None:
                self._controller.disconnect()
                self._last_error = "paired_device_not_found"
                raise RuntimeError("Paired Bluetooth device was not found.")
            try:
                self._transport.open(address)
            except Exception as exc:
                self._controller.disconnect()
                self._last_error = str(exc) or "transport_open_failed"
                raise
        return self.status()

    def calibrate(self, calibrated: bool) -> dict[str, Any]:
        self._controller.set_assistive_touch_calibrated(calibrated)
        return self.status()

    def send_mouse(
        self,
        buttons: int,
        dx: int | float,
        dy: int | float,
        wheel: int | float = 0,
    ) -> bytes:
        if not self._controller.connected:
            raise RuntimeError("Bluetooth HID session is not connected.")
        report = self._controller.mouse_report(buttons, dx, dy, wheel)
        if self._transport is not None and self._transport.is_open:
            self._transport.send_mouse(report)
        return report

    def send_keyboard(self, modifiers: int, usages: Sequence[int] | None) -> bytes:
        if not self._controller.connected:
            raise RuntimeError("Bluetooth HID session is not connected.")
        report = self._controller.keyboard_report(modifiers, usages)
        if self._transport is not None and self._transport.is_open:
            self._transport.send_keyboard(report)
        return report

    def disconnect(self, *, forget: bool = False) -> dict[str, Any]:
        """Send guaranteed zero-release reports, close transport, and disconnect."""
        releases = self._controller.disconnect(forget=forget)
        if self._transport is not None:
            if self._transport.is_open:
                for sender, payload in (
                    (self._transport.send_mouse, releases["mouse"]),
                    (self._transport.send_keyboard, releases["keyboard"]),
                ):
                    try:
                        sender(payload)
                    except Exception:
                        pass
            try:
                self._transport.close()
            except Exception:
                pass
        self._last_error = None
        return self.status()

    def list_devices(self) -> list[dict[str, str]]:
        return list_paired_bluetooth_devices(
            platform=self._platform,
            which_fn=self._which_fn,
            run_fn=self._run_fn,
        )

    def status(self, *, include_devices: bool = False) -> dict[str, Any]:
        snap = self._controller.status()
        snap["mode"] = "bluetooth" if snap["connected"] else "coredevice"
        snap["transportReady"] = bool(
            self._transport is not None and self._transport.is_open
        )
        snap["l2capSupported"] = BluezL2capTransport.is_supported()
        snap["lastError"] = self._last_error
        if include_devices:
            snap["pairedDevices"] = self.list_devices()
        return snap


def get_bluetooth_session(server: Any) -> BluetoothHidSession:
    """Return (or lazily attach) the per-server BluetoothHidSession instance."""
    existing = getattr(server, "_mirros_bt_session", None)
    if isinstance(existing, BluetoothHidSession):
        return existing
    transport: BluetoothHidTransport | None = (
        BluezL2capTransport() if BluezL2capTransport.is_supported() else None
    )
    session = BluetoothHidSession(transport=transport)
    setattr(server, "_mirros_bt_session", session)
    return session
