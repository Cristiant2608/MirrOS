"""HTTP routing, static web asset serving, and MirrOS endpoint dispatch."""

import asyncio
import contextlib
from importlib.resources import files
import json
import logging
import os
import sys
from urllib.parse import parse_qs, urlsplit

from mirros import (
    adapter_device,
    adapter_hid,
    adapter_media,
    bluetooth_hid as mirros_bt,
    device_monitors,
    files as mirros_files,
    location as mirros_location,
    ocr as mirros_ocr,
)
from mirros.http_transport import PrefixedReader, _error as _http_error, _headers as _read_http_headers, read_payload

async def _capture_png_screenshot(server) -> bytes:
    """Capture a PNG screenshot of the iPhone display in memory via ScreenCaptureService."""
    from pymobiledevice3.remote.core_device.screen_capture_service import ScreenCaptureService

    async with ScreenCaptureService(server._rsd) as capture:
        result = await asyncio.wait_for(capture.capture_screenshot(requested_format='png'), timeout=8.0)
    image_bytes = result.get('image') if isinstance(result, dict) else result
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        raise RuntimeError('Device returned an empty screenshot.')
    return bytes(image_bytes)


_ORIG_HANDLERS = {
    'press_button_indigo': adapter_hid.press_button_indigo,
    'release_input': adapter_hid.release_input,
    'get_display_mode': adapter_hid.get_display_mode,
    'set_display_mode': adapter_hid.set_display_mode,
    'wake_device': adapter_hid.wake_device,
    'trigger_app_switcher': adapter_hid.trigger_app_switcher,
    'set_pc_only_audio': adapter_hid.set_pc_only_audio,
    'send_pinch_gesture': adapter_hid.send_pinch_gesture,
    'session_health': adapter_media.session_health,
    'get_media_state': adapter_media.get_media_state,
    'set_media_state': adapter_media.set_media_state,
    'camera_snapshot': adapter_media.camera_snapshot,
    'clipboard_revision': adapter_device.clipboard_revision,
    'read_orientation': adapter_device.read_orientation,
    'get_ios_style': adapter_device.get_ios_style,
    'set_ios_style': adapter_device.set_ios_style,
    'get_device_text_size': adapter_device.get_device_text_size,
    'set_device_text_size': adapter_device.set_device_text_size,
    'get_simulated_location': mirros_location.get_simulated_location,
    'set_simulated_location': mirros_location.set_simulated_location,
    'clear_simulated_location': mirros_location.clear_simulated_location,
    'list_device_apps': adapter_device.list_device_apps,
    'launch_device_app': adapter_device.launch_device_app,
    'fetch_device_app_icon': adapter_device.fetch_device_app_icon,
    'get_battery_info': adapter_device.get_battery_info,
    'get_device_model': adapter_device.get_device_model,
    'get_lock_state': device_monitors.get_lock_state,
    'list_afc_dir': mirros_files.list_afc_dir,
    'read_afc_file': mirros_files.read_afc_file,
    'write_afc_file': mirros_files.write_afc_file,
    'capture_screen_ocr': mirros_ocr.capture_screen_ocr,
    '_capture_png_screenshot': _capture_png_screenshot,
}


def _resolve(module, name: str):
    """Resolve a handler while honoring patches on both mirros.adapter and submodules."""
    orig = _ORIG_HANDLERS[name]
    adapter = sys.modules.get('mirros.adapter')
    if adapter is not None:
        patched = getattr(adapter, name, None)
        if patched is not None and patched is not orig:
            return patched
    return getattr(module, name)


WEB_ASSETS = {
    b'/': ('web/index.html', b'text/html; charset=utf-8'),
    b'/index.html': ('web/index.html', b'text/html; charset=utf-8'),
    b'/viewer.js': ('web/viewer.js', b'application/javascript; charset=utf-8'),
    b'/viewer.css': ('web/viewer.css', b'text/css; charset=utf-8'),
    b'/audio-worklet.js': ('web/audio-worklet.js', b'application/javascript; charset=utf-8'),
}

FALLBACK_INDEX_HTML = (
    b'<!doctype html><html lang="en"><head><meta charset="UTF-8"/>'
    b'<meta name="viewport" content="width=device-width, initial-scale=1.0"/>'
    b'<title>MirrOS</title><link rel="stylesheet" href="/viewer.css"/></head>'
    b'<body><div id="root"></div><script type="module" src="/viewer.js"></script></body></html>'
)


def read_web_asset(asset_rel: str) -> bytes:
    target = files('mirros').joinpath(asset_rel)
    if target.is_file():
        return target.read_bytes()
    if asset_rel == 'web/index.html':
        return FALLBACK_INDEX_HTML
    return b''


MIRROS_ROUTES = frozenset({
    (b'GET', b'/'),
    (b'GET', b'/bootstrap'),
    (b'GET', b'/index.html'),
    (b'GET', b'/viewer.js'),
    (b'GET', b'/viewer.css'),
    (b'GET', b'/audio-worklet.js'),
    (b'GET', b'/battery'),
    (b'GET', b'/info'),
    (b'GET', b'/camera-frame'),
    (b'POST', b'/camera-shutter'),
    (b'GET', b'/control'),
    (b'GET', b'/orientation'),
    (b'POST', b'/session/end'),
    (b'GET', b'/frames.bin'),
    (b'GET', b'/frames.yuv'),
    (b'GET', b'/health'),
    (b'GET', b'/clipboard/state'),
    (b'GET', b'/display-mode'),
    (b'POST', b'/display-mode'),
    (b'GET', b'/screen-dim'),
    (b'POST', b'/screen-dim'),
    (b'GET', b'/media-state'),
    (b'POST', b'/media-state'),
    (b'GET', b'/style'),
    (b'POST', b'/style'),
    (b'GET', b'/text-size'),
    (b'POST', b'/text-size'),
    (b'GET', b'/location'),
    (b'POST', b'/location'),
    (b'DELETE', b'/location'),
    (b'POST', b'/wake'),
    (b'POST', b'/app-switcher'),
    (b'POST', b'/pc-only-audio'),
    (b'POST', b'/pinch'),
    (b'GET', b'/apps'),
    (b'GET', b'/apps/icon'),
    (b'POST', b'/apps/launch'),
    (b'GET', b'/lock-state'),
    (b'GET', b'/diagnostics'),
    (b'GET', b'/files'),
    (b'GET', b'/files/download'),
    (b'POST', b'/files/upload'),
    (b'POST', b'/ocr'),
    (b'GET', b'/screenshot'),
    (b'GET', b'/bluetooth/status'),
    (b'POST', b'/bluetooth/connect'),
    (b'POST', b'/bluetooth/disconnect'),
    (b'POST', b'/bluetooth/calibrate'),
    (b'POST', b'/bluetooth/mouse'),
    (b'POST', b'/bluetooth/keyboard'),
})


def _get_token_gate(server):
    gate = getattr(server, '_mirros_token_gate', None)
    if gate is not None:
        return gate
    env_token = os.environ.get('MIRROS_BOOTSTRAP_TOKEN')
    if env_token:
        from mirros.security import BootstrapTokenGate
        gate = BootstrapTokenGate(bootstrap_token=env_token)
        server._mirros_token_gate = gate
        return gate
    return None


def write_json(writer, status: bytes, payload):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    writer.write(
        b'HTTP/1.1 ' + status +
        b'\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nContent-Length: ' +
        str(len(body)).encode() + b'\r\nConnection: close\r\n\r\n' + body
    )


async def _read_upload_payload(reader, writer, authorize, token_gate, *, max_body: int):
    """Read HTTP headers and raw upload body up to max_body bytes, checking auth before body read."""
    try:
        headers = await _read_http_headers(reader)
        refusal = authorize(headers)
        if refusal is not None:
            writer.write(refusal)
            await writer.drain()
            writer.close()
            return None
        if token_gate is not None and not token_gate.is_authorized(headers.get('cookie')):
            write_json(writer, b'403 Forbidden', {'status': 'error', 'message': 'Unauthorized.'})
            await writer.drain()
            writer.close()
            return None
        length = headers.get('content-length', '0')
        if 'transfer-encoding' in headers or not length.isascii() or not length.isdecimal():
            raise ValueError('Unsupported request framing')
        size = int(length)
        if size > max_body:
            write_json(
                writer,
                b'413 Payload Too Large',
                {'status': 'error', 'message': f'File exceeds maximum transfer size of {max_body} bytes.'},
            )
            await writer.drain()
            writer.close()
            return None
        return headers, await reader.readexactly(size) if size else b''
    except (ValueError, asyncio.IncompleteReadError):
        writer.write(_http_error(b'400 Bad Request'))
        await writer.drain()
        writer.close()
        return None


async def orientation_connection(server, reader, writer, original):
    # Upstream consumes all subsequent HID requests on a persistent socket itself.
    # Dispatch them here so the next request can still reach MirrOS-only routes.
    from mirros.diagnostics import record_diagnostic_error
    while True:
        line = await reader.readline()
        if not line:
            writer.close()
            return
        request = line.split()[:2]
        video_quality = 'balanced'
        icon_bundle_id = None
        bootstrap_query = {}
        files_path = '/Downloads'
        download_path = None
        upload_name = None
        upload_dir = '/Downloads'
        bt_include_devices = False
        if len(request) == 2 and request[0] == b'GET' and (request[1] == b'/bootstrap' or request[1].startswith(b'/bootstrap?')):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            bootstrap_query = parse_qs(parsed.query, keep_blank_values=True)
            request[1] = b'/bootstrap'
        elif len(request) == 2 and request[0] == b'GET' and request[1].startswith((b'/frames.bin?', b'/frames.yuv?')):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            video_quality = query.get('quality', ['balanced'])[0]
            request[1] = parsed.path.encode('ascii')
        elif len(request) == 2 and request[0] == b'GET' and request[1].startswith(b'/apps/icon?'):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            icon_bundle_id = query.get('bundle_id', [None])[0]
            request[1] = parsed.path.encode('ascii')
        elif len(request) == 2 and request[0] == b'GET' and request[1].startswith(b'/files?'):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            files_path = query.get('path', ['/Downloads'])[0] or '/Downloads'
            request[1] = b'/files'
        elif len(request) == 2 and request[0] == b'GET' and request[1].startswith(b'/files/download?'):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            download_path = query.get('path', [None])[0]
            request[1] = b'/files/download'
        elif len(request) == 2 and request[0] == b'POST' and request[1].startswith(b'/files/upload?'):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            upload_name = query.get('name', [None])[0]
            upload_dir = query.get('dir', query.get('path', ['/Downloads']))[0] or '/Downloads'
            request[1] = b'/files/upload'
        elif len(request) == 2 and request[0] == b'POST' and request[1].startswith(b'/ocr?'):
            request[1] = b'/ocr'
        elif len(request) == 2 and request[0] == b'GET' and request[1].startswith(b'/bluetooth/status?'):
            parsed = urlsplit(request[1].decode('utf-8', errors='ignore'))
            query = parse_qs(parsed.query, keep_blank_values=True)
            bt_include_devices = query.get('devices', ['0'])[0] in ('1', 'true', 'yes')
            request[1] = b'/bluetooth/status'
        elif len(request) == 2 and request[0] == b'GET' and b'?' in request[1]:
            clean_path = request[1].split(b'?', 1)[0] or b'/'
            if clean_path in WEB_ASSETS:
                request[1] = clean_path
        hid = len(request) == 2 and request[0] == b'POST' and request[1] in (b'/key', b'/touch', b'/button')
        route_key = tuple(request) if len(request) == 2 else ()
        if not hid and route_key not in MIRROS_ROUTES:
            token_gate = _get_token_gate(server)
            if token_gate is not None:
                head = bytearray(line)
                cookie_header = None
                for _ in range(128):
                    hline = await reader.readline()
                    if not hline:
                        break
                    head.extend(hline)
                    if hline in (b'\r\n', b'\n'):
                        break
                    if b':' in hline:
                        k, v = hline.split(b':', 1)
                        if k.strip().lower() == b'cookie':
                            cookie_header = v.decode('latin-1').strip()
                if not token_gate.is_authorized(cookie_header):
                    write_json(writer, b'403 Forbidden', {'status': 'error', 'message': 'Unauthorized.'})
                    await writer.drain()
                    writer.close()
                    return
                return await original(server, PrefixedReader(bytes(head), reader), writer)
            return await original(server, PrefixedReader(line, reader), writer)
        token_gate = _get_token_gate(server)
        if request == [b'POST', b'/files/upload']:
            payload = await _read_upload_payload(
                reader,
                writer,
                server._refuse_request,
                token_gate,
                max_body=mirros_files.MAX_TRANSFER_BYTES,
            )
            if payload is None:
                return
            headers, body = payload
        else:
            payload = await read_payload(reader, writer, server._refuse_request, allow_body=request[0] in (b'POST', b'DELETE'))
            if payload is None:
                return
            headers, body = payload
            if token_gate is not None and request != [b'GET', b'/bootstrap']:
                if not token_gate.is_authorized(headers.get('cookie')):
                    write_json(writer, b'403 Forbidden', {'status': 'error', 'message': 'Unauthorized.'})
                    await writer.drain()
                    writer.close()
                    return
        code, response_body = 200, b'ok'
        if not hid:
            break
        if request[1] == b'/button' and getattr(server, '_mirros_media_paused', False):
            try:
                bdata = json.loads(body.decode('utf-8'))
                bname = bdata.get('name') if isinstance(bdata, dict) else None
                if bname:
                    press_btn = _resolve(adapter_hid, 'press_button_indigo')
                    asyncio.create_task(press_btn(server, bname))
            except Exception:
                pass
        elif request[1] in (b'/touch', b'/key'):
            handler = server._handle_touch if request[1] == b'/touch' else server._handle_key
            code, response_body = await handler(body)
        else:
            server._hid_queue.put_nowait((request[1].decode(), body))
        keep_alive = headers.get('connection', '').lower() != 'close'
        connection = b'keep-alive' if keep_alive else b'close'
        reason = b'OK' if code == 200 else b'Bad Request' if code == 400 else b'Service Unavailable'
        writer.write(b'HTTP/1.1 ' + str(code).encode() + b' ' + reason + b'\r\nContent-Length: ' +
                     str(len(response_body)).encode() + b'\r\nConnection: ' + connection + b'\r\n\r\n' + response_body)
        await writer.drain()
        if not keep_alive:
            writer.close()
            return
    if request == [b'GET', b'/bootstrap']:
        token_gate = _get_token_gate(server)
        if token_gate is None:
            write_json(writer, b'404 Not Found', {'status': 'error', 'message': 'Bootstrap authentication is disabled.'})
        else:
            raw_token = bootstrap_query.get('t', [None])[0] if bootstrap_query.get('t') else None
            session_token = token_gate.consume_bootstrap(raw_token)
            if session_token is None:
                write_json(writer, b'403 Forbidden', {'status': 'error', 'message': 'Invalid or expired bootstrap token.'})
            else:
                from mirros.security import COOKIE_NAME, build_bootstrap_location
                location = build_bootstrap_location(bootstrap_query)
                writer.write(
                    b'HTTP/1.1 302 Found\r\n'
                    b'Location: ' + location.encode('ascii') + b'\r\n'
                    b'Set-Cookie: ' + COOKIE_NAME.encode('ascii') + b'=' + session_token.encode('ascii') +
                    b'; HttpOnly; SameSite=Strict; Path=/\r\n'
                    b'Cache-Control: no-store\r\n'
                    b'Content-Length: 0\r\n'
                    b'Connection: close\r\n\r\n'
                )
    elif request[0] == b'GET' and request[1] in WEB_ASSETS:
        asset_rel, content_type = WEB_ASSETS[request[1]]
        body = read_web_asset(asset_rel)
        writer.write(
            b'HTTP/1.1 200 OK\r\nContent-Type: ' + content_type +
            b'\r\nCache-Control: no-store\r\nContent-Length: ' +
            str(len(body)).encode() + b'\r\nConnection: close\r\n\r\n' + body
        )
    elif request == [b'GET', b'/control']:
        from mirros.control import serve_control
        return await serve_control(server, reader, writer, headers, _resolve(adapter_hid, 'release_input'))
    elif request == [b'GET', b'/frames.bin']:
        from mirros.video import VIDEO_PROFILES, software_stream
        if video_quality not in VIDEO_PROFILES:
            writer.write(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            return
        return await software_stream(server, writer, video_quality)
    elif request == [b'GET', b'/frames.yuv']:
        from mirros.video import VIDEO_PROFILES, software_yuv_stream
        if video_quality not in VIDEO_PROFILES:
            writer.write(b'HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            return
        return await software_yuv_stream(server, writer, video_quality)
    elif request == [b'POST', b'/session/end']:
        server._mirros_session_ending = True
        if headers.get('x-mirros-restore') == '0':
            from mirros.brightness import clear
            clear()
        elif getattr(server, '_mirros_dim_active', False) or getattr(server, '_mirros_dim_lock', None):
            from mirros.screen_dim import restore_screen_dim
            with contextlib.suppress(Exception):
                await restore_screen_dim(server, reason='session_end')
        writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
        task = getattr(server, '_mirros_serve_task', None)
        if task is not None:
            asyncio.get_running_loop().call_later(.1, task.cancel)
    elif request == [b'GET', b'/health']:
        health = _resolve(adapter_media, 'session_health')(server)
        write_json(writer, b'200 OK' if health['healthy'] else b'503 Service Unavailable', health)
    elif request == [b'GET', b'/clipboard/state']:
        try:
            rev = await asyncio.wait_for(_resolve(adapter_device, 'clipboard_revision')(server), 3)
            write_json(writer, b'200 OK', {'revision': rev})
        except Exception as error:
            record_diagnostic_error('clipboard_unavailable')
            logging.getLogger(__name__).warning('Clipboard state unavailable: %s: %s', type(error).__name__, error)
            write_json(writer, b'503 Service Unavailable', b'{"error":"clipboard_unavailable"}')
    elif request == [b'GET', b'/display-mode']:
        write_json(writer, b'200 OK', _resolve(adapter_hid, 'get_display_mode')(server))
    elif request == [b'POST', b'/display-mode']:
        try:
            data = json.loads(body.decode('utf-8'))
            mode = data.get('mode')
        except Exception:
            mode = None
        result = await _resolve(adapter_hid, 'set_display_mode')(server, mode)
        status = b'400 Bad Request' if mode not in ('dual', 'aod') else b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK'
        write_json(writer, status, result)
    elif request == [b'GET', b'/screen-dim']:
        from mirros.screen_dim import get_screen_dim_state
        write_json(writer, b'200 OK', get_screen_dim_state(server))
    elif request == [b'POST', b'/screen-dim']:
        from mirros.screen_dim import apply_screen_dim, restore_screen_dim
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
        except Exception:
            data = {}
        action = data.get('action') if isinstance(data, dict) else None
        if action == 'dim':
            result = await apply_screen_dim(
                server,
                dim_shortcut=data.get('dimShortcut'),
                restore_shortcut=data.get('restoreShortcut'),
                force=bool(data.get('force', False)),
            )
            status = b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK'
            write_json(writer, status, result)
        elif action == 'restore':
            result = await restore_screen_dim(
                server,
                restore_shortcut=data.get('restoreShortcut'),
                reason='manual',
                force=bool(data.get('force', False)),
            )
            status = b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK'
            write_json(writer, status, result)
        else:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Invalid screen-dim action.'})
    elif request == [b'GET', b'/media-state']:
        write_json(writer, b'200 OK', _resolve(adapter_media, 'get_media_state')(server))
    elif request == [b'GET', b'/camera-frame']:
        if getattr(server, '_mirros_media_pause_reason', None) == 'auto_mic':
            write_json(writer, b'409 Conflict', {'status': 'error', 'message': 'The iPhone microphone is in use.'})
            await writer.drain()
            writer.close()
            return
        try:
            snapshot = _resolve(adapter_media, 'camera_snapshot')
            if headers.get('accept') == 'image/png':
                image_data, content_type = await snapshot(server, native_png=True)
            else:
                image_data, content_type = await snapshot(server)
            writer.write(
                b'HTTP/1.1 200 OK\r\nContent-Type: ' + content_type.encode() +
                b'\r\nCache-Control: no-store\r\nContent-Length: ' +
                str(len(image_data)).encode() + b'\r\nConnection: close\r\n\r\n' + image_data
            )
        except Exception as error:
            record_diagnostic_error('camera_frame_failed')
            logging.getLogger(__name__).warning('Failed to capture camera viewfinder frame: %s', type(error).__name__)
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not capture the iPhone camera viewfinder.'})
    elif request == [b'POST', b'/camera-shutter']:
        ok = await _resolve(adapter_hid, 'press_button_indigo')(server, 'volume-down')
        write_json(writer, b'200 OK' if ok else b'503 Service Unavailable', {'status': 'ok' if ok else 'error'})
    elif request == [b'POST', b'/media-state']:
        try:
            data = json.loads(body.decode('utf-8'))
            paused = data.get('paused') if isinstance(data, dict) else None
            exit_app = bool(data.get('exit_app')) if isinstance(data, dict) else False
        except Exception:
            paused = None
            exit_app = False
        if not isinstance(paused, bool):
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Invalid media state.'})
        else:
            result = await _resolve(adapter_media, 'set_media_state')(server, paused, reason='manual', exit_app=exit_app)
            status = (
                b'409 Conflict' if result.get('code') == 'media_in_use'
                else b'503 Service Unavailable' if result.get('status') == 'error'
                else b'200 OK'
            )
            write_json(writer, status, result)
    elif request == [b'GET', b'/style']:
        try:
            result = await asyncio.wait_for(_resolve(adapter_device, 'get_ios_style')(server), 5)
            write_json(writer, b'200 OK', result)
        except Exception:
            record_diagnostic_error('style_failed')
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not query iOS appearance style.'})
    elif request == [b'POST', b'/style']:
        try:
            data = json.loads(body.decode('utf-8'))
            style = data.get('style') if isinstance(data, dict) else None
        except Exception:
            style = None
        if style not in ('light', 'dark'):
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Invalid iOS appearance style.'})
        else:
            result = await asyncio.wait_for(_resolve(adapter_device, 'set_ios_style')(server, style), 5)
            write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'GET', b'/text-size']:
        try:
            result = await asyncio.wait_for(_resolve(adapter_device, 'get_device_text_size')(server), 5)
            write_json(writer, b'200 OK', result)
        except Exception:
            record_diagnostic_error('text_size_failed')
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not query iOS text size.'})
    elif request == [b'POST', b'/text-size']:
        try:
            data = json.loads(body.decode('utf-8'))
            size = data.get('size') if isinstance(data, dict) else None
        except Exception:
            size = None
        if not isinstance(size, str) or size not in adapter_device.VALID_TEXT_SIZES:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Invalid iOS text size.'})
        else:
            result = await asyncio.wait_for(_resolve(adapter_device, 'set_device_text_size')(server, size), 5)
            write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'GET', b'/location']:
        write_json(writer, b'200 OK', _resolve(mirros_location, 'get_simulated_location')(server))
    elif request == [b'POST', b'/location']:
        try:
            data = json.loads(body.decode('utf-8'))
            if not isinstance(data, dict):
                raise ValueError('Request body must be a JSON object.')
            lat, lon = mirros_location.validate_coordinates(data.get('latitude'), data.get('longitude'))
        except Exception as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error) or 'Invalid coordinates.'})
        else:
            try:
                result = await asyncio.wait_for(_resolve(mirros_location, 'set_simulated_location')(server, lat, lon), 10)
                write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
            except ValueError as error:
                write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
            except Exception as error:
                record_diagnostic_error('location_failed')
                logging.getLogger(__name__).warning('Failed to simulate GPS location: %s', error)
                write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not simulate GPS location on the iPhone.'})
    elif request == [b'DELETE', b'/location']:
        try:
            result = await asyncio.wait_for(_resolve(mirros_location, 'clear_simulated_location')(server), 10)
            write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
        except Exception as error:
            record_diagnostic_error('location_failed')
            logging.getLogger(__name__).warning('Failed to clear simulated GPS location: %s', error)
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not clear simulated GPS location on the iPhone.'})
    elif request == [b'POST', b'/wake']:
        result = await _resolve(adapter_hid, 'wake_device')(server)
        write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'POST', b'/app-switcher']:
        result = await _resolve(adapter_hid, 'trigger_app_switcher')(server)
        write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'POST', b'/pc-only-audio']:
        result = await _resolve(adapter_hid, 'set_pc_only_audio')(server)
        write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'POST', b'/pinch']:
        try:
            data = json.loads(body.decode('utf-8'))
            if not isinstance(data, dict):
                raise ValueError('Request body must be a JSON object.')
            raw_steps = data['steps'] if 'steps' in data else 6
            px, py, pscale, psteps = adapter_hid.validate_pinch_params(
                data.get('x'), data.get('y'), data.get('scale'), raw_steps
            )
        except Exception as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error) or 'Invalid pinch parameters.'})
        else:
            try:
                result = await asyncio.wait_for(
                    _resolve(adapter_hid, 'send_pinch_gesture')(server, px, py, pscale, psteps),
                    10,
                )
                write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
            except ValueError as error:
                write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
            except Exception as error:
                record_diagnostic_error('pinch_failed')
                logging.getLogger(__name__).warning('Failed to send pinch gesture: %s', error)
                write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not send pinch gesture to the iPhone.'})
    elif request == [b'GET', b'/apps']:
        try:
            apps = await asyncio.wait_for(_resolve(adapter_device, 'list_device_apps')(server), 10)
            write_json(writer, b'200 OK', apps)
        except Exception as error:
            record_diagnostic_error('apps_unavailable')
            logging.getLogger(__name__).warning('Failed to list installed apps: %s', error)
            write_json(writer, b'503 Service Unavailable', b'{"error":"apps_unavailable"}')
    elif request == [b'GET', b'/apps/icon']:
        valid = (
            isinstance(icon_bundle_id, str)
            and 0 < len(icon_bundle_id) <= 255
            and not any(c.isspace() for c in icon_bundle_id)
        )
        if not valid:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Invalid application bundle identifier.'})
        else:
            try:
                png_data = await asyncio.wait_for(_resolve(adapter_device, 'fetch_device_app_icon')(server, icon_bundle_id), 10)
            except Exception:
                png_data = None
            if not png_data:
                write_json(writer, b'404 Not Found', {'status': 'error', 'message': 'Application icon not found.'})
            else:
                writer.write(
                    b'HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nCache-Control: public, max-age=3600\r\nContent-Length: ' +
                    str(len(png_data)).encode() + b'\r\nConnection: close\r\n\r\n' + png_data
                )
    elif request == [b'GET', b'/lock-state']:
        write_json(writer, b'200 OK', _resolve(device_monitors, 'get_lock_state')(server))
    elif request == [b'POST', b'/apps/launch']:
        try:
            data = json.loads(body.decode('utf-8'))
            bundle_id = data.get('bundle_id') if isinstance(data, dict) else None
        except Exception:
            bundle_id = None
        valid = isinstance(bundle_id, str) and 0 < len(bundle_id.strip()) <= 255 and not any(c.isspace() for c in bundle_id.strip())
        if not valid:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Identificador de aplicación no válido.'})
        else:
            result = await asyncio.wait_for(_resolve(adapter_device, 'launch_device_app')(server, bundle_id), 10)
            write_json(writer, b'503 Service Unavailable' if result.get('status') == 'error' else b'200 OK', result)
    elif request == [b'GET', b'/battery']:
        battery = await _resolve(adapter_device, 'get_battery_info')(server)
        write_json(writer, b'200 OK', battery)
    elif request == [b'GET', b'/info']:
        model = await _resolve(adapter_device, 'get_device_model')(server)
        product_type = getattr(server, '_mirros_product_type', None)
        write_json(writer, b'200 OK', {'model': model or 'iPhone', 'product_type': product_type})
    elif request == [b'GET', b'/files']:
        try:
            result = await asyncio.wait_for(_resolve(mirros_files, 'list_afc_dir')(server, files_path), 15)
            write_json(writer, b'200 OK', result)
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
        except FileNotFoundError as error:
            write_json(writer, b'404 Not Found', {'status': 'error', 'message': str(error)})
        except Exception as error:
            record_diagnostic_error('files_list_failed')
            logging.getLogger(__name__).warning('Failed to list AFC directory: %s', error)
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not list device files.'})
    elif request == [b'GET', b'/files/download']:
        if not download_path:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Missing path parameter.'})
        else:
            try:
                filename, data = await asyncio.wait_for(_resolve(mirros_files, 'read_afc_file')(server, download_path), 30)
            except mirros_files.FileTooLargeError as error:
                write_json(writer, b'413 Payload Too Large', {'status': 'error', 'message': str(error)})
            except (ValueError, IsADirectoryError) as error:
                write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
            except FileNotFoundError as error:
                write_json(writer, b'404 Not Found', {'status': 'error', 'message': str(error)})
            except Exception as error:
                record_diagnostic_error('files_download_failed')
                logging.getLogger(__name__).warning('Failed to download AFC file: %s', error)
                write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not download file from device.'})
            else:
                safe_disp = filename.replace('"', '_').replace('\r', '').replace('\n', '')
                writer.write(
                    b'HTTP/1.1 200 OK\r\n'
                    b'Content-Type: application/octet-stream\r\n'
                    b'Content-Disposition: attachment; filename="' + safe_disp.encode('utf-8', errors='replace') + b'"\r\n'
                    b'Cache-Control: no-store\r\n'
                    b'Content-Length: ' + str(len(data)).encode() + b'\r\n'
                    b'Connection: close\r\n\r\n' + data
                )
    elif request == [b'POST', b'/files/upload']:
        if not upload_name:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': 'Missing name parameter.'})
        else:
            try:
                result = await asyncio.wait_for(
                    _resolve(mirros_files, 'write_afc_file')(server, upload_name, body, directory=upload_dir),
                    30,
                )
                write_json(writer, b'200 OK', result)
            except mirros_files.FileTooLargeError as error:
                write_json(writer, b'413 Payload Too Large', {'status': 'error', 'message': str(error)})
            except ValueError as error:
                write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
            except Exception as error:
                record_diagnostic_error('files_upload_failed')
                logging.getLogger(__name__).warning('Failed to upload AFC file: %s', error)
                write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not upload file to device.'})
    elif request == [b'POST', b'/ocr']:
        ocr_lang = 'eng+spa'
        if body:
            try:
                data = json.loads(body.decode('utf-8'))
                if isinstance(data, dict) and isinstance(data.get('lang'), str) and data['lang'].strip():
                    ocr_lang = data['lang'].strip()
            except Exception:
                pass
        try:
            result = await asyncio.wait_for(_resolve(mirros_ocr, 'capture_screen_ocr')(server, lang=ocr_lang), 15)
            status = b'200 OK' if result.get('status') == 'ok' else b'503 Service Unavailable'
            write_json(writer, status, result)
        except Exception as error:
            record_diagnostic_error('ocr_failed')
            logging.getLogger(__name__).warning('Screen OCR failed: %s', error)
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'reason': 'ocr_failed', 'message': 'Could not run Screen OCR.'})
    elif request == [b'GET', b'/screenshot']:
        try:
            png_data = await asyncio.wait_for(
                _resolve(sys.modules[__name__], '_capture_png_screenshot')(server),
                10,
            )
            if not isinstance(png_data, (bytes, bytearray)) or not png_data:
                raise RuntimeError('Device returned an empty screenshot.')
            png_bytes = bytes(png_data)
            writer.write(
                b'HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nCache-Control: no-store\r\nContent-Length: ' +
                str(len(png_bytes)).encode() + b'\r\nConnection: close\r\n\r\n' + png_bytes
            )
        except Exception as error:
            record_diagnostic_error('screenshot_failed')
            logging.getLogger(__name__).warning('Failed to capture PNG screenshot: %s', type(error).__name__)
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': 'Could not capture device screenshot.'})
    elif request == [b'GET', b'/bluetooth/status']:
        session = mirros_bt.get_bluetooth_session(server)
        status_payload = await asyncio.to_thread(session.status, include_devices=bt_include_devices)
        write_json(writer, b'200 OK', status_payload)
    elif request == [b'POST', b'/bluetooth/connect']:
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
            record_diagnostic_error('bluetooth_connect_failed')
            write_json(writer, b'503 Service Unavailable', {'status': 'error', 'message': str(error) or 'Could not connect Bluetooth HID.'})
    elif request == [b'POST', b'/bluetooth/disconnect']:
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
    elif request == [b'POST', b'/bluetooth/calibrate']:
        session = mirros_bt.get_bluetooth_session(server)
        try:
            data = json.loads(body.decode('utf-8')) if body else {}
            if not isinstance(data, dict) or not isinstance(data.get('calibrated'), bool):
                raise ValueError('calibrated must be a boolean.')
            status_payload = session.calibrate(data['calibrated'])
            write_json(writer, b'200 OK', status_payload)
        except ValueError as error:
            write_json(writer, b'400 Bad Request', {'status': 'error', 'message': str(error)})
    elif request == [b'POST', b'/bluetooth/mouse']:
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
    elif request == [b'POST', b'/bluetooth/keyboard']:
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
    elif request == [b'GET', b'/diagnostics']:
        from mirros.diagnostics import collect_report
        from mirros.input_health import input_status
        report = await asyncio.to_thread(collect_report, True)
        report['input'] = input_status(server)
        model = await _resolve(adapter_device, 'get_device_model')(server)
        if model:
            report['model'] = model
            if getattr(server, '_mirros_product_type', None):
                report['product_type'] = getattr(server, '_mirros_product_type', None)
        write_json(writer, b'200 OK', report)
    else:
        try:
            orientation = await asyncio.wait_for(_resolve(adapter_device, 'read_orientation')(server), 3)
            write_json(writer, b'200 OK', {'orientation': orientation})
        except Exception:
            record_diagnostic_error('orientation_unavailable')
            write_json(writer, b'503 Service Unavailable', b'{"orientation":null}')
    await writer.drain()
    writer.close()
