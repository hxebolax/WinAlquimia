"""Máquinas virtuales de VMware para probar sin tocar este equipo: sin ventana, sin red y sin sonido hacia fuera.

	python maquina.py crear    NOMBRE --iso A.iso [--iso B.iso] --disco 100 [--disco 20] [--bios] [--de-cero]
	python maquina.py arrancar NOMBRE
	python maquina.py foto     NOMBRE salida.png [acciones...]
	python maquina.py parar    NOMBRE
	python maquina.py lista

Las máquinas quedan en ``maquinas/`` (no se sube). Los discos son archivos: nunca se usa un disco físico.
Acciones, en orden, antes de la foto: ``k:ctrl+esc`` combinación, ``tab:3`` tecla repetida, ``t:texto`` escribir, ``z:2`` esperar.
"""
from __future__ import annotations

import argparse
import re
import socket
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MAQUINAS = RAIZ / "maquinas"
VMWARE = Path(r"C:\Program Files (x86)\VMware\VMware Workstation")
PRIMER_PUERTO = 5987
PRIMERA_ISO = 5                    # los discos van en sata0:0 a 4 y las ISO, de 5 en adelante

BASE = """.encoding = "UTF-8"
config.version = "8"
virtualHW.version = "21"
guestOS = "windows11-64"
uefi.secureBoot.enabled = "FALSE"
memsize = "8192"
numvcpus = "4"
cpuid.coresPerSocket = "4"
pciBridge0.present = "TRUE"
pciBridge4.present = "TRUE"
pciBridge4.virtualDev = "pcieRootPort"
pciBridge4.functions = "8"
sata0.present = "TRUE"
usb.present = "TRUE"
sound.present = "TRUE"
sound.virtualDev = "hdaudio"
sound.startConnected = "FALSE"
sound.autodetect = "FALSE"
sound.fileName = "-1"
floppy0.present = "FALSE"
serial0.present = "TRUE"
serial0.fileType = "file"
serial0.fileName = "serie.txt"
ethernet0.present = "FALSE"
RemoteDisplay.vnc.enabled = "TRUE"
RemoteDisplay.vnc.ip = "127.0.0.1"
msg.autoAnswer = "TRUE"
virtualHW.productCompatibility = "hosted"
"""

TECLAS = {"intro": 0xff0d, "tab": 0xff09, "esc": 0xff1b, "abajo": 0xff54, "arriba": 0xff52, "dcha": 0xff53, "izda": 0xff51, "win": 0xffeb, "alt": 0xffe9,
		  "ctrl": 0xffe3, "mayus": 0xffe1, "f1": 0xffbe, "f3": 0xffc0, "f6": 0xffc3, "f9": 0xffc6, "f4": 0xffc1, "f5": 0xffc2, "f10": 0xffc7, "esp": 32, "inicio": 0xff50, "fin": 0xff57, "supr": 0xffff, "ins": 0xff63,
		  "bloq": 0xffe5}
# VMware traduce cada carácter como si el teclado fuera el de Estados Unidos. En un Windows en español estos se escriben así.
# La barra invertida no se puede escribir: por eso el banco se lanza con órdenes que no la necesitan.
ESPANOL = {"&": "mayus+6", "-": "/", ":": "mayus+.", "/": "mayus+7", '"': "mayus+2"}


def _vmx(nombre: str) -> Path:
	return MAQUINAS / nombre / "maquina.vmx"


def _puerto(vmx: Path) -> int:
	return int(re.search(r'vnc\.port = "(\d+)"', vmx.read_text(encoding="utf-8"))[1])


def _vmrun(*argumentos: str) -> None:
	subprocess.run([str(VMWARE / "vmrun.exe"), "-T", "ws", *argumentos], check=True)


def crear(nombre: str, isos: list[Path], discos: list[int], bios: bool, de_cero: bool) -> None:
	vmx = _vmx(nombre)
	usados = {_puerto(p) for p in MAQUINAS.glob("*/maquina.vmx") if p != vmx}
	puerto = next(p for p in range(PRIMER_PUERTO, PRIMER_PUERTO + 100) if p not in usados)
	vmx.parent.mkdir(parents=True, exist_ok=True)
	texto = BASE + f'displayName = "WinAlquimia {nombre}"\nfirmware = "{"bios" if bios else "efi"}"\nRemoteDisplay.vnc.port = "{puerto}"\n'
	for i, gigas in enumerate(discos):
		disco = vmx.parent / f"disco{i}.vmdk"
		if de_cero:
			disco.unlink(missing_ok=True)
		if not disco.exists():
			subprocess.run([str(VMWARE / "vmware-vdiskmanager.exe"), "-c", "-s", f"{gigas}GB", "-a", "lsilogic", "-t", "0", str(disco)], check=True, capture_output=True)
		texto += f'sata0:{i}.present = "TRUE"\nsata0:{i}.fileName = "{disco.name}"\n'
	for i, iso in enumerate(isos, PRIMERA_ISO):
		texto += f'sata0:{i}.present = "TRUE"\nsata0:{i}.deviceType = "cdrom-image"\nsata0:{i}.fileName = "{iso.resolve(strict=True)}"\n'
	vmx.write_text(texto, encoding="utf-8", newline="\n")
	print(f"{nombre}: creada, puerto {puerto}")


class Pantalla:
	"""Un cliente VNC mínimo, solo local: teclas y foto de la pantalla."""

	def __init__(self, puerto: int):
		self.s = socket.create_connection(("127.0.0.1", puerto), 10)
		self.s.settimeout(15)
		self._lee(12)
		self.s.sendall(b"RFB 003.008\n")
		if 1 not in self._lee(self._lee(1)[0]):
			raise OSError("La máquina pide contraseña")
		self.s.sendall(b"\1")
		if self._lee(4) != b"\0" * 4:
			raise OSError("La máquina no deja entrar")
		self.s.sendall(b"\1")
		self.ancho, self.alto = struct.unpack(">HH", self._lee(4))
		self._lee(16)
		self._lee(struct.unpack(">I", self._lee(4))[0])

	def _lee(self, n: int) -> bytes:
		b = b""
		while len(b) < n:
			c = self.s.recv(n - len(b))
			if not c:
				raise EOFError
			b += c
		return b

	def _tecla(self, baja: int, codigo: int) -> None:
		self.s.sendall(struct.pack(">BBHI", 4, baja, 0, codigo))
		time.sleep(.06)

	def combinacion(self, texto: str) -> None:
		codigos = [TECLAS.get(x) or ord(x) for x in texto.split("+")]
		for c in codigos:
			self._tecla(1, c)
		for c in reversed(codigos):
			self._tecla(0, c)

	def hacer(self, accion: str) -> None:
		que, valor = accion.split(":", 1)
		if que == "z":
			time.sleep(float(valor))
		elif que == "k":
			self.combinacion(valor)
			time.sleep(.4)
		elif que == "t":
			for x in valor:
				self.combinacion(ESPANOL.get(x, x))
		else:
			for _ in range(int(valor)):
				self.combinacion(que)
				time.sleep(.4)

	def foto(self, salida: Path) -> None:
		an, al = self.ancho, self.alto
		self.s.sendall(b"\0\0\0\0" + struct.pack(">BBBBHHHBBB", 32, 24, 0, 1, 255, 255, 255, 16, 8, 0) + b"\0\0\0")
		self.s.sendall(struct.pack(">BBHi", 2, 0, 1, 0))
		self.s.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, an, al))
		im, falta = bytearray(an * al * 4), an * al
		while falta > 0:
			m = self._lee(1)[0]
			if m == 0:
				self._lee(1)
				for _ in range(struct.unpack(">H", self._lee(2))[0]):
					x, y, a, b, _forma = struct.unpack(">HHHHi", self._lee(12))
					d = self._lee(a * b * 4)
					for f in range(b):
						im[((y + f) * an + x) * 4:((y + f) * an + x + a) * 4] = d[f * a * 4:(f + 1) * a * 4]
					falta -= a * b
			elif m == 1:
				self._lee(3)
				self._lee(struct.unpack(">H", self._lee(2))[0] * 6)
			elif m == 3:
				self._lee(3)
				self._lee(struct.unpack(">I", self._lee(4))[0])
		rgb = bytearray(an * al * 3)
		rgb[0::3], rgb[1::3], rgb[2::3] = im[2::4], im[1::4], im[0::4]
		filas = b"".join(b"\0" + rgb[y * an * 3:(y + 1) * an * 3] for y in range(al))

		def trozo(tipo: bytes, datos: bytes) -> bytes:
			return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))

		cabecera = struct.pack(">IIBBBBB", an, al, 8, 2, 0, 0, 0)
		salida.write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", cabecera) + trozo(b"IDAT", zlib.compress(filas, 6)) + trozo(b"IEND", b""))


def principal(argumentos: list[str]) -> int:
	p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ordenes = p.add_subparsers(dest="orden", required=True)
	c = ordenes.add_parser("crear")
	c.add_argument("nombre")
	c.add_argument("--iso", type=Path, action="append", default=[])
	c.add_argument("--disco", type=int, action="append", default=[])
	c.add_argument("--bios", action="store_true")
	c.add_argument("--de-cero", action="store_true", help="vacía los discos que ya tuviera")
	for x in ("arrancar", "parar"):
		ordenes.add_parser(x).add_argument("nombre")
	f = ordenes.add_parser("foto")
	f.add_argument("nombre")
	f.add_argument("salida", type=Path)
	f.add_argument("acciones", nargs="*")
	ordenes.add_parser("lista")
	a = p.parse_args(argumentos)
	if a.orden == "crear":
		if len(a.disco) > PRIMERA_ISO:
			p.error("caben cinco discos como mucho")
		crear(a.nombre, a.iso, a.disco, a.bios, a.de_cero)
	elif a.orden == "arrancar":
		_vmrun("start", str(_vmx(a.nombre)), "nogui")
	elif a.orden == "parar":
		_vmrun("stop", str(_vmx(a.nombre)), "hard")
	elif a.orden == "lista":
		_vmrun("list")
	else:
		pantalla = Pantalla(_puerto(_vmx(a.nombre)))
		for x in a.acciones:
			pantalla.hacer(x)
		pantalla.foto(a.salida)
		print(pantalla.ancho, pantalla.alto)
	return 0


if __name__ == "__main__":
	sys.exit(principal(sys.argv[1:]))
