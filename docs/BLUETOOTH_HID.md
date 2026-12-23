# Bluetooth HID Fallback

MirrOS uses **Apple CoreDevice** over USB or Wi-Fi as its primary control path. **Bluetooth HID** is an optional fallback for view-only mirror transports (such as AirPlay or USB QuickTime) when CoreDevice HID control is unavailable.

> [!NOTE]
> Implementation files: [bluetooth_hid.py](../src/mirros/bluetooth_hid.py), [adapter_http_bluetooth.py](../src/mirros/adapter_http_bluetooth.py), and [BluetoothHidCard.jsx](../frontend/src/components/BluetoothHidCard.jsx).

---

## When to Use Bluetooth HID vs. CoreDevice

The desktop connection policy ([connection-policy.cjs](../desktop/connection-policy.cjs)) ranks connection methods in this order:

1. `coredevice-usb` — **Primary (recommended).** Lowest latency, absolute touch, keyboard, and full device controls.
2. `coredevice-wifi` — **Primary wireless.** Same CoreDevice capabilities over local Wi-Fi.
3. `airplay-bluetooth` — **Fallback.** AirPlay video paired with Bluetooth HID relative pointer/keyboard.
4. `usb-quicktime-bluetooth` — **Fallback.** USB QuickTime video paired with Bluetooth HID relative pointer/keyboard.
5. `airplay-view` / `usb-quicktime-view` — View-only modes (no control channel).

Use Bluetooth HID only when CoreDevice HID is unavailable or intentionally disabled. For normal mirroring and control, see [USAGE.md](USAGE.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Linux BlueZ Pairing & iOS AssistiveTouch Calibration

### 1. Pair the iPhone with BlueZ (Linux)

Ensure the Bluetooth daemon is running and `bluetoothctl` is installed (`bluez` / `bluez-utils`), then pair and trust the iPhone:

```bash
bluetoothctl
[bluetooth]# power on
[bluetooth]# agent on
[bluetooth]# default-agent
[bluetooth]# scan on
# Wait for your iPhone to appear, note its address <MAC>
[bluetooth]# pair <MAC>
[bluetooth]# trust <MAC>
[bluetooth]# connect <MAC>
[bluetooth]# scan off
[bluetooth]# exit
```

Confirm the iPhone appears in BlueZ's paired list:

```bash
bluetoothctl devices Paired
```

### 2. Enable and Calibrate AssistiveTouch on iOS

1. Open **Settings → Accessibility → Touch → AssistiveTouch** and toggle **AssistiveTouch** **On**.
2. Optionally adjust **Pointer Control / Tracking Sensitivity** so relative cursor motion feels comfortable.
3. Keep the iPhone unlocked on the screen you want to control.

### 3. Connect in MirrOS

1. Open the **Bluetooth HID (Optional Fallback)** card in the inspector.
2. Click **Refresh** to query `/bluetooth/status?devices=1`.
3. Select the paired iPhone from the dropdown and click **Connect BT HID**.
4. Once the pointer responds as expected, check **AssistiveTouch pointer calibrated** (calls `POST /bluetooth/calibrate`).

---

## HTTP API Endpoints (`/bluetooth/*`)

All 6 endpoints are listed in `MIRROS_ROUTES` ([adapter_http.py](../src/mirros/adapter_http.py)), dispatched to [adapter_http_bluetooth.py](../src/mirros/adapter_http_bluetooth.py), and allowlisted in the desktop proxy ([main.cjs](../desktop/main.cjs)).

| Method | Path | Request Body / Query | Response (`200 OK`) | Errors |
| --- | --- | --- | --- | --- |
| `GET` | `/bluetooth/status` | Optional `?devices=1` (`true`/`yes`) | Backend readiness, `mode` (`coredevice` \| `bluetooth`), `connected`, `pairedDevice`, `assistiveTouchCalibrated`, `transportReady`, `l2capSupported`, `lastError`, and (when requested) redacted `pairedDevices` | — |
| `POST` | `/bluetooth/connect` | `{ "deviceName": string, "deviceId"?: string, "assistiveTouchCalibrated"?: bool }` | Updated status snapshot (`mode: "bluetooth"`) | `400` invalid input, `503` backend/device/L2CAP error |
| `POST` | `/bluetooth/disconnect` | `{ "forget"?: bool }` (optional) | Updated status snapshot (`mode: "coredevice"`); sends all-zero mouse & keyboard release reports before closing | — |
| `POST` | `/bluetooth/calibrate` | `{ "calibrated": bool }` | Updated status snapshot | `400` if `calibrated` is not a boolean |
| `POST` | `/bluetooth/mouse` | `{ "buttons"?: int, "dx"?: number, "dy"?: number, "wheel"?: number }` | `{ "status": "ok", "bytes": 4 }` | `400` invalid/non-finite value, `503` not connected or send failure |
| `POST` | `/bluetooth/keyboard` | `{ "modifiers"?: int, "usages"?: int[] }` | `{ "status": "ok", "bytes": 8 }` | `400` invalid usage/mask, `503` not connected or send failure |

> [!TIP]
> All `GET` and `POST` responses include `Cache-Control: no-store`. Disconnecting always attempts to transmit zeroed mouse and keyboard release reports before closing the L2CAP sockets so no button or key remains stuck.

### Report Encoding & L2CAP Framing

- **Transport (Linux):** `BluezL2capTransport` opens `AF_BLUETOOTH` / `SOCK_SEQPACKET` / `BTPROTO_L2CAP` sockets on PSM `0x0011` (control) and PSM `0x0013` (interrupt) with a 2-second timeout.
- **HIDP prefix:** `0xA1` (`DATA | INPUT`) followed by report ID:
  - `0x01` (mouse): 4-byte boot protocol (`<Bbbb`), `buttons` masked to `0x07`, `dx`/`dy`/`wheel` clamped to `-127..127`.
  - `0x02` (keyboard): 8-byte boot protocol (`<BB6B`), `modifiers` masked to `0xFF`, up to 6 unique non-zero HID usage IDs (`0x01..0xFF`), zero-padded.

### MAC Redaction Privacy Guarantee

MirrOS **never returns raw Bluetooth MAC addresses or raw controller names** from any API endpoint or backend helper:

- `list_paired_bluetooth_devices()` hashes each paired address with SHA-256 (uppercase UTF-8) and exposes only an opaque ID formatted as `dev-<8-hex-chars>` alongside the display name (`{ "id": "dev-xxxxxxxx", "name": "..." }`).
- `detect_bluetooth_hid_backend()` checks `bluetoothctl list` output only for a controller match and returns a boolean `adapterPresent`.
- `_resolve_paired_address()` maps an opaque `deviceId` or `deviceName` back to the MAC strictly in memory on the host when opening the L2CAP socket.

---

## Current Limitations

- **No live Windows WinRT BLE transport yet:** On Windows 10+, `detect_bluetooth_hid_backend()` reports `backend: "winrt-ble"` and `available: true`, but only Linux `BluezL2capTransport` is implemented as a live socket transport. On Windows, `get_bluetooth_session()` creates the session with `transport=None`, so connect/report calls operate on controller state and report encoding without transmitting live BLE packets.
- **Paired device enumeration is Linux-only:** `list_paired_bluetooth_devices()` returns `[]` outside Linux.
- **iOS AssistiveTouch required:** Relative mouse pointer input via Bluetooth HID requires AssistiveTouch enabled on the iPhone.
- **Platform support:** Non-Linux, non-Windows hosts report `backend: "unsupported"` and `available: false`.

### Hardware Validation Checklist

Automated unit tests cover report encoding, delta clamping, MAC redaction, disconnect zero-release, backend detection, and HTTP routing. End-to-end physical hardware checks remain **pending**:

- [ ] Linux BlueZ L2CAP pairing and live cursor movement on physical iPhone (AssistiveTouch enabled) — **pending**
- [ ] Keyboard modifier + key input (including multi-key rollover up to 6 keys) on physical iPhone — **pending**
- [ ] Disconnect/reconnect zero-release verification (no stuck mouse button or modifier key) — **pending**
- [ ] AirPlay + Bluetooth HID and USB QuickTime + Bluetooth HID end-to-end latency check — **pending**
- [ ] Windows WinRT BLE HID live transport implementation and hardware validation — **not yet implemented**

---

## Troubleshooting

| Symptom / `reason` | Cause | Fix |
| --- | --- | --- |
| `bluetoothctl_missing` | `bluetoothctl` is not in `PATH`. | Install BlueZ (`sudo apt install bluez`, `sudo dnf install bluez`, or `sudo pacman -S bluez-utils`). |
| `no_bluetooth_adapter` | `bluetoothctl list` returned no controller. | Check `sudo systemctl status bluetooth`, `rfkill list bluetooth`, and verify the USB/internal BT adapter is enabled. |
| `bluetoothctl_timeout` / `bluetoothctl_failed` / `bluez_unavailable` | BlueZ daemon hung, exited non-zero, or is stopped. | Restart the service (`sudo systemctl restart bluetooth`) and retry `bluetoothctl list`. |
| `paired_device_not_found` | Provided `deviceId` or `deviceName` does not match `bluetoothctl devices Paired`. | Click **Refresh** to reload paired devices; confirm the iPhone is paired (not just scanned). |
| `Failed to open BlueZ L2CAP HID channel (...)` | Permission error, adapter busy, or iPhone rejected PSM `0x11`/`0x13`. | Verify the iPhone is unlocked, paired, and trusted; check whether another host/process holds the HID connection; ensure the running user has BlueZ/L2CAP permissions (e.g. `bluetooth` group or `CAP_NET_BIND_SERVICE` if required by your kernel/BlueZ policy). |
| Cursor does not move on iPhone | AssistiveTouch is disabled or calibration is off. | Enable **Settings → Accessibility → Touch → AssistiveTouch** and re-check **AssistiveTouch pointer calibrated**. |
