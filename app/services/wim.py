"""Trabajar con imágenes WIM, ESD y SWM sin montarlas y casi siempre sin permisos de administrador, con wimlib.

wimlib (wimlib.net, GPL 3 o posterior) viaja con la aplicación en ``data/bin/wimlib``. DISM se sigue usando para lo que solo él
sabe hacer: quitar aplicaciones y componentes, e integrar controladores y actualizaciones.
"""
from __future__ import annotations

import logging
import re
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from app.core import paths
from app.services.imagen import SIN_VENTANA
from app.services.iso import Cancelado as Cancelada

log = logging.getLogger(__name__)

Avance = Callable[[float], None]
NADA: Avance = lambda _f: None  # noqa: E731
NUNCA = lambda: False  # noqa: E731
COMPRESIONES = {"rapida": "fast", "normal": "LZX", "maxima": "LZMS"}


def programa() -> Path:
	return paths.ruta_base() / "data" / "bin" / "wimlib" / "wimlib-imagex.exe"


def ejecutar(*argumentos: object, entrada: str | None = None, avance: Avance = NADA, cancelar: Callable[[], bool] = NUNCA) -> str:
	"""Una orden de wimlib. Lanza ``OSError`` con lo que diga si falla."""
	p = subprocess.Popen([str(programa()), *map(str, argumentos)], stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
						 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=SIN_VENTANA)
	if entrada is not None:
		p.stdin.write(entrada.encode("utf-8"))
		p.stdin.close()
	salida, cola = [], b""
	while trozo := p.stdout.read1(8192):
		cola = (cola + trozo)[-200:]
		if tantos := re.findall(rb"\((\d+)%\)", cola):
			avance(int(tantos[-1]) / 100)
		salida.append(trozo)
		if cancelar():
			p.terminate()
			p.wait(60)
			raise Cancelada
	texto = b"".join(salida).decode("utf-8", errors="replace")
	if p.wait():
		log.error("wimlib %s: código %s\n%s", argumentos[:3], p.returncode, texto[-3000:])
		errores = [x.removeprefix("[ERROR]").strip() for x in re.split(r"[\r\n]+", texto) if "ERROR" in x]
		raise OSError("La imagen no se ha podido tratar. " + " ".join(errores or texto.strip().splitlines()[-2:])[:600])
	return texto


def _partes(wim: Path) -> list[str]:
	"""Un install.swm es solo el primero de varios trozos: hay que decirle dónde están los demás."""
	return [f"--ref={wim.with_name(re.sub(r'\d*$', '', wim.stem) + '*.swm')}"] if wim.suffix.lower() == ".swm" else []


def exportar(origen: Path, indice: int | str, destino: Path, compresion: str = "normal", arrancable: bool = False, nombre: str = "", **k) -> None:
	"""Copia una edición (o ``all``) a otro archivo, cambiando de formato si hace falta. Si el destino existe, se añade."""
	solido = ["--solid"] if Path(destino).suffix.lower() == ".esd" or compresion == "maxima" else [f"--compress={COMPRESIONES[compresion]}"]
	extra = ["--boot"] if arrancable else []
	ejecutar("export", origen, indice, destino, *([nombre] if nombre else []), *([] if Path(destino).exists() else solido), *extra, *_partes(Path(origen)), **k)


def borrar_edicion(wim: Path, indice: int, **k) -> None:
	ejecutar("delete", wim, indice, **k)
	ejecutar("optimize", wim, **k)


def partir(wim: Path, primero: Path, megas: int = 3800, **k) -> None:
	"""Trozos .swm que caben en FAT32, que no admite archivos de 4 GB."""
	ejecutar("split", wim, primero, megas, **k)


def juntar(primero: Path, destino: Path, **k) -> None:
	ejecutar("join", destino, *sorted(primero.parent.glob(re.sub(r"\d*$", "", primero.stem) + "*.swm")), **k)


def verificar(wim: Path, **k) -> None:
	ejecutar("verify", wim, *_partes(Path(wim)), **k)


def extraer(wim: Path, indice: int, donde: Path, rutas: Iterable[str], **k) -> None:
	"""Saca archivos sueltos con sus carpetas. Las rutas admiten comodines y las que no existan se saltan."""
	Path(donde).mkdir(parents=True, exist_ok=True)
	lista = "\n".join("/" + r.strip("\\/").replace("\\", "/") for r in rutas) + "\n"
	ejecutar("extract", wim, indice, "@-", f"--dest-dir={donde}", "--no-acls", "--no-attributes", "--nullglob", "--preserve-dir-structure", *_partes(Path(wim)), entrada=lista, **k)


def listar(wim: Path, indice: int) -> list[str]:
	"""Todas las rutas de dentro, con barra invertida delante y tal como se escriben."""
	return [x for x in ejecutar("dir", wim, indice, *_partes(Path(wim))).splitlines() if x.startswith("\\")]


def actualizar(wim: Path, indice: int, ordenes: Iterable[str], **k) -> None:
	"""Cambios sin montar: ``add "origen" "destino"``, ``delete --recursive --force "ruta"``..."""
	ejecutar("update", wim, indice, "--no-acls", entrada="\n".join(ordenes) + "\n", **k)


def aplicar(wim: Path, indice: int, donde: str, **k) -> None:
	"""Vuelca una edición entera en una unidad NTFS. Con sus permisos, así que pide administrador."""
	ejecutar("apply", wim, indice, donde, *_partes(Path(wim)), **k)


def capturar(origen: str, wim: Path, nombre: str, instantanea: bool = False, **k) -> None:
	"""Hace una imagen de una unidad o carpeta. Con ``instantanea`` sirve para el Windows que está en marcha."""
	orden = "append" if Path(wim).exists() else "capture"
	ejecutar(orden, origen, wim, nombre, nombre, *([] if orden == "append" else ["--compress=LZX"]), *(["--snapshot"] if instantanea else []), **k)
