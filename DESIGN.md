# Diseño de la interfaz de MirrOS

La interfaz mantiene un diseño propio y toma como referencias estas guías públicas:

- [Diseñar para macOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-macos): ventanas adaptables y personalización.
- [Barras de herramientas](https://developer.apple.com/design/human-interface-guidelines/toolbars): acceso directo a acciones frecuentes y controles monocromos.
- [Materiales](https://developer.apple.com/design/human-interface-guidelines/materials): separar controles del contenido y conservar la legibilidad.
- [Modo oscuro](https://developer.apple.com/design/human-interface-guidelines/dark-mode): colores semánticos y contraste entre superficies y texto.

## Arquitectura visual (Waves 1–5C)

- **Estudio + Teléfono flotante**: el estudio principal integra barra lateral de navegación, barra de herramientas superior, visor central del iPhone, inspector lateral con desplazamiento independiente y barra de estado. El visor permanece montado al cambiar entre las cinco tareas (`Pantalla`, `Audio`, `Portapapeles`, `Apariencia`, `Ayuda`).
- **Ventana flotante adaptable**: permite redimensionar desde bordes y esquinas sin deformar el video ni escalar los controles, con transparencia regulable desde el popover `⋯`, ajuste al alto útil del monitor y giro que adapta ventana y coordenadas de entrada.
- **Riel de controles acoplable**: una única barra externa reúne acciones rápidas y puede acoplarse a la derecha (`right`), izquierda (`left`) o abajo (`bottom`), con pestaña deslizable para contraerla o desplegarla.
- **Popover de desbordamiento (`⋯`)**: agrupa acciones secundarias (como el control de opacidad de la ventana flotante) fuera del flujo principal para mantener el riel compacto y despejado.
- **Inspector colapsable y modo Compacto**: las secciones avanzadas usan tarjetas `<details>`/`<summary>` desplegables (`inspector-collapsible`) y un conmutador de interfaz compacta (`is-compact`) oculta descripciones auxiliares y reduce el espaciado vertical para priorizar la densidad de controles.
- **Controles físicos en el marco**: botones laterales interactivos en `.phone-shell` (subir/bajar volumen y encendido) y barra inferior interactiva (`.phone-home-bar`) para volver al inicio o abrir el selector de apps.

## Tokens de diseño

- **Superficies y elevación**: variables CSS en `:root` diferencian lienzo (`--canvas`), fondo (`--bg`), barra lateral (`--sidebar`), superficie principal (`--surface`), paneles (`--panel`), controles (`--control`) y selección (`--selected`), con brillos sutiles (`--glow`, `--glow2`) y sombras calibradas (`--shadow`).
- **Bordes finos (hairline)**: `--line` separa barras, tarjetas, modales y controles sin ruido visual, reforzado automáticamente en `@media (prefers-contrast: more)`.
- **Temas**: cuatro paletas integradas — **Claro**, **Oscuro**, **Lavanda** y **Océano** — además de la opción **Sistema**, que sigue la preferencia del escritorio. La selección se persiste mediante el proceso nativo y se sincroniza con la ventana flotante.
- **Colores semánticos de estado y calidad**:
  - `excellent` (verde `#059669` / `#34d399` en oscuro)
  - `good` (azul `#2563eb` / `#60a5fa` en oscuro)
  - `fair` (ámbar `#d97706` / `#fbbf24` en oscuro)
  - `poor` (rojo `#dc2626` / `#f87171` en oscuro)
  Estos tonos se aplican a `.quality-pill`, el punto de calidad flotante, los indicadores de batería/carga, grabación activa y el estado de GPS simulado.

## Tipografía, accesibilidad y movimiento

- **Piso tipográfico**: ningún texto o etiqueta de la interfaz baja de `11px` (`font-size >= 11px`).
- **Cifras tabulares**: `font-variant-numeric: tabular-nums` en latencia, calidad, métricas de conexión, resolución/FPS, grabación y batería (`.quality-pill`, `.connection-metrics dd`, `.stream-info`, `.recording-badge`, `.battery-pill`, `.controls-battery`) para evitar saltos horizontales.
- **Accesibilidad**: contornos `:focus-visible` coherentes con `--accent` en botones, entradas, selectores, `<summary>`, `.phone-home-bar` y `.bezel-btn`; etiquetas ARIA explícitas en controles de icono y estados; navegación completa por teclado.
- **Movimiento**: animaciones ligeras de entrada (`mirros-fade-in` para `.modal-backdrop` y `mirros-pop-in` para `.keymap-modal`, `.files-modal`, `.passcode-card` y `.controls-more-popover`). Todas las transiciones y animaciones de entrada se desactivan estrictamente bajo `@media (prefers-reduced-motion: reduce)`.

## Componentes de superposición y modales

- **`AppsModal`**: buscador de aplicaciones con favoritos (botón de estrella persistente) e iconos reales de iOS.
- **`FilesModal`**: explorador de archivos por AFC con ruta actual, listado scrollable y acciones por fila.
- **`KeymapModal`**: editor de mapeo táctil por teclado con coordenadas tabulares y edición directa.
- **`PasscodeOverlay`**: teclado numérico superpuesto en la pantalla bloqueada para desbloqueo remoto seguro.
- **`LocationCard`**: tarjeta colapsable de simulación GPS con presets, coordenadas lat/lon tabulares e indicador en vivo.
- **`System Doctor`**: panel integrado de diagnóstico del entorno y la conexión dentro del centro de conexión.

Los textos nombran acciones y estados, sin eslóganes. No se representa el estado de silencio del iPhone porque el transporte no permite leerlo.

No se incluyen recursos gráficos de Apple: los fondos se generan con CSS, los iconos son Lucide (ISC), la marca de MirrOS es propia y las fuentes son las disponibles en el sistema. Esta aplicación no se presenta como producto de Apple ni como avalada por Apple.

## Verificación local

- Cuatro temas (`Claro`, `Oscuro`, `Lavanda`, `Océano`), opción `Sistema` y navegación por las cinco secciones.
- Visor conservado al cambiar de sección.
- Ajuste del teléfono a 760×540, 1120×640 y 1400×900, sin recortar ni desbordar.
- Video real completo a 1264×2752 por USB en Windows.
- Modo flotante con transparencia, riel acoplable (`right`/`left`/`bottom`), popover `⋯` y controles con pestaña deslizante.
- Redimensionado del teléfono con botones de tamaño constante.
- Giro manual de la vista y consulta de orientación con un iPhone conectado.
  El iPhone probado mantuvo vertical la app ante la orden de giro remoto.

Las comprobaciones de interfaz no equivalen a una validación de escritorio Linux.
