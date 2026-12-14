"""Automatic physical screen dimming via iOS Shortcuts (Reduce White Point + 0% brightness)."""

import asyncio
import contextlib
import logging
from typing import Any, Optional

from mirros.adapter_hid import press_home_indigo
from mirros import brightness

DEFAULT_DIM_SHORTCUT = 'MirrOS Dim'
DEFAULT_RESTORE_SHORTCUT = 'MirrOS Restore'
DIM_ACTION_TIMEOUT = 6.0

# USB HID Consumer Page (0x0C) display brightness controls (silent, no Spotlight).
HID_PAGE_CONSUMER = 0x0C
HID_USAGE_BRIGHTNESS_UP = 0x006F
HID_USAGE_BRIGHTNESS_DOWN = 0x0070
DEFAULT_DIM_STEPS = 22
DEFAULT_RESTORE_STEPS = 10
MAX_HID_BRIGHTNESS_STEPS = 24
HID_RESTORE_BATCH_STEPS = 2
HID_RESTORE_TOLERANCE = 1500

# USB HID Keyboard/Keypad usage page (0x07) constants.
HID_MOD_LSHIFT = 0xE1
HID_MOD_LGUI = 0xE3  # Command on iOS / macOS
HID_KEY_A = 0x04
HID_KEY_RETURN = 0x28
HID_KEY_ESCAPE = 0x29
HID_KEY_BACKSPACE = 0x2A
HID_KEY_SPACE = 0x2C
HID_KEY_MINUS = 0x2D


def sanitize_shortcut_name(name: Any, fallback: str) -> str:
    """Return a safe, bounded iOS Shortcut name."""
    if not isinstance(name, str):
        return fallback
    cleaned = ' '.join(name.strip().split())
    if not cleaned or len(cleaned) > 80:
        return fallback
    return cleaned


def char_to_hid_usages(ch: str) -> Optional[list[int]]:
    """Map ASCII alphanumeric, space, and dash characters to HID usage page 0x07 codes."""
    if 'a' <= ch <= 'z':
        return [0x04 + (ord(ch) - ord('a'))]
    if 'A' <= ch <= 'Z':
        return [HID_MOD_LSHIFT, 0x04 + (ord(ch) - ord('A'))]
    if '1' <= ch <= '9':
        return [0x1E + (ord(ch) - ord('1'))]
    if ch == '0':
        return [0x27]
    if ch == ' ':
        return [HID_KEY_SPACE]
    if ch == '-':
        return [HID_KEY_MINUS]
    if ch == '_':
        return [HID_MOD_LSHIFT, HID_KEY_MINUS]
    return None


def _get_dim_lock(server) -> asyncio.Lock:
    lock = getattr(server, '_mirros_dim_lock', None)
    if lock is None:
        lock = asyncio.Lock()
        server._mirros_dim_lock = lock
    return lock


def get_screen_dim_state(server) -> dict[str, Any]:
    return {
        'active': bool(getattr(server, '_mirros_dim_active', False)),
        'dimShortcut': getattr(server, '_mirros_dim_shortcut', DEFAULT_DIM_SHORTCUT),
        'restoreShortcut': getattr(server, '_mirros_restore_shortcut', DEFAULT_RESTORE_SHORTCUT),
    }


async def _tap_keys(uhs, kb_id: int, usages: list[int], hold: float, gap: float) -> None:
    await uhs.send_keyboard(kb_id, usages)
    if hold > 0:
        await asyncio.sleep(hold)
    await uhs.send_keyboard(kb_id, [])
    if gap > 0:
        await asyncio.sleep(gap)


async def run_ios_shortcut_via_spotlight(
    server,
    shortcut_name: str,
    *,
    key_delay: float = 0.035,
    home_delay: float = 0.55,
    spotlight_delay: float = 0.45,
    match_delay: float = 1.15,
    post_delay: float = 0.45,
) -> None:
    """Open Search from the Home Screen and invoke a named iOS Shortcut."""
    from pymobiledevice3.remote.core_device.hid_service import (
        DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
        TOUCHSCREEN_STATE_CONTACT,
        TOUCHSCREEN_STATE_RELEASE,
    )

    await server._ensure_keyboard()
    hid_lock = getattr(server, '_hid_lock', None)
    uhs = getattr(server, '_uhs', None)
    kb_id = getattr(server, '_kb_service_id', None)
    if uhs is None or kb_id is None:
        raise RuntimeError('Virtual keyboard is unavailable.')

    async def _sequence() -> None:
        try:
            await uhs.send_keyboard(kb_id, [])
            # Command-Space is not reliably handled by foreground iPhone apps.
            if not await press_home_indigo(server):
                raise RuntimeError('Could not open the iPhone Home Screen.')
            await asyncio.sleep(home_delay)
            x, y = 32768, 23000
            try:
                for y in range(23000, 44000, 1500):
                    await uhs.send_touchscreen(
                        TOUCHSCREEN_STATE_CONTACT, x, y, service_id=DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
                    )
                    await asyncio.sleep(0.017)
            finally:
                await uhs.send_touchscreen(
                    TOUCHSCREEN_STATE_RELEASE, x, y, service_id=DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
                )
            await asyncio.sleep(spotlight_delay)
            # Clear any previous query (Cmd + A, Backspace)
            await _tap_keys(uhs, kb_id, [HID_MOD_LGUI, HID_KEY_A], 0.025, 0.025)
            await _tap_keys(uhs, kb_id, [HID_KEY_BACKSPACE], 0.025, 0.04)
            # Type shortcut name
            for ch in shortcut_name:
                usages = char_to_hid_usages(ch)
                if usages is None:
                    continue
                await _tap_keys(uhs, kb_id, usages, key_delay, key_delay)
            if match_delay > 0:
                await asyncio.sleep(match_delay)
            # Tap the Top Hit shortcut card directly (Return does not reliably
            # execute Shortcuts in iOS Spotlight).
            top_hit_x, top_hit_y = 32768, 13800
            await uhs.send_touchscreen(
                TOUCHSCREEN_STATE_CONTACT, top_hit_x, top_hit_y, service_id=DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
            )
            await asyncio.sleep(0.06)
            await uhs.send_touchscreen(
                TOUCHSCREEN_STATE_RELEASE, top_hit_x, top_hit_y, service_id=DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
            )
            if post_delay > 0:
                await asyncio.sleep(post_delay)
        finally:
            with contextlib.suppress(Exception):
                await uhs.send_keyboard(kb_id, [])

    if hid_lock is not None:
        async with hid_lock:
            await _sequence()
    else:
        await _sequence()


async def read_hardware_brightness(server, timeout: float = 1.5) -> Optional[int]:
    """Read the current OLED backlight level (0..65536) from AppleARMBacklight when available."""
    rsd = getattr(server, '_rsd', None)
    if rsd is None:
        return None
    try:
        from pymobiledevice3.services.diagnostics import DiagnosticsService

        async def _query() -> Optional[int]:
            async with DiagnosticsService(rsd) as diag:
                bl = await diag.ioregistry(name='AppleARMBacklight')
                if not isinstance(bl, dict):
                    return None
                val = (bl.get('IODisplayParameters') or {}).get('brightness', {}).get('value')
                return int(val) if isinstance(val, (int, float)) else None

        return await asyncio.wait_for(_query(), timeout=timeout)
    except Exception:
        return None


async def adjust_brightness_via_hid(
    server,
    direction: str,
    *,
    steps: Optional[int] = None,
    step_delay: float = 0.025,
) -> bool:
    """Silently dim or restore the iPhone display using Consumer Page HID brightness keys.

    Returns True when IndigoHIDService handled the request, or False when Indigo is unavailable
    so callers can fall back to the Spotlight shortcut flow.
    """
    started = getattr(server, '_mirros_started', None)
    if started is not None and getattr(server, '_uhs', None) is None:
        from mirros.input_health import TOUCH_AUTH_SETTLE_SECONDS
        remaining = TOUCH_AUTH_SETTLE_SECONDS - (asyncio.get_running_loop().time() - started)
        if 0 < remaining <= TOUCH_AUTH_SETTLE_SECONDS:
            await asyncio.sleep(remaining)
    ensure_hid = getattr(server, '_ensure_hid', None)
    if callable(ensure_hid):
        await ensure_hid()
    indigo = getattr(server, '_indigo', None)
    if indigo is None or not callable(getattr(indigo, 'send_button', None)):
        return False

    from pymobiledevice3.remote.core_device.hid_service import (
        HID_BUTTON_STATE_DOWN,
        HID_BUTTON_STATE_UP,
    )

    usage = HID_USAGE_BRIGHTNESS_DOWN if direction == 'down' else HID_USAGE_BRIGHTNESS_UP
    hid_lock = getattr(server, '_hid_lock', None)

    async def _pulse(n: int) -> None:
        async def _send() -> None:
            for _ in range(int(n)):
                await indigo.send_button(HID_PAGE_CONSUMER, usage, HID_BUTTON_STATE_DOWN)
                if step_delay > 0:
                    await asyncio.sleep(step_delay)
                await indigo.send_button(HID_PAGE_CONSUMER, usage, HID_BUTTON_STATE_UP)
                if step_delay > 0:
                    await asyncio.sleep(step_delay)

        if hid_lock is not None:
            async with hid_lock:
                await _send()
        else:
            await _send()

    if steps is not None:
        if steps > 0:
            await _pulse(steps)
        return True

    if direction == 'down':
        current = await read_hardware_brightness(server)
        if current is not None and current > 0:
            server._mirros_dim_saved_brightness = current
        await _pulse(DEFAULT_DIM_STEPS)
        return True

    saved = getattr(server, '_mirros_dim_saved_brightness', None)
    current = await read_hardware_brightness(server) if saved is not None else None
    if saved is not None and current is not None:
        sent = 0
        while current < saved - HID_RESTORE_TOLERANCE and sent < MAX_HID_BRIGHTNESS_STEPS:
            batch = min(HID_RESTORE_BATCH_STEPS, MAX_HID_BRIGHTNESS_STEPS - sent)
            await _pulse(batch)
            sent += batch
            updated = await read_hardware_brightness(server, timeout=0.8)
            if updated is None or updated <= current:
                break
            current = updated
    else:
        await _pulse(DEFAULT_RESTORE_STEPS)
    server._mirros_dim_saved_brightness = None
    return True


async def apply_screen_dim(
    server,
    *,
    dim_shortcut: Any = DEFAULT_DIM_SHORTCUT,
    restore_shortcut: Any = DEFAULT_RESTORE_SHORTCUT,
    force: bool = False,
    timeout: float = DIM_ACTION_TIMEOUT,
) -> dict[str, Any]:
    """Run the iOS dim shortcut (idempotent unless force=True so saved brightness is not overwritten)."""
    clean_dim = sanitize_shortcut_name(dim_shortcut, DEFAULT_DIM_SHORTCUT)
    clean_restore = sanitize_shortcut_name(restore_shortcut, DEFAULT_RESTORE_SHORTCUT)

    async with _get_dim_lock(server):
        if getattr(server, '_mirros_dim_active', False) and not force:
            return {
                'status': 'ok',
                'alreadyActive': True,
                **get_screen_dim_state(server),
            }
        try:
            # Write ahead: USB can disappear immediately after dimming.
            brightness.remember(clean_restore)
            used_hid = await asyncio.wait_for(adjust_brightness_via_hid(server, 'down'), timeout=timeout)
            if not used_hid:
                await asyncio.wait_for(run_ios_shortcut_via_spotlight(server, clean_dim), timeout=timeout)
        except Exception as error:
            from mirros.diagnostics import record_diagnostic_error
            record_diagnostic_error('screen_dim_failed')
            logging.getLogger(__name__).warning('Failed to trigger dim shortcut %r: %s', clean_dim, error)
            return {
                'status': 'error',
                'active': bool(getattr(server, '_mirros_dim_active', False)),
                'dimShortcut': clean_dim,
                'restoreShortcut': clean_restore,
                'message': 'Could not run the iPhone dim shortcut.',
            }
        server._mirros_dim_shortcut = clean_dim
        server._mirros_restore_shortcut = clean_restore
        server._mirros_dim_active = True
        return {
            'status': 'ok',
            'active': True,
            'dimShortcut': clean_dim,
            'restoreShortcut': clean_restore,
        }


async def restore_screen_dim(
    server,
    *,
    restore_shortcut: Any = None,
    reason: str = 'manual',
    force: bool = False,
    timeout: float = DIM_ACTION_TIMEOUT,
) -> dict[str, Any]:
    """Run the iOS restore shortcut to recover previous brightness and turn off Reduce White Point."""
    async with _get_dim_lock(server):
        fallback = getattr(server, '_mirros_restore_shortcut', DEFAULT_RESTORE_SHORTCUT)
        clean_restore = sanitize_shortcut_name(restore_shortcut, fallback)
        clean_dim = getattr(server, '_mirros_dim_shortcut', DEFAULT_DIM_SHORTCUT)
        if not getattr(server, '_mirros_dim_active', False) and not force:
            return {
                'status': 'ok',
                'active': False,
                'skipped': True,
                'dimShortcut': clean_dim,
                'restoreShortcut': clean_restore,
            }
        try:
            used_hid = await asyncio.wait_for(adjust_brightness_via_hid(server, 'up'), timeout=timeout)
            if not used_hid:
                await asyncio.wait_for(run_ios_shortcut_via_spotlight(server, clean_restore), timeout=timeout)
        except Exception as error:
            from mirros.diagnostics import record_diagnostic_error
            record_diagnostic_error('screen_restore_failed')
            logging.getLogger(__name__).warning('Failed to trigger restore shortcut %r (%s): %s', clean_restore, reason, error)
            return {
                'status': 'error',
                'active': bool(getattr(server, '_mirros_dim_active', False)),
                'dimShortcut': clean_dim,
                'restoreShortcut': clean_restore,
                'message': 'Could not run the iPhone restore shortcut.',
            }
        server._mirros_restore_shortcut = clean_restore
        server._mirros_dim_active = False
        brightness.clear(getattr(server, '_mirros_recovery_udid', None))
        return {
            'status': 'ok',
            'active': False,
            'dimShortcut': clean_dim,
            'restoreShortcut': clean_restore,
        }
