# MirrOS 1.6.2

Mirror your iPhone on Windows or Linux over USB or local Wi-Fi. This release fixes Windows touch unresponsiveness (including silent `backboardd` unauthenticated drops and idle HID handles), stabilizes Windows Wi-Fi discovery and reconnection, adds exact hardware brightness restore, and polishes the floating and Inspector UI.

Duplica tu iPhone en Windows o Linux por USB o Wi-Fi local. Esta versión corrige los bloqueos de toques en Windows (incluidos descartes silenciosos de `backboardd` y sesiones HID inactivas), estabiliza el descubrimiento y reconexión Wi-Fi en Windows, restaura el brillo físico exacto y pule la interfaz flotante y el Inspector.

## Downloads / Descargas

- **Windows x64:** `Mirros-1.6.2-Windows.exe` — Portable executable: download and run.
- **Linux x64 (AppImage):** `Mirros-1.6.2-Linux-x64.AppImage` — Portable AppImage: make executable (`chmod +x`) and run.
- **Linux x64 (Debian / Ubuntu):** `Mirros-1.6.2-Linux-x64.deb` — Native `.deb` package (`sudo apt install ./Mirros-1.6.2-Linux-x64.deb`).
- **Source Code:** `Mirros-1.6.2-Source.zip` — Generated from the verified release tag.
- **Checksums:** `SHA256SUMS.txt` — SHA-256 digests for all release artifacts.

Standalone packages bundle Electron, Python, and the MirrOS backend. Neither Python nor Node.js needs to be installed on the target machine.

## What changed

- **Windows touch & mouse reliability:** Waits for `backboardd` stream authentication settle before opening HID, clears stale touch surface IDs on reset/release, automatically refreshes idle HID handles before a new gesture, and detects live `backboardd` `externalAccessory` touch drops to re-authenticate the stream and HID automatically without restarting MirrOS.
- **Reliable Windows Wi-Fi discovery & reconnect:** Tolerates brief transient health stalls, reconnects with exponential backoff and cached verified endpoints when Bonjour disappears, adds a Windows Apple Bonjour (`dns-sd`) fallback for multi-adapter hosts, and clearly distinguishes saved pairing from currently reachable Wi-Fi devices.
- **Closed-loop silent brightness restore:** Lowers hardware brightness reliably to minimum via native HID (`0x0C / 0x0070`) and restores back to the iPhone's exact previous `AppleARMBacklight` level on disconnect.
- **UI polish:** Moves the floating mode language switcher beside the Connections pill so it never overlaps the close button, and styles `.text-action` buttons and the first-connect dimming prompt card cleanly.

## Novedades

- **Control táctil y ratón fiables en Windows:** espera el asentamiento de autenticación de `backboardd` antes de abrir HID, limpia el identificador táctil al reiniciar/soltar, refresca automáticamente el canal HID tras inactividad y detecta en vivo descartes `externalAccessory` de `backboardd` para reautenticar el stream y HID sin reiniciar MirrOS.
- **Descubrimiento y reconexión Wi-Fi estables en Windows:** tolera microcortes transitorios de salud, reconecta con espera progresiva y dirección verificada si desaparece Bonjour, añade respaldo mediante el servicio Bonjour de Windows (`dns-sd`) en equipos con varios adaptadores, y diferencia emparejamiento guardado de iPhone visible por Wi-Fi.
- **Restauración exacta de brillo por hardware:** baja el brillo al mínimo real en silencio vía HID (`0x0C / 0x0070`) y al desconectar vuelve en lazo cerrado al nivel exacto previo de `AppleARMBacklight`.
- **Ajustes visuales:** recoloca el selector de idioma flotante junto al botón Conexiones para no tapar el botón de cierre, y aplica estilos consistentes a los botones `.text-action` y al aviso de atenuación.

## Wi-Fi setup / Configuración de Wi-Fi

Choose **Enable Wi-Fi** over USB and keep both devices on the same LAN. Unplug the unlocked iPhone and choose Wi-Fi. If the phone is missing, open **Connections** and search again. You can also enter the local IP address of a previously paired iPhone. Guest networks may block communication between devices.

Selecciona **Habilitar Wi-Fi** por USB y mantén ambos equipos en la misma red local. Retira el cable con el iPhone desbloqueado y elige **Usar Wi-Fi**. Si el teléfono no aparece, abre **Conexiones** y pulsa **Buscar de nuevo**. También puedes introducir la IP local de un iPhone ya enlazado. Las redes de invitados pueden bloquear la comunicación entre equipos.

## System Requirements / Requisitos

- Unlocked iPhone with a USB data cable, **"Trust This Computer"** accepted, and **Developer Mode** enabled (*Settings → Privacy & Security → Developer Mode*).
- **iOS 17.4 or newer** (including iOS 18+) for userspace USB tunneling.
- **Windows:** *Apple Mobile Device Service* (via Apple Devices or iTunes).
- **Linux:** `usbmuxd` service (`sudo systemctl start usbmuxd`); `wl-clipboard` on Wayland for cross-app clipboard sharing.
