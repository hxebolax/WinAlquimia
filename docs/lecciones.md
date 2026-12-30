# Lo que costó descubrir

Lo que costó averiguar al hacerlo y al probarlo, los días 29 y 30-12-2026.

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

- El menú contextual clásico necesita desde 26H2 dos claves en `HKCU\Software\Classes\CLSID`: `{86ca1aa0-…}` y `{51668040-…}`.
- Para saber si un ajuste existe de verdad, se busca el nombre del valor, en UTF-16, en los .dll de System32 y SystemApps y en los .admx. Muchos de los que circulan no están en ninguno.
- Spotify se niega a instalarse como administrador, y el primer inicio lo es. Se deja en `RunOnce` del usuario, que se hace sin permisos al volver a entrar. Una orden de `RunOnce` no puede pasar de 260 letras.
- Al mover las carpetas personales hay que copiar también su `desktop.ini` y poner la carpeta de solo lectura. Si no, salen con el nombre en inglés.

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

## Reparar Windows

- `w32tm /resync` termina con código 0 aunque no haya red. Hay que preguntar la hora aparte (SNTP) para saber si está bien.
- `sfc` escribe en UTF-16 y en el idioma de Windows. Lo que ha reparado se saca de las líneas `[SR]` de CBS.log. Con un Windows apagado, el registro de `/offlogfile` no lleva fechas.
- `Repair-Volume -Scan` contesta `NoErrorsFound` en cualquier idioma; `chkdsk`, no.
- `netsh int ip reset` suele acabar con «Acceso denegado» en una clave protegida aunque haya hecho lo demás.
- Tras reiniciar Windows Update, `SoftwareDistribution` no existe hasta que Windows la necesita. Es normal.
- `$Windows.~BT` puede tener una actualización esperando al reinicio: no se borra si hay uno pendiente.
- `os.scandir` no abre carpetas con más de 260 letras sin `\\?\` delante. Fallaba callado y la copia se dejaba archivos.
- `DirEntry.stat()` da `st_ino` 0 en Windows.
- Un proceso con permisos de administrador no ve las unidades de red de quien lo abrió.
- Para saber si un archivo temporal es viejo hay que mirar también cuándo se creó: al descomprimir se conserva la fecha original.
- La tabla de `winget list` cambia de idioma, pero no de orden de columnas, y al redirigirla no corta los textos. Los caracteres chinos ocupan dos sitios.
- `/RevertPendingActions` no se puede usar en un Windows que no ha terminado de instalarse: lo pendiente es su propia instalación, y el primer inicio acaba en «no se pudo configurar uno o varios componentes» (CBS, 0x80070643). Se mira `ImageState`.
- La actualización mensual que viene dentro de la ISO es permanente: `/Remove-Package` da 0x800f0825.
- En el rescate, el arranque va antes que el modo seguro: sin datos de arranque no hay modo seguro que quitar.
- `subprocess.TimeoutExpired` lleva la orden entera en su texto. Si la orden tiene una clave, acaba en el registro.

## wxPython

- En una lista dentro de un Frame sin botón por defecto, Intro no llega con `EVT_KEY_DOWN`: `EVT_CHAR_HOOK`.
- `wx.Simplebook` le quita el foco al árbol al cambiar de página: las Opciones usan paneles sueltos.
- `wx.SimpleHelpProvider` enseña un globo con F1 que se queda con el foco. `ProveedorAyuda` lo evita.
- Una ventana abierta desde el instalador queda detrás: Windows no deja ponerse delante a quien no tiene el foco. Se hace con `AttachThreadInput`.
- Veinticinco secciones en una sola lista confundían: no se sabía cuáles eran para una ISO y cuáles tocaban el Windows en marcha. Se reparten por lo que se quiere hacer, y cada trabajo dice a qué Windows afecta. Las que valen para dos cosas salen en los dos trabajos, no en un menú aparte.
- Lo que pone el foco al mostrar la ventana va con `CallAfter`: para abrir en otra sección hay que pedirlo también con `CallAfter`, o se lo quita.
- Al cambiar de sección quedaban restos de texto pintados: hace falta `Refresh()` en el panel.
- Windows busca Alt+letra solo en el panel del foco y en los que tiene dentro. Desde un panel interior no se llega a la lista de secciones ni a los botones del diálogo: lo hace `seguir_letra`. Las pruebas que miran si se repiten letras no lo ven.
- Al cerrar la ventana principal se destruyen sus diálogos aunque su `ShowModal` siga a medias. Después, `dialogo.Destroy()` da `RuntimeError`: antes hay que mirar `if dialogo:`.
- Con el foco en un texto de varias líneas de solo lectura, Intro no pulsa el botón por defecto. Lo hace `preparar_dialogo`.

## Al probar

- La máquina virtual tiene un puerto serie que escribe en `maquinas/NOMBRE/serie.txt`: los guiones mandan ahí lo mismo que a la pantalla. Se pierden los acentos.
- `python -` sin nada en la entrada se queda esperando para siempre.
- Un Windows PE con un guion que se ejecuta solo borra discos cada vez que arranca. No se deja ninguno hecho.
- En VMware, el lector de discos arranca antes de lo que parece: comprueba siempre desde dónde ha arrancado.
- El VNC de VMware escribe como un teclado de Estados Unidos.

## Compilar y actualizar

- Python 3.15 trae dos `python3t.dll`. La de la raíz reenvía al intérprete sin GIL y la de `abi3t-compat`, al normal. cx_Freeze copia la primera: `cryptography` no carga y la aplicación compilada no puede actualizarse. `setup_cx.py` pone la buena, y también `python3.dll`.
- `--comprobar-arranque` carga la clave pública a propósito: así ese fallo sale al compilar y no el día de la primera actualización.
- El ejecutable en marcha no se puede sobrescribir: el cambio lo hace un .bat cuando se cierra. Si la versión nueva no llega a abrir su ventana, vuelve la anterior.

- El catálogo se cifra después de compilar. `--comprobar-arranque` lo lee, así que un fallo sale al compilar.

## El instalador

- Es un MSI por usuario en `%LOCALAPPDATA%\Programs`. En Archivos de programa no podría guardar su configuración ni actualizarse.
- cx_Freeze solo lo hace en inglés. `tools/instalador.py` cambia los textos dentro del archivo ya creado, y falla si queda alguno sin traducir. Antes hay que decirle al MSI que use la página de códigos 1252, o se pierden las tildes.
- Su pantalla para elegir carpeta es un árbol sin nombre: se ha cambiado por una casilla con su etiqueta.
- Al desinstalar, Windows Installer solo quita lo que puso él: la configuración y las recetas se quedan.

## COM con comtypes

- `COMError` NO es un `OSError`: hay que capturarlo por su nombre.
- Las propiedades con argumento, como `StringData(1)`, no funcionan con los objetos dinámicos: se llaman con `Invoke` y `_invkind`.
- Un objeto COM sin recoger deja abierto su archivo. Después hace falta `gc.collect()`.

## Descargar de Microsoft

- Media Creation Tool lee un `products.xml` que va dentro de un .cab. De ahí salen las direcciones de los ESD y su huella.
- Un ESD de Microsoft lleva el disco entero: la imagen 1 son sus archivos, la 2 y la 3 el instalador, y desde la 4, las ediciones.
- En el catálogo de actualizaciones no hay una interfaz: se leen sus páginas, y los títulos están en inglés.

## Actualizar Windows en el sitio

- `setup.exe /compat scanonly` devuelve 0xC1900210 si se puede. Es lo único que se acepta para seguir.
- Una ISO con `autounattend.xml` no vale para actualizar: podría borrar el disco. Se rechaza.
- La ISO tiene que seguir montada cuando se cierra el programa: se abre como permanente y se suelta al reiniciar.
