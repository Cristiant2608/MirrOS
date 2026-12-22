"""GPS location simulation helpers via DVT LocationSimulation."""

import asyncio
import contextlib
import math

DEFAULT_LOCATION_STATE = {
    'active': False,
    'latitude': None,
    'longitude': None,
}


def validate_coordinates(latitude, longitude) -> tuple[float, float]:
    """Validate and normalize GPS latitude/longitude coordinates.

    Rejects booleans, non-numeric values, NaN/infinity, and out-of-range values
    with ValueError.
    """
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        raise ValueError('Coordinates must be finite numbers, not booleans.')
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError) as exc:
        raise ValueError('Coordinates must be finite numbers.') from exc
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise ValueError('Coordinates must be finite numbers.')
    if not (-90.0 <= lat <= 90.0):
        raise ValueError('Latitude must be between -90.0 and 90.0.')
    if not (-180.0 <= lon <= 180.0):
        raise ValueError('Longitude must be between -180.0 and 180.0.')
    return lat, lon


def get_simulated_location(server) -> dict:
    """Return a copy of the current simulated GPS location state."""
    state = getattr(server, '_mirros_simulated_location', None)
    if not isinstance(state, dict):
        return dict(DEFAULT_LOCATION_STATE)
    return {
        'active': bool(state.get('active', False)),
        'latitude': state.get('latitude'),
        'longitude': state.get('longitude'),
    }


async def close_location_simulation(server) -> None:
    """Close any open DVT LocationSimulation channel held on the server."""
    stack = getattr(server, '_mirros_location_stack', None)
    server._mirros_location_sim = None
    server._mirros_location_stack = None
    server._mirros_location_rsd = None
    if stack is not None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(stack.aclose(), 2.0)


def _get_location_lock(server) -> asyncio.Lock:
    lock = getattr(server, '_mirros_location_lock', None)
    if lock is None:
        lock = asyncio.Lock()
        server._mirros_location_lock = lock
    return lock


async def _open_location_sim(server, current_rsd):
    from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
    from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation

    stack = contextlib.AsyncExitStack()
    try:
        dvt = await stack.enter_async_context(DvtProvider(current_rsd))
        sim = await stack.enter_async_context(LocationSimulation(dvt))
    except BaseException:
        with contextlib.suppress(Exception):
            await asyncio.shield(stack.aclose())
        raise
    server._mirros_location_stack = stack
    server._mirros_location_sim = sim
    server._mirros_location_rsd = current_rsd
    return sim


async def set_simulated_location(server, latitude, longitude) -> dict:
    """Simulate the iPhone's GPS location using DVT LocationSimulation.

    Keeps the DVT LocationSimulation channel open on ``server`` while active so
    iOS retains the simulated coordinates until ``clear_simulated_location`` is
    called.
    """
    lat, lon = validate_coordinates(latitude, longitude)
    current_rsd = getattr(server, '_rsd', None)
    if current_rsd is None:
        raise RuntimeError('Device RSD connection is not available.')

    lock = _get_location_lock(server)
    async with lock:
        sim = getattr(server, '_mirros_location_sim', None)
        if sim is not None and getattr(server, '_mirros_location_rsd', current_rsd) is not current_rsd:
            await close_location_simulation(server)
            sim = None

        for attempt in range(2):
            try:
                if sim is None:
                    sim = await asyncio.wait_for(_open_location_sim(server, current_rsd), 8.0)
                await asyncio.wait_for(sim.set(lat, lon), 8.0)
                break
            except asyncio.CancelledError:
                raise
            except Exception:
                await close_location_simulation(server)
                sim = None
                if attempt == 1:
                    raise

        server._mirros_simulated_location = {
            'latitude': lat,
            'longitude': lon,
            'active': True,
        }
        return {
            'status': 'ok',
            'latitude': lat,
            'longitude': lon,
            'active': True,
        }


async def clear_simulated_location(server) -> dict:
    """Stop simulating the GPS location and restore real device GPS."""
    current_rsd = getattr(server, '_rsd', None)
    if current_rsd is None:
        raise RuntimeError('Device RSD connection is not available.')

    lock = _get_location_lock(server)
    async with lock:
        sim = getattr(server, '_mirros_location_sim', None)
        if sim is not None and getattr(server, '_mirros_location_rsd', current_rsd) is not current_rsd:
            await close_location_simulation(server)
            sim = None

        try:
            if sim is not None:
                await asyncio.wait_for(sim.clear(), 8.0)
            else:
                from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
                from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation

                async with DvtProvider(current_rsd) as dvt, LocationSimulation(dvt) as temp_sim:
                    await asyncio.wait_for(temp_sim.clear(), 8.0)
        finally:
            await close_location_simulation(server)

        server._mirros_simulated_location = dict(DEFAULT_LOCATION_STATE)
        return {'status': 'ok', 'active': False}
