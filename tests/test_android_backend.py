"""Exercise Android session shutdown without loading Android's import shims."""
import asyncio
import importlib.util
import json
from pathlib import Path
import threading
import types
import unittest
from unittest.mock import Mock, patch


def load_backend():
    path = Path(__file__).resolve().parents[1] / "android/app/src/main/python/mirros_android_backend.py"
    spec = importlib.util.spec_from_file_location("android_backend_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AndroidSessionTests(unittest.TestCase):
    def test_stop_before_event_loop_starts_prevents_imports_and_connection(self):
        backend = load_backend()
        backend._session_cancel.set()
        asyncio.run(backend._run_mirror_session("test-device", 8765))
        self.assertIsNone(backend._session_loop)
        self.assertIsNone(backend._session_task)

    def test_stop_cancels_a_session_blocked_during_inspection(self):
        backend = load_backend()
        inspecting = threading.Event()

        async def inspect(*args, **kwargs):
            inspecting.set()
            await asyncio.Event().wait()

        modules = {}
        for name, attrs in {
            "mirros.adapter": {"configure_viewer": Mock()},
            "mirros.device": {"inspect_device": inspect},
            "pymobiledevice3.remote.core_device.screen_stream": {"ScreenStreamServer": Mock()},
            "pymobiledevice3.remote.userspace_tunnel": {"UserspaceRsdTunnel": Mock()},
        }.items():
            module = types.ModuleType(name)
            module.__dict__.update(attrs)
            modules[name] = module
        with patch.dict("sys.modules", modules):
            self.assertTrue(json.loads(backend.start_session_json("test-device"))["ok"])
            try:
                self.assertTrue(inspecting.wait(2))
                self.assertTrue(json.loads(backend.stop_session_json())["ok"])
                self.assertIsNone(backend._session_thread)
                self.assertIsNone(backend._session_loop)
                self.assertEqual(json.loads(backend.get_state_json())["phase"], "idle")
            finally:
                backend.stop_session_json()

    def test_start_refuses_to_overlap_a_session_still_shutting_down(self):
        backend = load_backend()
        previous = Mock()
        previous.is_alive.return_value = True
        backend._session_thread = previous
        self.assertFalse(json.loads(backend.start_session_json("test-device"))["ok"])
        self.assertIs(backend._session_thread, previous)
        previous.join.assert_called_once()
