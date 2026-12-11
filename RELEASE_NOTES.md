# MirrOS 1.5.0

Open-source iPhone screen mirroring, real-time audio streaming, 60 FPS screen recording, and USB HID control for Windows and Linux (`scrcpy` for iOS 17.4+ / iOS 18+).

## Downloads / Descargas

- **Windows x64:** `Mirros-1.5.0-Windows.exe` — Portable executable: download and run.
- **Linux x64 (AppImage):** `Mirros-1.5.0-Linux-x64.AppImage` — Portable AppImage: make executable (`chmod +x`) and run.
- **Linux x64 (Debian / Ubuntu):** `Mirros-1.5.0-Linux-x64.deb` — Native `.deb` package (`sudo apt install ./Mirros-1.5.0-Linux-x64.deb`).
- **Source Code:** `Mirros-1.5.0-Source.zip` — Generated from the verified release tag.
- **Checksums:** `SHA256SUMS.txt` — SHA-256 digests for all release artifacts.

Standalone packages bundle Electron, Python, and the MirrOS backend. Neither Python nor Node.js needs to be installed on the target machine.

## What's New / Novedades

- **Advanced recording / Grabación avanzada**. Choose a recording format and quality, and optionally include iPhone audio.
- **Text and clipboard / Texto y portapapeles**. Use `Ctrl+Shift+T` to compose and paste Unicode text into a selected iPhone text field. Drop images, text, or URLs onto the viewer to send them to the iPhone clipboard.
- **Languages / Idiomas**. Choose between English, Spanish, Portuguese, French, and German.
- **Software video / Video por software**. The Chromium viewer can use I420 frames with supported WebCodecs implementations.
- **Local Wi-Fi / Wi-Fi local**. The CLI includes an experimental discovery option for USB-paired iPhones. USB is the default connection.
- **Android**. The ARM64 USB app is distributed separately as a preview.

## System Requirements / Requisitos

- Unlocked iPhone with a USB data cable, **"Trust This Computer"** accepted, and **Developer Mode** enabled (*Settings → Privacy & Security → Developer Mode*).
- **iOS 17.4 or newer** (including iOS 18+) for userspace USB tunneling.
- **Windows:** *Apple Mobile Device Service* (via Apple Devices or iTunes).
- **Linux:** `usbmuxd` service (`sudo systemctl start usbmuxd`); `wl-clipboard` on Wayland for cross-app clipboard sharing.
