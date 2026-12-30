"""El catálogo de lo que se puede quitar, activar o cambiar. Los datos están en ``data/catalogo``; aquí solo se leen."""
from __future__ import annotations

import functools
import json
from dataclasses import dataclass, field

from app.core import paths

SECCIONES = ("aplicaciones", "componentes", "caracteristicas", "servicios", "ajustes", "especiales")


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


def _leer(nombre: str) -> list[dict]:
	# junto al programa, no en data redirigida: es contenido, no algo que se genere al usarlo
	with open(paths.ruta_base() / "data" / "catalogo" / f"{nombre}.json", encoding="utf-8") as f:
		return json.load(f)


@functools.lru_cache(maxsize=None)
def elementos(seccion: str) -> tuple[Elemento, ...]:
	return tuple(
		Elemento(seccion, d["id"], d["nombre"], d["que"], d.get("ojo", ""), d.get("grupo", ""), tuple(d.get("perfiles", ())), tuple(d.get("patrones", ())), d)
		for d in _leer(seccion)
	)


def buscar(seccion: str, id_: str) -> Elemento | None:
	return next((e for e in elementos(seccion) if e.id == id_), None)


@functools.lru_cache(maxsize=1)
def perfiles() -> tuple[dict, ...]:
	return tuple(_leer("perfiles"))


def de_perfil(perfil: str) -> dict[str, list[str]]:
	return {s: [e.id for e in elementos(s) if perfil in e.perfiles] for s in SECCIONES}
