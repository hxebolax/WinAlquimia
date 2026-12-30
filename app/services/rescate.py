"""Reparar un Windows que no arranca, desde otro Windows o desde el Windows PE. El Windows en marcha no sale nunca aquí.

Todo se hace con las herramientas de Microsoft que lleva el entorno de recuperación, sin PowerShell.
"""
from __future__ import annotations

import contextlib
import ctypes
import logging
import os
import re
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.services import discos, grabar, mantenimiento
from app.services.imagen import SIN_VENTANA
from app.services.mantenimiento import Tarea

log = logging.getLogger(__name__)
EFI = bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b")          # {C12A7328-F81F-11D2-BA4B-00A0C93EC93B}
BLOQUEADA = 0x80310000                                         # FVE_E_LOCKED_VOLUME
CLAVE = re.compile(r"\d{6}(-\d{6}){7}")

# En este orden: primero el disco, después lo de dentro y al final el arranque. El modo seguro está en los datos de arranque: antes hay que tenerlos
TAREAS = (
	Tarea("disco", "Comprobar y reparar el disco", "Reparar", "Busca errores en la unidad y los arregla. Es lo primero que hay que hacer. Puede tardar.", "si el disco está muriéndose, saca antes tus archivos con el Explorador: repararlo lo hace trabajar mucho.", True),
	Tarea("pendientes", "Deshacer una actualización a medias", "Reparar", "Para cuando Windows se quedó en «Trabajando en las actualizaciones» o se reinicia sin parar después de actualizarse. Deshace lo que quedó sin terminar."),
	Tarea("ultima", "Quitar la última actualización mensual", "Reparar", "Para cuando dejó de arrancar después de actualizarse y la actualización ya había terminado. Windows la volverá a ofrecer: páusala en «Reparar y cuidar este Windows», Estado, licencia y actualizaciones."),
	Tarea("componentes", "Reparar el almacén de componentes", "Reparar", "De ahí saca Windows sus archivos cuando se estropean. Te pide la ISO de esa misma versión de Windows, para tener de dónde copiar. Sin ella se intenta con lo que haya en el disco."),
	Tarea("archivos", "Reparar los archivos de Windows", "Reparar", "Mira los archivos protegidos de Windows y cambia los dañados.", de_siempre=True),
	Tarea("arranque", "Rehacer el arranque", "Arranque", "Para cuando al encender no aparece Windows, sale una pantalla azul que habla de BCD o el equipo dice que no hay nada que arrancar. Vuelve a poner los archivos de arranque. No toca tus archivos.", de_siempre=True),
	Tarea("seguro", "Salir del modo seguro", "Arranque", "Para cuando Windows arranca siempre en modo seguro."),
)


@dataclass(frozen=True)
class Instalado:
	letra: str                             # «D:», o vacía si está bloqueada y no se sabe
	nombre: str
	disco: int
	bloqueada: bool = False


@dataclass(frozen=True)
class Particion:
	disco: int
	numero: int
	inicio: int
	tamano: int
	arranque: bool                         # la del sistema EFI, o la activa en un disco MBR
	gpt: bool


# ── Buscar ───────────────────────────────────────────────────────────────────
def esta_bloqueada(letra: str) -> bool:
	"""Cifrada con BitLocker y sin abrir. Se sabe porque Windows responde con un error propio al preguntar por ella."""
	discos.k32.GetVolumeInformationW(letra[0] + ":\\", None, 0, None, None, None, None, 0)
	return ctypes.get_last_error() & 0xFFFFFFFF == BLOQUEADA


def sitio(letra: str) -> tuple[int, int] | None:
	"""(disco, posición) de una unidad."""
	d = discos._pregunta(f"\\\\.\\{letra[0]}:", 0x560000)
	return struct.unpack_from("<I", d, 8)[0:1] + struct.unpack_from("<q", d, 16) if d and len(d) >= 32 else None


def marca(letra: str) -> list[int]:
	"""Con qué se reconoce una unidad: el número que se le dio al formatearla y su sitio en el disco."""
	from ctypes import wintypes
	serie = wintypes.DWORD()
	discos.k32.GetVolumeInformationW(letra[0] + ":\\", None, 0, ctypes.byref(serie), None, None, None, 0)
	return [serie.value, *(sitio(letra) or ())]


def nombre_de(raiz: Path) -> str:
	from app.services.colmena import Colmena
	try:
		with Colmena(raiz / "Windows" / "System32" / "config" / "SOFTWARE") as c:
			cv = "Microsoft\\Windows NT\\CurrentVersion"
			compilacion = c.texto(cv, "CurrentBuildNumber")
			nombre = c.texto(cv, "ProductName") or "Windows"
			if compilacion.isdigit() and int(compilacion) >= 22000:
				nombre = nombre.replace("Windows 10", "Windows 11")          # el registro de Windows 11 sigue diciendo 10
			return " ".join(x for x in (nombre, c.texto(cv, "DisplayVersion")) if x)
	except OSError:
		return "Windows"                                        # sin administrador no se deja leer cuál es


def instalados() -> list[Instalado]:
	anterior = discos.k32.SetErrorMode(1)
	propia, r = os.environ.get("SystemDrive", "C:")[0].upper(), []
	try:
		for x in discos._letras():
			if x == propia or discos.k32.GetDriveTypeW(x + ":\\") not in (2, 3):
				continue
			donde = sitio(x)
			if esta_bloqueada(x):
				r.append(Instalado(x + ":", "Bloqueada con BitLocker", donde[0] if donde else -1, True))
				continue
			raiz = Path(x + ":\\")
			with contextlib.suppress(OSError):
				if (raiz / "Windows" / "System32" / "ntoskrnl.exe").is_file() and (raiz / "Windows" / "explorer.exe").is_file():
					r.append(Instalado(x + ":", nombre_de(raiz), donde[0] if donde else -1))
	finally:
		discos.k32.SetErrorMode(anterior)
	return r


def entender_particiones(disco: int, d: bytes) -> list[Particion]:
	"""La respuesta de Windows a IOCTL_DISK_GET_DRIVE_LAYOUT_EX."""
	estilo, cuantas = struct.unpack_from("<II", d)
	r = []
	for i in range(cuantas):
		o = 48 + 144 * i
		if o + 144 > len(d):
			break
		inicio, tamano, numero = struct.unpack_from("<qqI", d, o + 8)
		if numero and tamano:
			r.append(Particion(disco, numero, inicio, tamano, d[o + 32 : o + 48] == EFI if estilo == 1 else bool(d[o + 33]), estilo == 1))
	return r


def particiones(disco: int) -> list[Particion]:
	d = discos._pregunta(f"\\\\.\\PhysicalDrive{disco}", 0x70050, hueco=48 + 144 * 128)
	return entender_particiones(disco, d) if d and len(d) >= 48 else []


def de_arranque(disco: int) -> Particion | None:
	"""La partición de arranque de ese disco o, si no tiene, la única que haya en los demás discos internos."""
	if p := next((p for p in particiones(disco) if p.arranque), None):
		return p
	otras = [p for d in discos.listar() if not d.externo and not d.sistema and d.numero != disco for p in particiones(d.numero) if p.arranque]
	return otras[0] if len(otras) == 1 else None


class ConLetra:
	"""La partición de arranque no tiene letra: se le presta una y se le quita al terminar."""

	def __init__(self, p: Particion, carpeta: Path):
		self.p, self.carpeta, self.letra, self.prestada = p, carpeta, "", False

	def __enter__(self) -> Path:
		self.letra = next((x for x in discos._letras() if sitio(x) == (self.p.disco, self.p.inicio)), "")
		if not self.letra:
			self.letra, self.prestada = discos.libres(1)[0], True
			discos.diskpart([f"select disk {self.p.disco}", f"select partition {self.p.numero}", f"assign letter={self.letra}"], self.carpeta)
		return discos._espera(self.letra)

	def __exit__(self, *_e) -> None:
		if self.prestada:
			try:
				discos.diskpart([f"select disk {self.p.disco}", f"select partition {self.p.numero}", f"remove letter={self.letra}"], self.carpeta)
			except OSError:
				log.exception("La partición de arranque se queda con la letra %s", self.letra)


# ── Reparar ──────────────────────────────────────────────────────────────────
def ultima_acumulativa(texto: str) -> str:
	"""El paquete de la actualización mensual más nueva que esté puesta, en la respuesta de DISM."""
	hay = re.findall(r"Package Identity : (Package_for_RollupFix~\S+~~([\d.]+))\s+State : (?:Installed|Install Pending)", texto)
	return max(hay, key=lambda x: [int(n) for n in x[1].split(".") if n])[0] if hay else ""


def _disco(o, w: Instalado) -> None:
	# 1: había errores y los ha arreglado. 2: ha hecho limpieza
	mantenimiento.seguir(o, [str(mantenimiento._windows() / "System32" / "chkdsk.exe"), w.letra, "/f", "/x"], (0, 1, 2), se_puede_parar=False)
	o.hecho(f"Unidad {w.letra} comprobada y sin errores pendientes")


def sin_terminar(raiz: Path) -> bool:
	"""Si ese Windows no ha acabado nunca de instalarse. Si no se puede saber, se da por acabado: aquí se viene a reparar."""
	from app.services.colmena import Colmena
	try:
		with Colmena(raiz / "Windows" / "System32" / "config" / "SOFTWARE") as c:
			return c.texto("Microsoft\\Windows\\CurrentVersion\\Setup\\State", "ImageState") not in ("", "IMAGE_STATE_COMPLETE")
	except OSError:
		log.exception("No se puede leer cómo quedó la instalación")
		return False


def _pendientes(o, w: Instalado) -> None:
	if sin_terminar(Path(w.letra + "\\")):
		# Lo pendiente es la propia instalación: si se deshace, el primer inicio acaba en «no se pudo configurar uno o más componentes»
		raise OSError("ese Windows no llegó a terminar de instalarse, y deshacer lo que le falta lo dejaría peor. No se ha tocado")
	o.dism(f"/Image:{w.letra}\\", "/Cleanup-Image", "/RevertPendingActions")
	o.hecho("La actualización a medias se deshará en el próximo arranque")


def _ultima(o, w: Instalado) -> None:
	cual = ultima_acumulativa(o.dism(f"/Image:{w.letra}\\", "/Get-Packages"))
	if not cual:
		raise OSError("No hay ninguna actualización mensual que se pueda quitar")
	try:
		o.dism(f"/Image:{w.letra}\\", "/Remove-Package", f"/PackageName:{cual}")
	except OSError as e:
		if "0x800f0825" in str(e):                              # paquete permanente
			raise OSError("la que hay venía ya con Windows al instalarlo, y esa no se puede quitar") from e
		raise
	o.hecho(f"Quitada la última actualización mensual, {cual.rpartition('~')[2]}")


def _componentes(o, w: Instalado) -> None:
	from app.services import imagen

	def repara(*fuente: str) -> None:
		t = o.dism(f"/Image:{w.letra}\\", "/Cleanup-Image", "/RestoreHealth", *fuente)
		o.hecho("El almacén de componentes tenía daños y está reparado" if "corruption was repaired" in t else "El almacén de componentes está bien")
	if not o.datos.get("iso"):
		repara("/LimitAccess")
		return
	with imagen.abierta(Path(o.datos["iso"])) as raiz:
		archivo = imagen.archivo_de_instalacion(raiz)
		hay = imagen.ediciones(archivo)
		cual = next((e for e in hay if w.nombre.lower().startswith(e.nombre.lower() + " ")), hay[0])
		repara(f"/Source:{'esd' if archivo.suffix.lower() == '.esd' else 'wim'}:{archivo}:{cual.indice}", "/LimitAccess")


def _archivos(o, w: Instalado) -> None:
	o.trabajo.mkdir(parents=True, exist_ok=True)
	registro = o.trabajo / "sfc.log"
	mantenimiento.sfc(o, f"/offbootdir={w.letra}\\", f"/offwindir={w.letra}\\Windows", f"/offlogfile={registro}", registro=registro)


def _arranque_de(o, w: Instalado) -> ConLetra:
	p = de_arranque(w.disco)
	if p is None:
		raise OSError("No se encuentra la partición de arranque. Puede que se haya borrado: en ese caso hay que instalar Windows de nuevo, y antes sacar tus archivos")
	o.trabajo.mkdir(parents=True, exist_ok=True)
	return ConLetra(p, o.trabajo)


def _seguro(o, w: Instalado) -> None:
	with _arranque_de(o, w) as raiz:
		bcd = next((p for p in (raiz / "EFI" / "Microsoft" / "Boot" / "BCD", raiz / "Boot" / "BCD") if p.is_file()), None)
		if bcd is None:
			raise OSError("No hay datos de arranque. Marca también «Rehacer el arranque»")
		r = subprocess.run(["bcdedit.exe", "/store", str(bcd), "/deletevalue", "{default}", "safeboot"], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
		o.hecho("Windows ya no arranca en modo seguro" if r.returncode == 0 else "Windows no estaba puesto para arrancar en modo seguro")


def _arranque(o, w: Instalado) -> None:
	con = _arranque_de(o, w)
	with con as raiz:
		idioma = next((p.name for p in Path(w.letra + "\\Windows\\Boot\\EFI").glob("??-??") if (p / "bootmgfw.efi.mui").is_file() and p.name != "en-US"), "en-US")
		orden = [str(mantenimiento._windows() / "System32" / "bcdboot.exe"), w.letra + "\\Windows", "/l", idioma, "/s", str(raiz)[:2], "/f", "UEFI" if con.p.gpt else "ALL" if discos._unidad(con.letra).formato == "FAT32" else "BIOS"]     # los portátiles de aquí son MBR y arrancan de las dos maneras
		r = subprocess.run(orden, capture_output=True, creationflags=SIN_VENTANA, timeout=300)
		log.info("%s: %s", orden, r.stdout.decode("oem", "replace"))
		if r.returncode:
			raise OSError(r.stdout.decode("oem", "replace").strip()[-300:] or f"código {r.returncode}")
		if not con.p.gpt:
			grabar.arranque_bios(raiz, raiz)
	o.hecho("Arranque rehecho. Quita el USB y enciende el equipo")


HACER = {"disco": _disco, "pendientes": _pendientes, "ultima": _ultima, "componentes": _componentes, "archivos": _archivos, "seguro": _seguro, "arranque": _arranque}


def ejecutar(o) -> None:
	"""datos: elegidas, letra, marca, iso (opcional). La letra se vuelve a mirar: al quitar un USB cambian."""
	from app.services.tareas import Fallo, _administrador, _es_pe

	_administrador(o)
	w = next((x for x in instalados() if x.letra == o.datos["letra"]), None)
	if w is None or w.bloqueada or marca(w.letra) != o.datos["marca"]:
		raise Fallo("Ese Windows ya no está en la misma letra. No se ha tocado nada: vuelve a elegirlo.")
	elegidas = [t for t in TAREAS if t.id in o.datos["elegidas"]]
	o.pasos = len(elegidas)
	if _es_pe():                                                # su disco es memoria: DISM no cabe ahí
		with contextlib.suppress(OSError):
			o.trabajo.rmdir()
		o.trabajo = Path(w.letra + "\\") / o.trabajo.name
	for t in elegidas:
		o.paso(t.nombre)
		mantenimiento.hacer_una(o, t, lambda t=t: HACER[t.id](o, w))


def desbloquear(o) -> None:
	"""datos: letra, clave (la de recuperación, 48 cifras). No se guarda ni se apunta en ningún sitio."""
	from app.services.tareas import Fallo, _administrador

	_administrador(o)
	o.pasos = 1
	o.paso(f"Abriendo la unidad {o.datos['letra']}")
	try:
		r = subprocess.run(["manage-bde.exe", "-unlock", o.datos["letra"], "-RecoveryPassword", o.datos["clave"]], capture_output=True, creationflags=SIN_VENTANA, timeout=120)
	except subprocess.TimeoutExpired:
		raise Fallo("Windows no contesta al abrir la unidad.") from None      # el error original lleva la clave, y acabaría en el registro
	if r.returncode:
		raise Fallo("Esa clave no abre la unidad. Comprueba que es la de este disco: en account.microsoft.com/devices/recoverykey sale con su identificador.")
	o.hecho(f"La unidad {o.datos['letra']} está abierta hasta que apagues")


def normalizar(clave: str) -> str:
	"""La clave de recuperación con sus guiones, o nada si no puede serlo. Cada grupo es múltiplo de 11."""
	n = re.sub(r"\D", "", clave)
	limpia = "-".join(n[i : i + 6] for i in range(0, len(n), 6))
	return limpia if CLAVE.fullmatch(limpia) and all(int(x) % 11 == 0 for x in limpia.split("-")) else ""
