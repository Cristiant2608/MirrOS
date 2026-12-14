"""Bounded HID dispatch and recovery of expired Windows control connections."""

import asyncio
import contextlib
import logging
import time

IDLE_REFRESH_SECONDS = 30
# HID deadline < WebSocket dispatch deadline (5 s) < viewer ACK deadline (6 s).
INPUT_TIMEOUT_SECONDS = 3
# backboardd re-matches dtuhidd surfaces against mediastreamstart asynchronously.
TOUCH_AUTH_SETTLE_SECONDS = 0.6
TOUCH_AUTH_RECOVERY_COOLDOWN = 4.0


def input_status(server):
    stats = getattr(server, '_mirros_input_stats', {})
    last = getattr(server, '_mirros_input_last_success', None)
    return {
        **{key: stats.get(key, 0) for key in ('commands', 'failures', 'timeouts', 'resets', 'consecutive_failures', 'auth_recoveries')},
        'last_error': stats.get('last_error'),
        'last_reset_reason': stats.get('last_reset_reason'),
        'idle_seconds': round(max(0, time.monotonic() - last), 1) if last is not None else None,
        'hid_connected': getattr(server, '_uhs', None) is not None,
    }


async def reset_input(server, reason):
    """Forget dead handles before awaiting cleanup; never replay a gesture."""
    stats = getattr(server, '_mirros_input_stats', None)
    if stats is None:
        stats = server._mirros_input_stats = {}
    async with server._hid_lock:
        uhs, indigo = getattr(server, '_uhs', None), getattr(server, '_indigo', None)
        keyboard = getattr(server, '_kb_service_id', None)
        contact = getattr(server, '_mirros_contact', None)
        server._uhs = server._indigo = server._kb_service_id = server._touch_service_id = None
        server._mirros_contact = server._mirros_contact_at = None
        server._mirros_keys_held = False
        stats['resets'] = stats.get('resets', 0) + 1
        stats['last_reset_reason'] = reason
        # Closing the old connection unregisters its virtual keyboard as well.
        if uhs is not None:
            if keyboard is not None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(uhs.send_keyboard(keyboard, []), .15)
            if contact is not None:
                from pymobiledevice3.remote.core_device.hid_service import TOUCHSCREEN_STATE_RELEASE
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(uhs.send_touchscreen(TOUCHSCREEN_STATE_RELEASE, *contact), .15)
        for service in (uhs, indigo):
            if service is not None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(service.close(), .2)
    logging.getLogger(__name__).info('HID transport reset: %s', reason)


async def recover_touch_auth(server, *, settle: float = TOUCH_AUTH_SETTLE_SECONDS, cooldown: float = TOUCH_AUTH_RECOVERY_COOLDOWN) -> bool:
    """Re-authenticate dtuhidd with backboardd when digitizer events are dropped as externalAccessory."""
    if getattr(server, '_mirros_media_paused', False) or getattr(server, '_mirros_display_mode', 'dual') == 'aod':
        return False
    now = time.monotonic()
    last_attempt = getattr(server, '_mirros_touch_auth_recovery_at', 0.0)
    if now - last_attempt < cooldown:
        return False
    lock = getattr(server, '_mirros_touch_auth_lock', None)
    if lock is None:
        lock = asyncio.Lock()
        server._mirros_touch_auth_lock = lock
    if lock.locked():
        return False
    async with lock:
        now = time.monotonic()
        if now - getattr(server, '_mirros_touch_auth_recovery_at', 0.0) < cooldown:
            return False
        server._mirros_touch_auth_recovery_at = now
        stats = getattr(server, '_mirros_input_stats', None)
        if stats is None:
            stats = server._mirros_input_stats = {}
        stats['auth_recoveries'] = stats.get('auth_recoveries', 0) + 1
        stats['last_error'] = 'hid_unauthenticated'
        from mirros.diagnostics import record_diagnostic_error
        record_diagnostic_error('hid_unauthenticated')
        log = logging.getLogger(__name__)
        log.warning('backboardd dropped touch as externalAccessory; re-authenticating media stream and HID')
        await reset_input(server, 'backboardd_unauthenticated')
        fresh = getattr(server, '_ensure_fresh_stream', None)
        if callable(fresh):
            try:
                await asyncio.wait_for(fresh(force=True), timeout=12.0)
            except Exception as error:
                log.warning('Could not refresh media stream for touch re-auth: %s', error)
                return False
        if settle > 0:
            await asyncio.sleep(settle)
        ensure_hid = getattr(server, '_ensure_hid', None)
        if callable(ensure_hid):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(ensure_hid(), timeout=3.0)
        return True


async def dispatch_input(server, body, original, *, new_gesture=False):
    """An ACK timeout cannot leave RemoteXPC handles cached indefinitely."""
    stats = getattr(server, '_mirros_input_stats', None)
    if stats is None:
        stats = server._mirros_input_stats = {}
    last = getattr(server, '_mirros_input_last_success', None)
    if (new_gesture and last is not None and time.monotonic() - last >= IDLE_REFRESH_SECONDS
            and getattr(server, '_mirros_contact', None) is None
            and not getattr(server, '_mirros_keys_held', False)
            and getattr(server, '_uhs', None) is not None):
        await reset_input(server, 'idle_refresh')
    stats['commands'] = stats.get('commands', 0) + 1
    try:
        result = await asyncio.wait_for(original(server, body), INPUT_TIMEOUT_SECONDS)
        if result[0] < 500:
            if result[0] == 200:
                server._mirros_input_last_success = time.monotonic()
                stats['consecutive_failures'] = 0
            return result
        reason = 'hid_rejected'
    except asyncio.TimeoutError:
        reason = 'hid_timeout'
        stats['timeouts'] = stats.get('timeouts', 0) + 1
    except asyncio.CancelledError:
        # The enclosing WebSocket deadline can interrupt a response mid-frame.
        await reset_input(server, 'cancelled_dispatch')
        raise
    except Exception:
        reason = 'hid_transport_failed'
    stats['last_error'] = reason
    stats['failures'] = stats.get('failures', 0) + 1
    stats['consecutive_failures'] = stats.get('consecutive_failures', 0) + 1
    from mirros.diagnostics import record_diagnostic_error
    record_diagnostic_error(reason)
    await reset_input(server, reason)
    return 503, b'Input connection reset. Try the gesture again.'
