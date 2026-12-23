<p align="center">
  <img src="docs/screenshots/mirros-logo.png" width="112" height="112" alt="MirrOS Logo" />
</p>

<h1 align="center">MirrOS</h1>

<p align="center">
  <strong>Wireless Wi-Fi &amp; USB iPhone Screen Mirroring, Audio, 60 FPS Recording &amp; HID Control</strong><br />
  <em>The open-source <code>scrcpy</code> for iOS 17.4–27 to mirror &amp; control iPhone from PC (Windows, Linux, and Android) — no Mac, no root, no jailbreak.</em>
</p>

<p align="center">
  <strong>🇺🇸 English</strong> ·
  <strong><a href="README.es.md">🇪🇸 Español</a></strong> ·
  <strong><a href="ANDROID_PORT.md">🤖 Android Port</a></strong> ·
  <strong><a href="https://cristiant2608.github.io/MirrOS/">🌐 Website</a></strong> ·
  <strong><a href="https://github.com/Cristiant2608/MirrOS/releases/latest">⬇️ Download v1.7.1</a></strong> ·
  <strong><a href="https://github.com/Cristiant2608/MirrOS/discussions">💬 Discussions</a></strong>
</p>

<p align="center">
  <a href="https://github.com/Cristiant2608/MirrOS/releases/latest"><img src="https://img.shields.io/github/v/release/Cristiant2608/MirrOS?label=release&color=5269c4" alt="Latest Release" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/releases"><img src="https://img.shields.io/github/downloads/Cristiant2608/MirrOS/total?label=downloads&color=247454" alt="Downloads" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/actions/workflows/packages.yml"><img src="https://github.com/Cristiant2608/MirrOS/actions/workflows/packages.yml/badge.svg" alt="Desktop Packages CI" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/actions/workflows/android.yml"><img src="https://github.com/Cristiant2608/MirrOS/actions/workflows/android.yml/badge.svg" alt="Android APK CI" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/releases/latest"><img src="https://img.shields.io/badge/platforms-Windows%20x64%20%7C%20Linux%20x64%20%7C%20Android%20ARM64-blue" alt="Platforms" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="License: MIT" /></a>
</p>

**MirrOS** is an open-source **iPhone screen mirroring, real-time audio streaming, 60 FPS screen recording, and HID control** application to **control iPhone from PC (Windows, Linux, and Android ARM64)** — bringing a native **`scrcpy`-like experience to iOS 17.4–27 (iOS 17.4 / 18 / 26 / 27)** over **USB or Wireless local Wi-Fi** without jailbreak, root, or a Mac.

Powered by `pymobiledevice3` and Apple CoreDevice services, MirrOS provides a unified **React + Electron desktop application**, a command-line interface (`mirros` / `ios-scrcpy`), and a **standalone native Android ARM64 app** (`android/`) with an embedded JNI `usbmuxd` (`libusb` + `libplist`), hardware `MediaCodec` HEVC decoding, native AAC-ELD USB audio, and automatic fullscreen landscape rotation over a direct USB-C cable.

> **Platform & Protocol Clarity:** MirrOS runs **natively on Linux (`.AppImage` & `.deb`, both Wayland and X11 with VA-API)**, **Windows 10/11 x64**, and **Android ARM64**. It uses **Apple CoreDevice over USB and local Wi-Fi (RemotePairing)** for 60 FPS video, audio, and HID control — it is **not** Windows-only, **not** AirPlay-only, and does **not** rely on Windows Bluetooth HID or AssistiveTouch cursor emulation.

![MirrOS Desktop Studio interactive demo showing simulated iPhone mirroring, Notes typing, audio, clipboard sync, language switching, and themes](docs/screenshots/mirros-demo.gif)

> *All repository screenshots and animated previews use a generated simulated iPhone display and contain no personal device data. Automated CI checks and physical device validations are tracked in [Compatibility](docs/COMPATIBILITY.md) ([Español](docs/COMPATIBILIDAD.md)).*

### MirrOS in Action

<table>
  <tr>
    <td width="56%" align="center">
      <img src="docs/screenshots/floating-usage.gif" alt="Floating borderless iPhone mirroring over VS Code and terminal, with collapsible sidebar, dark mode, and landscape rotation" /><br />
      <sub><strong>Floating Always-on-Top Workflow</strong> — Compact borderless phone over IDE + terminal, collapsible controls, and instant 90° rotation.</sub>
    </td>
    <td width="44%" align="center">
      <img src="docs/screenshots/desktop-workflow.webp" alt="MirrOS Floating Phone next to code editor and terminal" /><br />
      <sub><strong>Live Side-by-Side Workspace</strong> — Keep your iPhone pinned while coding or testing apps.</sub>
    </td>
  </tr>
</table>

<details open>
<summary><strong>Explore All Interface Views &amp; Modes</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/pantalla.png" alt="MirrOS Desktop Studio in Light theme" /><br />
      <sub><strong>Studio (Light)</strong> — Full mirroring console with live metrics and shortcuts</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/oscuro.webp" alt="MirrOS Desktop Studio in Dark theme" /><br />
      <sub><strong>Studio (Dark)</strong> — Low-glare workspace theme</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/audio.webp" alt="MirrOS Audio controls and AAC-ELD PCM streaming" /><br />
      <sub><strong>Real-Time Audio &amp; Video</strong> — Toggle iPhone USB audio &amp; inspect stream state</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/portapapeles.webp" alt="MirrOS bidirectional clipboard sync tab" /><br />
      <sub><strong>Clipboard &amp; Text Entry</strong> — Paste desktop text straight to iPhone</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/apariencia.webp" alt="MirrOS Appearance themes, pointer, and EN/ES language controls" /><br />
      <sub><strong>Themes, Scale &amp; EN/ES Switcher</strong> — 4 built-in themes + instant UI translation</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-horizontal.webp" alt="MirrOS Floating Phone rotated to horizontal landscape mode" /><br />
      <sub><strong>Landscape Floating Mode</strong> — 90° rotated video &amp; borderless frame</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-flotante.webp" width="230" alt="MirrOS Floating Phone with expanded side control rail" /><br />
      <sub><strong>Floating Controls Expanded</strong> — One-click shortcuts beside the screen</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-guardado.png" width="215" alt="MirrOS Floating Phone with collapsed side rail" /><br />
      <sub><strong>Floating Controls Collapsed</strong> — Minimal pure-screen footprint</sub>
    </td>
  </tr>
</table>

</details>

---

## Key Capabilities

| Feature | Description |
| --- | --- |
| **Wireless Wi-Fi &amp; 60 FPS USB Video** | Mirror over **Wireless local Wi-Fi** (RemotePairing Bonjour + QUIC) or USB on **iOS 17.4–27** with native **HEVC** hardware decoding via Chromium WebCodecs, automatic Linux/VAAPI RVRA resolution-tier padding detection, and **PyAV/FFmpeg software fallback** (`economy`, `balanced`, and `detail` profiles). |
| **Connection Center &amp; Per-Device Presets** | Unified multi-iPhone **USB &amp; Wi-Fi Connection Center** in Desktop Studio: enable wireless mirroring in 1 click, switch cleanly between multiple iPhones or USB/Wi-Fi without CLI `--udid`, and persist local per-UDID presets (theme, floating size/bounds, display mode, auto-dim, and always-on-top). |
| **Silent HID OLED Dimming (&lt;0.6s)** | Dims the physical iPhone OLED screen in **under 0.6 seconds** using standard HID Consumer brightness keys without opening Spotlight or leaving your current app, and automatically restores the exact previous hardware brightness level on disconnect (plus optional Reduce White Point) while keeping your PC stream at 100% brightness. |
| **HID Touch, Edge Gestures &amp; Real iOS App Icons** | Normalized HID touch, long-press hold preservation, proportional mouse-wheel scrolling, 1-click **Control Center**, **Notification Center**, and **App Switcher** gestures, an installed-apps launcher with **real iOS app icons**, plus a customizable in-phone cursor (Arrow, Circle, Dot). |
| **PC Keyboard, iOS Editing &amp; Bidirectional Clipboard** | Type directly on your iPhone from your PC keyboard with native iOS text shortcuts (`Ctrl+A` Select All, `Ctrl+C` Copy, `Ctrl+X` Cut, `Ctrl+V` Paste, `Ctrl+Z` Undo) and bidirectional Unicode text / PNG image clipboard sync. |
| **Live Camera Viewfinder &amp; Mic Isolation** | Direct live camera feed on canvas via DVT Instruments (`GET /camera-frame`) with touch controls and automatic microphone isolation (avoiding Apple CoreDevice error 9022). |
| **Screen &amp; Audio Recording** | Built-in 60 FPS WebM/MP4 screen + audio recorder (`Ctrl+Shift+R` or toolbar button) alongside instant PNG screenshots (`Ctrl+P`). |
| **Real-Time AAC-ELD Audio** | Streams iPhone audio to your PC using an adaptive `AudioWorklet` jitter buffer (120–240 ms) with independent PC and iPhone volume controls. |
| **Floating Phone, Side-Rail Battery &amp; Live Lock / AOD State** | Opens by default in a compact, borderless **Floating Phone** window (`mirros` CLI and Desktop) with a dockable control rail (`right`/`left`/`bottom`), overflow `⋯` menu, interactive side bezel buttons (Volume +/−, Power), Home/App-Switcher bar, floating opacity slider, live battery telemetry, **lock / AOD Standby state** (`Ctrl+L` / `Ctrl+U`), `PasscodeOverlay`, Compact UI / Compact Text density, and 1-click switch to **Studio**. |
| **Diagnostics, Telemetry &amp; Smart Recovery** | Interactive **System Doctor**, live connection quality badge with P95 latency &amp; VFR-accurate stall telemetry, smart Wi-Fi → USB recovery (`recommendConnectionMethod`), abandoned input watchdog, and opt-in localhost bootstrap token (`MIRROS_AUTH_TOKEN=1`). |
| **Power Tools: Launcher, Pinch, Keymap, Files, OCR &amp; GPS** | `Ctrl+K` quick app launcher with favorites, `Ctrl+Wheel` multitouch **Pinch-to-Zoom**, customizable **Touch Keymap** (`WASD`/custom), safe **AFC file transfer** (`/Downloads` &amp; `/DCIM`), in-memory **Screen OCR** (`tesseract`), **GPS simulation** (`DvtProvider`/`LocationSimulation`), scroll-speed cycler, and PC-only audio mode. |
| **Automation, MCP &amp; Optional Engines** | Built-in local **MCP stdio server** (`mirros --mcp`, 13 tools with fail-closed lock-state gate), optional external **AirPlay** runner (`uxplay`), QuickTime USB GStreamer module, Bluetooth HID abstraction, and multi-iPhone session manager. |
| **Live iOS Performance &amp; Accessibility Toggles** | Toggle *Reduce Motion*, *Reduce Transparency*, and *Increase Contrast* live on the iPhone via CoreDevice to prevent hardware encoder resolution drops during animations. |
| **Bilingual Interface (`EN` / `ES`)** | English by default with instant 1-click translation to Spanish in both the Floating Phone bar and Studio toolbar. |
| **Standalone Android ARM64 Support (Direct USB-C)** | Mirror and control an iPhone directly from an Android phone or tablet (Android 8.0+ / ARM64, no root, no PC, no Wi-Fi) with embedded JNI `usbmuxd`, hardware `MediaCodec` HEVC decoding, native AAC-ELD USB audio, direct MP4 recording, and automatic edge-to-edge landscape fullscreen rotation. See [Android Port Guide](ANDROID_PORT.md). |

---

## How MirrOS Compares

| Capability | **MirrOS** | **macOS iPhone Mirroring** | **AirPlay / UxPlay** | **Windows-only GPL tools** |
| --- | --- | --- | --- | --- |
| **Host Platforms** | **Windows, Linux &amp; Android ARM64** | macOS Sequoia+ only | Windows, Linux, macOS | Windows only |
| **License** | **MIT (Free &amp; Open Source)** | Proprietary (Apple) | GPL / Proprietary | GPL / Closed |
| **Full HID Touch &amp; Keyboard Control** | **Yes** (touch, gestures, shortcuts, clipboard) | Yes | No (view-only) | Limited / USB-only |
| **Wireless Wi-Fi + USB** | **Both** (RemotePairing Wi-Fi + USB) | Wi-Fi / Continuity | Wi-Fi only | USB only (typically) |
| **Video, Audio &amp; Recording** | **60 FPS HEVC + AAC-ELD audio + built-in recording** | Video + audio (no built-in recorder) | Video + audio (depends on receiver) | Varies by tool |
| **No Mac &amp; No Jailbreak** | **No Mac, no jailbreak, no iOS app** | Requires Apple Silicon / T2 Mac | No jailbreak | No jailbreak |
| **iOS Version Support** | **iOS 17.4 / 18 / 26 / 27** | iOS 18+ | iOS 9+ | iOS 17+ |

---

## Download Portable Packages (No Python or Node.js Required)

Download the latest self-contained binaries from [GitHub Releases](https://github.com/Cristiant2608/MirrOS/releases/latest):

| File | Platform & Usage |
| --- | --- |
| `Mirros-1.7.1-Windows.exe` | **Windows 10 / 11 (x64) Portable:** download and run the `.exe`. |
| `Mirros-1.7.1-Linux-x64.AppImage` | **Linux (x64) Portable:** make executable (`chmod +x`) and run. |
| `Mirros-1.7.1-Linux-x64.deb` | **Debian / Ubuntu (x64):** install with `sudo apt install ./Mirros-1.7.1-Linux-x64.deb`. |
| `Mirros-1.7.1-Source.zip` | Source code archive from the verified release tag. |
| `SHA256SUMS.txt` | SHA-256 checksums for all release artifacts. |

On Linux:

```bash
chmod +x Mirros-1.7.1-Linux-x64.AppImage
./Mirros-1.7.1-Linux-x64.AppImage
```

---

## Connect over Wi-Fi

1. Connect the unlocked iPhone by USB, trust the computer and enable Developer Mode.
2. In the desktop app, select **Enable Wi-Fi** while connected. Keep both devices on the same local network.
3. Unplug the unlocked iPhone and choose Wi-Fi. If the phone is missing, open **Connections** and search again. You can also enter the local IP address of a previously paired iPhone. Guest networks may block communication between devices.

The desktop app reuses the authenticated network address to start video. Android still requires a direct USB connection.

## System Requirements

1. **Unlocked iPhone**, a **USB data cable**, and **"Trust This Computer"** accepted on the device.
2. **Developer Mode** enabled on the iPhone (*Settings → Privacy & Security → Developer Mode*).
3. **iOS 17.4–27** (including iOS 17.4, iOS 18, iOS 26, and iOS 27) for unprivileged userspace USB and local Wi-Fi tunneling (older iOS 17.0–17.3 versions require an external `tunneld` instance).
4. **USB Driver / Service**:
   - **Windows:** *Apple Mobile Device Service* (installed via Apple Devices or iTunes).
   - **Linux:** `usbmuxd` service running (`sudo systemctl start usbmuxd`). On Wayland, install `wl-clipboard` for cross-app clipboard sharing.
   - **Android (ARM64):** Android 8.0+ (API 26+) device with **USB Host / OTG** support and a **USB-C to USB-C data cable** (no root required — `usbmuxd` is bundled inside the APK). Set Android's USB notification to **"USB controlled by: This device"** (`data_role=host`) if needed.
5. **Internet connection** may be needed on the very first run so `pymobiledevice3` can fetch the matching Apple Developer Disk Image (DDI).

---

## Install from Source (CLI & Development)

### Linux

```bash
git clone https://github.com/Cristiant2608/MirrOS.git
cd MirrOS
./setup.sh
mirros --diagnose
mirros
```

Install system packages according to your distribution:
- **Arch / CachyOS:** `sudo pacman -S --needed usbmuxd chromium wl-clipboard`
- **Debian / Ubuntu:** `sudo apt install usbmuxd chromium wl-clipboard`
- **Fedora:** `sudo dnf install usbmuxd chromium wl-clipboard`

### Windows (PowerShell)

```powershell
.\setup.ps1
.\mirros.cmd --diagnose
.\mirros.cmd
```

Or use the guided PowerShell installer `scripts/install.ps1`. Both setup scripts use [`uv`](https://docs.astral.sh/uv/) automatically when available (with `pip` fallback) to create `.venv` and validate package dependencies. The `ios-scrcpy` alias is installed alongside `mirros`.

### Running the Desktop Studio from Source

```bash
pnpm install
node node_modules/electron/install.js
pnpm run build
pnpm start
```

To build standalone distributables locally:
- **Linux AppImage:** `./build-linux.sh` → outputs to `dist/linux/`
- **Windows Portable EXE:** `./build-windows.ps1` → outputs to `dist/windows/`

### Building the Android App (ARM64 APK) from Source

Requires JDK 17/21, Android SDK (`compileSdk 36`, NDK `27.1.12297006`, CMake `3.22.1`), and Python 3.12 (used at build time by Chaquopy):

```bash
cd android
./gradlew :app:assembleDebug --no-daemon
# Output: android/app/build/outputs/apk/debug/app-debug.apk
```

On Windows PowerShell use `.\gradlew.bat :app:assembleDebug --no-daemon`. Full architecture, USB-C setup, hardware test results, and known limitations are documented in [ANDROID_PORT.md](ANDROID_PORT.md) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## Command-Line Interface (`mirros` / `ios-scrcpy`)

| Option | Behavior |
| --- | --- |
| `--diagnose` | Checks Python environment, PyAV decoder, browser, and USB detection without starting a stream (redacts UDIDs and private paths). |
| `--probe-displays [N]` | Experimental USB diagnostic. Lists displays and reports changes over 1–120 samples (default 1). Requires a paired iPhone. No screen capture or input. |
| `--version` | Prints the installed MirrOS version. |
| `--udid UDID` | Selects a specific iPhone by UDID (required when multiple devices are connected). |
| `--port PORT` | Binds the local server (`127.0.0.1`) to a specific port (`1–65535`); defaults to the first free port from `8080`. |
| `--browser PATH` | Launches a specific Chromium-based browser binary. |
| `--audio` / `--no-audio` | Enables or disables initial audio streaming in the browser viewer (disabled by default in CLI). |
| `--force-software` | Forces software video decoding (MJPEG via PyAV) instead of WebCodecs HEVC. |
| `--video-quality {economy,balanced,detail}` | Sets the software video profile (`economy`: 20 FPS / 960px, `balanced`: 28 FPS / 1280px, `detail`: 30 FPS / 1568px). |
| `--app-switcher` | Triggers the iOS App Switcher (background multitasking) on an active session. |
| `--list-apps` | Lists user-installed applications on the USB-connected iPhone in the terminal. |
| `--floating` / `--studio` | Opens the compact floating phone view (default) or the full Studio panel (`--studio`). |
| `--lang {en,es}` | Sets initial UI language (`en` English default, or `es` Spanish). |
| `--mcp` | Starts the local MCP stdio server (13 tools with fail-closed lock-state gate) for automation and AI agents. |
| `--no-userspace` | Uses an external tunnel instead of the built-in userspace tunnel. |

---

## Keyboard Shortcuts (Viewer Focused)

| Action | Shortcut |
| --- | --- |
| Home Screen | `Ctrl + H` or Right-Click |
| Quick App Launcher (with Favorites) | `Ctrl + K` |
| Multitouch Pinch-to-Zoom | `Ctrl + Wheel` |
| App Switcher (Multitasking) | `Ctrl + M` or `Ctrl + Tab` |
| Copy from iPhone to PC | `Ctrl + C` |
| Cut / Select All / Undo in iOS | `Ctrl + X` / `Ctrl + A` / `Ctrl + Z` |
| Paste from PC to iPhone | `Ctrl + V` |
| Start / Stop Screen Recording | `Ctrl + Shift + R` |
| Save PNG Screenshot | `Ctrl + P` |
| Toggle Fullscreen | `F11` |
| Lock iPhone / AOD Standby | `Ctrl + L` |
| Wake & Unlock Gesture | `Ctrl + U` |
| iPhone Volume Down / Up | `Ctrl + [` / `Ctrl + ]` |
| Invoke Siri | `Ctrl + S` |

---

## Troubleshooting (Symptom → Fix)

| Symptom | Fix |
| --- | --- |
| **"Connect your iPhone via USB" persists** | Use a data-capable USB cable (not charge-only). On Windows, ensure *Apple Mobile Device Service* (via Apple Devices or iTunes) is running. On Linux, run `sudo systemctl enable --now usbmuxd`. |
| **"Unlock your iPhone and tap Trust"** | Keep the iPhone unlocked while plugged in, tap **Trust This Computer**, and enter your passcode. |
| **Developer Mode missing in Settings** | Run `mirros` once while connected via USB to trigger the reveal flag, then open *Settings → Privacy &amp; Security → Developer Mode*. |
| **Wi-Fi iPhone not found after unplugging** | Keep both devices on the same local (non-guest) LAN, open **Connection Center → Search Again**, or enter the paired iPhone's local IP manually. |
| **CoreDevice Error `9022` (Camera / Mic active)** | Normal iOS restriction while camera/mic is open; MirrOS automatically switches to the **DVT Live Viewfinder** and resumes 60 FPS mirroring when you leave the camera. |
| **Black screen in AOD / Standby or low FPS on Linux** | Press **Wake (`Ctrl + U`)** to exit Standby. On Linux GPUs without VA-API HEVC decode, run `mirros --force-software --video-quality balanced`. |
| **Android USB-C shows no device** | Use a USB-C to USB-C data cable and set Android's USB notification to **"USB controlled by: This device"** (`data_role=host`). |

---

## Frequently Asked Questions (FAQ)

### Can I mirror and control my iPhone on Linux, Windows, or Android without a Mac?
Yes. MirrOS uses iOS 17.4–27 CoreDevice services over local Wi-Fi or a standard USB data cable via `pymobiledevice3`, providing full screen mirroring, audio playback, and HID touch/mouse/keyboard control on Linux, Windows, and Android ARM64 tablets/phones (with no root or PC required on Android).

### Does MirrOS require Jailbreak or a paid Apple Developer account?
No. You only need to enable **Developer Mode** in *Settings → Privacy & Security → Developer Mode* on your iPhone and tap **"Trust This Computer"** when connecting over USB.

### How do I switch the interface language between English and Spanish?
MirrOS starts in **English (`EN`)** by default. Click the **`🇺🇸 EN` / `🇪🇸 ES`** button in the Studio top toolbar, the **Languages** icon in the Floating Phone sidebar, or select your language under **Appearance → Language / Idioma**.

---

## Documentation & Project Links

- [🇪🇸 Documentación principal en Español (README.es.md)](README.es.md)
- [🤖 Android ARM64 Port Guide (ANDROID_PORT.md)](ANDROID_PORT.md)
- [Usage Guide](docs/USAGE.md) ([Español](docs/USO.md))
- [Architecture Overview](docs/ARCHITECTURE.md) ([Español](docs/ARQUITECTURA.md))
- [Compatibility & Troubleshooting](docs/COMPATIBILITY.md) ([Español](docs/COMPATIBILIDAD.md))
- [Releases & Update Security](docs/RELEASES.md) ([Español](docs/ACTUALIZACIONES.md))
- [Performance & Linux Hardware Decode Notes](docs/OPTIMIZACION.md)
- [Product & Engineering Roadmap](docs/ROADMAP.md)
- [Contributing Guidelines](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)
- [Changelog](CHANGELOG.md)
- [Third-Party Licenses (Android Port)](THIRD_PARTY_LICENSES.md)

MirrOS is released under the [MIT License](LICENSE). Third-party dependencies retain their own licenses; see [NOTICE](desktop/NOTICE.txt) and [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## ⭐ Support & Star History

If **MirrOS** helps you mirror and control your iPhone on Linux or Windows, please consider giving the repository a **⭐ Star** on [GitHub](https://github.com/Cristiant2608/MirrOS) — it helps other Linux and Windows users discover the project!
