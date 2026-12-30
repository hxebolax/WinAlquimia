"""Lo que se abre solo al entrar en Windows: verlo y apagarlo como lo hace el Administrador de tareas, sin borrar nada.

Hay tres sitios: las claves Run, las carpetas Inicio y las aplicaciones de la Tienda. En los dos primeros Windows apunta en
``StartupApproved`` si está encendido o no: el primer byte es par si lo está e impar si no, y detrás va cuándo se apagó.
"""
from __future__ import annotations

import logging
import os
import re
import struct
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from app.services import vivo
from app.services import registro_windows as rw

log = logging.getLogger(__name__)
CV = r"Microsoft\Windows\CurrentVersion"
APROBADO = CV + r"\Explorer\StartupApproved"
TIENDA = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData"


@dataclass(frozen=True)
class Entrada:
	nombre: str
	orden: str                             # lo que se abre
	de: str                                # para quién
	activa: bool
	colmena: str                           # dónde se apunta si está encendida
	clave: str
	valor: str
	tienda: bool = False

	@property
	def admin(self) -> bool:
		return self.colmena == "SOFTWARE"


def _valores(raiz: int, ruta: str, vista: int = 0) -> list[tuple[str, object]]:
	try:
		with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ | vista) as k:
			return [winreg.EnumValue(k, n)[:2] for n in range(winreg.QueryInfoKey(k)[1])]
	except OSError:
		return []


def _hijas(raiz: int, ruta: str) -> list[str]:
	try:
		with winreg.OpenKey(raiz, ruta) as k:
			return [winreg.EnumKey(k, n) for n in range(winreg.QueryInfoKey(k)[0])]
	except OSError:
		return []


def _encendida(raiz: int, ruta: str, valor: str) -> bool:
	v = vivo._leer(raiz, ruta, valor)
	return not v or not isinstance(v[0], str) or len(v[0]) < 2 or int(v[0][:2], 16) % 2 == 0


def listar(carpetas: tuple[str, str] | None = None) -> list[Entrada]:
	"""Sin permisos de administrador. ``carpetas``: la de inicio de esta cuenta y la de todas."""
	r: list[Entrada] = []
	hklm, hkcu = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
	for raiz, colmena, ruta, donde, vista, de in (
		(hkcu, "USUARIO", rf"Software\{CV}\Run", "Run", 0, "Esta cuenta"), (hklm, "SOFTWARE", rf"SOFTWARE\{CV}\Run", "Run", winreg.KEY_WOW64_64KEY, "Todas las cuentas"),
		(hklm, "SOFTWARE", rf"SOFTWARE\{CV}\Run", "Run32", winreg.KEY_WOW64_32KEY, "Todas las cuentas"),
	):
		for nombre, orden in _valores(raiz, ruta, vista):
			if nombre and isinstance(orden, str) and orden.strip():
				clave = ("Software\\" if colmena == "USUARIO" else "") + rf"{APROBADO}\{donde}"
				r.append(Entrada(nombre, os.path.expandvars(orden), de, _encendida(raiz, clave if colmena == "USUARIO" else "SOFTWARE\\" + clave, nombre), colmena, clave, nombre))
	propia, comun = carpetas or tuple(str(Path(os.environ.get(x, "")) / r"Microsoft\Windows\Start Menu\Programs\Startup") for x in ("APPDATA", "ProgramData"))
	for carpeta, raiz, colmena, de in ((propia, hkcu, "USUARIO", "Esta cuenta"), (comun, hklm, "SOFTWARE", "Todas las cuentas")):
		for p in sorted(Path(carpeta).glob("*")) if Path(carpeta).is_dir() else []:
			if p.name.lower() != "desktop.ini":
				clave = ("Software\\" if colmena == "USUARIO" else "") + rf"{APROBADO}\StartupFolder"
				r.append(Entrada(p.stem, str(p), de, _encendida(raiz, clave if colmena == "USUARIO" else "SOFTWARE\\" + clave, p.name), colmena, clave, p.name))
	for paquete in _hijas(hkcu, TIENDA):
		for tarea in _hijas(hkcu, rf"{TIENDA}\{paquete}"):
			estado = vivo._leer(hkcu, rf"{TIENDA}\{paquete}\{tarea}", "State")
			if estado and estado[0] in (0, 1, 2):                    # 3 y 4 los decide una directiva
				nombre = re.sub(r"^[^.]+\.", "", paquete.partition("_")[0])
				r.append(Entrada(nombre, f"Aplicación de la Tienda, {tarea}", "Esta cuenta", estado[0] == 2, "USUARIO", rf"{TIENDA}\{paquete}\{tarea}", "State", True))
	return sorted(r, key=lambda e: e.nombre.lower())


def cambio(e: dict, activar: bool) -> dict:
	"""Lo que hay que escribir para encenderla o apagarla, con la forma de los cambios del catálogo."""
	base = {"colmena": e["colmena"], "clave": e["clave"], "valor": e["valor"]}
	if e.get("tienda"):
		return base | {"tipo": "REG_DWORD", "dato": 2 if activar else 1}
	cuando = 0 if activar else int((time.time() + 11644473600) * 10_000_000)
	return base | {"tipo": "REG_BINARY", "dato": struct.pack("<IQ", 2 if activar else 3, cuando).hex()}


def aplicar(o) -> None:
	"""datos: sid, cambios ([{nombre, colmena, clave, valor, tienda, activar}]). Queda apuntado en un diario, como lo demás que se cambia."""
	abrir = vivo.abrir_vivo(o.datos.get("sid", ""))
	diario = vivo.Diario(o.datos.get("sid", ""), "Lo que arranca con Windows")
	o.pasos = 1
	o.paso("Cambiando lo que arranca con Windows")
	for e in o.datos["cambios"]:
		try:
			_uno(e, abrir, diario)
			o.hecho(f"{e['nombre']}: {'arrancará' if e['activar'] else 'ya no arrancará'} con Windows")
		except OSError as error:
			o.fallo(e["nombre"], error)


def _uno(e: dict, abrir, diario: vivo.Diario) -> None:
	raiz, base = abrir(e["colmena"])
	c = cambio(e, e["activar"])
	antes = vivo._leer(raiz, rw._une(base, c["clave"]), c["valor"])
	rw.escribir(c, abrir)
	diario.apuntar(c["colmena"], c["clave"], c["valor"], antes)
