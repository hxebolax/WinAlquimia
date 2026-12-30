# Estado del proyecto

Al día a 30-12-2026, versión 2.1.0. Es la primera que se publica, en https://github.com/hxebolax/WinAlquimia. En el servidor del autor todavía no está.

## Hecho

- Ventana por trabajos: «¿Qué quieres hacer hoy?» y, debajo, solo las secciones de lo elegido.
- ISO de Windows 11 a medida: 239 ajustes, 81 aplicaciones, 19 componentes, 24 servicios, 10 características, 26 grupos de tareas programadas, 29 idiomas y herramientas de Microsoft y 474 programas de winget en 26 categorías, con tres perfiles. Con una edición o con varias.
- Análisis a fondo de cualquier ISO, controladores, actualizaciones, programas, archivos, .reg y guiones propios.
- NVDA de la persona, con su configuración, o el Narrador, desde la primera pantalla del instalador.
- Instalación automática: cuenta local, segunda cuenta, wifi, clave genérica, partición de datos y entrada automática.
- Grabar en USB o disco con comprobación, y copiar sin borrar.
- Windows portátil en disco o en VHDX con entrada en el menú de arranque.
- Windows PE con escritorio propio, Explorador, NVDA, red, sonido y programas. También en el menú de arranque del equipo.
- Imágenes WIM y ESD: sacar, quitar, partir, juntar, extraer, comprobar, capturar y aplicar.
- Aplicar la receta al Windows en marcha, deshacerla y volver a quitar lo que devuelven las actualizaciones grandes. Guardar controladores.
- Descargar Windows y sus actualizaciones de Microsoft, y comprobar si una ISO es la original.
- Actualizar el Windows en marcha con una ISO, conservándolo todo.
- Reparar y limpiar el Windows en marcha: 12 reparaciones y 7 limpiezas.
- Reparar un Windows que no arranca, desde otro o desde el Windows PE: 7 reparaciones, y abrir discos con BitLocker.
- Ver, actualizar y desinstalar programas. Elegir lo que arranca con Windows. Pausar las actualizaciones.
- Copia de lo de cada persona antes de formatear, y devolverla. Receta con lo que tiene el equipo.
- Informe del equipo, y decir en cada lista cómo está ya eso en el equipo.
- Mirar los certificados de arranque de 2023, y ver o activar la licencia con clave propia.
- Categorías con recuento y «Solo lo marcado» en todas las listas para elegir. Marcar los programas que ya tiene el equipo.
- El catálogo va cifrado en la versión compilada.
- Crear una ISO desde la consola con `--crear`.
- Todas las listas por columnas, con Control y un número, y configurables en Opciones.
- Opciones por categorías, visor del manual con apartados y búsqueda, «Acerca de» y donaciones.
- Actualizador con firma propia, desde el servidor del autor, GitHub, los dos u otra dirección.
- Icono, instalador MSI en español, ZIP y herramientas para publicar.
- Firma de Windows preparada, pero sin certificado.

## Probado en máquina virtual con la 2.1.0

El 30-12-2026, con Windows 11 25H2 en español, sin red y sin sonido, mirando fotos de la pantalla:

- Aplicar todos los ajustes del catálogo al Windows en marcha, comprobar valor por valor que están, y deshacerlos: 427 cambios devueltos y ninguno pendiente. Los que son incompatibles se probaron en dos rondas.
- Tareas programadas: 37 desactivadas y devueltas. También en el primer inicio de una instalación.
- Detectar lo que ha vuelto a poner Windows, cambiando algo a mano.
- Mover las carpetas personales a otro disco, y negarse si es un lector. Conservan su nombre en español.
- ISO con Home y Pro cambiadas a la vez, grabada en un disco y comprobada. Ese disco arranca y ofrece las dos ediciones. No se siguió más allá del contrato de licencia.
- Convertir un ESD en ISO. El ESD era hecho aquí, no bajado de Microsoft.
- Actualizar el Windows en marcha con la ISO original: se conservan programas y archivos. A Windows se le dijo que había TPM. Sin decírselo, la aplicación se para antes de tocar nada y explica por qué.
- Instalador como usuario corriente: no pide permisos, está en español, se instala encima de una versión anterior, se quita bien y abre la aplicación delante.
- Actualizador de principio a fin contra un servidor dentro de la máquina: descarga, comprueba la firma, sustituye, arranca la nueva y la da por buena.
- Reparar y limpiar, con las 19 tareas a la vez y habiendo estropeado antes cosas a propósito: vuelven el Bloc de notas cambiado y tres servicios apagados, y se borra un Windows.old de TrustedInstaller sin entrar en un enlace que llevaba dentro.
- Rescatar un Windows al que se le había quitado el arranque y roto el Bloc de notas, y arrancar después solo con ese disco. Desde otro Windows: disco, archivos, arranque y modo seguro. Desde el Windows PE, con la aplicación compilada y solo con el teclado: disco, actualización a medias, archivos y arranque, en dos minutos. Las dos veces llega al escritorio.
- Reparar el almacén de componentes de un Windows apagado con su ISO: termina bien en 15 minutos. No tenía daños, y ese disco no llegó al escritorio por otra causa: se deshizo lo pendiente en una instalación sin acabar. Ahora se impide.
- Rescatar un disco MBR: vuelve a arrancar en un equipo con BIOS. Por la misma causa, no se siguió hasta el escritorio.
- BitLocker: un disco cifrado y cerrado sale como bloqueado, no se abre con otra clave, se abre con la suya y se repara. Desde el Windows PE solo se probó a abrirlo.
- Lo que arranca con Windows: apagar cinco entradas, también una de la Tienda, y deshacerlo. Pausar y reanudar las actualizaciones.
- Copia y devolución de Documentos, con una ruta de más de 260 letras, y de los controladores.
- Los trabajos de «¿Qué quieres hacer hoy?», con el programa compilado, dentro de un Windows PE y solo con el teclado: el foco al abrir, Alt+Y, cambiar de trabajo, Intro, F6, Control y H, abrir desde el rescate y recordar el último trabajo. En un Windows PE salen tres de los cinco; «Cambiar este Windows» y «Reparar y cuidar» se han visto solo en foto, sin teclado de verdad, y en las pruebas automáticas.
- Ventanas: las secciones con su ayuda, las categorías con recuento, la licencia de un Windows sin activar, Opciones, el manual, «Acerca de» y el menú Ayuda. Alt+S desde dentro de una sección.

En el equipo de desarrollo, sin cambiar nada: reconocer los programas instalados, leer la licencia, el informe del equipo, el estado de los ajustes, lo que arranca y los marcadores. Las pruebas automáticas son 297.

## Probado con la 2.0.0 y no repetido

- Grabar la ISO en un disco: arranca en UEFI y en BIOS.
- Instalación automática completa hasta el escritorio, con NVDA abierto en el instalador (su menú sale en español).
- NVDA instalado en silencio desde el guion del primer inicio, y abierto solo tras reiniciar. Se probó ese paso suelto en un Windows ya instalado.
- Windows portátil en disco, y VHDX en el menú de arranque: llegan al escritorio. El VHDX se reinicia la primera vez y hay que volver a elegirlo.
- Windows PE: escritorio, Explorador, la aplicación, 7-Zip e «Instalar Windows» hasta la pantalla de idioma. También arrancado desde el menú del equipo.
- Capturar el Windows en marcha (7,3 GB) y verificar la copia. Guardar controladores.
- `--crear` por consola, y arranque con la firma de 2023 y sin «pulsa una tecla».

## Sin probar

- Oír NVDA o el Narrador: la máquina no tenía sonido. Tampoco el uso diario de las ventanas con lector de pantalla por parte de una persona.
- Un USB físico y un equipo real.
- La wifi, en la instalación y en Windows PE.
- Actualizar y desinstalar programas con winget, y poner en hora el reloj con Internet.
- Copiar y devolver redes wifi, NVDA y firmas de Outlook. En la máquina no había. Los marcadores solo se han leído.
- Quitar una actualización mensual o una a medias en un Windows que las tuviera, y un almacén de componentes con daños de verdad.
- Los programas de winget con Internet. Se comprobó que los 474 identificadores están en winget-pkgs, no que cada uno se instale.
- Descargar de verdad un Windows entero desde los servidores de Microsoft.
- Activar Windows o cambiar su clave.
- El menú contextual clásico en 26H2: lleva las dos claves conocidas.
- La firma de 2023 con el arranque seguro activado.
- Restaurar una copia completa y arrancar de ella.
- Windows en ARM64 y otros idiomas.

## Pendiente o por decidir

- Publicar también en el servidor del autor, con `tools/publicar.py --servidor`. Mientras no esté, el programa busca las versiones nuevas en GitHub.
- Probar en Windows 10.
- Frente a NTLite falta poder tocar cualquier componente de Windows: aquí solo están los del catálogo y los que saca «Analizar a fondo».
- Conseguir un certificado para firmar el ejecutable. SignPath Foundation lo da gratis a proyectos de código abierto ya publicados, que compilen solos en un servidor. Sin él, Windows avisa al abrir el programa.
- Guardar fuera del equipo una copia de `tools/claves/firma_ed25519.key`.
