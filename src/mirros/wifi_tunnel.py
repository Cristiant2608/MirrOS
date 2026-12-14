"""Wi-Fi RemotePairing discovery, USB-bootstrapped pairing, and userspace tunnel fallback."""

from __future__ import annotations

import contextlib
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

_srp_patched = False
_tunnel_patched = False


def patch_srptools_verify_proof() -> None:
    """Fix pymobiledevice3 passing hex-encoded bytes to srptools.SRPClientSession.verify_proof."""
    global _srp_patched
    if _srp_patched:
        return
    try:
        from srptools import SRPClientSession
    except Exception:
        return

    orig_verify = SRPClientSession.verify_proof

    def _fixed_verify(self, key_proof, *, base64: bool = False) -> bool:
        if (
            isinstance(key_proof, bytes)
            and hasattr(self, '_key_proof_hash')
            and isinstance(self._key_proof_hash, (bytes, bytearray))
            and len(key_proof) == len(self._key_proof_hash) * 2
        ):
            try:
                return orig_verify(self, key_proof.decode('ascii'), base64=base64)
            except UnicodeDecodeError:
                pass
        return orig_verify(self, key_proof, base64=base64)

    SRPClientSession.verify_proof = _fixed_verify
    _srp_patched = True


async def pair_remote_wifi_over_usb(lockdown: Any) -> bool:
    """Create a promptless RemotePairing record over an already-trusted USB lockdown session."""
    patch_srptools_verify_proof()
    from pymobiledevice3.exceptions import RemotePairingCompletedError
    from pymobiledevice3.remote.tunnel_service import RemotePairingLockdownService

    rp = await RemotePairingLockdownService.create(lockdown)
    try:
        try:
            await rp.connect(autopair=True)
        except RemotePairingCompletedError:
            pass
        return True
    finally:
        await rp.close()


def _pick_preferred_service(services: list[Any]) -> Any:
    """Prefer IPv4 LAN endpoints over IPv6 link-local when both are advertised."""
    for svc in services:
        host = getattr(svc, 'hostname', '') or ''
        if '.' in host and ':' not in host:
            return svc
    return services[0]


async def discover_remote_pairing_devices(udid: Optional[str] = None) -> list[dict[str, Any]]:
    """Discover RemotePairing-capable iPhones on the local network via Bonjour."""
    from pymobiledevice3.remote.tunnel_service import get_remote_pairing_tunnel_services

    services = await get_remote_pairing_tunnel_services(udid=udid)
    try:
        by_udid: dict[str, list[Any]] = {}
        for svc in services:
            ident = getattr(svc, 'remote_identifier', None)
            if not ident:
                continue
            by_udid.setdefault(ident, []).append(svc)

        results: list[dict[str, Any]] = []
        for ident, group in by_udid.items():
            chosen = _pick_preferred_service(group)
            results.append({
                'udid': ident,
                'hostname': getattr(chosen, 'hostname', ''),
                'port': getattr(chosen, 'port', 0),
                'connection': 'Wi-Fi',
            })
        return results
    finally:
        # Discovery receives live services. Only the session owns a long-lived tunnel.
        for service in services:
            with contextlib.suppress(Exception):
                await service.close()


def install_wifi_userspace_fallback() -> None:
    """Allow pymobiledevice3's UserspaceRsdTunnel to fall back to Wi-Fi RemotePairing when USB is absent."""
    global _tunnel_patched
    if _tunnel_patched:
        return
    try:
        from pymobiledevice3.exceptions import (
            ConnectionFailedToUsbmuxdError,
            NoDeviceConnectedError,
        )
        from pymobiledevice3.remote import userspace_tunnel
    except Exception:
        return

    patch_srptools_verify_proof()
    orig_provider = userspace_tunnel._create_no_root_tunnel_provider

    async def _usb_or_wifi_provider(
        serial: Optional[str],
        autopair: bool,
        remotepairing_fallback: bool = True,
    ):
        try:
            return await orig_provider(serial, autopair, remotepairing_fallback=remotepairing_fallback)
        except (ConnectionFailedToUsbmuxdError, NoDeviceConnectedError, userspace_tunnel.UserspaceTunnelUnavailableError):
            if not remotepairing_fallback:
                raise
            logger.info('USB unavailable; searching for RemotePairing iPhone over local Wi-Fi...')
            # Use the native provider so the selected pairing record is honored,
            # even if more than one paired device is available on the LAN.
            return await userspace_tunnel._create_remotepairing_tunnel_provider(serial)

    userspace_tunnel._create_no_root_tunnel_provider = _usb_or_wifi_provider
    _tunnel_patched = True
