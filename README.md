# WinAlquimia

Windows 11 a tu gusto, desde un programa que se maneja entero con el teclado y con lector de pantalla.

Partes de la ISO oficial de Microsoft, marcas lo que sobra, añades lo que falta y sale una ISO nueva. Además graba discos, crea un Windows portátil o de rescate y aplica los mismos cambios al Windows que ya tienes.

- Versión: 2.1.0
- Para Windows 10 y 11 de 64 bits. Probado solo en Windows 11
- Licencia: GPL 3 o posterior
- Autor: [Héctor J. Benítez Corredera](https://github.com/hxebolax)

Este documento tiene dos partes: [para quien lo usa](#para-quien-lo-usa) y [para quien programa](#para-quien-programa).

---

## Para quien lo usa

### Qué puedes hacer

**Preparar tu Windows**

- Descargar Windows 11 y sus actualizaciones de los servidores de Microsoft, y comprobar que una ISO es la original.
- Quitar aplicaciones, componentes, servicios y tareas programadas. De cada cosa se explica para qué sirve y qué pierdes.
- Elegir entre 239 ajustes de privacidad, inteligencia artificial, menú Inicio, Explorador, red, energía, accesibilidad y actualizaciones.
- Añadir controladores, actualizaciones, archivos, idiomas y 474 programas, en 26 categorías, que se instalan solos. Puede marcar los que ya tienes en tu equipo.
- Llevar varias ediciones en la misma ISO.
- Dejar contestadas las preguntas del instalador.

**Usarlo**

- Grabar la ISO en un USB o disco y comprobar lo grabado.
- Crear un Windows portátil en un disco externo o en un disco virtual.
- Crear un Windows PE con escritorio, Explorador y tus programas, para rescatar equipos. También se puede poner en el menú de arranque del equipo.
- Trabajar con imágenes WIM y ESD: sacar, quitar, juntar o partir ediciones, extraer archivos y comprobar que no están dañadas.

**Cuidar el Windows que ya tienes**

- Aplicarle los mismos cambios, y deshacerlos.
- Volver a quitar lo que devuelven las actualizaciones grandes.
- Pasar a una versión más nueva sin perder programas ni archivos.
- Ver si está activado y activarlo con tu propia licencia.
- Guardar los controladores, y hacer copias completas de Windows y devolverlas.
- Reparar archivos dañados, actualizaciones atascadas, red o sonido, y limpiar lo que solo ocupa sitio.
- Reparar un Windows que no arranca, desde el Windows PE y con lector de pantalla.
- Poner al día o desinstalar programas, y elegir qué arranca con Windows.
- Guardar tus carpetas, NVDA, marcadores, wifi y controladores antes de formatear, y devolverlos después.
- Ver un informe del equipo con lo que conviene mirar.

### Pensado para lector de pantalla

- NVDA, con tu voz y tu configuración, o el Narrador pueden hablar desde la primera pantalla del instalador de Windows.
- Todas las listas se recorren por columnas con las flechas, y Control con un número lee la columna que quieras. Tú eliges qué columnas se ven y qué se dice.
- Todo tiene nombre, letra de acceso y una explicación con Control y H.
- Los perfiles no quitan nunca lo que necesita un lector de pantalla.

### Qué necesita

- Windows de 64 bits, Intel o AMD. En Windows 10 y en equipos ARM no se ha probado.
- La ISO original de Windows 11, que puede descargar el propio programa, y tu licencia.
- Unos 40 GB libres en un disco NTFS para crear una ISO. Tarda entre media hora y dos horas por edición.
- Internet, solo para descargar, activar, instalar programas y buscar versiones nuevas.
- Permisos de administrador, solo en los trabajos que cambian Windows, una imagen o un disco. Se piden en ese momento.

### Instalarlo

Descarga una de las dos cosas de la [última versión](https://github.com/hxebolax/WinAlquimia/releases/latest):

- `WinAlquimia_v2.1.0_instalador.msi`: se instala en tu cuenta, sin permisos de administrador, con accesos directos.
- `WinAlquimia_v2.1.0.zip`: descomprímelo donde quieras, también en un USB, y abre `WinAlquimia.exe`.

El programa no lleva todavía la firma digital que pide Windows, así que puede salir el aviso «Windows protegió su PC». Se abre con «Más información» y «Ejecutar de todas formas».

Cuando haya una versión nueva te avisa, y se actualiza si aceptas.

### Empezar

Al abrirlo pregunta «¿Qué quieres hacer hoy?» y enseña solo las secciones de lo que elijas: crear un Windows a medida, cambiar el que usas sin reinstalar, repararlo y cuidarlo, arreglar un equipo que no arranca, o trabajar con ISO, discos e imágenes.

Para crear un Windows a medida:

1. En «Windows de partida», elige una ISO o descárgala.
2. En el menú Perfiles, elige Limpio, Ligero o Mínimo.
3. En «Lector de pantalla», pulsa «Usar mi NVDA», si lo usas.
4. Pulsa F9 para crear la ISO.
5. En «Grabar en un USB o disco», elige tu USB.

Con F1 se abre el [manual completo](data/docs/manual.md). También están la [lista de teclas](data/docs/teclas.md) y las [novedades](data/docs/novedades.md).

### Lo que conviene saber

- No modifica la ISO original y no activa ni piratea Windows: hace falta tu propia licencia.
- Grabar borra el disco elegido. El disco del Windows que estás usando no se puede elegir nunca.
- Prueba tu ISO en una máquina virtual antes de usarla en un equipo de verdad, y ten copia de tus archivos.
- No envía datos tuyos a nadie.
- Es un programa nuevo. Se ha probado en máquinas virtuales, no en equipos reales, y falta probar con un USB físico, por wifi y con lectores de pantalla en el día a día. Está todo contado en el [estado del proyecto](docs/estado.md).
- No compartas una ISO que lleve tu NVDA, tus contraseñas o tu clave de producto.

### Ayuda y donaciones

Para contar un fallo o pedir algo, abre una [incidencia](https://github.com/hxebolax/WinAlquimia/issues) con lo que hiciste, lo que pasó y el registro más reciente (Herramientas, Abrir la carpeta de registros). También estoy en [Mastodon](https://comunidad.nvda.es/@HXeBoLaX).

Si te gusta mi trabajo, puedes [invitarme a un café](https://www.paypal.com/paypalme/hjbcdonaciones?country.x=ES&locale.x=es_ES).

---

## Para quien programa

### Qué hace falta

- Windows 10 u 11 de 64 bits.
- [Python 3.15](https://www.python.org/downloads/) de 64 bits, el normal, no el que va sin GIL.
- Git.
- Solo para firmar el ejecutable: el SDK de Windows y un certificado.
- Solo para probar lo que toca discos o Windows: VMware Workstation.

### Preparar el entorno

```
git clone https://github.com/hxebolax/WinAlquimia.git
cd WinAlquimia
entorno.bat crear
entorno.bat ejecutar
```

`entorno.bat` sin nada detrás abre un menú con todo. Sus órdenes:

- `crear`, `instalar`: el entorno virtual y sus bibliotecas.
- `ejecutar`, `depurar`: abrir la aplicación.
- `pruebas`: las pruebas automáticas.
- `compilar`: el programa, en `build\WinAlquimia`.
- `comprobar`: arranca lo compilado sin enseñar nada y dice si va bien.
- `empaquetar`: el ZIP y su `version.json` firmado.
- `instalador`: el MSI.
- `publicable`: todo lo anterior seguido. No publica nada.
- `limpiar`, `datos`: borrar lo compilado; abrir la carpeta de datos.

### wimlib, en `data\bin\wimlib`

Es el programa que abre y crea las imágenes de Windows. Sin él, WinAlquimia arranca, pero no puede crear una ISO, un Windows PE ni un Windows portátil.

Ya viene en el repositorio: si lo has clonado con Git o has bajado el ZIP del código, no tienes que hacer nada. Si te falta, o quieres ponerlo tú desde su página oficial:

1. Descarga [wimlib-1.14.5-windows-x86_64-bin.zip](https://wimlib.net/downloads/wimlib-1.14.5-windows-x86_64-bin.zip). Está en [wimlib.net](https://wimlib.net), con el nombre «Windows binaries (64-bit)». Tiene que ser la de `x86_64`, no la de `i686` ni la de `aarch64`.
2. Comprueba que es la buena. En PowerShell, en la carpeta donde la hayas bajado:

   ```
   Get-FileHash wimlib-1.14.5-windows-x86_64-bin.zip
   ```

   Tiene que salir `2F446D6FA3866582175F1A22A7BE198EEEE0AEC7ABA5B4E04AD25C99EAE2D265`.
3. Crea la carpeta `data\bin\wimlib` dentro del proyecto, si no existe.
4. Del ZIP, copia ahí estos seis archivos, sueltos, sin ninguna carpeta en medio:
   - `wimlib-imagex.exe`
   - `libwim-15.dll`
   - `COPYING.txt`
   - `COPYING.GPLv3.txt`
   - `COPYING.LGPL.txt`
   - `COPYING.libdivsufsort-lite.txt`

Lo demás del ZIP no hace falta. Las licencias, los cuatro `COPYING`, tienen que ir siempre con el programa. Para ver que funciona, desde la carpeta del proyecto:

```
data\bin\wimlib\wimlib-imagex.exe --version
```

Tiene que decir `wimlib-imagex 1.14.5`. Si falta algo, la compilación se para y lo avisa.

### Compilar

```
entorno.bat pruebas
entorno.bat compilar
entorno.bat comprobar
```

O a mano, dentro del entorno:

```
python -m pytest
python -m ruff check .
python setup_cx.py build_exe
python setup_cx.py bdist_msi
```

Se compila con cx_Freeze. `setup_cx.py` hace varias cosas que conviene conocer:

- Copia una carpeta `data` limpia, sin la configuración ni los registros de quien compila.
- Pone junto al ejecutable `python3.dll` y la `python3t.dll` de `abi3t-compat`. Sin ellas no carga `cryptography` y la aplicación compilada no puede comprobar la firma de las actualizaciones. La `python3t.dll` de la carpeta raíz de Python no vale: es la del intérprete sin GIL.
- Cambia los JSON del catálogo por archivos cifrados, que el programa rechaza si alguien los toca. Desde el código se usan los JSON.
- Incluye los componentes de Visual C++, para que funcione en un Windows recién instalado.

`tools\verificar_build.py` se niega a dar por buena una compilación a la que le falte algo de eso.

### Cómo está hecho

- `main.py`: el arranque.
- `app/core`: configuración, rutas, registro y voz.
- `app/services`: toda la lógica, sin importar wx.
- `app/ui`: las ventanas.
- `data/catalogo`: lo que se puede quitar, cambiar o añadir, en JSON. Se amplía sin tocar código.
- `tests`: las pruebas. No abren ventanas ni cambian el equipo.
- `tools`: compilar, firmar, publicar y las máquinas virtuales.
- `docs`: [estado del proyecto](docs/estado.md), [lo que costó descubrir](docs/lecciones.md), [investigación](docs/investigacion.md) y [fuentes](docs/fuentes.md).

La ventana no tiene permisos especiales. Los trabajos los hace otro proceso, el mismo ejecutable con `--obrero`, que pide permisos de administrador solo cuando hacen falta. Se hablan con archivos JSON.

### Publicar una versión

1. Cambia la versión en `app/core/version.py` y `pyproject.toml`, y escribe las novedades en `data/docs/novedades.md`.
2. `entorno.bat publicable` deja en `build` el ZIP, el MSI y `version.json`.
3. `python tools\publicar.py --servidor --github` los publica. Sin esas opciones solo los repasa.

El actualizador solo acepta lo firmado con la clave Ed25519 del autor. La clave privada está en `tools/claves`, fuera del repositorio. Quien haga su propia versión crea la suya con `python tools\firmar_version.py generar` y cambia la pública en `app/services/actualizador.py`.

### La firma de Windows

Es distinta de la anterior: evita el aviso de «editor desconocido» y necesita un certificado de una autoridad reconocida. Con el certificado en el almacén de la cuenta y el SDK de Windows instalado:

```
set WINALQUIMIA_CERTIFICADO=huella SHA-1 del certificado
entorno.bat compilar
entorno.bat instalador
```

Sin esa variable se compila igual, sin firmar. Para un proyecto de código abierto, [SignPath Foundation](https://signpath.org/terms) firma gratis si cumple sus condiciones. Microsoft explica las demás opciones [en su documentación](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options).

### Colaborar

- Tabulaciones, y comentarios en español que expliquen el porqué.
- Cada control lleva delante su etiqueta, una letra de acceso que no se repita y un texto de ayuda. Hay una prueba que lo comprueba en todas las ventanas.
- Nada que escriba en discos, en el arranque o en el registro se prueba en un equipo de verdad: están las [máquinas virtuales](tools/maquina_virtual/LEEME.md).
- Las reglas completas están en [AGENTS.md](AGENTS.md).

## Licencia y agradecimientos

WinAlquimia es software libre con licencia [GPL 3](LICENSE) o posterior.

Lleva dentro, cada uno con su licencia:

- [wimlib](https://wimlib.net) 1.14.5, sin modificar, para las imágenes de Windows. GPL 3 o LGPL 3. Su código está en su página.
- [Python](https://www.python.org), [wxPython](https://wxpython.org), [cx_Freeze](https://github.com/marcelotduarte/cx_Freeze), [comtypes](https://github.com/enthought/comtypes) y [cryptography](https://cryptography.io).
- [accessible_output2](https://pypi.org/project/accessible-output2/), con las bibliotecas de los lectores de pantalla para hablar con ellos.

Los proyectos de los que se ha aprendido están en [docs/fuentes.md](docs/fuentes.md).

Windows es una marca de Microsoft. Este programa no tiene relación con Microsoft.
