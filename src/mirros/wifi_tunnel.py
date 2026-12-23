"""Wi-Fi RemotePairing discovery, USB-bootstrapped pairing, and userspace tunnel fallback."""

from __future__ import annotations

import asyncio
import re
import shutil
import socket
import subprocess
import sys
import time
import contextlib
import logging
from types import SimpleNamespace
from typing import Any, Optional

logger = logging.getLogger(__name__)

_srp_patched = False
_tunnel_patched = False
_wifi_status = {'status': 'not_probed'}

def wifi_diagnostics():
    return dict(_wifi_status)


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
        await asyncio.wait_for(rp.close(), 2)


_DNSSD_ADD_RE = re.compile(r'\bAdd\s+\d+\s+\d+\s+\S+\s+_remotepairing\._tcp\.?\s+(\S+)')
_DNSSD_REACH_RE = re.compile(r'can be reached at\s+([^\s:]+):(\d+)(?:\s+\(interface\s+(\d+)\))?')


def _parse_dnssd_instances(output: str) -> list[str]:
    instances: list[str] = []
    for line in output.splitlines():
        match = _DNSSD_ADD_RE.search(line)
        if match and match.group(1) not in instances:
            instances.append(match.group(1))
    return instances


def _parse_dnssd_lookup(output: str) -> Optional[tuple[str, int, dict[str, str]]]:
    host: Optional[str] = None
    port: Optional[int] = None
    props: dict[str, str] = {}
    for line in output.splitlines():
        if host is None:
            reach = _DNSSD_REACH_RE.search(line)
            if reach:
                host = reach.group(1).rstrip('.')
                port = int(reach.group(2))
                continue
        if 'authTag=' in line or 'identifier=' in line:
            for token in line.strip().split():
                if '=' in token:
                    key, value = token.split('=', 1)
                    props[key] = value
    if host and port:
        return host, port, props
    return None


async def _run_dnssd_capture(args: list[str], timeout: float, *, stop_when=None) -> str:
    exe = shutil.which('dns-sd')
    if not exe:
        return ''
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    proc = await asyncio.create_subprocess_exec(
        exe, *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        creationflags=flags,
    )
    lines: list[str] = []
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    try:
        assert proc.stdout is not None
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                break
            try:
                raw = await asyncio.wait_for(proc.stdout.readline(), min(remaining, 0.25))
            except asyncio.TimeoutError:
                if lines and stop_when is not None and stop_when('\n'.join(lines)):
                    break
                continue
            if not raw:
                break
            lines.append(raw.decode('utf-8', errors='replace').rstrip('\r\n'))
            if stop_when is not None and stop_when('\n'.join(lines)):
                break
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError, OSError):
                proc.terminate()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(proc.wait(), 0.5)
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError, OSError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(proc.wait(), 0.5)
    return '\n'.join(lines)


async def _browse_remotepairing_windows_dnssd(records: dict[str, bytes]) -> dict[str, list[tuple[str, int]]]:
    """Fallback to Windows Bonjour daemon (dns-sd) when raw UDP/5353 misses LAN mDNS."""
    if sys.platform != 'win32' or not shutil.which('dns-sd'):
        return {}
    from pymobiledevice3.remote import tunnel_service

    browse_out = await _run_dnssd_capture(['-B', '_remotepairing._tcp', 'local.'], timeout=1.2)
    instances = _parse_dnssd_instances(browse_out)
    if not instances:
        return {}

    candidates: dict[str, list[tuple[str, int]]] = {}
    loop = asyncio.get_running_loop()

    async def resolve_instance(instance: str) -> None:
        lookup_out = await _run_dnssd_capture(
            ['-L', instance, '_remotepairing._tcp', 'local.'],
            timeout=1.2,
            stop_when=lambda text: 'can be reached at' in text and 'authTag=' in text,
        )
        parsed = _parse_dnssd_lookup(lookup_out)
        if parsed is None:
            return
        host, port, props = parsed
        identifier = tunnel_service._match_remote_pair_record(SimpleNamespace(properties=props), records)
        if identifier is None:
            return
        try:
            infos = await asyncio.wait_for(
                loop.getaddrinfo(host, port, type=socket.SOCK_STREAM),
                timeout=1.2,
            )
        except Exception:
            return
        endpoints = candidates.setdefault(identifier, [])
        for family, _, _, _, sockaddr in infos:
            ip = sockaddr[0]
            if family == socket.AF_INET6 and ip.lower().startswith('fe80:') and len(sockaddr) >= 4 and sockaddr[3]:
                ip = f'{ip}%{sockaddr[3]}'
            item = (ip, port)
            if item not in endpoints:
                endpoints.append(item)

    await asyncio.gather(*(resolve_instance(inst) for inst in instances), return_exceptions=True)
    return candidates


async def get_paired_wifi_services(udid: Optional[str] = None) -> list[Any]:
    """Browse first, then authenticate bounded endpoints, IPv4 before link-local IPv6.

    Upstream connects every advertised address sequentially while browsing. One
    unreachable adapter can consume the whole Windows status worker deadline.
    Keep its pair-record/authTag matching and normal pair-verify authentication.
    """
    from pymobiledevice3.remote import tunnel_service
    from pymobiledevice3.bonjour import iter_browse_remotepairing
    records = {
        identifier: record[tunnel_service.PEER_ALT_IRK_KEY]
        for identifier, _, record in tunnel_service.iter_remote_pair_records_by_identifier()
        if (udid is None or identifier == udid)
        and isinstance(record.get(tunnel_service.PEER_ALT_IRK_KEY), bytes)
        and len(record[tunnel_service.PEER_ALT_IRK_KEY]) == 16
    }
    if not records:
        return []
    candidates: dict[str, list[tuple[str, int]]] = {}
    answers = iter_browse_remotepairing(timeout=2)
    try:
        async for answer in answers:
            identifier = tunnel_service._match_remote_pair_record(answer, records)
            if identifier is None:
                continue
            endpoints = candidates.setdefault(identifier, [])
            for address in answer.addresses:
                item = (address.full_ip, answer.port)
                if item not in endpoints:
                    endpoints.append(item)
    finally:
        await answers.aclose()
    if not candidates and sys.platform == 'win32':
        candidates = await _browse_remotepairing_windows_dnssd(records)

    async def connect_one(identifier, endpoints):
        deadline = asyncio.get_running_loop().time() + 3
        for host, port in sorted(endpoints, key=lambda item: ':' in item[0]):
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                break
            service = tunnel_service.RemotePairingTunnelService(identifier, host, port)
            try:
                await asyncio.wait_for(service.connect(autopair=False), min(1.5, remaining))
                return service
            except BaseException as error:
                try:
                    await asyncio.wait_for(service.close(), .2)
                except Exception:
                    pass
                if isinstance(error, asyncio.CancelledError):
                    raise
        return None

    tasks = [asyncio.create_task(connect_one(identifier, endpoints)) for identifier, endpoints in candidates.items()]
    try:
        return [service for service in await asyncio.gather(*tasks) if service is not None]
    except BaseException:
        for task in tasks:
            task.cancel()
        finished = await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*(asyncio.wait_for(service.close(), 1) for service in finished
                               if not isinstance(service, BaseException) and service is not None), return_exceptions=True)
        raise


def _pick_preferred_service(services: list[Any]) -> Any:
    """Prefer IPv4 LAN endpoints over IPv6 link-local when both are advertised."""
    for svc in services:
        host = getattr(svc, 'hostname', '') or ''
        if '.' in host and ':' not in host:
            return svc
    return services[0]


async def discover_remote_pairing_devices(udid: Optional[str] = None) -> list[dict[str, Any]]:
    """Discover RemotePairing-capable iPhones on the local network via Bonjour."""
    global _wifi_status
    started = time.monotonic()
    _wifi_status = {'status': 'discovering'}
    try:
        services = await get_paired_wifi_services(udid=udid)
    except BaseException as error:
        _wifi_status = {'status': 'timeout' if isinstance(error, (asyncio.CancelledError, asyncio.TimeoutError, TimeoutError)) else 'failed',
                        'elapsed_ms': round((time.monotonic() - started) * 1000)}
        raise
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
        _wifi_status = {'status': 'found' if results else 'not_found', 'device_count': len(results),
                        'elapsed_ms': round((time.monotonic() - started) * 1000)}
        return results
    finally:
        # Discovery receives live services. Only the session owns a long-lived tunnel.
        for service in services:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(service.close(), 1)


async def verify_wifi_endpoint(host: str, port: int, udid: Optional[str] = None) -> dict[str, Any]:
    """Authenticate one local address using an existing record. Never start pairing here."""
    import ipaddress

    ip = ipaddress.ip_address(host)
    if (not ip.is_private or ip.is_loopback or ip.is_multicast or ip.is_unspecified
            or ip.is_reserved or not 1 <= port <= 65535):
        raise ValueError("A local iPhone address and a valid port are required.")

    from pymobiledevice3.remote import userspace_tunnel

    serial = userspace_tunnel._resolve_remotepairing_record(udid, browse=False)
    provider = await userspace_tunnel._create_remotepairing_tunnel_provider(serial, (host, port))
    try:
        return {"udid": serial, "hostname": host, "port": port, "connection": "Wi-Fi",
                "name": "iPhone (Wi-Fi)", "paired": True}
    finally:
        await provider.service.close()


def install_wifi_userspace_fallback(*, usb_only: bool = False) -> None:
    """Keep desktop USB sessions on USB, preserving optional CLI fallback."""
    global _tunnel_patched
    if _tunnel_patched:
        return
    try:
        from pymobiledevice3.exceptions import (
            ConnectionFailedToUsbmuxdError,
            DeviceNotFoundError,
            NoDeviceConnectedError,
        )
        from pymobiledevice3.remote import userspace_tunnel
    except Exception:
        return

    patch_srptools_verify_proof()
    orig_provider = userspace_tunnel._create_no_root_tunnel_provider
    if usb_only:
        # --userspace alone still accepts Network mux devices and can fall back
        # to Bonjour. Desktop workers own only the transport the user selected.
        from functools import partial
        userspace_tunnel.create_using_usbmux = partial(userspace_tunnel.create_using_usbmux, connection_type="USB")

    async def _usb_or_wifi_provider(
        serial: Optional[str],
        autopair: bool,
        remotepairing_fallback: bool = True,
    ):
        if usb_only:
            return await orig_provider(serial, autopair, remotepairing_fallback=False)
        try:
            return await orig_provider(serial, autopair, remotepairing_fallback=remotepairing_fallback)
        except (ConnectionFailedToUsbmuxdError, DeviceNotFoundError, NoDeviceConnectedError, userspace_tunnel.UserspaceTunnelUnavailableError):
            if not remotepairing_fallback:
                raise
            logger.info('USB unavailable; searching for RemotePairing iPhone over local Wi-Fi...')
            # Use the native provider so the selected pairing record is honored,
            # even if more than one paired device is available on the LAN.
            return await userspace_tunnel._create_remotepairing_tunnel_provider(serial)

    userspace_tunnel._create_no_root_tunnel_provider = _usb_or_wifi_provider
    _tunnel_patched = True
