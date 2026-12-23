# MirrOS — GEO & Outreach Playbook

Factual, ready-to-paste copy and metadata recommendations for improving MirrOS discoverability across GitHub, search engines, LLM/GEO indexes, and developer communities.

All claims below match [`docs/llms.txt`](llms.txt) and [`package.json`](../package.json) (v1.7.1, MIT).

---

## 1. GitHub About Metadata

> **Note:** This section is a recommendation only. No GitHub repository settings were mutated automatically.

### Current Live Metadata (`Cristiant2608/MirrOS`)

- **Homepage:** `https://cristiant2608.github.io/MirrOS/`
- **Description:** `Open-source iPhone screen mirroring, real-time audio, 60 FPS recording & HID control over USB or Wireless Wi-Fi for Linux, Windows & Android (scrcpy for iOS 17.4+)`
- **Current Topics (20/20 max):** `airplay`, `desktop-app`, `electron`, `hevc`, `ios`, `iphone`, `iphone-mirroring`, `linux`, `open-source`, `pymobiledevice3`, `python`, `react`, `remote-control`, `remote-desktop`, `scrcpy`, `screen-mirroring`, `screen-sharing`, `usb`, `webcodecs`, `windows`

### Recommended Description

```text
Open-source iPhone mirroring, audio, 60 FPS recording & HID control via CoreDevice (USB & Wi-Fi) for Linux (Wayland/X11), Windows & Android. No Mac or jailbreak.
```

*(158 characters; removes any ambiguity about CoreDevice transport and native Linux Wayland/X11 + Android support.)*

### Recommended Topics (20/20 GitHub limit)

GitHub allows a maximum of **20** repository topics. Add the 6 missing high-signal topics (`wayland`, `x11`, `wifi`, `android`, `mcp`, `coredevice`) by dropping 6 lower-signal or misleading ones (`airplay`, `desktop-app`, `open-source`, `react`, `remote-desktop`, `screen-sharing`):

**Keep (14):**
`linux`, `windows`, `ios`, `iphone`, `iphone-mirroring`, `scrcpy`, `screen-mirroring`, `remote-control`, `usb`, `pymobiledevice3`, `python`, `electron`, `hevc`, `webcodecs`

**Add (6):**
`wayland`, `x11`, `wifi`, `android`, `mcp`, `coredevice`

**Optional command for the maintainer to run when ready:**

```bash
gh repo edit Cristiant2608/MirrOS \
  --description "Open-source iPhone mirroring, audio, 60 FPS recording & HID control via CoreDevice (USB & Wi-Fi) for Linux (Wayland/X11), Windows & Android. No Mac or jailbreak." \
  --remove-topic "airplay,desktop-app,open-source,react,remote-desktop,screen-sharing" \
  --add-topic "wayland,x11,wifi,android,mcp,coredevice"
```

---

## 2. Ready-to-Paste Factual Blurbs

Every blurb reflects the canonical facts in [`docs/llms.txt`](llms.txt):
- Native on **Linux x64** (`.AppImage`/`.deb`, Wayland & X11), **Windows 10/11 x64** (portable `.exe`), and **Android 8.0+ ARM64** (standalone `.apk`).
- Uses **Apple CoreDevice** userspace services (`pymobiledevice3`) over **USB (`usbmuxd`)** and **local Wi-Fi (`RemotePairing`)**.
- **NOT** Windows-only, **NOT** AirPlay-only, **NOT** dependent on Bluetooth HID or AssistiveTouch, and requires **no Mac, root, jailbreak, or third-party iOS app**.

### AlternativeTo

- **Name:** MirrOS
- **Website:** `https://cristiant2608.github.io/MirrOS/`
- **Source / Downloads:** `https://github.com/Cristiant2608/MirrOS`
- **License:** Open Source (MIT)
- **Platforms:** Linux (AppImage, deb — Wayland & X11), Windows (10/11 portable exe), Android (ARM64 APK)
- **Tags:** `scrcpy`, `iphone-mirroring`, `ios`, `screen-mirroring`, `remote-control`, `coredevice`, `linux`, `wayland`, `x11`, `wifi`, `android`, `mcp`
- **Description:**

```text
MirrOS is an open-source (MIT) iPhone screen mirroring, real-time audio, 60 FPS recording, and HID touch/keyboard control app for Linux (Wayland & X11), Windows, and Android (ARM64) supporting iOS 17.4–27. Unlike AirPlay-only receivers or Windows Bluetooth HID workarounds, MirrOS uses Apple CoreDevice userspace services (via pymobiledevice3) over USB (usbmuxd) and local Wi-Fi (RemotePairing) — with no Mac, jailbreak, root, or third-party iOS app required. Features include hardware-accelerated HEVC decoding (VA-API / WebCodecs / MediaCodec with PyAV fallback), AAC-ELD audio streaming, 60 FPS WebM/MP4 recording, multi-touch and edge gestures, bidirectional clipboard sync, silent HID OLED dimming, real app icon launcher, GPS simulation, safe AFC file transfer (/Downloads & /DCIM), in-memory OCR (tesseract), and a local stdio MCP server (mirros --mcp).
```

### Show HN

- **Title:** `Show HN: MirrOS – Open-source scrcpy for iOS 17.4–27 on Linux, Windows, and Android`
- **Text:**

```text
Hi HN,

I built MirrOS (MIT), an open-source iPhone screen mirroring, audio, 60 FPS recording, and HID control app for Linux (Wayland & X11), Windows 10/11, and Android (ARM64).

A few technical clarifications up front because iOS mirroring tools on non-Mac platforms are easy to conflate:
- It is not Windows-only: Linux ships as .AppImage and .deb (Wayland and X11, tested on CachyOS/Arch, Ubuntu, Debian, and Fedora), and Android has a standalone ARM64 APK with an embedded JNI usbmuxd (libusb + libplist) and MediaCodec HEVC decoding.
- It is not AirPlay-only: primary video, audio, and input run over Apple CoreDevice userspace services via pymobiledevice3 over USB (usbmuxd) or local Wi-Fi (RemotePairing), with 1-click Wi-Fi enablement after initial USB pairing.
- It does not use Bluetooth HID or AssistiveTouch: touch, multi-touch pinch-to-zoom, swipe/edge gestures, and keyboard input with iOS shortcuts go directly over CoreDevice HID.

Other details:
- 60 FPS HEVC streaming with hardware decoding (VA-API / WebCodecs / MediaCodec) and PyAV software fallback
- Real-time AAC-ELD audio via AudioWorklet + built-in 60 FPS WebM/MP4 recording
- Bidirectional clipboard sync, silent HID OLED dimming (0x0C/0x0070) with brightness restoration on disconnect
- Real iOS app icon launcher (IconService), live lock/AOD state, GPS simulation (DvtProvider), safe AFC file transfer (/Downloads & /DCIM), in-memory OCR (tesseract), and a local stdio MCP server (`mirros --mcp`)
- Tested on physical hardware with iOS 17.4–27 (including iPhone 15 Pro on iOS 27.4)

No Mac, jailbreak, root, paid Apple Developer account, or companion iOS app required.

Repo: https://github.com/Cristiant2608/MirrOS
Docs & downloads: https://cristiant2608.github.io/MirrOS/
```

### Reddit — `r/linux`

- **Title:** `MirrOS (MIT): open-source iPhone mirroring, audio & HID control on Linux (Wayland & X11) via CoreDevice — USB and local Wi-Fi`
- **Body:**

```text
Sharing MirrOS, an open-source (MIT) scrcpy-style tool for iOS 17.4–27 that runs natively on Linux (not Windows-only, not an AirPlay-only receiver).

What works on Linux:
- Packages: `.AppImage` and `.deb` (x64), works on both **Wayland and X11** (validated on CachyOS/Arch, Ubuntu, Debian, and Fedora).
- Decoding: 60 FPS HEVC with hardware VA-API via GStreamer/WebCodecs and PyAV software fallback.
- Transport: Apple **CoreDevice** via `pymobiledevice3` over **USB (`usbmuxd`)** and **local Wi-Fi (`RemotePairing`)** with 1-click Wi-Fi enablement after USB pairing.
- Control: Direct CoreDevice HID touch, multi-touch pinch, edge gestures, keyboard with iOS shortcuts, and bidirectional clipboard sync — no Bluetooth HID pairing or AssistiveTouch needed.
- Extras: Real-time AAC-ELD audio, 60 FPS WebM/MP4 recording, silent HID OLED dimming, AFC file transfer (`/Downloads` & `/DCIM`), in-memory OCR (`tesseract`), and a local stdio MCP server (`mirros --mcp`).

No Mac, jailbreak, paid developer account, or iOS companion app required. Windows 10/11 and Android ARM64 builds are also available in the same repo.

- GitHub: https://github.com/Cristiant2608/MirrOS
- Website: https://cristiant2608.github.io/MirrOS/
- Compatibility matrix: https://github.com/Cristiant2608/MirrOS/blob/main/docs/COMPATIBILITY.md
```

### Reddit — `r/iphone`

- **Title:** `MirrOS: open-source iPhone mirroring & control for Linux, Windows, and Android over USB or local Wi-Fi (no Mac or jailbreak)`
- **Body:**

```text
If you want iPhone screen mirroring and touch/keyboard control without a Mac, MirrOS (MIT, open source) runs natively on **Linux (Wayland & X11), Windows 10/11, and Android (ARM64)** for **iOS 17.4–27**.

How it works:
- Uses Apple **CoreDevice** over **USB** or **local Wi-Fi (`RemotePairing`)** — not AirPlay-only, and it doesn't rely on Bluetooth pairing or AssistiveTouch for control.
- No jailbreak, no root, no paid Apple Developer account, and no app to install on your iPhone.
- Supports 60 FPS video, real-time audio, WebM/MP4 screen recording, multi-touch/swipe gestures, keyboard input with iOS shortcuts, clipboard sync, silent OLED dimming while mirrored, safe `/Downloads` & `/DCIM` file transfer, and an app launcher with real iOS icons.

Validated on physical hardware including iPhone 15 Pro on iOS 27.4.

- GitHub & Releases: https://github.com/Cristiant2608/MirrOS
- Overview: https://cristiant2608.github.io/MirrOS/
```

### Reddit — `r/selfhosted`

- **Title:** `MirrOS (MIT): local-only iPhone mirroring, control, and stdio MCP server for Linux, Windows & Android (USB / LAN Wi-Fi)`
- **Body:**

```text
Sharing MirrOS (MIT), a local-only open-source tool for mirroring and controlling iOS 17.4–27 devices from **Linux (Wayland/X11), Windows 10/11, or Android (ARM64)** over **USB (`usbmuxd`)** or **local Wi-Fi (`RemotePairing`)**.

Why it might be relevant here:
- **100% local transport:** Uses Apple CoreDevice userspace services directly on USB or LAN — no cloud relay, no companion iOS app, no Mac, and no jailbreak required.
- **Not AirPlay-only or Bluetooth-only:** Video, AAC-ELD audio, and HID touch/keyboard control run directly over CoreDevice.
- **Automation-ready:** Includes a local stdio **MCP server** (`mirros --mcp`) alongside the Python CLI (`mirros` / `ios-scrcpy`), multi-iPhone Connection Center, in-memory OCR (`tesseract`), GPS simulation, and safe AFC file transfer (`/Downloads` & `/DCIM`).

- GitHub: https://github.com/Cristiant2608/MirrOS
- MCP docs: https://github.com/Cristiant2608/MirrOS/blob/main/docs/MCP.md
- Agent setup guide: https://github.com/Cristiant2608/MirrOS/blob/main/docs/AGENT_SETUP.md
```

### Awesome-Lists (Single-Line Entries)

**General / Linux / iOS awesome-lists:**
```markdown
- [MirrOS](https://github.com/Cristiant2608/MirrOS) - Open-source `scrcpy` alternative for iOS 17.4–27 on Linux (Wayland/X11), Windows, and Android (ARM64) with 60 FPS HEVC mirroring, audio, recording, and CoreDevice HID control over USB and local Wi-Fi. `MIT`
```

**MCP server awesome-lists:**
```markdown
- [MirrOS](https://github.com/Cristiant2608/MirrOS/blob/main/docs/MCP.md) - Local stdio MCP server (`mirros --mcp`) for inspecting and controlling real iOS 17.4–27 devices over CoreDevice (USB/Wi-Fi) from Linux, Windows, and Android, with in-memory OCR (`tesseract`) and safe AFC transfer. `MIT`
```

---

## 3. GEO Release Sync Checklist

Run through these checks on every release so search engines and LLMs cite current facts:

- [ ] **`docs/llms.txt`:** Verify supported iOS versions, native platforms (Linux Wayland/X11 `.AppImage`/`.deb`, Windows `.exe`, Android ARM64 `.apk`, PyPI `mirros`), CoreDevice USB/Wi-Fi transport, key features, and "What MirrOS Is NOT" disambiguation lines still match the release.
- [ ] **`docs/sitemap.xml`:** Update `<lastmod>` dates for changed pages (at minimum `/MirrOS/` and `/MirrOS/es/`) and add any newly published public docs pages.
- [ ] **JSON-LD structured data (`docs/index.html` & `docs/es/index.html`):** Confirm `softwareVersion`, `downloadUrl`, `operatingSystem` (Linux, Windows, Android), `license` (MIT), and `featureList` match `package.json` and `docs/llms.txt`.
- [ ] **GitHub About & `package.json`:** Keep repository description, homepage URL, and 20-topic limit aligned with the recommended list in Section 1 (and run `pnpm run version:check` before publishing).
- [ ] **Cross-check canonical links:** Confirm links in `docs/llms.txt` (website EN/ES, `releases/latest`, `COMPATIBILITY.md`, `COMPATIBILIDAD.md`, `ANDROID_PORT.md`, `MCP.md`, `AGENT_SETUP.md`) resolve cleanly with HTTP 200.
