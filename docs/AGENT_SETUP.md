# Agent Setup & Troubleshooting Guide

Use this guide when setting up MirrOS with an AI coding agent (Claude Code, Codex CLI, Cursor, etc.) or when diagnosing USB, Wi-Fi, Wayland, or MCP issues.

## Copy-Pasteable Diagnostic Prompts

### 1. Full Environment Diagnosis

```text
Run `mirros --diagnose` and summarize every warning or missing dependency.
If USB or device detection fails, also check whether `usbmuxd` (Linux) or
`Apple Mobile Device Service` (Windows, TCP 127.0.0.1:27015) is running.
Give me the exact minimal commands to fix anything missing without modifying
project source files.
```

### 2. USB Display Inventory Probe (Experimental)

```text
Connect the iPhone over USB, make sure it is unlocked and trusted, and run
`mirros --probe-displays 5`. Report the detected display inventory and note
whether the probe succeeded without starting capture or input.
```

### 3. Verify System Doctor & MCP Readiness

```text
Check whether MirrOS is running locally (default http://127.0.0.1:8080/health).
If MirrOS MCP is configured, call `mirros_doctor` and `mirros_status`, then
report:
1. Python / pymobiledevice3 / usbmuxd status
2. Lock state (`lockScreenVisible`)
3. Whether lock-gated tools are currently allowed or blocked
Do not attempt to bypass the lock-state safety gate.
```

### 4. Debug Wi-Fi / USB / Wayland Issues

```text
Help me troubleshoot MirrOS connectivity:
- OS and display server (X11 vs Wayland)
- Output of `mirros --diagnose`
- Output of `usbmuxd` / `Apple Mobile Device Service` status
Recommend the single most likely root cause and one verification command.
```

## CLI Quick Reference

| Command | Purpose |
| --- | --- |
| `mirros --diagnose` | Check Python, browser, and USB availability without starting a stream. |
| `mirros --probe-displays [N]` | Experimental USB display inventory (`1`–`120` samples, default `1`). Run separately over USB (optional `--udid`). |
| `mirros --port <port>` | Start the local HTTP server on a specific TCP port (default: `8080` or next available). |
| `mirros --mcp [--port <port>]` | Start the optional local MCP stdio server targeting `http://127.0.0.1:<port>`. |
| `mirros --version` | Print installed MirrOS version and exit. |

> Inside the MirrOS UI, **System Doctor** exposes the same environment readiness checks as `mirros_doctor` and `mirros --diagnose`.

## Common Fixes

### USB (`usbmuxd` / Apple Mobile Device Service)

- **Windows**: USB requires **Apple Mobile Device Service** (listening on `127.0.0.1:27015`).
  - Install via `winget install Apple.AppleDevices` or from the Microsoft Store (*Apple Devices*).
  - If already installed but stopped, open an elevated PowerShell prompt or `services.msc` and start **Apple Mobile Device Service**.
  - `scripts/install.ps1` checks this automatically without requesting administrator elevation.
- **Linux**: Ensure `usbmuxd` is installed and running:
  ```bash
  sudo systemctl status usbmuxd
  sudo systemctl enable --now usbmuxd
  ```
- **iPhone**: Unlock the device, unplug/replug the cable (prefer a direct USB port over an unpowered hub), and tap **Trust This Computer**.

### Wi-Fi Pairing & Discovery

- Confirm the iPhone and PC are on the **same local network/subnet** (guest Wi-Fi and client isolation block discovery).
- Complete the initial **USB pairing** and trust prompt before switching to Wi-Fi.
- Check local firewall rules if HTTP/mDNS traffic between PC and iPhone is dropped.

### Linux Wayland & Browser Notes

- Prefer Chromium, Brave, or Edge (`mirros --browser chromium`) if the default browser lacks required media/window features.
- On Wayland, if floating/always-on-top window placement behaves unexpectedly, try launching the full Studio panel with `mirros --studio` or use your compositor's window rules for the MirrOS window.

### MCP Connection Errors

- **`MirrOS local server unreachable`**: Start `mirros` (or `mirros --port <port>`) before calling MCP tools.
- **`401` / `403` from local HTTP endpoints**: Set `MIRROS_SESSION_COOKIE` to the active `mirros_session` cookie token (see [MCP.md](MCP.md)).
- **`Action cancelled: iPhone is locked...`**: Unlock the iPhone manually; this fail-closed safety gate is intentional.

## Related Documentation

- [MirrOS Local MCP Server](MCP.md)
- [Usage Guide](USAGE.md) / [Guía de Uso (ES)](USO.md)
- [Compatibility](COMPATIBILITY.md) / [Compatibilidad (ES)](COMPATIBILIDAD.md)
