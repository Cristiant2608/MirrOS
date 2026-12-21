"""Diagnóstico experimental de pantallas de CoreDevice. Solo consulta metadatos."""

import asyncio
import json
import logging
import time


class InvalidInventory(Exception):
    pass


def inventory(reply):
    """Only export local display numbers and known scalar metadata, never device IDs."""
    if not isinstance(reply, dict) or not isinstance(reply.get("displays"), list):
        raise InvalidInventory
    rows = []
    for display in reply["displays"]:
        if not isinstance(display, dict):
            raise InvalidInventory
        row = {}
        number = display.get("displayId")
        if isinstance(number, int) and not isinstance(number, bool):
            row["displayId"] = int(number)
        for key in ("primary", "external", "active"):
            if isinstance(display.get(key), bool):
                row[key] = display[key]
        if display.get("backlightState") in ("activeOn", "on", "off", "dim", "activeOff"):
            row["backlightState"] = display["backlightState"]
        if display.get("currentOrientation") in ("rot0", "rot90", "rot180", "rot270"):
            row["currentOrientation"] = display["currentOrientation"]
        size = display.get("nativeSize")
        kind = display.get("type")
        if isinstance(kind, dict) and len(kind) == 1:
            kind = next(iter(kind))
        if kind in ("integrated", "external", "wireless"):
            row["type"] = kind
        if isinstance(size, list) and len(size) == 2:
            size = dict(zip(("width", "height"), size))
        if isinstance(size, dict):
            for key in ("width", "height"):
                value = size.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 65536:
                    row[key] = int(value)
        scale = display.get("pointScale")
        if isinstance(scale, (int, float)) and not isinstance(scale, bool) and 0 < scale <= 32:
            row["pointScale"] = float(scale)
        rows.append(row)
    return sorted(rows, key=lambda row: (row.get("displayId", -1), json.dumps(row)))


def _by_display_id(rows):
    """Keep ambiguous IDs present but ineligible for comparisons."""
    by_id = {}
    for row in rows:
        number = row.get("displayId")
        if type(number) is int:
            by_id[number] = row if number not in by_id else None
    return by_id


def compare_displays(initial, current):
    """Compare local IDs without inferring display purpose or missing states."""
    baseline = _by_display_id(initial)
    result = {"newExternal": [], "reactivated": [], "geometryChanged": []}
    for number, row in sorted(_by_display_id(current).items()):
        if row is None:
            continue
        if number not in baseline:
            if row.get("external", row.get("type") in ("external", "wireless")):
                result["newExternal"].append(number)
            continue
        before = baseline[number]
        if before is None:
            continue
        activated = before.get("active") is False and row.get("active") is True
        lit = (before.get("backlightState") == "off"
               and row.get("backlightState") in ("activeOn", "on", "dim"))
        if activated or lit:
            result["reactivated"].append(number)
        if any(key in before and key in row and before[key] != row[key]
               for key in ("width", "height", "pointScale", "currentOrientation")):
            result["geometryChanged"].append(number)
    return result


def emit(event, **fields):
    print(json.dumps({"event": event, **fields}), flush=True)


MEDIA_FEATURES = {
    "Primary video display mirrored output stream": "primary_video",
    "System audio output stream": "system_audio",
    "Virtual external video output stream": "virtual_external_video",
    "Video output stream by display ID": "video_by_display_id",
    "Display information": "display_info",
    "Screenshot capture": "screenshot",
}


async def media_features(rsd):
    from pymobiledevice3.remote.core_device.display_service import DisplayService

    async with DisplayService(rsd) as service:
        reply = await service.get_media_support_info()
    description = reply.get("supportedFeaturesDescription")
    if not isinstance(description, str) or not description.strip():
        return None
    names = {name.strip() for name in description.partition(" (Raw Value:")[0].split(",")}
    return [key for label, key in MEDIA_FEATURES.items() if label in names]


async def observe(service, samples, features):
    start = time.monotonic()
    initial = previous = None
    changes = 0
    for index in range(samples):
        if index:
            await asyncio.sleep(1)
        rows = inventory(await asyncio.wait_for(service.get_display_info(), timeout=5))
        if rows != previous:
            if initial is None:
                initial = rows
                details = {"mediaFeatures": features}
            else:
                changes += 1
                details = {"sinceInitial": compare_displays(initial, rows)}
            emit("change" if index else "initial", sample=index + 1,
                 elapsed_s=round(time.monotonic() - start, 3), displays=rows, **details)
            previous = rows
    return changes


async def probe(samples, udid):
    from pymobiledevice3.remote.core_device.device_info import DeviceInfoService
    from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
    from pymobiledevice3.usbmux import select_devices_by_connection_type

    devices = await select_devices_by_connection_type("USB")
    if udid:
        devices = [device for device in devices if device.matches_udid(udid)]
    if len(devices) != 1:
        emit("error", reason="expected_one_usb_device", count=len(devices))
        return 1
    async with UserspaceRsdTunnel(serial=devices[0].serial, autopair=False,
                                 remotepairing_fallback=False) as rsd:
        try:
            features = await asyncio.wait_for(media_features(rsd), timeout=3)
        except Exception:
            # Some iOS versions expose device metadata without the media service.
            features = None
        async with DeviceInfoService(rsd) as service:
            changes = await observe(service, samples, features)
    emit("complete", samples=samples, changes=changes)
    return 0


def run_probe(samples: int, udid: str | None = None) -> int:
    if not 1 <= samples <= 120:
        emit("error", reason="invalid_samples")
        return 2
    # The dependency can include device identifiers in its diagnostics.
    previous_level = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        return asyncio.run(asyncio.wait_for(probe(samples, udid), timeout=15 + samples * 2))
    except InvalidInventory:
        emit("error", reason="invalid_inventory")
    except asyncio.TimeoutError:
        emit("error", reason="timeout")
    except KeyboardInterrupt:
        return 130
    except Exception:
        emit("error", reason="coredevice_unavailable")
    finally:
        logging.disable(previous_level)
    return 1
