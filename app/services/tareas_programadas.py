"""Las tareas programadas de Windows: cuáles hay, si están activas, y desactivarlas o volver a activarlas."""
from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import comtypes

from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)


def _servicio():
	import comtypes.client
	comtypes.CoInitialize()
	s = comtypes.client.CreateObject("Schedule.Service", dynamic=True)
	s.Connect()
	return s


def listar() -> dict[str, bool]:
	"""Ruta de cada tarea que se puede ver sin permisos y si está activa."""
	r: dict[str, bool] = {}

	def anda(carpeta) -> None:
		tareas = carpeta.GetTasks(1)                           # 1: también las ocultas
		for n in range(1, tareas.Count + 1):
			r[tareas.Item(n).Path] = bool(tareas.Item(n).Enabled)
		dentro = carpeta.GetFolders(0)
		for n in range(1, dentro.Count + 1):
			anda(dentro.Item(n))
	try:
		anda(_servicio().GetFolder("\\"))
	except (comtypes.COMError, OSError, AttributeError):
		log.exception("No se pueden leer las tareas programadas")
	return r


def cambiar(ruta: str, activar: bool) -> bool:
	"""Devuelve ``False`` si este Windows no tiene esa tarea. Necesita permisos de administrador."""
	r = subprocess.run(["schtasks.exe", "/Query", "/TN", ruta], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	if r.returncode:
		return False
	r = subprocess.run(["schtasks.exe", "/Change", "/TN", ruta, "/Enable" if activar else "/Disable"], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	if r.returncode:
		raise OSError((r.stderr or r.stdout).decode("oem", "replace").strip()[-300:])
	return True


def de_una_imagen(montaje: Path) -> list[str]:
	"""Las de una imagen montada: Windows guarda cada tarea en un archivo con su mismo nombre."""
	raiz = Path(montaje) / "Windows" / "System32" / "Tasks"
	return sorted("\\" + str(p.relative_to(raiz)) for p in raiz.rglob("*") if p.is_file()) if raiz.is_dir() else []
