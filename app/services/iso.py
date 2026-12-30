"""Crear una ISO arrancable con lo que ya trae Windows (IMAPI2), sin descargar oscdimg ni nada de fuera.

La imagen es UDF, porque ``install.wim`` pasa de los 4 GB que admite ISO 9660, y lleva dos arranques: el clásico (BIOS) y el
de UEFI. Windows arma el disco en memoria y aquí se va copiando al archivo por trozos, así que se puede decir cuánto falta y
cancelar a medias.
"""
from __future__ import annotations

import ctypes
import gc
import logging
import os
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)

UDF = 4
SECTOR = 2048
TROZO = 4 * 1024 * 1024
BIOS, EFI = 0, 0xEF


class Cancelado(Exception):
	"""La persona ha pedido parar."""


def _flujo_de_archivo(ruta: Path, IStream):
	"""Un IStream de solo lectura sobre un archivo, como lo pide IMAPI para los sectores de arranque."""
	from comtypes import POINTER

	abrir = ctypes.oledll.shlwapi.SHCreateStreamOnFileEx
	abrir.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.BOOL, ctypes.c_void_p, ctypes.POINTER(POINTER(IStream))]
	flujo = POINTER(IStream)()
	abrir(str(ruta), 0x20, 0, False, None, ctypes.byref(flujo))      # STGM_READ | STGM_SHARE_DENY_WRITE
	return flujo


def crear_iso(carpeta: Path, destino: Path, etiqueta: str, avance: Callable[[float], None] = lambda _f: None, cancelar: Callable[[], bool] = lambda: False) -> int:
	"""Crea ``destino`` con todo lo que hay en ``carpeta``. Devuelve su tamaño en bytes.

	Se escribe con otro nombre y solo al acabar toma el definitivo: una ISO a medias nunca parece terminada.
	"""
	import comtypes
	from comtypes.client import CreateObject, GetModule

	comtypes.CoInitialize()
	GetModule("imapi2fs.dll")
	from comtypes.gen import IMAPI2FS

	carpeta, destino = Path(carpeta), Path(destino)
	arranques = []
	for relativo, plataforma in (("boot/etfsboot.com", BIOS), ("efi/microsoft/boot/efisys.bin", EFI)):
		archivo = carpeta / relativo
		if archivo.is_file():
			op = CreateObject("IMAPI2FS.BootOptions", interface=IMAPI2FS.IBootOptions)
			op.Manufacturer, op.PlatformId, op.Emulation = "Microsoft", plataforma, 0
			op.AssignBootImage(_flujo_de_archivo(archivo, IMAPI2FS.IStream))
			arranques.append(op)
	if not arranques:
		raise FileNotFoundError("La carpeta no tiene los archivos de arranque de Windows")
	fs = CreateObject("IMAPI2FS.MsftFileSystemImage", interface=IMAPI2FS.IFileSystemImage3)
	fs.FileSystemsToCreate = UDF
	fs.UDFRevision = 0x102
	fs.FreeMediaBlocks = 0                                         # sin el tope de tamaño de un DVD
	fs.VolumeName = etiqueta[:32]
	fs.StageFiles = False                                          # no duplica los archivos en la carpeta temporal
	fs.BootImageOptionsArray = arranques
	fs.Root.AddTree(str(carpeta), False)
	resultado = fs.CreateResultImage()
	total = resultado.TotalBlocks * resultado.BlockSize
	flujo = resultado.ImageStream.QueryInterface(IMAPI2FS.IStream)
	parcial = destino.with_name(destino.name + ".parcial")
	bufer = (ctypes.c_ubyte * TROZO)()
	hecho = 0
	try:
		with open(parcial, "wb") as f:
			while hecho < total:
				if cancelar():
					raise Cancelado
				datos = _leer(flujo, bufer, min(TROZO, total - hecho))
				if not datos:
					break
				f.write(datos)
				hecho += len(datos)
				avance(hecho / total)
			f.flush()
			os.fsync(f.fileno())
		if hecho != total:
			raise OSError(f"La ISO se ha quedado corta: {hecho} de {total} bytes")
		os.replace(parcial, destino)
	except BaseException:
		parcial.unlink(missing_ok=True)
		raise
	finally:
		# IMAPI deja abiertos los archivos de origen mientras viva cualquiera de sus objetos
		flujo = resultado = fs = arranques = op = None
		gc.collect()
	return hecho


def _leer(flujo, bufer, cuanto: int) -> memoryview:
	"""Lee del IStream llamando a su método por posición: el envoltorio de comtypes copiaría cada byte a una lista."""
	leidos = wintypes.ULONG()
	tabla = ctypes.cast(flujo, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
	funcion = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG))(tabla[3])
	r = funcion(ctypes.cast(flujo, ctypes.c_void_p), bufer, cuanto, ctypes.byref(leidos))
	if r < 0:
		raise OSError(f"Error 0x{r & 0xFFFFFFFF:08X} al leer la imagen")
	return memoryview(bufer).cast("B")[: leidos.value]
