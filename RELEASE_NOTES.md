# MirrOS 1.6.1

Mirror your iPhone on Windows or Linux over USB or local Wi-Fi. This release adds silent native HID screen dimming (no Spotlight or mandatory Shortcuts) and a first-connect dimming prompt with an inline setup guide.

Duplica tu iPhone en Windows o Linux por USB o Wi-Fi local. Esta versión añade atenuación silenciosa nativa por HID (sin abrir Buscar ni exigir atajos) y un aviso al conectar con guía paso a paso.

## Downloads / Descargas

- **Windows x64:** `Mirros-1.6.1-Windows.exe` — Portable executable: download and run.
- **Linux x64 (AppImage):** `Mirros-1.6.1-Linux-x64.AppImage` — Portable AppImage: make executable (`chmod +x`) and run.
- **Linux x64 (Debian / Ubuntu):** `Mirros-1.6.1-Linux-x64.deb` — Native `.deb` package (`sudo apt install ./Mirros-1.6.1-Linux-x64.deb`).
- **Source Code:** `Mirros-1.6.1-Source.zip` — Generated from the verified release tag.
- **Checksums:** `SHA256SUMS.txt` — SHA-256 digests for all release artifacts.

Standalone packages bundle Electron, Python, and the MirrOS backend. Neither Python nor Node.js needs to be installed on the target machine.

## What changed

- **Silent HID screen dimming & restore:** MirrOS now lowers and restores physical iPhone display brightness silently via native HID Consumer keys (`0x0C / 0x0070` & `0x006F`) in <0.6 s without opening Spotlight or leaving your active app.
- **First-connect dimming prompt:** asks once per iPhone whether to enable dimming and includes an inline 5-language guide for optional White Point Shortcuts (`MirrOS Dim` / `MirrOS Restore`).
- Includes all Connection Center, smart USB ↔ Wi-Fi switching, brightness recovery, and `pymobiledevice3 11.72.1` improvements from 1.6.0.

## Novedades

- **Atenuación y restauración silenciosa por HID:** MirrOS baja y recupera el brillo físico del iPhone en <0.6 s mediante teclas HID nativas (`0x0C / 0x0070` y `0x006F`) sin abrir Buscar ni salir de tus apps.
- **Aviso al conectar con guía de atajos:** pregunta una vez por iPhone si deseas activar la atenuación e incluye una guía desplegable en 5 idiomas para los atajos opcionales de Punto Blanco (`MirrOS Dim` / `MirrOS Restore`).
- Incluye todo el Centro de Conexiones, cambio inteligente USB ↔ Wi-Fi, recuperación de brillo y `pymobiledevice3 11.72.1` de la 1.6.0.
- Desconecta desde la aplicación para recuperar el brillo antes de retirar el cable. Si el teléfono queda incomunicado, ejecuta MirrOS Restore en Atajos.
- El visor de cámara evita una conversión adicional a JPEG. Se recomienda USB para Cámara.
- El monitor de conexión reconoce la actividad aunque la pantalla permanezca quieta.
- Paquetes de Linux más pequeños y una corrección en la detección de actualizaciones de GitHub.
- Android continúa como versión preliminar independiente por USB.

## Wi-Fi setup / Configuración de Wi-Fi

Choose **Enable Wi-Fi** over USB and keep both devices on the same LAN. Unplug the unlocked iPhone and choose Wi-Fi. If the phone is missing, open **Connections** and search again. You can also enter the local IP address of a previously paired iPhone. Guest networks may block communication between devices.

Selecciona **Habilitar Wi-Fi** por USB y mantén ambos equipos en la misma red local. Retira el cable con el iPhone desbloqueado y elige **Usar Wi-Fi**. Si el teléfono no aparece, abre **Conexiones** y pulsa **Buscar de nuevo**. También puedes introducir la IP local de un iPhone ya enlazado. Las redes de invitados pueden bloquear la comunicación entre equipos.

## System Requirements / Requisitos

- Unlocked iPhone with a USB data cable, **"Trust This Computer"** accepted, and **Developer Mode** enabled (*Settings → Privacy & Security → Developer Mode*).
- **iOS 17.4 or newer** (including iOS 18+) for userspace USB tunneling.
- **Windows:** *Apple Mobile Device Service* (via Apple Devices or iTunes).
- **Linux:** `usbmuxd` service (`sudo systemctl start usbmuxd`); `wl-clipboard` on Wayland for cross-app clipboard sharing.
