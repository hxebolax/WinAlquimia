"""Arrancar el proceso obrero, con permisos de administrador si hacen falta, y escuchar lo que va contando."""
from __future__ import annotations

import ctypes
import json
import logging
import subprocess
import sys
import uuid
from ctypes import wintypes
from pathlib import Path

from app.core import paths
from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)

CANCELADO_POR_LA_PERSONA = 1223


class SinPermiso(Exception):
	"""Se ha dicho que no en el aviso de Control de cuentas de usuario."""


class _Datos(ctypes.Structure):
	_fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
				("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
				("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]


def orden(encargo: Path | None = None) -> list[str]:
	base = [sys.executable] if paths.CONGELADA else [sys.executable, str(paths.ruta_base() / "main.py")]
	return [*base, "--obrero", str(encargo)] if encargo else base


class Trabajo:
	"""Un encargo en marcha. ``novedades()`` se llama de vez en cuando desde la ventana."""

	def __init__(self, accion: str, receta, trabajo: str, destino: str = "", contrasena: str = "", elevar: bool = True, ventana: int = 0,
				 datos: dict | None = None, clave_wifi: str = ""):
		marca, carpeta = uuid.uuid4().hex[:8], paths.ruta_temporales()
		self.progreso, self.senal, encargo = carpeta / f"progreso_{marca}.jsonl", carpeta / f"cancelar_{marca}", carpeta / f"encargo_{marca}.json"
		self.progreso.touch()
		self._leido, self._proceso, self._mango = 0, None, None
		encargo.write_text(json.dumps({"accion": accion, "receta": receta.a_dict() if receta else {}, "trabajo": trabajo, "destino": destino, "contrasena": contrasena, "clave_wifi": clave_wifi, "datos": datos or {},
									   "progreso": str(self.progreso), "cancelar": str(self.senal)}, ensure_ascii=False), encoding="utf-8")
		try:
			if elevar:
				self._elevar(orden(encargo), ventana)
			else:
				self._proceso = subprocess.Popen(orden(encargo), creationflags=SIN_VENTANA)
		except BaseException:
			encargo.unlink(missing_ok=True)
			self.progreso.unlink(missing_ok=True)
			raise

	def _elevar(self, partes: list[str], ventana: int) -> None:
		d = _Datos(cbSize=ctypes.sizeof(_Datos), fMask=0x40 | 0x400, hwnd=ventana, lpVerb="runas", lpFile=partes[0],
				   lpParameters=subprocess.list2cmdline(partes[1:]), lpDirectory=str(paths.ruta_base()), nShow=0)
		ejecutar = ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteExW
		if not ejecutar(ctypes.byref(d)):
			error = ctypes.get_last_error()
			if error == CANCELADO_POR_LA_PERSONA:
				raise SinPermiso
			raise ctypes.WinError(error)
		self._mango = d.hProcess

	def novedades(self) -> list[dict]:
		with open(self.progreso, "rb") as f:
			f.seek(self._leido)
			datos = f.read()
		completas = datos[: datos.rfind(b"\n") + 1]
		self._leido += len(completas)
		return [json.loads(x) for x in completas.decode("utf-8").splitlines() if x.strip()]

	def vivo(self) -> bool:
		if self._proceso is not None:
			return self._proceso.poll() is None
		nucleo = ctypes.WinDLL("kernel32")
		nucleo.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
		return self._mango is not None and nucleo.WaitForSingleObject(self._mango, 0) == 0x102

	def cancelar(self) -> None:
		self.senal.touch()

	def cerrar(self) -> None:
		if self._mango is not None:
			nucleo = ctypes.WinDLL("kernel32")
			nucleo.CloseHandle.argtypes = [wintypes.HANDLE]
			nucleo.CloseHandle(self._mango)
			self._mango = None
		for r in (self.progreso, self.senal):
			try:
				r.unlink(missing_ok=True)
			except OSError:
				log.debug("No se pudo borrar %s", r, exc_info=True)
