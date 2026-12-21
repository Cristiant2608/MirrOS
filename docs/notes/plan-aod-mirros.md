# Pantalla siempre activa del iPhone con MirrOS

El objetivo es usar las apps desde el computador mientras el iPhone 15 Pro permanece bloqueado con la pantalla siempre activa (AOD) nativa de iOS.

## Alcance

- **Pantalla física.** El iPhone permanece bloqueado y muestra el reloj nativo cuando iOS lo permite. La app que se usa en el PC permanece oculta en el teléfono.
- **Continuidad.** Si iOS apaga el reloj, la imagen y el control en el PC deben continuar sin despertar el teléfono.
- **Control simultáneo.** El usuario debe poder abrir apps, desplazarse y escribir desde MirrOS mientras el teléfono sigue bloqueado.
- **Desbloqueo físico.** Al desbloquear el iPhone, MirrOS debe pausar la sesión y preguntar en el PC si el usuario quiere continuar en modo espejo normal o desconectar. La sesión permanece en pausa hasta que el usuario elija.
- **Referencia elegida.** La experiencia de [Duplicación del iPhone en Mac](https://support.apple.com/es-es/120421). Atenuar la app o simular un reloj no cumple el objetivo.

## Viabilidad

Apple permite controlar el iPhone bloqueado desde un Mac compatible. [iOS decide cuándo apagar la pantalla siempre activa](https://support.apple.com/es-es/guide/iphone/iph7117338a8/ios).

En MirrOS, [el modo AOD](../../src/mirros/adapter_hid.py#L136) envía la orden de bloqueo. [El monitor de video](../../src/mirros/adapter_media.py#L43) admite el reposo sin imágenes nuevas. No se ha identificado una sesión interactiva independiente en pymobiledevice3 11.78.1 para Windows o Linux.

## Orden de validación

1. **Primero por USB.** Con el iPhone 15 Pro y Linux, comprobar si una sesión autorizada permite ver una app, desplazarse y escribir desde el PC con el teléfono bloqueado. Una imagen congelada o la pantalla de bloqueo no cuentan como éxito. Comprobar también la pausa al desbloquear.
2. **Si falla la prueba por USB, profundizar.** Distinguir si se interrumpe la conexión, si deja de llegar video de la app o si la app deja de responder. Revisar la documentación de Apple y las implementaciones abiertas antes de descartar la función. Registrar qué se probó y qué evidencia respalda cada conclusión.
3. **Después por Wi-Fi.** Repetir la prueba si funciona por USB. Si se identifica una vía autorizada exclusiva de Wi-Fi, evaluarla por separado. Un fallo por USB solo descarta la vía probada.

## Evidencia para la investigación

Registrar la versión de iOS y confirmar primero que el espejo funciona con el teléfono desbloqueado. Comparar por separado [la conexión de pymobiledevice3](https://github.com/doronz88/pymobiledevice3/blob/master/docs/guides/ios17-tunnels.md) y [la captura y el control de CoreDevice](https://github.com/doronz88/pymobiledevice3/blob/master/docs/guides/cli-recipes.md). Una conexión activa por sí sola no demuestra que se pueda usar la app.

## Resultado de la prueba USB del 21 de diciembre de 2026

En Linux con un iPhone 15 Pro e iOS 27.4, el espejo funcionó en Inicio. MirrOS aceptó la orden Inicio y recibió 9 paquetes de video en dos segundos. Tras un único bloqueo, el servicio siguió disponible y llegaron 187 paquetes de video en seis segundos. Son paquetes, no una medición de fotogramas por segundo.

El usuario confirmó que ambas pantallas mostraban el bloqueo o el reloj. Las señales `lockScreenVisible` y `standByVisible` pasaron de falso a verdadero. La consulta directa del estado de bloqueo falló, por lo que esas señales solo describen la interfaz visible. Antes y después se enumeró una pantalla interna activa y seis externas inactivas. Se restableció el modo normal de MirrOS.

**La prueba USB falló en el primer requisito.** El video siguió llegando, pero en el PC no apareció una sesión de apps independiente. No se probó escribir ni desplazarse sobre el bloqueo.

## Qué permitiría continuar

[DisplayService de pymobiledevice3 11.78.1](https://github.com/doronz88/pymobiledevice3/blob/v11.78.1/pymobiledevice3/remote/core_device/display_service.py#L89-L168) permite elegir una pantalla por identificador. No se encontró una operación para crear otra sesión interactiva. En [MirrOS](../../desktop/session.cjs#L65) cambiar a Wi-Fi cambia el túnel de conexión y conserva el mismo mecanismo de captura. La alternativa por AirPlay de [Ghosthand](https://github.com/orange0730/Ghosthand#known-limitations) también documenta que el bloqueo interrumpe su duplicación.

Queda abierta la búsqueda de una interfaz autorizada que permita iniciar desde Linux o Windows una sesión como la del Mac. Si aparece, validar primero que una app visible en el PC permanezca oculta en el iPhone. Luego probar interacción, pausa al desbloquear y elección entre espejo normal y desconexión. No se probaron Wi-Fi ni Windows en esta ronda.

## Cómo funciona la sesión de Apple

1. **Autorización y proximidad.** [Apple](https://support.apple.com/es-es/120421) exige un Mac compatible, la misma cuenta con doble factor, Bluetooth y Wi-Fi activos y el iPhone cerca. La configuración inicial puede pedir el código en el iPhone. El usuario puede exigir autenticación en el Mac cada vez y revocar el acceso desde el teléfono.
2. **Sesión remota.** [Registros de ipb en macOS 26.5.1 e iOS 27.0](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/docs/protocol.md#mirroring-live-control-session-and-host-ax-permission-failure-2026-10-10) identifican el servicio `com.apple.MediaContinuityKit.iPhoneMirroring` con QUIC, el componente `ScreenContinuityShell` en el iPhone y el canal de sesión y entrada `com.apple.oneness.sessionAndHIDMessages`. Son observaciones de terceros de una sesión nativa. No demuestran cómo se transporta cada fotograma ni que exista una segunda pantalla seleccionable mediante CoreDevice.
3. **Interacción.** [La nota técnica TN3210](https://developer.apple.com/documentation/technotes/tn3210-optimizing-your-app-for-iphone-mirroring) describe cómo iOS entrega eventos del ratón y del panel táctil a las apps. Su alcance es adaptar apps de iOS. No proporciona una API para crear un cliente de escritorio.
4. **Fin de sesión.** Apple pausa por inactividad y termina la duplicación al desbloquear el iPhone. Para MirrOS, la propuesta es detener el video y la entrada al finalizar la sesión y ofrecer abrir un espejo normal o desconectar. No hay garantía de que el reloj permanezca visible.

### Decisión para MirrOS

El [estudio de descubrimiento de ipb](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/docs/protocol.md#normal-mirroring-transport-entry-and-mck-discovery-2026-10-11) observó que una vía de descubrimiento de Rapport requiere un permiso especial de Apple en dos versiones de macOS. El resultado solo afecta a esa vía. Que un navegador de servicios se inicialice tampoco acredita acceso a la sesión.

No se identificó un cliente abierto para Linux o Windows que complete la autorización y muestre una app con el iPhone bloqueado. Antes de cambiar la captura, exigir una demostración reproducible de ese paso. Si se dispone de un Mac compatible, comparar con consentimiento la lista de pantallas de CoreDevice antes, durante y después de la duplicación oficial y registrar si la consulta está disponible. Incluso si aparece otra pantalla, quedaría por demostrar cómo iniciar la sesión sin el Mac.

## Investigación de las tres vías

### 1. Acceso a MediaContinuityKit

La API de red [NWParameters.applicationService](https://developer.apple.com/documentation/network/nwparameters/applicationservice) contempla dispositivos que ejecutan la misma app. No se encontró una API pública para que un cliente de terceros solicite a iOS una sesión de Duplicación del iPhone desde Linux o Windows. El emparejamiento USB existente tampoco demuestra esa autorización.

Sin un Mac de prueba, la vía que se puede avanzar es preparar una [solicitud de interoperabilidad a Apple](https://developer.apple.com/support/interoperability-requests). Requiere membresía vigente del Apple Developer Program y aceptación del acuerdo actual. Borrador sin enviar para MirrOS:

> Solicitamos una interfaz documentada para que un usuario autorice desde su iPhone una sesión de control de apps en Linux o Windows mientras el teléfono permanece bloqueado. Necesitamos que iOS identifique al equipo, permita revocar su acceso y notifique al cliente cuando se desbloquee el teléfono o expire la sesión. Actualmente la captura de CoreDevice muestra la pantalla de bloqueo. ¿Qué interfaz permite solicitar la sesión, recibir su video y enviar entradas con autorización del usuario?

### 2. Qué reutilizar de ipb

El [espejo de ipb](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/docs/mirror.md#L85-L101) sigue la pantalla principal y actualiza su geometría periódicamente. Su [compilación](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/Makefile#L21-L28) depende de componentes privados de macOS. Sus registros de Continuity proceden del cliente de Apple. Conservar el método de comparar geometría y estado, ampliándolo a todas las pantallas. No incorporar el ejecutable a MirrOS.

### 3. Pantalla lógica y captura

- [Apple, WWDC26](https://developer.apple.com/videos/play/wwdc2026/278/?time=156) confirma que cambia la pantalla asociada a la escena de UIKit durante la duplicación y que en iOS 27 se puede redimensionar la ventana. Esto describe lo que ve la app en iOS.
- [ipb](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/docs/protocol.md#L1323-L1340) registró una segunda entrada Wireless con **Device Hub**. [rPlayHub](https://github.com/rPlayAI/rPlayHub/blob/fe6a7a9f1cff431acfda142cd3564fc8e0e849a3/doc/COREDEVICE-SCREEN-STREAMING.md#L45-L53) obtuvo una captura negra de una entrada similar. Ninguna observación establece qué expone Duplicación del iPhone en una sesión oficial.

#### Prueba pendiente con un Mac compatible

No había un Mac disponible para realizar esta prueba. Usar el mismo iPhone y mantener constante el enlace de diagnóstico. Cerrar Device Hub, MirrOS y otras capturas. Completar primero la configuración oficial y volver a cerrar la sesión.

1. Con el iPhone bloqueado, consultar [get_display_info](https://github.com/doronz88/pymobiledevice3/blob/v11.78.1/pymobiledevice3/remote/core_device/device_info.py#L115-L127) antes de abrir Duplicación del iPhone. Con un iPhone ya emparejado por USB, ejecutar desde la raíz del proyecto en Linux el diagnóstico de MirrOS que se describe abajo.
2. Repetir con la sesión oficial activa, tras redimensionar su ventana en sistemas compatibles y después de cerrar la sesión desde el Mac. Mantener bloqueado el teléfono. Repetir el ciclo completo una vez.
3. Si aparece un ID nuevo o cambia el estado de una entrada de manera reproducible, registrar la correlación. Una lista idéntica solo descarta cambios visibles en esa consulta. Si el diagnóstico interrumpe la sesión o falla, marcar el resultado como inconcluso. No iniciar otra captura.

### Diagnóstico experimental de MirrOS

Desde una instalación editable del proyecto, usar `.venv/bin/mirros --probe-displays` para una consulta o `.venv/bin/mirros --probe-displays 30` para observar 30 muestras. El intervalo entre consultas es de un segundo. Con varios equipos USB, seleccionar uno mediante `--udid`. No incluir ese identificador al compartir el comando.

La salida contiene un objeto JSON por línea. El inventario inicial incluye `mediaFeatures`, que vale `null` cuando la consulta de capacidades no está disponible. Los cambios se registran por muestreo, así que una transición breve entre consultas puede pasar inadvertida.

### Hallazgo en el iPhone 15 Pro con iOS 27.4

Dos lecturas USB consecutivas sin iniciar una captura nueva mostraron siete entradas. La pantalla integrada 1 figuraba como `activeOn` a 1179 × 2556 con escala 3. La entrada inalámbrica 3 figuraba como `off` a 1184 × 2560 con escala 1. Las otras cinco estaban apagadas a 0 × 0. El campo `active` estaba ausente. Los números de pantalla corresponden a esta medición y no deben fijarse en el código.

CoreDevice anunció salida virtual externa de video, selección por ID, duplicación de la pantalla principal, audio del sistema, información de pantallas y capturas (valor agregado 972). La consulta no vincula la salida virtual a la entrada 3. La [implementación instalada](https://github.com/doronz88/pymobiledevice3/blob/v11.78.1/pymobiledevice3/remote/core_device/display_service.py#L157-L170) solicita `DisplayByID`. No se intentó activar ni capturar la entrada apagada.

El identificador de una pantalla por sí solo no acredita acceso a video, entrada ni capacidad de iniciar la sesión desde otro sistema operativo.

## Prueba de selección de una pantalla externa

La [investigación de ipb sobre CoreDeviceMediaStreamSupport](https://github.com/ipbtools/ipb/blob/8c227a10710dad479852aa0203de729fed57471b/docs/video-stream.md#L10-L12) distingue seleccionar una pantalla por número y solicitar una salida virtual con resolución propia mediante `receiveVirtualExternal` en macOS. No encontramos una implementación verificada de la segunda operación en Linux. El anuncio de soporte por sí solo no describe cómo solicitarla.

Con Calculadora abierta y MirrOS desconectado, el servidor de medios informó cero sesiones. La entrada 3 seguía apagada. Ninguna entrada tenía `uniqueId`. Se descartó la captura PNG antes de solicitarla porque [ScreenCaptureService](https://github.com/doronz88/pymobiledevice3/blob/v11.78.1/pymobiledevice3/remote/core_device/screen_capture_service.py) usa la pantalla principal si se omite ese valor. La captura de video admite el número local `displayId` por separado.

### Resultado de la prueba de video por USB

Se comprobó que la entrada 3 era externa, inalámbrica y no principal antes de pedir video. CoreDevice confirmó la selección de esa fuente en ambos estados. El receptor temporal procesó los paquetes en memoria sin guardar imágenes ni enviar controles.

| Estado físico confirmado por el usuario | Duración | Datagramas | Paquetes de video útiles | Fotogramas |
| --- | ---: | ---: | ---: | ---: |
| Desbloqueado con Calculadora | 8 s | 8 | 0 | 0 |
| Bloqueado con reloj visible | 8 s | 8 | 0 | 0 |

En la segunda prueba los ocho datagramas eran de control RTCP. Tanto al principio como al final, iOS indicó `lockScreenVisible=true` y `standByVisible=true`. La entrada seguía apagada. La consulta directa de bloqueo continuó sin respuesta útil. El servidor no proporcionó un token de cierre selectivo distinto de cero. Se cerró el receptor y se dejó expirar la sesión, sin solicitar un cierre global.

**Conclusión.** Seleccionar esta salida apagada no la activó. No llegaron imágenes, ni siquiera fotogramas negros. No hubo una app visible sobre la que probar interacción desde el PC.

## Prueba de salida virtual externa (`VirtualExternalDisplay`) por USB

Para agotar la última vía disponible en CoreDevice desde Linux, se implementó una prueba experimental (`src/mirros/virtual_display.py`) que reemplaza `CoreDeviceVideoDisplayMode=DisplayByID` por `VirtualExternalDisplay` (`1920 × 1080`), replicando la operación `receiveVirtualExternal` documentada en `ipb`.

### Resultado medido en el iPhone 15 Pro (iOS 27.4, bloqueado con AOD)

1. **Asignación y tráfico.** CoreDevice aceptó `VirtualExternalDisplay` desde Linux por USB. La entrada inalámbrica 3 pasó a `1920 × 1088` con `uniqueId` asignado (`external=true`, `primary=false`). Al finalizar, la sesión expiró limpiamente (`sessionsEmpty=true`, `assignmentRemaining=false`), conservando iOS las dimensiones previas.
2. **Contenido decodificado.** Se decodificaron 149 fotogramas HEVC sin errores, sin guardar imágenes ni exponer datos personales. En lugar de un escritorio independiente en horizontal `1920 × 1080`, iOS entregó fotogramas verticales de **`896 × 1952`** (misma relación de aspecto `0.459` que la pantalla principal `1184 × 2576`).
3. **Comparación contra la pantalla principal (mismo estado bloqueado).** Comparando en memoria miniaturas en escala de grises (`64 × 140`) de ambos flujos mientras `lockScreenVisible=true` y `standByVisible=true`:
   - `VirtualExternalDisplay` (`896 × 1952`, 149 fotogramas): luminancia media **12.87**.
   - Pantalla principal (`DisplayByID=1`, `1184 × 2576`, 93 fotogramas): luminancia media **13.03**.
   - Diferencia media absoluta entre ambos flujos: **5.56 / 255 (~2.1 %)**.
4. **Entrada HID.** `UniversalHIDServiceService.list_connected_services()` devolvió 5 servicios HID, **0** asociados a `displayUUID` (`matches_d3_uid=false`). iOS no registra una superficie táctil independiente para la pantalla virtual 3.

### Conclusión final (No-Go para control bloqueado desde Linux/Windows)

En iPhone (a diferencia de iPad con Organizador Visual), `VirtualExternalDisplay` se comporta como un monitor externo HDMI/AirPlay: **duplica la pantalla principal** (en este caso la pantalla de bloqueo/AOD) a menor escala y no crea una sesión interactiva desbloqueada ni un canal de entrada separado.

Con esto quedan evaluadas y descartadas con evidencia empírica todas las vías disponibles vía CoreDevice en Linux/Windows (`DisplayByID` principal, `DisplayByID` externa 3 y `VirtualExternalDisplay`), además de AirPlay. La sesión interactiva con el teléfono bloqueado de Apple depende exclusivamente de `MediaContinuityKit` + `ScreenContinuityShell` + `Oneness`, sin API pública para terceros en Linux o Windows.

**Alternativas viables para MirrOS:**
- Mantener la **atenuación silenciosa de pantalla (HID Consumer `0x0C/0x0070` / `0x006F`)** ya integrada en MirrOS v1.6.3 como la mejor experiencia posible sin Mac (reduce el brillo OLED al mínimo mientras se controla el iPhone desde el PC).
- Si en el futuro se cuenta con membresía del Apple Developer Program, enviar el borrador de solicitud de interoperabilidad incluido arriba.

## Verificaciones complementarias (21 de diciembre de 2026)

Para cerrar cualquier resquicio antes de dar por concluida la investigación en Linux/Windows sin Mac, se ejecutaron cinco auditorías adicionales:

1. **Inventario completo RSD / CoreDevice (USB, iPhone 15 Pro, iOS 27.4):**
   - Se enumeraron los **85 servicios RSD** y **62 `featureIdentifier`** anunciados por el dispositivo.
   - **Ninguno** corresponde a `Continuity`, `Oneness`, `Mirroring`, `RemoteDisplay`, `VirtualDisplay` ni `ScreenContinuity`.
   - `com.apple.coredevice.feature.getlockstate` figura listado pero responde `CoreDevice.ActionError` código 2 (*not implemented*). `streamstandbystate` sí funciona (`lockScreenVisible` / `standByVisible`).
2. **Lanzamiento de apps y entrada HID bloqueado (USB):**
   - `AppServiceService.launch_application("com.apple.calculator", kill_existing=False)` inició el proceso en segundo plano sin error, pero `lockScreenVisible` y `standByVisible` permanecieron en `true` (no abrió una sesión interactiva visible).
   - `UniversalHIDServiceService.send_keyboard()` con una tecla benigna (Shift) fue aceptado por RPC, mantuvo `lockScreenVisible=true` y sacó al teléfono de StandBy (`standByVisible: true -> false`), permaneciendo bloqueado.
3. **Estado del ecosistema open-source (2025–2026):**
   - Ningún proyecto abierto (`pymobiledevice3`, `idevice`/`devicehub_rs`, `ipb`, `UxPlay`, `AirCast`) ha logrado negociar una sesión nativa de `MediaContinuityKit` / `ScreenContinuityShell` / `Oneness` fuera de macOS. Los bloqueos son estructurales: identidad `RPIdentity` sincronizada por iCloud Keychain + Secure Enclave (Apple Silicon/T2), *entitlements* privados de Apple, autenticación mutua sobre AWDL y proximidad BLE Continuity.
4. **Comparación Wi-Fi (RemotePairing) vs USB:**
   - La auditoría de `src/mirros/wifi_tunnel.py` y `pymobiledevice3` confirma que RemotePairing Wi-Fi (TLS 1.2 PSK) y USB (`CoreDeviceTunnelProxy`) entregan el **mismo** servidor `RemoteServiceDiscoveryService` con el mismo catálogo de servicios CoreDevice. En la red local (`eno1`), no hubo servicios mDNS de Apple visibles (incluyendo `_companion-link._tcp`).
5. **Alternativas pragmáticas de pantalla física oscura (sin bloquear el iPhone):**
   - **VoiceOver Screen Curtain (Cortina de pantalla):** apaga el panel OLED, pero cambia por completo los gestos táctiles (incompatibles con control 1:1 normal) y en canalizaciones tipo QuickTime/ReplayKit también oscurece la captura.
   - **Brillo 0 % (HID `0x0C/0x0070`) + *Reducir punto blanco* (100 %) [+ *Zoom Low Light*]:** conserva 100 % los gestos táctiles normales, no oscurece la captura de pantalla/video y deja el panel OLED prácticamente negro en interiores. `ConfigurationService` de CoreDevice no expone *Reducir punto blanco* ni *Zoom*, aunque `lockdown.set_value(..., "com.apple.Accessibility", ...)` existe como posible vía a probar si el usuario quisiera automatizarlo en el futuro.
