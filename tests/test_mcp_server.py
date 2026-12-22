"""Unit tests for the optional local MirrOS MCP JSON-RPC 2.0 stdio server."""

import asyncio
import base64
import io
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from mirros import adapter_http
from mirros.cli import main as cli_main
from mirros.mcp_server import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    LOCK_STATE_UNAVAILABLE_MESSAGE,
    LOCKED_REFUSAL_MESSAGE,
    MCP_PROTOCOL_VERSION,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    _build_cookie_header,
    default_http_call,
    handle_jsonrpc_message,
    run_mcp_stdio,
)

BASE_URL = "http://127.0.0.1:8080"


class McpProtocolTests(unittest.TestCase):
    def test_initialize_returns_capabilities_and_server_info(self):
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            base_url=BASE_URL,
        )
        self.assertEqual(resp["jsonrpc"], "2.0")
        self.assertEqual(resp["id"], 1)
        result = resp["result"]
        self.assertEqual(result["protocolVersion"], MCP_PROTOCOL_VERSION)
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], "mirros")
        self.assertTrue(result["serverInfo"]["version"])

    def test_ping_returns_empty_result(self):
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": "p1", "method": "ping"},
            base_url=BASE_URL,
        )
        self.assertEqual(resp, {"jsonrpc": "2.0", "id": "p1", "result": {}})

    def test_notifications_are_ignored_cleanly(self):
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            base_url=BASE_URL,
        )
        self.assertIsNone(resp)

    def test_tools_list_exposes_all_expected_tools(self):
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            base_url=BASE_URL,
        )
        tools = resp["result"]["tools"]
        names = [t["name"] for t in tools]
        self.assertEqual(
            names,
            [
                "mirros_status",
                "mirros_doctor",
                "mirros_list_apps",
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
            ],
        )
        for tool in tools:
            self.assertIn("description", tool)
            self.assertIn("inputSchema", tool)
            self.assertEqual(tool["inputSchema"]["type"], "object")

    def test_invalid_method_and_invalid_request(self):
        resp_method = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 3, "method": "unknown/method"},
            base_url=BASE_URL,
        )
        self.assertEqual(resp_method["error"]["code"], METHOD_NOT_FOUND)

        resp_non_dict = handle_jsonrpc_message(["not", "an", "object"], base_url=BASE_URL)
        self.assertEqual(resp_non_dict["error"]["code"], INVALID_REQUEST)

        resp_bad_version = handle_jsonrpc_message(
            {"jsonrpc": "1.0", "id": 4, "method": "ping"},
            base_url=BASE_URL,
        )
        self.assertEqual(resp_bad_version["error"]["code"], INVALID_REQUEST)

    def test_invalid_tool_params(self):
        # Missing params object
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": "bad"},
            base_url=BASE_URL,
        )
        self.assertEqual(resp["error"]["code"], INVALID_PARAMS)

        # Unknown tool name
        resp = handle_jsonrpc_message(
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "no_such_tool"}},
            base_url=BASE_URL,
        )
        self.assertEqual(resp["error"]["code"], INVALID_PARAMS)

        # Invalid button name
        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "mirros_send_button", "arguments": {"name": "power_off"}},
            },
            base_url=BASE_URL,
        )
        self.assertEqual(resp["error"]["code"], INVALID_PARAMS)

        # Invalid coordinates (out of range / boolean)
        for bad_args in (
            {"latitude": 95.0, "longitude": 0.0},
            {"latitude": 0.0, "longitude": -181.0},
            {"latitude": True, "longitude": 0.0},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "mirros_set_location", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(resp["error"]["code"], INVALID_PARAMS)

        # Invalid bundle_id
        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {"name": "mirros_launch_app", "arguments": {"bundle_id": "bad id"}},
            },
            base_url=BASE_URL,
        )
        self.assertEqual(resp["error"]["code"], INVALID_PARAMS)

    def test_invalid_interactive_tool_params(self):
        # mirros_tap invalid bounds/types
        for bad_args in (
            {"x": -0.01, "y": 0.5},
            {"x": 1.01, "y": 0.5},
            {"x": 0.5, "y": -0.1},
            {"x": 0.5, "y": 1.5},
            {"x": True, "y": 0.5},
            {"x": float("nan"), "y": 0.5},
            {"x": 0.5, "y": float("inf")},
            {"x": 0.5},
            {},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 101,
                    "method": "tools/call",
                    "params": {"name": "mirros_tap", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(resp["error"]["code"], INVALID_PARAMS, f"tap should reject {bad_args}")

        # mirros_swipe invalid bounds/steps
        for bad_args in (
            {"x1": -0.1, "y1": 0.2, "x2": 0.8, "y2": 0.2},
            {"x1": 0.2, "y1": 1.2, "x2": 0.8, "y2": 0.2},
            {"x1": 0.2, "y1": 0.2, "x2": 1.1, "y2": 0.2},
            {"x1": 0.2, "y1": 0.2, "x2": 0.8, "y2": -0.5},
            {"x1": 0.2, "y1": 0.2, "x2": 0.8, "y2": 0.8, "steps": 1},
            {"x1": 0.2, "y1": 0.2, "x2": 0.8, "y2": 0.8, "steps": 21},
            {"x1": 0.2, "y1": 0.2, "x2": 0.8, "y2": 0.8, "steps": 4.5},
            {"x1": 0.2, "y1": 0.2, "x2": 0.8, "y2": 0.8, "steps": True},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 102,
                    "method": "tools/call",
                    "params": {"name": "mirros_swipe", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(resp["error"]["code"], INVALID_PARAMS, f"swipe should reject {bad_args}")

        # mirros_pinch invalid coords/scale
        for bad_args in (
            {"x": -0.1, "y": 0.5, "scale": 1.5},
            {"x": 0.5, "y": 1.1, "scale": 1.5},
            {"x": 0.5, "y": 0.5, "scale": 0.24},
            {"x": 0.5, "y": 0.5, "scale": 4.01},
            {"x": 0.5, "y": 0.5, "scale": True},
            {"x": 0.5, "y": 0.5, "scale": float("nan")},
            {"x": 0.5, "y": 0.5},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 103,
                    "method": "tools/call",
                    "params": {"name": "mirros_pinch", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(resp["error"]["code"], INVALID_PARAMS, f"pinch should reject {bad_args}")

        # mirros_set_clipboard invalid text
        for bad_args in (
            {"text": ""},
            {"text": "a" * 4001},
            {"text": 12345},
            {"text": None},
            {},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 104,
                    "method": "tools/call",
                    "params": {"name": "mirros_set_clipboard", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(
                resp["error"]["code"], INVALID_PARAMS, f"set_clipboard should reject {bad_args}"
            )

        # mirros_type_text invalid text
        for bad_args in (
            {"text": ""},
            {"text": "a" * 501},
            {"text": 12345},
            {"text": None},
            {"text": "héllo"},
            {"text": "hi\r\n"},
            {"text": "bad\x00char"},
            {},
        ):
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 105,
                    "method": "tools/call",
                    "params": {"name": "mirros_type_text", "arguments": bad_args},
                },
                base_url=BASE_URL,
            )
            self.assertEqual(
                resp["error"]["code"], INVALID_PARAMS, f"type_text should reject {bad_args}"
            )


class McpToolExecutionTests(unittest.TestCase):
    def test_mirros_doctor_runs_locally(self):
        fake_checks = [{"id": "python", "status": "ok", "summary": "ok", "fix": None}]
        with patch("mirros.diagnostics.run_doctor_checks", return_value=fake_checks) as mock_doc:
            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "mirros_doctor", "arguments": {}},
                },
                base_url=BASE_URL,
            )
        mock_doc.assert_called_once()
        self.assertFalse(resp["result"]["isError"])
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["checks"], fake_checks)

    def test_mirros_status_combines_health_lock_state_and_device_info(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/health"):
                return 200, {"healthy": True, "reason": "ok"}
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "standByVisible": False, "supported": True}
            if url.endswith("/info"):
                return 200, {"model": "iPhone 15 Pro", "product_type": "iPhone16,1"}
            return 404, {"error": "not_found"}

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "mirros_status"},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["health"], {"healthy": True, "reason": "ok"})
        self.assertEqual(payload["lock_state"]["lockScreenVisible"], False)
        self.assertEqual(payload["device"]["model"], "iPhone 15 Pro")

    def test_mirros_list_apps_fetches_apps(self):
        def fake_http(method, url, body):
            self.assertEqual(method, "GET")
            self.assertEqual(url, f"{BASE_URL}/apps")
            return 200, [{"bundle_id": "com.apple.Preferences", "name": "Settings"}]

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "mirros_list_apps"},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["apps"][0]["bundle_id"], "com.apple.Preferences")

    def test_lock_state_gate_refuses_all_mutating_tools_when_locked(self):
        mutating_calls = [
            ("mirros_launch_app", {"bundle_id": "com.apple.Preferences"}),
            ("mirros_send_button", {"name": "home"}),
            ("mirros_set_location", {"latitude": 37.7749, "longitude": -122.4194}),
            ("mirros_clear_location", {}),
            ("mirros_tap", {"x": 0.5, "y": 0.5}),
            ("mirros_swipe", {"x1": 0.5, "y1": 0.8, "x2": 0.5, "y2": 0.2}),
            ("mirros_pinch", {"x": 0.5, "y": 0.5, "scale": 1.5}),
            ("mirros_set_clipboard", {"text": "hello"}),
            ("mirros_screenshot", {}),
            ("mirros_type_text", {"text": "hello"}),
        ]
        for tool_name, arguments in mutating_calls:
            seen_urls = []

            def fake_http(method, url, body, _seen=seen_urls):
                _seen.append((method, url))
                if url.endswith("/lock-state"):
                    return 200, {"lockScreenVisible": True, "supported": True}
                raise AssertionError(f"Mutating endpoint should NOT be called while locked: {method} {url}")

            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 20,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": arguments},
                },
                base_url=BASE_URL,
                http_call=fake_http,
            )
            self.assertTrue(resp["result"]["isError"], f"{tool_name} must fail when locked")
            self.assertEqual(resp["result"]["content"][0]["text"], LOCKED_REFUSAL_MESSAGE)
            self.assertEqual(seen_urls, [("GET", f"{BASE_URL}/lock-state")])

    def test_lock_state_gate_refuses_interactive_tools_when_lock_state_unknown(self):
        interactive_calls = [
            ("mirros_tap", {"x": 0.5, "y": 0.5}),
            ("mirros_swipe", {"x1": 0.2, "y1": 0.8, "x2": 0.2, "y2": 0.2, "steps": 4}),
            ("mirros_pinch", {"x": 0.5, "y": 0.5, "scale": 0.5}),
            ("mirros_set_clipboard", {"text": "hello"}),
            ("mirros_screenshot", {}),
            ("mirros_type_text", {"text": "hello"}),
        ]
        unknown_responses = [
            (200, {"lockScreenVisible": None, "supported": False}),
            (200, {"supported": False}),
            (503, {"error": "unavailable"}),
        ]
        for tool_name, arguments in interactive_calls:
            for lock_status, lock_body in unknown_responses:
                seen_urls = []

                def fake_http(method, url, body, _seen=seen_urls, _st=lock_status, _bd=lock_body):
                    _seen.append((method, url))
                    if url.endswith("/lock-state"):
                        return _st, _bd
                    raise AssertionError(
                        f"Interactive endpoint should NOT be called on unknown lock state: {method} {url}"
                    )

                resp = handle_jsonrpc_message(
                    {
                        "jsonrpc": "2.0",
                        "id": 21,
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments},
                    },
                    base_url=BASE_URL,
                    http_call=fake_http,
                )
                self.assertTrue(resp["result"]["isError"], f"{tool_name} must fail-closed on unknown lock state")
                self.assertEqual(resp["result"]["content"][0]["text"], LOCK_STATE_UNAVAILABLE_MESSAGE)
                self.assertEqual(seen_urls, [("GET", f"{BASE_URL}/lock-state")])

    def test_mutating_tools_succeed_when_unlocked(self):
        cases = [
            (
                "mirros_launch_app",
                {"bundle_id": "com.apple.Preferences"},
                ("POST", f"{BASE_URL}/apps/launch", {"bundle_id": "com.apple.Preferences"}),
            ),
            (
                "mirros_send_button",
                {"name": "volume_up"},
                ("POST", f"{BASE_URL}/button", {"name": "volume_up"}),
            ),
            (
                "mirros_set_location",
                {"latitude": 40.4168, "longitude": -3.7038},
                ("POST", f"{BASE_URL}/location", {"latitude": 40.4168, "longitude": -3.7038}),
            ),
            (
                "mirros_clear_location",
                {},
                ("DELETE", f"{BASE_URL}/location", None),
            ),
        ]
        for tool_name, arguments, expected_call in cases:
            calls = []

            def fake_http(method, url, body, _calls=calls):
                _calls.append((method, url, body))
                if url.endswith("/lock-state"):
                    return 200, {"lockScreenVisible": False, "supported": True}
                return 200, {"status": "ok"}

            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 30,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": arguments},
                },
                base_url=BASE_URL,
                http_call=fake_http,
            )
            self.assertFalse(resp["result"]["isError"], f"{tool_name} should succeed when unlocked")
            self.assertEqual(calls[0], ("GET", f"{BASE_URL}/lock-state", None))
            self.assertEqual(calls[1], expected_call)

    def test_mirros_tap_succeeds_when_unlocked(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            return 200, "ok"

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {"name": "mirros_tap", "arguments": {"x": 0.5, "y": 1.0}},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(
            calls,
            [
                ("GET", f"{BASE_URL}/lock-state", None),
                ("POST", f"{BASE_URL}/touch", {"type": "contact", "x": 32768, "y": 65535}),
                ("POST", f"{BASE_URL}/touch", {"type": "release", "x": 32768, "y": 65535}),
            ],
        )
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["hid_x"], 32768)
        self.assertEqual(payload["hid_y"], 65535)

    def test_mirros_swipe_interpolates_and_releases_when_unlocked(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            return 200, "ok"

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 32,
                "method": "tools/call",
                "params": {
                    "name": "mirros_swipe",
                    "arguments": {"x1": 0.0, "y1": 1.0, "x2": 1.0, "y2": 0.0, "steps": 2},
                },
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(
            calls,
            [
                ("GET", f"{BASE_URL}/lock-state", None),
                ("POST", f"{BASE_URL}/touch", {"type": "contact", "x": 0, "y": 65535}),
                ("POST", f"{BASE_URL}/touch", {"type": "contact", "x": 32768, "y": 32768}),
                ("POST", f"{BASE_URL}/touch", {"type": "contact", "x": 65535, "y": 0}),
                ("POST", f"{BASE_URL}/touch", {"type": "release", "x": 65535, "y": 0}),
            ],
        )

        # Default steps = 6 -> 1 lock-state + 7 contacts + 1 release = 9 HTTP calls
        calls.clear()
        resp_default = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 33,
                "method": "tools/call",
                "params": {
                    "name": "mirros_swipe",
                    "arguments": {"x1": 0.5, "y1": 0.8, "x2": 0.5, "y2": 0.2},
                },
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp_default["result"]["isError"])
        self.assertEqual(len(calls), 9)
        self.assertEqual(calls[0][1], f"{BASE_URL}/lock-state")
        self.assertTrue(all(c[2]["type"] == "contact" for c in calls[1:8]))
        self.assertEqual(calls[8][2]["type"], "release")
        payload = json.loads(resp_default["result"]["content"][0]["text"])
        self.assertEqual(payload["steps"], 6)

    def test_mirros_swipe_mid_error_attempts_release(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            if len(calls) == 3:
                return 503, {"error": "hid_unavailable"}
            return 200, "ok"

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 34,
                "method": "tools/call",
                "params": {
                    "name": "mirros_swipe",
                    "arguments": {"x1": 0.0, "y1": 0.5, "x2": 1.0, "y2": 0.5, "steps": 2},
                },
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertTrue(resp["result"]["isError"])
        self.assertEqual(calls[-1][2]["type"], "release")

    def test_mirros_pinch_and_set_clipboard_succeed_when_unlocked(self):
        cases = [
            (
                "mirros_pinch",
                {"x": 0.5, "y": 0.5, "scale": 2.0},
                ("POST", f"{BASE_URL}/pinch", {"x": 0.5, "y": 0.5, "scale": 2.0}),
            ),
            (
                "mirros_set_clipboard",
                {"text": "Hello MirrOS!"},
                ("POST", f"{BASE_URL}/clipboard", {"text": "Hello MirrOS!"}),
            ),
        ]
        for tool_name, arguments, expected_call in cases:
            calls = []

            def fake_http(method, url, body, _calls=calls):
                _calls.append((method, url, body))
                if url.endswith("/lock-state"):
                    return 200, {"lockScreenVisible": False, "supported": True}
                return 200, {"status": "ok"}

            resp = handle_jsonrpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 35,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": arguments},
                },
                base_url=BASE_URL,
                http_call=fake_http,
            )
            self.assertFalse(resp["result"]["isError"], f"{tool_name} should succeed when unlocked")
            self.assertEqual(calls, [("GET", f"{BASE_URL}/lock-state", None), expected_call])

    def test_mirros_screenshot_returns_base64_png_image_block_when_unlocked(self):
        fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake"
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            if url.endswith("/screenshot"):
                return 200, fake_png
            return 404, {"error": "not_found"}

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 36,
                "method": "tools/call",
                "params": {"name": "mirros_screenshot", "arguments": {}},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(
            calls,
            [
                ("GET", f"{BASE_URL}/lock-state", None),
                ("GET", f"{BASE_URL}/screenshot", None),
            ],
        )
        self.assertEqual(
            resp["result"],
            {
                "content": [
                    {
                        "type": "image",
                        "data": base64.b64encode(fake_png).decode("ascii"),
                        "mimeType": "image/png",
                    }
                ],
                "isError": False,
            },
        )

    def test_mirros_screenshot_handles_http_error(self):
        def fake_http(method, url, body):
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            return 503, {"status": "error", "message": "Could not capture device screenshot."}

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 37,
                "method": "tools/call",
                "params": {"name": "mirros_screenshot", "arguments": {}},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertTrue(resp["result"]["isError"])
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["http_status"], 503)

    def test_default_http_call_returns_raw_bytes_for_image_png(self):
        fake_png = b"\x89PNG\r\n\x1a\nrawbytes"
        fake_resp = MagicMock()
        fake_resp.status = 200
        fake_resp.headers = {"Content-Type": "image/png"}
        fake_resp.read.return_value = fake_png
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False

        with patch("urllib.request.urlopen", return_value=fake_resp):
            status, body = default_http_call("GET", f"{BASE_URL}/screenshot")
        self.assertEqual(status, 200)
        self.assertEqual(body, fake_png)

    def test_mirros_type_text_dispatches_hid_key_press_and_release_when_unlocked(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            return 200, "ok"

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 38,
                "method": "tools/call",
                "params": {"name": "mirros_type_text", "arguments": {"text": "Hi 1!\n\t"}},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertFalse(resp["result"]["isError"])
        self.assertEqual(
            calls,
            [
                ("GET", f"{BASE_URL}/lock-state", None),
                ("POST", f"{BASE_URL}/key", {"usages": [0xE1, 0x0B]}),  # 'H'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0x0C]}),  # 'i'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0x2C]}),  # ' '
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0x1E]}),  # '1'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0xE1, 0x1E]}),  # '!'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0x28]}),  # '\n'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
                ("POST", f"{BASE_URL}/key", {"usages": [0x2B]}),  # '\t'
                ("POST", f"{BASE_URL}/key", {"usages": []}),
            ],
        )
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload, {"status": "ok", "length": 7, "keys_sent": 7})

    def test_mirros_type_text_mid_error_attempts_key_release(self):
        calls = []

        def fake_http(method, url, body):
            calls.append((method, url, body))
            if url.endswith("/lock-state"):
                return 200, {"lockScreenVisible": False, "supported": True}
            if len(calls) == 2:
                return 503, {"error": "hid_unavailable"}
            return 200, "ok"

        resp = handle_jsonrpc_message(
            {
                "jsonrpc": "2.0",
                "id": 39,
                "method": "tools/call",
                "params": {"name": "mirros_type_text", "arguments": {"text": "ab"}},
            },
            base_url=BASE_URL,
            http_call=fake_http,
        )
        self.assertTrue(resp["result"]["isError"])
        self.assertEqual(calls[-1], ("POST", f"{BASE_URL}/key", {"usages": []}))

    def test_cookie_header_helper(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MIRROS_SESSION_COOKIE", None)
            self.assertIsNone(_build_cookie_header())
        with patch.dict(os.environ, {"MIRROS_SESSION_COOKIE": "abc123"}):
            self.assertEqual(_build_cookie_header(), "mirros_session=abc123")
        with patch.dict(os.environ, {"MIRROS_SESSION_COOKIE": "mirros_session=xyz789"}):
            self.assertEqual(_build_cookie_header(), "mirros_session=xyz789")


class McpStdioAndCliTests(unittest.TestCase):
    def test_run_mcp_stdio_processes_lines_and_handles_parse_error(self):
        input_lines = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            "{broken json",
            "",
        ]) + "\n"
        stdin = io.StringIO(input_lines)
        stdout = io.StringIO()

        code = run_mcp_stdio(port=8080, stdin=stdin, stdout=stdout)
        self.assertEqual(code, 0)

        out_lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(out_lines), 2)
        self.assertEqual(out_lines[0], {"jsonrpc": "2.0", "id": 1, "result": {}})
        self.assertEqual(out_lines[1]["error"]["code"], PARSE_ERROR)

    def test_cli_mcp_dispatch_default_and_custom_port(self):
        with patch.object(sys, "argv", ["mirros", "--mcp"]), \
             patch("mirros.mcp_server.run_mcp_stdio", return_value=0) as mock_mcp, \
             patch("mirros.cli.run_mirros") as mock_runner, \
             patch("sys.exit") as mock_exit:
            cli_main()
            mock_mcp.assert_called_once_with(port=8080)
            mock_runner.assert_not_called()
            mock_exit.assert_called_once_with(0)

        with patch.object(sys, "argv", ["mirros", "--mcp", "-p", "9123"]), \
             patch("mirros.mcp_server.run_mcp_stdio", return_value=0) as mock_mcp, \
             patch("mirros.cli.run_mirros") as mock_runner, \
             patch("sys.exit") as mock_exit:
            cli_main()
            mock_mcp.assert_called_once_with(port=9123)
            mock_runner.assert_not_called()
            mock_exit.assert_called_once_with(0)


class _FakeWriter:
    def __init__(self):
        self.buffer = bytearray()
        self.closed = False

    def write(self, data: bytes):
        self.buffer.extend(data)

    async def drain(self):
        pass

    def close(self):
        self.closed = True


def _make_reader(raw: bytes) -> asyncio.StreamReader:
    reader = asyncio.StreamReader()
    reader.feed_data(raw)
    reader.feed_eof()
    return reader


def _parse_http_response(raw: bytes) -> tuple[int, dict[str, str], bytes]:
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status_code = int(lines[0].split(" ", 2)[1])
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return status_code, headers, body


class ScreenshotHttpEndpointTests(unittest.TestCase):
    def test_get_screenshot_route_registered(self):
        self.assertIn((b"GET", b"/screenshot"), adapter_http.MIRROS_ROUTES)
        self.assertIn("_capture_png_screenshot", adapter_http._ORIG_HANDLERS)

    def test_get_screenshot_returns_png_and_503_on_error(self):
        server = SimpleNamespace(_refuse_request=lambda _headers: None, _mirros_token_gate=None)
        original = AsyncMock()
        fake_png = b"\x89PNG\r\n\x1a\nscreenshot-bytes"

        async def run():
            with patch(
                "mirros.adapter_http._capture_png_screenshot",
                new=AsyncMock(return_value=fake_png),
            ):
                writer = _FakeWriter()
                req = b"GET /screenshot HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
                await adapter_http.orientation_connection(server, _make_reader(req), writer, original)
                code, headers, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(headers.get("content-type"), "image/png")
                self.assertEqual(headers.get("cache-control"), "no-store")
                self.assertEqual(body, fake_png)

            with patch(
                "mirros.adapter_http._capture_png_screenshot",
                new=AsyncMock(side_effect=RuntimeError("capture unavailable")),
            ):
                writer = _FakeWriter()
                req = b"GET /screenshot HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
                await adapter_http.orientation_connection(server, _make_reader(req), writer, original)
                code, headers, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(headers.get("content-type"), "application/json")
                self.assertEqual(json.loads(body)["status"], "error")

        asyncio.run(run())

    def test_capture_png_screenshot_uses_screen_capture_service_in_memory(self):
        fake_png = b"\x89PNG\r\n\x1a\nin-memory"
        fake_service = MagicMock()
        fake_service.capture_screenshot = AsyncMock(return_value={"image": fake_png})
        fake_cm = MagicMock()
        fake_cm.__aenter__ = AsyncMock(return_value=fake_service)
        fake_cm.__aexit__ = AsyncMock(return_value=None)
        fake_cls = MagicMock(return_value=fake_cm)
        server = SimpleNamespace(_rsd="fake-rsd")

        with patch(
            "pymobiledevice3.remote.core_device.screen_capture_service.ScreenCaptureService",
            fake_cls,
        ):
            data = asyncio.run(adapter_http._capture_png_screenshot(server))

        self.assertEqual(data, fake_png)
        fake_cls.assert_called_once_with("fake-rsd")
        fake_service.capture_screenshot.assert_awaited_once_with(requested_format="png")


if __name__ == "__main__":
    unittest.main()
