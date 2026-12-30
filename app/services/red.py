"""Redes inalámbricas con ``netsh``, que es lo que hay en Windows PE. También sirve para crear el perfil que se mete en una imagen."""
from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from app.services.imagen import SIN_VENTANA


@dataclass(frozen=True)
class Red:
	nombre: str
	abierta: bool
	senal: int
	wpa3: bool = False


def _netsh(*argumentos: str) -> tuple[int, str]:
	r = subprocess.run(["netsh", *argumentos], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	return r.returncode, r.stdout.decode("oem", errors="replace")


def entender(texto: str) -> list[Red]:
	"""La salida de ``netsh wlan show networks mode=bssid``. Está traducida, así que solo se mira lo que no cambia con el idioma."""
	redes: dict[str, Red] = {}
	for trozo in re.split(r"(?m)^SSID \d+ *: ?", texto)[1:]:
		nombre, _, resto = trozo.partition("\n")
		nombre = nombre.strip()
		senal = max((int(x) for x in re.findall(r"(\d+)%", resto)), default=0)
		cifrada = bool(re.search(r"WPA|WEP|CCMP|TKIP|GCMP", resto))
		if nombre and (nombre not in redes or redes[nombre].senal < senal):
			redes[nombre] = Red(nombre, not cifrada, senal, "WPA3" in resto and "WPA2" not in resto)
	return sorted(redes.values(), key=lambda r: -r.senal)


def buscar() -> list[Red]:
	subprocess.run(["net", "start", "wlansvc"], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	return entender(_netsh("wlan", "show", "networks", "mode=bssid")[1])


def perfil(nombre: str, clave: str, wpa3: bool = False) -> str:
	"""El XML con el que Windows recuerda una red."""
	seguridad = ("<authEncryption><authentication>open</authentication><encryption>none</encryption><useOneX>false</useOneX></authEncryption>" if not clave else
				 f"<authEncryption><authentication>{'WPA3SAE' if wpa3 else 'WPA2PSK'}</authentication><encryption>AES</encryption><useOneX>false</useOneX></authEncryption>"
				 f"<sharedKey><keyType>passPhrase</keyType><protected>false</protected><keyMaterial>{escape(clave)}</keyMaterial></sharedKey>")
	return ('<?xml version="1.0"?>\n<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">'
			f"<name>{escape(nombre)}</name><SSIDConfig><SSID><hex>{nombre.encode('utf-8').hex().upper()}</hex><name>{escape(nombre)}</name></SSID></SSIDConfig>"
			f"<connectionType>ESS</connectionType><connectionMode>auto</connectionMode><MSM><security>{seguridad}</security></MSM></WLANProfile>\n")


def conectar(red: Red, clave: str) -> str:
	"""Devuelve "" si la orden sale bien, o lo que diga Windows."""
	with tempfile.TemporaryDirectory() as t:
		x = Path(t) / "red.xml"
		x.write_text(perfil(red.nombre, "" if red.abierta else clave, red.wpa3), encoding="utf-8")
		codigo, texto = _netsh("wlan", "add", "profile", f"filename={x}")
	if codigo:
		return texto.strip()
	codigo, texto = _netsh("wlan", "connect", f"name={red.nombre}", f"ssid={red.nombre}")
	return texto.strip() if codigo else ""


def direcciones() -> str:
	return subprocess.run(["ipconfig"], capture_output=True, creationflags=SIN_VENTANA, timeout=60).stdout.decode("oem", errors="replace").strip()
