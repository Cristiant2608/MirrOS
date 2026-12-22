"""Unit tests for Wave 5C Option A: QuickTime USB H.264 / GStreamer module."""

import asyncio
import subprocess
import unittest
from types import SimpleNamespace

from mirros.quicktime_usb import (
    ALLOWED_RAW_FORMATS,
    PREFERRED_H264_DECODERS,
    QuickTimeUsbSession,
    build_gstreamer_h264_pipeline,
    detect_gstreamer_h264_support,
)


class _FakeStdin:
    def __init__(self) -> None:
        self.closed = False
        self.written = bytearray()
        self.drained = 0

    def write(self, data: bytes) -> None:
        self.written.extend(data)

    async def drain(self) -> None:
        self.drained += 1

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        pass


class _FakeProcess:
    """Controllable fake asyncio.subprocess.Process for lifecycle tests."""

    def __init__(self, pid: int = 4242, *, hang_on_terminate: bool = False) -> None:
        self.pid = pid
        self.returncode: int | None = None
        self.stdin = _FakeStdin()
        self.stdout = asyncio.StreamReader()
        self.stderr = asyncio.StreamReader()
        self.terminate_calls = 0
        self.kill_calls = 0
        self._hang_on_terminate = hang_on_terminate
        self._done = asyncio.Event()

    def terminate(self) -> None:
        self.terminate_calls += 1
        if not self._hang_on_terminate:
            self.returncode = -15
            self._done.set()

    def kill(self) -> None:
        self.kill_calls += 1
        self.returncode = -9
        self._done.set()

    async def wait(self) -> int:
        await self._done.wait()
        assert self.returncode is not None
        return self.returncode


def _make_which(mapping: dict[str, str | None]):
    def _which(name: str) -> str | None:
        return mapping.get(name)

    return _which


def _make_run(available_elements: set[str], *, calls: list | None = None, timeout_elements: set[str] | None = None):
    timeout_elements = timeout_elements or set()

    def _run(argv, **kwargs):
        if calls is not None:
            calls.append((argv, kwargs))
        element = argv[1]
        if element in timeout_elements:
            raise subprocess.TimeoutExpired(cmd=argv, timeout=kwargs.get('timeout', 2.0))
        rc = 0 if element in available_elements else 1
        return SimpleNamespace(returncode=rc)

    return _run


class DetectGStreamerH264SupportTests(unittest.TestCase):
    def test_vaapi_priority_over_nvdec_and_software(self):
        calls = []
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'vah264dec', 'nvh264dec', 'avdec_h264', 'appsink'}, calls=calls),
        )

        self.assertTrue(result['available'])
        self.assertEqual(result['gstLaunch'], '/usr/bin/gst-launch-1.0')
        self.assertEqual(result['decoder'], 'vah264dec')
        self.assertEqual(result['decoders'], ['vah264dec', 'nvh264dec', 'avdec_h264'])
        self.assertTrue(result['appsink'])
        self.assertIsNone(result['reason'])

        # Verify bounded 2s timeout and shell=False on every probe call.
        self.assertEqual(len(calls), len(PREFERRED_H264_DECODERS) + 1)
        for argv, kwargs in calls:
            self.assertEqual(argv[0], '/usr/bin/gst-inspect-1.0')
            self.assertFalse(kwargs['shell'])
            self.assertEqual(kwargs['timeout'], 2.0)

    def test_nvdec_selected_when_vaapi_unavailable(self):
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'nvh264dec', 'avdec_h264', 'appsink'}),
        )

        self.assertTrue(result['available'])
        self.assertEqual(result['decoder'], 'nvh264dec')
        self.assertEqual(result['decoders'], ['nvh264dec', 'avdec_h264'])
        self.assertTrue(result['appsink'])

    def test_software_fallback_when_no_hw_decoder(self):
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'avdec_h264'}),
        )

        self.assertTrue(result['available'])
        self.assertEqual(result['decoder'], 'avdec_h264')
        self.assertEqual(result['decoders'], ['avdec_h264'])
        self.assertFalse(result['appsink'])
        self.assertIsNone(result['reason'])

    def test_missing_gst_launch(self):
        calls = []
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': None,
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'vah264dec'}, calls=calls),
        )

        self.assertFalse(result['available'])
        self.assertIsNone(result['gstLaunch'])
        self.assertIsNone(result['decoder'])
        self.assertEqual(result['decoders'], [])
        self.assertFalse(result['appsink'])
        self.assertIn('gst-launch-1.0', result['reason'])
        self.assertEqual(calls, [])

    def test_missing_gst_inspect(self):
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': None,
            }),
            run_fn=_make_run({'vah264dec'}),
        )

        self.assertFalse(result['available'])
        self.assertEqual(result['gstLaunch'], '/usr/bin/gst-launch-1.0')
        self.assertIsNone(result['decoder'])
        self.assertEqual(result['decoders'], [])
        self.assertFalse(result['appsink'])
        self.assertIn('gst-inspect-1.0', result['reason'])

    def test_no_decoders_available_and_timeout_handled(self):
        result = detect_gstreamer_h264_support(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'appsink'}, timeout_elements={'vah264dec'}),
        )

        self.assertFalse(result['available'])
        self.assertIsNone(result['decoder'])
        self.assertEqual(result['decoders'], [])
        self.assertTrue(result['appsink'])
        self.assertIsNotNone(result['reason'])


class BuildGStreamerH264PipelineTests(unittest.TestCase):
    def test_default_pipeline_structure(self):
        argv = build_gstreamer_h264_pipeline('vah264dec')
        self.assertEqual(
            argv,
            [
                'gst-launch-1.0',
                '-q',
                'fdsrc',
                'fd=0',
                '!',
                'h264parse',
                '!',
                'vah264dec',
                '!',
                'videoconvert',
                '!',
                'video/x-raw,format=I420',
                '!',
                'fdsink',
                'fd=1',
            ],
        )

    def test_pipeline_with_dimensions_and_formats(self):
        for fmt in ALLOWED_RAW_FORMATS:
            argv = build_gstreamer_h264_pipeline(
                'avdec_h264',
                width=1170,
                height=2532,
                format_=fmt,
            )
            self.assertIn(f'video/x-raw,format={fmt},width=1170,height=2532', argv)
            self.assertEqual(argv[0], 'gst-launch-1.0')

    def test_rejects_unlisted_or_injection_decoder(self):
        for bad_decoder in ('vah264dec; rm -rf /', 'x264enc', '', 'avdec_h264 && id'):
            with self.assertRaises(ValueError):
                build_gstreamer_h264_pipeline(bad_decoder)

    def test_rejects_invalid_format(self):
        for bad_fmt in ('NV12', 'RGBA', 'I420;id', ''):
            with self.assertRaises(ValueError):
                build_gstreamer_h264_pipeline('avdec_h264', format_=bad_fmt)

    def test_rejects_invalid_dimensions(self):
        for bad_val in (0, -100, True, False, '1080'):
            with self.assertRaises(ValueError):
                build_gstreamer_h264_pipeline('avdec_h264', width=bad_val)  # type: ignore[arg-type]
            with self.assertRaises(ValueError):
                build_gstreamer_h264_pipeline('avdec_h264', height=bad_val)  # type: ignore[arg-type]


class QuickTimeUsbSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_status_and_idempotent_stop(self):
        spawned_calls = []
        fake_proc = _FakeProcess(pid=7777)

        async def fake_spawn(*argv, **kwargs):
            spawned_calls.append((argv, kwargs))
            return fake_proc

        session = QuickTimeUsbSession(
            width=1280,
            height=720,
            format_='BGRA',
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'vah264dec', 'avdec_h264', 'appsink'}),
            spawn_fn=fake_spawn,
        )

        # Initial status before start
        initial = session.status()
        self.assertFalse(initial['running'])
        self.assertIsNone(initial['pid'])
        self.assertIsNone(initial['decoder'])

        # Stop before start is a safe no-op
        pre_stop = await session.stop()
        self.assertFalse(pre_stop['running'])

        # Start launches pipeline with top-priority decoder
        started = await session.start()
        self.assertTrue(started['running'])
        self.assertEqual(started['pid'], 7777)
        self.assertEqual(started['decoder'], 'vah264dec')
        self.assertEqual(started['format'], 'BGRA')
        self.assertIsNone(started['error'])
        self.assertEqual(len(spawned_calls), 1)
        argv, kwargs = spawned_calls[0]
        self.assertEqual(argv[0], '/usr/bin/gst-launch-1.0')
        self.assertIn('vah264dec', argv)
        self.assertIn('video/x-raw,format=BGRA,width=1280,height=720', argv)
        self.assertEqual(kwargs['stdin'], asyncio.subprocess.PIPE)
        self.assertEqual(kwargs['stdout'], asyncio.subprocess.PIPE)
        self.assertEqual(kwargs['stderr'], asyncio.subprocess.PIPE)

        # Second start while running is idempotent (no duplicate spawn)
        started_again = await session.start()
        self.assertTrue(started_again['running'])
        self.assertEqual(len(spawned_calls), 1)

        # Stop sends SIGTERM cleanly
        stopped = await session.stop()
        self.assertFalse(stopped['running'])
        self.assertIsNone(stopped['pid'])
        self.assertEqual(fake_proc.terminate_calls, 1)
        self.assertEqual(fake_proc.kill_calls, 0)
        self.assertTrue(fake_proc.stdin.closed)

        # Second stop is idempotent
        stopped_again = await session.stop()
        self.assertFalse(stopped_again['running'])
        self.assertEqual(fake_proc.terminate_calls, 1)

    async def test_stop_escalates_to_kill_on_timeout(self):
        fake_proc = _FakeProcess(pid=8888, hang_on_terminate=True)

        async def fake_spawn(*argv, **kwargs):
            return fake_proc

        session = QuickTimeUsbSession(
            stop_timeout=0.05,
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'avdec_h264'}),
            spawn_fn=fake_spawn,
        )

        await session.start()
        self.assertTrue(session.is_running)

        await session.stop()
        self.assertFalse(session.is_running)
        self.assertEqual(fake_proc.terminate_calls, 1)
        self.assertEqual(fake_proc.kill_calls, 1)

    async def test_pipe_io_write_read_and_finish_input(self):
        fake_proc = _FakeProcess(pid=9999)

        async def fake_spawn(*argv, **kwargs):
            return fake_proc

        session = QuickTimeUsbSession(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'avdec_h264'}),
            spawn_fn=fake_spawn,
        )

        with self.assertRaises(RuntimeError):
            await session.write_h264(b'\x00\x00\x00\x01')
        with self.assertRaises(RuntimeError):
            await session.read_frame_bytes(16)

        await session.start()
        self.assertIs(session.stdin, fake_proc.stdin)
        self.assertIs(session.stdout, fake_proc.stdout)
        self.assertIs(session.stderr, fake_proc.stderr)

        await session.write_h264(b'\x00\x00\x00\x01\x67')
        self.assertEqual(bytes(fake_proc.stdin.written), b'\x00\x00\x00\x01\x67')
        self.assertEqual(fake_proc.stdin.drained, 1)

        fake_proc.stdout.feed_data(b'FRAMEBYTES123456')
        chunk = await session.read_frame_bytes(10)
        self.assertEqual(chunk, b'FRAMEBYTES')

        with self.assertRaises(ValueError):
            await session.read_frame_bytes(0)

        await session.finish_input()
        self.assertTrue(fake_proc.stdin.closed)

        await session.stop()

    async def test_start_when_gstreamer_unavailable(self):
        spawned = False

        async def fake_spawn(*argv, **kwargs):
            nonlocal spawned
            spawned = True
            return _FakeProcess()

        session = QuickTimeUsbSession(
            which_fn=_make_which({'gst-launch-1.0': None, 'gst-inspect-1.0': None}),
            run_fn=_make_run(set()),
            spawn_fn=fake_spawn,
        )

        status = await session.start()
        self.assertFalse(status['running'])
        self.assertFalse(spawned)
        self.assertIn('gst-launch-1.0', status['error'])

    async def test_async_context_manager(self):
        fake_proc = _FakeProcess(pid=9999)

        async def fake_spawn(*argv, **kwargs):
            return fake_proc

        session = QuickTimeUsbSession(
            which_fn=_make_which({
                'gst-launch-1.0': '/usr/bin/gst-launch-1.0',
                'gst-inspect-1.0': '/usr/bin/gst-inspect-1.0',
            }),
            run_fn=_make_run({'nvh264dec'}),
            spawn_fn=fake_spawn,
        )

        async with session:
            self.assertTrue(session.is_running)
            self.assertEqual(session.status()['decoder'], 'nvh264dec')

        self.assertFalse(session.is_running)
        self.assertEqual(fake_proc.terminate_calls, 1)


if __name__ == '__main__':
    unittest.main()
