"""Pasar un disco de instalación (una ISO o una carpeta) a un USB o a un disco duro para arrancar desde él."""
from __future__ import annotations

import hashlib
import logging
import mmap
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.services import discos, wim
from app.services.imagen import SIN_VENTANA
from app.services.iso import Cancelado

log = logging.getLogger(__name__)
TOPE_FAT32 = 4 * 1024 ** 3 - 1
TROZO = 4 * 1024 * 1024


def archivos(raiz: Path) -> list[Path]:
	return [p for p in Path(raiz).rglob("*") if p.is_file()]


def ocupa(raiz: Path) -> int:
	return sum(p.stat().st_size for p in archivos(raiz))


def _huella_real(ruta: Path) -> str:
	"""Lee del propio disco, sin la copia que Windows guarda en memoria: si no, un USB defectuoso parecería bueno."""
	from ctypes import wintypes
	k = discos.k32
	k.ReadFile.argtypes = [wintypes.HANDLE, discos.ctypes.c_void_p, wintypes.DWORD, discos.ctypes.POINTER(wintypes.DWORD), discos.ctypes.c_void_p]
	h = k.CreateFileW(str(ruta), 0x80000000, 1, None, 3, 0x20000000, None)      # FILE_FLAG_NO_BUFFERING
	if h == discos.NADIE:
		raise discos.ctypes.WinError(discos.ctypes.get_last_error())
	bufer = mmap.mmap(-1, TROZO)                                                # memoria alineada a página, como exige ese modo
	donde, n, s = discos.ctypes.addressof(discos.ctypes.c_char.from_buffer(bufer)), wintypes.DWORD(), hashlib.sha1(usedforsecurity=False)
	try:
		while True:
			if not k.ReadFile(h, donde, TROZO, discos.ctypes.byref(n), None):
				raise discos.ctypes.WinError(discos.ctypes.get_last_error())
			if not n.value:
				return s.hexdigest()
			s.update(memoryview(bufer)[: n.value])
	finally:
		k.CloseHandle(h)


def copiar(origen: Path, destino: Path, avance: Callable[[float], None], cancelar: Callable[[], bool], saltar: Callable[[Path], bool] = lambda _p: False) -> dict[Path, str]:
	"""Copia un árbol y devuelve la huella de cada archivo, para comprobarlo después."""
	lista = [p for p in archivos(origen) if not saltar(p)]
	total, hecho, huellas = sum(p.stat().st_size for p in lista) or 1, 0, {}
	for p in lista:
		d = Path(destino) / p.relative_to(origen)
		d.parent.mkdir(parents=True, exist_ok=True)
		s = hashlib.sha1(usedforsecurity=False)
		with open(p, "rb") as entra, open(d, "wb") as sale:
			while t := entra.read(TROZO):
				if cancelar():
					raise Cancelado
				sale.write(t)
				s.update(t)
				hecho += len(t)
				avance(hecho / total)
			sale.flush()
			os.fsync(sale.fileno())
		huellas[d] = s.hexdigest()
	return huellas


def comprobar(huellas: dict[Path, str], avance: Callable[[float], None], cancelar: Callable[[], bool]) -> list[str]:
	"""Los archivos que no se han grabado bien."""
	total, hecho, malos = sum(p.stat().st_size for p in huellas) or 1, 0, []
	for p, h in huellas.items():
		if cancelar():
			raise Cancelado
		try:
			if _huella_real(p) != h:
				malos.append(p.name)
			hecho += p.stat().st_size
		except OSError:
			log.exception("No se puede releer %s", p)
			malos.append(p.name)
		avance(hecho / total)
	return malos


def imagen_grande(raiz: Path) -> Path | None:
	"""``install.wim`` o ``install.esd`` si no cabe en FAT32."""
	for n in ("install.wim", "install.esd"):
		p = Path(raiz) / "sources" / n
		if p.is_file() and p.stat().st_size > TOPE_FAT32:
			return p
	return None


def arranque_bios(raiz_iso: Path, unidad: Path) -> None:
	"""El sector de arranque para equipos sin UEFI."""
	propio = Path(os.environ["SystemRoot"]) / "System32" / "bootsect.exe"
	programa = propio if propio.is_file() else Path(raiz_iso) / "boot" / "bootsect.exe"
	r = subprocess.run([str(programa), "/nt60", str(unidad)[:2], "/mbr", "/force"], capture_output=True, creationflags=SIN_VENTANA, timeout=120)
	if r.returncode:
		raise OSError("bootsect: " + r.stdout.decode("oem", "replace").strip()[-300:])


def poner_firma_2023(raiz: Path, trabajo: Path) -> bool:
	"""Cambia los archivos de arranque por los firmados con el certificado de 2023, si la imagen los trae.

	Microsoft está retirando los certificados de arranque seguro de 2011. Un equipo que ya no los acepte solo arranca discos con
	la firma nueva, y uno que no se haya actualizado solo acepta los viejos: por eso es una opción y no lo normal.
	"""
	aux = Path(trabajo) / "firma2023"
	wim.extraer(Path(raiz) / "sources" / "boot.wim", 1, aux, ["Windows/Boot/EFI_EX/*", "Windows/Boot/Fonts_EX/*", "Windows/Boot/PXE_EX/*", "Windows/Boot/DVD_EX/EFI/*"])
	base = aux / "Windows" / "Boot"
	gestor = base / "EFI_EX" / "bootmgfw_EX.efi"
	if not gestor.is_file():
		return False
	for destino, origen in ((Path(raiz) / "efi/boot/bootx64.efi", gestor), (Path(raiz) / "bootmgr.efi", base / "EFI_EX" / "bootmgr_EX.efi")):
		if origen.is_file():
			destino.parent.mkdir(parents=True, exist_ok=True)
			destino.unlink(missing_ok=True)
			shutil.copyfile(origen, destino)
	letras = Path(raiz) / "efi/microsoft/boot/fonts"
	for f in (base / "Fonts_EX").glob("*_EX.ttf"):
		letras.mkdir(parents=True, exist_ok=True)
		(letras / f.name.replace("_EX", "")).unlink(missing_ok=True)
		shutil.copyfile(f, letras / f.name.replace("_EX", ""))
	for nombre in ("efisys", "efisys_noprompt"):             # el segundo lo usa sin_pulsar
		for f in base.glob(f"DVD_EX/EFI/*/{nombre}_EX.bin"):
			(Path(raiz) / f"efi/microsoft/boot/{nombre}.bin").unlink(missing_ok=True)
			shutil.copyfile(f, Path(raiz) / f"efi/microsoft/boot/{nombre}.bin")
	return True


def sin_pulsar(raiz: Path) -> None:
	"""Quita el «pulsa cualquier tecla para arrancar», que solo se ve en pantalla: quien no ve se queda sin arrancar y sin saber por qué."""
	e = Path(raiz) / "efi/microsoft/boot"
	if (e / "efisys_noprompt.bin").is_file():
		(e / "efisys.bin").unlink(missing_ok=True)
		shutil.copyfile(e / "efisys_noprompt.bin", e / "efisys.bin")
	(Path(raiz) / "boot" / "bootfix.bin").unlink(missing_ok=True)          # el mismo aviso en los equipos sin UEFI
