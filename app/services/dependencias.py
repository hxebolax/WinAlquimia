"""Qué bibliotecas de Windows necesita un programa, leyendo sus archivos. No ejecuta nada.

Windows PE y el instalador son un Windows muy recortado: casi todo lo que «no funciona ahí» falla porque le falta alguna DLL
que en un Windows normal está siempre. Aquí se calcula cuáles son, incluidas las que necesitan esas a su vez.
"""
from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable
from pathlib import Path

EJECUTABLES = {".exe", ".dll", ".pyd", ".ocx", ".cpl", ".ax", ".drv", ".acm"}
# comctl32 la reparte WinSxS según el manifiesto de cada programa: una copia suelta le quitaría los estilos
NO_COPIAR = {"comctl32.dll", "apphelp.dll", "ntdll.dll", "wow64.dll"}
VIRTUALES = ("api-ms-", "ext-ms-")                                   # nombres que resuelve el propio Windows: no son archivos


def importa(ruta: Path) -> tuple[set[str], set[str], int]:
	"""Las DLL sin las que un ejecutable no arranca, las que carga solo si llega a usarlas, y su arquitectura (0x8664, 0x14c...)."""
	d = Path(ruta).read_bytes()
	if d[:2] != b"MZ" or len(d) < 0x40:
		return set(), set(), 0
	pe = struct.unpack_from("<I", d, 0x3C)[0]
	if d[pe:pe + 4] != b"PE\0\0":
		return set(), set(), 0
	maquina, secciones, _, _, _, opcional = struct.unpack_from("<HHIIIH", d, pe + 4)
	o = pe + 24
	largo = struct.unpack_from("<H", d, o)[0] == 0x20B
	base = struct.unpack_from("<Q" if largo else "<I", d, o + (24 if largo else 28))[0]
	tablas = o + (112 if largo else 96)
	cuantas = struct.unpack_from("<I", d, tablas - 4)[0]
	trozos = [struct.unpack_from("<IIII", d, o + opcional + 40 * i + 8) for i in range(secciones)]

	def sitio(rva: int) -> int | None:
		for virtual, dir_, crudo, archivo in trozos:
			if dir_ <= rva < dir_ + max(virtual, crudo):
				return archivo + rva - dir_
		return None

	def nombre(rva: int) -> str | None:
		p = sitio(rva)
		if p is None or p >= len(d):
			return None
		fin = d.find(b"\0", p, p + 260)
		texto = d[p:fin].decode("ascii", "ignore").lower() if fin > 0 else ""
		return texto if re.fullmatch(r"[\w .+@-]+", texto) else None

	salen: tuple[set[str], set[str]] = (set(), set())
	for cual, paso, campo in ((1, 20, 12), (13, 32, 4)):
		if cual >= cuantas:
			continue
		rva = struct.unpack_from("<I", d, tablas + 8 * cual)[0]
		p = sitio(rva) if rva else None
		while p is not None and p + paso <= len(d):
			fila = struct.unpack_from(f"<{paso // 4}I", d, p)
			if not any(fila) or not fila[campo // 4]:
				break
			n = fila[campo // 4]
			if cual == 13 and not fila[0] & 1:                         # formato antiguo: direcciones absolutas
				n -= base
			if texto := nombre(n):
				salen[cual == 13].add(texto)
			p += paso
	return *salen, maquina


def mapa_virtual(apisetschema: Path) -> dict[str, str]:
	"""A qué DLL de verdad apunta cada nombre virtual (``api-ms-win-core-file-l1-2`` → ``kernelbase.dll``), según ese Windows."""
	d = Path(apisetschema).read_bytes()
	pe = struct.unpack_from("<I", d, 0x3C)[0]
	n, opcional = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
	for i in range(n):
		s = pe + 24 + opcional + 40 * i
		if d[s:s + 8].rstrip(b"\0") == b".apiset":
			tam, sitio = struct.unpack_from("<II", d, s + 16)
			t = d[sitio:sitio + tam]
			break
	else:
		return {}
	version, _tam, _marcas, cuantos, entradas = struct.unpack_from("<5I", t)
	if version != 6:
		return {}

	def texto(donde: int, largo: int) -> str:
		return t[donde:donde + largo].decode("utf-16-le", "ignore").lower()
	r = {}
	for i in range(cuantos):
		_m, donde, _largo, corto, valores, nvalores = struct.unpack_from("<6I", t, entradas + 24 * i)
		if nvalores:
			_m, _a, _b, v, vl = struct.unpack_from("<5I", t, valores)       # el primero es el de uso general
			r[texto(donde, corto)] = texto(v, vl)
	return r


def reales(nombres: Iterable[str], virtuales: dict[str, str]) -> set[str]:
	"""Cambia los nombres virtuales por la DLL a la que apuntan; los que no llevan a ninguna se quitan."""
	r = {virtuales.get(re.sub(r"(-\d+)?(\.dll)?$", "", n), "") if n.startswith(VIRTUALES) else n for n in nombres}
	return r - {""}


def nombradas(datos: bytes) -> set[str]:
	"""Las DLL que un programa menciona por su nombre: son las que carga mientras funciona."""
	r = {m.decode("ascii").lower() for m in re.findall(rb"(?<![\w.-])[A-Za-z][\w.-]{1,40}\.(?:dll|cpl|drv|ocx)(?![\w.])", datos)}
	ancho = re.findall(rb"(?:[\w.-]\0){2,40}\.\0(?:d\0l\0l|c\0p\0l|d\0r\0v|D\0L\0L)\0", datos)
	return r | {m.decode("utf-16-le", "ignore").lower() for m in ancho}


def faltan(programa: Iterable[Path], hay: Callable[[str], bool], traer: Callable[[str], Path | None], extra: Iterable[str] = (), virtuales: dict[str, str] | None = None) -> dict[str, Path]:
	"""Las DLL que hay que añadir para que ``programa`` funcione.

	``virtuales`` es el mapa del Windows de destino. ``hay(nombre)`` dice si el destino ya la tiene; ``traer(nombre)`` devuelve la copia sacada de un Windows completo, o ``None`` si
	allí tampoco existe. De las que se añaden solo se siguen las imprescindibles: las de carga retardada arrastrarían medio Windows.
	"""
	archivos = [p for p in programa if p.suffix.lower() in EJECUTABLES]
	propias = {p.name.lower() for p in archivos}
	cola = set(extra)
	for a in archivos:
		fijas, tardias, _ = importa(a)
		cola |= fijas | tardias
	vistas: set[str] = set()
	r: dict[str, Path] = {}
	while cola:
		n = cola.pop()
		if n in vistas:
			continue
		vistas.add(n)
		if n.startswith(VIRTUALES):
			real = (virtuales or {}).get(re.sub(r"(-\d+)?(\.dll)?$", "", n))
			if real:
				cola.add(real)
			continue
		if n in propias or n in NO_COPIAR or hay(n):
			continue
		ruta = traer(n)
		if ruta is None:
			continue
		r[n] = ruta
		fijas, tardias, _ = importa(ruta)
		# algunas piden su carga retardada nada más arrancar, y casi siempre es una de estas (d3d9 y la base de datos de DirectX)
		cola |= fijas | {x for x in tardias if x.startswith("ext-ms-win-dx")}
	return r
