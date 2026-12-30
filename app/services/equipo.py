"""Mirar este equipo sin cambiar nada: un informe de cómo está, qué cambios del catálogo tiene ya y una receta que lo repite."""
from __future__ import annotations

import json
import logging
import os
import re
import winreg

from app.services import catalogo, devueltos, programas, respuesta, tareas_programadas, vivo
from app.services import registro_windows as rw
from app.services.receta import Receta

log = logging.getLogger(__name__)


# ── Lo que ya está puesto ────────────────────────────────────────────────────
def _ajuste(a: catalogo.Elemento, abrir) -> bool | None:
	"""``None`` si no se puede saber: hay ajustes que son una orden y no dejan rastro en el registro."""
	cambios, claves = a.datos.get("registro", []), a.datos.get("borrar_claves", [])
	if not cambios and not claves:
		return None
	for c in cambios:
		raiz, base = abrir(c["colmena"])
		se_ve, ahora = devueltos._valor(raiz, rw._une(base, c["clave"]), c["valor"])
		if not se_ve:
			return None
		if not devueltos._iguales(ahora, c["dato"]):
			return False
	for b in claves:
		raiz, base = abrir(b["colmena"])
		if devueltos._hay_clave(raiz, rw._une(base, b["clave"])):
			return False
	return True


def estado(sid: str = "", abrir=None) -> dict[tuple[str, str], tuple[bool, str]]:
	"""(sección, id) → (está ya como lo dejaría WinAlquimia, cómo se dice). Lo que no se puede saber no sale. Sin permisos."""
	abrir, r = abrir or vivo.abrir_vivo(sid), {}
	for a in catalogo.elementos("ajustes"):
		if (si := _ajuste(a, abrir)) is not None:
			r["ajustes", a.id] = si, "Ya está puesto" if si else "Sin poner"
	for s in catalogo.elementos("servicios"):
		raiz, base = abrir("SYSTEM")
		_ve, ahora = devueltos._valor(raiz, rw._une(base, rf"Services\{s.id}"), "Start")
		if ahora is not None:
			r["servicios", s.id] = ahora == s.datos["valor"], {2: "Arranca solo", 3: "Arranca cuando hace falta", 4: "Desactivado"}.get(ahora, "")
	try:
		activas = {k.lower(): v for k, v in tareas_programadas.listar().items()}
		for t in catalogo.elementos("tareas"):
			if hay := [activas[p.lower()] for p in t.patrones if p.lower() in activas]:
				r["tareas", t.id] = not any(hay), "Activada" if any(hay) else "Desactivada"
	except OSError:
		log.exception("Tareas")
	try:
		hay = devueltos._aplicaciones()
		for a in catalogo.elementos("aplicaciones"):
			esta = any(catalogo.encaja(x, a.patrones) for x in hay)
			r["aplicaciones", a.id] = not esta, "Instalada" if esta else "No está"
	except OSError:
		log.exception("Aplicaciones")
	try:
		hay_c = devueltos._caracteristicas()
		for c in catalogo.elementos("caracteristicas"):
			if (ahora := hay_c.get(c.id.lower())) is not None:
				r["caracteristicas", c.id] = ahora == (c.datos["accion"] == "activar"), "Activada" if ahora else "Desactivada"
	except OSError:
		log.exception("Características")
	return r


# ── Una receta con lo que hay aquí ───────────────────────────────────────────
def receta() -> tuple[Receta, list[str]]:
	"""La receta y lo que no se ha podido averiguar."""
	r, faltan = Receta(nombre="Como mi equipo"), []
	for (seccion, id_), (si, _t) in estado().items():
		if si and seccion in ("ajustes", "servicios", "tareas") and not (seccion == "ajustes" and catalogo.incompatibles(id_) & set(r.ajustes)):
			getattr(r, seccion).append(id_)
	try:
		conocidos, otros = programas.instalados()
		r.winget = conocidos + otros
	except programas.SinWinget as e:
		faltan.append(f"Los programas: {e}")
	zona = vivo._leer(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation", "TimeZoneKeyName")
	if zona and str(zona[0]) in dict(respuesta.ZONAS):
		r.instalacion.zona = str(zona[0])
	teclado = vivo._leer(winreg.HKEY_CURRENT_USER, r"Keyboard Layout\Preload", "1")
	if teclado:
		r.instalacion.teclado = next((t for t, _n in respuesta.TECLADOS if t.endswith(str(teclado[0]).lower())), r.instalacion.teclado)
	r.instalacion.equipo = os.environ.get("COMPUTERNAME", "")
	return r, faltan


# ── El informe ───────────────────────────────────────────────────────────────
# Cada pregunta va por separado: en un equipo sin batería, o con un servicio apagado, las demás salen igual
PREGUNTAS = {
	"so": "Get-CimInstance Win32_OperatingSystem|select Caption,BuildNumber,OSArchitecture,TotalVisibleMemorySize,FreePhysicalMemory,@{n='Arranque';e={$_.LastBootUpTime.ToString('dd/MM/yyyy HH:mm')}},@{n='Instalado';e={$_.InstallDate.ToString('dd/MM/yyyy')}}",
	"equipo": "Get-CimInstance Win32_ComputerSystem|select Manufacturer,Model",
	"cpu": "Get-CimInstance Win32_Processor|select Name,NumberOfCores",
	"bios": "Get-CimInstance Win32_BIOS|select SMBIOSBIOSVersion,@{n='Fecha';e={$_.ReleaseDate.ToString('dd/MM/yyyy')}}",
	"discos": "Get-PhysicalDisk|select FriendlyName,@{n='Tipo';e={\"$($_.MediaType)\"}},Size,@{n='Salud';e={\"$($_.HealthStatus)\"}}",
	"unidades": "Get-Volume|?{$_.DriveLetter -and $_.DriveType -eq 'Fixed'}|select DriveLetter,FileSystemLabel,Size,SizeRemaining,@{n='Salud';e={\"$($_.HealthStatus)\"}}",
	"bateria": "Get-CimInstance Win32_Battery|select EstimatedChargeRemaining,@{n='De';e={(Get-CimInstance -Namespace root/wmi BatteryStaticData).DesignedCapacity}},@{n='Ahora';e={(Get-CimInstance -Namespace root/wmi BatteryFullChargedCapacity).FullChargedCapacity}}",
	"fallan": "Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0'|select Name,ConfigManagerErrorCode",
	"cierres": "Get-WinEvent -FilterHashtable @{LogName='System';Id=41,1001;ProviderName='Microsoft-Windows-Kernel-Power','Microsoft-Windows-WER-SystemErrorReporting';StartTime=(Get-Date).AddDays(-30)} -EA SilentlyContinue|select Id,@{n='Cuando';e={$_.TimeCreated.ToString('dd/MM/yyyy HH:mm')}}",
	"antivirus": "Get-CimInstance -Namespace root/SecurityCenter2 AntiVirusProduct|select displayName",
	"parches": "Get-HotFix|?{$_.InstalledOn}|sort InstalledOn -Descending|select -First 1 HotFixID,@{n='Fecha';e={$_.InstalledOn.ToString('dd/MM/yyyy')}}",
}
AVERIAS = {10: "no arranca", 22: "está desactivado", 28: "no tiene controlador", 31: "no funciona bien", 43: "ha fallado", 45: "no está conectado", 52: "su controlador no está firmado"}
SALUD = {"Healthy": "bien", "Warning": "CON AVISOS, haz copia de lo importante", "Unhealthy": "MAL, haz copia de lo importante cuanto antes"}


def preguntar() -> dict[str, list[dict]]:
	orden = "$r=[ordered]@{};" + "".join(f"try{{$r['{k}']=@({p})}}catch{{$r['{k}']=@()}};" for k, p in PREGUNTAS.items()) + "$r|ConvertTo-Json -Depth 4 -Compress"
	datos = json.loads(vivo.powershell(orden))
	return {k: [x for x in datos.get(k) or [] if isinstance(x, dict)] for k in PREGUNTAS}


def _gb(b: object) -> str:
	from app.services.discos import tamano
	return tamano(int(b or 0))


def redactar(d: dict[str, list[dict]], mas: dict) -> str:
	"""Primero lo que hay que mirar y después los datos, cada uno en su línea."""
	ojo, t = [], []
	so = (d["so"] or [{}])[0]
	t += ["Windows", f"{so.get('Caption', 'Windows').removeprefix('Microsoft ').strip()} {mas.get('version', '')}, compilación {so.get('BuildNumber', '')}{mas.get('revision', '')}", f"Instalado el {so.get('Instalado', '')}", f"Encendido desde el {so.get('Arranque', '')}"]
	if d["parches"]:
		t.append(f"Última actualización: {d['parches'][0].get('HotFixID')}, el {d['parches'][0].get('Fecha')}")
	if mas.get("reiniciar"):
		ojo.append("Hay una actualización esperando a que reinicies")
	if mas.get("pausa"):
		ojo.append(f"Las actualizaciones están pausadas hasta el {mas['pausa']}")
	equipo, cpu = (d["equipo"] or [{}])[0], (d["cpu"] or [{}])[0]
	total, libre = int(so.get("TotalVisibleMemorySize") or 0), int(so.get("FreePhysicalMemory") or 0)
	t += ["", "Equipo", " ".join(str(equipo.get(x) or "") for x in ("Manufacturer", "Model")).strip(), f"Procesador: {str(cpu.get('Name', '')).strip()}, {cpu.get('NumberOfCores', '')} núcleos", f"Memoria: {total / 1048576:.0f} GB, {libre * 100 // (total or 1)} % libre"]
	if d["bios"]:
		t.append(f"BIOS: {d['bios'][0].get('SMBIOSBIOSVersion')}, del {d['bios'][0].get('Fecha')}")
	t.append(f"Arranque: {'UEFI' if mas.get('uefi') else 'BIOS antigua'}, arranque seguro {'activado' if mas.get('seguro') else 'desactivado'}")
	for b in d["bateria"]:
		de, ahora = int(b.get("De") or 0), int(b.get("Ahora") or 0)
		queda = min(100, ahora * 100 // de) if de and ahora else 0
		t.append(f"Batería: {b.get('EstimatedChargeRemaining')} % de carga" + (f". Conserva el {queda} % de la capacidad que tenía nueva" if queda else ""))
		if 0 < queda < 60:
			ojo.append("La batería está gastada")
	t += ["", "Discos"]
	for x in d["discos"]:
		tipo = {"SSD": "SSD", "HDD": "disco de platos"}.get(str(x.get("Tipo")), "")
		t.append(f"{x.get('FriendlyName')}, {_gb(x.get('Size'))}{', ' + tipo if tipo else ''}: {SALUD.get(str(x.get('Salud')), 'Windows no dice cómo está')}")
		if x.get("Salud") in ("Warning", "Unhealthy"):
			ojo.append(f"El disco {x.get('FriendlyName')} avisa de que está fallando. Haz copia de lo importante")
	for x in d["unidades"]:
		tam, queda = int(x.get("Size") or 0), int(x.get("SizeRemaining") or 0)
		t.append(f"Unidad {x.get('DriveLetter')} {x.get('FileSystemLabel') or ''}".strip() + f": {_gb(queda)} libres de {_gb(tam)}")
		if tam and queda * 100 // tam < 10:
			ojo.append(f"A la unidad {x.get('DriveLetter')} le queda menos del 10 % libre")
		if x.get("Salud") in ("Warning", "Unhealthy"):
			ojo.append(f"La unidad {x.get('DriveLetter')} tiene errores. Compruébala en Reparar y limpiar")
	t += ["", "Seguridad", "Antivirus: " + (", ".join(dict.fromkeys(str(x.get("displayName")) for x in d["antivirus"])) or "Windows no dice cuál")]
	rotos = [x for x in d["fallan"] if x.get("ConfigManagerErrorCode") not in (22, 45)]
	for x in rotos:
		ojo.append(f"{x.get('Name') or 'Un dispositivo sin nombre'}: {AVERIAS.get(int(x.get('ConfigManagerErrorCode') or 0), 'tiene un problema')}")
	azules, golpes = [x for x in d["cierres"] if x.get("Id") == 1001], [x for x in d["cierres"] if x.get("Id") == 41]
	if azules:
		ojo.append(f"Pantallazos azules en los últimos 30 días: {len(azules)}. El último, el {azules[0].get('Cuando')}")
	if len(golpes) > len(azules):
		ojo.append(f"Se ha apagado de golpe {len(golpes) - len(azules)} veces en los últimos 30 días")
	return "\n".join(["Lo que conviene mirar", *(ojo or ["Nada. Todo está bien"]), "", *t]) + "\n"


def informe() -> str:
	from app.services import mantenimiento, tareas

	cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
	hklm = winreg.HKEY_LOCAL_MACHINE
	version, ubr = vivo._leer(hklm, cv, "DisplayVersion"), vivo._leer(hklm, cv, "UBR")
	seguro = vivo._leer(hklm, r"SYSTEM\CurrentControlSet\Control\SecureBoot\State", "UEFISecureBootEnabled")
	return redactar(preguntar(), {"version": version[0] if version else "", "revision": f".{ubr[0]}" if ubr else "", "reiniciar": mantenimiento.pendiente_de_reiniciar(),
								  "pausa": en_claro(mantenimiento.pausadas_hasta()), "uefi": tareas._es_uefi(), "seguro": bool(seguro and seguro[0])})


def en_claro(fecha: str) -> str:
	"""De 2026-01-31T10:00:00Z a 31/01/2026."""
	m = re.match(r"(\d{4})-(\d\d)-(\d\d)", fecha)
	return f"{m[3]}/{m[2]}/{m[1]}" if m else ""
