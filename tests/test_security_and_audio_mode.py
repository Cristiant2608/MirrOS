"""Unit tests for Wave 3 localhost bootstrap token gate, PC-only audio helper, and runner opt-in."""

import asyncio
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros import adapter_hid
from mirros.adapter_http import orientation_connection
from mirros.runner import build_launch_url, run_mirros
from mirros.security import BootstrapTokenGate, build_bootstrap_location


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


def _parse_http_response(raw: bytes):
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status_line = lines[0]
    status_code = int(status_line.split(" ", 2)[1])
    headers = {}
    for line in lines[1:]:
        name, _, val = line.partition(":")
        headers[name.strip().lower()] = val.strip()
    return status_code, headers, body


def _make_server(token_gate=None):
    return SimpleNamespace(
        _refuse_request=lambda headers: None,
        _mirros_token_gate=token_gate,
        _mirros_media_paused=False,
        _hid_lock=asyncio.Lock(),
        _indigo=None,
        _rsd=SimpleNamespace(),
    )


class BootstrapTokenGateTests(unittest.TestCase):
    def test_single_use_and_reuse_rejection(self):
        now = [100.0]
        gate = BootstrapTokenGate(ttl_seconds=60.0, clock=lambda: now[0])

        self.assertIsNone(gate.consume_bootstrap(None))
        self.assertIsNone(gate.consume_bootstrap(""))
        self.assertIsNone(gate.consume_bootstrap("wrong-token"))

        session = gate.consume_bootstrap(gate.bootstrap_token)
        self.assertEqual(session, gate.session_token)
        # Reusing the same bootstrap token must be rejected
        self.assertIsNone(gate.consume_bootstrap(gate.bootstrap_token))

    def test_expired_token_rejected(self):
        now = [100.0]
        gate = BootstrapTokenGate(ttl_seconds=30.0, clock=lambda: now[0])
        now[0] = 130.0
        self.assertTrue(gate.is_expired())
        self.assertIsNone(gate.consume_bootstrap(gate.bootstrap_token))

    def test_cookie_authorization(self):
        gate = BootstrapTokenGate()
        self.assertFalse(gate.is_authorized(None))
        self.assertFalse(gate.is_authorized(""))
        self.assertFalse(gate.is_authorized("other=1; mirros_session=wrong"))
        self.assertTrue(gate.is_authorized(f"mirros_session={gate.session_token}"))
        self.assertTrue(gate.is_authorized(f"foo=bar; mirros_session={gate.session_token}; theme=dark"))

    def test_build_bootstrap_location_sanitizes_params(self):
        self.assertEqual(build_bootstrap_location({}), "/?mode=phone")
        self.assertEqual(
            build_bootstrap_location({
                "mode": ["studio"],
                "lang": ["es"],
                "software": ["1"],
                "quality": ["economy"],
                "t": ["secret"],
                "evil": ["javascript:alert(1)"],
            }),
            "/?mode=studio&software=1&quality=economy&lang=es",
        )
        self.assertEqual(
            build_bootstrap_location({"mode": ["invalid"], "lang": ["xx"], "quality": ["ultra"]}),
            "/?mode=phone",
        )


class HttpTokenGateIntegrationTests(unittest.TestCase):
    def test_bootstrap_sets_cookie_and_gates_subsequent_requests(self):
        now = [10.0]
        gate = BootstrapTokenGate(ttl_seconds=60.0, clock=lambda: now[0])
        server = _make_server(token_gate=gate)
        original = AsyncMock()

        async def run():
            # 1. Unauthorized request before bootstrap -> 403
            writer = _FakeWriter()
            reader = _make_reader(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n")
            await orientation_connection(server, reader, writer, original)
            code, _, body = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 403)
            self.assertEqual(json.loads(body)["status"], "error")

            # 2. Invalid bootstrap token -> 403
            writer = _FakeWriter()
            reader = _make_reader(b"GET /bootstrap?t=nope HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n")
            await orientation_connection(server, reader, writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 403)

            # 3. Valid bootstrap token -> 302 with HttpOnly SameSite=Strict cookie
            writer = _FakeWriter()
            req = f"GET /bootstrap?t={gate.bootstrap_token}&mode=studio&lang=es HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n".encode()
            await orientation_connection(server, _make_reader(req), writer, original)
            code, headers, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 302)
            self.assertEqual(headers["location"], "/?mode=studio&lang=es")
            self.assertIn(f"mirros_session={gate.session_token}", headers["set-cookie"])
            self.assertIn("HttpOnly", headers["set-cookie"])
            self.assertIn("SameSite=Strict", headers["set-cookie"])
            self.assertIn("Path=/", headers["set-cookie"])

            # 4. Reusing bootstrap token -> 403
            writer = _FakeWriter()
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, _ = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 403)

            # 5. Authorized request with session cookie -> 200
            with patch("mirros.adapter_media.session_health", return_value={"healthy": True}):
                writer = _FakeWriter()
                authed_req = (
                    f"GET /health HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    f"Cookie: mirros_session={gate.session_token}\r\n\r\n"
                ).encode()
                await orientation_connection(server, _make_reader(authed_req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertTrue(json.loads(body)["healthy"])

        asyncio.run(run())

    def test_upstream_passthrough_routes_require_session_cookie(self):
        gate = BootstrapTokenGate(ttl_seconds=600.0)
        server = _make_server(token_gate=gate)
        forwarded = []

        async def fake_original(srv, reader, writer):
            first_line = await reader.readline()
            forwarded.append(first_line)

        async def run():
            # Unauthorized GET /stream.bin and GET /audio.bin -> 403, never forwarded
            for path in (b"/stream.bin", b"/audio.bin"):
                writer = _FakeWriter()
                req = b"GET " + path + b" HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
                await orientation_connection(server, _make_reader(req), writer, fake_original)
                code, _, _ = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 403)
            self.assertEqual(forwarded, [])

            # Authorized GET /stream.bin -> forwarded intact to upstream
            writer = _FakeWriter()
            authed = (
                f"GET /stream.bin HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                f"Cookie: mirros_session={gate.session_token}\r\n\r\n"
            ).encode()
            await orientation_connection(server, _make_reader(authed), writer, fake_original)
            self.assertEqual(forwarded, [b"GET /stream.bin HTTP/1.1\r\n"])

        asyncio.run(run())

    def test_no_token_gate_preserves_unauthenticated_behavior(self):
        server = _make_server(token_gate=None)
        original = AsyncMock()

        async def run():
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("MIRROS_BOOTSTRAP_TOKEN", None)
                with patch("mirros.adapter_media.session_health", return_value={"healthy": True}):
                    writer = _FakeWriter()
                    reader = _make_reader(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n")
                    await orientation_connection(server, reader, writer, original)
                    code, _, body = _parse_http_response(bytes(writer.buffer))
                    self.assertEqual(code, 200)
                    self.assertTrue(json.loads(body)["healthy"])

        asyncio.run(run())


class PcOnlyAudioTests(unittest.TestCase):
    def test_set_pc_only_audio_sends_16_vol_down_and_1_vol_up(self):
        sent = []

        class _FakeIndigo:
            async def send_button(self, page, usage, state):
                sent.append((page, usage, state))

        server = _make_server()
        server._indigo = _FakeIndigo()

        async def run():
            with patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()):
                return await adapter_hid.set_pc_only_audio(server)

        result = asyncio.run(run())
        self.assertEqual(result, {"status": "ok"})
        self.assertEqual(len(sent), 34)
        # First 32 calls: 16 Volume Down pairs (0x0C, 0x00EA)
        down_calls = sent[:32]
        self.assertTrue(all(p == 0x0C and u == 0x00EA for p, u, _ in down_calls))
        # Last 2 calls: 1 Volume Up pair (0x0C, 0x00E9)
        up_calls = sent[32:]
        self.assertTrue(all(p == 0x0C and u == 0x00E9 for p, u, _ in up_calls))

    def test_set_pc_only_audio_falls_back_to_dedicated_indigo_session(self):
        sent = []

        class _TempIndigo:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def send_button(self, page, usage, state):
                sent.append((page, usage, state))

        server = _make_server()
        server._indigo = None

        async def run():
            with patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()), \
                 patch("pymobiledevice3.remote.core_device.hid_service.IndigoHIDService", _TempIndigo):
                return await adapter_hid.set_pc_only_audio(server)

        result = asyncio.run(run())
        self.assertEqual(result, {"status": "ok"})
        self.assertEqual(len(sent), 34)

    def test_post_pc_only_audio_http_endpoint_success_and_error(self):
        server = _make_server(token_gate=None)
        original = AsyncMock()

        async def run():
            with patch("mirros.adapter_hid.set_pc_only_audio", new=AsyncMock(return_value={"status": "ok"})):
                writer = _FakeWriter()
                reader = _make_reader(b"POST /pc-only-audio HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 0\r\n\r\n")
                await orientation_connection(server, reader, writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body), {"status": "ok"})

            with patch("mirros.adapter_hid.set_pc_only_audio", new=AsyncMock(return_value={"status": "error", "message": "HID failed"})):
                writer = _FakeWriter()
                reader = _make_reader(b"POST /pc-only-audio HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nContent-Length: 0\r\n\r\n")
                await orientation_connection(server, reader, writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)["status"], "error")

        asyncio.run(run())


class RunnerSecureTokenTests(unittest.TestCase):
    def test_build_launch_url_default_and_bootstrap(self):
        self.assertEqual(build_launch_url(8080, ["mode=phone"]), "http://127.0.0.1:8080/?mode=phone")
        self.assertEqual(
            build_launch_url(8080, ["mode=phone", "lang=es"], bootstrap_token="tok123"),
            "http://127.0.0.1:8080/bootstrap?t=tok123&mode=phone&lang=es",
        )

    def test_runner_opt_in_env_flag_sets_bootstrap_token_and_url(self):
        captured_env = {}

        def fake_start_process(cmd, **kwargs):
            captured_env.update(kwargs.get("env") or {})
            return None

        with patch.dict(os.environ, {"MIRROS_AUTH_TOKEN": "1"}, clear=False), \
             patch("mirros.runner.list_connected_devices", return_value=["test-device"]), \
             patch("mirros.runner.device_instructions"), \
             patch("mirros.runner.prepare_device", return_value=True), \
             patch("mirros.runner.get_available_port", return_value=8080), \
             patch("mirros.runner.wait_for_server", return_value=False), \
             patch("mirros.runner.start_process", side_effect=fake_start_process), \
             patch("mirros.runner.stop_server"), \
             patch("builtins.print") as mock_print:
            code = run_mirros(port=8080, lang="es")
            self.assertEqual(code, 1)
            token = captured_env.get("MIRROS_BOOTSTRAP_TOKEN")
            self.assertTrue(token)
            print_calls = [c.args[0] for c in mock_print.call_args_list if c.args]
            url_line = next((s for s in print_calls if "/bootstrap?t=" in s), None)
            self.assertIsNotNone(url_line)
            self.assertIn(f"t={token}", url_line)
            self.assertIn("mode=phone", url_line)
            self.assertIn("lang=es", url_line)


if __name__ == "__main__":
    unittest.main()
