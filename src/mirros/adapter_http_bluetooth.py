"""HTTP route handler for optional Bluetooth HID endpoints (/bluetooth/*)."""

from __future__ import annotations

import asyncio
import json

from mirros import bluetooth_hid as mirros_bt


async def handle_bluetooth_route(
    server,
    request: list[bytes],
    body: bytes,
    writer,
    *,
    include_devices: bool,
    write_json,
    record_error,
) -> bool:
    """Handle /bluetooth/* requests. Returns True if handled, False otherwise."""
    method_path = tuple(request)
    if method_path == (b'GET', b'/bluetooth/status'):
        session = mirros_bt.get_bluetooth_session(server)
        status_payload = await asyncio.to_thread(session.status, include_devices=include_devices)
        write_json(writer, b'200 OK', status_payload)
        return True

    if method_path == (b'POST', b'/bluetooth/connect'):
        session = mirros_bt.get_bluetooth_session(server)
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
            if not isinstance(data, dict):
                raise ValueError('Request body must be a JSON object.')
            device_name = data.get('deviceName')
            device_id = data.get('deviceId')
            calibrated = bool(data.get('assistiveTouchCalibrated', False))
            if not isinstance(device_name, str) or not device_name.strip():
                raise ValueError('deviceName must be a non-empty string.')
            status_payload = await asyncio.to_thread(
                session.connect,
                device_name.strip(),
                device_id=device_id.strip() if isinstance(device_id, str) and device_id.strip() else None,
                assistive_touch_calibrated=calibrated,
            )
            write_json(writer, b'200 OK', status_payload)
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
        except Exception as error:
            record_error('bluetooth_connect_failed')
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': str(error) or 'Could not connect Bluetooth HID.'})
        return True

    if method_path == (b'POST', b'/bluetooth/disconnect'):
        session = mirros_bt.get_bluetooth_session(server)
        forget = False
        if body:
            try:
                data = json.loads(body.decode('utf-8'))
                if isinstance(data, dict):
                    forget = bool(data.get('forget', False))
            except Exception:
                pass
        status_payload = await asyncio.to_thread(session.disconnect, forget=forget)
        write_json(writer, b'200 OK', status_payload)
        return True

    if method_path == (b'POST', b'/bluetooth/calibrate'):
        session = mirros_bt.get_bluetooth_session(server)
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
            if not isinstance(data, dict) or not isinstance(data.get('calibrated'), bool):
                raise ValueError('calibrated must be a boolean.')
            status_payload = session.calibrate(data['calibrated'])
            write_json(writer, b'200 OK', status_payload)
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
        return True

    if method_path == (b'POST', b'/bluetooth/mouse'):
        session = mirros_bt.get_bluetooth_session(server)
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
            if not isinstance(data, dict):
                raise ValueError('Request body must be a JSON object.')
            report = session.send_mouse(
                data.get('buttons', 0),
                data.get('dx', 0),
                data.get('dy', 0),
                data.get('wheel', 0),
            )
            write_json(writer, b'200 OK', {'status': 'ok', 'bytes': len(report)})
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
        except Exception as error:
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': str(error) or 'Bluetooth HID mouse report failed.'})
        return True

    if method_path == (b'POST', b'/bluetooth/keyboard'):
        session = mirros_bt.get_bluetooth_session(server)
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
            if not isinstance(data, dict):
                raise ValueError('Request body must be a JSON object.')
            report = session.send_keyboard(
                data.get('modifiers', 0),
                data.get('usages', []),
            )
            write_json(writer, b'200 OK', {'status': 'ok', 'bytes': len(report)})
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
        except Exception as error:
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': str(error) or 'Bluetooth HID keyboard report failed.'})
        return True

    return False
