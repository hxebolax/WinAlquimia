# Estado del proyecto

Al día a 30-12-2026, versión 2.0.0. Sin publicar.

## Hecho

- ISO de Windows 11 a medida: 172 ajustes, 37 aplicaciones, 19 componentes, 24 servicios, 10 características y 138 programas de winget, con tres perfiles.
- Análisis a fondo de cualquier ISO, controladores, actualizaciones, programas, archivos, .reg y guiones propios.
- NVDA de la persona, con su configuración, o el Narrador, desde la primera pantalla del instalador.
- Instalación automática: cuenta local, segunda cuenta, wifi, clave genérica, partición de datos y entrada automática.
- Grabar en USB o disco con comprobación, y copiar sin borrar.
- Windows portátil en disco o en VHDX con entrada en el menú de arranque.
- Windows PE con escritorio propio, Explorador, NVDA, red, sonido y programas. También en el menú de arranque del equipo.
- Imágenes WIM y ESD: sacar, quitar, partir, juntar, extraer, comprobar, capturar y aplicar.
- Aplicar la receta al Windows en marcha y deshacerla. Guardar controladores.
- Crear una ISO desde la consola con `--crear`.

## Probado en máquina virtual

Con una ISO de Windows 11 25H2 en español, sin red y sin sonido, mirando fotos de la pantalla:

- Grabar la ISO en un disco: arranca en UEFI y en BIOS.
- Instalación automática completa hasta el escritorio, con NVDA abierto en el instalador (su menú sale en español).
- NVDA instalado en silencio desde el guion del primer inicio, y abierto solo tras reiniciar. Se probó ese paso suelto en un Windows ya instalado: falta repetir la instalación entera con él.
- Windows portátil en disco: llega al escritorio.
- VHDX en el menú de arranque: llega al escritorio. La primera vez se reinicia y hay que volver a elegirlo.
- Windows PE: escritorio, Explorador, la aplicación, 7-Zip e «Instalar Windows» hasta la pantalla de idioma. También arrancado desde el menú del equipo.
- Poner y quitar entradas del menú de arranque.
- Aplicar unos 170 ajustes al Windows en marcha y deshacerlos.
- Capturar el Windows en marcha (7,3 GB) y verificar la copia.
- Guardar controladores.
- `--crear` por consola, y arranque con la firma de 2023 y sin «pulsa una tecla».

Estas pruebas se hicieron cuando el programa se llamaba A Medida. Con el nombre nuevo se han repetido las 103 pruebas automáticas, la compilación y un Windows PE sin lector de pantalla, que arranca y abre la aplicación. Lo demás, no.

## Sin probar

- Oír NVDA o el Narrador: la máquina no tenía sonido.
- Un USB físico y un equipo real.
- La wifi, en la instalación y en Windows PE.
- Los programas de winget con Internet.
- La firma de 2023 con el arranque seguro activado.
- Restaurar una copia completa y arrancar de ella.
- Uso diario de las ventanas con lector de pantalla por parte de una persona.
- Windows en ARM64.

## Pendiente o por decidir

- No hay icono: falta `data/icons/app.ico`.
- No hay actualizador, ni firma del ejecutable, ni instalador.
- `ruff` da cuatro avisos menores conocidos.
- Ideas de otras herramientas que aquí no están, sin comprometer nada:
  - descargar desde el programa las ISO y las actualizaciones oficiales;
  - quitar tareas programadas una a una;
  - paquetes de idioma y RSAT;
  - trabajar con varias ediciones a la vez;
  - comprobar si el equipo está listo para los certificados de 2023;
  - volver a quitar lo que devuelve cada actualización grande;
  - actualizar Windows en el sitio conservando programas.
