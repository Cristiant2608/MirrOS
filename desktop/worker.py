"""Entrada empaquetable del transporte USB. No necesita Python instalado al distribuirse."""
import asyncio
import json
import multiprocessing
import os
import runpy
import sys


async def status(*, include_wifi=True):
    from mirros.device import inspect_connected_devices
    result = await inspect_connected_devices(reveal_developer_mode=True, include_wifi=include_wifi)
    from mirros.wifi_tunnel import wifi_diagnostics
    print(json.dumps({'devices': result, 'wifi': wifi_diagnostics()}, ensure_ascii=False), flush=True)


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if command == 'status':
        try:
            asyncio.run(status(include_wifi='--usb-only' not in sys.argv[2:]))
        except Exception as error:
            print(json.dumps({'devices': [], 'usb_error': type(error).__name__}), flush=True)
        return
    if command == 'restore-wifi':
        from mirros.brightness import restore_wifi
        print(json.dumps({'ok': asyncio.run(restore_wifi(sys.argv[2]))}), flush=True)
        return
    if command == 'verify-wifi':
        from mirros.wifi_tunnel import verify_wifi_endpoint
        try:
            device = asyncio.run(verify_wifi_endpoint(sys.argv[2], int(sys.argv[3]), sys.argv[4] or None))
            print(json.dumps({'device': device}), flush=True)
        except Exception as error:
            print(json.dumps({'error': type(error).__name__}), flush=True)
        return
    if command == 'diagnostics':
        from mirros.diagnostics import collect_report
        print(json.dumps(collect_report(probe_usb=True), ensure_ascii=False), flush=True)
        return
    if command == 'enable-wifi':
        udid = sys.argv[2] if len(sys.argv) > 2 else ''
        try:
            from mirros.device import enable_wifi_connections
            ok = asyncio.run(enable_wifi_connections(udid))
            reachable = False
            if ok:
                from mirros.wifi_tunnel import discover_remote_pairing_devices
                try:
                    async def probe():
                        return bool(await asyncio.wait_for(discover_remote_pairing_devices(udid), 9.5))
                    reachable = asyncio.run(probe())
                except Exception:
                    pass
            print(json.dumps({'ok': bool(ok), 'reachable': reachable}, ensure_ascii=False), flush=True)
        except Exception as error:
            print(json.dumps({'ok': False, 'error': 'RemotePairing could not be completed.', 'code': type(error).__name__}, ensure_ascii=False), flush=True)
        return
    if command not in ('prepare', 'serve'):
        raise SystemExit(2)
    args = sys.argv[2:]
    from mirros.wifi_tunnel import install_wifi_userspace_fallback
    install_wifi_userspace_fallback(usb_only=True)
    if command == 'prepare':
        sys.argv = ['pymobiledevice3', 'mounter', 'auto-mount', *args]
    else:
        from mirros.backend import configure_viewer
        configure_viewer()
        sys.argv = ['pymobiledevice3', 'developer', 'core-device', 'display', 'serve-web', *args]
    runpy.run_module('pymobiledevice3', run_name='__main__')


if __name__ == '__main__':
    multiprocessing.freeze_support()
    os.environ['PYTHONUTF8'] = '1'
    main()
