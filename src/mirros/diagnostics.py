"""Export a small allowlisted report without device identifiers or raw logs."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import sys

from mirros._versions import MOBILE_VERSION

MIN_PYTHON_VERSION = (3, 10)
_USBMUXD_TIMEOUT = 1.0
_USBMUXD_POSIX_SOCKETS = ('/var/run/usbmuxd', '/run/usbmuxd')
_USBMUXD_WINDOWS_ADDR = ('127.0.0.1', 27015)

ALLOWED_ERROR_CODES = frozenset({
    'hid_timeout',
    'hid_transport_failed',
    'hid_rejected',
    'hid_unauthenticated',
    'wifi_pairing_failed',
    'transport_closed',
    'video_stalled',
    'clipboard_unavailable',
    'apps_unavailable',
    'app_launch_failed',
    'app_switcher_failed',
    'wake_failed',
    'aod_failed',
    'orientation_unavailable',
    'usb_unavailable',
    'usb_not_paired',
    'developer_mode_disabled',
    'media_in_use',
    'media_pause_failed',
    'style_failed',
    'screen_dim_failed',
    'screen_restore_failed',
})
_RECENT_ERRORS = []
_MAX_RECENT_ERRORS = 20


def record_diagnostic_error(code: str) -> None:
    """Record an allowlisted error code with UTC timestamp; never store raw exception messages."""
    if code not in ALLOWED_ERROR_CODES:
        return
    _RECENT_ERRORS.append({
        'code': code,
        'at': datetime.now(timezone.utc).isoformat(),
    })
    if len(_RECENT_ERRORS) > _MAX_RECENT_ERRORS:
        del _RECENT_ERRORS[:-_MAX_RECENT_ERRORS]


def clear_diagnostic_errors() -> None:
    _RECENT_ERRORS.clear()


def _doctor_check(
    check_id: str,
    status: str,
    summary: str,
    fix: str | None = None,
) -> dict[str, str | None]:
    return {
        'id': check_id,
        'status': status,
        'summary': summary,
        'fix': None if status == 'ok' else fix,
    }


def _check_usbmuxd_available(platform_name: str, timeout: float = _USBMUXD_TIMEOUT) -> bool:
    """Check local usbmuxd / Apple Mobile Device Service availability with a bounded timeout."""
    if platform_name.startswith('win'):
        try:
            with socket.create_connection(_USBMUXD_WINDOWS_ADDR, timeout=timeout):
                return True
        except OSError:
            return False
    af_unix = getattr(socket, 'AF_UNIX', None)
    if af_unix is None:
        return False
    for sock_path in _USBMUXD_POSIX_SOCKETS:
        if os.path.exists(sock_path):
            try:
                with socket.socket(af_unix, socket.SOCK_STREAM) as sock:
                    sock.settimeout(timeout)
                    sock.connect(sock_path)
                    return True
            except OSError:
                continue
    return False


def run_doctor_checks() -> list[dict[str, str | None]]:
    """Run safe, local environment readiness checks with actionable platform-specific fixes."""
    checks: list[dict[str, str | None]] = []
    plat = sys.platform
    is_win = plat.startswith('win')
    is_macos = plat == 'darwin'
    is_linux = plat.startswith('linux')

    # 1. Python version check (>=3.10)
    py_ver = sys.version_info[:3]
    py_str = f'{py_ver[0]}.{py_ver[1]}.{py_ver[2]}'
    if py_ver[:2] >= MIN_PYTHON_VERSION:
        checks.append(_doctor_check(
            'python',
            'ok',
            f'Python {py_str} meets the minimum requirement (>=3.10).',
        ))
    else:
        if is_win:
            py_fix = 'Install Python 3.10+ from python.org or winget install Python.Python.3.12, then recreate the virtual environment.'
        elif is_macos:
            py_fix = 'Install Python 3.10+ (e.g. brew install python@3.12) and recreate the virtual environment.'
        else:
            py_fix = 'Install Python 3.10+ via your package manager and recreate the virtual environment.'
        checks.append(_doctor_check(
            'python',
            'error',
            f'Python {py_str} is below the minimum supported version (3.10).',
            py_fix,
        ))

    # 2. pymobiledevice3 pin match
    try:
        pmd_version = version('pymobiledevice3')
    except PackageNotFoundError:
        pmd_version = None

    if pmd_version == MOBILE_VERSION:
        checks.append(_doctor_check(
            'pymobiledevice3',
            'ok',
            f'pymobiledevice3 {pmd_version} matches pinned version {MOBILE_VERSION}.',
        ))
    elif pmd_version is None:
        checks.append(_doctor_check(
            'pymobiledevice3',
            'error',
            f'pymobiledevice3 is not installed (expected {MOBILE_VERSION}).',
            f'Install the pinned dependency: pip install pymobiledevice3=={MOBILE_VERSION}',
        ))
    else:
        checks.append(_doctor_check(
            'pymobiledevice3',
            'error',
            f'pymobiledevice3 {pmd_version} does not match pinned version {MOBILE_VERSION}.',
            f'Reinstall the pinned version: pip install --force-reinstall pymobiledevice3=={MOBILE_VERSION}',
        ))

    # 3. usbmuxd / Apple Mobile Device Service availability
    if _check_usbmuxd_available(plat):
        mux_summary = (
            'Apple Mobile Device Service (usbmuxd) is reachable on localhost:27015.'
            if is_win
            else 'usbmuxd socket is available.'
        )
        checks.append(_doctor_check('usbmuxd', 'ok', mux_summary))
    else:
        if is_win:
            mux_summary = 'Apple Mobile Device Service (usbmuxd) is unavailable on localhost:27015.'
            mux_fix = "Install Apple Devices (or iTunes) and ensure 'Apple Mobile Device Service' is running in services.msc."
        elif is_macos:
            mux_summary = 'usbmuxd socket is unavailable.'
            mux_fix = 'Reconnect your iPhone or restart usbmuxd (sudo killall -HUP usbmuxd).'
        else:
            mux_summary = 'usbmuxd socket is unavailable.'
            mux_fix = 'Install and start usbmuxd (e.g. sudo systemctl enable --now usbmuxd).'
        checks.append(_doctor_check('usbmuxd', 'error', mux_summary, mux_fix))

    # 4. Optional GStreamer readiness (non-blocking)
    if shutil.which('gst-launch-1.0') is not None:
        gst_summary = 'GStreamer (gst-launch-1.0) is installed.'
        try:
            from mirros.quicktime_usb import detect_gstreamer_h264_support
            gst_support = detect_gstreamer_h264_support()
            decoder = gst_support.get('decoder') if isinstance(gst_support, dict) else None
            if decoder:
                gst_summary = f'GStreamer ready (H.264 decoder: {decoder}).'
        except Exception:
            pass
        checks.append(_doctor_check(
            'gstreamer',
            'ok',
            gst_summary,
        ))
    else:
        if is_win:
            gst_fix = 'Install GStreamer runtime/tools and add its bin directory to PATH for optional GStreamer pipelines.'
        elif is_macos:
            gst_fix = 'Install GStreamer via Homebrew: brew install gstreamer'
        else:
            gst_fix = 'Install GStreamer tools (e.g. sudo pacman -S gstreamer / sudo apt install gstreamer1.0-tools / sudo dnf install gstreamer1).'
        checks.append(_doctor_check(
            'gstreamer',
            'warn',
            'Optional tool gst-launch-1.0 (GStreamer) was not found.',
            gst_fix,
        ))

    # 5. Optional AirPlay (uxplay) readiness (non-blocking)
    if shutil.which('uxplay') is not None:
        checks.append(_doctor_check(
            'uxplay',
            'ok',
            'UxPlay (uxplay) is installed for optional AirPlay support.',
        ))
    else:
        if is_win:
            uxplay_fix = 'Install UxPlay and add uxplay to PATH if you plan to use optional AirPlay mirroring.'
        elif is_macos:
            uxplay_fix = 'Install UxPlay via Homebrew (brew install uxplay) if you plan to use optional AirPlay mirroring.'
        else:
            uxplay_fix = 'Install uxplay via your package manager if you plan to use optional AirPlay mirroring.'
        checks.append(_doctor_check(
            'uxplay',
            'warn',
            'Optional tool uxplay (AirPlay) was not found.',
            uxplay_fix,
        ))

    # 6. Optional Linux BlueZ readiness (non-blocking)
    if is_linux:
        if shutil.which('bluetoothctl') is not None:
            bluez_status = 'ok'
            bluez_summary = 'BlueZ CLI (bluetoothctl) is installed.'
            bluez_fix = None
            try:
                from mirros.bluetooth_hid import detect_bluetooth_hid_backend
                bt_info = detect_bluetooth_hid_backend()
                if isinstance(bt_info, dict):
                    if bt_info.get('adapterPresent'):
                        bluez_summary = 'BlueZ CLI is installed (Bluetooth adapter ready).'
                    elif bt_info.get('reason') == 'no_bluetooth_adapter':
                        bluez_status = 'warn'
                        bluez_summary = 'BlueZ CLI is installed, but no Bluetooth adapter was detected.'
                        bluez_fix = 'Connect or enable a Bluetooth adapter to use optional Bluetooth HID control.'
            except Exception:
                pass
            checks.append(_doctor_check(
                'bluez',
                bluez_status,
                bluez_summary,
                bluez_fix,
            ))
        else:
            checks.append(_doctor_check(
                'bluez',
                'warn',
                'Optional tool bluetoothctl (BlueZ) was not found.',
                'Install BlueZ utilities (e.g. sudo pacman -S bluez-utils / sudo apt install bluez / sudo dnf install bluez) for optional Bluetooth HID readiness.',
            ))

    # 7. Optional Linux clipboard CLI readiness (non-blocking)
    if is_linux:
        wayland = bool(os.environ.get('WAYLAND_DISPLAY'))
        has_wl_paste = shutil.which('wl-paste') is not None
        has_xclip = shutil.which('xclip') is not None
        if wayland:
            if has_wl_paste:
                checks.append(_doctor_check(
                    'clipboard',
                    'ok',
                    'Wayland clipboard tool (wl-paste) is installed.',
                ))
            elif has_xclip:
                checks.append(_doctor_check(
                    'clipboard',
                    'warn',
                    'Running on Wayland with xclip, but wl-paste was not found.',
                    'Install wl-clipboard (e.g. sudo pacman -S wl-clipboard / sudo apt install wl-clipboard / sudo dnf install wl-clipboard) for Wayland clipboard sync.',
                ))
            else:
                checks.append(_doctor_check(
                    'clipboard',
                    'warn',
                    'No Linux clipboard CLI (wl-paste or xclip) was found.',
                    'Install wl-clipboard (e.g. sudo pacman -S wl-clipboard / sudo apt install wl-clipboard / sudo dnf install wl-clipboard) for Wayland clipboard sync.',
                ))
        else:
            if has_xclip or has_wl_paste:
                tool_name = 'xclip' if has_xclip else 'wl-paste'
                checks.append(_doctor_check(
                    'clipboard',
                    'ok',
                    f'Linux clipboard tool ({tool_name}) is installed.',
                ))
            else:
                checks.append(_doctor_check(
                    'clipboard',
                    'warn',
                    'No Linux clipboard CLI (wl-paste or xclip) was found.',
                    'Install xclip for X11 or wl-clipboard for Wayland (e.g. sudo pacman -S xclip / sudo apt install xclip).',
                ))

    # 8. Optional Screen OCR (tesseract) readiness (non-blocking)
    ocr_available = False
    try:
        from mirros.ocr import detect_tesseract
        ocr_available = bool(detect_tesseract())
    except Exception:
        ocr_available = False
    if ocr_available:
        checks.append(_doctor_check(
            'ocr',
            'ok',
            'Screen OCR (tesseract) is installed.',
        ))
    else:
        checks.append(_doctor_check(
            'ocr',
            'warn',
            'Install tesseract-ocr to enable optional Screen OCR.',
            'Install tesseract-ocr (e.g. sudo pacman -S tesseract / sudo apt install tesseract-ocr / brew install tesseract) to enable optional Screen OCR.',
        ))

    return checks


def collect_report(probe_usb=False):
    packages = {}
    for name in ('mirros', 'pymobiledevice3', 'av', 'pmd-pytcp'):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            packages[name] = None
    report = {
        'schema_version': 1,
        'created_at': datetime.now(timezone.utc).isoformat(),
        'runtime': {'python': platform.python_version(), 'platform': sys.platform,
                    'architecture': platform.machine()},
        'packages': packages,
        'tools': {name: shutil.which(name) is not None for name in
                  ('node', 'wl-copy', 'wl-paste', 'chromium', 'google-chrome', 'msedge')},
        'desktop': {'wayland': bool(os.environ.get('WAYLAND_DISPLAY'))},
        'usb': {'status': 'not_probed'},
        'recent_errors': list(_RECENT_ERRORS),
        'doctor': run_doctor_checks(),
    }
    if probe_usb:
        from mirros.device import list_connected_devices
        try:
            report['usb'] = {'status': 'ok', 'device_count': len(list_connected_devices())}
        except Exception:
            # Exceptions may contain serials, paths or device names: never export them.
            record_diagnostic_error('usb_unavailable')
            report['usb'] = {'status': 'unavailable'}
    return report


def write_report(report, path):
    """Create a private file; never overwrite an existing file or follow a symlink."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write('\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Export diagnostics without device names, UDIDs, paths, or clipboard contents.')
    parser.add_argument('--output', type=Path, help='Create a new JSON file; does not overwrite existing files.')
    parser.add_argument('--probe-usb', action='store_true', help='Probe USB devices; exports device count only.')
    args = parser.parse_args(argv)
    report = collect_report(args.probe_usb)
    if args.output:
        try:
            write_report(report, args.output)
        except OSError:
            parser.exit(1, 'Could not write the diagnostics report. Use a new path in a writable directory.\n')
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
