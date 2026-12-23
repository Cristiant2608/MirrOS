<p align="center">
  <img src="docs/screenshots/mirros-logo.png" width="112" height="112" alt="Logo de MirrOS" />
</p>

<h1 align="center">MirrOS</h1>

<p align="center">
  <strong>Duplicación de pantalla, audio, grabación a 60 FPS y control HID para iPhone por Wi-Fi inalámbrico y USB</strong><br />
  <em>El <code>scrcpy</code> de código abierto para iOS 17.4–27 para duplicar y controlar tu iPhone desde PC (Windows, Linux y Android) — sin Mac, sin root y sin jailbreak.</em>
</p>

<p align="center">
  <strong><a href="README.md">🇺🇸 English</a></strong> ·
  <strong>🇪🇸 Español</strong> ·
  <strong><a href="ANDROID_PORT.md">🤖 Port Android</a></strong> ·
  <strong><a href="https://cristiant2608.github.io/MirrOS/es/">🌐 Sitio Web</a></strong> ·
  <strong><a href="https://github.com/Cristiant2608/MirrOS/releases/latest">⬇️ Descargar v1.7.0</a></strong> ·
  <strong><a href="https://github.com/Cristiant2608/MirrOS/discussions">💬 Discussions</a></strong>
</p>

<p align="center">
  <a href="https://github.com/Cristiant2608/MirrOS/releases/latest"><img src="https://img.shields.io/github/v/release/Cristiant2608/MirrOS?label=versi%C3%B3n&color=5269c4" alt="Última versión" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/releases"><img src="https://img.shields.io/github/downloads/Cristiant2608/MirrOS/total?label=descargas&color=247454" alt="Descargas" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/actions/workflows/packages.yml"><img src="https://github.com/Cristiant2608/MirrOS/actions/workflows/packages.yml/badge.svg" alt="Desktop Packages CI" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/actions/workflows/android.yml"><img src="https://github.com/Cristiant2608/MirrOS/actions/workflows/android.yml/badge.svg" alt="Android APK CI" /></a>
  <a href="https://github.com/Cristiant2608/MirrOS/releases/latest"><img src="https://img.shields.io/badge/plataformas-Windows%20x64%20%7C%20Linux%20x64%20%7C%20Android%20ARM64-blue" alt="Plataformas" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-lightgrey" alt="Licencia MIT" /></a>
</p>

**MirrOS** permite ver la pantalla, escuchar el audio en tiempo real, grabar vídeo a 60 FPS y **controlar tu iPhone desde PC por Wi-Fi local (sin cable) o por USB en Windows, Linux y Android (ARM64)** con baja latencia (alternativa de código abierto estilo `scrcpy` para **iOS 17.4–27 — iOS 17.4 / 18 / 26 / 27**, sin jailbreak, sin root y sin Mac). Incluye aplicación de escritorio (**React + Electron**), herramienta CLI (`mirros` / `ios-scrcpy`) y **app nativa autónoma para Android ARM64** (`android/`) con `usbmuxd` nativo integrado (`libusb` + `libplist`), decodificación HEVC por hardware (`MediaCodec`), audio AAC-ELD por USB y rotación automática a pantalla completa en horizontal mediante un cable directo USB-C.

> **Aclaración de plataformas y protocolo:** MirrOS funciona de forma **nativa en Linux (`.AppImage` y `.deb`, tanto en Wayland como en X11 con VA-API)**, **Windows 10/11 x64** y **Android ARM64**. Usa **Apple CoreDevice por USB y Wi-Fi local (RemotePairing)** para vídeo a 60 FPS, audio y control HID: **no** es exclusivo de Windows, **no** depende de AirPlay ni de Bluetooth HID/AssistiveTouch.

![Demo interactiva de MirrOS mostrando la pantalla simulada del iPhone, escritura en Notas, audio, portapapeles, cambio de idioma EN/ES y temas](docs/screenshots/mirros-demo.gif)

Todas las capturas y vistas animadas del repositorio muestran una pantalla simulada sin datos personales. Las pruebas automáticas y las pruebas con un teléfono físico se registran por separado en [Compatibilidad](docs/COMPATIBILIDAD.md) ([English](docs/COMPATIBILITY.md)).

### MirrOS en acción

<table>
  <tr>
    <td width="56%" align="center">
      <img src="docs/screenshots/floating-usage.gif" alt="Teléfono flotante sin bordes sobre el editor de código y terminal, con barra plegable, modo oscuro y rotación horizontal" /><br />
      <sub><strong>Flujo flotante Always-on-Top</strong> — iPhone compacto junto al editor y la terminal, controles plegables y giro instantáneo de 90°.</sub>
    </td>
    <td width="44%" align="center">
      <img src="docs/screenshots/desktop-workflow.webp" alt="Modo flotante de MirrOS junto al editor de código y terminal" /><br />
      <sub><strong>Espacio de trabajo lado a lado</strong> — Mantén tu iPhone visible mientras programas o pruebas apps.</sub>
    </td>
  </tr>
</table>

<details open>
<summary><strong>Explorar todas las vistas y modos de la interfaz</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/pantalla.png" alt="MirrOS Studio en tema Claro" /><br />
      <sub><strong>Studio (Claro)</strong> — Consola completa con métricas y atajos en vivo</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/oscuro.webp" alt="MirrOS Studio en tema Oscuro" /><br />
      <sub><strong>Studio (Oscuro)</strong> — Tema de bajo brillo para trabajar</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/audio.webp" alt="Controles de audio en tiempo real por USB en MirrOS" /><br />
      <sub><strong>Audio y vídeo en tiempo real</strong> — Activa audio USB AAC-ELD y estado del flujo</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/portapapeles.webp" alt="Sincronización bidireccional de portapapeles en MirrOS" /><br />
      <sub><strong>Portapapeles y texto</strong> — Envía texto directo del PC al iPhone</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/apariencia.webp" alt="Personalización de temas, puntero e idioma EN/ES en MirrOS" /><br />
      <sub><strong>Temas, escala e idioma EN/ES</strong> — 4 temas integrados y traducción instantánea</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-horizontal.webp" alt="Modo flotante horizontal de MirrOS tras girar 90 grados" /><br />
      <sub><strong>Modo flotante horizontal</strong> — Vídeo y marco girados 90° sin bordes</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-flotante.webp" width="230" alt="Modo flotante con controles laterales desplegados" /><br />
      <sub><strong>Controles flotantes desplegados</strong> — Botones rápidos junto a la pantalla</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/telefono-guardado.png" width="215" alt="Modo flotante con barra lateral plegada" /><br />
      <sub><strong>Controles flotantes plegados</strong> — Vista minimalista de solo pantalla</sub>
    </td>
  </tr>
</table>

</details>

---

## Características principales

| Característica | Descripción |
| --- | --- |
| **Wi-Fi inalámbrico y vídeo USB a 60 FPS** | Duplica por **Wi-Fi local** (RemotePairing Bonjour + QUIC) o USB en **iOS 17.4–27** con decodificación HEVC nativa por hardware vía WebCodecs, detección automática de escalones RVRA en Linux/VAAPI y alternativa automática por software PyAV (`economy`, `balanced` y `detail`). |
| **Centro de Conexiones y perfiles por dispositivo** | Selector unificado multi-iPhone **USB y Wi-Fi** en Desktop Studio: habilita Wi-Fi en 1 clic, alterna entre varios iPhones o entre USB/Wi-Fi sin `--udid` y conserva preferencias guardadas por UDID (tema, tamaño/posición flotante, modo de pantalla, auto-atenuación y siempre encima). |
| **Atenuación silenciosa OLED por HID (&lt;0,6 s)** | Atenúa la pantalla física OLED del iPhone en **menos de 0,6 segundos** mediante teclas estándar HID Consumer de brillo sin abrir Spotlight ni salir de tu app actual, y restaura automáticamente el nivel exacto de brillo por hardware al desconectar (más Reducir punto blanco opcional), manteniendo el espejo en el PC al 100 % de brillo. |
| **Control táctil HID, gestos e iconos reales de apps** | Toques normalizados, pulsación larga sostenida, rueda proporcional, gestos directos para **Centro de Control**, **Notificaciones** y **Selector de apps** (`Ctrl+M` / `Ctrl+Tab`), lanzador de apps instaladas con **iconos reales de iOS**, clic derecho para Inicio y puntero personalizable. |
| **Teclado del PC y portapapeles bidireccional** | Escritura directa con el teclado del PC y atajos nativos de iOS (`Ctrl+A`, `Ctrl+C`, `Ctrl+X`, `Ctrl+V` y `Ctrl+Z`) más sincronización bidireccional de texto Unicode e imágenes PNG. |
| **Visor de Cámara en vivo y aislamiento de micrófono** | Al abrir la app Cámara de iOS, MirrOS conmuta automáticamente al visor en directo vía DVT Instruments sin bloqueos por el error CoreDevice `9022`. |
| **Grabación de pantalla y audio (`Ctrl+Shift+R`)** | Exporta grabaciones WebM/MP4 a 60 FPS con audio y capturas PNG (`Ctrl+P`). |
| **Audio AAC-ELD en tiempo real** | Reproducción PCM mediante `AudioWorklet` con búfer adaptable (120–240 ms) y controles de volumen independientes. |
| **Teléfono flotante, batería en barra lateral y estado Lock / AOD en vivo** | Abre por defecto en una vista compacta sin bordes con barra acoplable (`right`/`left`/`bottom`), menú `⋯`, botones laterales interactivos (Volumen +/−, Encendido), barra Inicio/Multitarea, deslizador de opacidad flotante, telemetría de batería, detección en vivo de **bloqueo / modo AOD** (`Ctrl+L` / `Ctrl+U`), `PasscodeOverlay`, modo Compact UI / texto compacto y cambio en 1 clic al panel **Studio**. |
| **Diagnóstico, telemetría y recuperación inteligente** | **System Doctor** interactivo, insignia de calidad de conexión con latencia P95 y telemetría de bloqueos VFR, recuperación inteligente Wi-Fi → USB (`recommendConnectionMethod`), watchdog de entradas huérfanas y token local opcional (`MIRROS_AUTH_TOKEN=1`). |
| **Herramientas avanzadas: lanzador, zoom, keymap, archivos, OCR y GPS** | Lanzador rápido `Ctrl+K` con favoritos, **Pinch-to-Zoom** multitáctil con `Ctrl+Wheel`, **mapa táctil (Touch Keymap)** configurable (`WASD`/personalizado), transferencia segura **AFC** (`/Downloads` y `/DCIM`), **OCR en pantalla** en memoria (`tesseract`), **simulación GPS** (`DvtProvider`/`LocationSimulation`), ciclado de velocidad de scroll y modo de audio solo en PC. |
| **Automatización, MCP y motores opcionales** | Servidor local **MCP stdio** (`mirros --mcp`, 13 herramientas con bloqueo fail-closed), ejecutor externo opcional **AirPlay** (`uxplay`), módulo QuickTime USB GStreamer, abstracción Bluetooth HID y gestor de sesiones multi-iPhone. |
| **Ajustes de Rendimiento / Accesibilidad en vivo** | Conmuta *Reducir movimiento*, *Reducir transparencia* y *Aumentar contraste* directamente desde MirrOS para maximizar la nitidez HEVC. |
| **Interfaz bilingüe (`EN` / `ES`)** | Inglés por defecto con cambio instantáneo a Español en un clic desde la barra superior, los controles flotantes o la pestaña Apariencia. |
| **Soporte nativo autónomo para Android ARM64 (USB-C directo)** | Duplica y controla un iPhone directamente desde una tablet o móvil Android (Android 8.0+ / ARM64, sin root, sin PC y sin Wi-Fi) con `usbmuxd` JNI integrado, decodificación HEVC por hardware (`MediaCodec`), audio USB AAC-ELD nativo, grabación directa a MP4 y rotación automática a pantalla completa en landscape. Ver [Guía del port Android](ANDROID_PORT.md). |

---

## Comparativa de MirrOS

| Capacidad | **MirrOS** | **macOS iPhone Mirroring** | **AirPlay / UxPlay** | **Herramientas GPL solo Windows** |
| --- | --- | --- | --- | --- |
| **Plataformas anfitrionas** | **Windows, Linux y Android ARM64** | Solo macOS Sequoia+ | Windows, Linux, macOS | Solo Windows |
| **Licencia** | **MIT (Gratis y Código Abierto)** | Propietaria (Apple) | GPL / Propietaria | GPL / Cerrada |
| **Control táctil HID y teclado** | **Sí** (táctil, gestos, atajos, portapapeles) | Sí | No (solo visualización) | Limitado / solo USB |
| **Wi-Fi inalámbrico + USB** | **Ambos** (RemotePairing Wi-Fi + USB) | Wi-Fi / Continuidad | Solo Wi-Fi | Solo USB (habitualmente) |
| **Vídeo, audio y grabación** | **HEVC 60 FPS + audio AAC-ELD + grabación integrada** | Vídeo + audio (sin grabadora integrada) | Vídeo + audio (según receptor) | Varía según herramienta |
| **Sin Mac y sin Jailbreak** | **Sin Mac, sin jailbreak y sin app en iOS** | Requiere Mac Apple Silicon / T2 | Sin jailbreak | Sin jailbreak |
| **Versiones de iOS** | **iOS 17.4 / 18 / 26 / 27** | iOS 18+ | iOS 9+ | iOS 17+ |

---

## Descargar los portátiles

Descarga los archivos desde [GitHub Releases](https://github.com/Cristiant2608/MirrOS/releases/latest):

| Archivo | Uso |
| --- | --- |
| `Mirros-1.7.0-Windows.exe` | Portátil Windows x64: descargar y abrir. |
| `Mirros-1.7.0-Linux-x64.AppImage` | Portátil Linux x64: dar permiso de ejecución (`chmod +x`) y abrir. |
| `Mirros-1.7.0-Linux-x64.deb` | Paquete nativo Debian / Ubuntu x64: `sudo apt install ./Mirros-1.7.0-Linux-x64.deb`. |
| `Mirros-1.7.0-Source.zip` | Código fuente de la misma versión. |
| `SHA256SUMS.txt` | Sumas SHA-256 de los archivos publicados. |

En Linux:

```bash
chmod +x Mirros-1.7.0-Linux-x64.AppImage
./Mirros-1.7.0-Linux-x64.AppImage
```

---

## Conexión por Wi-Fi

1. Conecta el iPhone desbloqueado por USB, acepta «Confiar» y activa el modo de desarrollador.
2. En la aplicación de escritorio, selecciona **Habilitar Wi-Fi** con el cable conectado. Mantén ambos equipos en la misma red local.
3. Retira el cable con el iPhone desbloqueado y elige **Usar Wi-Fi**. Si el teléfono no aparece, abre **Conexiones** y pulsa **Buscar de nuevo**. También puedes introducir la IP local de un iPhone ya enlazado. Las redes de invitados pueden bloquear la comunicación entre equipos.

MirrOS reutiliza la dirección de red autenticada para iniciar el video. En Android se sigue necesitando una conexión USB directa.

## Requisitos

- iPhone desbloqueado, cable USB de datos y confianza concedida al ordenador.
- Modo Desarrollador activado en *Ajustes → Privacidad y seguridad*.
- **iOS 17.4–27** (incluyendo iOS 17.4, iOS 18, iOS 26 y iOS 27) para el túnel USB y Wi-Fi local en espacio de usuario; las versiones anteriores (iOS 17.0–17.3) requieren un túnel externo.
- Linux: servicio `usbmuxd`. Windows: *Apple Mobile Device Service* (instalado mediante Dispositivos Apple o iTunes).
- Android (ARM64): Android 8.0+ (API 26+) con soporte **USB Host / OTG** y cable **USB-C a USB-C de datos** (sin root; `usbmuxd` viene integrado dentro del APK). En la notificación USB de Android selecciona **«USB controlado por: Este dispositivo»** si es necesario.

---

## Instalar desde el código

### Linux

```bash
git clone https://github.com/Cristiant2608/MirrOS.git
cd MirrOS
./setup.sh
mirros --diagnose
mirros
```

### Windows (PowerShell)

```powershell
.\setup.ps1
.\mirros.cmd --diagnose
.\mirros.cmd
```

También está disponible el instalador guiado `scripts/install.ps1`.

### Abrir el escritorio desde el código

```bash
pnpm install
node node_modules/electron/install.js
pnpm run build
pnpm start
```

### Compilar la app de Android (APK ARM64) desde el código

Requiere JDK 17/21, Android SDK (`compileSdk 36`, NDK `27.1.12297006`, CMake `3.22.1`) y Python 3.12 (usado en tiempo de compilación por Chaquopy):

```bash
cd android
./gradlew :app:assembleDebug --no-daemon
# Salida: android/app/build/outputs/apk/debug/app-debug.apk
```

En Windows PowerShell usa `.\gradlew.bat :app:assembleDebug --no-daemon`. Consulta la arquitectura, configuración USB-C, pruebas en hardware real y limitaciones en [ANDROID_PORT.md](ANDROID_PORT.md) y [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## Comando de terminal (`mirros` / `ios-scrcpy`)

| Opción | Comportamiento |
| --- | --- |
| `--diagnose` | Comprueba entorno, navegador y detección USB sin transmitir. |
| `--probe-displays [N]` | Diagnóstico experimental por USB. Enumera las pantallas y registra cambios durante 1 a 120 muestras (una por defecto). Requiere un iPhone ya emparejado. No captura imágenes ni envía controles. |
| `--version` | Muestra la versión instalada. |
| `--port PUERTO` | Usa un puerto de 1 a 65535; por defecto busca uno libre desde 8080. |
| `--udid UDID` | Selecciona el teléfono; obligatorio cuando hay varios. |
| `--browser RUTA` | Selecciona un navegador Chromium. |
| `--audio` / `--no-audio` | Activa o desactiva el audio inicial del visor. |
| `--force-software` | Fuerza la decodificación de video por software (MJPEG con PyAV). |
| `--video-quality {economy,balanced,detail}` | Selecciona el perfil de calidad/rendimiento para el video por software. |
| `--app-switcher` | Abre el selector de aplicaciones en segundo plano (multitarea) en una sesión activa. |
| `--list-apps` | Lista en la terminal las aplicaciones de usuario instaladas en el iPhone. |
| `--floating` / `--studio` | Abre la vista compacta de solo teléfono flotante (por defecto) o el panel completo Studio (`--studio`). |
| `--lang {en,es}` | Define el idioma inicial de la interfaz (`en` para inglés, `es` para español; también conmutable en la ventana). |
| `--mcp` | Inicia el servidor local MCP stdio (13 herramientas con bloqueo fail-closed) para automatización y agentes IA. |
| `--no-userspace` | Usa un túnel externo para el dispositivo. |

---

## Atajos de teclado (con el visor enfocado)

| Acción | Atajo |
| --- | --- |
| Pantalla de inicio | `Ctrl + H` o clic derecho |
| Lanzador rápido de apps (con favoritos) | `Ctrl + K` |
| Zoom multitáctil (Pinch-to-Zoom) | `Ctrl + Wheel` |
| Selector de apps (Multitarea) | `Ctrl + M` o `Ctrl + Tab` |
| Grabación de pantalla y audio | `Ctrl + Shift + R` |
| Captura PNG | `Ctrl + P` |
| Bloquear iPhone / Reposo AOD | `Ctrl + L` |
| Despertar y desbloquear | `Ctrl + U` |

---

## Solución de problemas (Síntoma → Solución)

| Síntoma | Solución |
| --- | --- |
| **Persiste «Conecta tu iPhone por USB»** | Usa un cable USB de datos (no solo de carga). En Windows comprueba que *Apple Mobile Device Service* (Dispositivos Apple o iTunes) esté activo. En Linux ejecuta `sudo systemctl enable --now usbmuxd`. |
| **«Desbloquea tu iPhone y pulsa Confiar»** | Mantén el iPhone desbloqueado al conectarlo, pulsa **Confiar en este ordenador** e introduce tu código. |
| **No aparece Modo Desarrollador en Ajustes** | Ejecuta `mirros` una vez con el cable USB conectado para activar la opción y abre *Ajustes → Privacidad y seguridad → Modo Desarrollador*. |
| **El iPhone por Wi-Fi no aparece al desconectar el cable** | Comprueba que ambos equipos estén en la misma red local (no de invitados), abre **Centro de Conexiones → Buscar de nuevo** o introduce la IP local del iPhone enlazado. |
| **Error CoreDevice `9022` (Cámara o micrófono en uso)** | Restricción normal de iOS mientras la cámara o el micrófono están activos; MirrOS cambia automáticamente al **visor DVT en directo** y reanuda los 60 FPS al salir de la cámara. |
| **Pantalla negra en AOD / Reposo o bajos FPS en Linux** | Pulsa **Despertar (`Ctrl + U`)** para salir de Reposo. En GPUs Linux sin decodificación HEVC VA-API, ejecuta `mirros --force-software --video-quality balanced`. |
| **Android USB-C no detecta el iPhone** | Usa un cable USB-C a USB-C de datos y cambia la notificación USB de Android a **«USB controlado por: Este dispositivo»** (`data_role=host`). |

---

## Documentación y enlaces

- [🇺🇸 English README](README.md)
- [🤖 Port nativo para Android ARM64 (ANDROID_PORT.md)](ANDROID_PORT.md)
- [Guía de uso](docs/USO.md)
- [Arquitectura y responsabilidades](docs/ARQUITECTURA.md)
- [Compatibilidad y validación física](docs/COMPATIBILIDAD.md)
- [Hoja de ruta (Roadmap)](docs/ROADMAP.md)
- [Cómo contribuir](CONTRIBUTING.md)
- [Política de seguridad](SECURITY.md)
- [Historial de cambios](CHANGELOG.md)
- [Licencias de terceros (Android)](THIRD_PARTY_LICENSES.md)

El código de MirrOS usa la licencia [MIT](LICENSE). Las dependencias de terceros mantienen sus licencias originales; consulta [NOTICE](desktop/NOTICE.txt) y [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
