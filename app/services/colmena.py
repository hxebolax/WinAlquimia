"""Leer y cambiar un archivo de registro de Windows sin cargarlo en este equipo y sin permisos, con ``offreg.dll``.

Es la biblioteca de Microsoft para registros sueltos y viene con Windows. Se trabaja siempre sobre una copia sacada de la imagen.
"""
from __future__ import annotations

import ctypes
import functools
import os
import struct
import winreg
from collections.abc import Iterator
from ctypes import POINTER, byref, c_void_p, wintypes
from pathlib import Path

NO_ESTA = (2, 3)
FIN = 259
_FIRMAS = {
	"OROpenHive": [wintypes.LPCWSTR, POINTER(c_void_p)], "ORCreateHive": [POINTER(c_void_p)], "ORCloseHive": [c_void_p],
	"ORSaveHive": [c_void_p, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD],
	"ORCreateKey": [c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, c_void_p, POINTER(c_void_p), POINTER(wintypes.DWORD)],
	"OROpenKey": [c_void_p, wintypes.LPCWSTR, POINTER(c_void_p)], "ORCloseKey": [c_void_p], "ORDeleteKey": [c_void_p, wintypes.LPCWSTR],
	"ORDeleteValue": [c_void_p, wintypes.LPCWSTR], "ORSetValue": [c_void_p, wintypes.LPCWSTR, wintypes.DWORD, c_void_p, wintypes.DWORD],
	"ORGetValue": [c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR, POINTER(wintypes.DWORD), c_void_p, POINTER(wintypes.DWORD)],
	"OREnumKey": [c_void_p, wintypes.DWORD, c_void_p, POINTER(wintypes.DWORD), c_void_p, c_void_p, c_void_p],
	"OREnumValue": [c_void_p, wintypes.DWORD, c_void_p, POINTER(wintypes.DWORD), POINTER(wintypes.DWORD), c_void_p, POINTER(wintypes.DWORD)],
	"ORGetKeySecurity": [c_void_p, wintypes.DWORD, c_void_p, POINTER(wintypes.DWORD)], "ORSetKeySecurity": [c_void_p, wintypes.DWORD, c_void_p],
}


@functools.lru_cache(maxsize=1)
def _api():
	dll = ctypes.WinDLL(os.path.join(os.environ["SystemRoot"], "System32", "offreg.dll"))
	for nombre, firma in _FIRMAS.items():
		getattr(dll, nombre).argtypes = firma
		getattr(dll, nombre).restype = wintypes.DWORD
	return dll


def _bien(codigo: int) -> None:
	if codigo:
		raise ctypes.WinError(codigo)


def a_bytes(tipo: int, dato: object) -> bytes:
	if isinstance(dato, bytes):
		return dato
	if tipo == winreg.REG_DWORD:
		return struct.pack("<I", int(dato) & 0xFFFFFFFF)
	if tipo == winreg.REG_QWORD:
		return struct.pack("<Q", int(dato))
	if tipo == winreg.REG_MULTI_SZ:
		return ("".join(f"{x}\0" for x in dato) + "\0").encode("utf-16-le")
	if tipo == winreg.REG_BINARY:
		return bytes(dato)
	return (str(dato) + "\0").encode("utf-16-le")


class Colmena:
	"""Un archivo de registro abierto. ``with Colmena(ruta) as c: c.poner(...); c.guardar()``."""

	def __init__(self, ruta: Path):
		self.ruta, self._h = Path(ruta), c_void_p()
		_bien(_api().OROpenHive(str(ruta), byref(self._h)))

	def __enter__(self) -> Colmena:
		return self

	def __exit__(self, *_e) -> None:
		if self._h:
			_api().ORCloseHive(self._h)
			self._h = c_void_p()

	def guardar(self, destino: Path | None = None) -> None:
		destino = Path(destino or self.ruta)
		temporal = destino.with_name(destino.name + ".nuevo")
		temporal.unlink(missing_ok=True)                          # ORSaveHive no pisa archivos
		_bien(_api().ORSaveHive(self._h, str(temporal), 10, 0))
		if destino == self.ruta:
			self.__exit__()
		os.replace(temporal, destino)

	def _abre(self, clave: str, crear: bool = False) -> c_void_p | None:
		if not clave:
			return self._h
		h = c_void_p()
		if crear:
			actual = self._h
			for parte in clave.split("\\"):                       # una a una: si falta la de en medio, ORCreateKey no la crea
				h = c_void_p()
				codigo = _api().ORCreateKey(actual, parte, None, 0, None, byref(h), None)
				if actual is not self._h:
					_api().ORCloseKey(actual)
				_bien(codigo)
				actual = h
			return h
		codigo = _api().OROpenKey(self._h, clave, byref(h))
		if codigo in NO_ESTA:
			return None
		_bien(codigo)
		return h

	def _cierra(self, h: c_void_p) -> None:
		if h is not self._h:
			_api().ORCloseKey(h)

	def existe(self, clave: str) -> bool:
		h = self._abre(clave)
		if h is None:
			return False
		self._cierra(h)
		return True

	def leer(self, clave: str, valor: str) -> tuple[int, bytes] | None:
		tipo, tam = wintypes.DWORD(), wintypes.DWORD()
		codigo = _api().ORGetValue(self._h, clave or None, valor, byref(tipo), None, byref(tam))
		if codigo in NO_ESTA:
			return None
		_bien(codigo)
		b = ctypes.create_string_buffer(tam.value or 1)
		_bien(_api().ORGetValue(self._h, clave or None, valor, byref(tipo), b, byref(tam)))
		return tipo.value, b.raw[: tam.value]

	def texto(self, clave: str, valor: str) -> str:
		r = self.leer(clave, valor)
		return r[1].decode("utf-16-le", "replace").split("\0")[0] if r and r[0] in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) else ""

	def numero(self, clave: str, valor: str, defecto: int = 0) -> int:
		r = self.leer(clave, valor)
		return struct.unpack("<I", r[1])[0] if r and r[0] == winreg.REG_DWORD else defecto

	def poner(self, clave: str, valor: str, dato: object, tipo: int | None = None) -> None:
		"""Escribe un valor; el tipo se deduce del dato si no se dice."""
		if tipo is None:
			tipo = winreg.REG_DWORD if isinstance(dato, int) else winreg.REG_BINARY if isinstance(dato, bytes) else winreg.REG_MULTI_SZ if isinstance(dato, (list, tuple)) else winreg.REG_SZ
		b, h = a_bytes(tipo, dato), self._abre(clave, crear=True)
		try:
			_bien(_api().ORSetValue(h, valor, tipo, b, len(b)))
		finally:
			self._cierra(h)

	def crear(self, clave: str) -> None:
		self._cierra(self._abre(clave, crear=True))

	def quitar(self, clave: str, valor: str) -> None:
		h = self._abre(clave)
		if h is not None:
			codigo = _api().ORDeleteValue(h, valor)
			self._cierra(h)
			if codigo not in NO_ESTA:
				_bien(codigo)

	def hijas(self, clave: str) -> list[str]:
		h, r = self._abre(clave), []
		if h is None:
			return r
		n = ctypes.create_unicode_buffer(300)
		while True:
			t = wintypes.DWORD(300)
			codigo = _api().OREnumKey(h, len(r), n, byref(t), None, None, None)
			if codigo:
				break
			r.append(n.value)
		self._cierra(h)
		if codigo != FIN:
			_bien(codigo)
		return r

	def valores(self, clave: str) -> Iterator[tuple[str, int, bytes]]:
		h = self._abre(clave)
		if h is None:
			return
		nombre, i = ctypes.create_unicode_buffer(16384), 0
		datos = ctypes.create_string_buffer(65536)
		try:
			while True:
				t, tipo, tam = wintypes.DWORD(16384), wintypes.DWORD(), wintypes.DWORD(len(datos))
				codigo = _api().OREnumValue(h, i, nombre, byref(t), byref(tipo), datos, byref(tam))
				if codigo == 234:                                 # ERROR_MORE_DATA: valor muy grande
					datos = ctypes.create_string_buffer(tam.value + 16)
					continue
				if codigo == FIN:
					return
				_bien(codigo)
				yield nombre.value, tipo.value, datos.raw[: tam.value]
				i += 1
		finally:
			self._cierra(h)

	def borrar(self, clave: str) -> bool:
		if not self.existe(clave):
			return False
		for x in self.hijas(clave):
			self.borrar(f"{clave}\\{x}")
		_bien(_api().ORDeleteKey(self._h, clave))
		return True

	def copiar_de(self, otra: Colmena, clave: str, destino: str | None = None, con_hijas: bool = True) -> bool:
		"""Trae una clave de otro registro, con sus permisos. Lo que ya hubiera y no choque se conserva."""
		origen = otra._abre(clave)
		if origen is None:
			return False
		destino = clave if destino is None else destino
		h = self._abre(destino, crear=True)
		try:
			for nombre, tipo, dato in list(otra.valores(clave)):
				_bien(_api().ORSetValue(h, nombre, tipo, dato, len(dato)))
			tam = wintypes.DWORD()
			_api().ORGetKeySecurity(origen, 7, None, byref(tam))   # dueño, grupo y permisos
			if tam.value:
				sd = ctypes.create_string_buffer(tam.value)
				if not _api().ORGetKeySecurity(origen, 7, sd, byref(tam)):
					_api().ORSetKeySecurity(h, 7, sd)
		finally:
			self._cierra(h)
			otra._cierra(origen)
		if con_hijas:
			for x in otra.hijas(clave):
				self.copiar_de(otra, f"{clave}\\{x}" if clave else x, f"{destino}\\{x}" if destino else x)
		return True
