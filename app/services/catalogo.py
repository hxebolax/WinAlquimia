"""El catálogo de lo que se puede quitar, activar o cambiar. Los datos están en ``data/catalogo``; aquí solo se leen."""
from __future__ import annotations

import fnmatch
import functools
import json
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.core import cifrado, paths

# Lo que marcan los perfiles. Aparte van «winget» y «anadir», que son cosas que se ponen y no que se quitan
SECCIONES = ("aplicaciones", "componentes", "caracteristicas", "servicios", "ajustes", "especiales", "tareas")
# Para esto no hay que abrir la imagen: se hace en el primer inicio
SIN_IMAGEN = frozenset(("tareas",))


@dataclass(frozen=True)
class Elemento:
	seccion: str
	id: str
	nombre: str
	que: str
	ojo: str = ""
	grupo: str = ""
	perfiles: tuple[str, ...] = ()
	patrones: tuple[str, ...] = ()
	datos: dict = field(default_factory=dict, hash=False, compare=False)

	@property
	def explicacion(self) -> str:
		return self.que + (f"\n\nCuidado: {self.ojo}" if self.ojo else "")

	@functools.cached_property
	def para_buscar(self) -> str:
		return sin_acentos(f"{self.nombre} {self.que} {self.grupo} {self.id}")


def sin_acentos(texto: str) -> str:
	return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(c))


def leer(nombre: str):
	"""Un archivo del catálogo. En la versión compilada solo vale el cifrado: dejar un JSON al lado no lo sustituye."""
	# junto al programa, no en data redirigida: es contenido, no algo que se genere al usarlo
	ruta = paths.ruta_base() / "data" / "catalogo" / nombre
	if paths.CONGELADA:
		try:
			datos = ruta.with_suffix(cifrado.EXTENSION).read_bytes()
		except OSError as e:
			raise cifrado.Danado(nombre) from e
		return json.loads(cifrado.descifrar(nombre, datos))
	return json.loads(ruta.with_suffix(".json").read_text(encoding="utf-8"))


def encaja(nombre: str, patrones: Iterable[str]) -> bool:
	"""¿Es este paquete uno de los del catálogo? Los de otras empresas llevan ``*``: su nombre cambia según el equipo."""
	return any(fnmatch.fnmatchcase(nombre.lower(), p.lower()) for p in patrones)


@functools.lru_cache(maxsize=None)
def elementos(seccion: str) -> tuple[Elemento, ...]:
	return tuple(
		Elemento(seccion, d["id"], d["nombre"], d["que"], d.get("ojo", ""), d.get("grupo", ""), tuple(d.get("perfiles", ())), tuple(d.get("patrones", ())), d)
		for d in leer(seccion)
	)


def buscar(seccion: str, id_: str) -> Elemento | None:
	return next((e for e in elementos(seccion) if e.id == id_), None)


@functools.lru_cache(maxsize=1)
def perfiles() -> tuple[dict, ...]:
	return tuple(leer("perfiles"))


def de_perfil(perfil: str) -> dict[str, list[str]]:
	return {s: [e.id for e in elementos(s) if perfil in e.perfiles] for s in SECCIONES}


@functools.lru_cache(maxsize=1)
def _choques() -> dict[str, frozenset[str]]:
	"""Los ajustes que no pueden ir juntos: escriben cosas distintas en el mismo sitio, o son dos formas de elegir lo mismo."""
	valores: dict[tuple, dict[str, object]] = {}
	for e in elementos("ajustes"):
		for c in e.datos.get("registro", ()):
			valores.setdefault((c["colmena"], c["clave"].lower(), c["valor"].lower()), {})[e.id] = c["dato"]
		if e.datos.get("excluye"):
			valores.setdefault(("excluye", e.datos["excluye"]), {})[e.id] = e.id
	r: dict[str, set[str]] = {}
	for quienes in valores.values():
		for a, dato in quienes.items():
			r.setdefault(a, set()).update(b for b, otro in quienes.items() if otro != dato)
	return {a: frozenset(b) for a, b in r.items()}


def incompatibles(id_: str) -> frozenset[str]:
	return _choques().get(id_, frozenset())
