"""Cross-platform Bluetooth HID controller abstraction (BlueZ Linux / WinRT Windows).

Provides safe, read-only backend readiness detection, standard USB/BLE HID
boot-protocol mouse and keyboard report encoding, relative delta clamping,
and a stateful controller with guaranteed zero-report release on disconnect.
"""

from __future__ import annotations

import math
import re
import shutil
import struct
import subprocess
import sys
from collections.abc import Callable, Sequence
from typing import Any

_BLUEZ_TIMEOUT_SECONDS = 2.0
_BLUEZ_CONTROLLER_RE = re.compile(
    r"^Controller\s+[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b"
)
_HID_MOUSE_STRUCT = struct.Struct("<Bbbb")
_HID_KEYBOARD_STRUCT = struct.Struct("<BB6B")
_HID_DELTA_MAX = 127
_HID_MOUSE_BUTTON_MASK = 0x07
_HID_MODIFIER_MASK = 0xFF
_HID_KEYBOARD_MAX_KEYS = 6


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
