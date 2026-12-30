"""Llevar el NVDA de la persona, con su voz y su configuración, a sitios donde no se puede instalar: el instalador de Windows y Windows PE.

Se parte de una copia instalada o portátil. En esos entornos hay tres cosas distintas de un Windows normal: no arrancan programas de
32 bits (NVDA lanza uno auxiliar, que se cambia por otro que no hace nada), faltan unas cuantas bibliotecas (se sacan del Windows de
la ISO) y no hay permiso «uiAccess», así que se usa ``nvda_noUIAccess.exe``.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import winreg
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from app.services import mudo, wim

log = logging.getLogger(__name__)

# Lo que NVDA carga y ni el instalador ni el entorno de recuperación traen
BIBLIOTECAS = ("bluetoothapis.dll", "bthprops.cpl", "container.dll", "d3d11.dll", "d3d9.dll", "directxdatabasehelper.dll", "display.dll", "dxcore.dll", "dxgi.dll", "ieframe.dll",
			   "magnification.dll", "mdmregistration.dll", "mscandui.dll", "mshtml.dll", "pdh.dll", "pid.dll", "policymanager.dll", "query.dll", "sas.dll", "taskbar.dll", "twinapi.dll",
			   "url.dll", "winusb.dll")
SOBRA = {"systemConfig", "userConfig", "documentation", "uninstall.exe", "l10nUtil.exe"}
COPIAR_DE_CONFIG = ("nvda.ini", "gestures.ini", "addonsState.json", "speechDicts", "profiles", "symbols")
# Secciones y claves que solo valen en el equipo de origen o que no conviene llevar a otro
SECCIONES_FUERA = ("remote", "screenCurtain", "update", "vision.screenCurtain")
CLAVES_FUERA = ("outputDevice", "WASAPIOutputDevice")


@dataclass(frozen=True)
class Complemento:
	carpeta: str
	nombre: str
	version: str
	bytes: int
	activo: bool
	voces: bool


def instalado() -> Path | None:
	"""La carpeta del NVDA instalado en este equipo."""
	for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
		try:
			with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\NVDA", 0, winreg.KEY_READ | vista) as k:
				donde = Path(os.path.expandvars(str(winreg.QueryValueEx(k, "UninstallString")[0])).strip('" ')).parent
				if es_copia(donde):
					return donde
		except OSError:
			continue
	for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
		if base and es_copia(Path(base) / "NVDA"):
			return Path(base) / "NVDA"
	return None


def es_copia(carpeta: Path) -> bool:
	return (Path(carpeta) / "nvda.exe").is_file() and (Path(carpeta) / "nvda_noUIAccess.exe").is_file()


def configuracion_de(programa: Path) -> Path:
	"""Una copia portátil lleva su configuración dentro; la instalada la tiene en la cuenta de cada persona."""
	dentro = Path(programa) / "userConfig"
	return dentro if dentro.is_dir() else Path(os.environ.get("APPDATA", "")) / "nvda"


def _bytes(carpeta: Path) -> int:
	return sum(p.stat().st_size for p in carpeta.rglob("*") if p.is_file())


def complementos(config: Path) -> list[Complemento]:
	r = []
	try:
		apagados = (Path(config) / "addonsState.json").read_text(encoding="utf-8")
		m = re.search(r'"disabledAddons"\s*:\s*\[([^\]]*)\]', apagados)
		apagados = set(re.findall(r'"([^"]+)"', m[1])) if m else set()
	except OSError:
		apagados = set()
	carpeta = Path(config) / "addons"
	for c in sorted(carpeta.iterdir(), key=lambda p: p.name.lower()) if carpeta.is_dir() else []:
		try:
			datos = (c / "manifest.ini").read_text(encoding="utf-8", errors="replace")
		except OSError:
			continue
		def dato(clave, defecto="", datos=datos):
			m = re.search(rf"(?m)^\s*{clave}\s*=\s*(.+?)\s*$", datos)
			return m[1].strip("\"'") if m else defecto
		nombre = dato("name", c.name)
		try:
			traducido = re.search(r"(?m)^\s*summary\s*=\s*(.+?)\s*$", (c / "locale" / "es" / "manifest.ini").read_text(encoding="utf-8", errors="replace"))
		except OSError:
			traducido = None
		titulo = (traducido[1].strip("\"'") if traducido else dato("summary", nombre)) or nombre
		r.append(Complemento(c.name, titulo, dato("version"), _bytes(c), nombre not in apagados and c.name not in apagados, (c / "synthDrivers").is_dir()))
	return r


def recomendados(config: Path) -> list[str]:
	"""Los activos, menos los enormes que no dan la voz que se usa: ocupan mucho y casi nunca hacen falta el primer día."""
	try:
		voz = sintetizador((Path(config) / "nvda.ini").read_text(encoding="utf-8-sig", errors="replace"))
	except OSError:
		voz = ""
	return [c.carpeta for c in complementos(config) if c.activo and (c.bytes < 60 * 10 ** 6 or (voz and any((Path(config) / "addons" / c.carpeta / "synthDrivers").glob(f"{voz}*"))))]


def sintetizador(ini: str) -> str:
	m = re.search(r"(?ms)^\[speech\]\s*$(.*?)(?=^\[\w|\Z)", ini)
	m = m and re.search(r"(?m)^\s*synth\s*=\s*(\S+)", m[1])
	return m[1].strip("\"'") if m else ""


def sanear(ini: str, silencioso: bool = True) -> str:
	"""La configuración sin lo que es de este equipo: conexiones remotas con sus claves, tarjeta de sonido y pantalla apagada."""
	salida, saltando = [], False
	for linea in ini.splitlines():
		if m := re.match(r"\s*(\[+)([^\]]+)\]", linea):
			if len(m[1]) == 1:
				saltando = m[2].strip() in SECCIONES_FUERA and (silencioso or m[2].strip() != "update")
			elif not saltando and m[2].strip() == "screenCurtain":
				continue
		if saltando or re.match(rf"\s*({'|'.join(CLAVES_FUERA)})\s*=", linea):
			continue
		salida.append(linea)
	texto = "\n".join(salida).rstrip() + "\n"
	if silencioso:                                   # ni cartel de bienvenida ni búsqueda de actualizaciones donde no hay red
		texto = re.sub(r"(?m)^(\s*(?:showWelcomeDialogAtStartup|autoCheck|startupNotification)\s*=\s*).*$", r"\1False", texto)
		texto += "[update]\n\tautoCheck = False\n\tstartupNotification = False\n\tallowUsageStats = False\n\taskedAllowUsageStats = True\n"
		# sin sesión de Windows completa NVDA apunta errores cada pocos segundos: que no suenen
		texto = re.sub(r"(?m)^(\s*playErrorSound\s*=\s*).*$", r"\g<1>0", texto)
		if "playErrorSound" not in texto:
			texto = re.sub(r"(?m)^\[featureFlag\]\s*$", "[featureFlag]\n\tplayErrorSound = 0", texto) if re.search(r"(?m)^\[featureFlag\]", texto) else texto + "[featureFlag]\n\tplayErrorSound = 0\n"
		if not re.search(r"(?m)^\s*showWelcomeDialogAtStartup", texto):
			texto = re.sub(r"(?m)^\[general\]\s*$", "[general]\n\tshowWelcomeDialogAtStartup = False", texto) if re.search(r"(?m)^\[general\]", texto) else texto + "[general]\n\tshowWelcomeDialogAtStartup = False\n"
	return texto


def copiar_configuracion(config: Path, destino: Path, elegidos: Iterable[str], solo_voces: bool = False) -> list[str]:
	"""Copia la configuración ya saneada y los complementos elegidos. Devuelve los que van.

	Con ``solo_voces`` van nada más los que dan la voz que se usa: en el instalador cada complemento de más es un riesgo.
	"""
	config, destino = Path(config), Path(destino)
	destino.mkdir(parents=True, exist_ok=True)
	for nombre in COPIAR_DE_CONFIG:
		o = config / nombre
		if o.is_dir():
			shutil.copytree(o, destino / nombre, dirs_exist_ok=True)
		elif o.is_file():
			shutil.copyfile(o, destino / nombre)
	ini = (config / "nvda.ini").read_text(encoding="utf-8-sig", errors="replace") if (config / "nvda.ini").is_file() else ""
	(destino / "nvda.ini").write_text(sanear(ini), encoding="utf-8", newline="\n")
	for perfil in (destino / "profiles").glob("*.ini"):
		perfil.write_text(sanear(perfil.read_text(encoding="utf-8-sig", errors="replace"), silencioso=False), encoding="utf-8", newline="\n")
	voz, van = sintetizador(ini), []
	for c in elegidos:
		o = config / "addons" / c
		if not o.is_dir() or (solo_voces and not any((o / "synthDrivers").glob(f"{voz}*"))):
			continue
		shutil.copytree(o, destino / "addons" / c, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.log"))
		van.append(c)
	# Datos sueltos de una voz (diccionarios, preferencias) que algunos complementos guardan fuera de su carpeta
	if voz and (config / voz).is_dir():
		shutil.copytree(config / voz, destino / voz, dirs_exist_ok=True)
	return van


def copiar_programa(programa: Path, destino: Path, para_pe: bool) -> None:
	programa, destino = Path(programa), Path(destino)

	def fuera(carpeta, nombres):
		return [n for n in nombres if n in SOBRA or n == "__pycache__"] if Path(carpeta) == programa else ["__pycache__"] if "__pycache__" in nombres else []
	shutil.copytree(programa, destino, ignore=fuera, dirs_exist_ok=True)
	if para_pe:
		shutil.copyfile(destino / "nvda_noUIAccess.exe", destino / "nvda.exe")
		for x in destino.glob("lib/*/x86/nvdaHelperRemoteLoader.exe"):
			x.write_bytes(mudo.ejecutable())


def bibliotecas(instalacion: Path, indice: int, destino: Path) -> None:
	"""Las DLL que faltan en esos entornos, del mismo Windows que se va a usar."""
	aux = Path(destino) / "_"
	wim.extraer(instalacion, indice, aux, [f"Windows/System32/{n}" for n in BIBLIOTECAS])
	for p in (aux / "Windows/System32").iterdir():
		p.replace(Path(destino) / p.name)
	shutil.rmtree(aux)


def ordenes_pe(carpeta: str) -> list[str]:
	"""Líneas de .cmd que arrancan NVDA. ``carpeta`` es donde están NVDA, conf y sys."""
	return [
		f'copy /y "{carpeta}\\sys\\*.*" X:\\Windows\\System32 >nul 2>&1', "md X:\\NVDA_conf >nul 2>&1", f'xcopy /e /y /q "{carpeta}\\conf" X:\\NVDA_conf >nul',
		f'start "" "{carpeta}\\NVDA\\nvda.exe" -c X:\\NVDA_conf -f X:\\nvda.log',
	]
