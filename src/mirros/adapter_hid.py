"""HID input lifecycle, gestures, buttons, display mode, and keep-awake control."""

import asyncio
import contextlib
import json
import logging
import math
import time


async def release_input(server, release_touch=True):
    """Release held input, and drop the host keyboard connection without creating one."""
    async with server._hid_lock:
        uhs = server._uhs
        keyboard = server._kb_service_id
        if uhs is not None and keyboard is not None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(uhs.send_keyboard(keyboard, []), 1)
        point = getattr(server, '_mirros_contact', None) if release_touch else None
        if uhs is not None and point is not None:
            from pymobiledevice3.remote.core_device.hid_service import TOUCHSCREEN_STATE_RELEASE
            with contextlib.suppress(Exception):
                await asyncio.wait_for(uhs.send_touchscreen(TOUCHSCREEN_STATE_RELEASE, *point), 1)
        if release_touch:
            server._mirros_contact = None
            server._mirros_contact_at = None
        if uhs is not None and keyboard is not None:
            try:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(uhs.close(), 1)
            finally:
                server._uhs = None
                server._kb_service_id = None
                server._touch_service_id = None
        server._kb_service_id = None
        server._mirros_keys_held = False


async def touch_request(server, body, original):
    """Preserve a real tap dwell even when opening HID delayed the queued down."""
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return await original(server, body)
    if not isinstance(data, dict):
        return await original(server, body)
    sent_at = getattr(server, '_mirros_contact_at', None)
    if data.get('type') == 'release' and sent_at is not None:
        # Windows asyncio clocks may wake timers early; check elapsed real time.
        while True:
            remaining = .04 - (time.perf_counter() - sent_at)
            if remaining <= 0:
                break
            await asyncio.sleep(max(.016, remaining))
    from mirros.input_health import dispatch_input
    result = await dispatch_input(server, body, original, new_gesture=data.get('type') in ('contact', 'tap'))
    if result[0] == 200:
        if data.get('type') == 'contact':
            if getattr(server, '_mirros_contact', None) is None:
                server._mirros_contact_at = time.perf_counter()
            server._mirros_contact = (data.get('x', 0), data.get('y', 0))
            if getattr(server, '_mirros_display_mode', 'dual') == 'aod':
                with contextlib.suppress(Exception):
                    server._mirros_resumed_t = asyncio.get_running_loop().time()
                    if callable(getattr(server, '_request_recovery_idr', None)):
                        server._request_recovery_idr(reason='aod_interaction')
        else:
            server._mirros_contact = None
            server._mirros_contact_at = None
    return result


async def keyboard_request(server, body, original):
    try:
        data = json.loads(body)
        usages = [int(u) for u in data.get('usages', [])]
    except (TypeError, ValueError, AttributeError):
        return await original(server, body)
    previous = getattr(server, '_mirros_keyboard_lease', None)
    if previous is not None:
        previous.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await previous
        server._mirros_keyboard_lease = None
    if data.get('detach'):
        await release_input(server)
        return 200, b'ok'
    if not usages and server._kb_service_id is None:
        return 200, b'ok'
    from mirros.input_health import dispatch_input
    result = await dispatch_input(server, body, original, new_gesture=bool(usages))
    if result[0] != 200:
        return result
    server._mirros_keys_held = bool(usages)
    if usages and getattr(server, '_mirros_display_mode', 'dual') == 'aod':
        with contextlib.suppress(Exception):
            server._mirros_resumed_t = asyncio.get_running_loop().time()
            if callable(getattr(server, '_request_recovery_idr', None)):
                server._request_recovery_idr(reason='aod_key')

    # A lost USB connection/window cannot leave a held key indefinitely.
    async def expire():
        await asyncio.sleep(5)
        # The keyboard and touch share UHS. Never close it during a click/drag.
        from mirros.control import control_lock
        while getattr(server, '_mirros_keyboard_lease', None) is asyncio.current_task():
            async with control_lock(server):
                if getattr(server, '_mirros_contact', None) is None:
                    await release_input(server, release_touch=False)
                    server._mirros_keys_held = False
                    return
            # A held finger is intentional input. Blur/disconnect still releases it.
            await asyncio.sleep(.25)

    server._mirros_keyboard_lease = asyncio.create_task(expire())
    return result


async def warm_input(server, worker):
    """Wait for backboardd to authenticate the stream before opening HID."""
    try:
        from mirros.input_health import TOUCH_AUTH_SETTLE_SECONDS
        await asyncio.sleep(TOUCH_AUTH_SETTLE_SECONDS)
        await asyncio.wait_for(server._ensure_hid(), timeout=3)
    except asyncio.CancelledError:
        raise
    except Exception:
        logging.getLogger(__name__).debug('HID warm-up deferred until first input', exc_info=True)
    await worker(server)


def get_display_mode(server):
    mode = getattr(server, '_mirros_display_mode', 'dual')
    keep_awake = getattr(server, '_mirros_keep_awake', True)
    return {'mode': mode, 'keepAwake': keep_awake}


async def set_display_mode(server, mode: str):
    if mode not in ('dual', 'aod'):
        return {'status': 'error', 'message': 'Modo de pantalla no válido.'}
    if mode == 'aod':
        if getattr(server, '_mirros_display_mode', 'dual') != 'aod':
            try:
                from pymobiledevice3.remote.core_device.hid_service import HID_BUTTON_STATE_DOWN, HID_BUTTON_STATE_UP
                from pymobiledevice3.remote.core_device.screen_stream import _NAMED_BUTTONS
                usage_page, usage_code, hold_seconds = _NAMED_BUTTONS['lock']
                # _ensure_hid acquires _hid_lock itself (asyncio locks are not reentrant).
                await server._ensure_hid()
                async with server._hid_lock:
                    indigo = getattr(server, '_indigo', None)
                    if indigo is None:
                        raise RuntimeError('HID no disponible')
                    try:
                        await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
                        await asyncio.sleep(hold_seconds)
                    finally:
                        await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
            except Exception as error:
                from mirros.diagnostics import record_diagnostic_error
                record_diagnostic_error('aod_failed')
                logging.getLogger(__name__).warning('Failed to send lock command for AOD mode: %s', error)
                return {'status': 'error', 'message': 'Could not switch the iPhone to standby mode.'}
        server._mirros_display_mode = 'aod'
        server._mirros_keep_awake = False
        return {'mode': 'aod', 'keepAwake': False}
    else:
        server._mirros_display_mode = 'dual'
        server._mirros_keep_awake = True
        event = getattr(server, '_mirros_keep_awake_event', None)
        if event is not None:
            event.set()
        return {'mode': 'dual', 'keepAwake': True}


async def wake_device(server):
    """Send a wake gesture. Authentication remains controlled by iOS."""
    was_aod = getattr(server, '_mirros_display_mode', 'dual') == 'aod'
    try:
        await server._ensure_hid()
        async with server._hid_lock:
            indigo = getattr(server, '_indigo', None)
            if was_aod and indigo is not None:
                from pymobiledevice3.remote.core_device.hid_service import HID_BUTTON_STATE_DOWN, HID_BUTTON_STATE_UP
                from pymobiledevice3.remote.core_device.screen_stream import _NAMED_BUTTONS
                usage_page, usage_code, _ = _NAMED_BUTTONS['home']
                with contextlib.suppress(Exception):
                    await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
                    await asyncio.sleep(0.04)
                    await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
                    await asyncio.sleep(0.08)
            uhs = getattr(server, '_uhs', None)
            if uhs is not None:
                from pymobiledevice3.remote.core_device.hid_service import (
                    TOUCHSCREEN_STATE_CONTACT,
                    TOUCHSCREEN_STATE_RELEASE,
                )
                start_x, start_y = 32768, 62000
                end_y = 15000
                steps = 12
                cur_y = start_y
                try:
                    await uhs.send_touchscreen(TOUCHSCREEN_STATE_CONTACT, start_x, start_y)
                    await asyncio.sleep(0.04)
                    for i in range(1, steps + 1):
                        cur_y = int(start_y + (end_y - start_y) * (i / steps))
                        await uhs.send_touchscreen(TOUCHSCREEN_STATE_CONTACT, start_x, cur_y)
                        await asyncio.sleep(0.016)
                finally:
                    await uhs.send_touchscreen(TOUCHSCREEN_STATE_RELEASE, start_x, cur_y)
            else:
                raise RuntimeError('HID unavailable')
    except Exception as error:
        from mirros.diagnostics import record_diagnostic_error
        record_diagnostic_error('wake_failed')
        logging.getLogger(__name__).warning('Failed to wake device: %s', error)
        return {'status': 'error', 'message': 'Could not send wake gesture to the iPhone.'}
    server._mirros_display_mode = 'dual'
    server._mirros_keep_awake = True
    event = getattr(server, '_mirros_keep_awake_event', None)
    if event is not None:
        event.set()
    server._consecutive_restarts = 0
    with contextlib.suppress(Exception):
        server._mirros_resumed_t = asyncio.get_running_loop().time()
    if not getattr(server, '_mirros_media_paused', False):
        if getattr(server, '_active_service', None) is not None and callable(getattr(server, '_request_recovery_idr', None)):
            with contextlib.suppress(Exception):
                server._request_recovery_idr(reason='wake')
        elif callable(getattr(server, '_ensure_fresh_stream', None)):
            asyncio.create_task(server._ensure_fresh_stream(force=True))
    return {'status': 'ok', 'mode': 'dual', 'keepAwake': True}


async def press_button_indigo(server, button_name: str) -> bool:
    """Envía un botón de hardware mediante IndigoHIDService incluso cuando DisplayService está detenido."""
    from pymobiledevice3.remote.core_device.hid_service import (
        HID_BUTTON_STATE_DOWN,
        HID_BUTTON_STATE_UP,
        IndigoHIDService,
    )
    from pymobiledevice3.remote.core_device.screen_stream import _NAMED_BUTTONS

    button_info = _NAMED_BUTTONS.get(button_name)
    if not button_info:
        return False
    usage_page, usage_code, _ = button_info
    indigo = getattr(server, '_indigo', None)
    if indigo is not None:
        try:
            await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
            await asyncio.sleep(0.05)
            await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
            return True
        except Exception:
            logging.getLogger(__name__).debug('Reintentando botón %s con sesión IndigoHID dedicada', button_name, exc_info=True)
    try:
        async with IndigoHIDService(server._rsd) as temp_indigo:
            await temp_indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
            await asyncio.sleep(0.05)
            await temp_indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
        return True
    except Exception as error:
        logging.getLogger(__name__).warning('Failed to send IndigoHID button %s: %s', button_name, error)
        return False


async def press_home_indigo(server) -> bool:
    """Envía el botón Inicio mediante IndigoHIDService incluso cuando DisplayService está detenido."""
    return await press_button_indigo(server, 'home')


HID_CONSUMER_PAGE = 0x0C
HID_USAGE_VOLUME_UP = 0x00E9
HID_USAGE_VOLUME_DOWN = 0x00EA

TOUCHSCREEN_COORD_MAX = 65535
_PINCH_MIN_COORD = 0.05
_PINCH_MAX_COORD = 0.95
_PINCH_CLAMP_MIN = 0.02
_PINCH_CLAMP_MAX = 0.98
_PINCH_MIN_SCALE = 0.25
_PINCH_MAX_SCALE = 4.0
_PINCH_MIN_STEPS = 2
_PINCH_MAX_STEPS = 20
_PINCH_BASE_RADIUS = 0.06
_PINCH_MAX_RADIUS = 0.32
_DIAG_UNIT = math.sqrt(0.5)


def validate_pinch_params(x, y, scale, steps=6) -> tuple[float, float, float, int]:
    """Validate and clamp multitouch pinch parameters.

    Rejects booleans, non-numeric values, NaN/infinity, out-of-screen coordinates
    outside [0.0, 1.0], non-positive scale, and non-integer/non-positive steps.
    Clamps valid values to x, y in [0.05, 0.95], scale in [0.25, 4.0], and
    steps in [2, 20].
    """
    if any(isinstance(v, bool) for v in (x, y, scale, steps)):
        raise ValueError('Pinch parameters must be finite numbers, not booleans.')
    try:
        fx = float(x)
        fy = float(y)
        fscale = float(scale)
    except (TypeError, ValueError) as exc:
        raise ValueError('Pinch parameters must be finite numbers.') from exc
    if not (math.isfinite(fx) and math.isfinite(fy) and math.isfinite(fscale)):
        raise ValueError('Pinch parameters must be finite numbers.')
    if not (0.0 <= fx <= 1.0) or not (0.0 <= fy <= 1.0):
        raise ValueError('Pinch coordinates must be between 0.0 and 1.0.')
    if fscale <= 0.0:
        raise ValueError('Pinch scale must be a positive number.')
    if isinstance(steps, int):
        isteps = steps
    elif isinstance(steps, float):
        if not math.isfinite(steps) or not steps.is_integer():
            raise ValueError('Pinch steps must be an integer.')
        isteps = int(steps)
    else:
        raise ValueError('Pinch steps must be an integer.')
    if isteps < 1:
        raise ValueError('Pinch steps must be at least 1.')

    clamped_x = max(_PINCH_MIN_COORD, min(_PINCH_MAX_COORD, fx))
    clamped_y = max(_PINCH_MIN_COORD, min(_PINCH_MAX_COORD, fy))
    clamped_scale = max(_PINCH_MIN_SCALE, min(_PINCH_MAX_SCALE, fscale))
    clamped_steps = max(_PINCH_MIN_STEPS, min(_PINCH_MAX_STEPS, isteps))
    return clamped_x, clamped_y, clamped_scale, clamped_steps


def _norm_to_hid_coord(value: float) -> int:
    clamped = max(_PINCH_CLAMP_MIN, min(_PINCH_CLAMP_MAX, value))
    return round(clamped * TOUCHSCREEN_COORD_MAX)


def compute_pinch_paths(
    x: float, y: float, scale: float
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """Compute two opposing diagonal (+/-45 deg) finger paths in 0..65535 HID coords."""
    if scale > 1.0:
        r0 = _PINCH_BASE_RADIUS
        r1 = min(_PINCH_MAX_RADIUS, _PINCH_BASE_RADIUS * scale)
    elif scale < 1.0:
        r0 = min(_PINCH_MAX_RADIUS, _PINCH_BASE_RADIUS / max(scale, _PINCH_MIN_SCALE))
        r1 = _PINCH_BASE_RADIUS
    else:
        r0 = _PINCH_BASE_RADIUS
        r1 = _PINCH_BASE_RADIUS

    d0 = r0 * _DIAG_UNIT
    d1 = r1 * _DIAG_UNIT
    finger0 = (
        _norm_to_hid_coord(x - d0),
        _norm_to_hid_coord(y - d0),
        _norm_to_hid_coord(x - d1),
        _norm_to_hid_coord(y - d1),
    )
    finger1 = (
        _norm_to_hid_coord(x + d0),
        _norm_to_hid_coord(y + d0),
        _norm_to_hid_coord(x + d1),
        _norm_to_hid_coord(y + d1),
    )
    return finger0, finger1


async def _dispatch_pinch(
    uhs,
    paths: tuple[tuple[int, int, int, int], tuple[int, int, int, int]],
    steps: int,
    service_id: int,
    step_delay: float = 0.016,
) -> None:
    from pymobiledevice3.remote.core_device.hid_service import TouchscreenContact

    def _frame(t: float, touching: bool = True) -> list[TouchscreenContact]:
        return [
            TouchscreenContact(
                identity,
                round(x1 + (x2 - x1) * t),
                round(y1 + (y2 - y1) * t),
                touching,
            )
            for identity, (x1, y1, x2, y2) in enumerate(paths)
        ]

    last_t = 0.0
    contact_sent = False
    released = False
    try:
        await uhs.send_multitouch(_frame(0.0, touching=True), service_id=service_id)
        contact_sent = True
        for i in range(1, steps + 1):
            await asyncio.sleep(step_delay)
            last_t = i / steps
            await uhs.send_multitouch(_frame(last_t, touching=True), service_id=service_id)
        await uhs.send_multitouch(_frame(1.0, touching=False), service_id=service_id)
        released = True
    finally:
        if contact_sent and not released:
            with contextlib.suppress(Exception):
                await uhs.send_multitouch(_frame(last_t, touching=False), service_id=service_id)


async def send_pinch_gesture(server, x, y, scale, steps=6) -> dict:
    """Send a two-finger pinch-to-zoom gesture centered at normalized (x, y)."""
    nx, ny, nscale, nsteps = validate_pinch_params(x, y, scale, steps)
    paths = compute_pinch_paths(nx, ny, nscale)

    from pymobiledevice3.remote.core_device.hid_service import (
        DIGITIZER_SURFACE_MAIN_TOUCHSCREEN,
        UniversalHIDServiceService,
    )

    service_id = getattr(server, '_touch_service_id', None) or DIGITIZER_SURFACE_MAIN_TOUCHSCREEN
    uhs = getattr(server, '_uhs', None)
    hid_lock = getattr(server, '_hid_lock', None)

    try:
        if uhs is not None:
            if hid_lock is not None:
                async with hid_lock:
                    await _dispatch_pinch(uhs, paths, nsteps, service_id)
            else:
                await _dispatch_pinch(uhs, paths, nsteps, service_id)
        else:
            async with UniversalHIDServiceService(server._rsd) as temp_uhs:
                await _dispatch_pinch(temp_uhs, paths, nsteps, service_id)
    except Exception as error:
        from mirros.diagnostics import record_diagnostic_error
        record_diagnostic_error('pinch_failed')
        logging.getLogger(__name__).warning('Failed to send pinch gesture: %s', error)
        return {'status': 'error', 'message': 'Could not send pinch gesture to the iPhone.'}

    if getattr(server, '_mirros_display_mode', 'dual') == 'aod':
        with contextlib.suppress(Exception):
            server._mirros_resumed_t = asyncio.get_running_loop().time()
            if callable(getattr(server, '_request_recovery_idr', None)):
                server._request_recovery_idr(reason='aod_interaction')

    return {'status': 'ok', 'x': nx, 'y': ny, 'scale': nscale}


async def _send_pc_only_audio_steps(indigo, *, down_steps: int = 16, up_steps: int = 1, step_delay: float = 0.025) -> None:
    from pymobiledevice3.remote.core_device.hid_service import HID_BUTTON_STATE_DOWN, HID_BUTTON_STATE_UP

    for _ in range(down_steps):
        await indigo.send_button(HID_CONSUMER_PAGE, HID_USAGE_VOLUME_DOWN, HID_BUTTON_STATE_DOWN)
        await asyncio.sleep(step_delay)
        await indigo.send_button(HID_CONSUMER_PAGE, HID_USAGE_VOLUME_DOWN, HID_BUTTON_STATE_UP)
        await asyncio.sleep(step_delay)
    for _ in range(up_steps):
        await indigo.send_button(HID_CONSUMER_PAGE, HID_USAGE_VOLUME_UP, HID_BUTTON_STATE_DOWN)
        await asyncio.sleep(step_delay)
        await indigo.send_button(HID_CONSUMER_PAGE, HID_USAGE_VOLUME_UP, HID_BUTTON_STATE_UP)
        await asyncio.sleep(step_delay)


async def set_pc_only_audio(server):
    """Lower iPhone speaker to step 1 (16x Volume Down, 1x Volume Up) without muting PC audio."""
    from pymobiledevice3.remote.core_device.hid_service import IndigoHIDService

    indigo = getattr(server, '_indigo', None)
    hid_lock = getattr(server, '_hid_lock', None)
    if indigo is not None:
        try:
            if hid_lock is not None:
                async with hid_lock:
                    await _send_pc_only_audio_steps(indigo)
            else:
                await _send_pc_only_audio_steps(indigo)
            return {'status': 'ok'}
        except Exception:
            logging.getLogger(__name__).debug('Retrying PC-only audio with dedicated IndigoHID session', exc_info=True)
    try:
        async with IndigoHIDService(server._rsd) as temp_indigo:
            await _send_pc_only_audio_steps(temp_indigo)
        return {'status': 'ok'}
    except Exception as error:
        logging.getLogger(__name__).warning('Failed to set PC-only audio via IndigoHID: %s', error)
        return {'status': 'error', 'message': 'Could not adjust iPhone volume for PC-only audio.'}


async def trigger_app_switcher(server):
    """Abre el selector de aplicaciones de iOS (multitarea / apps en segundo plano)."""
    try:
        await server._ensure_hid()
        async with server._hid_lock:
            uhs = getattr(server, '_uhs', None)
            if uhs is not None:
                from pymobiledevice3.remote.core_device.hid_service import (
                    TOUCHSCREEN_STATE_CONTACT,
                    TOUCHSCREEN_STATE_RELEASE,
                )
                start_x, start_y = 32768, 64500
                end_y = 38000
                steps = 10
                cur_y = start_y
                try:
                    await uhs.send_touchscreen(TOUCHSCREEN_STATE_CONTACT, start_x, start_y)
                    await asyncio.sleep(0.02)
                    for i in range(1, steps + 1):
                        cur_y = int(start_y + (end_y - start_y) * (i / steps))
                        await uhs.send_touchscreen(TOUCHSCREEN_STATE_CONTACT, start_x, cur_y)
                        await asyncio.sleep(0.015)
                    # Pausa en el centro para que iOS active el App Switcher
                    await asyncio.sleep(0.35)
                finally:
                    await uhs.send_touchscreen(TOUCHSCREEN_STATE_RELEASE, start_x, cur_y)
                return {'status': 'ok', 'method': 'gesture'}

            indigo = getattr(server, '_indigo', None)
            if indigo is not None:
                from pymobiledevice3.remote.core_device.hid_service import HID_BUTTON_STATE_DOWN, HID_BUTTON_STATE_UP
                from pymobiledevice3.remote.core_device.screen_stream import _NAMED_BUTTONS
                usage_page, usage_code, _ = _NAMED_BUTTONS['home']
                await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
                await asyncio.sleep(0.05)
                await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
                await asyncio.sleep(0.08)
                await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_DOWN)
                await asyncio.sleep(0.05)
                await indigo.send_button(usage_page, usage_code, HID_BUTTON_STATE_UP)
                return {'status': 'ok', 'method': 'double-home'}
            raise RuntimeError('HID unavailable')
    except Exception as error:
        from mirros.diagnostics import record_diagnostic_error
        record_diagnostic_error('app_switcher_failed')
        logging.getLogger(__name__).warning('Failed to open app switcher: %s', error)
        return {'status': 'error', 'message': 'Could not open the app switcher.'}


async def controlled_keep_awake(server):
    """Maintain CoreDevice power assertions while display keep-awake is enabled."""
    assertion_timeout = 300
    refresh_interval = 120
    event = getattr(server, '_mirros_keep_awake_event', None)
    if event is None:
        event = asyncio.Event()
        server._mirros_keep_awake_event = event
    try:
        while True:
            if getattr(server, '_mirros_keep_awake', True):
                try:
                    from pymobiledevice3.services.power_assertion import PowerAssertionService
                    svc = PowerAssertionService(server._rsd)
                    async with svc.create_power_assertion(
                        "PreventUserIdleSystemSleep",
                        "pymobiledevice3.serve-web",
                        assertion_timeout,
                        "MirrOS keeping device awake for screen mirroring",
                    ):
                        pass
                except Exception:
                    logging.getLogger(__name__).debug("keep-awake renew failed", exc_info=True)
            event.clear()
            try:
                await asyncio.wait_for(event.wait(), timeout=refresh_interval)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                return
    except asyncio.CancelledError:
        return
    except Exception:
        logging.getLogger(__name__).warning("keep-awake loop crashed", exc_info=True)
