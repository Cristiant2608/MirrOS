# Mejoras para MirrOS a partir de cinco proyectos abiertos

Identificar qué técnicas de otros proyectos pueden mejorar la experiencia de usar el iPhone desde MirrOS y cómo comprobar su impacto.

## Alcance

- Revisar [Jalrux/iphone-control](https://github.com/Jalrux/iphone-control), [iscrcpy](https://github.com/xiaozhuai/iscrcpy), [phoneuse](https://github.com/lxe/phoneuse), [Derrors/iphone-control](https://github.com/Derrors/iphone-control) y [UxPlay](https://github.com/FDH2/UxPlay).
- Comparar sus funciones con las de MirrOS y señalar qué mejoras merece la pena evaluar.
- Investigar todas las alternativas de conexión y ofrecer las que funcionen en cada plataforma. El usuario pidió distribuir el trabajo entre subagentes.
- Cubrir las cuatro áreas solicitadas. Evaluar rendimiento y estabilidad, arquitectura, funciones nuevas y experiencia de usuario.

## Propuestas para evaluar

### Rendimiento y estabilidad

[Jalrux](https://github.com/Jalrux/iphone-control) mide cuánto tarda en verse el resultado de un toque. [phoneuse](https://github.com/lxe/phoneuse/blob/master/tools/latency.py) aporta una herramienta de medición. En MirrOS, [el indicador actual](../../frontend/src/connections.mjs) mide la confirmación del control. Probar una pantalla de referencia y medir desde el clic hasta el cambio visible por USB y Wi-Fi, en ventana normal y flotante.

[UxPlay](https://github.com/FDH2/UxPlay/blob/master/renderers/video_renderer.c#L626-L664) usa marcas de tiempo para sincronizar video. [MirrOS](../../frontend/src/video.js) ya pide una imagen completa si se acumulan fotogramas. Evaluar también el tiempo que llevan esperando. Medir el percentil 95 del retraso, pausas superiores a 250 ms, uso de CPU y sincronía de audio a 30 y 60 FPS.

### Arquitectura

Probar primero mejoras en el motor actual. Separar las mediciones de transporte, decodificación y presentación. [La política de recuperación](../../desktop/connection-policy.cjs) puede esperar hasta 30 segundos antes de considerar USB durante un reintento Wi-Fi. Evaluar el cable al detectar el mismo iPhone y respetar las preferencias de cambio, la grabación y la desconexión manual.

### Alternativas de conexión

**Propuesta de interfaz.** Mostrar «Ver y controlar» y «Solo ver» con el método recomendado, sus requisitos y un selector avanzado. Separar la fuente de video del método de control. Si se pierde el control, indicar qué sigue disponible antes de ofrecer otro método.

- **CoreDevice por USB o Wi-Fi.** Mantener la ruta actual de MirrOS como referencia para las pruebas de control, grabación y audio.
- **AirPlay.** Evaluar [UxPlay](https://github.com/FDH2/UxPlay#readme) como receptor externo de video y audio por red local. Verificar GStreamer, descubrimiento y sincronía en Linux y Windows. Revisar la distribución bajo GPLv3 o posterior antes de incluirlo en instaladores.
- **Video USB sin modo desarrollador.** Reproducir en Linux la [captura H.264 de Jalrux](https://github.com/Jalrux/iphone-control#requirements) con confianza USB, usbmuxd posterior a 1.1.1 y GStreamer. Validar en iOS 27.4. La compatibilidad en Windows está pendiente.
- **Control Bluetooth en Linux.** Comparar Bluetooth LE de Jalrux con [Bluetooth clásico de phoneuse](https://github.com/lxe/phoneuse/blob/master/ARCHITECTURE.md#L22-L34). Verificar AssistiveTouch, convivencia con otros periféricos y restauración de BlueZ.
- **Control Bluetooth en Windows.** Evaluar [Bluetooth LE con WinRT](https://github.com/lxe/phoneuse/blob/master/docs/WINDOWS.md), comprobando adaptador, emparejamiento y calibración. Evaluar el puente ESP32-S3 de [iscrcpy](https://github.com/xiaozhuai/iscrcpy) como accesorio opcional si el adaptador falla. Medir precisión del puntero, escritura y reconexión con cada fuente de video.
- **WebDriverAgent.** Evaluar la ruta de [Derrors](https://github.com/Derrors/iphone-control) para versiones anteriores a iOS 27. Considerar el coste de configurar el modo desarrollador, la cuenta y la renovación de firma.

Validar cada combinación en hardware antes de mostrarla como compatible. Registrar tiempo hasta la primera imagen, respuesta al primer gesto, consumo y recuperación tras un corte. Ninguna alternativa revisada demuestra control independiente con el teléfono bloqueado.

### Funciones nuevas

Para automatización local, estudiar [la espera de cambios y la recuperación del control de phoneuse](https://github.com/lxe/phoneuse/blob/master/ARCHITECTURE.md), con autorización por sesión y cancelación al bloquear. Revisar dependencias y licencias antes de incorporar componentes.

### Experiencia de usuario

Inspirarse en [iscrcpy](https://github.com/xiaozhuai/iscrcpy) para mostrar la calidad de conexión por dispositivo y [liberar entradas abandonadas](https://github.com/xiaozhuai/iscrcpy/blob/d75aeab56a4a07f981880ea7a6d9d69875bc5eeb/firmware/src/control_server.cpp#L306-L316) tras un corte sin interrumpir pulsaciones largas. Adaptar [doctor de Derrors](https://github.com/Derrors/iphone-control/blob/300074b42ea2576152a3a514fa60dc4491dc4c61/crates/ictl-daemon/src/doctor.rs#L8-L45) al [diagnóstico de MirrOS](../../src/mirros/diagnostics.py) con una solución concreta para cada fallo confirmado de instalación, confianza, túnel o video.

### Política de gestión de conexiones (decidida)

- **Automático inteligente con confirmación:** MirrOS detecta las alternativas disponibles, recomienda la mejor (priorizando control completo sobre solo visualización) y **pide confirmación antes de cambiar de método o degradar a solo visualización** (respetando además grabaciones activas y desconexiones manuales).

## Avance implementado (Ola 1)

- **Reconexión inteligente Wi-Fi → USB y recomendación de métodos:** `desktop/connection-policy.cjs` y `desktop/session.cjs` evalúan inmediatamente un candidato USB del mismo iPhone durante el backoff de 30 s por Wi-Fi (respetando grabación activa y preferencias) e incorporan `recommendConnectionMethod()` bajo la política de confirmación inteligente (`tests/connection_policy.test.cjs`).
- **Telemetría de latencia P95, fotogramas envejecidos y liberación de entrada:** `frontend/src/video.js` mide latencia P95 (últimos 60 fotogramas), pausas > 250 ms y solicita keyframe (`/pli`) ante colas estancadas; `frontend/src/connections.mjs` añade `connectionQuality()`; `frontend/src/input.js` libera toques abandonados al perder visibilidad, foco o transporte sin interrumpir pulsaciones largas activas.
- **Diagnóstico estructurado tipo `doctor`:** `src/mirros/diagnostics.py` añade `run_doctor_checks()` con soluciones concretas por plataforma para Python, `pymobiledevice3`, `usbmuxd`, portapapeles y motores opcionales (`tests/test_diagnostics.py`).

## Auditoría de entorno y licencias para Ola 2 (Linux CachyOS)

- **Listos en este equipo:** `usbmuxd 1.1.1` (activo), `GStreamer 1.28.10` (`avdec_h264`, `vah264dec`, `nvh264dec`, `appsink`), `avahi-daemon` (activo) y `BlueZ 5.88` (activo con controlador Bluetooth).
- **Faltante opcional:** `uxplay` (no instalado; requiere AUR o compilación local) y `gst-plugins-good` (`autovideosink`, solo si se usa ventana externa de UxPlay).
- **Frontera de licencias:** MirrOS y los cuatro repositorios de referencia (`Jalrux/iphone-control`, `xiaozhuai/iscrcpy`, `lxe/phoneuse`, `Derrors/iphone-control`) son **MIT**; `FDH2/UxPlay` es **GPLv3+**. Para mantener MirrOS bajo MIT sin obligaciones GPLv3, `uxplay` debe descubrirse e invocarse **estrictamente como subproceso externo instalado por el usuario** (nunca enlazado ni copiado en el repositorio).

## Preguntas abiertas

- ¿Qué acciones tendría permitido ejecutar la automatización local?
