# Guía de uso — MirrOS

[English Version (USAGE.md)](USAGE.md)

## Instalar y conectar

En Windows, descarga `Mirros-1.7.2-Windows.exe` de [Releases](https://github.com/Cristiant2608/MirrOS/releases). Necesita el servicio USB de Apple, incluido en Dispositivos Apple o iTunes. El EXE incluye Python y Electron.

En Linux, descarga `Mirros-1.7.2-Linux-x64.AppImage` (o `Mirros-1.7.2-Linux-x64.deb` en Debian/Ubuntu), dale permiso de ejecución y ábrelo:

```bash
chmod +x Mirros-1.7.2-Linux-x64.AppImage
./Mirros-1.7.2-Linux-x64.AppImage
```

Instala `usbmuxd` mediante el gestor de paquetes y comprueba que pueda detectar el iPhone. En Ubuntu: `sudo apt install usbmuxd`; en Arch: `sudo pacman -S usbmuxd`. Para AppImage puede hacer falta FUSE 2 (`libfuse2` en Ubuntu 22.04 o `libfuse2t64` en 24.04). Si FUSE no está disponible, prueba `APPIMAGE_EXTRACT_AND_RUN=1 ./Mirros-1.7.2-Linux-x64.AppImage`.

> **Linux / Wayland (Hyprland, Omarchy, KDE KWin):** si tu compositor aplica blur a ventanas transparentes y ves un recuadro difuminado detrás del teléfono flotante, añade una regla para `mirros`:
> ```lua
> -- Omarchy / Hyprland Lua (~/.config/hypr/looknfeel.lua)
> o.window({ class = "^[mM]irros$" }, { no_blur = true, no_shadow = true, border_size = 0, tag = "-default-opacity", opacity = "1 1" })
> ```
> ```ini
> # Hyprland .conf estándar
> windowrule = no_blur on, match:class ^(mirros)$
> windowrule = no_shadow on, match:class ^(mirros)$
> ```

Guarda el ejecutable en una carpeta donde tu usuario tenga permiso de escritura para poder actualizarlo.

1. Conecta un cable USB de datos.
2. Desbloquea el iPhone y acepta «Confiar en este ordenador».
3. Activa Modo Desarrollador en Ajustes → Privacidad y seguridad.
4. Mantén el cable conectado durante la preparación inicial. Puede descargarse la imagen de desarrollo compatible.

Se recomienda iOS 17.4 o posterior para el túnel USB sin privilegios. El lanzador de terminal admite un `tunneld` externo para versiones anteriores; consulta el README.

## Usar Wi-Fi sin cable

Selecciona **Habilitar Wi-Fi** por USB y mantén ambos equipos en la misma red local. Retira el cable con el iPhone desbloqueado y elige **Usar Wi-Fi**. Si el teléfono no aparece, abre **Conexiones** y pulsa **Buscar de nuevo**. También puedes introducir la IP local de un iPhone ya enlazado. Las redes de invitados pueden bloquear la comunicación entre equipos.

El indicador de conexión abre **Conexiones** tanto en el estudio como en la ventana flotante. Por defecto, USB se conecta automáticamente y Wi-Fi requiere tu autorización. Al conectar el mismo iPhone por cable puedes seguir por Wi-Fi o cambiar a USB. Puedes recordar la decisión para ese iPhone y modificarla después. **Desconectar** detiene los reintentos. **Olvidar este iPhone** borra los ajustes locales y desactiva las conexiones automáticas. El enlace de confianza con iOS se conserva.

La vista de Cámara utiliza capturas de pantalla y puede ser más lenta por Wi-Fi que el video habitual. Para reducir el retardo, usa USB.

## Pantalla y controles

![Demo interactiva de MirrOS Studio](screenshots/mirros-demo.gif)

![Flujo del teléfono flotante junto al editor de código y terminal](screenshots/floating-usage.gif)

![Espacio de trabajo lado a lado con el teléfono flotante](screenshots/desktop-workflow.png)

![Pantalla de ejemplo de Mirros](screenshots/pantalla.png)

Todas las capturas y vistas animadas de esta guía muestran una pantalla generada: no contienen datos ni imágenes de un iPhone real.

Clic para tocar, arrastrar para deslizar y rueda para desplazar. La rueda horizontal también se admite. El clic derecho vuelve a Inicio. Haz clic en el visor para enviar el teclado del PC; al salir del visor se libera la entrada.

La barra vertical queda fuera del teléfono e integra limpiamente el indicador de batería en vivo (sin superponerse sobre la pantalla duplicada). Su pestaña la guarda bajo la vista y vuelve a desplegarla. La X termina Mirros de forma segura; las flechas envían deslizamientos, porque iOS no ofrece un botón global Atrás como Android.

![Teléfono flotante con controles](screenshots/telefono-flotante.png)

![Controles guardados bajo el teléfono](screenshots/telefono-guardado.png)

El icono de monitor vuelve al panel. Arrastra el asa al final de la barra para mover la ventana flotante. Los bordes y esquinas cambian el tamaño del teléfono; los iconos conservan su tamaño. El botón de expandir usa el alto útil del monitor. La chincheta activa «Siempre encima».

«Girar vista 90°» adapta la imagen, la ventana y los toques. También se pide el giro a iOS, pero una aplicación puede permanecer vertical. En ese caso, Mirros lo indica. Los cambios de orientación que comunica la interfaz de iOS se siguen automáticamente.

Desde la pestaña **Dispositivo**, la barra superior o el panel flotante puedes abrir el **Selector de aplicaciones (Multitarea / App Switcher)** para ver y cambiar entre las aplicaciones abiertas en segundo plano (`Ctrl+M` o `Ctrl+Tab`). También puedes pulsar **Ver aplicaciones instaladas** para consultar y filtrar mediante buscador las aplicaciones de usuario instaladas en el iPhone.

Si conectas varios iPhones por USB, el **selector visual multi-iPhone** de la sección **Dispositivo** en Desktop Studio te permite cambiar entre ellos en vivo sin reiniciar ni pasar `--udid` por terminal. Además, MirrOS recuerda de forma local preferencias por cada dispositivo (por UDID), incluyendo **tema**, **tamaño y posición de la ventana flotante**, **modo de pantalla física**, **Auto-atenuar al conectar** y **Siempre encima**.

En la cabecera del visor se muestra una insignia con el motor de video activo (**HEVC Nativo** o **Software compatible**). En la pestaña **Pantalla** puedes elegir el perfil de rendimiento del decodificador directo **YUV (`I420` / `VideoFrame`) por software** (**Equilibrado**, **Ahorro** o **Detalle**) o forzar el modo compatible sin sobrecarga JPEG.

## Grabación Pro (Pantalla y Audio)

En **Pantalla → Grabación** puedes ajustar las opciones antes de grabar (`Ctrl + Shift + R`):

- **Formato:** `Automático`, `WebM` o `MP4`.
- **Calidad / Bitrate:** **Estándar (4 Mbps)** o **Alta (8 Mbps)**.
- **Incluir audio del iPhone:** mezcla el audio USB en directo dentro de las grabaciones guardadas cuando el audio del PC está activo.

La grabación soporta captura directa por hardware o YUV por software hasta a **60 FPS** con corrección adaptativa de desfase de audio.

## Apariencia, idiomas y puntero configurable

![Temas y sensibilidad](screenshots/apariencia.png)

MirrOS incluye **5 idiomas de interfaz** (`EN / ES / PT / FR / DE`), intercambiables al instante desde la barra superior, **Apariencia → Idioma** o con `--lang`. Elige Claro, Oscuro, Lavanda, Océano o el tema del sistema; la elección se conserva y se aplica a la barra flotante. Ajusta los tamaños predefinidos, la sensibilidad de la rueda y el **puntero del ratón dentro del iPhone** (forma de **Flecha**, **Círculo** o **Punto**, color y tamaño) desde **Apariencia**. La personalización del puntero es puramente visual y mantiene intacta la precisión de las coordenadas táctiles.

## Audio

![Ajustes de audio](screenshots/audio.png)

«Reproducir audio en el PC» y su volumen afectan al computador. Los botones del iPhone envían sus propias órdenes de volumen y silencio. Para escuchar solo en el iPhone, desactiva el audio del PC. El botón Silencio de iOS puede no silenciar contenido multimedia; no garantiza escuchar únicamente en el PC.

## Portapapeles y Arrastrar y Soltar (Drag & Drop)

![Transferencias de portapapeles](screenshots/portapapeles.png)

Copia en el PC normalmente, haz clic en un campo del iPhone en MirrOS y pulsa
Ctrl+V para transferir y pegar. Selecciona texto o una imagen en el iPhone y pulsa
Ctrl+C con el visor enfocado; después pega en el PC. En otros campos del PC los
atajos conservan su comportamiento habitual. También puedes **arrastrar y soltar imágenes o texto directamente sobre la pantalla del iPhone** para enviarlos al portapapeles de iOS. Las transferencias manuales quedan
en el apartado desplegable. El portapapeles solo se consulta al solicitar una copia.

## Terminar sin dejar el teclado conectado

Usa «Desconectar de forma segura» antes de retirar el cable y espera «Sesión terminada». Cerrar Mirros solicita la misma limpieza. Para empezar otra sesión, pulsa Reconectar.

Si quitaste el cable antes, el ordenador ya no puede garantizar que el iPhone reciba la liberación. La aplicación deja de registrar teclados por solicitudes vacías, libera la entrada al perder el foco y cierra el teclado tras cinco segundos de inactividad. La recuperación de imagen y teclado al reconectar fue confirmada con el iPhone de prueba en Linux; otras versiones requieren su propia validación.

## Actualizar

![Comprobación de actualizaciones](screenshots/actualizaciones.png)

En **Ayuda → Actualizaciones**, comprueba la versión instalada. Pulsa **Descargar** y, cuando termine la verificación, **Reiniciar y actualizar**. Guarda cualquier grabación antes de reiniciar. La sesión del iPhone se cerrará. Si sales antes de instalar, MirrOS volverá a verificar el archivo al consultar GitHub y lo reutilizará si sigue siendo la última versión.

- **EXE portátil y AppImage**. Guarda el ejecutable en una carpeta donde puedas escribir. MirrOS conserva una copia anterior con la extensión `.mirros-previous`.
- **Lanzador de Linux de setup.sh**. Al aceptar la actualización, el lanzador usará el AppImage oficial guardado en `~/.local/opt/mirros/MirrOS.AppImage`. Puedes seguir usando `pnpm start` para desarrollo.
- **Paquetes del sistema**. Actualiza con el gestor de paquetes o descarga el paquete de tu distribución desde **Ver descargas oficiales**.

Una modificación en `main` necesita un paquete publicado para actualizar un EXE o AppImage. El flujo de publicación lo genera al crear una etiqueta vVERSION del código integrado en main, después de aprobar las comprobaciones de ambas plataformas. No se instala código de una rama de trabajo sobre un ejecutable.

## Atajos sobre el visor

| Acción | Atajo |
| --- | --- |
| Inicio | `Ctrl+H` o clic derecho |
| Selector de apps (Multitarea) | `Ctrl+M` o `Ctrl+Tab` |
| Despertar iPhone | `Ctrl+U` |
| Bloquear iPhone | `Ctrl+L` |
| Guardar captura | `Ctrl+P` |
| Iniciar / detener grabación (WebM/MP4) | `Ctrl+Shift+R` |
| Atenuar / restaurar pantalla OLED | `Ctrl+Shift+D` |
| Seleccionar todo / Cortar / Deshacer (en iOS) | `Ctrl+A` / `Ctrl+X` / `Ctrl+Z` |
| Enviar imagen o texto por Drag & Drop | Arrastrar y soltar sobre la pantalla del iPhone |
| Componer y pegar texto Unicode | `Ctrl+Shift+T` |
| Volumen del iPhone | `Ctrl+[` y `Ctrl+]` |
| Siri | `Ctrl+S` |

## Opciones de línea de comandos (`mirros`)

```bash
# Abrir en español u otro idioma (en, es, pt, fr, de)
mirros --lang es

# Abrir directamente el panel Studio con audio USB
mirros --studio --audio

# Forzar decodificación directa I420 YUV por software
mirros --force-software --video-quality balanced

# Por USB, habilitar primero la conexión Wi-Fi en un iPhone de confianza
mirros --enable-wifi

# En la misma red local, intentar descubrir y conectar ese iPhone sin el cable
mirros --wifi
```

## Si no aparece imagen

Comprueba cable, confianza, Modo Desarrollador y servicio USB. Cierra Cámara o aplicaciones que estén usando cámara/micrófono y pulsa Reconectar. Ayuda permite abrir el registro de conexión.

Si el navegador no puede decodificar HEVC, el escritorio usa decodificación por software. Esto consume más CPU y puede reducir los fotogramas por segundo. En Linux, comprueba además el compositor: las restricciones de Wayland pueden afectar a transparencia o a mantener ventanas encima; probar X11 permite distinguir un problema del escritorio de uno del transporte USB.

### Imágenes copiadas desde aplicaciones con contenido enriquecido

Una copia desde Notas puede guardar la imagen dentro de otro formato. MirrOS
resuelve ese contenido solo al pulsar la transferencia manual; iOS puede tardar
hasta un minuto y medio. Mantén el teléfono desbloqueado y espera a que termine.
Si no se completa, copia la imagen desde Fotos y repite la transferencia.

### Ctrl+C y Ctrl+V entre el PC y el iPhone

Copia en una aplicación del PC normalmente. Haz clic en un campo del iPhone en
MirrOS y pulsa Ctrl+V: transfiere y pega el contenido. Para traer una selección
del iPhone, selecciónala y pulsa Ctrl+C con la pantalla del teléfono enfocada;
luego pega en la aplicación del PC con Ctrl+V. También se acepta Cmd en el teclado.
Los atajos fuera de la pantalla del teléfono conservan su comportamiento habitual.
En Wayland instala `wl-clipboard` para compartir texto e imágenes con otras
aplicaciones: Arch/CachyOS `sudo pacman -S wl-clipboard`; Debian/Ubuntu
`sudo apt install wl-clipboard`. MirrOS utiliza esas herramientas cuando están
disponibles y conserva la API de Electron como alternativa.
Si iOS no informa un cambio, se trae su portapapeles actual; esto permite copiar
la misma selección otra vez o traer contenido copiado desde el menú del iPhone. Las
transferencias manuales quedan en el apartado desplegable de Portapapeles.

## ¿Puedo usarlo con la pantalla apagada?

Con el transporte USB actual (`CoreDevice`), iOS no ofrece una API para apagar por completo el panel físico manteniendo vivos los toques y la captura: al bloquear el iPhone, iOS detiene la transmisión.

El [motor utilizado](https://github.com/doronz88/pymobiledevice3/blob/v11.78.1/pymobiledevice3/remote/core_device/screen_stream.py)
mantiene despierto el dispositivo para evitar que se detenga la captura.
[Duplicación del iPhone de Apple](https://support.apple.com/es-co/120421)
permite usar un iPhone bloqueado desde un Mac compatible, mediante otra tecnología;
MirrOS no implementa ese transporte en Windows/Linux.

Sin embargo, como alternativa opcional para reducir al mínimo el brillo y el desgaste OLED, MirrOS incluye **Auto-atenuación de pantalla física** mediante Atajos de iOS, manteniendo el vídeo reflejado en tu PC al **100% de brillo**.

## Auto-atenuación de pantalla física (0% de brillo + Reducir punto blanco con Atajos de iOS)

Esta función opcional atenúa el panel OLED físico del iPhone a **0% de brillo + Reducir punto blanco** al conectar y restaura automáticamente el brillo antes de cerrar el túnel USB al desconectar (`/session/end`).

### 1. Crea dos atajos en tu iPhone

Abre la app **Atajos (Shortcuts)** de Apple en el iPhone y crea dos atajos (por defecto con estos nombres, que también puedes personalizar desde Studio):

1. **`MirrOS Dim`**
   - **Definir brillo** → `0%`
   - **Definir punto blanco** → `Activar`
2. **`MirrOS Restore`**
   - **Definir punto blanco** → `Desactivar`
   - **Definir brillo** → tu nivel habitual preferido (por ejemplo, `50%`)

### 2. Actívalo en MirrOS

En Desktop Studio abre **Pantalla → Modo de pantalla física** y activa **Auto-atenuar al conectar**. Desde ese mismo apartado puedes editar y guardar nombres personalizados para los atajos de atenuación y restauración, activarlos manualmente o alternar el atenuado OLED en cualquier momento con **`Ctrl + Shift + D`**. El iPhone vuelve a Inicio para abrir Buscar y ejecutar cada atajo. En la desconexión segura, MirrOS envía el atajo de restauración antes de cerrar la sesión.

### 3. Automatización de respaldo opcional ante desconexiones repentinas

Con **Restaurar al desconectar** activado, pulsa **Desconectar** antes de retirar el cable. Si retiras primero el cable, MirrOS intenta enviar el atajo una vez por Wi-Fi al mismo iPhone ya vinculado, sin abrir el vídeo. Este intento es independiente de la conexión automática por Wi-Fi. Si el iPhone no está disponible, MirrOS guarda el atajo pendiente y vuelve a intentarlo al reconectar antes de volver a atenuar.

Mantén el iPhone desbloqueado. MirrOS puede enviar el atajo desde Buscar en Inicio, pero no puede leer el brillo físico resultante. Si la pantalla sigue oscura, ejecuta **MirrOS Restore** directamente en Atajos. Puedes crear una automatización en el iPhone para recuperar el brillo incluso sin red. Se ejecutará cada vez que desconectes un cargador, también fuera de MirrOS.

1. En el iPhone abre **Atajos → Automatización → +**.
2. Elige **Cargador** → **Al desconectar** (*Cuando se desconecta el cargador*) → **Ejecutar de inmediato**.
3. Selecciona el atajo **`MirrOS Restore`**.

## Exportar un diagnóstico sin datos personales

Desde una instalación del código fuente:

```bash
python -m mirros.diagnostics --output diagnostico-mirros.json
```

En Windows puedes usar `.venv\Scripts\python.exe`; en Linux,
`.venv/bin/python`. El archivo incluye versiones de Python y dependencias,
sistema/arquitectura y disponibilidad de herramientas. No incluye UDID, nombre
del iPhone, hostname, rutas, variables de entorno, registros ni portapapeles.
No transmite datos a ningún servicio. Solo consulta USB si añades `--probe-usb`;
en ese caso guarda únicamente el número de dispositivos o un estado genérico
si la consulta falla. No inicia una sesión de pantalla.

El destino debe ser un archivo nuevo: no reemplaza archivos existentes ni sigue
un enlace simbólico en ese destino. En POSIX se crea con permisos `0600`.
Sin `--output` imprime el JSON en la terminal. Revisa el informe antes de
adjuntarlo manualmente a una incidencia. Este módulo complementa `mirros
--diagnose`, cuya salida de terminal puede incluir identificadores del teléfono.

## Gestos de sistema y pulsación sostenida

Mantén el botón izquierdo pulsado para mantener el dedo en la pantalla; suéltalo para levantarlo. Puedes arrastrar después de una pulsación larga.

Para Notificaciones, comienza cerca del borde superior izquierdo y arrastra hacia abajo. Para Centro de control, comienza en el borde superior derecho. Para Inicio o mostrar la pantalla de desbloqueo, comienza abajo y arrastra hacia arriba. Mirros facilita iniciar estos gestos en los 8 píxeles junto al borde de la vista. Face ID y el código siguen dependiendo de iOS.
