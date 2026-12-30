"""Las novedades de cada versión: leerlas de ``data/docs/novedades.md`` y saber cuáles no se han visto todavía.

Se entiende ``## Versión 2.1.0`` seguido de lo que trae. La última versión vista se guarda en ``data/config/novedades.json``.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

from app.core import paths

log = logging.getLogger(__name__)
_RE_VERSION = re.compile(r"^##\s+(?:versi[oó]n\s+)?v?(\d+(?:\.\d+){0,3})\b\s*(.*)$", re.IGNORECASE)


@dataclass
class Version:
	numero: str
	encabezado: str
	texto: str


def clave_version(numero: str) -> tuple[int, ...]:
	partes = [int(p) for p in re.findall(r"\d+", numero)[:4]]
	return tuple(partes + [0] * (4 - len(partes)))


def leer_novedades(texto: str) -> list[Version]:
	versiones: list[Version] = []
	for linea in texto.splitlines():
		if m := _RE_VERSION.match(linea.strip()):
			versiones.append(Version(m[1], linea.strip().lstrip("#").strip(), ""))
		elif versiones:
			versiones[-1].texto += linea + "\n"
	for v in versiones:
		v.texto = v.texto.strip()
	return versiones


def novedades_entre(versiones: list[Version], desde: str | None, hasta: str) -> list[Version]:
	"""Las posteriores a ``desde`` hasta ``hasta`` incluida, de la más nueva a la más antigua."""
	minimo = clave_version(desde) if desde else (-1,)
	return sorted((v for v in versiones if minimo < clave_version(v.numero) <= clave_version(hasta)), key=lambda v: clave_version(v.numero), reverse=True)


def _estado() -> Path:
	return paths.ruta_configuracion() / "novedades.json"


def marcar_vista(version: str) -> None:
	temporal = _estado().with_suffix(".tmp")
	try:
		temporal.write_text(json.dumps({"ultima_version_vista": version}), encoding="utf-8")
		os.replace(temporal, _estado())
	except OSError:
		log.warning("No se pudo guardar la última versión vista", exc_info=True)


def pendientes(version: str) -> str:
	"""Lo que hay que enseñar después de actualizar. Vacío si es la primera vez que se abre o ya se ha visto."""
	try:
		ultima = json.loads(_estado().read_text(encoding="utf-8"))["ultima_version_vista"]
	except FileNotFoundError:
		ultima = version
	except (OSError, ValueError, KeyError, TypeError):
		log.warning("Última versión vista ilegible", exc_info=True)
		ultima = version
	marcar_vista(version)
	ruta = paths.ruta_base() / "data" / "docs" / "novedades.md"
	if clave_version(str(ultima)) >= clave_version(version) or not ruta.is_file():
		return ""
	return "\n\n".join(f"{v.encabezado}\n\n{v.texto}" for v in novedades_entre(leer_novedades(ruta.read_text(encoding="utf-8")), str(ultima), version))
