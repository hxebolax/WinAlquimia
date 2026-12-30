"""Los discos del equipo: verlos sin permisos y prepararlos (que los borra) con ellos.

Se pregunta directamente a Windows, sin PowerShell, para que también funcione en Windows PE. Antes de borrar se vuelve a mirar que el
disco con ese número sigue siendo el que se eligió: al enchufar o quitar un USB los números cambian.
"""
from __future__ import annotations

import ctypes
import logging
import os
import struct
import subprocess
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)

BUSES = {1: "SCSI", 2: "ATAPI", 3: "ATA", 7: "USB", 8: "RAID", 9: "iSCSI", 10: "SAS", 11: "SATA", 12: "tarjeta SD", 13: "tarjeta MMC", 14: "virtual", 15: "archivo VHD", 16: "Espacios", 17: "NVMe", 18: "memoria persistente", 19: "UFS"}
GB = 1024 ** 3
MB = 1024 ** 2
FAT32_MAXIMO = 32000                      # megas: Windows no da formato FAT32 a más de 32 GB

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wintypes.HANDLE
k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
NADIE = wintypes.HANDLE(-1).value


class DiscoCambiado(Exception):
	"""El mensaje se enseña tal cual."""


@dataclass(frozen=True)
class Unidad:
	letra: str
	etiqueta: str
	formato: str
	bytes: int
	libres: int


@dataclass(frozen=True)
class Disco:
	numero: int
	nombre: str
	bus: str
	bytes: int
	extraible: bool
	sistema: bool                          # el que lleva el Windows que está en marcha
	unidades: tuple[Unidad, ...] = ()

	@property
	def externo(self) -> bool:
		return self.extraible or self.bus in ("USB", "tarjeta SD", "tarjeta MMC")

	@property
	def firma(self) -> list:
		return [self.numero, self.nombre, self.bytes]

	def __str__(self) -> str:
		dentro = ", ".join(f"{u.letra} {u.etiqueta}".strip() for u in self.unidades) or "sin letras de unidad"
		return f"Disco {self.numero}, {self.nombre}, {tamano(self.bytes)}, {self.bus}{'. ES EL DE WINDOWS' if self.sistema else ''}. Contiene: {dentro}"


@dataclass(frozen=True)
class Particion:
	megas: int                             # 0: lo que quede
	formato: str                           # fat32, ntfs, exfat
	etiqueta: str
	arranque: bool = False
	efi: bool = False


def tamano(b: int) -> str:
	return f"{b / 1000 ** 4:.1f} TB".replace(".", ",") if b >= 1000 ** 4 else f"{b / 1000 ** 3:.0f} GB" if b >= 10 * 1000 ** 3 else f"{b / 1000 ** 3:.1f} GB".replace(".", ",")


def _pregunta(ruta: str, codigo: int, entrada: bytes = b"", hueco: int = 4096) -> bytes | None:
	h = k32.CreateFileW(ruta, 0, 3, None, 3, 0, None)
	if h == NADIE:
		return None
	try:
		b, n = ctypes.create_string_buffer(hueco), wintypes.DWORD()
		return b.raw[: n.value] if k32.DeviceIoControl(h, codigo, entrada or None, len(entrada), b, hueco, ctypes.byref(n), None) else None
	finally:
		k32.CloseHandle(h)


def _letras() -> list[str]:
	bits = k32.GetLogicalDrives()
	return [chr(65 + n) for n in range(26) if bits >> n & 1]


def libres(cuantas: int) -> list[str]:
	usadas = _letras()
	r = [x for x in "PQRSTUVWYZONMLKJIHGFED" if x not in usadas][:cuantas]
	if len(r) < cuantas:
		raise OSError("No quedan letras de unidad libres.")
	return r


def _unidad(letra: str) -> Unidad:
	nombre, formato = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
	k32.GetVolumeInformationW(letra + ":\\", nombre, 64, None, None, None, formato, 64)
	total, libre = ctypes.c_uint64(), ctypes.c_uint64()
	k32.GetDiskFreeSpaceExW(letra + ":\\", None, ctypes.byref(total), ctypes.byref(libre))
	return Unidad(letra + ":", nombre.value, formato.value, total.value, libre.value)


def listar() -> list[Disco]:
	anterior = k32.SetErrorMode(1)                        # un lector de tarjetas vacío abriría un cartel pidiendo un disco
	try:
		de: dict[int, list[str]] = {}
		for x in _letras():
			if k32.GetDriveTypeW(x + ":\\") in (2, 3) and (d := _pregunta(f"\\\\.\\{x}:", 0x560000)) and len(d) >= 12:
				for i in range(struct.unpack_from("<I", d)[0]):
					de.setdefault(struct.unpack_from("<I", d, 8 + 24 * i)[0], []).append(x)
		windows = os.environ.get("SystemDrive", "C:")[0].upper()
		r = []
		for n in range(64):
			g = _pregunta(f"\\\\.\\PhysicalDrive{n}", 0x700A0)          # IOCTL_DISK_GET_DRIVE_GEOMETRY_EX
			p = _pregunta(f"\\\\.\\PhysicalDrive{n}", 0x2D1400, bytes(12))   # IOCTL_STORAGE_QUERY_PROPERTY
			if not g or not p or len(p) < 32 or not (total := struct.unpack_from("<q", g, 24)[0]):
				continue
			textos = [p[o : p.index(b"\0", o)].decode("ascii", "replace").strip() if o else "" for o in struct.unpack_from("<II", p, 12)]
			r.append(Disco(n, " ".join(t for t in textos if t) or "sin nombre", BUSES.get(p[28], "otro"), total, bool(p[10]), windows in de.get(n, []), tuple(_unidad(x) for x in de.get(n, []))))
		return r
	finally:
		k32.SetErrorMode(anterior)


def buscar(firma: list) -> Disco:
	"""El disco que se eligió, o un error si ya no es el mismo."""
	d = next((d for d in listar() if d.firma == list(firma)), None)
	if d is None:
		raise DiscoCambiado("El disco elegido ya no está o ha cambiado de número. No se ha tocado nada: vuelve a elegirlo.")
	if d.sistema:
		raise DiscoCambiado("Ese disco contiene el Windows que estás usando. WinAlquimia no lo borra nunca.")
	return d


def motivo(texto: str) -> str:
	"""La línea de diskpart que explica el fallo; la última suele ser solo «Consulte el registro de eventos»."""
	lineas = [x.strip() for x in texto.splitlines() if x.strip()]
	utiles = [x for x in lineas if not x.lower().startswith(("consulte el registro", "see the system event"))]
	return (utiles or lineas or [""])[-1]


def diskpart(ordenes: list[str], carpeta: Path) -> str:
	guion = Path(carpeta) / "diskpart.txt"
	guion.write_text("\r\n".join(ordenes) + "\r\nexit\r\n", encoding="mbcs", newline="")
	r = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "diskpart.exe"), "/s", str(guion)], capture_output=True, creationflags=SIN_VENTANA, timeout=1800)
	texto = r.stdout.decode("oem", errors="replace")
	log.info("diskpart %s\n%s", ordenes, texto[-3000:])
	if r.returncode:
		raise OSError("No se pudo preparar el disco. " + motivo(texto))
	return texto


def _particiones(gpt: bool, partes: list[Particion], letras: list[str], extraible: bool) -> list[str]:
	r = []
	for p, letra in zip(partes, letras, strict=True):
		# En un USB extraíble Windows no deja crear particiones EFI, pero los equipos UEFI arrancan de cualquier FAT32
		clase = "efi" if gpt and p.efi and not extraible else "primary"
		r += [f"create partition {clase}" + (f" size={p.megas}" if p.megas else ""), f'format quick fs={p.formato} label="{p.etiqueta}"', f"assign letter={letra}"]
		if p.arranque and not gpt:
			r.append("active")
	return r


def preparar(firma: list, gpt: bool, partes: list[Particion], carpeta: Path) -> list[Path]:
	"""BORRA el disco y crea las particiones pedidas. Devuelve la raíz de cada una."""
	d = buscar(firma)
	letras = libres(len(partes))
	diskpart([f"select disk {d.numero}", "online disk noerr", "attributes disk clear readonly noerr", "clean"], carpeta)
	time.sleep(1)
	diskpart([f"select disk {d.numero}", f"convert {'gpt' if gpt else 'mbr'} noerr", *_particiones(gpt, partes, letras, d.extraible)], carpeta)
	return [_espera(x) for x in letras]


def crear_vhd(archivo: Path, megas: int, fijo: bool, gpt: bool, partes: list[Particion], carpeta: Path) -> list[Path]:
	letras = libres(len(partes))
	diskpart([f'create vdisk file="{archivo}" maximum={megas} type={"fixed" if fijo else "expandable"}', f'select vdisk file="{archivo}"', "attach vdisk",
			  # Un Windows portátil deja desconectados los discos nuevos, también los virtuales
			  "online disk noerr", "attributes disk clear readonly noerr",
			  f"convert {'gpt' if gpt else 'mbr'}", *_particiones(gpt, partes, letras, False)], carpeta)
	return [_espera(x) for x in letras]


def soltar_vhd(archivo: Path, carpeta: Path) -> None:
	diskpart([f'select vdisk file="{archivo}"', "detach vdisk"], carpeta)


def _espera(letra: str) -> Path:
	raiz = Path(f"{letra}:\\")
	for _ in range(40):
		if raiz.exists():
			return raiz
		time.sleep(.5)
	raise OSError(f"Windows no ha llegado a abrir la unidad {letra}.")
