"""Minimal stub for sslpsk_pmd3 (only used for pre-iOS 17.4 TLS-PSK tunnels)."""
def wrap_socket(*args, **kwargs):
    raise NotImplementedError("TLS-PSK tunnels are not used on Android (CoreDeviceProxy TCP is used on iOS 17.4+)")
