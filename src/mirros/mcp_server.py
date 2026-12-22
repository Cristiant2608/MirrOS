"""Optional local MCP (Model Context Protocol) JSON-RPC 2.0 stdio server for MirrOS.

Zero external dependencies: bridges stdio JSON-RPC 2.0 requests to a running local
MirrOS HTTP server (`http://127.0.0.1:<port>`) with a mandatory iPhone lock-state
safety gate before any mutating or interactive automation tool.
"""

from __future__ import annotations

import base64
import json
import math
import os
import sys
from typing import Any, Callable
import urllib.error
import urllib.request

from mirros import __version__
from mirros.screen_dim import HID_KEY_RETURN, HID_MOD_LSHIFT, char_to_hid_usages

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "mirros"
SERVER_VERSION = __version__

LOCKED_REFUSAL_MESSAGE = (
    "Action cancelled: iPhone is locked. Unlock the iPhone to allow local automation."
)
LOCK_STATE_UNAVAILABLE_MESSAGE = (
    "Action cancelled: could not verify iPhone lock state."
)

ALLOWED_BUTTONS = ("home", "lock", "volume_up", "volume_down")
HID_MAX_COORD = 65535
SWIPE_MIN_STEPS = 2
SWIPE_MAX_STEPS = 20
SWIPE_DEFAULT_STEPS = 6
PINCH_MIN_SCALE = 0.25
PINCH_MAX_SCALE = 4.0
CLIPBOARD_MAX_CHARS = 4000
TYPE_TEXT_MAX_CHARS = 500

_EXTRA_ASCII_HID_USAGES: dict[str, list[int]] = {
    "\n": [HID_KEY_RETURN],
    "\t": [0x2B],
    "=": [0x2E],
    "[": [0x2F],
    "]": [0x30],
    "\\": [0x31],
    ";": [0x33],
    "'": [0x34],
    "`": [0x35],
    ",": [0x36],
    ".": [0x37],
    "/": [0x38],
    "!": [HID_MOD_LSHIFT, 0x1E],
    "@": [HID_MOD_LSHIFT, 0x1F],
    "#": [HID_MOD_LSHIFT, 0x20],
    "$": [HID_MOD_LSHIFT, 0x21],
    "%": [HID_MOD_LSHIFT, 0x22],
    "^": [HID_MOD_LSHIFT, 0x23],
    "&": [HID_MOD_LSHIFT, 0x24],
    "*": [HID_MOD_LSHIFT, 0x25],
    "(": [HID_MOD_LSHIFT, 0x26],
    ")": [HID_MOD_LSHIFT, 0x27],
    "+": [HID_MOD_LSHIFT, 0x2E],
    "{": [HID_MOD_LSHIFT, 0x2F],
    "}": [HID_MOD_LSHIFT, 0x30],
    "|": [HID_MOD_LSHIFT, 0x31],
    ":": [HID_MOD_LSHIFT, 0x33],
    '"': [HID_MOD_LSHIFT, 0x34],
    "~": [HID_MOD_LSHIFT, 0x35],
    "<": [HID_MOD_LSHIFT, 0x36],
    ">": [HID_MOD_LSHIFT, 0x37],
    "?": [HID_MOD_LSHIFT, 0x38],
}

LOCK_GATED_TOOLS = frozenset({
    "mirros_launch_app",
    "mirros_send_button",
    "mirros_set_location",
    "mirros_clear_location",
    "mirros_tap",
    "mirros_swipe",
    "mirros_pinch",
    "mirros_set_clipboard",
    "mirros_screenshot",
    "mirros_type_text",
})

# Standard JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

HttpCallFn = Callable[[str, str, dict[str, Any] | None], tuple[int, Any]]

TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "mirros_status",
        "description": "Return session health, device info, and lock state from the running MirrOS local server.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_doctor",
        "description": "Run local MirrOS environment readiness checks (Python, pymobiledevice3, usbmuxd, optional tools).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_list_apps",
        "description": "List installed iPhone applications from the running MirrOS session.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_launch_app",
        "description": "Launch an iPhone application by bundle identifier (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_id": {
                    "type": "string",
                    "description": "Application bundle identifier (e.g. com.apple.Preferences).",
                },
            },
            "required": ["bundle_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_send_button",
        "description": "Press a hardware button on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "enum": list(ALLOWED_BUTTONS),
                    "description": "Hardware button name.",
                },
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_set_location",
        "description": "Set simulated GPS coordinates on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "latitude": {
                    "type": "number",
                    "minimum": -90,
                    "maximum": 90,
                    "description": "Latitude in decimal degrees (-90 to 90).",
                },
                "longitude": {
                    "type": "number",
                    "minimum": -180,
                    "maximum": 180,
                    "description": "Longitude in decimal degrees (-180 to 180).",
                },
            },
            "required": ["latitude", "longitude"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_clear_location",
        "description": "Clear simulated GPS coordinates on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_tap",
        "description": "Tap a normalized screen coordinate (0..1) on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Normalized horizontal coordinate (0.0 to 1.0).",
                },
                "y": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Normalized vertical coordinate (0.0 to 1.0).",
                },
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_swipe",
        "description": "Swipe smoothly between two normalized screen coordinates (0..1) on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x1": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Start normalized horizontal coordinate (0.0 to 1.0).",
                },
                "y1": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Start normalized vertical coordinate (0.0 to 1.0).",
                },
                "x2": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "End normalized horizontal coordinate (0.0 to 1.0).",
                },
                "y2": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "End normalized vertical coordinate (0.0 to 1.0).",
                },
                "steps": {
                    "type": "integer",
                    "minimum": SWIPE_MIN_STEPS,
                    "maximum": SWIPE_MAX_STEPS,
                    "default": SWIPE_DEFAULT_STEPS,
                    "description": "Number of interpolation steps (2 to 20, default 6).",
                },
            },
            "required": ["x1", "y1", "x2", "y2"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_pinch",
        "description": "Perform a two-finger pinch/zoom gesture at a normalized coordinate on the iPhone (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Center normalized horizontal coordinate (0.0 to 1.0).",
                },
                "y": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Center normalized vertical coordinate (0.0 to 1.0).",
                },
                "scale": {
                    "type": "number",
                    "minimum": PINCH_MIN_SCALE,
                    "maximum": PINCH_MAX_SCALE,
                    "description": "Pinch scale factor (0.25 to 4.0; <1 zooms out, >1 zooms in).",
                },
            },
            "required": ["x", "y", "scale"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_set_clipboard",
        "description": "Set text on the iPhone clipboard (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": CLIPBOARD_MAX_CHARS,
                    "description": "Text to copy to the iPhone clipboard (1 to 4000 characters).",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_screenshot",
        "description": "Capture a PNG screenshot of the iPhone display and return it as a base64 image block (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "mirros_type_text",
        "description": "Type printable ASCII text (plus newline/tab) on the iPhone via USB HID keyboard events (requires unlocked iPhone).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": TYPE_TEXT_MAX_CHARS,
                    "description": "Printable ASCII text (including newline and tab) to type (1 to 500 characters).",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
)

_TOOL_NAMES = frozenset(tool["name"] for tool in TOOLS)


def _build_cookie_header() -> str | None:
    raw = os.environ.get("MIRROS_SESSION_COOKIE", "").strip()
    if not raw:
        return None
    if "=" in raw:
        return raw
    return f"mirros_session={raw}"


def _decode_response_body(raw_bytes: bytes) -> Any:
    if not raw_bytes:
        return None
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def default_http_call(
    method: str,
    url: str,
    body: dict[str, Any] | None = None,
    timeout: float = 10.0,
) -> tuple[int, Any]:
    """Perform an HTTP request against the local MirrOS server using stdlib urllib."""
    headers: dict[str, str] = {"Accept": "application/json, image/png;q=0.9"}
    cookie = _build_cookie_header()
    if cookie:
        headers["Cookie"] = cookie

    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            content_type = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type == "image/png":
                return int(resp.status), raw
            return int(resp.status), _decode_response_body(raw)
    except urllib.error.HTTPError as err:
        raw = err.read() if err.fp is not None else b""
        return int(err.code), _decode_response_body(raw)
    except urllib.error.URLError as err:
        raise RuntimeError(f"MirrOS local server unreachable at {url}: {err.reason}") from err


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _tool_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    if isinstance(payload, str):
        text = payload
    else:
        text = json.dumps(payload, ensure_ascii=False)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_valid_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_unit_coord(value: Any) -> bool:
    return _is_valid_number(value) and 0.0 <= float(value) <= 1.0


def _norm_to_hid(value: float) -> int:
    return max(0, min(HID_MAX_COORD, round(float(value) * HID_MAX_COORD)))


def _char_to_hid_usages(ch: str) -> list[int] | None:
    """Map printable ASCII characters plus newline and tab to USB HID keyboard usages."""
    usages = char_to_hid_usages(ch)
    if usages is not None:
        return usages
    extra = _EXTRA_ASCII_HID_USAGES.get(ch)
    return list(extra) if extra is not None else None


def _check_lock_state_gate(base_url: str, http_call: HttpCallFn) -> str | None:
    """Return a refusal message if the iPhone is locked or lock state cannot be verified."""
    status, payload = http_call("GET", f"{base_url}/lock-state", None)
    if status != 200 or not isinstance(payload, dict):
        return LOCK_STATE_UNAVAILABLE_MESSAGE
    if payload.get("lockScreenVisible") is True:
        return LOCKED_REFUSAL_MESSAGE
    if payload.get("lockScreenVisible") is not False:
        return LOCK_STATE_UNAVAILABLE_MESSAGE
    return None


def _execute_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    base_url: str,
    http_call: HttpCallFn,
) -> dict[str, Any]:
    base = base_url.rstrip("/")

    if name == "mirros_doctor":
        from mirros.diagnostics import run_doctor_checks

        checks = run_doctor_checks()
        return _tool_result({"checks": checks})

    if name == "mirros_status":
        health_status, health_data = http_call("GET", f"{base}/health", None)
        lock_status, lock_data = http_call("GET", f"{base}/lock-state", None)
        device_info: Any = None
        try:
            info_status, info_data = http_call("GET", f"{base}/info", None)
            if info_status == 200:
                device_info = info_data
        except Exception:
            device_info = None
        result: dict[str, Any] = {
            "health": health_data,
            "health_status": health_status,
            "lock_state": lock_data,
            "lock_state_status": lock_status,
        }
        if device_info is not None:
            result["device"] = device_info
        return _tool_result(result)

    if name == "mirros_list_apps":
        status, payload = http_call("GET", f"{base}/apps", None)
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"apps": payload})

    # Mandatory Lock-State Safety Gate for all mutating/interactive tools
    if name in LOCK_GATED_TOOLS:
        refusal = _check_lock_state_gate(base, http_call)
        if refusal is not None:
            return _tool_result(refusal, is_error=True)

    if name == "mirros_launch_app":
        bundle_id = arguments["bundle_id"].strip()
        status, payload = http_call("POST", f"{base}/apps/launch", {"bundle_id": bundle_id})
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "bundle_id": bundle_id, "result": payload})

    if name == "mirros_send_button":
        button_name = arguments["name"]
        status, payload = http_call("POST", f"{base}/button", {"name": button_name})
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "name": button_name, "result": payload})

    if name == "mirros_set_location":
        lat = float(arguments["latitude"])
        lon = float(arguments["longitude"])
        status, payload = http_call("POST", f"{base}/location", {"latitude": lat, "longitude": lon})
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "latitude": lat, "longitude": lon, "result": payload})

    if name == "mirros_clear_location":
        status, payload = http_call("DELETE", f"{base}/location", None)
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "result": payload})

    if name == "mirros_tap":
        x = float(arguments["x"])
        y = float(arguments["y"])
        hid_x = _norm_to_hid(x)
        hid_y = _norm_to_hid(y)
        status, payload = http_call(
            "POST", f"{base}/touch", {"type": "contact", "x": hid_x, "y": hid_y}
        )
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        status, payload = http_call(
            "POST", f"{base}/touch", {"type": "release", "x": hid_x, "y": hid_y}
        )
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result(
            {"status": "ok", "x": x, "y": y, "hid_x": hid_x, "hid_y": hid_y, "result": payload}
        )

    if name == "mirros_swipe":
        x1 = float(arguments["x1"])
        y1 = float(arguments["y1"])
        x2 = float(arguments["x2"])
        y2 = float(arguments["y2"])
        steps = SWIPE_DEFAULT_STEPS if arguments.get("steps") is None else int(arguments["steps"])
        last_hid_x = _norm_to_hid(x1)
        last_hid_y = _norm_to_hid(y1)
        for step in range(steps + 1):
            progress = step / steps
            cur_x = x1 + (x2 - x1) * progress
            cur_y = y1 + (y2 - y1) * progress
            last_hid_x = _norm_to_hid(cur_x)
            last_hid_y = _norm_to_hid(cur_y)
            status, payload = http_call(
                "POST", f"{base}/touch", {"type": "contact", "x": last_hid_x, "y": last_hid_y}
            )
            if status >= 400:
                if step > 0:
                    try:
                        http_call(
                            "POST",
                            f"{base}/touch",
                            {"type": "release", "x": last_hid_x, "y": last_hid_y},
                        )
                    except Exception:
                        pass
                return _tool_result(
                    {"status": "error", "http_status": status, "detail": payload},
                    is_error=True,
                )
        status, payload = http_call(
            "POST", f"{base}/touch", {"type": "release", "x": last_hid_x, "y": last_hid_y}
        )
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result(
            {
                "status": "ok",
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "steps": steps,
                "result": payload,
            }
        )

    if name == "mirros_pinch":
        x = float(arguments["x"])
        y = float(arguments["y"])
        scale = float(arguments["scale"])
        status, payload = http_call("POST", f"{base}/pinch", {"x": x, "y": y, "scale": scale})
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "x": x, "y": y, "scale": scale, "result": payload})

    if name == "mirros_set_clipboard":
        text = arguments["text"]
        status, payload = http_call("POST", f"{base}/clipboard", {"text": text})
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        return _tool_result({"status": "ok", "length": len(text), "result": payload})

    if name == "mirros_screenshot":
        status, payload = http_call("GET", f"{base}/screenshot", None)
        if status >= 400:
            return _tool_result(
                {"status": "error", "http_status": status, "detail": payload},
                is_error=True,
            )
        if not isinstance(payload, (bytes, bytearray)) or not payload:
            return _tool_result(
                {"status": "error", "message": "Empty or non-binary screenshot response."},
                is_error=True,
            )
        encoded = base64.b64encode(bytes(payload)).decode("ascii")
        return {
            "content": [{"type": "image", "data": encoded, "mimeType": "image/png"}],
            "isError": False,
        }

    if name == "mirros_type_text":
        text = arguments["text"]
        for ch in text:
            usages = _char_to_hid_usages(ch)
            assert usages is not None
            status, payload = http_call("POST", f"{base}/key", {"usages": usages})
            if status >= 400:
                try:
                    http_call("POST", f"{base}/key", {"usages": []})
                except Exception:
                    pass
                return _tool_result(
                    {"status": "error", "http_status": status, "detail": payload},
                    is_error=True,
                )
            status, payload = http_call("POST", f"{base}/key", {"usages": []})
            if status >= 400:
                return _tool_result(
                    {"status": "error", "http_status": status, "detail": payload},
                    is_error=True,
                )
        return _tool_result({"status": "ok", "length": len(text), "keys_sent": len(text)})

    return _tool_result(f"Unknown tool: {name}", is_error=True)


def _validate_tool_arguments(name: str, arguments: dict[str, Any]) -> str | None:
    """Validate tool arguments; return an error message string if invalid, else None."""
    if name == "mirros_launch_app":
        bundle_id = arguments.get("bundle_id")
        if (
            not isinstance(bundle_id, str)
            or not bundle_id.strip()
            or len(bundle_id.strip()) > 255
            or any(c.isspace() for c in bundle_id.strip())
        ):
            return "Invalid 'bundle_id': expected a non-empty bundle identifier without whitespace."
        return None

    if name == "mirros_send_button":
        btn = arguments.get("name")
        if not isinstance(btn, str) or btn not in ALLOWED_BUTTONS:
            return f"Invalid 'name': must be one of {', '.join(ALLOWED_BUTTONS)}."
        return None

    if name == "mirros_set_location":
        lat = arguments.get("latitude")
        lon = arguments.get("longitude")
        if not _is_valid_number(lat) or not (-90.0 <= float(lat) <= 90.0):
            return "Invalid 'latitude': expected a finite number between -90 and 90."
        if not _is_valid_number(lon) or not (-180.0 <= float(lon) <= 180.0):
            return "Invalid 'longitude': expected a finite number between -180 and 180."
        return None

    if name == "mirros_tap":
        if not _is_unit_coord(arguments.get("x")):
            return "Invalid 'x': expected a finite number between 0 and 1."
        if not _is_unit_coord(arguments.get("y")):
            return "Invalid 'y': expected a finite number between 0 and 1."
        return None

    if name == "mirros_swipe":
        for key in ("x1", "y1", "x2", "y2"):
            if not _is_unit_coord(arguments.get(key)):
                return f"Invalid '{key}': expected a finite number between 0 and 1."
        steps = arguments.get("steps")
        if steps is not None and (
            not _is_valid_int(steps) or not (SWIPE_MIN_STEPS <= steps <= SWIPE_MAX_STEPS)
        ):
            return f"Invalid 'steps': expected an integer between {SWIPE_MIN_STEPS} and {SWIPE_MAX_STEPS}."
        return None

    if name == "mirros_pinch":
        if not _is_unit_coord(arguments.get("x")):
            return "Invalid 'x': expected a finite number between 0 and 1."
        if not _is_unit_coord(arguments.get("y")):
            return "Invalid 'y': expected a finite number between 0 and 1."
        scale = arguments.get("scale")
        if not _is_valid_number(scale) or not (PINCH_MIN_SCALE <= float(scale) <= PINCH_MAX_SCALE):
            return f"Invalid 'scale': expected a finite number between {PINCH_MIN_SCALE} and {PINCH_MAX_SCALE}."
        return None

    if name == "mirros_set_clipboard":
        text = arguments.get("text")
        if not isinstance(text, str) or not (1 <= len(text) <= CLIPBOARD_MAX_CHARS):
            return f"Invalid 'text': expected a string between 1 and {CLIPBOARD_MAX_CHARS} characters."
        return None

    if name == "mirros_type_text":
        text = arguments.get("text")
        if not isinstance(text, str) or not (1 <= len(text) <= TYPE_TEXT_MAX_CHARS):
            return f"Invalid 'text': expected a string between 1 and {TYPE_TEXT_MAX_CHARS} characters."
        for ch in text:
            if _char_to_hid_usages(ch) is None:
                return "Invalid 'text': only printable ASCII characters, newline, and tab are supported."
        return None

    return None


def handle_jsonrpc_message(
    msg: Any,
    *,
    base_url: str,
    http_call: HttpCallFn | None = None,
) -> dict[str, Any] | None:
    """Handle a single decoded JSON-RPC 2.0 message and return a response dict or None."""
    if not isinstance(msg, dict):
        return _jsonrpc_error(None, INVALID_REQUEST, "Invalid Request: expected JSON object.")

    has_id = "id" in msg
    req_id = msg.get("id")
    method = msg.get("method")

    if msg.get("jsonrpc") != "2.0" or not isinstance(method, str) or not method:
        if not has_id:
            return None
        return _jsonrpc_error(req_id, INVALID_REQUEST, "Invalid JSON-RPC 2.0 request.")

    # JSON-RPC 2.0 notifications have no "id" and must be ignored cleanly without a response.
    if not has_id:
        return None

    if method == "initialize":
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": SERVER_NAME,
                    "version": SERVER_VERSION,
                },
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        return _jsonrpc_result(req_id, {"tools": list(TOOLS)})

    if method == "tools/call":
        params = msg.get("params")
        if not isinstance(params, dict):
            return _jsonrpc_error(req_id, INVALID_PARAMS, "Invalid params: expected object.")

        tool_name = params.get("name")
        if not isinstance(tool_name, str) or tool_name not in _TOOL_NAMES:
            return _jsonrpc_error(req_id, INVALID_PARAMS, f"Unknown tool: {tool_name!r}.")

        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, INVALID_PARAMS, "Invalid params: 'arguments' must be an object.")

        validation_error = _validate_tool_arguments(tool_name, arguments)
        if validation_error is not None:
            return _jsonrpc_error(req_id, INVALID_PARAMS, validation_error)

        caller = http_call or default_http_call
        try:
            result = _execute_tool(tool_name, arguments, base_url=base_url, http_call=caller)
        except Exception as err:
            result = _tool_result(f"Tool execution failed: {err}", is_error=True)
        return _jsonrpc_result(req_id, result)

    return _jsonrpc_error(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def run_mcp_stdio(
    port: int = 8080,
    *,
    stdin: Any = None,
    stdout: Any = None,
    http_call: HttpCallFn | None = None,
) -> int:
    """Run the MirrOS local MCP JSON-RPC 2.0 server over stdio."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    base_url = f"http://127.0.0.1:{port}"

    try:
        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as err:
                response: dict[str, Any] | None = _jsonrpc_error(
                    None, PARSE_ERROR, f"Parse error: {err.msg}"
                )
            else:
                response = handle_jsonrpc_message(
                    msg, base_url=base_url, http_call=http_call
                )
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
                out_stream.flush()
    except KeyboardInterrupt:
        return 0
    return 0
