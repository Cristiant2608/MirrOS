import asyncio
import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mirros.display_probe import compare_displays, inventory, run_probe


class DisplayProbeTests(unittest.TestCase):
    def setUp(self):
        self.usb = self.enter_patch("pymobiledevice3.usbmux.select_devices_by_connection_type")
        self.usb.return_value = [SimpleNamespace(serial="private", matches_udid=lambda s: s == "private")]
        self.tunnel = self.enter_patch("pymobiledevice3.remote.userspace_tunnel.UserspaceRsdTunnel")
        info = self.enter_patch("pymobiledevice3.remote.core_device.device_info.DeviceInfoService")
        media = self.enter_patch("pymobiledevice3.remote.core_device.display_service.DisplayService")
        self.capabilities = AsyncMock(return_value={})
        media.return_value.__aenter__.return_value = SimpleNamespace(get_media_support_info=self.capabilities)
        self.query = AsyncMock()
        info.return_value.__aenter__.return_value = SimpleNamespace(get_display_info=self.query)
        self.enter_patch("mirros.display_probe.asyncio.sleep")

    def enter_patch(self, name):
        target = patch(name)
        self.addCleanup(target.stop)
        return target.start()

    def collect(self, samples=1, udid=None, expected=0):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(run_probe(samples, udid), expected)
        self.assertNotIn("private", output.getvalue())
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_usb_only_without_pairing_and_filtered_metadata(self):
        self.query.return_value = {"displays": [{
            "displayId": 3, "type": {"wireless": {"name": "private"}},
            "nativeSize": [1184.0, 2560.0], "pointScale": 1.0, "backlightState": "off",
            "uniqueId": "private", "currentOrientation": "private", "external": True,
        }]}
        initial, complete = self.collect()
        self.usb.assert_awaited_once_with("USB")
        self.tunnel.assert_called_once_with(serial="private", autopair=False, remotepairing_fallback=False)
        self.assertEqual(initial["displays"], [{
            "displayId": 3, "type": "wireless", "width": 1184, "height": 2560,
            "pointScale": 1, "backlightState": "off", "external": True,
        }])
        self.assertEqual(complete["changes"], 0)

    def test_changes_include_removal_and_ignore_reordering(self):
        a = {"displayId": 1, "active": True}
        b = {"displayId": 2, "active": False}
        states = [[a], [a, b], [b, a], [a, dict(b, active=True)], []]
        self.query.side_effect = [{"displays": rows} for rows in states]
        *events, complete = self.collect(5)
        self.assertEqual([event["sample"] for event in events], [1, 2, 4, 5])
        self.assertEqual(events[-1]["displays"], [])
        self.assertEqual(complete, {"event": "complete", "samples": 5, "changes": 3})

    def test_changes_compare_with_initial_even_after_a_disappearance(self):
        off = {"displayId": 3, "external": True, "backlightState": "off", "nativeSize": [0, 0]}
        on = dict(off, backlightState="activeOn", nativeSize=[1184, 2560])
        added = {"displayId": 8, "type": {"wireless": {}}, "active": True}
        states = [[off], [], [on, added], [on, added, {"displayId": 1, "primary": True}], [off]]
        self.query.side_effect = [{"displays": rows} for rows in states]
        initial, removed, active, later, restored, complete = self.collect(5)
        self.assertNotIn("sinceInitial", initial)
        empty = {"newExternal": [], "reactivated": [], "geometryChanged": []}
        self.assertEqual(removed["sinceInitial"], empty)
        self.assertEqual(active["sinceInitial"], {
            "newExternal": [8], "reactivated": [3], "geometryChanged": [3],
        })
        self.assertEqual(later["sinceInitial"], active["sinceInitial"])
        self.assertEqual(restored["sinceInitial"], empty)
        self.assertEqual(complete["changes"], 4)

    def test_missing_fields_and_ambiguous_ids_do_not_suggest_transitions(self):
        old = [{"displayId": 1}, {"displayId": 2, "active": False},
               {"displayId": 3, "width": 0}, {"displayId": 3, "width": 1}]
        new = [{"displayId": 1, "backlightState": "on", "width": 10},
               {"displayId": 2, "active": True}, {"displayId": 3, "width": 2, "external": True},
               {"displayId": 4, "external": True}, {"displayId": 4}, {"displayId": "private", "external": True}]
        self.assertEqual(compare_displays(old, new), {
            "newExternal": [], "reactivated": [2], "geometryChanged": [],
        })

    def test_geometry_includes_scale_and_orientation(self):
        old = [{"displayId": 4, "currentOrientation": "rot0"}, {"displayId": 2, "pointScale": 1}]
        new = [{"displayId": 4, "currentOrientation": "rot90"}, {"displayId": 2, "pointScale": 3}]
        self.assertEqual(compare_displays(old, new)["geometryChanged"], [2, 4])

    def test_zero_resolution_is_distinct_from_missing_dimensions(self):
        rows = inventory({"displays": [{"displayId": 2, "nativeSize": [0.0, 0.0]}, {"displayId": 3}]})
        self.assertEqual(rows, [{"displayId": 2, "width": 0, "height": 0}, {"displayId": 3}])

    def test_invalid_inventory_is_not_empty(self):
        self.assertEqual(inventory({"displays": []}), [])
        for value in (None, {}, {"displays": [None]}):
            self.query.return_value = value
            self.assertEqual(self.collect(expected=1)[0]["reason"], "invalid_inventory")

    def test_multiple_devices_require_matching_udid(self):
        self.usb.return_value.append(SimpleNamespace(serial="other", matches_udid=lambda s: s == "other"))
        for target in (None, "unknown"):
            self.assertEqual(self.collect(udid=target, expected=1)[0]["reason"], "expected_one_usb_device")
        self.tunnel.assert_not_called()
        self.query.return_value = {"displays": []}
        self.collect(udid="other")
        self.assertEqual(self.tunnel.call_args.kwargs["serial"], "other")

    def test_failure_does_not_print_exception_or_claim_success(self):
        for exc, reason in [(RuntimeError("private"), "coredevice_unavailable"),
                            (asyncio.TimeoutError("private"), "timeout")]:
            self.query.side_effect = [{"displays": []}, exc]
            initial, error = self.collect(2, expected=1)
            self.assertEqual(initial["event"], "initial")
            self.assertEqual(error, {"event": "error", "reason": reason})
            self.tunnel.return_value.__aexit__.assert_awaited()

    def test_bound_checked_before_discovery(self):
        for count in (0, 121):
            self.assertEqual(self.collect(count, expected=2)[0]["reason"], "invalid_samples")
        self.usb.assert_not_called()

    def test_only_known_features_once(self):
        self.capabilities.return_value = {
            "supportedFeatures": 972,
            "supportedFeaturesDescription": (
                "Virtual external video output stream, private, Video output stream by display ID, "
                "Screenshot capture (Raw Value: 972)"
            ),
            "serial": "private",
        }
        self.query.return_value = {"displays": []}
        initial, complete = self.collect(2)
        self.assertEqual(initial["mediaFeatures"], ["virtual_external_video", "video_by_display_id", "screenshot"])
        self.capabilities.assert_awaited_once()
        self.assertNotIn("mediaFeatures", complete)

    def test_media_failure_is_optional(self):
        self.capabilities.side_effect = asyncio.TimeoutError("private")
        self.query.return_value = {"displays": []}
        initial, complete = self.collect()
        self.assertIsNone(initial["mediaFeatures"])
        self.assertEqual(complete["event"], "complete")
