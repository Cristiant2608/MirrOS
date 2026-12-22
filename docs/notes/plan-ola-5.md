# MirrOS · Integraciones para la Ola 5

Identificar qué funciones de los nueve proyectos de referencia siguen pendientes tras las Olas 1–4 (`main` en `55ac9b4`) y ordenarlas por impacto diario, esfuerzo y compatibilidad en Linux y Windows.

## Ya integrado (Olas 1–4 — no repetir)

- Reconexión inteligente Wi-Fi → USB, `recommendConnectionMethod` y política de confirmación inteligente.
- Telemetría P95 / pausas > 250 ms, `connectionQuality`, liberación de toques abandonados y `System Doctor`.
- Estado en vivo de bloqueo/AOD (`streamstandbystate`), íconos reales (`IconService`), orientación push (`displayinfoupdates`), barra Home/App-Switcher, teclado numérico de código (`PasscodeOverlay`), velocidad de scroll, opacidad flotante, audio solo PC, token localhost de un solo uso.
- Simulación GPS (`DvtProvider`/`LocationSimulation`), densidad de texto compacto, lanzador AirPlay externo (`uxplay` MIT-safe), servidor MCP base (`mirros --mcp`), `scripts/install.ps1` y SEO bilingüe + WebP.

## Oportunidades pendientes de los 9 repositorios (Ola 5)

### Prioridad Alta — Alto impacto diario, 100 % MIT, sin dependencias externas

| # | Mejora | Referencia | Beneficio directo | Esfuerzo |
|---|---|---|---|---|
| 1 | **Pinch-to-Zoom multitáctil (`Ctrl + rueda`)** | *iDesktop* + `UniversalHIDService.send_multitouch` | Hacer zoom real con 2 dedos en Mapas, Fotos, navegador y juegos usando el soporte multitouch nativo de CoreDevice (sin WDA). | Bajo–Medio |
| 2 | **Dock acoplable (izquierda / derecha / abajo) + barra personalizable** | *Pane* (`dock.js`) | Elegir dónde va el riel flotante y fijar/reordenar tus botones favoritos, persistido por equipo. | Bajo–Medio |
| 3 | **Apps favoritas + lanzador rápido `Ctrl+K` + botón *Reconectar* en marco flotante** | *iDesktop* + *Mirract* | Fijar apps favoritas arriba en `AppsModal`, abrir el lanzador con `Ctrl+K` y mantener el marco flotante abierto al desconectar con un botón de reconexión en 1 clic. | Bajo |
| 4 | **Ampliación del Servidor MCP (`tap`, `swipe`, `type_text`, `screenshot`)** | *phoneuse* + *Mirract* | Completar `src/mirros/mcp_server.py` (siempre bajo la compuerta *fail-closed* de bloqueo) para que agentes de IA o scripts puedan interactuar y leer capturas reales. | Medio |
| 5 | **Botones laterales interactivos en el marco (Volumen +/−, Encendido) + modo compacto sin descripciones** | *iDesktop* + *Pane* + *Mirract* | Botones clicables en el borde del iPhone flotante y toggle para usuarios avanzados que oculta textos de ayuda en el Inspector. | Bajo |

### Prioridad Media — Productividad avanzada y creadores

| # | Mejora | Referencia | Beneficio directo | Esfuerzo |
|---|---|---|---|---|
| 6 | **Mapeo de teclas a toques (*Keymap*)** | *Mirract* | Asignar teclas del teclado (WASD, flechas, espacio) a coordenadas táctiles del iPhone con perfiles guardados por app/juego. | Medio |
| 7 | **Transferencia de archivos y fotos (`AfcService` / `house_arrest`)** | *pymobiledevice3* / ecosistema iOS | Arrastrar archivos al marco o descargar fotos/documentos de apps compatibles sin jailbreak. | Medio–Alto |
| 8 | **OCR rápido de pantalla (copiar texto visible del iPhone)** | *Mirract* | Extraer texto de cualquier pantalla del iPhone al portapapeles del PC (evaluando motor liviano opcional sin inflar el instalador). | Medio |

### Prioridad Estratégica — Arquitectura mayor / Sin Modo Desarrollador

| # | Mejora | Referencia | Beneficio directo | Esfuerzo |
|---|---|---|---|---|
| 9 | **Control Bluetooth HID (`BlueZ` en Linux / `WinRT` en Windows)** | *phoneuse* + *Jalrux* | Controlar iOS con AssistiveTouch sin Modo Desarrollador, combinable con AirPlay o QuickTime USB. | Alto |
| 10 | **Captura USB H.264 sin Modo Desarrollador (QuickTime + GStreamer)** | *Jalrux* + *iMirror* | Video por USB solo con "Confiar en este equipo" (ya verificamos `usbmuxd 1.1.1` + `GStreamer 1.28.10` en tu Linux). | Alto |
| 11 | **Ventanas flotantes multi-iPhone simultáneas** | *Mirract* | Ver y controlar 2 o más iPhones a la vez en ventanas independientes (requiere refactorizar `desktop/session.cjs` a un mapa por `udid`). | Alto |

## Recomendación para ejecutar primero (Ola 5A)

Los ítems **#1 (Pinch-to-Zoom multitáctil)**, **#2 (Dock acoplable)**, **#3 (Apps favoritas + `Ctrl+K` + Reconectar 1 clic)**, **#4 (MCP completo: `tap`/`swipe`/`type_text`/`screenshot`)** y **#5 (Botones laterales + modo compacto)** se pueden implementar en paralelo con subagentes, 100 % MIT, sin dependencias externas y con impacto inmediato en el uso diario.

## Preguntas abiertas

- ¿Arrancamos con la **Ola 5A** (ítems #1 a #5 en paralelo por subagentes), prefieres incluir **#6 (Keymap)** / **#7 (Archivos)**, o prefieres saltar directo a **#9/#10 (Bluetooth HID / QuickTime USB sin Modo Desarrollador)**?
