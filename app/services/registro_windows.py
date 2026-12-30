"""Cambios en el registro del Windows que está dentro de la imagen, no en el de este equipo.

Cada archivo de registro de la imagen se cuelga un momento de HKEY_LOCAL_MACHINE con un nombre propio, se cambia y se suelta.
Ninguna función escribe fuera de esos nombres.
"""
from __future__ import annotations

import gc
import logging
import re
import subprocess
import time
import winreg
from collections.abc import Callable
from pathlib import Path

from app.services import permisos
from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)

PREFIJO = "WINALQUIMIA_"
ARCHIVOS = {"SOFTWARE": r"Windows\System32\config\SOFTWARE", "SYSTEM": r"Windows\System32\config\SYSTEM", "DEFAULT": r"Windows\System32\config\DEFAULT",
			"USUARIO": r"Users\Default\NTUSER.DAT"}
TIPOS = {"REG_DWORD": winreg.REG_DWORD, "REG_SZ": winreg.REG_SZ, "REG_EXPAND_SZ": winreg.REG_EXPAND_SZ, "REG_QWORD": winreg.REG_QWORD, "REG_BINARY": winreg.REG_BINARY}
Abrir = Callable[[str], tuple[int, str]]


def _reg(*argumentos: str) -> None:
	r = subprocess.run(["reg.exe", *argumentos], capture_output=True, text=True, errors="replace", creationflags=SIN_VENTANA, timeout=120)
	if r.returncode:
		raise OSError(f"reg {argumentos[0]}: {(r.stderr or r.stdout).strip()}")


def cargar(montaje: Path) -> None:
	for nombre, relativo in ARCHIVOS.items():
		_reg("load", rf"HKLM\{PREFIJO}{nombre}", str(montaje / relativo))


def soltar() -> list[str]:
	"""Suelta lo que siga cargado. Un registro abierto impediría guardar la imagen, así que insiste unos segundos."""
	fallos = []
	for nombre in ARCHIVOS:
		for intento in range(8):
			gc.collect()
			try:
				winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, PREFIJO + nombre))
			except FileNotFoundError:
				break
			except OSError:
				log.debug("Comprobando %s", nombre, exc_info=True)
			try:
				_reg("unload", rf"HKLM\{PREFIJO}{nombre}")
				break
			except (OSError, subprocess.TimeoutExpired):
				if intento == 7:
					log.exception("No se pudo soltar %s", nombre)
					fallos.append(nombre)
				time.sleep(1)
	return fallos


def abrir_cargada(colmena: str) -> tuple[int, str]:
	"""(raíz, ruta) de una colmena cargada. En SYSTEM se trabaja sobre el juego de control que usará el primer arranque."""
	return winreg.HKEY_LOCAL_MACHINE, PREFIJO + colmena + (r"\ControlSet001" if colmena == "SYSTEM" else "")


def _une(base: str, clave: str) -> str:
	return f"{base}\\{clave}" if base else clave


def escribir(cambio: dict, abrir: Abrir = abrir_cargada) -> None:
	raiz, base = abrir(cambio["colmena"])
	dato = bytes.fromhex(cambio["dato"]) if cambio["tipo"] == "REG_BINARY" else cambio["dato"]
	_poner(raiz, _une(base, cambio["clave"]), cambio["valor"], TIPOS[cambio["tipo"]], dato)


def _poner(raiz: int, ruta: str, valor: str, tipo: int, dato: object) -> None:
	"""Escribe un valor. Si la clave es de las que Windows protege, entra con los privilegios de restauración."""
	try:
		with winreg.CreateKeyEx(raiz, ruta, 0, winreg.KEY_SET_VALUE) as k:
			winreg.SetValueEx(k, valor, 0, tipo, dato)
	except PermissionError:
		h = permisos.abrir_clave(raiz, ruta)
		try:
			winreg.SetValueEx(h, valor, 0, tipo, dato)
		finally:
			winreg.CloseKey(h)


def quitar_valor(raiz: int, ruta: str, valor: str) -> None:
	"""Borra un valor, con los privilegios de restauración si la clave está protegida. Si no estaba, no hace nada."""
	try:
		with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_SET_VALUE) as k:
			winreg.DeleteValue(k, valor)
	except FileNotFoundError:
		pass
	except PermissionError:
		h = permisos.abrir_clave(raiz, ruta)
		try:
			winreg.DeleteValue(h, valor)
		except FileNotFoundError:
			pass
		finally:
			winreg.CloseKey(h)


def borrar_clave(colmena: str, clave: str, abrir: Abrir = abrir_cargada) -> bool:
	"""Borra una clave con todo lo de dentro. ``False`` si no estaba."""
	raiz, base = abrir(colmena)
	ruta = _une(base, clave)
	try:
		with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ) as k:
			hijas = [winreg.EnumKey(k, n) for n in range(winreg.QueryInfoKey(k)[0])]
	except FileNotFoundError:
		return False
	for h in hijas:
		borrar_clave(colmena, f"{clave}\\{h}", abrir)
	try:
		winreg.DeleteKeyEx(raiz, ruta)
	except PermissionError:
		permisos.borrar_clave(raiz, ruta)
	return True


def poner_servicio(nombre: str, inicio: int, abrir: Abrir = abrir_cargada) -> bool:
	"""Cambia cómo arranca un servicio. ``False`` si la imagen no lo tiene: nunca crea uno nuevo."""
	raiz, base = abrir("SYSTEM")
	ruta = _une(base, rf"Services\{nombre}")
	try:
		with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ) as k:
			winreg.QueryValueEx(k, "Start")
	except FileNotFoundError:
		return False
	_poner(raiz, ruta, "Start", winreg.REG_DWORD, inicio)
	return True


_RAICES = (
	(r"HKEY_LOCAL_MACHINE\\SOFTWARE", "SOFTWARE", ""), (r"HKLM\\SOFTWARE", "SOFTWARE", ""),
	(r"HKEY_LOCAL_MACHINE\\SYSTEM\\(?:CurrentControlSet|ControlSet001)", "SYSTEM", r"\ControlSet001"), (r"HKLM\\SYSTEM\\(?:CurrentControlSet|ControlSet001)", "SYSTEM", r"\ControlSet001"),
	(r"HKEY_USERS\\\.DEFAULT", "DEFAULT", ""), (r"HKEY_CURRENT_USER", "USUARIO", ""), (r"HKCU", "USUARIO", ""), (r"HKEY_CLASSES_ROOT", "SOFTWARE", r"\Classes"),
)


def traducir_reg(texto: str) -> tuple[str, list[str]]:
	"""Reescribe un archivo .reg para que caiga en la imagen y no en este equipo. Devuelve el texto y las claves que se saltan."""
	salida, saltadas, dentro = [], [], True
	for linea in texto.splitlines():
		m = re.match(r"^\s*\[(-?)(.+)\]\s*$", linea)
		if not m:
			if dentro:
				salida.append(linea)
			continue
		dentro = False
		for patron, colmena, extra in _RAICES:
			r = re.match(rf"(?i)^{patron}(?=\\|$)", m[2])
			if r:
				salida.append(rf"[{m[1]}HKEY_LOCAL_MACHINE\{PREFIJO}{colmena}{extra}{m[2][r.end():]}]")
				dentro = True
				break
		if not dentro:
			saltadas.append(m[2])
	return "\r\n".join(salida) + "\r\n", saltadas


def leer_reg(ruta: Path) -> str:
	crudo = Path(ruta).read_bytes()
	texto = crudo.decode("utf-16") if crudo[:2] in (b"\xff\xfe", b"\xfe\xff") else crudo.decode("utf-8-sig", errors="replace")
	if not re.match(r"(?i)^\s*(Windows Registry Editor Version 5\.00|REGEDIT4)", texto):
		raise ValueError(f"{Path(ruta).name} no es un archivo de registro de Windows")
	return texto


def importar(ruta: Path, temporal: Path) -> list[str]:
	texto, saltadas = traducir_reg(leer_reg(ruta))
	temporal.write_bytes(b"\xff\xfe" + texto.encode("utf-16-le"))
	try:
		_reg("import", str(temporal))
	finally:
		temporal.unlink(missing_ok=True)
	return saltadas
