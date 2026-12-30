"""Tocar lo que Windows reserva para TrustedInstaller dentro de la imagen montada.

Algunas claves y archivos no dejan entrar ni a un administrador. Un programa con permisos de administrador puede, eso sí, activar
los privilegios de copia y restauración, que son los que usa cualquier programa de copias de seguridad: con ellos se puede
escribir o borrar sin cambiar el dueño ni los permisos de nada. Solo valen para este proceso y se pierden al cerrarlo.
"""
from __future__ import annotations

import ctypes
import functools
import logging
import os
from ctypes import wintypes as w
from pathlib import Path

log = logging.getLogger(__name__)

PRIVILEGIOS = ("SeBackupPrivilege", "SeRestorePrivilege")
CON_RESTAURACION = 4                         # REG_OPTION_BACKUP_RESTORE
SAM_ESCRIBIR, SAM_BORRAR = 0x20006, 0x00010000
BORRAR, SINCRONIZAR = 0x00010000, 0x00100000
COMPARTIR, EXISTENTE = 7, 3
COMO_COPIA, SIN_SEGUIR_ENLACES = 0x02000000, 0x00200000
BORRADO_EX, MARCAS = 21, 0x1 | 0x2 | 0x10      # borrar, al estilo POSIX, y aunque sea de solo lectura

_a = ctypes.WinDLL("advapi32", use_last_error=True)
_k = ctypes.WinDLL("kernel32", use_last_error=True)
_n = ctypes.WinDLL("ntdll")
_k.GetCurrentProcess.restype = w.HANDLE
_k.CreateFileW.restype = w.HANDLE
_k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
_k.SetFileInformationByHandle.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
_k.CloseHandle.argtypes = [w.HANDLE]
_a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
_a.LookupPrivilegeValueW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPVOID]
_a.AdjustTokenPrivileges.argtypes = [w.HANDLE, w.BOOL, w.LPVOID, w.DWORD, w.LPVOID, w.LPVOID]
_a.RegCreateKeyExW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD, w.LPWSTR, w.DWORD, w.DWORD, w.LPVOID, ctypes.POINTER(w.HANDLE), w.LPVOID]
_a.RegCreateKeyExW.restype = ctypes.c_long
_n.NtDeleteKey.argtypes = [w.HANDLE]
_n.NtDeleteKey.restype = ctypes.c_long


class _Privilegio(ctypes.Structure):
	_fields_ = [("cuantos", w.DWORD), ("id", ctypes.c_int64), ("atributos", w.DWORD)]
	_pack_ = 4
	_layout_ = "ms"


@functools.cache
def activar() -> bool:
	"""Activa los privilegios. ``False`` si este proceso no es de administrador."""
	ficha = w.HANDLE()
	if not _a.OpenProcessToken(_k.GetCurrentProcess(), 0x28, ctypes.byref(ficha)):
		return False
	bien = True
	try:
		for nombre in PRIVILEGIOS:
			p = _Privilegio(1, 0, 2)
			id_ = ctypes.c_int64()
			if not _a.LookupPrivilegeValueW(None, nombre, ctypes.byref(id_)):
				bien = False
				continue
			p.id = id_.value
			ctypes.set_last_error(0)
			_a.AdjustTokenPrivileges(ficha, False, ctypes.byref(p), 0, None, None)
			bien = bien and ctypes.get_last_error() == 0           # 1300: el proceso no tiene ese privilegio
	finally:
		_k.CloseHandle(ficha)
	if not bien:
		log.info("Sin privilegios de restauración")
	return bien


def abrir_clave(raiz: int, ruta: str, permiso: int = SAM_ESCRIBIR) -> int:
	"""Abre (o crea) una clave del registro aunque sus permisos no lo dejen. Quien llama la cierra con ``winreg.CloseKey``."""
	if not activar():
		raise PermissionError(5, "Hacen falta permisos de administrador", ruta)
	h = w.HANDLE()
	error = _a.RegCreateKeyExW(raiz, ruta, 0, None, CON_RESTAURACION, permiso, None, ctypes.byref(h), None)
	if error:
		raise ctypes.WinError(error)
	return h.value


def borrar_clave(raiz: int, ruta: str) -> None:
	"""Borra una clave sin hijas."""
	import winreg
	h = abrir_clave(raiz, ruta, SAM_BORRAR)
	try:
		estado = _n.NtDeleteKey(h)
		if estado < 0:
			raise OSError(f"No se pudo borrar {ruta}: 0x{estado & 0xFFFFFFFF:08x}")
	finally:
		winreg.CloseKey(h)


def _borrar_uno(ruta: str) -> None:
	h = _k.CreateFileW("\\\\?\\" + os.path.abspath(ruta), BORRAR | SINCRONIZAR, COMPARTIR, None, EXISTENTE, COMO_COPIA | SIN_SEGUIR_ENLACES, None)
	if h in (None, ctypes.c_void_p(-1).value):
		raise ctypes.WinError(ctypes.get_last_error())
	try:
		marcas = w.DWORD(MARCAS)
		if not _k.SetFileInformationByHandle(h, BORRADO_EX, ctypes.byref(marcas), ctypes.sizeof(marcas)):
			raise ctypes.WinError(ctypes.get_last_error())
	finally:
		_k.CloseHandle(h)


def borrar(ruta: Path) -> None:
	"""Borra un archivo o una carpeta entera, sea de quien sea. No entra en los enlaces: borra el enlace y ya está."""
	activar()
	if ruta.is_dir() and not ruta.is_symlink() and not ruta.is_junction():
		with os.scandir(ruta) as dentro:
			hijos = [Path(x.path) for x in dentro]
		for h in hijos:
			borrar(h)
	_borrar_uno(str(ruta))
