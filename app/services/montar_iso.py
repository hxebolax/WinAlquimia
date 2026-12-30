"""Abrir una ISO como si fuera un disco, con la interfaz de discos virtuales de Windows. Sin PowerShell: en Windows PE no lo hay."""
from __future__ import annotations

import ctypes
import re
import time
from ctypes import wintypes
from pathlib import Path

_v = ctypes.WinDLL("virtdisk")
_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.CloseHandle.argtypes = [wintypes.HANDLE]


class _Tipo(ctypes.Structure):
	_fields_ = [("DeviceId", wintypes.ULONG), ("VendorId", ctypes.c_ubyte * 16)]


# VIRTUAL_STORAGE_TYPE_VENDOR_MICROSOFT, {EC984AEC-A0F9-47E9-901F-71415A66345B}
_MICROSOFT = bytes.fromhex("ec4a98ecf9a0e947901f71415a66345b")


def _lectores() -> dict[int, str]:
	"""Número de lector de CD (real o virtual) → letra."""
	r, b = {}, ctypes.create_unicode_buffer(260)
	for n in range(26):
		letra = chr(65 + n)
		if _k.GetDriveTypeW(letra + ":\\") == 5 and _k.QueryDosDeviceW(letra + ":", b, 260) and (m := re.search(r"CdRom(\d+)$", b.value)):
			r[int(m[1])] = letra
	return r


class Montada:
	"""Mientras exista el objeto la ISO sigue abierta; al cerrarlo Windows la suelta sola, también si el programa se cae."""

	def __init__(self, iso: Path, queda: bool = False):
		"""``queda``: sigue abierta aunque termine este programa, hasta reiniciar. La necesita el instalador de Windows."""
		tipo = _Tipo(1, (ctypes.c_ubyte * 16)(*_MICROSOFT))
		self.mango = wintypes.HANDLE()
		# VIRTUAL_DISK_ACCESS_ATTACH_RO | GET_INFO | DETACH
		if e := _v.OpenVirtualDisk(ctypes.byref(tipo), str(Path(iso).resolve()), 0x10000 | 0x80000 | 0x40000, 0, None, ctypes.byref(self.mango)):
			raise ctypes.WinError(e)
		try:
			error = _v.AttachVirtualDisk(self.mango, None, 5 if queda else 1, 0, None, None)          # READ_ONLY y, si queda, PERMANENT_LIFETIME
			b, n = ctypes.create_unicode_buffer(260), wintypes.ULONG(520)
			if _v.GetVirtualDiskPhysicalPath(self.mango, ctypes.byref(n), b):         # si ya la tenía abierta el Explorador, sirve igual
				raise ctypes.WinError(error)
			lector = int(re.search(r"(\d+)$", b.value)[1])
			for _ in range(60):
				if (letra := _lectores().get(lector)) and Path(letra + ":\\").exists():
					self.raiz = Path(letra + ":\\")
					return
				time.sleep(.25)
			raise OSError("Windows ha abierto la ISO, pero no le ha dado letra de unidad.")
		except BaseException:
			self.cerrar()
			raise

	def soltar(self) -> None:
		"""Para las que ``queda``: cerrar el objeto no basta."""
		if self.mango:
			_v.DetachVirtualDisk(self.mango, 0, 0)

	def cerrar(self) -> None:
		if self.mango:
			_k.CloseHandle(self.mango)
			self.mango = None
