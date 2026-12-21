"""CoreDevice background monitors for lock/StandBy state and primary display orientation."""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import logging
import time
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

# Matches pymobiledevice3.remote.core_device.device_info._ORIENTATION_DEGREES
# (rot0=0, rot90=90, rot180=180, rot270=-90) and MirrOS frontend/adapter_device conventions.
ORIENTATION_MAP: dict[str, str] = {
    'rot0': 'portrait',
    'rot90': 'landscapeRight',
    'rot180': 'portraitUpsideDown',
    'rot270': 'landscapeLeft',
}

REDIM_DEBOUNCE_SECONDS: float = 2.0
REDIM_SETTLE_DELAY_SECONDS: float = 0.35


def _default_lock_state() -> dict[str, Any]:
    return {
        'lockScreenVisible': None,
        'standByVisible': None,
        'supported': False,
        'updatedAt': None,
    }


def get_lock_state(server: Any) -> dict[str, Any]:
    """Return the latest known iPhone lock screen / StandBy state."""
    state = getattr(server, '_mirros_lock_state', None)
    if not isinstance(state, dict):
        return _default_lock_state()
    return {
        'lockScreenVisible': state.get('lockScreenVisible'),
        'standByVisible': state.get('standByVisible'),
        'supported': bool(state.get('supported', False)),
        'updatedAt': state.get('updatedAt'),
    }


def extract_primary_orientation(snapshot: Any) -> Optional[str]:
    """Extract and map the primary display orientation from a CoreDevice display info snapshot."""
    if not isinstance(snapshot, dict):
        return None
    displays = snapshot.get('displays')
    if not isinstance(displays, list):
        return None

    primary_display: Optional[dict[str, Any]] = None
    for display in displays:
        if isinstance(display, dict) and display.get('primary') is True:
            primary_display = display
            break
    if primary_display is None:
        for display in displays:
            if isinstance(display, dict) and display.get('displayId') == 1:
                primary_display = display
                break
    if primary_display is None:
        return None

    raw_orientation = primary_display.get('currentOrientation')
    if not isinstance(raw_orientation, str):
        return None
    return ORIENTATION_MAP.get(raw_orientation)


async def _invoke_callback(callback: Optional[Callable[[Any], Any]], value: Any) -> None:
    if callback is None:
        return
    try:
        result = callback(value)
        if inspect.isawaitable(result):
            await result
    except asyncio.CancelledError:
        raise
    except Exception as error:
        logger.debug('Device monitor callback failed: %s', error)


def maybe_redim_on_unlock(
    server: Any,
    prev_locked: Optional[bool],
    now_locked: Optional[bool],
    *,
    debounce_seconds: Optional[float] = None,
    delay_seconds: Optional[float] = None,
) -> Optional[asyncio.Task[None]]:
    """Trigger a debounced, non-blocking silent re-dim when unlocking while screen dim is active."""
    if prev_locked is not True or now_locked is not False:
        return None
    if not getattr(server, '_mirros_dim_active', False):
        return None
    if getattr(server, '_mirros_session_ending', False):
        return None

    effective_debounce = REDIM_DEBOUNCE_SECONDS if debounce_seconds is None else debounce_seconds
    effective_delay = REDIM_SETTLE_DELAY_SECONDS if delay_seconds is None else delay_seconds

    existing_task = getattr(server, '_mirros_redim_task', None)
    if existing_task is not None and not existing_task.done():
        return None

    now = time.monotonic()
    last_redim_t = getattr(server, '_mirros_last_redim_t', None)
    if isinstance(last_redim_t, (int, float)) and (now - last_redim_t) < effective_debounce:
        return None

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None

    server._mirros_last_redim_t = now

    async def _run_redim() -> None:
        try:
            if effective_delay > 0:
                await asyncio.sleep(effective_delay)
            if not getattr(server, '_mirros_dim_active', False) or getattr(server, '_mirros_session_ending', False):
                return
            from mirros import screen_dim

            await screen_dim.apply_screen_dim(
                server,
                dim_shortcut=getattr(server, '_mirros_dim_shortcut', screen_dim.DEFAULT_DIM_SHORTCUT),
                restore_shortcut=getattr(server, '_mirros_restore_shortcut', screen_dim.DEFAULT_RESTORE_SHORTCUT),
                force=True,
            )
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.debug('Background re-dim on unlock failed: %s', error)
        finally:
            if getattr(server, '_mirros_redim_task', None) is asyncio.current_task():
                server._mirros_redim_task = None

    task: asyncio.Task[None] = loop.create_task(_run_redim())
    server._mirros_redim_task = task
    return task


async def _standby_state_monitor_loop(
    server: Any,
    on_lock_change: Optional[Callable[[dict[str, Any]], Any]] = None,
) -> None:
    rsd = getattr(server, '_rsd', None)
    if rsd is None:
        return
    try:
        from pymobiledevice3.remote.core_device.device_info import DeviceInfoService

        async with DeviceInfoService(rsd) as service:
            stream_fn = getattr(service, 'standby_state_updates', None)
            if not callable(stream_fn):
                logger.debug('DeviceInfoService.standby_state_updates is unavailable')
                return
            async for event in stream_fn():
                if not isinstance(event, dict):
                    continue
                raw_locked = event.get('lockScreenVisible')
                raw_standby = event.get('standByVisible')
                if not isinstance(raw_locked, bool) and not isinstance(raw_standby, bool):
                    continue
                now_locked = raw_locked if isinstance(raw_locked, bool) else None
                now_standby = raw_standby if isinstance(raw_standby, bool) else None

                prev = getattr(server, '_mirros_lock_state', None)
                prev_locked = prev.get('lockScreenVisible') if isinstance(prev, dict) else None
                prev_standby = prev.get('standByVisible') if isinstance(prev, dict) else None

                new_state = {
                    'lockScreenVisible': now_locked,
                    'standByVisible': now_standby,
                    'supported': True,
                    'updatedAt': time.time(),
                }
                server._mirros_lock_state = new_state

                if now_locked != prev_locked or now_standby != prev_standby:
                    maybe_redim_on_unlock(server, prev_locked, now_locked)
                    await _invoke_callback(on_lock_change, dict(new_state))
    except asyncio.CancelledError:
        raise
    except Exception as error:
        logger.debug('StandBy/lock state monitor stopped: %s', error)


async def _display_info_monitor_loop(
    server: Any,
    on_orientation_change: Optional[Callable[[str], Any]] = None,
) -> None:
    rsd = getattr(server, '_rsd', None)
    if rsd is None:
        return
    try:
        from pymobiledevice3.remote.core_device.device_info import DeviceInfoService

        async with DeviceInfoService(rsd) as service:
            stream_fn = getattr(service, 'display_info_updates', None)
            if not callable(stream_fn):
                logger.debug('DeviceInfoService.display_info_updates is unavailable')
                return
            async for snapshot in stream_fn():
                orientation = extract_primary_orientation(snapshot)
                if orientation is None:
                    continue
                server._mirros_display_monitor_active = True
                prev = getattr(server, '_mirros_last_orientation', None)
                server._mirros_last_orientation = orientation
                if orientation != prev:
                    await _invoke_callback(on_orientation_change, orientation)
    except asyncio.CancelledError:
        raise
    except Exception as error:
        logger.debug('Display info orientation monitor stopped: %s', error)
    finally:
        server._mirros_display_monitor_active = False


def start_device_monitors(
    server: Any,
    on_lock_change: Optional[Callable[[dict[str, Any]], Any]] = None,
    on_orientation_change: Optional[Callable[[str], Any]] = None,
) -> list[asyncio.Task[None]]:
    """Start background CoreDevice monitor tasks for lock/StandBy state and display orientation."""
    if not isinstance(getattr(server, '_mirros_lock_state', None), dict):
        server._mirros_lock_state = _default_lock_state()

    existing = getattr(server, '_mirros_device_monitor_tasks', None)
    if isinstance(existing, list):
        active = [task for task in existing if not task.done()]
        if active:
            server._mirros_device_monitor_tasks = active
            return list(active)

    if getattr(server, '_rsd', None) is None:
        server._mirros_device_monitor_tasks = []
        return []

    loop = asyncio.get_running_loop()
    tasks: list[asyncio.Task[None]] = [
        loop.create_task(_standby_state_monitor_loop(server, on_lock_change=on_lock_change)),
        loop.create_task(_display_info_monitor_loop(server, on_orientation_change=on_orientation_change)),
    ]
    server._mirros_device_monitor_tasks = tasks
    return list(tasks)


async def stop_device_monitors(server: Any) -> None:
    """Cancel and await all active device monitor tasks and any pending unlock re-dim task."""
    server._mirros_display_monitor_active = False
    tasks: list[asyncio.Task[Any]] = []
    monitor_tasks = getattr(server, '_mirros_device_monitor_tasks', None)
    if isinstance(monitor_tasks, list):
        tasks.extend(monitor_tasks)
    server._mirros_device_monitor_tasks = []

    redim_task = getattr(server, '_mirros_redim_task', None)
    if redim_task is not None:
        tasks.append(redim_task)
    server._mirros_redim_task = None

    current = asyncio.current_task()
    for task in tasks:
        if task is not current and not task.done():
            task.cancel()
    for task in tasks:
        if task is not current:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
