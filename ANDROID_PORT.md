# MirrOS-Android — Port nativo de MirrOS para Android ARM64

Port completamente autónomo de [MirrOS](https://github.com/Cristiant2608/MirrOS) para Android ARM64 (`arm64-v8a`), diseñado para duplicar y controlar un iPhone (iOS 17.4+, verificado en **iPhone Air con iOS 27.2.1**) directamente desde una tablet/teléfono Android (verificado en **Samsung Galaxy Tab A9 / SM-X110 con Android 16**) mediante un único cable **USB-C a USB-C**, sin PC, sin servidor externo, sin Wi-Fi durante la duplicación, sin root y sin jailbreak.

---

## Arquitectura técnica

```
[ iPhone (USB-C) ]
       │  USB Bulk (Apple usbmux: class 0xFF, subclass 0xFE, protocol 0x02)
       ▼
[ Android UsbManager / UsbDeviceConnection ]  (sin root)
       │  fileDescriptor (usbfs)
       ▼
[ libmirros_usbmuxd.so (C / Android NDK / JNI) ]
  • libusb 1.0.30 (LIBUSB_OPTION_NO_DEVICE_DISCOVERY + libusb_wrap_sys_device)
  • usbmuxd (TCP loopback 127.0.0.1:27015, persistencia de pairing en filesDir/lockdown)
  • libplist + libimobiledevice-glue
       │  TCP 127.0.0.1:27015 (USBMUXD_SOCKET_ADDRESS)
       ▼
[ Chaquopy Python 3.12 (arm64-v8a) ]
  • Código original reutilizado sin modificar: src/mirros/*
  • pymobiledevice3==11.78.1 + UserspaceRsdTunnel (pmd-pytcp IPv6/TCP/UDP en espacio de usuario, sin root)
  • Emparejamiento Lockdown, verificación/revelado AMFI de Modo Desarrollador, auto-mount DDI
  • ScreenStreamServer (HTTP/WebSocket loopback 127.0.0.1:8765, TCP_NODELAY)
  • Passthrough AAC-ELD en /audio.bin (sin FFmpeg/PyAV)
       │  Loopback 127.0.0.1:8765
       ▼
[ App nativa Android (Kotlin + Jetpack Compose) ]
  • HevcVideoPlayer: decodificación HEVC por hardware (MediaCodec c2.mtk.hevc.decoder, KEY_LOW_LATENCY=1) directo a TextureView con rotación automática GPU y pantalla completa landscape sin pérdida de frames
  • AacEldAudioPlayer: decodificación AAC-ELD nativa (c2.android.aac.decoder perfil 39, 48 kHz estéreo) -> AudioTrack baja latencia
  • MirrosApiClient: WebSocket binario mirros-control-v1 (táctil y teclado HID) + REST (botones, gestos, portapapeles, apps, batería, orientación, AOD, estilo iOS, visor DVT de cámara)
  • ScreenRecorder: grabación directa a MP4 (MediaMuxer sin recodificación) + capturas PNG desde TextureView
```

---

## Instalación y conexión

### 1. Instalar el APK
- Descarga `MirrOS-Android-arm64.apk` de la versión **Android preview** más reciente en [Releases](https://github.com/Cristiant2608/MirrOS/releases). Los controles del PR también publican el APK como artefacto en [Android ARM64 APK](https://github.com/Cristiant2608/MirrOS/actions/workflows/android.yml).
- Los APK de prueba de los PR y las versiones preliminares anteriores a la firma persistente usan una firma de depuración. El primer cambio a un APK firmado para distribución puede requerir retirar la compilación de depuración, lo que elimina los ajustes y emparejamientos locales. Las siguientes actualizaciones de distribución usan la misma clave y un código de versión creciente.
- Por ADB:
  ```bash
  adb install -r MirrOS-Android-arm64.apk
  ```
- O copiando el `.apk` a la tablet e instalándolo desde el gestor de archivos.

### 2. Conectar el iPhone por USB-C a USB-C
1. Abre **MirrOS** en la tablet Android.
2. Conecta el **iPhone** directamente a la tablet con un cable **USB-C a USB-C de datos**.
3. **Rol USB-C en Android (Samsung One UI):** si Android negocia el rol al revés, abre la notificación USB de Android y selecciona:
   - **USB controlado por:** `Este dispositivo` (la tablet actúa como USB Host).
   - **Usar USB para:** `Transferir imágenes` (o `Transferir archivos`).
4. Concede el permiso de **USB Host** a MirrOS cuando Android lo solicite.
5. Desbloquea el iPhone y pulsa **«Confiar»** (el registro de emparejamiento se guarda localmente en la tablet para futuras sesiones).
6. Asegúrate de tener activado **Modo desarrollador** en el iPhone (`Ajustes > Privacidad y seguridad > Modo desarrollador`). Si está desactivado, MirrOS revela la opción automáticamente mediante AMFI.

---

## Compilación local desde el código fuente

Requisitos detectados y utilizados localmente:
- JDK 17 o 21 (`JAVA_HOME`)
- Android SDK (`compileSdk 36`, NDK `27.1.12297006`, CMake `3.22.1`)
- Python 3.12 (usado por Chaquopy en tiempo de compilación)

```powershell
cd android
.\gradlew.bat :app:testDebugUnitTest :app:lintDebug :app:assembleDebug --no-daemon
```

El APK generado queda en `android/app/build/outputs/apk/debug/app-debug.apk`.

### Candidatos firmados

Desde **Actions → Android ARM64 APK**, ejecuta el workflow en `main` con `signed_candidate`. GitHub Actions usa un almacén PKCS#12 con alias `mirros`, configurado en los secretos `MIRROS_ANDROID_KEYSTORE_BASE64` y `MIRROS_ANDROID_KEYSTORE_PASSWORD`. Conserva una copia segura de esa clave para poder firmar actualizaciones.

El artefacto `MirrOS-Android-arm64-signed` contiene el APK que se debe instalar y validar. Comprueba una instalación limpia y una actualización, reconexión USB, rotación, audio y grabación. Al publicar, usa ese mismo APK y su SHA-256.

---

## Pruebas reales realizadas (Galaxy Tab A9 + iPhone Air)

Los resultados siguientes fueron reportados por el autor del port. No sustituyen una prueba física del APK exacto publicado por CI. La revisión del PR comprueba compilación limpia, lint, conversión HEVC, cancelación de sesiones y controles de escritorio; la validación USB/audio/grabación en hardware de esta revisión está pendiente.

Probado en hardware real (**Samsung Galaxy Tab A9 / SM-X110 / Android 16** conectado por cable **USB-C a USB-C** a **iPhone Air / iOS 27.2.1**, sin PC ni Wi-Fi para la duplicación):

- **Autotest de módulos Python/MirrOS en dispositivo:** `26 / 26` módulos importados sin errores (`imports_failed: {}`), `mirros.adapter.configure_viewer() == "ok"`.
- **Handshake `usbmuxd` nativo:** `libusb 1.0.30` + `usbmuxd` escuchando en `127.0.0.1:27015`, `ReadBUID` y `ListDevices` OK.
- **Detección y emparejamiento USB real:** iPhone Air (`05ac:12a8`) detectado, abierto vía `UsbDeviceConnection.fileDescriptor`, emparejado y record guardado en `/data/user/0/com.mirros.android/files/lockdown/`.
- **Túnel CoreDevice sin root:** `UserspaceRsdTunnel` (`pmd-pytcp`) establecido en `< 0.5 s` sobre `CoreDeviceProxy`.
- **Developer Disk Image:** verificada como montada (y soporte de `auto_mount` integrado para primer montaje).
- **Video HEVC por hardware y auto-rotación:** `c2.mtk.hevc.decoder` (`hw=true`) decodificando `1264×2752` directo a `TextureView` con rotación automática a pantalla completa landscape (siguiendo `/orientation` cada `800 ms`, preservando la instancia de `TextureView` vía `movableContentOf` y `MediaCodec.setOutputSurface` sin cortes).
- **Audio USB AAC-ELD:** `DisplayService.start_audio_stream` (`PT=101`) + `c2.android.aac.decoder` (perfil ELD 39) + `AudioTrack` (`AUDIO_OUTPUT_FLAG_FAST`).
- **Control binario y telemetría:** WebSocket `mirros-control-v1` conectado; `/health` (`{"healthy":true}`), `/battery` (`capacity: 55, charging: true`), `/info` (`{"model":"iPhone Air"}`) y `/apps` verificados en vivo.
- **Perfilado de rendimiento (`top -H`):** tras eliminar el flujo continuo de syslog `DEBUG/INFO` de `OsTraceService` y elevar prioridad (`nice -10`) + `TCP_NODELAY` + buffers de 512 KB, la carga de CPU del hilo Python bajó de `92.5%` a `29.6%` (con `570/800%` de CPU libre en la tablet).

---

## Limitaciones reales conocidas

1. **Carga por USB-C (rol de energía):** por especificación física de USB-C, uno de los dos extremos debe suministrar `5V` en `VBUS` para mantener vivo el enlace de datos (0 W en ambos sentidos desconecta el cable). Además, Android restringe el cambio programático del rol de energía USB-C (`UsbPort.setRoles()`) al permiso de sistema `android.permission.MANAGE_USB` (inaccesible para apps sin root). En la Samsung Galaxy Tab A9, el puerto USB-C sí soporta el rol combinado `power_role=sink + data_role=host` (`dumpsys usb`), pero al quedar por defecto en `power_role=source` entrega ~7.5–10 W al iPhone (~2.7 A de descarga total medida en la tablet). Opciones reales: (a) en la notificación USB de Samsung One UI, desactivar **«Cargar dispositivo conectado»** / elegir **«Cargar esta tableta»** manteniendo **«USB controlado por: Este dispositivo»** (si el iPhone acepta el *USB-PD Power Role Swap*, la tablet deja de cargar al iPhone), o (b) usar un pequeño **hub/adaptador USB-C con entrada PD** conectado a un cargador externo para no drenar la batería de ninguno de los dos dispositivos.
2. **Primer montaje de Developer Disk Image (DDI):** si el iPhone aún no tiene la DDI montada (por ejemplo tras un reinicio de iOS), la primera descarga y personalización de la DDI requiere acceso temporal a Internet (igual que en MirrOS de escritorio). Una vez montada/cacheada, la duplicación funciona 100% sin conexión.
3. **iOS < 17.4:** la arquitectura sin root usa `CoreDeviceProxy` (`UserspaceRsdTunnel`), disponible a partir de **iOS 17.4**. Dispositivos con iOS 17.0–17.3 requieren RemotePairing/tunneld externo.
4. **Control de cámara en iOS:** al abrir la app Cámara en el iPhone, iOS suspende `DisplayService` (error `9022`); MirrOS-Android libera la sesión y permite usar el visor en vivo por DVT + botón disparador, o pausar/reanudar manualmente desde el panel Pantalla.

---

## Alineación con v1.7.1

Verificado en `android/app/build.gradle.kts` frente a `pyproject.toml`:

- **`versionName`:** se lee dinámicamente de `pyproject.toml` (`version = "1.7.1"`) mediante regex en tiempo de compilación, por lo que coincide con `v1.7.1`.
- **`versionCode`:** toma el valor de `MIRROS_ANDROID_VERSION_CODE` (obligatorio `> 1` cuando se configuran `MIRROS_ANDROID_KEYSTORE` / `MIRROS_ANDROID_KEYSTORE_PASSWORD` para APK firmados) o `1` por defecto en compilaciones debug sin firma.
- **Pin de `pymobiledevice3`:** se extrae dinámicamente de `pyproject.toml` (`pymobiledevice3==11.78.1`) y se instala en Chaquopy con `install(mobileRequirement)`.
- **Validación en hardware:** las pruebas reales documentadas arriba corresponden al reporte previo del autor; la validación física del APK firmado correspondiente a `v1.7.1` sigue pendiente.
