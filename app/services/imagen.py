"""Leer una ISO o carpeta de Windows sin permisos de administrador: qué ediciones trae, qué versión y en qué idioma."""
from __future__ import annotations

import contextlib
import logging
import struct
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

SIN_VENTANA = 0x08000000
ARQUITECTURAS = {"0": "x86", "9": "amd64", "12": "arm64"}


class ImagenNoValida(Exception):
	"""El mensaje se enseña tal cual."""


@dataclass(frozen=True)
class Edicion:
	indice: int
	nombre: str
	version: str
	idioma: str
	arquitectura: str
	bytes: int


@contextlib.contextmanager
def abierta(origen: Path) -> Iterator[Path]:
	"""La carpeta con los archivos de Windows. Si es una ISO, la monta y al salir la desmonta (solo si la montó esta función)."""
	origen = Path(origen)
	if origen.is_dir():
		yield origen
		return
	if not origen.is_file():
		raise ImagenNoValida(f"No se encuentra {origen}")
	from app.services.montar_iso import Montada
	try:
		m = Montada(origen)
	except OSError as e:
		log.exception("No se pudo abrir la ISO")
		raise ImagenNoValida("Windows no puede abrir esa ISO. Puede estar dañada o a medio descargar.") from e
	try:
		yield m.raiz
	finally:
		m.cerrar()


def archivo_de_instalacion(raiz: Path) -> Path:
	for nombre in ("install.wim", "install.esd", "install.swm"):
		ruta = Path(raiz) / "sources" / nombre
		if ruta.is_file():
			return ruta
	raise ImagenNoValida("Aquí no hay un Windows que se pueda modificar: falta sources\\install.wim o install.esd.")


def ediciones(wim: Path) -> list[Edicion]:
	"""Lee el XML que lleva dentro el archivo WIM. No necesita DISM ni permisos."""
	try:
		with open(wim, "rb") as f:
			cabecera = f.read(208)
			if cabecera[:5] != b"MSWIM":
				raise ImagenNoValida("El archivo de instalación no es una imagen de Windows.")
			tamano, posicion = struct.unpack_from("<QQ", cabecera, 72)
			f.seek(posicion)
			texto = f.read(tamano & 0x00FFFFFFFFFFFFFF).decode("utf-16")
		arbol = ET.fromstring(texto.lstrip("\ufeff"))
	except (OSError, struct.error, UnicodeDecodeError, ET.ParseError) as e:
		log.exception("No se puede leer la imagen")
		raise ImagenNoValida("La imagen de Windows está dañada o incompleta.") from e
	lista = []
	for i in arbol.iter("IMAGE"):
		def t(ruta, defecto="", i=i):
			return (i.findtext(ruta) or defecto).strip()
		v = [t("WINDOWS/VERSION/" + x, "0") for x in ("MAJOR", "MINOR", "BUILD", "SPBUILD")]
		lista.append(Edicion(int(i.get("INDEX", "0")), t("DISPLAYNAME") or t("NAME", "Sin nombre"), ".".join(v), t("WINDOWS/LANGUAGES/DEFAULT", "es-ES"),
							 ARQUITECTURAS.get(t("WINDOWS/ARCH"), "amd64"), int(t("TOTALBYTES", "0"))))
	if not lista:
		raise ImagenNoValida("La imagen no contiene ninguna edición de Windows.")
	return lista


def leer(origen: Path) -> list[Edicion]:
	with abierta(origen) as raiz:
		return ediciones(archivo_de_instalacion(raiz))
