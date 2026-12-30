"""Los controladores que se han añadido a este Windows (los de la gráfica, la wifi, la impresora...). Se leen sin permisos de administrador."""
from __future__ import annotations

import logging
import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.services.iso import Cancelado

log = logging.getLogger(__name__)
CLASES = {"display": "Gráfica", "net": "Red", "media": "Sonido", "bluetooth": "Bluetooth", "printer": "Impresora", "usb": "USB", "hidclass": "Teclados, ratones y mandos", "system": "Sistema",
		  "scsiadapter": "Discos", "hdc": "Discos", "camera": "Cámara", "image": "Cámara o escáner", "monitor": "Monitor", "keyboard": "Teclado", "mouse": "Ratón", "firmware": "Firmware",
		  "softwarecomponent": "Complemento de otro controlador", "extension": "Complemento de otro controlador", "audioprocessingobject": "Sonido", "biometric": "Huella o cara", "ports": "Puertos",
		  "usbdevice": "USB", "securitydevices": "Seguridad", "smartcardreader": "Lector de tarjetas"}


@dataclass(frozen=True)
class Controlador:
	carpeta: str
	nombre: str
	clase: str
	fabricante: str
	version: str
	bytes: int


def almacen() -> Path:
	return Path(os.environ["SystemRoot"]) / "System32" / "DriverStore" / "FileRepository"


def leer_inf(ruta: Path) -> dict[str, str]:
	"""Clase, fabricante y versión de un .inf, con los textos de su sección Strings ya puestos."""
	crudo = ruta.read_bytes()
	texto = crudo.decode("utf-16", "replace") if crudo[:2] in (b"\xff\xfe", b"\xfe\xff") else crudo.decode("utf-8-sig", "replace")
	version = re.search(r"(?ims)^\s*\[version\](.*?)(?=^\s*\[|\Z)", texto)
	datos = {a.strip().lower(): b.split(";")[0].strip().strip('"') for a, b in re.findall(r"(?m)^\s*([\w.]+)\s*=\s*(.+?)\s*$", version[1] if version else "")}
	textos = {a.strip().strip('"').lower(): b for a, b in re.findall(r'(?m)^\s*("?[\w.\- ]+"?)\s*=\s*"([^"]*)"', texto)}
	return {a: re.sub(r"%([^%]+)%", lambda m: textos.get(m[1].lower(), m[1]), b) for a, b in datos.items()}


def listar() -> list[Controlador]:
	"""Windows guarda una copia de cada .inf añadido como ``INF\\oemN.inf``; se busca a qué carpeta del almacén corresponde por su contenido."""
	propios: dict[int, list[bytes]] = {}
	for p in (Path(os.environ["SystemRoot"]) / "INF").glob("oem*.inf"):
		try:
			propios.setdefault(p.stat().st_size, []).append(p.read_bytes())
		except OSError:
			log.warning("No se puede leer %s", p.name)
	r = []
	for inf in almacen().glob("*/*.inf"):
		try:
			if inf.stat().st_size not in propios or inf.read_bytes() not in propios[inf.stat().st_size]:
				continue
			d = leer_inf(inf)
			clase = d.get("class", "")
			r.append(Controlador(inf.parent.name, inf.name, CLASES.get(clase.lower(), clase or "Otros"), d.get("provider", ""), d.get("driverver", "").split(",")[-1].strip(),
								 sum(p.stat().st_size for p in inf.parent.rglob("*") if p.is_file())))
		except OSError:
			log.warning("No se puede leer %s", inf)
	return sorted(r, key=lambda c: (c.clase, c.fabricante, c.nombre))


def copiar(carpetas: list[str], destino: Path, avance: Callable[[float], None] = lambda _f: None, cancelar: Callable[[], bool] = lambda: False) -> int:
	n = 0
	for i, c in enumerate(carpetas):
		if cancelar():
			raise Cancelado
		o = almacen() / Path(c).name
		if o.is_dir():
			shutil.copytree(o, Path(destino) / o.name.rsplit(".inf_", 1)[0], dirs_exist_ok=True, copy_function=shutil.copyfile)
			n += 1
		avance((i + 1) / len(carpetas))
	return n
