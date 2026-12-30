# Qué piden los usuarios y qué hacen los demás

Consultado el 29 y el 30-12-2026. Entre paréntesis, los votos que tenía cada petición en GitHub.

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

Segunda ronda, lo que ha entrado en la 2.1.0:

- El menú contextual clásico en 26H2: desde KB5127936 hacen falta dos claves (unattend-generator 484, WinUtil 5239, Winhance 821).
- Barra de tareas sin nada anclado (Win11Debloat 343). Está el menú Inicio vacío; la barra, no.
- Búsqueda de Inicio sin componentes web (Winhance 373). No lo documenta Microsoft: lleva aviso.
- Carpetas personales en otra unidad (Winhance 447).
- El aviso de ms-gamebar al quitar la barra de Xbox (tiny11builder 540).
- Borrar los `unattend.xml` de Panther al terminar (unattend-generator 293).

Tercera ronda, también en la 2.1.0:

- Reparar archivos dañados sin salir del programa (WinUtil 3442, 3).
- Ver qué ajustes están ya puestos (Win11Debloat 577, winscript 73 y 252).
- Elegir lo que arranca con Windows (Win11Debloat 416, 7; WinUtil 5350).
- Pausar las actualizaciones (Rufus 2998, 1).
- Actualizaciones rotas por otros programas: se devuelven los servicios apagados y se reinicia Windows Update (WinUtil 5130, 5).
- Llevarse programas, ajustes y archivos a otro equipo (Winhance 199, 2; y los proyectos Endstate y WinForge).
- Reparar un Windows que no arranca con lector de pantalla. No lo pide nadie en GitHub, y no se encontró ninguna herramienta que lo haga: el entorno de recuperación de Windows solo trae el Narrador.

Pedido y sin hacer:

- Volver a los valores de fábrica de Windows, sin haberlos cambiado aquí (Winhance 347 y 467). Haría falta el valor de fábrica de cada ajuste en cada versión.
- Instalar solo las actualizaciones de seguridad (Win11Debloat 411).
- Esperar unos días antes de actualizar un programa con winget (winget-cli 6178, 27). Depende de winget.
- Arrancar en modo auditoría (unattend-generator 299, 2).

Se compararon los ajustes con otros once proyectos. Los que faltan y ponen tres o más, por si se retoma: `HideRecommendedSection` con `IsEducationEnvironment`, `SvcHostSplitThresholdInKB`, `OverlayTestMode`, `AllowSearchToUseLocation`, `PreventHandwritingErrorReports`, `SearchOrderConfig`, `DisableNotificationCenter`, `LetAppsRunInBackground` y `ShowSyncProviderNotifications`. Antes de añadir uno, comprueba que está en los archivos de Windows.

No se ha puesto, a propósito:

- Limpiadores del registro y «aceleradores» de memoria: no arreglan nada y rompen programas.

- Quitar el identificador de dispositivo, GDID (WinUtil 4859): nadie ha encontrado una forma segura y puede afectar a la activación.
- Activar sin licencia, como hace Microsoft-Activation-Scripts. En su lugar se puede ver la licencia y activar con la propia.
- Los valores `DisableAgentConnectors`, `DisableAgentWorkspaces`, `DisableRemoteAgentConnectors` y `AutoOpenCopilotLargeScreens`: los ponen otros programas, pero no aparecen en ningún archivo de Windows 26H2 (26300) donde se buscaron.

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
