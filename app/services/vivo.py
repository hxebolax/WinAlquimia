"""Aplicar una receta al Windows que está en marcha, apuntando cómo estaba cada cosa para poder volver atrás.

Lo que se toca del usuario se escribe en la cuenta de quien abrió WinAlquimia, aunque los permisos los haya dado otra persona.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
import winreg
from pathlib import Path

from app.core import paths
from app.services import registro_windows as rw
from app.services import tareas_programadas
from app.services.imagen import SIN_VENTANA
from app.services.receta import AL_ENTRAR, nombre_de_programa, orden_winget, sin_admin

log = logging.getLogger(__name__)


def abrir_vivo(sid: str):
	def abrir(colmena: str) -> tuple[int, str]:
		return {"SOFTWARE": (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"), "SYSTEM": (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet"),
				"DEFAULT": (winreg.HKEY_USERS, ".DEFAULT"), "USUARIO": (winreg.HKEY_USERS, sid) if sid else (winreg.HKEY_CURRENT_USER, "")}[colmena]
	return abrir


def mi_sid() -> str:
	"""El identificador de la cuenta que ha abierto el programa, para pasárselo al proceso con permisos."""
	r = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, creationflags=SIN_VENTANA, timeout=30)
	m = re.search(rb"S-1-[\d-]+", r.stdout)
	return m[0].decode() if m else ""


def _leer(raiz: int, ruta: str, valor: str) -> tuple | None:
	try:
		with winreg.OpenKey(raiz, ruta) as k:
			dato, tipo = winreg.QueryValueEx(k, valor)
			return [dato.hex() if isinstance(dato, bytes) else dato, tipo]
	except OSError:
		return None


class Diario:
	"""Cómo estaba todo antes. Se guarda después de cada cambio: si se va la luz, lo hecho se puede deshacer igual."""

	def __init__(self, sid: str, nombre: str, carpeta: Path | None = None):
		self.ruta = (carpeta or paths.subcarpeta("backups")) / f"cambios_{time.strftime('%Y%m%d_%H%M%S')}.json"
		self.datos = {"nombre": nombre, "fecha": time.strftime("%d/%m/%Y %H:%M"), "sid": sid, "registro": [], "claves": [], "tareas": [], "sin_vuelta": []}

	def apuntar(self, colmena: str, clave: str, valor: str, antes) -> None:
		self.datos["registro"].append([colmena, clave, valor, antes])
		self.guardar()

	def guardar_clave(self, abrir, colmena: str, clave: str) -> None:
		"""Copia una clave entera en un archivo antes de borrarla."""
		raiz, base = abrir(colmena)
		copia = self.ruta.with_name(f"{self.ruta.stem}_{len(self.datos['claves'])}.reg")
		try:
			rw._reg("export", ("HKLM\\" if raiz == winreg.HKEY_LOCAL_MACHINE else "HKU\\") + rw._une(base, clave), str(copia), "/y")
		except OSError:
			return                                              # no estaba: no hay nada que devolver
		self.datos["claves"].append(copia.name)
		self.guardar()

	def guardar(self) -> None:
		self.ruta.write_text(json.dumps(self.datos, ensure_ascii=False), encoding="utf-8")


def diarios(carpeta: Path | None = None) -> list[tuple[Path, dict]]:
	r = []
	for p in sorted((carpeta or paths.subcarpeta("backups")).glob("cambios_*.json"), reverse=True):
		try:
			r.append((p, json.loads(p.read_text(encoding="utf-8"))))
		except (OSError, ValueError):
			log.exception("Diario ilegible: %s", p)
	return r


def escribir(cambio: dict, abrir, diario: Diario) -> None:
	raiz, base = abrir(cambio["colmena"])
	antes = _leer(raiz, rw._une(base, cambio["clave"]), cambio["valor"])
	if antes and antes[0] == cambio["dato"]:
		return
	rw.escribir(cambio, abrir)
	diario.apuntar(cambio["colmena"], cambio["clave"], cambio["valor"], antes)


def _servicio(nombre: str, inicio: int, abrir, diario: Diario) -> bool:
	raiz, base = abrir("SYSTEM")
	clave = rf"Services\{nombre}"
	antes = _leer(raiz, rw._une(base, clave), "Start")
	if antes is None:
		return False
	if antes[0] != inicio:
		rw.poner_servicio(nombre, inicio, abrir)
		diario.apuntar("SYSTEM", clave, "Start", antes)
		if inicio == 4:
			subprocess.run(["sc.exe", "stop", nombre], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	return True


def _orden(*partes: str, tiempo: int = 1800) -> str:
	r = subprocess.run(list(partes), capture_output=True, creationflags=SIN_VENTANA, timeout=tiempo)
	texto = r.stdout.decode("utf-8", "replace").strip()
	if r.returncode not in (0, 3010):
		raise OSError((texto or r.stderr.decode("oem", "replace").strip())[-400:] or f"código {r.returncode}")
	return texto


def _consola(orden: str, tiempo: int = 300) -> None:
	"""Una línea tal cual la escribiría una persona: como lista, las comillas de dentro llegarían cambiadas."""
	r = subprocess.run(f'cmd.exe /d /s /c "{orden}"', capture_output=True, creationflags=SIN_VENTANA, timeout=tiempo)
	if r.returncode not in (0, 3010):
		raise OSError((r.stderr or r.stdout).decode("oem", "replace").strip()[-400:] or f"código {r.returncode}")


def powershell(orden: str) -> str:
	return _orden("powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';$ErrorActionPreference='Stop';" + orden)


def punto_de_restauracion(nombre: str) -> None:
	# Windows solo deja uno al día si no se le quita ese límite un momento
	clave = r"HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore"
	powershell(f"$a=(Get-ItemProperty '{clave}' -Name SystemRestorePointCreationFrequency -EA SilentlyContinue).SystemRestorePointCreationFrequency;"
			   f"Set-ItemProperty '{clave}' SystemRestorePointCreationFrequency 0 -Type DWord;"
			   f"try{{Enable-ComputerRestore -Drive ($env:SystemDrive+'\\');Checkpoint-Computer -Description '{nombre.replace(chr(39), '')}' -RestorePointType MODIFY_SETTINGS}}"
			   f"finally{{if($a -eq $null){{Remove-ItemProperty '{clave}' SystemRestorePointCreationFrequency}}else{{Set-ItemProperty '{clave}' SystemRestorePointCreationFrequency $a}}}}")


def _tarea(ruta: str, activas: dict[str, bool], diario: Diario) -> None:
	if not activas.get(ruta.lower()):
		return                                                  # no está o ya estaba desactivada: no hay nada que devolver
	tareas_programadas.cambiar(ruta, False)
	diario.datos["tareas"].append(ruta)
	diario.guardar()


def aplicar(o) -> Path:
	"""datos: sid, restauracion (bool). Lo elegido sale de la receta. Devuelve el diario con el que se deshace."""
	r, d = o.receta, o.datos
	abrir = abrir_vivo(d.get("sid", ""))
	diario = Diario(d.get("sid", ""), r.nombre)
	o.pasos = 5 + bool(d.get("restauracion"))
	if d.get("restauracion"):
		o.paso("Creando un punto de restauración")
		o._intentar("Punto de restauración de Windows", lambda: punto_de_restauracion(f"WinAlquimia: {r.nombre}"))
	o.paso("Cambiando ajustes")
	for a in (a for a in r.elegidos("ajustes") if not a.datos.get("solo_iso")):
		def cambia(a=a):
			for c in a.datos["registro"]:
				escribir(c, abrir, diario)
			for b in a.datos["borrar_claves"]:
				diario.guardar_clave(abrir, b["colmena"], b["clave"])
				rw.borrar_clave(b["colmena"], b["clave"], abrir)
			for orden in a.datos.get("primer_inicio", []):
				_consola(orden)
				diario.datos["sin_vuelta"].append(a.nombre)
		o._intentar(f"Ajuste: {a.nombre}", cambia)
	for x in r.registros:
		o._intentar(f"Archivo de registro {Path(x).name}", lambda x=x: (rw._reg("import", str(x)), diario.datos["sin_vuelta"].append(Path(x).name)))
	o.paso("Cambiando servicios y tareas programadas")
	for s in r.elegidos("servicios"):
		def pon(s=s):
			if not _servicio(s.id, s.datos["valor"], abrir, diario):
				o.informe.append(f"{s.nombre}: este Windows no lo tiene")
		o._intentar(f"Servicio: {s.nombre}", pon)
	if r.tareas:
		activas = {k.lower(): v for k, v in tareas_programadas.listar().items()}
		for nombre, rutas in r.rutas_de_tareas():
			o._intentar(f"Tarea: {nombre}", lambda rutas=rutas: [_tarea(x, activas, diario) for x in rutas])
	o.paso("Quitando aplicaciones")
	quitar = [(e.nombre, e.patrones) for e in r.elegidos("aplicaciones")] + [(x, (x,)) for x in r.crudos("aplicaciones")]
	for n, (nombre, patrones) in enumerate(quitar):
		def fuera(patrones=patrones, nombre=nombre):
			for p in patrones:
				powershell(f"Get-AppxPackage -AllUsers -Name '{p}'|Remove-AppxPackage -AllUsers -EA Continue;Get-AppxProvisionedPackage -Online|?{{$_.DisplayName -eq '{p}'}}|Remove-AppxProvisionedPackage -Online -AllUsers|Out-Null")
			diario.datos["sin_vuelta"].append(nombre)
		o._intentar(f"Quitar {nombre}", fuera)
		o.avance((n + 1) / len(quitar))
	if "onedrive" in r.especiales:
		o._intentar("Quitar OneDrive", lambda: (_orden("cmd.exe", "/c", r'if exist %SystemRoot%\System32\OneDriveSetup.exe (%SystemRoot%\System32\OneDriveSetup.exe /uninstall) else %SystemRoot%\SysWOW64\OneDriveSetup.exe /uninstall'), diario.datos["sin_vuelta"].append("OneDrive")))
	if "edge" in r.especiales:
		o.informe.append("Edge: en un Windows en marcha no se quita, porque se vuelve a instalar solo. Sí se puede en una ISO")
	o.paso("Cambiando componentes y características")
	dism = str(Path(os.environ["SystemRoot"]) / "System32" / "Dism.exe")
	if r.componentes:
		hay = re.findall(r"Capability Identity : (\S+)\s+State : Installed", _orden(dism, "/English", "/Online", "/Get-Capabilities"))
		for nombre, patrones in [(e.nombre, e.patrones) for e in r.elegidos("componentes")] + [(x, (x,)) for x in r.crudos("componentes")]:
			for c in (c for c in hay if any(c.lower().startswith(p.lower()) for p in patrones)):
				o._intentar(f"Quitar {nombre}", lambda c=c: _orden(dism, "/English", "/Online", "/Remove-Capability", f"/CapabilityName:{c}", "/NoRestart"))
				diario.datos["sin_vuelta"].append(nombre)
	for e in r.elegidos("caracteristicas"):
		si = e.datos["accion"] == "activar"
		o._intentar(e.nombre, lambda e=e, si=si: _orden(dism, "/English", "/Online", "/Enable-Feature" if si else "/Disable-Feature", f"/FeatureName:{e.id}", *(["/All"] if si else []), "/NoRestart"))
		diario.datos["sin_vuelta"].append(e.nombre)
	o.paso("Instalando idiomas, herramientas y programas")
	for e in r.elegidos("anadir"):
		o._intentar(f"Instalar {e.nombre}", lambda e=e: _consola(e.datos["orden"], 3600))
		diario.datos["sin_vuelta"].append(e.nombre)
	for n, w in enumerate(r.winget):
		if sin_admin(w):
			raiz, base = abrir("USUARIO")
			o._intentar(f"Dejar {nombre_de_programa(w)} para la próxima vez que inicies sesión", lambda w=w, raiz=raiz, base=base: rw._poner(raiz, rw._une(base, AL_ENTRAR), f"WinAlquimia {w}", winreg.REG_SZ, orden_winget(w)))
			continue
		o._intentar(f"Instalar {nombre_de_programa(w)}", lambda w=w: _orden("winget.exe", "install", "--id", w, "-e", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"))
		o.avance((n + 1) / len(r.winget))
	diario.guardar()
	o.informe.append("Reinicia el equipo para que todo haga efecto. Los ajustes, servicios y tareas se pueden devolver a como estaban con Deshacer cambios")
	return diario.ruta


def deshacer(o) -> None:
	"""datos: diario (ruta)."""
	ruta = Path(o.datos["diario"])
	datos = json.loads(ruta.read_text(encoding="utf-8"))
	abrir = abrir_vivo(datos.get("sid", ""))
	o.pasos = 1
	o.paso("Devolviendo ajustes, servicios y tareas a como estaban")
	mal, lista = 0, datos["registro"][::-1]
	for n, (colmena, clave, valor, antes) in enumerate(lista):
		try:
			devolver(abrir, colmena, clave, valor, antes)
		except OSError as e:
			mal += 1
			log.warning("No se pudo devolver %s\\%s: %s", clave, valor, e)
		o.avance((n + 1) / len(lista))
	for tarea in datos.get("tareas", []):
		try:
			tareas_programadas.cambiar(tarea, True)
		except OSError as e:
			mal += 1
			log.warning("No se pudo activar la tarea %s: %s", tarea, e)
	for nombre in datos.get("claves", []):
		try:
			rw._reg("import", str(ruta.with_name(Path(nombre).name)))
		except OSError as e:
			mal += 1
			log.warning("No se pudo devolver la clave %s: %s", nombre, e)
	if mal:
		o.fallo("Un valor que Windows no ha dejado devolver" if mal == 1 else f"{mal} valores que Windows no ha dejado devolver")
	else:
		ruta.rename(ruta.with_suffix(".deshecho"))
	o.hecho(f"{len(lista) + len(datos.get('claves', [])) + len(datos.get('tareas', [])) - mal} cambios devueltos")
	if datos["sin_vuelta"]:
		o.informe.append("Esto no vuelve solo y hay que instalarlo o cambiarlo a mano: " + ", ".join(dict.fromkeys(datos["sin_vuelta"])))


def devolver(abrir, colmena: str, clave: str, valor: str, antes) -> None:
	raiz, base = abrir(colmena)
	ruta = rw._une(base, clave)
	if antes is None:
		rw.quitar_valor(raiz, ruta, valor)
		return
	dato, tipo = antes
	rw._poner(raiz, ruta, valor, tipo, bytes.fromhex(dato) if tipo == winreg.REG_BINARY else dato)
