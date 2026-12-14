# MirrOS 1.6.0

Mirror your iPhone on Windows or Linux over USB or local Wi-Fi. This release fixes periodic disconnects and makes wireless startup more reliable.

Duplica tu iPhone en Windows o Linux por USB o Wi-Fi local. Esta versión corrige desconexiones periódicas y mejora el inicio de la sesión inalámbrica.

## Downloads / Descargas

- **Windows x64:** `Mirros-1.6.0-Windows.exe` — Portable executable: download and run.
- **Linux x64 (AppImage):** `Mirros-1.6.0-Linux-x64.AppImage` — Portable AppImage: make executable (`chmod +x`) and run.
- **Linux x64 (Debian / Ubuntu):** `Mirros-1.6.0-Linux-x64.deb` — Native `.deb` package (`sudo apt install ./Mirros-1.6.0-Linux-x64.deb`).
- **Source Code:** `Mirros-1.6.0-Source.zip` — Generated from the verified release tag.
- **Checksums:** `SHA256SUMS.txt` — SHA-256 digests for all release artifacts.

Standalone packages bundle Electron, Python, and the MirrOS backend. Neither Python nor Node.js needs to be installed on the target machine.

## What changed

- MirrOS now reuses the authenticated Wi-Fi address for device preparation and video startup. A missed Bonjour announcement no longer ends a healthy session.
- Connecting a trusted USB cable to the same iPhone switches the session to USB once screen capture is active. The desktop camera preview skips an extra JPEG conversion.
- The connection monitor recognizes activity on a static screen with pymobiledevice3 11.72.1.
- Smaller Linux packages and a fix for update detection when GitHub uses the name MirrOS.
- Android remains a separate USB-only preview.

## Novedades

- MirrOS reutiliza la dirección Wi-Fi autenticada para preparar el iPhone e iniciar el video. Si se pierde un anuncio de Bonjour, la sesión activa continúa.
- Al conectar el mismo iPhone de confianza por cable, MirrOS pasa a USB cuando la captura está activa. El visor de cámara evita una conversión adicional a JPEG.
- El monitor de conexión reconoce la actividad aunque la pantalla permanezca quieta.
- Paquetes de Linux más pequeños y una corrección en la detección de actualizaciones de GitHub.
- Android continúa como versión preliminar independiente por USB.

## Wi-Fi setup / Configuración de Wi-Fi

Connect by USB first, choose **Enable Wi-Fi** in the desktop app and unplug the cable. Keep the phone unlocked and both devices on the same local network with Bonjour available.

Conecta primero por USB, selecciona **Habilitar Wi-Fi** en la aplicación de escritorio y retira el cable. Mantén el iPhone desbloqueado y ambos equipos en la misma red local con Bonjour disponible.

## System Requirements / Requisitos

- Unlocked iPhone with a USB data cable, **"Trust This Computer"** accepted, and **Developer Mode** enabled (*Settings → Privacy & Security → Developer Mode*).
- **iOS 17.4 or newer** (including iOS 18+) for userspace USB tunneling.
- **Windows:** *Apple Mobile Device Service* (via Apple Devices or iTunes).
- **Linux:** `usbmuxd` service (`sudo systemctl start usbmuxd`); `wl-clipboard` on Wayland for cross-app clipboard sharing.
