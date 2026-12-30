"""Lo que Windows vuelve a poner por su cuenta después de una actualización grande.

Cada vez que se aplica una receta a este Windows se apunta cuál era y en qué compilación estaba. Con eso se puede comparar,
solo leyendo y sin permisos de administrador, lo que se quitó con lo que hay ahora.
"""
from __future__ import annotations

import json
import logging
import os
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from app.core import paths
from app.services import catalogo, tareas_programadas, vivo
from app.services import registro_windows as rw
from app.services.receta import Receta

log = logging.getLogger(__name__)
PIEZAS = ("aplicaciones", "especiales", "caracteristicas", "servicios", "ajustes", "tareas")
TIPOS = {"aplicaciones": "Aplicación", "especiales": "Aplicación", "caracteristicas": "Característica", "servicios": "Servicio", "ajustes": "Ajuste", "tareas": "Tarea programada"}


@dataclass(frozen=True)
class Devuelto:
	seccion: str
	id: str
	nombre: str
	ahora: str

	@property
	def tipo(self) -> str:
		return TIPOS[self.seccion]


def _ruta() -> Path:
	return paths.ruta_configuracion() / "aplicada.json"


def compilacion() -> str:
	"""La versión grande de Windows. No cambia con las actualizaciones de cada mes."""
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
			return str(winreg.QueryValueEx(k, "CurrentBuild")[0])
	except OSError:
		return ""


def _leer() -> dict:
	try:
		datos = json.loads(_ruta().read_text(encoding="utf-8"))
		return datos if isinstance(datos, dict) and isinstance(datos.get("partes"), list) else {}
	except FileNotFoundError:
		return {}
	except (OSError, ValueError):
		log.exception("No se puede leer lo aplicado a este Windows")
		return {}


def _guardar(datos: dict) -> None:
	temporal = _ruta().with_suffix(".tmp")
	temporal.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
	os.replace(temporal, _ruta())


def apuntar(receta: Receta, sid: str, diario: str) -> None:
	datos = _leer()
	partes = [p for p in datos.get("partes", []) if p.get("diario") != diario]
	partes.append({"diario": diario, "fecha": time.strftime("%d/%m/%Y"), "elegido": {s: list(getattr(receta, s)) for s in PIEZAS}})
	_guardar({"sid": sid, "compilacion": compilacion(), "nombre": receta.nombre, "partes": partes})


def olvidar(diario: str) -> None:
	"""Al deshacer unos cambios ya no hay que vigilarlos."""
	if datos := _leer():
		datos["partes"] = [p for p in datos["partes"] if p.get("diario") != diario]
		if datos["partes"]:
			_guardar(datos)
		else:
			_ruta().unlink(missing_ok=True)


def aplicada() -> tuple[Receta, str] | None:
	"""Todo lo que se ha quitado de este Windows, junto, y la cuenta en la que se hizo."""
	datos = _leer()
	if not datos.get("partes"):
		return None
	r = Receta.de_dict({s: list(dict.fromkeys(x for p in datos["partes"] for x in p.get("elegido", {}).get(s, []) if isinstance(x, str))) for s in PIEZAS})
	r.nombre = str(datos.get("nombre") or r.nombre)
	return r, str(datos.get("sid", ""))


def ha_cambiado() -> bool:
	"""¿Ha habido una actualización grande desde que se aplicó la receta o desde la última vez que se miró?"""
	datos = _leer()
	return bool(datos.get("partes")) and bool(compilacion()) and datos.get("compilacion") != compilacion()


def visto() -> None:
	if datos := _leer():
		_guardar(datos | {"compilacion": compilacion()})


# ── Comparar ─────────────────────────────────────────────────────────────────
def _valor(raiz: int, ruta: str, valor: str) -> tuple[bool, object]:
	"""(se ha podido mirar, lo que hay). Lo que no se deja leer no se da por cambiado."""
	try:
		with winreg.OpenKey(raiz, ruta) as k:
			dato = winreg.QueryValueEx(k, valor)[0]
			return True, dato.hex() if isinstance(dato, bytes) else dato
	except FileNotFoundError:
		return True, None
	except OSError:
		return False, None


def _hay_clave(raiz: int, ruta: str) -> bool:
	try:
		winreg.CloseKey(winreg.OpenKey(raiz, ruta))
		return True
	except OSError:
		return False


def _aplicaciones() -> set[str]:
	return {x.strip().lower() for x in vivo.powershell("Get-AppxPackage|%{$_.Name}").splitlines() if x.strip()}


def _caracteristicas() -> dict[str, bool]:
	texto = vivo.powershell("Get-CimInstance Win32_OptionalFeature|%{$_.Name+'='+$_.InstallState}")
	return {n.lower(): e.strip() == "1" for n, _i, e in (x.partition("=") for x in texto.splitlines()) if n}


def _iguales(a: object, b: object) -> bool:
	return a.lower() == b.lower() if isinstance(a, str) and isinstance(b, str) else a == b


def comparar(r: Receta, sid: str, abrir=None) -> list[Devuelto]:
	"""Lo elegido en la receta que en este Windows ya no está como se dejó."""
	abrir = abrir or vivo.abrir_vivo(sid)
	lista: list[Devuelto] = []
	if r.aplicaciones:
		hay = _aplicaciones()
		for id_, nombre, patrones in [(e.id, e.nombre, e.patrones) for e in r.elegidos("aplicaciones")] + [("=" + x, x, (x,)) for x in r.crudos("aplicaciones")]:
			if any(catalogo.encaja(x, patrones) for x in hay):
				lista.append(Devuelto("aplicaciones", id_, nombre, "Instalada otra vez"))
	if "onedrive" in r.especiales and (Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "OneDrive" / "OneDrive.exe").is_file():
		lista.append(Devuelto("especiales", "onedrive", "OneDrive", "Instalado otra vez"))
	for a in r.elegidos("ajustes"):
		mal = False
		for c in a.datos.get("registro", []):
			if c["valor"] == "Start" and c["clave"].rpartition("\\")[2] in r.servicios:
				continue                                       # el mismo servicio está desactivado aparte, y eso va después: se mira abajo
			raiz, base = abrir(c["colmena"])
			se_ve, ahora = _valor(raiz, rw._une(base, c["clave"]), c["valor"])
			mal = mal or (se_ve and not _iguales(ahora, c["dato"]))
		for b in a.datos.get("borrar_claves", []):
			raiz, base = abrir(b["colmena"])
			mal = mal or _hay_clave(raiz, rw._une(base, b["clave"]))
		if mal:
			lista.append(Devuelto("ajustes", a.id, a.nombre, "Cambiado"))
	for s in r.elegidos("servicios"):
		raiz, base = abrir("SYSTEM")
		se_ve, ahora = _valor(raiz, rw._une(base, rf"Services\{s.id}"), "Start")
		if se_ve and ahora is not None and ahora != s.datos["valor"]:
			lista.append(Devuelto("servicios", s.id, s.nombre, {2: "Arranca solo", 3: "Arranca cuando hace falta", 4: "Desactivado"}.get(ahora, "Cambiado")))
	if r.tareas:
		estado = {k.lower(): v for k, v in tareas_programadas.listar().items()}
		for id_, nombre, rutas in [(e.id, e.nombre, e.patrones) for e in r.elegidos("tareas")] + [("=" + x, x, (x,)) for x in r.crudos("tareas")]:
			if any(estado.get(x.lower()) for x in rutas):
				lista.append(Devuelto("tareas", id_, nombre, "Activada"))
	if r.caracteristicas:
		hay_c = _caracteristicas()
		for e in r.elegidos("caracteristicas"):
			quiero, ahora = e.datos["accion"] == "activar", hay_c.get(e.id.lower())
			if ahora is not None and ahora != quiero:
				lista.append(Devuelto("caracteristicas", e.id, e.nombre, "Activada" if ahora else "Desactivada"))
	return lista


def receta_de(elegidos: list[Devuelto], nombre: str) -> Receta:
	"""Una receta que solo lleva eso, para volver a aplicarla."""
	r = Receta(nombre=nombre)
	for d in elegidos:
		getattr(r, d.seccion).append(d.id)
	return r


assert set(PIEZAS) <= set(catalogo.SECCIONES)
