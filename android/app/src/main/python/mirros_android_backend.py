"""Android bridge for MirrOS + pymobiledevice3.

Runs entirely in-process on Android ARM64 without root:
  - Connects to the embedded native usbmuxd JNI server on 127.0.0.1:27015
  - Inspects USB iPhone pairing and Developer Mode
  - Opens a root-free CoreDevice UserspaceRsdTunnel (pmd-pytcp)
  - Auto-mounts Personalized/Cryptex1 Developer Disk Image when needed
  - Runs MirrOS-configured ScreenStreamServer on 127.0.0.1:<port>
  - Passes raw Apple AAC-ELD access units on /audio.bin for native Android MediaCodec decoding
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
import threading
import traceback
import types
from pathlib import Path
from typing import Any, Optional

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("mirros.android")

_lock = threading.Lock()
_session_lifecycle_lock = threading.Lock()
_session_cancel = threading.Event()
_initialized = False
_session_thread: Optional[threading.Thread] = None
_session_loop: Optional[asyncio.AbstractEventLoop] = None
_session_stop_event: Optional[asyncio.Event] = None
_session_server: Any = None
_session_task: Optional[asyncio.Task] = None

_state: dict[str, Any] = {
    "phase": "idle",
    "message": "Esperando iPhone por USB-C",
    "udid": None,
    "port": 0,
    "device": None,
    "error": None,
}


def _set_state(phase: str, message: str, **extra: Any) -> None:
    with _lock:
        _state["phase"] = phase
        _state["message"] = message
        for k, v in extra.items():
            _state[k] = v
    logger.info("State -> %s: %s", phase, message)


def get_state_json() -> str:
    with _lock:
        return json.dumps(_state, ensure_ascii=False)


class AndroidPassthroughAACELDDecoder:
    """Passes raw Apple AAC-ELD access units through /audio.bin untouched.

    Android's built-in c2.android.aac.decoder natively supports AAC-ELD
    (profile 39, 48 kHz stereo, 480 samples/frame, ASC f8e65000), eliminating
    any need for FFmpeg/PyAV inside Python.
    """

    def __init__(self, magic_cookie: bytes = bytes.fromhex("f8e64000")):
        self.magic_cookie = magic_cookie
        self._reported = False

    def decode(self, access_unit: bytes) -> bytes:
        if not access_unit:
            return b""
        if not self._reported:
            logger.info("Android AAC-ELD passthrough active (%d bytes first AU)", len(access_unit))
            self._reported = True
        return bytes(access_unit)


def _install_android_shims(home_dir: str, lockdown_dir: str) -> None:
    """Install Android-specific shims before importing mirros.adapter / pymobiledevice3."""
    import importlib.metadata as _im

    # Allow mirros.__init__ to resolve version("mirros") cleanly without reading pyproject.toml
    _orig_version = _im.version

    def _android_version(dist_name: str) -> str:
        if dist_name == "mirros":
            return "1.4.0"
        return _orig_version(dist_name)

    _im.version = _android_version  # type: ignore[assignment]

    # Replace mirros.audio with passthrough AAC-ELD decoder (no PyAV needed on Android)
    audio_mod = types.ModuleType("mirros.audio")
    audio_mod.AACELDDecoder = AndroidPassthroughAACELDDecoder  # type: ignore[attr-defined]
    audio_mod.WindowsAACELDDecoder = AndroidPassthroughAACELDDecoder  # type: ignore[attr-defined]
    sys.modules["mirros.audio"] = audio_mod

    # Disable continuous OsTraceService DEBUG/INFO syslog firehose on mobile CPUs:
    # streaming thousands of iOS debug syslogs/sec over userspace pmd-pytcp saturates
    # the Python event loop and starves HEVC RTP video frames. Camera release still
    # works automatically on DisplayService error 9022 and via manual toggle.
    try:
        from mirros import adapter_media

        async def _lightweight_sensor_loop(server: Any) -> None:
            try:
                while True:
                    await asyncio.sleep(3600)
            except asyncio.CancelledError:
                return

        adapter_media.sensor_activity_loop = _lightweight_sensor_loop  # type: ignore[assignment]
    except Exception as exc:
        logger.warning("Could not patch sensor_activity_loop: %s", exc)

    # Android 16 SELinux blocks /proc/version; disable WSL check cleanly
    try:
        from pymobiledevice3.osu import os_utils

        os_utils.is_wsl = lambda: False  # type: ignore[assignment]
    except Exception as exc:
        logger.warning("Could not patch os_utils.is_wsl: %s", exc)

    # Ensure pymobiledevice3 posix_util uses writable Android app storage for pair records & home
    try:
        from pymobiledevice3.osu import posix_util

        home_path = Path(home_dir)
        lockdown_path = Path(lockdown_dir)

        @property  # type: ignore[misc]
        def _android_pair_record_path(self) -> Path:
            lockdown_path.mkdir(parents=True, exist_ok=True)
            return lockdown_path

        def _android_get_homedir(self) -> Path:
            home_path.mkdir(parents=True, exist_ok=True)
            return home_path

        posix_util.Posix.pair_record_path = _android_pair_record_path  # type: ignore[assignment]
        posix_util.Posix.get_homedir = _android_get_homedir  # type: ignore[method-assign]
    except Exception as exc:
        logger.warning("Could not patch Posix paths: %s", exc)


def init_env(home_dir: str, cache_dir: str, lockdown_dir: str, usbmux_port: int = 27015) -> str:
    global _initialized
    with _lock:
        if _initialized:
            return json.dumps({"ok": True, "already": True})
        os.environ["HOME"] = home_dir
        os.environ["USERPROFILE"] = home_dir
        os.environ["XDG_CACHE_HOME"] = cache_dir
        os.environ["TMPDIR"] = cache_dir
        os.environ["TEMP"] = cache_dir
        os.environ["PYTHONUTF8"] = "1"
        os.environ["USBMUXD_SOCKET_ADDRESS"] = f"127.0.0.1:{usbmux_port}"

        Path(home_dir).mkdir(parents=True, exist_ok=True)
        Path(cache_dir).mkdir(parents=True, exist_ok=True)
        Path(lockdown_dir).mkdir(parents=True, exist_ok=True)

        _install_android_shims(home_dir, lockdown_dir)
        _initialized = True

    logger.info(
        "MirrOS Android Python env initialized: HOME=%s USBMUXD=%s",
        home_dir,
        os.environ["USBMUXD_SOCKET_ADDRESS"],
    )
    return json.dumps({"ok": True, "python": sys.version.split()[0]})


def inspect_devices_json() -> str:
    """Discover USB iPhones via embedded usbmuxd and inspect trust + Developer Mode."""
    async def _run() -> dict[str, Any]:
        from mirros.device import inspect_connected_devices

        devices = await inspect_connected_devices(reveal_developer_mode=True, include_wifi=False)
        return {"ok": True, "devices": devices}

    try:
        result = asyncio.run(asyncio.wait_for(_run(), timeout=8.0))
        return json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        logger.debug("inspect_devices error: %s", exc)
        return json.dumps(
            {"ok": False, "devices": [], "error": f"{type(exc).__name__}: {exc}"},
            ensure_ascii=False,
        )


def trigger_pair_json(udid: str) -> str:
    """Trigger iOS Trust / Pairing prompt on the connected iPhone."""
    async def _run() -> dict[str, Any]:
        from pymobiledevice3.lockdown import create_using_usbmux

        async with await asyncio.wait_for(
            create_using_usbmux(serial=udid, autopair=False), timeout=6.0
        ) as lockdown:
            if getattr(lockdown, "paired", False):
                return {"ok": True, "paired": True}
            try:
                await asyncio.wait_for(lockdown.pair(timeout=0), timeout=3.0)
                paired = bool(await asyncio.wait_for(lockdown.validate_pairing(), timeout=3.0))
                return {"ok": True, "paired": paired}
            except Exception as err:
                return {"ok": True, "paired": False, "pending": str(err)}

    try:
        res = asyncio.run(_run())
        return json.dumps(res, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "paired": False, "error": str(exc)}, ensure_ascii=False)


async def _mount_ddi_if_needed(rsd: Any) -> None:
    """Mount Personalized / Cryptex1 Developer Disk Image if not already mounted."""
    from pymobiledevice3.exceptions import AlreadyMountedError
    from pymobiledevice3.services.mobile_image_mounter import auto_mount

    try:
        await asyncio.wait_for(auto_mount(rsd), timeout=180.0)
        logger.info("Developer Disk Image mounted successfully")
    except AlreadyMountedError:
        logger.info("Developer Disk Image is already mounted")
    except Exception as exc:
        msg = str(exc)
        if "AlreadyMounted" in msg or "already mounted" in msg.lower():
            logger.info("Developer Disk Image already mounted (via message)")
            return
        raise


async def _run_mirror_session(udid: str, http_port: int) -> None:
    global _session_loop, _session_stop_event, _session_server, _session_task

    loop = asyncio.get_running_loop()
    # Android runs the session loop on a background thread; signal handlers are main-thread only.
    loop.add_signal_handler = lambda *a, **kw: None  # type: ignore[method-assign]
    loop.remove_signal_handler = lambda *a, **kw: False  # type: ignore[method-assign]
    stop_event = asyncio.Event()
    with _lock:
        _session_loop = loop
        _session_stop_event = stop_event
        _session_task = asyncio.current_task()

    try:
        if _session_cancel.is_set():
            return
        from mirros.adapter import configure_viewer
        from mirros.device import inspect_device
        from pymobiledevice3.remote.core_device.screen_stream import ScreenStreamServer
        from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel

        _set_state("inspecting", "Comprobando confianza y Modo Desarrollador…", udid=udid, port=http_port, error=None)
        info = await inspect_device(udid, reveal_developer_mode=True)
        _set_state("inspecting", "Dispositivo detectado", device=info)

        if info.get("paired") is False:
            _set_state(
                "needs_trust",
                "Desbloquea el iPhone y pulsa «Confiar» para autorizar la tablet.",
                device=info,
            )
            return

        if info.get("developer_mode") is False:
            msg = (
                "Activa Modo Desarrollador en Ajustes > Privacidad y seguridad > Modo desarrollador (ya visible en el iPhone)."
                if info.get("developer_mode_revealed")
                else "Activa Modo Desarrollador en Ajustes > Privacidad y seguridad > Modo desarrollador."
            )
            _set_state("needs_dev_mode", msg, device=info)
            return

        _set_state("tunnel", "Abriendo túnel USB CoreDevice (sin root)…", device=info)
        async with UserspaceRsdTunnel(serial=udid, autopair=True, remotepairing_fallback=False) as rsd:
            _set_state("ddi", "Verificando Developer Disk Image…", device=info)
            try:
                await _mount_ddi_if_needed(rsd)
            except Exception as ddi_err:
                logger.warning("DDI auto-mount notice: %s", ddi_err)
                # Continue in case DDI is already active or cryptexd reports non-fatal status;
                # if DisplayService fails right after, that error will surface cleanly.

            _set_state("starting", "Iniciando captura HEVC y audio USB…", device=info)
            # Boost session thread priority so Android schedules Python onto the BIG Cortex-A76 cores
            with contextlib.suppress(Exception):
                os.nice(-10)
            configure_viewer()

            # Enable TCP_NODELAY on every local HTTP stream connection for zero Nagle latency
            import socket as _sock
            from pymobiledevice3.remote.core_device import screen_stream as _ss
            if not getattr(_ss.ScreenStreamServer, "_android_nodelay_patched", False):
                _orig_serve_conn = _ss.ScreenStreamServer._serve_connection

                async def _nodelay_serve_conn(srv: Any, reader: Any, writer: Any) -> Any:
                    with contextlib.suppress(Exception):
                        s = writer.get_extra_info("socket")
                        if s is not None:
                            s.setsockopt(_sock.IPPROTO_TCP, _sock.TCP_NODELAY, 1)
                            s.setsockopt(_sock.SOL_SOCKET, _sock.SO_SNDBUF, 1024 * 1024)
                    return await _orig_serve_conn(srv, reader, writer)

                _ss.ScreenStreamServer._serve_connection = _nodelay_serve_conn  # type: ignore[method-assign]
                _ss.ScreenStreamServer._android_nodelay_patched = True  # type: ignore[attr-defined]

            server = ScreenStreamServer(
                rsd,
                bind="127.0.0.1",
                http_port=http_port,
                audio_default_on=True,
                motion_idr=False,
            )
            with _lock:
                _session_server = server

            serve_task = asyncio.create_task(server.serve())

            async def _wait_ready() -> None:
                # Poll until ScreenStreamServer starts listening and publishes codec
                for _ in range(120):
                    if serve_task.done() or stop_event.is_set():
                        return
                    if getattr(server, "_codec_string", None) and getattr(server, "_init_sequence", None):
                        _set_state(
                            "ready",
                            f"Conectado a {info.get('name') or 'iPhone'} por USB",
                            device=info,
                            port=http_port,
                        )
                        return
                    # Trigger initial stream start once HTTP server is accepting
                    if getattr(server, "_active_service", None) is None:
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(server._ensure_fresh_stream(force=False), timeout=6.0)
                    await asyncio.sleep(0.25)
                if not serve_task.done() and not stop_event.is_set():
                    # Even if first frame hasn't arrived yet, let Kotlin player connect and retry /codec
                    _set_state(
                        "ready",
                        f"Servidor activo en 127.0.0.1:{http_port}",
                        device=info,
                        port=http_port,
                    )

            ready_task = asyncio.create_task(_wait_ready())
            stop_wait = asyncio.create_task(stop_event.wait())

            done, pending = await asyncio.wait(
                {serve_task, stop_wait},
                return_when=asyncio.FIRST_COMPLETED,
            )
            ready_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await ready_task
            for task in pending:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task

            if serve_task in done and not serve_task.cancelled():
                exc = serve_task.exception()
                if exc is not None:
                    raise exc

        _set_state("idle", "Sesión finalizada", port=0)
    except asyncio.CancelledError:
        _set_state("idle", "Sesión detenida", port=0)
    except Exception as exc:
        tb = traceback.format_exc()
        logger.error("Mirror session failed: %s\n%s", exc, tb)
        _set_state("error", str(exc) or type(exc).__name__, error=tb[-2000:], port=0)
    finally:
        with _lock:
            _session_server = None
            _session_loop = None
            _session_stop_event = None
            _session_task = None


def start_session_json(udid: str, http_port: int = 8765) -> str:
    global _session_thread
    with _session_lifecycle_lock:
        stopped = json.loads(_stop_session_json())
        if not stopped["ok"]:
            return json.dumps(stopped)
        _session_cancel.clear()

        def _runner() -> None:
            try:
                asyncio.run(_run_mirror_session(udid, http_port))
            except asyncio.CancelledError:
                _set_state("idle", "Sesión detenida", port=0)
            except Exception as exc:
                logger.exception("Session thread crashed: %s", exc)
                _set_state("error", str(exc), port=0)

        _set_state("starting", "Iniciando sesión USB…", udid=udid, port=http_port, error=None)
        t = threading.Thread(target=_runner, name="mirros-session", daemon=True)
        with _lock:
            _session_thread = t
        t.start()
    return json.dumps({"ok": True, "udid": udid, "port": http_port})


def stop_session_json() -> str:
    with _session_lifecycle_lock:
        return _stop_session_json()


def _stop_session_json() -> str:
    global _session_thread
    _session_cancel.set()
    with _lock:
        loop = _session_loop
        stop_ev = _session_stop_event
        thread = _session_thread
        task = _session_task

    if loop is not None:
        with contextlib.suppress(Exception):
            if task is not None:
                loop.call_soon_threadsafe(task.cancel)
            elif stop_ev is not None:
                loop.call_soon_threadsafe(stop_ev.set)

    if thread is not None and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=4.0)

    if thread is not None and thread.is_alive():
        return json.dumps({"ok": False, "error": "La sesión anterior aún se está deteniendo"})
    with _lock:
        _session_thread = None
    _set_state("idle", "Esperando iPhone por USB-C", port=0, error=None)
    return json.dumps({"ok": True})


def run_self_test_json() -> str:
    """Verify every critical import, MirrOS contract, and live usbmuxd TCP handshake on-device."""
    results: dict[str, Any] = {}
    imports = [
        "mirros.device",
        "mirros.adapter",
        "mirros.adapter_http",
        "mirros.http_transport",
        "mirros.adapter_media",
        "mirros.adapter_device",
        "mirros.adapter_hid",
        "mirros.control",
        "mirros.screen_dim",
        "pymobiledevice3.usbmux",
        "pymobiledevice3.lockdown",
        "pymobiledevice3.remote.userspace_tunnel",
        "pymobiledevice3.remote.core_device.screen_stream",
        "pymobiledevice3.remote.core_device.display_service",
        "pymobiledevice3.remote.core_device.hid_service",
        "pymobiledevice3.remote.core_device.pasteboard_service",
        "pymobiledevice3.remote.core_device.configuration_service",
        "pymobiledevice3.remote.core_device.app_service",
        "pymobiledevice3.services.mobile_image_mounter",
        "pymobiledevice3.services.cryptexd",
        "pymobiledevice3.services.amfi",
        "pymobiledevice3.services.springboard",
        "pymobiledevice3.services.installation_proxy",
        "pymobiledevice3.services.power_assertion",
        "pymobiledevice3.services.os_trace",
        "pymobiledevice3.services.dvt.instruments.dvt_provider",
        "pymobiledevice3.services.dvt.instruments.screenshot",
    ]
    import importlib

    failed_imports: dict[str, str] = {}
    for mod_name in imports:
        try:
            importlib.import_module(mod_name)
        except Exception as exc:
            failed_imports[mod_name] = f"{type(exc).__name__}: {exc}"
    results["imports_total"] = len(imports)
    results["imports_failed"] = failed_imports

    # Test MirrOS adapter contract
    try:
        from mirros.adapter import configure_viewer
        configure_viewer()
        results["configure_viewer"] = "ok"
    except Exception as exc:
        results["configure_viewer"] = f"ERR: {type(exc).__name__}: {exc}"

    # Test live TCP handshake against embedded native usbmuxd (ReadBUID + ListDevices)
    async def _probe_mux() -> dict[str, Any]:
        from pymobiledevice3.usbmux import create_mux
        async with await create_mux() as mux:
            buid = await mux.get_buid()
            await mux.get_device_list(0.1)
            return {"buid": buid, "devices": len(mux.devices)}

    try:
        results["usbmux_probe"] = asyncio.run(asyncio.wait_for(_probe_mux(), timeout=4.0))
    except Exception as exc:
        results["usbmux_probe"] = f"ERR: {type(exc).__name__}: {exc}"

    logger.info("SELF-TEST RESULT: %s", json.dumps(results, ensure_ascii=False))
    return json.dumps(results, ensure_ascii=False)

