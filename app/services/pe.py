"""Construir un Windows PE con escritorio: el Explorador, programas, red, sonido y lector de pantalla.

La base es el entorno de recuperación (``winre.wim``) que viene dentro de cualquier Windows 11, porque ya trae red inalámbrica,
sonido y el Narrador. A eso se le añaden los archivos del Explorador, sacados del Windows completo de la misma ISO, y su registro.
Todo se hace sobre copias y con wimlib y offreg: ni se monta nada ni hacen falta permisos de administrador.
"""
from __future__ import annotations

import fnmatch
import json
import logging
import re
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from app.core import paths
from app.services import dependencias, wim
from app.services.colmena import Colmena

log = logging.getLogger(__name__)

NT, CV = "Microsoft\\Windows NT\\CurrentVersion", "Microsoft\\Windows\\CurrentVersion"
CONTROL = "ControlSet001\\Control"
SERVICIOS = "ControlSet001\\Services"
CONFIG = "Windows\\System32\\config"
# Carpetas de usuario que Este equipo enseña y que en un PE no llevan a ningún sitio
CARPETAS_USUARIO = ("{31C0DD25-9439-4F12-BF41-7FF4EDA38722}", "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "{f42ee2d3-909f-4907-8871-4c22fc0bf756}", "{7d83ee9b-2244-4e70-b1f5-5393042af1e4}",
					"{a0c69a99-21c8-4671-8703-7934162fcf1d}", "{0ddd015d-b06c-45d5-8c4c-f59713854639}", "{35286a68-3c57-41a1-bbb1-0eae73d76c95}")


@dataclass
class Opciones:
	"""Lo que se quiere dentro."""

	instalacion: Path                       # install.wim o install.esd
	indice: int
	trabajo: Path                           # carpeta vacía para lo intermedio
	destino: Path                           # el boot.wim que se crea
	memoria: int = 1024                     # megas de disco en memoria donde el PE puede escribir
	carpetas: list[tuple[Path, str]] = field(default_factory=list)   # (carpeta o archivo de aquí, ruta dentro del PE)
	inicio: list[str] = field(default_factory=list)                  # órdenes que se ejecutan al arrancar, antes del escritorio
	extras: tuple[str, ...] = ()            # más archivos de System32, con las bibliotecas que pidan


def catalogo() -> dict:
	return json.loads((paths.ruta_base() / "data" / "catalogo" / "pe.json").read_text(encoding="utf-8"))


def elegir(bloque: dict, rutas: Iterable[str]) -> set[str]:
	"""Qué archivos del Windows completo pide un bloque, con sus textos traducidos (.mui) y sus recursos (.mun)."""
	sueltos, comodines = set(), []
	for x in [r"windows\system32" + "\\" + n for n in bloque["system32"].split()] + ["windows\\" + n for n in bloque["archivos"]]:
		x = "\\" + x.lower()
		comodines.append(re.compile(fnmatch.translate(x)).match) if "*" in x else sueltos.add(x)
	todas = {r.lower(): r for r in rutas if "\\winsxs\\" not in r.lower()}
	r = {b for a, b in todas.items() if a in sueltos or (a.startswith(("\\windows\\system32\\", "\\windows\\fonts", "\\windows\\resources", "\\windows\\systemresources", "\\windows\\cursors", "\\windows\\web", "\\windows\\branding"))
		 and any(c(a) for c in comodines))}
	return r | textos(r, todas)


def textos(elegidos: Iterable[str], todas: dict[str, str]) -> set[str]:
	idiomas = {m[1] for a in todas if (m := re.fullmatch(r"\\windows\\system32\\([a-z]{2,3}(?:-[a-z]+)+)\\shell32\.dll\.mui", a))} | {"en-us"}
	r = set()
	for x in elegidos:
		carpeta, _, nombre = x.lower().rpartition("\\")
		for c in [f"{carpeta}\\{i}\\{nombre}.mui" for i in idiomas] + [f"\\windows\\systemresources\\{nombre}.mun"]:
			if c in todas:
				r.add(todas[c])
	return r


class Constructor:
	def __init__(self, op: Opciones, avance: Callable[[float, str], None] = lambda _f, _t: None, cancelar: Callable[[], bool] = lambda: False):
		self.op, self.avance, self.cancelar = op, avance, cancelar
		self.datos = catalogo()["escritorio"]
		self.nuevo, self.reg, self.base = op.trabajo / "nuevo", op.trabajo / "registro", op.trabajo / "Winre.wim"

	def crear(self) -> Path:
		self.op.trabajo.mkdir(parents=True, exist_ok=True)
		self.avance(0.02, "Sacando el sistema de recuperación")
		if not self.base.exists():
			wim.extraer(self.op.instalacion, self.op.indice, self.op.trabajo / "re", ["Windows/System32/Recovery/Winre.wim"], cancelar=self.cancelar)
			(self.op.trabajo / "re/Windows/System32/Recovery/Winre.wim").replace(self.base)
		self.avance(0.15, "Eligiendo los archivos del escritorio")
		self.rutas = {r.lower(): r for r in wim.listar(self.op.instalacion, self.op.indice)}
		self.tiene = {r.lower() for r in wim.listar(self.base, 1)}
		# El PE trae muchas bibliotecas de la primera versión de Windows y el Explorador es del último parche: mezcladas no se entienden. Se
		# ponen al día las de las ventanas, y con sus catálogos de firmas, porque los procesos protegidos rechazan lo que no conocen
		renovar = set(self.datos["renovar"].split())
		self.tiene = {r for r in self.tiene if r.rpartition("\\")[2].removesuffix(".mui").removesuffix(".mun") not in renovar or r not in self.rutas}
		self.archivos()
		self.avance(0.45, "Preparando el registro")
		self.registro()
		self.guiones()
		self.avance(0.55, "Escribiendo la imagen")
		self.imagen()
		self.avance(1.0, "Imagen terminada")
		return self.op.destino

	# ---- archivos ----

	def _traer(self, rutas: Iterable[str]) -> list[Path]:
		"""Saca del Windows completo lo que el PE no tenga. Devuelve lo sacado."""
		faltan = [r for r in rutas if r.lower() not in self.tiene]
		if faltan:
			wim.extraer(self.op.instalacion, self.op.indice, self.nuevo, faltan, cancelar=self.cancelar)
			self.tiene |= {r.lower() for r in faltan}
		return [p for r in faltan if (p := self.nuevo / r.lstrip("\\")).is_file()]

	def archivos(self) -> None:
		self._traer(r for a, r in self.rutas.items() if a.startswith("\\windows\\system32\\catroot\\") and a.endswith(".cat"))
		pedido = {**self.datos, "system32": self.datos["system32"] + " " + " ".join(self.op.extras)}
		tanda = self._traer(elegir(pedido, self.rutas.values()))
		aux = self.op.trabajo / "aux"
		siguen = set(self.datos["con_tardias"].split())
		wim.extraer(self.base, 1, aux, ["Windows/System32/apisetschema.dll", *(f"Windows/System32/{n}" for n in siguen)])
		virtuales = dependencias.mapa_virtual(aux / "Windows/System32/apisetschema.dll")
		s32, total = "\\windows\\system32\\", len(tanda)
		tanda += [p for p in (aux / "Windows/System32").iterdir() if p.name.lower() in siguen]   # las que ya traía el PE también piden cosas que él no usa
		while tanda:                                                  # cada DLL añadida puede pedir otras
			piden: set[str] = set()
			for a in tanda:
				if a.suffix.lower() in dependencias.EJECUTABLES:
					fijas, tardias, _ = dependencias.importa(a)
					piden |= dependencias.reales(fijas | tardias if a.name.lower() in siguen else fijas, virtuales)
			nuevas = {self.rutas[s32 + n] for n in piden if s32 + n in self.rutas and n not in dependencias.NO_COPIAR}
			tanda = self._traer(nuevas | textos(nuevas, self.rutas))
			total += len(tanda)
		log.info("Archivos añadidos al PE: %s", total)

	# ---- registro ----

	def registro(self) -> None:
		inst, pe = self.reg / "windows", self.reg / "pe"
		nombres = [f"{CONFIG}\\{n}" for n in ("SOFTWARE", "SYSTEM", "DEFAULT", "DRIVERS")]
		wim.extraer(self.op.instalacion, self.op.indice, inst, nombres)
		wim.extraer(self.base, 1, pe, nombres)
		salida = self.nuevo / CONFIG
		salida.mkdir(parents=True, exist_ok=True)
		with Colmena(inst / CONFIG / "SOFTWARE") as s, Colmena(pe / CONFIG / "SOFTWARE") as de_pe:
			self._software(s, de_pe)
			s.guardar(salida / "SOFTWARE")
		with Colmena(pe / CONFIG / "SYSTEM") as s, Colmena(inst / CONFIG / "SYSTEM") as de_win:
			self._system(s, de_win)
			s.guardar(salida / "SYSTEM")
		with Colmena(pe / CONFIG / "DEFAULT") as d, Colmena(inst / CONFIG / "DEFAULT") as de_win:
			self._usuario(d, de_win)
			d.guardar(salida / "DEFAULT")

	def _software(self, s: Colmena, de_pe: Colmena) -> None:
		# WinSxS es el del PE: si el registro apuntara a las versiones del Windows completo, no arrancaría ni un botón
		ganadores = f"{CV}\\SideBySide\\Winners"
		s.borrar(ganadores)
		s.copiar_de(de_pe, ganadores)
		s.copiar_de(de_pe, f"{NT}\\WinPE")
		s.poner(f"{NT}\\WinPE", "InstRoot", "X:\\")
		s.poner(f"{NT}\\WinPE\\UGC", "Microsoft-Windows-TCPIP", ["netiougc.exe -online"])
		s.poner(NT, "SystemRoot", "X:\\Windows")
		for v, d in (("Shell", "cmd.exe"), ("EnableSIHostIntegration", 0), ("EnableFirstLogonAnimation", 0), ("AutoRestartShell", 1)):
			s.poner(f"{NT}\\Winlogon", v, d)
		s.poner(f"{NT}\\ProfileList\\S-1-5-18", "ProfileImagePath", "X:\\Users\\Default")
		# En el PE todo lo hace la cuenta del sistema: no hay «usuario interactivo» con el que lanzar esos servidores
		for x in s.hijas("Classes\\AppID"):
			if s.texto(f"Classes\\AppID\\{x}", "RunAs").lower() == "interactive user":
				s.quitar(f"Classes\\AppID\\{x}", "RunAs")
		for clave, valor, dato in (
			(f"{CV}\\ImmersiveShell", "UseWin32BatteryFlyout", 1), (f"{CV}\\ImmersiveShell", "UseWin32TrayClockExperience", 1),
			(f"{CV}\\Policies\\System", "HideFastUserSwitching", 1), (f"{CV}\\Policies\\System", "DisableLockWorkstation", 1), (f"{CV}\\Policies\\System", "EnableLUA", 0),
			(f"{CV}\\Policies\\Explorer", "NoInternetOpenWith", 1), (f"{CV}\\Explorer", "HubMode", 1), (f"{NT}\\MTCUVC", "EnableMtcUvc", 0),
			("Policies\\Microsoft\\Windows\\Explorer", "DisableNotificationCenter", 1), ("Microsoft\\Windows\\DWM", "OneCoreNoBootDWM", 0),
		):
			s.poner(clave, valor, dato)
		for g in CARPETAS_USUARIO:
			s.poner(f"{CV}\\Explorer\\FolderDescriptions\\{g}\\PropertyBag", "ThisPCPolicy", "Hide")
		for g in ("{031e4825-7b94-4dc3-b131-e946b44c8dd5}", "{f874310e-b6b7-47dc-bc84-b9e6b38f5903}", "{e88865ea-0e1c-4e20-9aa6-edcd0212c87c}"):   # bibliotecas, Inicio, Galería
			s.borrar(f"{CV}\\Explorer\\Desktop\\NameSpace\\{g}")
		for c in (f"{CV}\\Run", f"{CV}\\RunOnce", "Microsoft\\Active Setup\\Installed Components", "Microsoft\\Windows Defender", "Policies\\Microsoft\\Windows Defender"):
			s.borrar(c)
		s.crear(f"{CV}\\Run")

	def _system(self, s: Colmena, w: Colmena) -> None:
		for n in self.datos["servicios"]:
			if not s.copiar_de(w, f"{SERVICIOS}\\{n}"):
				log.info("Este Windows no tiene el servicio %s", n)
		for n in self.datos["arranque"]:
			s.crear(f"Setup\\AllowStart\\{n}")
		s.poner(f"{SERVICIOS}\\FBWF", "WinPECacheThreshold", self.op.memoria)
		s.poner(f"{CONTROL}\\Session Manager\\Environment", "AppData", "%SystemDrive%\\Users\\Default\\AppData\\Roaming", 2)
		s.poner(f"{CONTROL}\\Power", "HibernateEnabled", 0)
		s.poner(f"{CONTROL}\\Session Manager\\Power", "HiberbootEnabled", 0)
		s.poner(f"{SERVICIOS}\\BFE", "ImagePath", "%systemroot%\\system32\\svchost.exe -k LocalServiceNoNetworkFirewall -p", 2)

	def _usuario(self, d: Colmena, w: Colmena) -> None:
		d.copiar_de(w, "Control Panel")
		avanzadas = f"Software\\{CV}\\Explorer\\Advanced"
		for clave, valor, dato in (
			(avanzadas, "HideFileExt", 0), (avanzadas, "LaunchTo", 1), (avanzadas, "StartMenuInit", 13), (avanzadas, "TaskbarMn", 0), (avanzadas, "TaskbarDa", 0), (avanzadas, "TaskbarAl", 0),
			(avanzadas, "ShowTaskViewButton", 0), (avanzadas, "ShowCopilotButton", 0), (avanzadas, "Start_SearchFiles", 0), (f"Software\\{CV}\\Search", "SearchboxTaskbarMode", 0),
			(f"Software\\{CV}\\Explorer\\Serialize", "Startupdelayinmsec", 0), (f"Software\\{CV}\\Explorer\\Serialize", "WaitForIdleState", 0),
			(f"Software\\{CV}\\Policies\\Explorer", "NoRecycleFiles", 1), ("Control Panel\\Desktop", "Wallpaper", "X:\\Windows\\Web\\Wallpaper\\Windows\\img0.jpg"),
			(f"Software\\{CV}\\Explorer\\HideDesktopIcons\\NewStartPanel", "{20D04FE0-3AEA-1069-A2D8-08002B30309D}", 0),
		):
			d.poner(clave, valor, dato)
		temas = f"Software\\{CV}\\Themes"
		for valor, dato in (("InstallTheme", "%SystemRoot%\\resources\\themes\\aero.theme"), ("InstallVisualStyle", "%ResourceDir%\\themes\\Aero\\Aero.msstyles"), ("CurrentTheme", "%SystemRoot%\\resources\\themes\\aero.theme")):
			d.poner(temas, valor, dato, 2)
		for valor, dato in (("InstallVisualStyleColor", "NormalColor"), ("InstallVisualStyleSize", "NormalSize"), ("SetupVersion", "10")):
			d.poner(temas, valor, dato)

	# ---- arranque ----

	def guiones(self) -> None:
		"""Sin winpeshl.ini, Windows PE abre ``startnet.cmd``: ahí va todo lo que hay que hacer al arrancar."""
		s32 = self.nuevo / "Windows" / "System32"
		lineas = [
			"@echo off", "wpeinit", r'if exist X:\Controladores for /r X:\Controladores %%f in (*.inf) do drvload "%%f" >nul 2>&1',
			"net start Audiosrv >nul 2>&1", "start ctfmon.exe", *self.op.inicio, r"if exist X:\WinAlquimia\wifi.xml net start wlansvc >nul 2>&1",
			r"if exist X:\WinAlquimia\wifi.xml netsh wlan add profile filename=X:\WinAlquimia\wifi.xml >nul 2>&1", r"if exist X:\WinAlquimia\propio.cmd call X:\WinAlquimia\propio.cmd",
			":escritorio", r"start /wait X:\WinAlquimia\WinAlquimia.exe --escritorio", "ping -n 3 127.0.0.1 >nul", "goto escritorio",
		]
		(s32 / "winalquimia.cmd").write_text("\r\n".join(lineas) + "\r\n", encoding="cp850", newline="")
		# conhost sin ventana: una consola abierta estorbaría en Alt+Tab y se llevaría el foco
		(s32 / "winpeshl.ini").write_text("[LaunchApps]\r\n%SYSTEMROOT%\\System32\\conhost.exe, --headless cmd.exe /c %SYSTEMROOT%\\System32\\winalquimia.cmd\r\n", encoding="ascii", newline="")
		for c in (*(f"Users\\Default\\{x}" for x in ("Desktop", "Documents", "Downloads", "Favorites", "Links", "Music", "Pictures", "Videos")), "Users\\Default\\AppData\\Roaming\\Microsoft\\Windows\\SendTo", "Users\\Default\\AppData\\Local\\Microsoft\\Windows\\INetCache", "ProgramData\\Microsoft\\Windows\\AppRepository"):
			(self.nuevo / c).mkdir(parents=True, exist_ok=True)

	def imagen(self) -> None:
		destino = self.op.destino
		destino.parent.mkdir(parents=True, exist_ok=True)
		destino.unlink(missing_ok=True)
		shutil.copyfile(self.base, destino)
		ordenes = ['delete --force "\\sources\\recovery\\RecEnv.exe"', f'add "{self.nuevo}" "\\"']
		ordenes += [f'add "{a}" "{b}"' for a, b in self.op.carpetas]
		wim.actualizar(destino, 1, ordenes, cancelar=self.cancelar, avance=lambda f: self.avance(0.55 + f * 0.4, "Escribiendo la imagen"))
		wim.ejecutar("info", destino, 1, "--boot", "--image-property", "FLAGS=9", "Windows PE WinAlquimia", "Windows PE con escritorio")
