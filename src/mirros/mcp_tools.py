"""MCP tool schema definitions and shared validation constants for MirrOS."""

from __future__ import annotations

from typing import Any

ALLOWED_BUTTONS = ("home", "lock", "volume_up", "volume_down")
SWIPE_MIN_STEPS = 2
SWIPE_MAX_STEPS = 20
SWIPE_DEFAULT_STEPS = 6
PINCH_MIN_SCALE = 0.25
PINCH_MAX_SCALE = 4.0
CLIPBOARD_MAX_CHARS = 4000
TYPE_TEXT_MAX_CHARS = 500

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
