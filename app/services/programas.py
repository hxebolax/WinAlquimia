"""Los programas de este equipo, con winget: cuáles hay, ponerlos al día, quitarlos y pedir los mismos en el Windows nuevo."""
from __future__ import annotations

import json
import logging
import re
import subprocess
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core import paths
from app.services import catalogo
from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)


class SinWinget(Exception):
	"""Este Windows no tiene winget, o no ha contestado."""


def leer_lista(ruta: Path) -> list[str]:
	datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
	return [p["PackageIdentifier"] for f in datos.get("Sources", ()) if f.get("SourceDetails", {}).get("Name") == "winget" for p in f.get("Packages", ())]


def instalados() -> tuple[list[str], list[str]]:
	"""Los que están en el catálogo y los demás. Solo mira: no instala ni actualiza nada."""
	ruta = paths.ruta_temporales() / f"programas_{uuid.uuid4().hex[:8]}.json"
	try:
		r = subprocess.run(["winget.exe", "export", "-o", str(ruta), "--source", "winget", "--disable-interactivity"], capture_output=True, creationflags=SIN_VENTANA, timeout=180)
		if not ruta.is_file():
			log.error("winget export: código %s", r.returncode)
			raise SinWinget("winget no ha dado la lista de programas. Mira si hay Internet y prueba otra vez.")
		hay = leer_lista(ruta)
	except (FileNotFoundError, PermissionError) as e:
		raise SinWinget("Este Windows no tiene winget. Viene con «Instalador de aplicación», en la Tienda.") from e
	except subprocess.TimeoutExpired as e:
		raise SinWinget("winget tarda demasiado en contestar. Prueba más tarde.") from e
	finally:
		ruta.unlink(missing_ok=True)
	conocidos = {e.id.lower(): e.id for e in catalogo.elementos("winget")}
	return [conocidos[x.lower()] for x in hay if x.lower() in conocidos], [x for x in hay if x.lower() not in conocidos]


# ── Los de este equipo: ponerlos al día y quitarlos ──────────────────────────
@dataclass(frozen=True)
class Programa:
	id: str
	nombre: str
	version: str
	nueva: str                             # la versión a la que se puede actualizar, o vacía
	origen: str                            # winget, msstore o vacío si se instaló por su cuenta

	@property
	def se_actualiza(self) -> bool:
		return bool(self.nueva and self.origen)


def _ancho(c: str) -> int:
	return 2 if unicodedata.east_asian_width(c) in "WF" else 0 if unicodedata.combining(c) else 1


def entender_tabla(texto: str) -> list[Programa]:
	"""La tabla de ``winget list``. La cabecera cambia con el idioma, pero no el orden: nombre, identificador, versión, disponible y origen."""
	lineas = texto.replace("\r\n", "\n").split("\n")
	raya = next((n for n, x in enumerate(lineas) if re.fullmatch(r"-{20,}\s*", x)), 0)
	if not raya:
		return []
	cabecera = lineas[raya - 1].rpartition("\r")[2]              # delante quedan los restos del dibujo de espera
	inicios = [m.start() for m in re.finditer(r"\S+", cabecera)]
	if len(inicios) not in (4, 5):
		raise SinWinget("winget ha contestado algo que no se entiende.")
	r = []
	for linea in lineas[raya + 1 :]:
		if not linea.strip():
			break
		celdas, columna = [""] * len(inicios), 0
		for c in linea:
			celdas[max(n for n, i in enumerate(inicios) if i <= columna)] += c
			columna += _ancho(c)
		celdas = [c.strip() for c in celdas]
		if len(inicios) == 4:                                       # si no hay nada que actualizar, esa columna no sale
			celdas.insert(3, "")
		if celdas[1]:
			r.append(Programa(celdas[1], celdas[0], celdas[2], celdas[3], celdas[4]))
	return r


def en_este_equipo() -> list[Programa]:
	"""Todos menos las aplicaciones de Windows, que se quitan en su sección. Solo mira."""
	try:
		r = subprocess.run(["winget.exe", "list", "--accept-source-agreements", "--disable-interactivity"], capture_output=True, creationflags=SIN_VENTANA, timeout=300)
	except (FileNotFoundError, PermissionError) as e:
		raise SinWinget("Este Windows no tiene winget. Viene con «Instalador de aplicación», en la Tienda.") from e
	except subprocess.TimeoutExpired as e:
		raise SinWinget("winget tarda demasiado en contestar. Prueba más tarde.") from e
	hay = entender_tabla(r.stdout.decode("utf-8", "replace"))
	if not hay:
		log.error("winget list: código %s\n%s", r.returncode, r.stdout.decode("utf-8", "replace")[-1000:])
		raise SinWinget("winget no ha dado la lista de programas. Mira si hay Internet y prueba otra vez.")
	return sorted((p for p in hay if p.origen or not p.id.startswith("MSIX\\")), key=lambda p: p.nombre.lower())


FALLOS_WINGET = {
	0x8A15002B: "ya estaba al día", 0x8A150011: "lo descargado no coincide con lo que dice winget. Espera unos días", 0x8A150056: "no se deja instalar como administrador",
	0x8A150101: "está abierto. Ciérralo y prueba otra vez", 0x8A150102: "hay otra instalación en marcha", 0x8A150103: "alguno de sus archivos está en uso", 0x8A150109: "hay que reiniciar para terminar",
	0x8A15010C: "se ha cancelado desde su instalador", 0x8A150030: "su desinstalador ha dado un error", 0x8A150014: "winget ya no lo encuentra",
}


def hacer(o) -> None:
	"""datos: que (actualizar o quitar), programas ([[identificador, nombre]])."""
	quitar = o.datos["que"] == "quitar"
	lista = o.datos["programas"]
	o.pasos = len(lista)
	for id_, nombre in lista:
		o.paso(f"{'Quitando' if quitar else 'Actualizando'} {nombre}")
		orden = ["winget.exe", "uninstall" if quitar else "upgrade", "--id", id_, "-e", "--silent", "--accept-source-agreements", "--disable-interactivity", *([] if quitar else ["--accept-package-agreements"])]
		try:
			r = subprocess.run(orden, capture_output=True, creationflags=SIN_VENTANA, timeout=3600)
		except (OSError, subprocess.SubprocessError) as e:
			log.exception("winget")
			o.fallo(f"{nombre}: {e}")
			continue
		codigo = r.returncode & 0xFFFFFFFF
		log.info("%s: %#x\n%s", orden[1:4], codigo, r.stdout.decode("utf-8", "replace")[-1500:])
		if codigo in (0, 3010, 1641):
			o.hecho(f"{nombre}: {'quitado' if quitar else 'actualizado'}")
		else:
			o.fallo(f"{nombre}: {FALLOS_WINGET.get(codigo, f'winget ha contestado {codigo:#x}')}")
