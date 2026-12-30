# WinAlquimia

Windows 11 a tu gusto, desde un programa que se maneja entero con teclado y lector de pantalla. Coges la ISO oficial, marcas lo que sobra, añades lo que falta y sale una ISO nueva.

- Quita aplicaciones, componentes y servicios, con una explicación de para qué sirve cada cosa y qué pierdes.
- Más de 170 ajustes de privacidad, inteligencia artificial, menú Inicio, Explorador, red, energía, accesibilidad y actualizaciones.
- Mete tus controladores, actualizaciones, programas y archivos, y elige entre más de 130 programas que se instalan solos.
- NVDA, con tu voz y tu configuración, o el Narrador hablan desde la primera pantalla del instalador.
- Graba la ISO en un USB o disco, y comprueba lo grabado.
- Crea un Windows portátil en un disco externo o en un disco virtual.
- Crea un Windows PE con escritorio accesible, Explorador y tus programas, para rescatar equipos.
- Aplica los mismos cambios al Windows ya instalado, y los deshace.
- Trabaja con imágenes WIM y ESD y hace copias completas de Windows.
- Recetas que se guardan, se comparten y se repiten con la versión siguiente.

Usa las herramientas que ya trae Windows y wimlib, que va incluido (GPL 3, wimlib.net). No descarga nada para trabajar, no modifica la ISO original y no activa ni piratea Windows: hace falta tu propia licencia.

## Desde el código

Hace falta Python 3.15 en Windows 10 u 11.

- `entorno.bat crear` prepara el entorno.
- `entorno.bat ejecutar` abre la aplicación.
- `entorno.bat pruebas` pasa las pruebas.
- `entorno.bat compilar` deja el programa en `build\WinAlquimia`.

El catálogo está en `data\catalogo`, en JSON: se puede ampliar sin tocar código.

## Autor

Héctor J. Benítez Corredera. Licencia GPL 3 o posterior.

Windows es una marca de Microsoft. Este programa no tiene relación con Microsoft.
