# Instrucciones para una IA que trabaje en WinAlquimia

Suite de escritorio para hacer cualquier cosa con Windows 11: ISO a medida, grabarla, Windows portátil, Windows PE, imágenes y cambios en el Windows instalado. Python 3.15, wxPython y cx_Freeze. Está pensada para usarse entera con lector de pantalla. Todo el proyecto está en español de España.

Se llamaba «A Medida» hasta el 30-12-2026. Nunca se publicó con ese nombre.

## Antes de empezar, lee

- [docs/estado.md](docs/estado.md): qué está hecho, qué está probado y cómo, qué no lo está y qué falta. **Ponlo al día al terminar cada tarea.**
- [docs/lecciones.md](docs/lecciones.md): lo que costó descubrir de DISM, Windows PE, NVDA, el instalador y diskpart. Léelo antes de tocar esas partes.
- [docs/investigacion.md](docs/investigacion.md): qué piden los usuarios, qué tiene la competencia y qué se suele romper.
- [docs/fuentes.md](docs/fuentes.md): los proyectos de `ajustes/`, su licencia y qué se puede copiar.
- [data/docs/manual.md](data/docs/manual.md): cómo lo ve quien lo usa.

## Reglas que no se saltan

- **Nunca se prueba en el equipo de quien desarrolla nada que escriba en discos, en el arranque, en el registro o que pida administrador.** Se prueba en una máquina virtual con `tools/maquina_virtual`.
- Al probar no se abren ventanas, no suena nada y no se lanza NVDA en ese equipo: sustituiría al que se está usando.
- No decir «probado con NVDA» ni «se oye» si solo se ha visto en una foto de la pantalla.
- `ajustes/` es de otras personas: se lee, no se ejecuta y no se sube. De Winhance no se copia nada.
- El disco del Windows en marcha no se puede borrar nunca. Lo impide `app/services/discos.py`, y hay pruebas.
- La ISO original no se modifica.
- No se suben ISO, recetas, claves ni copias de NVDA. No se sube ni se publica nada sin que lo pida quien desarrolla.

## Cómo está montado

- La ventana no tiene permisos especiales. El trabajo lo hace otro proceso, el obrero (`WinAlquimia.exe --obrero encargo.json`), que pide administrador solo si hace falta. Se hablan por archivos JSON.
- Si falla algo suelto, se apunta y se sigue. Si falla algo del que depende el resto, se deshace el montaje.
- `app/services`: la lógica, sin importar wx.
  - `receta.py`: todo lo elegido, y sus avisos. `respuesta.py`: el autounattend.xml y el guion del primer inicio.
  - `obrero.py`: analizar y crear la ISO. `tareas.py`: grabar, portátil, PE, menú de arranque, imágenes, vivo y controladores (`ACCIONES`).
  - `discos.py`, `grabar.py`, `iso.py`, `montar_iso.py`, `imagen.py`, `wim.py`: discos, ISO e imágenes.
  - `registro_windows.py` (con administrador) y `colmena.py` (con offreg, sin permisos): el registro de la imagen. `permisos.py`: lo de TrustedInstaller.
  - `pe.py`, `dependencias.py`, `mudo.py`, `nvda.py`: Windows PE y NVDA fuera de un Windows normal.
  - `vivo.py`: cambios en el Windows en marcha y cómo se deshacen.
- `app/ui`: `ventana_principal.py`, `secciones.py` (la receta), `herramientas.py` (lo demás), `lector.py`, `progreso.py` y `escritorio.py` (el escritorio del Windows PE, `--escritorio`).
- `data/catalogo`: ajustes, aplicaciones, componentes, servicios, características y programas de winget, en JSON. Añadir uno no necesita código: `nombre`, `que` (para qué sirve y qué se pierde), `ojo` si tiene riesgo y `perfiles`.
- `data/bin/wimlib`: wimlib 1.14.5, sin modificar, con sus licencias.
- El Windows PE lleva dentro la aplicación compilada: compila antes de crear uno desde el código.

## Convenciones

- Tabulaciones, LF (CRLF solo en .bat y .cmd), comentarios en español que expliquen el porqué.
- Portable: lo que se genera va en `data/`. Los registros no llevan rutas personales.
- Accesibilidad:
  - `StaticText` creado justo antes de cada control. Letras de acceso sin repetir en cada pantalla ni chocar con los menús (A, P, H, U y la S de Secciones).
  - Botones en español. Control+H explica el control y F1 abre el manual. Escape cierra diálogos, no la ventana principal.
  - No se usan `SpinCtrlDouble`, `SearchCtrl`, `Grid` ni `RichTextCtrl`.
  - Intro en una lista se recoge con `EVT_CHAR_HOOK`.
- El manual es corto y para quien usa el programa: sin detalles internos.
- La versión está en `app/core/version.py` y `pyproject.toml`; las novedades, en `data/docs/novedades.md`.

## Comprobar

```
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe setup_cx.py build_exe
entorno.bat comprobar
```

El programa queda en `build\WinAlquimia`. Para lo que toca Windows de verdad, [tools/maquina_virtual/LEEME.md](tools/maquina_virtual/LEEME.md).
