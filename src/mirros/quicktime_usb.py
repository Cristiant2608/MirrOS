"""QuickTime USB H.264 / GStreamer capture pipeline and subprocess session.

100% MIT-licensed, standard-library-only module with zero GPL dependencies.
Provides capability detection for GStreamer H.264 hardware/software decoders,
safe shell-free pipeline argv construction, and an async lifecycle wrapper for
managing an external GStreamer H.264 decoder subprocess.
"""

from __future__ import annotations

import asyncio
import contextlib
import shutil
import subprocess
import time
from typing import Any, Callable

PREFERRED_H264_DECODERS: tuple[str, ...] = (
    'vah264dec',
    'nvh264dec',
    'd3d11h264dec',
    'avdec_h264',
)

ALLOWED_RAW_FORMATS: tuple[str, ...] = (
    'I420',
    'BGRA',
    'RGB',
)

_GST_INSPECT_TIMEOUT_SECONDS = 2.0


def _probe_gst_element(
    gst_inspect: str,
    element: str,
    run_fn: Callable[..., Any],
) -> bool:
    """Return True iff gst-inspect-1.0 reports the requested element as available."""
    try:
        result = run_fn(
            [gst_inspect, element],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=_GST_INSPECT_TIMEOUT_SECONDS,
            shell=False,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    return getattr(result, 'returncode', 1) == 0


def detect_gstreamer_h264_support(
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Detect local GStreamer CLI tools and available H.264 decoders.

    Probes ``gst-launch-1.0`` and ``gst-inspect-1.0``, then checks each decoder
    in :data:`PREFERRED_H264_DECODERS` (in hardware-first priority order) plus
    ``appsink`` using a bounded 2-second timeout and ``shell=False``.
    """
    gst_launch = which_fn('gst-launch-1.0')
    if not gst_launch:
        return {
            'available': False,
            'gstLaunch': None,
            'decoder': None,
            'decoders': [],
            'appsink': False,
            'reason': 'gst-launch-1.0 not found',
        }

    gst_inspect = which_fn('gst-inspect-1.0')
    if not gst_inspect:
        return {
            'available': False,
            'gstLaunch': gst_launch,
            'decoder': None,
            'decoders': [],
            'appsink': False,
            'reason': 'gst-inspect-1.0 not found',
        }

    decoders = [
        dec
        for dec in PREFERRED_H264_DECODERS
        if _probe_gst_element(gst_inspect, dec, run_fn)
    ]
    has_appsink = _probe_gst_element(gst_inspect, 'appsink', run_fn)
    selected_decoder = decoders[0] if decoders else None
    available = selected_decoder is not None

    return {
        'available': available,
        'gstLaunch': gst_launch,
        'decoder': selected_decoder,
        'decoders': decoders,
        'appsink': has_appsink,
        'reason': None if available else 'no supported H.264 GStreamer decoder found',
    }


def _validate_dimension(name: str, value: int | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f'{name} must be a positive integer, got {value!r}')


def build_gstreamer_h264_pipeline(
    decoder: str,
    *,
    width: int | None = None,
    height: int | None = None,
    format_: str = 'I420',
    gst_launch: str = 'gst-launch-1.0',
) -> list[str]:
    """Build a safe argv list for decoding raw Annex-B H.264 via gst-launch-1.0.

    Pipeline topology::

        fdsrc fd=0 ! h264parse ! <decoder> ! videoconvert ! video/x-raw,format=<format_>[,width=W][,height=H] ! fdsink fd=1

    All parameters are validated against strict allowlists; no shell is ever
    invoked or interpolated.
    """
    if not isinstance(decoder, str) or decoder not in PREFERRED_H264_DECODERS:
        raise ValueError(
            f'Unsupported H.264 decoder: {decoder!r}. '
            f'Allowed: {PREFERRED_H264_DECODERS}'
        )
    if not isinstance(format_, str) or format_ not in ALLOWED_RAW_FORMATS:
        raise ValueError(
            f'Unsupported raw video format: {format_!r}. '
            f'Allowed: {ALLOWED_RAW_FORMATS}'
        )
    _validate_dimension('width', width)
    _validate_dimension('height', height)

    if not isinstance(gst_launch, str) or not gst_launch.strip() or '\x00' in gst_launch:
        raise ValueError('gst_launch must be a non-empty executable path')

    caps_parts = ['video/x-raw', f'format={format_}']
    if width is not None:
        caps_parts.append(f'width={width}')
    if height is not None:
        caps_parts.append(f'height={height}')
    caps = ','.join(caps_parts)

    return [
        gst_launch,
        '-q',
        'fdsrc',
        'fd=0',
        '!',
        'h264parse',
        '!',
        decoder,
        '!',
        'videoconvert',
        '!',
        caps,
        '!',
        'fdsink',
        'fd=1',
    ]


class QuickTimeUsbSession:
    """Async lifecycle manager for an external GStreamer H.264 decoder process."""

    def __init__(
        self,
        *,
        decoder: str | None = None,
        width: int | None = None,
        height: int | None = None,
        format_: str = 'I420',
        stop_timeout: float = 3.0,
        which_fn: Callable[[str], str | None] = shutil.which,
        run_fn: Callable[..., Any] = subprocess.run,
        spawn_fn: Callable[..., Any] = asyncio.create_subprocess_exec,
    ) -> None:
        if decoder is not None and (
            not isinstance(decoder, str) or decoder not in PREFERRED_H264_DECODERS
        ):
            raise ValueError(
                f'Unsupported H.264 decoder: {decoder!r}. '
                f'Allowed: {PREFERRED_H264_DECODERS}'
            )
        if not isinstance(format_, str) or format_ not in ALLOWED_RAW_FORMATS:
            raise ValueError(
                f'Unsupported raw video format: {format_!r}. '
                f'Allowed: {ALLOWED_RAW_FORMATS}'
            )
        _validate_dimension('width', width)
        _validate_dimension('height', height)

        self._requested_decoder = decoder
        self._width = width
        self._height = height
        self._format = format_
        self._stop_timeout = float(stop_timeout)
        self._which_fn = which_fn
        self._run_fn = run_fn
        self._spawn_fn = spawn_fn

        self._lock = asyncio.Lock()
        self._proc: asyncio.subprocess.Process | None = None
        self._running = False
        self._decoder: str | None = None
        self._pipeline: list[str] | None = None
        self._started_at: float | None = None
        self._last_error: str | None = None

    @property
    def is_running(self) -> bool:
        return bool(
            self._running
            and self._proc is not None
            and self._proc.returncode is None
        )

    @property
    def stdin(self) -> asyncio.StreamWriter | None:
        return getattr(self._proc, 'stdin', None) if self.is_running else None

    @property
    def stdout(self) -> asyncio.StreamReader | None:
        return getattr(self._proc, 'stdout', None) if self.is_running else None

    @property
    def stderr(self) -> asyncio.StreamReader | None:
        return getattr(self._proc, 'stderr', None) if self.is_running else None

    async def write_h264(self, data: bytes) -> None:
        """Feed raw Annex-B H.264 bytes into the GStreamer ``fdsrc`` stdin pipe."""
        if not self.is_running or self._proc is None or self._proc.stdin is None:
            raise RuntimeError('QuickTime USB decoder session is not running.')
        self._proc.stdin.write(data)
        await self._proc.stdin.drain()

    async def read_frame_bytes(self, size: int) -> bytes:
        """Read up to ``size`` decoded raw video bytes from ``fdsink`` stdout."""
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError(f'size must be a positive integer, got {size!r}')
        if not self.is_running or self._proc is None or self._proc.stdout is None:
            raise RuntimeError('QuickTime USB decoder session is not running.')
        return await self._proc.stdout.read(size)

    async def finish_input(self) -> None:
        """Close stdin to signal EOF to ``fdsrc`` without terminating early."""
        proc = self._proc
        if proc is not None and proc.stdin is not None:
            with contextlib.suppress(Exception):
                proc.stdin.close()
                if hasattr(proc.stdin, 'wait_closed'):
                    await proc.stdin.wait_closed()

    async def start(self) -> dict[str, Any]:
        """Detect GStreamer support and launch the H.264 decoder subprocess."""
        async with self._lock:
            if self.is_running:
                return self.status()

            support = detect_gstreamer_h264_support(
                which_fn=self._which_fn,
                run_fn=self._run_fn,
            )
            if not support['available']:
                self._running = False
                self._proc = None
                self._decoder = None
                self._pipeline = None
                self._started_at = None
                self._last_error = support['reason'] or 'GStreamer H.264 support unavailable'
                return self.status()

            chosen_decoder = self._requested_decoder or support['decoder']
            if chosen_decoder not in support['decoders']:
                self._running = False
                self._proc = None
                self._decoder = None
                self._pipeline = None
                self._started_at = None
                self._last_error = f'Requested decoder {chosen_decoder} is not available'
                return self.status()

            argv = build_gstreamer_h264_pipeline(
                chosen_decoder,
                width=self._width,
                height=self._height,
                format_=self._format,
                gst_launch=support['gstLaunch'],
            )

            try:
                proc = await self._spawn_fn(
                    *argv,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
            except OSError as error:
                self._running = False
                self._proc = None
                self._decoder = None
                self._pipeline = None
                self._started_at = None
                self._last_error = f'Failed to launch GStreamer pipeline: {error}'
                return self.status()

            self._proc = proc
            self._running = True
            self._decoder = chosen_decoder
            self._pipeline = argv
            self._started_at = time.monotonic()
            self._last_error = None
            return self.status()

    async def stop(self) -> dict[str, Any]:
        """Gracefully stop the decoder subprocess via SIGTERM (idempotent)."""
        async with self._lock:
            proc = self._proc
            self._proc = None
            self._running = False
            self._started_at = None

            if proc is None:
                return self.status()

            if proc.stdin is not None:
                with contextlib.suppress(Exception):
                    proc.stdin.close()

            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError, OSError):
                    proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=self._stop_timeout)
                except asyncio.TimeoutError:
                    with contextlib.suppress(ProcessLookupError, OSError):
                        proc.kill()
                    with contextlib.suppress(Exception):
                        await proc.wait()

            self._decoder = None
            self._pipeline = None
            return self.status()

    def status(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of the current session state."""
        proc = self._proc
        alive = bool(self._running and proc is not None and proc.returncode is None)
        return {
            'running': alive,
            'pid': getattr(proc, 'pid', None) if alive else None,
            'decoder': self._decoder if alive else None,
            'format': self._format,
            'pipeline': list(self._pipeline) if (alive and self._pipeline) else None,
            'exitCode': proc.returncode if proc is not None else None,
            'error': self._last_error,
        }

    async def __aenter__(self) -> 'QuickTimeUsbSession':
        await self.start()
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.stop()
