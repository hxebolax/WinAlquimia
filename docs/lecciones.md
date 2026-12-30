# Lo que costó descubrir

Cada punto salió de una prueba real en máquina virtual los días 29 y 30-12-2026.

## DISM e imágenes

- DISM falla si se lanza desde una consola que corre dentro del contenedor de otra aplicación. En una consola normal funciona.
- Una imagen desplegada lleva enlaces a `C:\ProgramData` y `C:\Users\Default`: al borrarla no se siguen nunca, tampoco para cambiar permisos.
- DISM se usa solo para quitar aplicaciones y componentes e integrar controladores y actualizaciones. Lo demás va con wimlib y offreg, que no piden permisos.
- `Policies\Microsoft\Dsh` (widgets) lo protege Windows y no se fuerza.
- La firma de 2023 se cambia antes de quitar el «pulsa una tecla», y hay que cambiar también `efisys_noprompt.bin`.

## Instalación automática

- Si la cuenta y el equipo se llaman igual, Windows crea la cuenta sin permisos de administrador y no ejecuta el primer inicio.
- Sin clave en el autounattend, el instalador la pregunta. La genérica de la edición lo evita y no activa nada.
- En un .cmd, si un programa se queda con el archivo de salida abierto, cmd se salta las órdenes siguientes. Cada orden escribe en su archivo.
- La espera de winget va justo antes del primer programa de winget, no al principio.

## NVDA

- Funciona en el instalador y en Windows PE con su voz y su configuración. Allí no arrancan programas de 32 bits (el auxiliar se cambia por uno que no hace nada, `mudo.py`), faltan bibliotecas y no hay uiAccess (se usa `nvda_noUIAccess.exe`).
- Se le quitan remoto, la tarjeta de sonido elegida, la cortina de pantalla y el cartel de estadísticas.
- `--install` acaba en un cartel que bloquea lo que venga detrás. Se usa `--install-silent`, que no abre la copia instalada: se abre después con `explorer.exe`.
- `--enable-start-on-logon` solo vale para la pantalla de inicio de sesión. Para que se abra al entrar: `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Accessibility`, valor `Configuration` = `nvda_nvda_v1`.
- El lector de la pantalla de inicio de sesión se decide en esa misma clave de HKLM, no en `HKU\.DEFAULT`.

## Windows PE

- La base es `winre.wim`: ya trae wifi, sonido y Narrador.
- Para que el Explorador pinte sus ventanas hay que llevar el `aero.msstyles` completo del install.wim y los catálogos de CatRoot, y no llevar `dwm.exe`.
- Se reinicia solo a las 72 horas. Es de Microsoft y no se puede cambiar.

## Discos y arranque

- Un Windows portátil deja desconectados los discos nuevos, también los VHDX: en diskpart hace falta `online disk`.
- Un VHDX que arranca desde el menú necesita libre todo su tamaño.
- El error útil de diskpart está en su salida, no en el código.

## wxPython

- En una lista dentro de un Frame sin botón por defecto, Intro no llega con `EVT_KEY_DOWN`: `EVT_CHAR_HOOK`.
- Al cambiar de sección quedaban restos de texto pintados: hace falta `Refresh()` en el panel.

## Al probar

- Un Windows PE con un guion que se ejecuta solo borra discos cada vez que arranca. No se deja ninguno hecho.
- En VMware, el lector de discos arranca antes de lo que parece: comprueba siempre desde dónde ha arrancado.
- El VNC de VMware escribe como un teclado de Estados Unidos.
