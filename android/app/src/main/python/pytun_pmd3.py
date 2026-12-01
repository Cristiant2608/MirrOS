"""Minimal stub for pytun_pmd3 on Android.
MirrOS-Android uses pymobiledevice3's UserspaceRsdTunnel (pmd-pytcp) without kernel TUN.
"""
class TunTapDevice:
    def __init__(self, *args, **kwargs):
        raise NotImplementedError("Kernel TUN is not available without root; use UserspaceRsdTunnel")
