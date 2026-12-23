# MirrOS 1.7.1

Maintenance and optimization release: moves Connection & Language controls into the floating side rail (clean iPhone bezel), enables Vite lazy-loading for heavy modals (`AppsModal`, `FilesModal`, `KeymapModal`) with safe `/assets/*` serving, registers `/bluetooth/*` routes in Electron desktop, modularizes `adapter_http_bluetooth.py` & `InspectorHelpTab.jsx`, adds missing unit/integration tests, switches READMEs to WebP screenshots, normalizes `Cristiant2608/MirrOS` URLs, and documents the Hyprland/Omarchy Wayland blur rule.

Versión de mantenimiento y optimización: mueve los botones de Conexión e Idioma a la barra lateral flotante (bisel del iPhone completamente limpio), activa carga diferida (code splitting) de modales pesados (`AppsModal`, `FilesModal`, `KeymapModal`) con servicio seguro de `/assets/*`, registra las rutas `/bluetooth/*` en Electron, modulariza `adapter_http_bluetooth.py` e `InspectorHelpTab.jsx`, añade pruebas faltantes, usa capturas WebP en los README, normaliza las URLs a `Cristiant2608/MirrOS` y documenta la regla `no_blur` para Hyprland/Omarchy en Linux/Wayland.

## Downloads / Descargas

- **Windows x64:** `Mirros-1.7.1-Windows.exe` — Portable executable: download and run.
- **Linux x64 (AppImage):** `Mirros-1.7.1-Linux-x64.AppImage` — Portable AppImage: make executable (`chmod +x`) and run.
- **Linux x64 (Debian / Ubuntu):** `Mirros-1.7.1-Linux-x64.deb` — Native `.deb` package (`sudo apt install ./Mirros-1.7.1-Linux-x64.deb`).
- **Source Code:** `Mirros-1.7.1-Source.zip` — Generated from the verified release tag.
- **Checksums:** `SHA256SUMS.txt` — SHA-256 digests for all release artifacts.

Standalone packages bundle Electron, Python, and the MirrOS backend. Neither Python nor Node.js needs to be installed on the target machine.
