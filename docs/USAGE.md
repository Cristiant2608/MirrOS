# Usage Guide

[Versión en español (USO.md)](USO.md)

MirrOS lets you mirror, record, and control your iPhone over USB or local Wi-Fi from Windows or Linux without jailbreak or App Store companion apps.

![MirrOS Desktop Studio interactive demo](screenshots/mirros-demo.gif)

> *All screenshots and animated previews in this guide use a simulated iPhone screen and contain no personal device data.*

## Requirements

- **PC:** Windows 10/11 or Linux (x86_64) with USB data access (`usbmuxd` on Linux, Apple Devices or iTunes USB driver on Windows).
- **iPhone:** iOS 17 or newer, unlocked over a data-capable USB cable, with **Developer Mode** enabled (`Settings → Privacy & Security → Developer Mode`).
- **Source setup:** Chromium / Microsoft Edge / Chrome (or Electron via `pnpm start`) plus Python 3.10+.

## Desktop updates

Open **Help → Updates** to check the installed version. Download the update, stop any recording and choose **Restart and update** after verification. Restarting disconnects your iPhone. If you quit before installing, MirrOS checks the download against the latest GitHub release before reusing it.

- Keep your portable EXE or AppImage in a writable folder. The previous copy is saved with the `.mirros-previous` suffix.
- On Linux, accepting an update through the `setup.sh` launcher switches it to the official AppImage in `~/.local/opt/mirros/MirrOS.AppImage`. Use `pnpm start` for development.
- For system packages, use your package manager or open the official downloads and install the package for your distribution.

## First-Time USB Setup

1. Connect your iPhone to your PC with a USB data cable.
2. Unlock the iPhone and tap **Trust** when prompted.
3. Enable **Developer Mode** under `Settings → Privacy & Security → Developer Mode` and restart the phone if requested.
4. Launch **MirrOS** (desktop app or `mirros` CLI). On first connection, MirrOS automatically mounts the iOS Developer Disk Image (DDI) over USB.

## Connect over local Wi-Fi

Choose **Enable Wi-Fi** over USB and keep both devices on the same LAN. Unplug the unlocked iPhone and choose Wi-Fi. If the phone is missing, open **Connections** and search again. You can also enter the local IP address of a previously paired iPhone. Guest networks may block communication between devices.

The status button opens **Connections** in Studio and floating mode. By default USB connects automatically and Wi-Fi requires your approval. When you plug the same iPhone back in, choose to stay on Wi-Fi or switch to USB. You can remember the decision for this phone and change it later. Disconnect pauses automatic retries. Forgetting clears local settings and disables automatic connections while preserving iOS pairing.

Camera preview uses screenshots and may be slower than regular video on Wi-Fi. Use USB for lower latency.

## Desktop & Floating UI (`v1.6.0`)

MirrOS opens directly in a **compact floating phone window** with a collapsible side control rail so you can keep your iPhone beside an editor, browser, or terminal:

![Floating borderless phone workflow over desktop editor and terminal](screenshots/floating-usage.gif)

![Floating phone pinned side-by-side in a developer workspace](screenshots/desktop-workflow.png)

- **Top titlebar:** drag handle, device status indicator, minimize/maximize/fullscreen (`F11`), `EN / ES / PT / FR / DE` language switcher, and close button.
- **Docked control rail:** collapse/expand tab, live battery telemetry indicator, Connection button (USB/Wi-Fi + quality dot), and Language switcher (all cleanly off the mirrored phone screen), swipe left/right, Home (`Ctrl+H`), App Switcher (`Ctrl+M`), Control Center, Notification Center, rotate view (`90°`), fit height, open **Studio Panel**, pin always-on-top, PC audio mute, iPhone mute, screenshot (`Ctrl+P`), screen & audio recording (`Ctrl+Shift+R`), camera/microphone live viewfinder toggle, AOD / Standby mode, Wake (`Ctrl+U`), Lock (`Ctrl+L`), and safe disconnect.
- **Linux / Wayland blur note (Hyprland / Omarchy / KDE KWin):** if your compositor blurs transparent Electron windows behind the floating phone, disable blur/shadow for `class: mirros`:
  ```lua
  -- Omarchy / Hyprland Lua (~/.config/hypr/looknfeel.lua)
  o.window({ class = "^[mM]irros$" }, { no_blur = true, no_shadow = true, border_size = 0, tag = "-default-opacity", opacity = "1 1" })
  ```
  ```ini
  # Standard Hyprland .conf
  windowrule = no_blur on, match:class ^(mirros)$
  windowrule = no_shadow on, match:class ^(mirros)$
  ```
- **Studio Panel:** expands the full sidebar workspace with **Screen**, **Audio**, **Clipboard**, **Appearance** (including all 5 UI languages: `EN`, `ES`, `PT`, `FR`, `DE`), and **Help** tabs (plus the live **Multi-iPhone USB switcher**, **Pro Recording** controls, installed app launcher modal, and one-click private diagnostics export).
- **Drag & Drop onto the iPhone screen:** drop an image file or selected text directly onto the mirrored iPhone preview to send it straight to the iPhone clipboard (then paste in any iOS app).

## Video Decoding & Pro Recording

- **Direct `I420` YUV software decoding:** Automatic mode uses native hardware HEVC whenever supported by your browser. When compatible software mode is active (or forced with `--force-software`), MirrOS streams direct `I420` YUV frames via WebCodecs `VideoFrame` instead of re-encoding JPEG, reducing CPU usage and preserving crisp detail across **Economy**, **Balanced**, and **Detail** profiles.
- **Pro Recording (`Screen → Recording`):** Choose your recording **Format** (`Auto`, `WebM`, or `MP4`), **Quality / Bitrate** (**Standard 4 Mbps** or **High 8 Mbps**), and toggle **Include iPhone audio** to mix live USB audio when PC audio is active. Captures run at up to 60 FPS with adaptive audio drift correction (`Ctrl + Shift + R` to start/stop).

## Multi-iPhone USB Switcher & Per-Device Presets

When multiple iPhones are connected over USB, open the **Device** section in Desktop Studio to pick or switch active devices live without restarting or passing `--udid` in the CLI.

MirrOS automatically remembers local per-device (per-UDID) preferences with zero cloud telemetry, including **theme**, **floating window size & bounds**, **physical display mode**, **Auto-Dim on Connect**, and **always-on-top** state.

## Auto-Dim Physical Screen (0% Brightness + Reduce White Point via iOS Shortcuts)

Apple's USB `CoreDevice` transport does not expose a native API to power off the OLED panel completely while keeping touch input and screen capture alive. As an opt-in alternative, MirrOS supports **Auto-Dim Physical Screen**, which dims your iPhone to **0% brightness + Reduce White Point** while keeping the mirrored PC video at **100% brightness**, and automatically restores brightness before closing the USB tunnel on disconnect.

The iPhone returns to the Home Screen to open Search and run each shortcut.

### 1. Create Two iOS Shortcuts on Your iPhone

Open Apple's **Shortcuts** app and create two shortcuts (default names below — you can also customize both names in Studio):

1. **`MirrOS Dim`**
   - **Set Brightness** → `0%`
   - **Set White Point** → `Turn On`
2. **`MirrOS Restore`**
   - **Set White Point** → `Turn Off`
   - **Set Brightness** → your preferred normal level (for example, `50%`)

### 2. Enable Auto-Dim in MirrOS

In Desktop Studio, go to **Screen → Physical Display Mode** and enable **Auto-Dim on Connect**. You can edit and save custom **Dim** and **Restore** shortcut names right in that section, trigger dim/restore manually, or toggle OLED dimming anytime with **`Ctrl + Shift + D`**. MirrOS runs your dim shortcut once connected and triggers restore cleanly during safe disconnect (`/session/end`).

### 3. Optional Safety Automation for Sudden Cable Unplugs

With **Restore on disconnect** enabled, use **Disconnect** before unplugging. If the cable comes out first, MirrOS tries once to send the restore shortcut over an authenticated Wi-Fi connection to the same iPhone, without opening a video stream. This recovery is separate from Wi-Fi auto-connect. If the phone is offline, MirrOS remembers the pending shortcut and retries at the next connection before dimming again.

Keep the iPhone unlocked. MirrOS can send the shortcut through Home Screen search, but cannot read the resulting physical brightness. If it stays dim, run **MirrOS Restore** directly in Shortcuts. For a backup that also works without a network, create an automation on your iPhone. It runs whenever you unplug a charger, even outside MirrOS.

1. Open **Shortcuts → Automation → +** on your iPhone.
2. Choose **Charger** → **Is Disconnected** → **Run Immediately**.
3. Select the **`MirrOS Restore`** shortcut.

| Mode / Tab | Preview |
| :--- | :--- |
| **Studio Workspace** | ![MirrOS Studio Screen View](screenshots/pantalla.png) |
| **Floating Side Rail** | ![Floating phone with expanded controls](screenshots/telefono-flotante.png) |
| **Landscape Floating Mode** | ![Landscape floating phone view](screenshots/telefono-horizontal.png) |
| **Real-Time USB Audio** | ![MirrOS Audio settings tab](screenshots/audio.png) |
| **Clipboard Sync** | ![MirrOS Clipboard transfer tab](screenshots/portapapeles.png) |
| **Appearance, Themes & Languages** | ![MirrOS Appearance and language settings](screenshots/apariencia.png) |

## Keyboard & Mouse Shortcuts

| Action | Shortcut / Input |
| :--- | :--- |
| Tap | Left click on phone screen |
| Swipe / Drag | Click and drag |
| Scroll | Mouse wheel |
| Go Home | Right click or `Ctrl + H` |
| App Switcher | `Ctrl + M` |
| Wake iPhone | `Ctrl + U` |
| Lock / Standby | `Ctrl + L` |
| Save Screenshot (PNG) | `Ctrl + P` |
| Start / Stop Recording (WebM/MP4) | `Ctrl + Shift + R` |
| Dim / Restore OLED Screen | `Ctrl + Shift + D` |
| Fullscreen | `F11` |
| Select All / Cut / Undo (on iPhone) | `Ctrl + A` / `Ctrl + X` / `Ctrl + Z` |
| Send Image or Text via Drag & Drop | Drop an image or text onto the iPhone screen |
| Clipboard Sync | Standard copy & paste over focused phone view (or manual sync buttons in Studio) |

## Command-Line Interface (`mirros` / `ios-scrcpy`)

```bash
# Default compact floating view (English UI)
mirros

# Open directly in full Studio layout
mirros --studio

# Launch UI in a specific language (en, es, pt, fr, de)
mirros --lang es

# Enable PCM audio streaming on startup
mirros --audio

# Force direct I420 YUV software decoding fallback (recommended on Linux without HEVC hardware support)
mirros --force-software --video-quality balanced

# Enable Wi-Fi connections while the trusted iPhone is connected over USB
mirros --enable-wifi

# Attempt discovery on the same local network after unplugging the cable
mirros --wifi

# Specify iPhone UDID, port, or browser executable
mirros --udid <UDID> --port 8080 --browser chromium

# Installed app helpers & diagnostics
mirros --list-apps
mirros --app-switcher
mirros --launch-app com.apple.Preferences
mirros --diagnose
```

For Linux hardware decode & optimization notes, see [OPTIMIZACION.md](OPTIMIZACION.md).
