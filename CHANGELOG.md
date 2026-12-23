# 1.7.2 — 2026-12-23

- **Python 3.10 Wi-Fi Timeout Fix:** Fixes `wifi_tunnel.py` diagnostics on Python 3.10 to recognize `asyncio.TimeoutError` as `'timeout'` rather than `'failed'` (PR #69).
- **Modularization & Code Readability:** Extracts MCP tool schemas into `src/mirros/mcp_tools.py` and BlueZ L2CAP transport/pairing helpers into `src/mirros/bluetooth_transport.py` (all existing exports preserved), and formats `frontend/src/style.css` into readable multi-line blocks with zero visual changes.
- **Expanded Test Coverage (+60 tests):** Adds `tests/test_apps.py` (15), `tests/test_wifi_tunnel.py` (19), `tests/test_adapter_device_helpers.py` (19), and `tests/test_ipc.cjs` (7).
- **Docs & GEO Playbook:** Adds `docs/BLUETOOTH_HID.md`, `docs/GEO_OUTREACH.md`, and Android `v1.7.1` alignment notes in `ANDROID_PORT.md`.

# 1.7.1 — 2026-12-23

- **Floating Rail UX (PR #67):** Moves the **Connection** (USB/Wi-Fi + live quality dot) and **Language** switcher buttons from the iPhone bezel corner into the docked `.phone-controls` side rail, leaving the phone screen and rounded corners completely unobstructed. Updates `scripts/smoke-desktop.mjs` to assert both live inside the rail without overlapping `.phone-shell`.
- **Code Splitting (Option B):** Enables Vite lazy chunks under `web/assets/*.js` for `AppsModal`, `FilesModal`, and `KeymapModal` (`viewer.js` drops from `536 kB` to `523 kB` with modal chunks loaded on demand), with strict allowlist `/assets/<basename>.(js|css)` serving in both `adapter_http.py` and `desktop/main.cjs`, plus `web/assets/*` included in Python wheels.
- **Desktop Bluetooth HID Routing:** Registers all 6 `/bluetooth/*` routes inside `desktop/main.cjs` so the optional Bluetooth HID fallback card works seamlessly in the Electron desktop app.
- **Modularization & Test Coverage:** Extracts `/bluetooth/*` handlers to `src/mirros/adapter_http_bluetooth.py` and the Help/System Doctor tab to `frontend/src/components/InspectorHelpTab.jsx`; adds dedicated unit/integration tests for `floating-controls.cjs`, `input_health.py`, `/bluetooth/*` routes, `BootstrapTokenGate` enforcement, and `/assets/*` traversal protection.
- **DX, Docs & Assets:** Extends `scripts/version.mjs` to sync `docs/COMPATIBILITY.md`, `docs/index.html`, and `docs/es/index.html`; adds `pnpm run verify:all`; normalizes repository URLs to `Cristiant2608/MirrOS`; switches README screenshots to WebP; adds `docs/notes/README.md`; and documents the verified Hyprland/Omarchy `no_blur` / `no_shadow` rule for floating mode on Linux/Wayland.

# 1.7.0 — 2026-12-22

- **Resilience, Telemetry & Diagnostics:** Adds smart Wi-Fi → USB recovery and `recommendConnectionMethod`, P95 latency and VFR-accurate stall telemetry, a live connection quality badge, an abandoned input watchdog, and an enriched **System Doctor** (`gstreamer` hardware decoder, `bluez` adapter status, optional `ocr` check).
- **Floating Frame, UI & UX Upgrades:** Adds OBS **Clean Feed** (`Ctrl+Shift+C`), dockable side/bottom control rail (`right`/`left`/`bottom`), overflow `⋯` menu, interactive side bezel buttons (Volume +/−, Power), authentic iPhone corner radius, Home/App-Switcher bar, `PasscodeOverlay`, scroll-speed cycler, floating opacity slider, PC-only audio mode, `Ctrl+K` quick app launcher with favorites, 1-click Reconnect, Compact UI toggle, `:focus-visible` focus rings, and modal animations honoring `prefers-reduced-motion`.
- **Power Features, Automation & Optional Engines:** Adds `Ctrl+Wheel` multitouch Pinch-to-Zoom, customizable Touch Keymap with per-app profiles (`WASD`/custom), safe AFC file transfer (`/Downloads` & `/DCIM`), in-memory Screen OCR (`tesseract`), GPS simulation (`DvtProvider`/`LocationSimulation`), Compact Text density, opt-in localhost bootstrap token (`MIRROS_AUTH_TOKEN=1`), optional external AirPlay runner (`uxplay`), local MCP stdio server (`mirros --mcp`, 13 tools with fail-closed lock-state gate, `docs/MCP.md`, `docs/AGENT_SETUP.md`), QuickTime USB GStreamer module, multi-iPhone session manager, and non-elevated `scripts/install.ps1`.
- **Optional Bluetooth HID Fallback (Linux BlueZ L2CAP):** Adds `BluezL2capTransport`, `BluetoothHidSession`, MAC-redacted paired device listing, 6 gated `/bluetooth/*` endpoints, and a collapsible **Bluetooth HID (Optional Fallback)** card in the Inspector with i18n across all 5 locales (`en`, `es`, `de`, `fr`, `pt`).
- **SEO & GEO (AI-Search Disambiguation):** Adds `docs/llms.txt`, bilingual static landing pages (`docs/index.html`, `docs/es/index.html`), WebP gallery (`-88.2%` size), and explicit native Linux (Wayland/X11/VA-API) + CoreDevice disambiguation across `README.md`, `README.es.md`, and `pyproject.toml`.

# Unreleased — Android ARM64 Support

- **Standalone Native Android ARM64 Port (`android/`):** Adds a full rootless Android 8.0+ (ARM64) client for mirroring and controlling an iPhone directly over a single USB-C to USB-C cable (no PC, external server, Wi-Fi, root, or jailbreak), reusing `src/mirros/` verbatim via Chaquopy Python 3.12.
- **Embedded Native `usbmuxd` (NDK/JNI):** Bundles `libusb 1.0.30`, `libplist`, `libimobiledevice-glue`, and `usbmuxd` (`libmirros_usbmuxd.so`) fed directly by Android's `UsbDeviceConnection.fileDescriptor` with persistent Lockdown pairing storage.
- **Hardware HEVC Video, Native AAC-ELD Audio & Automatic Fullscreen Landscape:** Decodes HEVC natively via `MediaCodec` (`KEY_LOW_LATENCY=1`) directly to a zero-copy `TextureView`, plays USB AAC-ELD audio natively via Android's `c2.android.aac.decoder` (profile 39) → low-latency `AudioTrack` without FFmpeg/PyAV, records HEVC streams directly to MP4 (`MediaMuxer`), and automatically rotates edge-to-edge into immersive widescreen fullscreen whenever the iPhone rotates into landscape.
- **Android Documentation & CI:** Adds `ANDROID_PORT.md`, `THIRD_PARTY_LICENSES.md`, Android build workflow (`.github/workflows/android.yml`), and hardware validation notes (Samsung Galaxy Tab A9 / Android 16 + iPhone Air / iOS 27.2.1).

# 1.6.4

- **Detección en tiempo real de bloqueo y AOD (`streamstandbystate`):** muestra un indicador discreto cuando el iPhone está bloqueado o en pantalla siempre activa (AOD) y re-aplica automáticamente la atenuación OLED al desbloquear si estaba activa.
- **Íconos reales de iOS en el lanzador de apps (`IconService`):** carga los íconos nativos de las apps instaladas (`GET /apps/icon`) con conexión reutilizable y caché LRU en memoria.
- **Orientación push instantánea (`displayinfoupdates`):** actualiza la orientación de la pantalla al instante sin esperar encuestas periódicas a SpringBoard.
- **Diagnóstico de pantallas (`--probe-displays`):** añade una herramienta CLI de solo lectura para inspeccionar pantallas y capacidades de CoreDevice, junto con la nota de investigación de AOD en `docs/notes/plan-aod-mirros.md`.

# 1.6.3

- Recupera descargas verificadas al abrir MirrOS y muestra el progreso y la versión completa. Impide reiniciar para actualizar durante una grabación.
- El lanzador de Linux permite instalar un AppImage por usuario. Las instalaciones administradas muestran instrucciones antes de descargar.
- Unifica la versión de pymobiledevice3 en escritorio y Android y actualiza Electron, Vite y Lucide.

# 1.6.2

- **Recuperación táctil y autenticación `backboardd` en Windows:** espera el asentamiento de autenticación del stream (`0,6 s`) antes de abrir HID, limpia `_touch_service_id` al cerrar/reiniciar el transporte HID, añade reinicio automático tras inactividad (`idle_refresh`) y detecta en vivo cuando `backboardd` descarta toques como `externalAccessory` para reautenticar el stream y HID automáticamente sin cerrar MirrOS.
- **Descubrimiento y reconexión Wi‑Fi más estables en Windows:** añade tolerancia a fallos transitorios de salud, reconexión con espera progresiva y dirección verificada cuando falta Bonjour, respaldo automático mediante el servicio Bonjour de Windows (`dns-sd`) en equipos con múltiples adaptadores, y distingue en la interfaz entre emparejamiento guardado y teléfono visible por Wi‑Fi.
- **Restauración exacta de brillo por hardware (`AppleARMBacklight`):** la atenuación silenciosa por HID (`0x0C / 0x0070`) alcanza el mínimo real del panel (22 pasos) y restaura en lazo cerrado hasta el nivel previo exacto del iPhone.
- **Correcciones visuales de escritorio:** recoloca el selector de idioma en modo flotante junto al botón Conexiones para evitar solaparse con el botón de cierre, y añade estilos coherentes para el aviso de atenuación y los botones `.text-action`.

# 1.6.1

- **Atenuación y restauración silenciosa por HID (`IndigoHIDService`):** baja y restaura el brillo físico del iPhone en menos de 0.6 s mediante teclas HID Consumer (`0x0C / 0x0070` y `0x006F`) sin abrir Spotlight, sin salir de ninguna app y sin requerir atajos obligatorios.
- **Aviso al conectar con guía de atajos:** al conectar un iPhone por primera vez, MirrOS pregunta si deseas activar la atenuación e incluye una guía desplegable en 5 idiomas para crear los atajos opcionales de Punto Blanco (`MirrOS Dim` / `MirrOS Restore`).

# 1.6.0

- Añade el panel Conexiones, las preferencias por iPhone, la confirmación de cambios entre USB y Wi-Fi y la recuperación del brillo pendiente.

- El escritorio reutiliza la dirección y el puerto autenticados por RemotePairing para preparar el iPhone e iniciar el video por Wi-Fi.
- Corrige las desconexiones periódicas con pymobiledevice3 11.72.1 y mantiene la sesión cuando la pantalla está quieta o se pierde un anuncio de Bonjour.
- MirrOS procesa sus propias solicitudes HTTP y el inicio de WebSocket sin modificar el JavaScript del visor externo.
- Reduce el tamaño del backend de Linux y prepara manifiestos de AUR y WinGet con las sumas SHA-256 de cada lanzamiento.
- Reconoce las descargas oficiales aunque cambie el uso de mayúsculas en el nombre del repositorio.

# 1.5.0
- **Conexión inalámbrica Wi-Fi (sin cable y sin root):** Duplicación de video HEVC, audio estéreo y control HID por Wi-Fi local mediante RemotePairing (Bonjour + QUIC), con botón **Habilitar Wi-Fi** de un clic en la app de escritorio y detección automática al desconectar el cable USB.
- Añade perfiles de calidad, selección de formato y mezcla de audio del iPhone a la grabación de escritorio.
- Añade portugués, francés y alemán, y un diálogo para escribir y pegar texto Unicode desde Estudio o la ventana flotante.
- Admite arrastrar imágenes, texto y enlaces al portapapeles del iPhone y usa I420 como alternativa de video por software en Chromium.
- Conserva el audio entre grabaciones consecutivas, distingue la pausa por micrófono del visor de Cámara y mantiene el atajo de restauración asociado a la atenuación activa.
- Actualiza las dependencias de empaquetado de escritorio. Android prepara candidatos firmados para validar el APK antes de publicarlo.

# 1.4.0 — 2026-11-24

- **Auto-Dim Physical OLED Screen (0% Brightness + Reduce White Point):** Adds opt-in iOS Shortcuts integration (`MirrOS Dim` / `MirrOS Restore`) triggered on connect and automatically restored before closing the USB tunnel on disconnect (`/screen-dim`, `/session/end`), keeping 100% PC stream brightness with an optional sudden-unplug safety automation.
- **Window Mode Responsiveness & Floating Battery Rail:** Eliminates Studio window hover lag via `ref` + `requestAnimationFrame` cursor updates, `React.memo` on `InspectorContent`, cached `DOMRect` and throttled `detectContentCrop` (750 ms), CSS `contain` isolation, removal of heavy backdrop/shadow filters, disabled Linux CSD window shadow, and moves the live battery indicator cleanly into the `.phone-controls` side rail.
- **Backend & Frontend Modularity:** Splits `src/mirros/adapter.py` into focused submodules (`adapter_hid.py`, `adapter_media.py`, `adapter_device.py`, `adapter_http.py`), extracts static UI locales into `frontend/src/locales/{en,es}.json`, and separates `App.jsx` into `StudioShell` and `FloatingShell`.
- **Visual Multi-iPhone USB Switcher & Per-Device Presets:** Adds a live USB device picker in Desktop Studio to switch between connected iPhones without `--udid`, paired with local per-UDID saved presets (`theme`, `size`, `displayMode`, `autoDimOnConnect`, `alwaysOnTop`, `floatingBounds`).

# 1.3.0 — 2026-11-12

- **Unified Console & Desktop Floating Phone UI:** Running `mirros` from the terminal now serves the full MirrOS React interface directly from `adapter.py` and opens by default in the compact borderless floating phone view (`?mode=phone`, `--floating` / `--studio`).
- **English-First Bilingual Experience (`EN` / `ES`):** Sets English (`en`) as the default language across the desktop/console UI, official website, and repository documentation, with a 1-click `EN` / `ES` language switcher in the toolbar, floating controls, and Appearance tab.
- **Built-in 60 FPS Screen & Audio Recording:** Record WebM/MP4 video with synchronized iPhone audio (`Ctrl+Shift+R` or toolbar button) via `recorder.mjs` and `recording.cjs`.
- **RVRA Resolution Switch & VAAPI Padding Compensation:** Detects both full-range (`~128`) and limited-range VAAPI/Mesa (`~139`) YUV→RGB neutral padding, strips `3px`/`18px` hardware scaler bleed (`738×1280` → `720×1280`, `1091×1920` → `1088×1920`), and disables mid-motion forced PLIs (`_motion_idr = False`) to prevent encoder resolution collapse.
- **Live iOS Accessibility & Performance Toggles:** Exposes live toggles for *Reduce Motion*, *Reduce Transparency*, and *Increase Contrast* via CoreDevice (`/accessibility`, `/accessibility/set`).
- **Native iOS Text Editing Shortcuts & Quick System Gestures:** Maps `Ctrl+A` (Select All), `Ctrl+X` (Cut + clipboard sync), and `Ctrl+Z` (Undo) to iOS `Cmd` shortcuts, adds extended HID keys (`Delete`, `Home`, `End`, `PageUp`, `PageDown`, `NumpadEnter`, `IntlBackslash`), and adds 1-click **Control Center** and **Notification Center** gestures.
- **Real-Time Battery Telemetry & Fullscreen Mode:** Displays live iPhone battery percentage, charging status, and model badge (`/battery`, `/info`), plus `F11` fullscreen support.

# 1.2.0 — 2026-10-23

- **Motor Híbrido de Cámara en Directo:** Supera la restricción de pantalla negra de Apple (`AVCaptureVideoPreviewLayer`) mediante el bypass de diagnóstico DVT Instruments (`GET /camera-frame`), proyectando el visor del lente en vivo en el canvas de MirrOS en tiempo real.
- **Control Táctil Completo en Cámara:** Permite interactuar con los controles nativos de la cámara desde el PC (obturador en pantalla, niveles de zoom `0.5x`/`1x`/`2x`, alternancia frontal/trasera, enfoque táctil y dial de modos) con despacho directo al digitalizador HID.
- **Aislamiento de Micrófono sin Error 9022:** Gestiona automáticamente la observación remota cuando apps como Cámara, Notas de Voz, WhatsApp, FaceTime o Instagram activan el micrófono o la cámara, otorgando prioridad exclusiva al hardware de iOS sin desconectar la sesión ni arrojar CoreDevice 9022.
- **Sincronización Reactiva a 400 ms:** Transición ultrafluida entre la decodificación HEVC a 60 FPS y el visor de cámara en vivo, con reanudación automática en cuanto se cierra la app del sensor.
- **Disparador de Hardware Remoto:** Endpoint `POST /camera-shutter` y atajo de teclado para accionar el obturador simulando la tecla de volumen por `IndigoHIDService`.
- **Preflight USB y Revelado AMFI:** Revela automáticamente la opción de Modo Desarrollador en la interfaz de iOS cuando está oculta y selecciona el modo de túnel adecuado (`--userspace` vs `--tunnel`).

# 1.1.7 — 2026-10-20

- Añade el selector de aplicaciones en segundo plano (App Switcher / Multitarea) con atajos `Ctrl+M` / `Ctrl+Tab`, botón en pantalla y comando `mirros --app-switcher`.
- Incorpora un visor de aplicaciones instaladas en el iPhone con buscador desde la pestaña Dispositivo y mediante `mirros --list-apps`.
- Añade perfiles de calidad de video por software (`economy`, `balanced`, `detail`), modo forzado (`--force-software`, `--video-quality`) e indicador visual del motor activo (`HEVC Nativo` / `Software MJPEG`).
- Reorganiza la ayuda de línea de comandos (`mirros --help`) en categorías y valida activamente la conexión al socket `usbmuxd` en Linux.

# 1.1.6 — 2026-10-20

- Conserva la duración de una pulsación sostenida aunque la preparación del canal de control demore el primer toque.
- Conserva una trayectoria acotada de los arrastres bajo latencia, incluido el primer movimiento y la posición final.
- Facilita iniciar gestos de sistema desde los bordes de la vista: Notificaciones, Centro de control y deslizamiento hacia arriba.
- Inicia el tiempo de los deslizamientos automáticos después de confirmar el contacto inicial.

# 1.1.5 — 2026-10-20

- Sustituye el cursor `+` por un puntero visual limpio dentro de la pantalla del iPhone.
- Añade opciones de flecha, círculo o punto, con color y tamaño configurables desde Ajustes → Apariencia → Ratón.
- Conserva la precisión de las coordenadas táctiles: la personalización solo cambia la representación visual.

# 1.1.4 — 2026-10-16

- Modo AOD / Reposo experimental estilo Mac: permite que la pantalla física descanse mientras la duplicación e interacción continúan en el PC.
- Selector de modo de pantalla física: Pantalla Dual vs Modo AOD / Reposo con atajos Ctrl+L (reposo) y Ctrl+U (despertar).
- Gesto de despertar y desbloqueo integrado mediante controlador táctil HID.
- Control WebSocket binario con confirmación por orden tras despacho HID y respaldo HTTP seguro.
- Diagnóstico privado sin identificadores sensibles ni rutas de usuario en mirros --diagnose.

# 1.1.3 — 2026-10-16

- Reensambla paquetes de vídeo y audio sin copiar repetidamente el contenido parcial.
- Cierra fotogramas tardíos tras desconectar y libera los lectores de transmisión.
- Actualiza el contador de FPS sin volver a renderizar todos los controles.
- Guarda capturas PNG binarias con un diálogo nativo, evitando Base64.
- Comprime los ejecutables y conserva los idiomas español e inglés de Chromium.
- Excluye IPython y Jedi, usados por la consola de investigación que el trabajador de Mirros no expone.
- Conserva diseño, resolución, FPS, aceleración gráfica y reserva de audio.

# 1.1.2 — 2026-10-16

- Ordena toques y liberación del teclado al recuperar el foco de la ventana.
- Conserva la duración del primer toque tras reabrir el canal HID del iPhone.
- Evita reconectar una sesión pausada por un resultado USB atrasado.
- Da hasta 30 segundos a la limpieza del backend antes de forzar su cierre.
- La cámara y el micrófono requieren detener la duplicación; el transporte CoreDevice no admite su uso simultáneo.

# 1.1.1 — 2026-10-16 (integración local, pendiente de publicación)

- Mantiene el audio PCM en una cola AudioWorklet con reserva adaptable de 120–240 ms.
- Evita fragmentos superpuestos, recupera la conexión de audio y reduce actualizaciones de interfaz.
- Aísla los archivos temporales de cada apertura del portátil y restaura la ventana existente.
- Muestra el inicio y elimina la compresión interna del EXE para reducir demoras.


- Corrige rutas de portapapeles tras teclas en conexiones persistentes.
- Comparte portapapeles entre aplicaciones Wayland mediante wl-clipboard.
- Envía Command antes de C/V y admite repetir la copia de la misma selección.
- Evita pruebas duplicadas de CI y documenta los límites de pantalla apagada.

- Integra Ctrl+C/Ctrl+V sobre el iPhone y resuelve imágenes de contenido enriquecido de iOS.

- Corrige portapapeles para la API asíncrona de Electron y añade una prueba nativa.
- Reinicia sesiones con túnel cerrado tras reconectar el mismo teléfono.
- Elimina los avisos de npm audit conservando el empaquetador y valida proxy en CI.

- Integra el PR #1 conservando el paquete y comando `mirros`; mantiene el alias `ios-scrcpy`.
- Separa sesión USB de las ventanas Electron y conexión/video/audio/entrada de React.
- Aísla y comprueba el contrato del backend; corrige SIGTERM y liberación de procesos.
- Renueva la concesión de teclado mientras se mantiene una tecla pulsada.
- Instala y comprueba dependencias al reutilizar un entorno virtual.
- Centraliza la versión en pyproject.toml; publica solo mediante etiquetas verificadas.
- Añade pruebas de señales, fallos de arranque, instalación repetida, sesiones y versiones.

# Historial de cambios

## 1.1.0 — 2026-10-15

Esta versión amplía el proyecto original de Linux con una aplicación de escritorio compartida entre Windows y Linux.

### Windows y transporte USB

- Detección mediante `pymobiledevice3`, sin depender de `idevice_id`, WSL ni una máquina virtual.
- Soporte del servicio USB de Apple en Windows y del socket `usbmuxd` en Linux.
- Entorno Python instalable, dependencias fijadas y lanzadores nativos PowerShell/CMD.
- Preparación automática de la imagen de desarrollo del iPhone antes de iniciar la transmisión.
- Comprobación de video disponible mediante `/codec`; responder HTML ya no basta para considerar listo el servidor.
- Selección de dispositivos, puertos libres, diagnóstico y registros de conexión.
- Cierre de procesos hijo según el sistema, sin aplicar comandos Windows en Linux.
- Recuperación ante fallos temporales de detección USB y protección frente a respuestas antiguas de una conexión anterior.

### Video y orientación

- Lectura de dimensiones HEVC desde SPS/hvcC para mostrar completa la imagen vertical; corrige el recorte a 1280×720.
- Cola de video acotada, recuperación de fotogramas clave y conservación de la última imagen cuando el teléfono está quieto.
- Decodificación por software con PyAV cuando Chromium no dispone de HEVC; mantiene video, entrada y orientación también sin un decodificador HEVC del navegador.
- Giro de la vista en pasos de 90°, ajuste de la ventana flotante y transformación de las coordenadas de entrada.
- Consulta de orientación de la interfaz de iOS. Se distingue girar la vista de conseguir que iOS gire una aplicación que permanece vertical.

### Interfaz

- Escritorio React/Electron en español con secciones Pantalla, Audio, Portapapeles, Apariencia y Ayuda.
- Temas Claro, Oscuro, Lavanda y Océano; seguimiento del tema del sistema.
- Teléfono flotante transparente, redondeado y con opción de mantenerlo siempre encima.
- Barra vertical fuera del teléfono, con pestaña animada para guardarla bajo la vista y desplegarla.
- Controles ordenados: salida, deslizamientos, Inicio, giro, ventana, audio, captura y portapapeles.
- Redimensionado desde bordes y esquinas: cambia el teléfono sin escalar los botones. Ajuste al alto útil del monitor y tamaños predefinidos.
- Capturas PNG, navegación accesible y preferencias conservadas entre sesiones.
- Capturas del repositorio generadas con una pantalla simulada, sin imágenes ni datos del teléfono de una persona.

### Control, teclado y salida segura

- Preparación de HID antes del primer toque para reducir la demora inicial.
- Coordenadas normalizadas, umbral para pequeños movimientos accidentales y agrupación de movimientos pendientes.
- Conservación del último punto al soltar; los gestos no dejan un dedo activo al perder el foco.
- Rueda proporcional, desplazamiento horizontal y ajuste de sensibilidad.
- Un clic interrumpe el desplazamiento pendiente sin acumular una cola de gestos antiguos.
- Una lista vacía de teclas ya no registra un teclado externo que pueda ocultar el teclado del iPhone.
- Liberación al perder el foco, cierre del teclado por inactividad y acción «Desconectar de forma segura».
- El cierre solicita la limpieza del servidor y espera antes de recurrir a la terminación del proceso. Después de retirar USB no se garantiza que el iPhone pueda recibir nuevas órdenes de limpieza.

### Audio y portapapeles

- Decodificación AAC-ELD de 480 muestras con PyAV/FFmpeg en Windows y Linux.
- Interruptor y volumen de reproducción del PC independientes de los botones de volumen y silencio del iPhone.
- Transferencia manual de texto Unicode y PNG en ambos sentidos, con límites de tamaño y sin lectura automática del portapapeles.
- Conservación del portapapeles del PC si la lectura del dispositivo falla.

### Distribución, actualizaciones y pruebas

- EXE portátil para Windows x64 y AppImage para Linux x64; ambos incluyen su runtime Python.
- Comprobación automática de versiones publicadas en el repositorio oficial de GitHub y consulta manual desde Ayuda.
- Selección del paquete de cada plataforma, descarga con límite de tamaño y verificación SHA-256 antes de instalar.
- Instalación al reiniciar, cierre seguro previo y conservación del ejecutable anterior.
- Flujo de CI para Python 3.10/3.12, Windows/Ubuntu, React, gestos, audio, portapapeles y actualizaciones.
- Empaquetado y arranque del escritorio con pantalla virtual de CI en Linux; los checks sin USB no sustituyen probar un iPhone físico.
- Guías de uso, publicación y compatibilidad; referencias de diseño y licencias.

### Límites conocidos

- No se apaga únicamente el panel físico del iPhone y no se crea una pantalla virtual independiente como `scrcpy --new-display`.
- «Silencio» depende de iOS y puede no silenciar música o videos; no se anuncia un modo «solo PC» garantizado.
- La transparencia y «Siempre encima» dependen del compositor en Linux, especialmente en Wayland.
- La paridad del código y las pruebas de CI no equivalen a una prueba física completa de USB, audio y entrada en cada distribución.

## 1.0.0 — versión original

- Lanzador Linux para visualizar y controlar el iPhone mediante `pymobiledevice3` y un navegador compatible.
- Configurador para el entorno Python y acceso desde la terminal.
