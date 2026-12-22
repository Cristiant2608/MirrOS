"""Unit tests for the optional local MirrOS MCP JSON-RPC 2.0 stdio server."""

import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from mirros.cli import main as cli_main
from mirros.mcp_server import (
    INVALID_PARAMS,
    INVALID_REQUEST,
    LOCKED_REFUSAL_MESSAGE,
    MCP_PROTOCOL_VERSION,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    _build_cookie_header,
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


if __name__ == "__main__":
    unittest.main()
