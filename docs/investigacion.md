# Qué piden los usuarios y qué hacen los demás

Consultado el 29-12-2026. Entre paréntesis, los votos que tenía cada petición en GitHub.

## Lo más pedido

- No desactivar IPv6 de serie (WinUtil 3061, 18).
- Crear la ISO sin Windows (tiny11builder 208, 16).
- Quitar Copilot, Recall y la IA (tiny11builder 200, 14).
- Que saltarse TPM y arranque seguro sea opcional: rompe protecciones antitrampas como Vanguard (WinUtil 2810, 8).
- Quitar Bing y la Tienda de la búsqueda (Win11Debloat 393, 8).
- Que Edge y OneDrive no arranquen solos, y poder quitarlos (Win11Debloat 416, 7).
- El menú contextual clásico (WinUtil 5239, 6).
- Estar al día con cada versión, 25H2 y 26H2 (tiny11builder 462, 6).
- Manejarlo por consola y por directivas (WinUtil 3138, 4).

## Lo que se rompe en otras herramientas

- La búsqueda del menú Inicio deja de funcionar (Win11Debloat 361).
- Las actualizaciones fallan al quitar componentes de más (Win11Debloat 364, WinUtil 5130).
- Los ajustes no hacen nada o vuelven tras una actualización acumulativa (WinUtil 3736, 2711, 3645).
- El instalador no puede leer la clave de producto (tiny11builder 645) o falla la cuenta local (473).
- Usar el mismo disco para la ISO y el trabajo, o suponer que todo está en C (tiny11builder 549 y 196).
- La ISO sale más grande que la original (tiny11builder 318).

Todo eso debe seguir bien aquí después de cada cambio.

## Qué tiene la competencia

- NTLite, de pago en parte: la más completa, pero no es accesible con lector de pantalla. Lo que tiene y aquí falta está en [estado.md](estado.md).
- El generador de Schneegans: la referencia para el archivo de respuestas.
- Rufus: grabar, Windows To Go y firma de 2023.
- WinUtil y Win11Debloat: ajustes en el Windows en marcha.
- PhoenixPE y WimBuilder2: Windows PE con escritorio.
- Access Installer: ISO con NVDA, pero solo después de instalar. No se encontró nadie que documente NVDA dentro del instalador.

## Fechas que importan

- Los certificados de arranque seguro de 2011 caducan durante 2026. La ISO tiene que poder llevar la firma de 2023.
- Windows 11 24H2 y posteriores necesitan un procesador con PopCnt y SSE4.2, y eso no se puede saltar.

## Enlaces

- https://www.ntlite.com/features/
- https://schneegans.de/windows/unattend-generator/
- https://github.com/pbatard/rufus/wiki/FAQ
- https://support.microsoft.com/help/5053484 (certificados y medios de arranque)
- https://learn.microsoft.com/windows-hardware/manufacture/desktop/winpe-intro
- https://learn.microsoft.com/windows/client-management/mdm/policy-csp-windowsai
- https://github.com/nvaccess/nvda (argsParsing.py, core.py y gui/_installerGui.py)
- https://thompsonoffice.itch.io/access-installer
