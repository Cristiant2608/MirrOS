"""Desktop-only recovery journal shared by the screen and recovery workers."""
import asyncio
from hashlib import sha256
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def marker(udid=None):
    directory = os.getenv('MIRROS_BRIGHTNESS_DIR')
    identity = udid or os.getenv('PYMOBILEDEVICE3_UDID')
    if not directory or not identity:
        return None
    return Path(directory) / (sha256(identity.encode()).hexdigest() + '.pending')


def remember(shortcut):
    path = marker()
    if path is None:
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        output.write(shortcut.encode())
    try:
        os.replace(output.name, path)
    finally:
        Path(output.name).unlink(missing_ok=True)


def clear(udid=None):
    path = marker(udid)
    if path is not None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning('Could not clear the brightness recovery marker.')


async def restore_wifi(udid):
    """Open a temporary authenticated HID channel, never a screen or audio stream."""
    path = marker(udid)
    if not udid or not path or not path.is_file():
        return False
    from pymobiledevice3.remote.core_device.screen_stream import ScreenStreamServer
    from pymobiledevice3.remote.userspace_tunnel import UserspaceRsdTunnel
    from mirros.adapter import configure_viewer
    from mirros.screen_dim import restore_screen_dim

    async def send():
        configure_viewer()
        async with UserspaceRsdTunnel(serial=udid, autopair=False, remotepairing=True) as rsd:
            if rsd.udid != udid or not path.is_file():
                return False
            server = ScreenStreamServer(rsd, audio_default_on=False)
            server._mirros_recovery_udid = udid
            try:
                result = await restore_screen_dim(
                    server, restore_shortcut=path.read_text(encoding='utf-8'),
                    reason='wifi_recovery', force=True,
                )
                return result['status'] == 'ok'
            finally:
                await server._stop_hid()

    try:
        return await asyncio.wait_for(send(), timeout=14)
    except Exception as error:
        logging.getLogger(__name__).warning('Brightness recovery pending (%s).', type(error).__name__)
        return False
