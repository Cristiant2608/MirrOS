"""Bluetooth HID transport protocol, L2CAP implementation, and paired-device discovery."""

from __future__ import annotations

import hashlib
import re
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable
from typing import Any, Protocol

_BLUEZ_TIMEOUT_SECONDS = 2.0
_BLUEZ_DEVICE_RE = re.compile(
    r"^Device\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+(.+?)\s*$"
)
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
