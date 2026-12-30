"""La licencia de este Windows: cómo está, cambiar la clave por otra tuya y activar con ella o con la del equipo.

Se usan las órdenes propias de Windows, por WMI y no con ``slmgr.vbs``: VBScript se puede haber quitado, y acabará desapareciendo.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.services import vivo
from app.services.receta import CLAVES_GENERICAS

APLICACION = "55c92734-d682-4d71-983e-d6ec3f16059f"           # Windows, dentro del servicio de licencias
FORMA = re.compile(r"[A-Z0-9]{5}(-[A-Z0-9]{5}){4}")
ESTADOS = {0: "Sin licencia", 1: "Activado", 2: "En el periodo de prueba inicial", 3: "En periodo de prueba, porque ha cambiado el equipo", 4: "En periodo de prueba, porque la licencia no se ha podido validar",
		   5: "Sin activar: Windows pide que lo actives", 6: "En periodo de prueba ampliado"}
ERRORES = {"C004F050": "La clave no es válida. Revisa que esté bien escrita.", "C004E016": "La clave no es de esta edición de Windows.", "C004F069": "La clave no es de esta edición de Windows.",
		   "C004C003": "Microsoft ha bloqueado esa clave.", "C004C008": "Esa clave ya se ha usado en todos los equipos que permite.", "C004C020": "Esa clave ya se ha usado en todos los equipos que permite.",
		   "C004F034": "Este equipo no tiene licencia digital para esta edición. Hace falta una clave.", "C004F213": "Este equipo no tiene licencia digital para esta edición. Hace falta una clave.",
		   "C004F074": "La licencia es de una organización y no se ha encontrado su servidor.", "8007232B": "La licencia es de una organización y no se ha encontrado su servidor.",
		   "80072EE7": "No hay conexión a Internet.", "80072EFD": "No se ha podido hablar con los servidores de Microsoft."}


@dataclass(frozen=True)
class Licencia:
	edicion: str = ""
	estado: int = 0
	canal: str = ""
	final: str = ""                          # las cinco últimas de la clave puesta
	minutos: int = 0
	placa: str = ""                          # la clave que grabó el fabricante


def normalizar(clave: str) -> str:
	"""Con guiones y en mayúsculas, se escriba como se escriba. Vacía si no puede ser una clave."""
	letras = re.sub(r"[^A-Za-z0-9]", "", clave).upper()
	limpia = "-".join(letras[i:i + 5] for i in range(0, len(letras), 5))
	return limpia if letras.isascii() and FORMA.fullmatch(limpia) else ""


def leer() -> Licencia:
	t = vivo.powershell(f"$p=Get-CimInstance SoftwareLicensingProduct -Filter \"ApplicationID='{APLICACION}' AND PartialProductKey IS NOT NULL\"|Select-Object -First 1;"
						"$s=Get-CimInstance SoftwareLicensingService;$e=(Get-CimInstance Win32_OperatingSystem).Caption;"
						"@{edicion=$e;estado=[int]$p.LicenseStatus;canal=[string]$p.ProductKeyChannel;final=[string]$p.PartialProductKey;minutos=[int]$p.GracePeriodRemaining;placa=[string]$s.OA3xOriginalProductKey}|ConvertTo-Json -Compress")
	d = json.loads(t)
	return Licencia(**{k: d[k] for k in Licencia.__dataclass_fields__ if d.get(k) is not None})


def explicar(x: Licencia) -> str:
	canal = x.canal.upper()
	generica = any(k.endswith(x.final) for k in CLAVES_GENERICAS.values()) if x.final else False
	digital = "la licencia es digital y Microsoft la tiene unida a este equipo" if x.estado == 1 else "hace falta que el equipo tenga ya una licencia digital, o poner una clave tuya"
	origen = (f"Es la genérica de esta edición, que no activa nada por sí sola: {digital}" if generica else "La puso el fabricante y va unida a este equipo" if canal.startswith("OEM") else "De las que se compran sueltas: normalmente se puede pasar a otro equipo si la quitas de este" if canal.startswith("RETAIL")
			  else "De una organización" if canal.startswith("VOLUME") else "")
	t = [x.edicion.replace("Microsoft ", ""), ESTADOS.get(x.estado, "Estado desconocido")]
	if x.estado != 1 and x.minutos:
		t.append(f"Quedan {max(1, x.minutos // 1440)} días de prueba.")
	if x.final:
		t.append(f"Clave puesta: termina en {x.final}." + (f" {origen}." if origen else ""))
	else:
		t.append("No hay ninguna clave puesta.")
	t.append(f"Clave que trae la placa del equipo: {x.placa}. Es la del Windows con el que se vendió." if x.placa else "La placa del equipo no trae ninguna clave.")
	return "\n".join(t) + "\n"


def explicar_error(texto: str) -> str:
	codigo = next((c for c in ERRORES if c in texto.upper()), "")
	return ERRORES[codigo] + f" (0x{codigo})" if codigo else "Windows no ha podido hacerlo: " + texto.strip()[-300:]


def poner_clave(clave: str) -> None:
	if not (clave := normalizar(clave)):                  # también impide que llegue otra cosa a la orden
		raise ValueError("La clave tiene 25 letras y números.")
	_pedir(f"Get-CimInstance SoftwareLicensingService|Invoke-CimMethod -MethodName InstallProductKey -Arguments @{{ProductKey='{clave}'}}|Out-Null;"
		   "Get-CimInstance SoftwareLicensingService|Invoke-CimMethod -MethodName RefreshLicenseStatus|Out-Null")


def activar() -> None:
	_pedir(f"$p=Get-CimInstance SoftwareLicensingProduct -Filter \"ApplicationID='{APLICACION}' AND PartialProductKey IS NOT NULL\"|Select-Object -First 1;"
		   "if(!$p){throw '0xC004F213'};$p|Invoke-CimMethod -MethodName Activate|Out-Null;Get-CimInstance SoftwareLicensingService|Invoke-CimMethod -MethodName RefreshLicenseStatus|Out-Null")


def _pedir(orden: str) -> None:
	# el error de PowerShell trae la orden entera, con la clave: se queda solo el código
	try:
		vivo.powershell(f"try{{{orden}}}catch{{[Console]::Out.Write('0x{{0:X8}} {{1}}' -f $_.Exception.HResult,$_.Exception.Message);exit 1}}")
	except OSError as e:
		raise OSError(explicar_error(str(e))) from None
