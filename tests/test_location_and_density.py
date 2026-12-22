"""Unit tests for Wave 4 GPS location simulation and iOS dynamic text-size endpoints."""

import asyncio
import json
import math
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros import adapter_device, location
from mirros.adapter_http import orientation_connection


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


def _make_server(rsd=None):
    return SimpleNamespace(
        _refuse_request=lambda headers: None,
        _mirros_token_gate=None,
        _mirros_media_paused=False,
        _rsd=SimpleNamespace() if rsd is None else rsd,
    )


class ValidateCoordinatesTests(unittest.TestCase):
    def test_valid_coordinates_and_boundaries(self):
        self.assertEqual(location.validate_coordinates(37.7749, -122.4194), (37.7749, -122.4194))
        self.assertEqual(location.validate_coordinates(0, 0), (0.0, 0.0))
        self.assertEqual(location.validate_coordinates(-90.0, -180.0), (-90.0, -180.0))
        self.assertEqual(location.validate_coordinates(90.0, 180.0), (90.0, 180.0))

    def test_rejects_booleans(self):
        with self.assertRaises(ValueError):
            location.validate_coordinates(True, 0.0)
        with self.assertRaises(ValueError):
            location.validate_coordinates(0.0, False)

    def test_rejects_nan_and_inf(self):
        for bad in (float("nan"), float("inf"), float("-inf"), math.nan, math.inf):
            with self.assertRaises(ValueError):
                location.validate_coordinates(bad, 0.0)
            with self.assertRaises(ValueError):
                location.validate_coordinates(0.0, bad)

    def test_rejects_out_of_range_and_non_numeric(self):
        for lat, lon in (
            (-90.0001, 0.0),
            (90.0001, 0.0),
            (0.0, -180.0001),
            (0.0, 180.0001),
            (None, 0.0),
            (0.0, None),
            ("abc", 0.0),
            (0.0, {}),
        ):
            with self.assertRaises(ValueError):
                location.validate_coordinates(lat, lon)


class LocationSimulationServiceTests(unittest.TestCase):
    def test_set_get_and_clear_simulated_location(self):
        events = []

        class _FakeDvtProvider:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                events.append(("dvt_enter", self.rsd))
                return self

            async def __aexit__(self, *args):
                events.append(("dvt_exit", self.rsd))
                return False

        class _FakeLocationSimulation:
            def __init__(self, dvt):
                self.dvt = dvt

            async def __aenter__(self):
                events.append(("sim_enter",))
                return self

            async def __aexit__(self, *args):
                events.append(("sim_exit",))
                return False

            async def set(self, lat, lon):
                events.append(("set", lat, lon))

            async def clear(self):
                events.append(("clear",))

        server = _make_server()
        self.assertEqual(
            location.get_simulated_location(server),
            {"active": False, "latitude": None, "longitude": None},
        )

        async def run():
            with patch("pymobiledevice3.services.dvt.instruments.dvt_provider.DvtProvider", _FakeDvtProvider), \
                 patch("pymobiledevice3.services.dvt.instruments.location_simulation.LocationSimulation", _FakeLocationSimulation):
                res1 = await location.set_simulated_location(server, 35.6762, 139.6503)
                self.assertEqual(
                    res1,
                    {"status": "ok", "latitude": 35.6762, "longitude": 139.6503, "active": True},
                )
                state = location.get_simulated_location(server)
                self.assertEqual(state, {"active": True, "latitude": 35.6762, "longitude": 139.6503})
                # Mutating returned copy must not affect stored state
                state["active"] = False
                self.assertTrue(location.get_simulated_location(server)["active"])

                # Updating location reuses open DVT channel
                res2 = await location.set_simulated_location(server, 48.8566, 2.3522)
                self.assertEqual(
                    res2,
                    {"status": "ok", "latitude": 48.8566, "longitude": 2.3522, "active": True},
                )

                cleared = await location.clear_simulated_location(server)
                self.assertEqual(cleared, {"status": "ok", "active": False})
                self.assertEqual(
                    location.get_simulated_location(server),
                    {"active": False, "latitude": None, "longitude": None},
                )

        asyncio.run(run())
        self.assertEqual(
            events,
            [
                ("dvt_enter", server._rsd),
                ("sim_enter",),
                ("set", 35.6762, 139.6503),
                ("set", 48.8566, 2.3522),
                ("clear",),
                ("sim_exit",),
                ("dvt_exit", server._rsd),
            ],
        )

    def test_clear_without_active_channel_opens_temporary_session(self):
        cleared = []

        class _FakeDvtProvider:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        class _FakeLocationSimulation:
            def __init__(self, dvt):
                self.dvt = dvt

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def clear(self):
                cleared.append(True)

        server = _make_server()

        async def run():
            with patch("pymobiledevice3.services.dvt.instruments.dvt_provider.DvtProvider", _FakeDvtProvider), \
                 patch("pymobiledevice3.services.dvt.instruments.location_simulation.LocationSimulation", _FakeLocationSimulation):
                res = await location.clear_simulated_location(server)
                self.assertEqual(res, {"status": "ok", "active": False})

        asyncio.run(run())
        self.assertEqual(cleared, [True])


class DeviceTextSizeServiceTests(unittest.TestCase):
    def test_get_and_set_device_text_size(self):
        calls = []

        class _FakeConfigService:
            def __init__(self, rsd):
                self.rsd = rsd

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def get_device_text_size(self):
                calls.append(("get",))
                return "medium"

            async def set_device_text_size(self, size):
                calls.append(("set", size))

        server = _make_server()

        async def run():
            with patch(
                "pymobiledevice3.remote.core_device.configuration_service.ConfigurationService",
                _FakeConfigService,
            ):
                got = await adapter_device.get_device_text_size(server)
                self.assertEqual(got["size"], "medium")
                self.assertEqual(got["options"], list(adapter_device.VALID_TEXT_SIZES))

                ok = await adapter_device.set_device_text_size(server, "small")
                self.assertEqual(ok, {"status": "ok", "size": "small"})

                bad = await adapter_device.set_device_text_size(server, "huge")
                self.assertEqual(bad["status"], "error")

        asyncio.run(run())
        self.assertEqual(calls, [("get",), ("set", "small")])

    def test_set_device_text_size_handles_service_error(self):
        class _FailingConfigService:
            def __init__(self, rsd):
                pass

            async def __aenter__(self):
                raise RuntimeError("boom")

            async def __aexit__(self, *args):
                return False

        server = _make_server()

        async def run():
            with patch(
                "pymobiledevice3.remote.core_device.configuration_service.ConfigurationService",
                _FailingConfigService,
            ), patch("mirros.diagnostics.record_diagnostic_error") as mock_diag:
                res = await adapter_device.set_device_text_size(server, "large")
                self.assertEqual(res["status"], "error")
                mock_diag.assert_called_once_with("text_size_failed")

        asyncio.run(run())


class HttpLocationAndTextSizeTests(unittest.TestCase):
    def test_location_http_routes(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            # GET /location initial state
            writer = _FakeWriter()
            await orientation_connection(
                server,
                _make_reader(b"GET /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"),
                writer,
                original,
            )
            code, _, body = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body), {"active": False, "latitude": None, "longitude": None})

            # POST /location invalid JSON / coordinates -> 400
            for raw_body in (
                b"not-json",
                json.dumps({"latitude": 95.0, "longitude": 0.0}).encode(),
                json.dumps({"latitude": True, "longitude": 10.0}).encode(),
                json.dumps({"latitude": 10.0}).encode(),
            ):
                writer = _FakeWriter()
                req = (
                    b"POST /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    + f"Content-Length: {len(raw_body)}\r\n\r\n".encode()
                    + raw_body
                )
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 400)
                self.assertEqual(json.loads(body)["status"], "error")

            # POST /location valid -> 200
            valid_body = json.dumps({"latitude": 40.7128, "longitude": -74.006}).encode()
            with patch(
                "mirros.location.set_simulated_location",
                new=AsyncMock(return_value={"status": "ok", "latitude": 40.7128, "longitude": -74.006, "active": True}),
            ) as mock_set:
                writer = _FakeWriter()
                req = (
                    b"POST /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    + f"Content-Length: {len(valid_body)}\r\n\r\n".encode()
                    + valid_body
                )
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(
                    json.loads(body),
                    {"status": "ok", "latitude": 40.7128, "longitude": -74.006, "active": True},
                )
                mock_set.assert_awaited_once_with(server, 40.7128, -74.006)

            # POST /location device error -> 503
            with patch(
                "mirros.location.set_simulated_location",
                new=AsyncMock(side_effect=RuntimeError("dvt failed")),
            ), patch("mirros.diagnostics.record_diagnostic_error"):
                writer = _FakeWriter()
                req = (
                    b"POST /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    + f"Content-Length: {len(valid_body)}\r\n\r\n".encode()
                    + valid_body
                )
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)["status"], "error")

            # DELETE /location without body -> 200
            with patch(
                "mirros.location.clear_simulated_location",
                new=AsyncMock(return_value={"status": "ok", "active": False}),
            ) as mock_clear:
                writer = _FakeWriter()
                req = b"DELETE /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body), {"status": "ok", "active": False})
                mock_clear.assert_awaited_once_with(server)

            # DELETE /location device error -> 503
            with patch(
                "mirros.location.clear_simulated_location",
                new=AsyncMock(side_effect=RuntimeError("dvt failed")),
            ), patch("mirros.diagnostics.record_diagnostic_error"):
                writer = _FakeWriter()
                req = b"DELETE /location HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)["status"], "error")

        asyncio.run(run())

    def test_text_size_http_routes(self):
        server = _make_server()
        original = AsyncMock()

        async def run():
            # GET /text-size -> 200
            with patch(
                "mirros.adapter_device.get_device_text_size",
                new=AsyncMock(return_value={"size": "large", "options": list(adapter_device.VALID_TEXT_SIZES)}),
            ):
                writer = _FakeWriter()
                await orientation_connection(
                    server,
                    _make_reader(b"GET /text-size HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"),
                    writer,
                    original,
                )
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body)["size"], "large")

            # GET /text-size failure -> 503
            with patch(
                "mirros.adapter_device.get_device_text_size",
                new=AsyncMock(side_effect=RuntimeError("cfg failed")),
            ), patch("mirros.diagnostics.record_diagnostic_error"):
                writer = _FakeWriter()
                await orientation_connection(
                    server,
                    _make_reader(b"GET /text-size HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"),
                    writer,
                    original,
                )
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)["status"], "error")

            # POST /text-size invalid -> 400
            bad_body = json.dumps({"size": "giant"}).encode()
            writer = _FakeWriter()
            req = (
                b"POST /text-size HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                + f"Content-Length: {len(bad_body)}\r\n\r\n".encode()
                + bad_body
            )
            await orientation_connection(server, _make_reader(req), writer, original)
            code, _, body = _parse_http_response(bytes(writer.buffer))
            self.assertEqual(code, 400)
            self.assertEqual(json.loads(body)["status"], "error")

            # POST /text-size valid -> 200
            ok_body = json.dumps({"size": "extraSmall"}).encode()
            with patch(
                "mirros.adapter_device.set_device_text_size",
                new=AsyncMock(return_value={"status": "ok", "size": "extraSmall"}),
            ) as mock_set:
                writer = _FakeWriter()
                req = (
                    b"POST /text-size HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    + f"Content-Length: {len(ok_body)}\r\n\r\n".encode()
                    + ok_body
                )
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(body), {"status": "ok", "size": "extraSmall"})
                mock_set.assert_awaited_once_with(server, "extraSmall")

            # POST /text-size error -> 503
            with patch(
                "mirros.adapter_device.set_device_text_size",
                new=AsyncMock(return_value={"status": "error", "message": "failed"}),
            ):
                writer = _FakeWriter()
                req = (
                    b"POST /text-size HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n"
                    + f"Content-Length: {len(ok_body)}\r\n\r\n".encode()
                    + ok_body
                )
                await orientation_connection(server, _make_reader(req), writer, original)
                code, _, body = _parse_http_response(bytes(writer.buffer))
                self.assertEqual(code, 503)
                self.assertEqual(json.loads(body)["status"], "error")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
