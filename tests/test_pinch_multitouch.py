"""Unit tests for Wave 5A multitouch pinch-to-zoom backend (HID + HTTP POST /pinch)."""

import asyncio
import json
import math
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros import adapter_hid
from mirros.adapter_http import MIRROS_ROUTES, orientation_connection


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
    status_code = int(lines[0].split(" ", 2)[1])
    headers = {}
    for line in lines[1:]:
        name, _, val = line.partition(":")
        headers[name.strip().lower()] = val.strip()
    return status_code, headers, body


def _make_post_request(path: str, payload: bytes) -> bytes:
    return (
        f"POST {path} HTTP/1.1\r\n"
        f"Host: 127.0.0.1:8080\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(payload)}\r\n"
        f"Connection: close\r\n\r\n"
    ).encode("ascii") + payload


def _make_server(uhs=None, touch_service_id=257):
    return SimpleNamespace(
        _refuse_request=lambda headers: None,
        _mirros_token_gate=None,
        _mirros_media_paused=False,
        _hid_lock=asyncio.Lock(),
        _uhs=uhs,
        _touch_service_id=touch_service_id,
        _rsd=SimpleNamespace(),
    )


def _dist(x0: int, y0: int, x1: int, y1: int) -> float:
    return math.hypot(x1 - x0, y1 - y0)


class ValidatePinchParamsTests(unittest.TestCase):
    def test_valid_params_and_default_steps(self):
        self.assertEqual(adapter_hid.validate_pinch_params(0.5, 0.5, 1.5), (0.5, 0.5, 1.5, 6))
        self.assertEqual(adapter_hid.validate_pinch_params(0.25, 0.75, 0.5, 10), (0.25, 0.75, 0.5, 10))
        self.assertEqual(adapter_hid.validate_pinch_params(0.5, 0.5, 2.0, 8.0), (0.5, 0.5, 2.0, 8))

    def test_clamps_boundary_values(self):
        self.assertEqual(adapter_hid.validate_pinch_params(0.0, 1.0, 0.1, 1), (0.05, 0.95, 0.25, 2))
        self.assertEqual(adapter_hid.validate_pinch_params(0.02, 0.99, 10.0, 50), (0.05, 0.95, 4.0, 20))

    def test_rejects_booleans(self):
        for args in [
            (True, 0.5, 1.5, 6),
            (0.5, False, 1.5, 6),
            (0.5, 0.5, True, 6),
            (0.5, 0.5, 1.5, True),
        ]:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    adapter_hid.validate_pinch_params(*args)

    def test_rejects_non_finite_and_invalid_values(self):
        for args in [
            (float("nan"), 0.5, 1.5, 6),
            (0.5, float("inf"), 1.5, 6),
            (0.5, 0.5, float("-inf"), 6),
            (None, 0.5, 1.5, 6),
            ("abc", 0.5, 1.5, 6),
            (-0.1, 0.5, 1.5, 6),
            (0.5, 1.1, 1.5, 6),
            (0.5, 0.5, 0.0, 6),
            (0.5, 0.5, -1.5, 6),
            (0.5, 0.5, 1.5, 0),
            (0.5, 0.5, 1.5, -3),
            (0.5, 0.5, 1.5, 3.5),
            (0.5, 0.5, 1.5, "6"),
            (0.5, 0.5, 1.5, None),
        ]:
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    adapter_hid.validate_pinch_params(*args)


class PinchPathMathTests(unittest.TestCase):
    def test_zoom_in_spreads_fingers_symmetrically(self):
        f0, f1 = adapter_hid.compute_pinch_paths(0.5, 0.5, 2.0)
        start_dist = _dist(f0[0], f0[1], f1[0], f1[1])
        end_dist = _dist(f0[2], f0[3], f1[2], f1[3])
        self.assertGreater(end_dist, start_dist)
        center = round(0.5 * adapter_hid.TOUCHSCREEN_COORD_MAX)
        self.assertAlmostEqual((f0[0] + f1[0]) / 2, center, delta=1)
        self.assertAlmostEqual((f0[1] + f1[1]) / 2, center, delta=1)
        self.assertAlmostEqual((f0[2] + f1[2]) / 2, center, delta=1)
        self.assertAlmostEqual((f0[3] + f1[3]) / 2, center, delta=1)

    def test_zoom_out_pinches_fingers_together(self):
        f0, f1 = adapter_hid.compute_pinch_paths(0.5, 0.5, 0.5)
        start_dist = _dist(f0[0], f0[1], f1[0], f1[1])
        end_dist = _dist(f0[2], f0[3], f1[2], f1[3])
        self.assertLess(end_dist, start_dist)

    def test_edge_coordinates_clamped_within_safe_bounds(self):
        min_hid = round(0.02 * adapter_hid.TOUCHSCREEN_COORD_MAX)
        max_hid = round(0.98 * adapter_hid.TOUCHSCREEN_COORD_MAX)
        for cx, cy, scale in [(0.05, 0.05, 4.0), (0.95, 0.95, 0.25)]:
            f0, f1 = adapter_hid.compute_pinch_paths(cx, cy, scale)
            for coord in (*f0, *f1):
                self.assertGreaterEqual(coord, min_hid)
                self.assertLessEqual(coord, max_hid)


class SendPinchGestureTests(unittest.TestCase):
    def test_uses_existing_uhs_and_releases_both_contacts(self):
        recorded = []

        async def fake_send_multitouch(contacts, service_id=257):
            recorded.append((list(contacts), service_id))

        uhs = SimpleNamespace(send_multitouch=AsyncMock(side_effect=fake_send_multitouch))
        server = _make_server(uhs=uhs, touch_service_id=301)

        async def run():
            with patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()):
                return await adapter_hid.send_pinch_gesture(server, 0.5, 0.5, 2.0, steps=4)

        result = asyncio.run(run())
        self.assertEqual(result, {"status": "ok", "x": 0.5, "y": 0.5, "scale": 2.0})
        # 1 initial down + 4 move steps + 1 release = 6 reports
        self.assertEqual(len(recorded), 6)
        for contacts, svc_id in recorded[:-1]:
            self.assertEqual(svc_id, 301)
            self.assertEqual([c.identity for c in contacts], [0, 1])
            self.assertTrue(all(c.touching for c in contacts))
        release_contacts, release_svc_id = recorded[-1]
        self.assertEqual(release_svc_id, 301)
        self.assertEqual([c.identity for c in release_contacts], [0, 1])
        self.assertTrue(all(not c.touching for c in release_contacts))

    def test_falls_back_to_temporary_uhs_context(self):
        temp_uhs = SimpleNamespace(send_multitouch=AsyncMock())

        class _FakeTempUhs:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return temp_uhs

            async def __aexit__(self, exc_type, exc, tb):
                return False

        server = _make_server(uhs=None, touch_service_id=None)

        async def run():
            with (
                patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()),
                patch(
                    "pymobiledevice3.remote.core_device.hid_service.UniversalHIDServiceService",
                    _FakeTempUhs,
                ),
            ):
                return await adapter_hid.send_pinch_gesture(server, 0.5, 0.5, 0.5, steps=3)

        result = asyncio.run(run())
        self.assertEqual(result, {"status": "ok", "x": 0.5, "y": 0.5, "scale": 0.5})
        # 1 initial down + 3 moves + 1 release = 5 calls
        self.assertEqual(temp_uhs.send_multitouch.await_count, 5)
        last_contacts = temp_uhs.send_multitouch.await_args_list[-1].args[0]
        self.assertTrue(all(not c.touching for c in last_contacts))

    def test_mid_gesture_error_still_releases_contacts(self):
        calls = []

        async def flaky_send_multitouch(contacts, service_id=257):
            calls.append(list(contacts))
            if len(calls) == 2:
                raise RuntimeError("usb glitch")

        uhs = SimpleNamespace(send_multitouch=AsyncMock(side_effect=flaky_send_multitouch))
        server = _make_server(uhs=uhs)

        async def run():
            with patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()):
                return await adapter_hid.send_pinch_gesture(server, 0.5, 0.5, 2.0, steps=4)

        result = asyncio.run(run())
        self.assertEqual(result["status"], "error")
        # Call 1: down, Call 2: fails mid-move, Call 3: finally release
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c.touching for c in calls[0]))
        self.assertTrue(all(not c.touching for c in calls[2]))


class HttpPinchEndpointTests(unittest.TestCase):
    def test_pinch_route_registered(self):
        self.assertIn((b"POST", b"/pinch"), MIRROS_ROUTES)

    def test_post_pinch_200(self):
        uhs = SimpleNamespace(send_multitouch=AsyncMock())
        server = _make_server(uhs=uhs)
        original = AsyncMock()
        payload = json.dumps({"x": 0.5, "y": 0.5, "scale": 1.8, "steps": 4}).encode()

        async def run():
            writer = _FakeWriter()
            reader = _make_reader(_make_post_request("/pinch", payload))
            with patch("mirros.adapter_hid.asyncio.sleep", new=AsyncMock()):
                await orientation_connection(server, reader, writer, original)
            return _parse_http_response(bytes(writer.buffer))

        status, _, body = asyncio.run(run())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok", "x": 0.5, "y": 0.5, "scale": 1.8})
        original.assert_not_awaited()

    def test_post_pinch_400_on_invalid_json_or_params(self):
        server = _make_server()
        original = AsyncMock()
        bad_payloads = [
            b"{bad json",
            b"[1, 2, 3]",
            json.dumps({"x": 0.5, "y": 0.5}).encode(),
            json.dumps({"x": True, "y": 0.5, "scale": 1.5}).encode(),
            json.dumps({"x": 0.5, "y": 0.5, "scale": -2.0}).encode(),
            json.dumps({"x": 1.5, "y": 0.5, "scale": 1.5}).encode(),
            json.dumps({"x": 0.5, "y": 0.5, "scale": 1.5, "steps": None}).encode(),
        ]

        async def run_one(payload):
            writer = _FakeWriter()
            reader = _make_reader(_make_post_request("/pinch", payload))
            await orientation_connection(server, reader, writer, original)
            return _parse_http_response(bytes(writer.buffer))

        for payload in bad_payloads:
            with self.subTest(payload=payload):
                status, _, body = asyncio.run(run_one(payload))
                self.assertEqual(status, 400)
                self.assertEqual(json.loads(body)["status"], "error")

    def test_post_pinch_503_on_hid_error(self):
        uhs = SimpleNamespace(send_multitouch=AsyncMock(side_effect=RuntimeError("hid down")))
        server = _make_server(uhs=uhs)
        original = AsyncMock()
        payload = json.dumps({"x": 0.5, "y": 0.5, "scale": 1.5}).encode()

        async def run():
            writer = _FakeWriter()
            reader = _make_reader(_make_post_request("/pinch", payload))
            await orientation_connection(server, reader, writer, original)
            return _parse_http_response(bytes(writer.buffer))

        status, _, body = asyncio.run(run())
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body)["status"], "error")


if __name__ == "__main__":
    unittest.main()
