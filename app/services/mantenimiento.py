"""Reparar y limpiar el Windows que está en marcha, con las órdenes del propio Windows.

Cada tarea va por su cuenta: si una falla se apunta y se sigue con la siguiente. No hay «limpiadores» del registro ni aceleradores: no
arreglan nada y son lo que más estropean otros programas.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import socket
import struct
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from app.services import devueltos, imagen, iso, permisos, vivo
from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)
UN_DIA = 86400
VIEJO = 7 * UN_DIA                      # lo mismo que espera el Liberador de espacio de Windows


@dataclass(frozen=True)
class Tarea:
	id: str
	nombre: str
	tipo: str
	que: str
	ojo: str = ""
	de_siempre: bool = False               # sirve en cualquier equipo y no hace perder nada

	@property
	def explicacion(self) -> str:
		return self.que + (f"\n\nCuidado: {self.ojo}" if self.ojo else "")


# Se hacen en este orden: el disco antes que los archivos, y el almacén antes que la comprobación que copia de él
TAREAS = (
	Tarea("disco", "Comprobar el disco de Windows", "Reparar", "Busca errores en la unidad de Windows sin dejar de usarla. Si encuentra alguno, Windows lo repara la próxima vez que enciendas.", de_siempre=True),
	Tarea("componentes", "Reparar el almacén de componentes", "Reparar", "De ahí saca Windows sus archivos cuando se estropean y cuando se actualiza. Se compara con el original y se cambia lo dañado. Es lo primero que hay que hacer si las actualizaciones fallan. Tarda unos minutos, y necesita Internet si hay algo que cambiar.", de_siempre=True),
	Tarea("archivos", "Reparar los archivos de Windows", "Reparar", "Mira uno por uno los archivos protegidos de Windows y cambia los que estén dañados. Tarda entre cinco y veinte minutos.", de_siempre=True),
	Tarea("servicios", "Devolver los servicios imprescindibles", "Reparar", "Algunos programas para «acelerar» Windows apagan servicios que hacen falta para actualizarse, instalar programas, tener red o tener sonido. Los vuelve a poner como vienen de fábrica. Los que apagaste con WinAlquimia no se tocan, y se puede deshacer en Este Windows."),
	Tarea("actualizaciones", "Reiniciar Windows Update", "Reparar", "Para cuando las actualizaciones se quedan atascadas o dan siempre el mismo error. Tira lo que tenía descargado y a medias, y empieza de cero.", "se borra la lista del historial de actualizaciones. Las actualizaciones siguen puestas."),
	Tarea("red", "Reiniciar la configuración de red", "Reparar", "Para cuando no hay Internet y el router funciona. Deja las piezas de red de Windows como recién instaladas. Hay que reiniciar el equipo.", "si pusiste a mano una dirección IP o unas DNS, tendrás que ponerlas otra vez. Alguna VPN puede necesitar que la instales de nuevo."),
	Tarea("sonido", "Reiniciar el sonido", "Reparar", "Para cuando Windows se queda sin sonido sin motivo. Apaga y enciende los servicios de sonido.", "el lector de pantalla se queda callado unos segundos."),
	Tarea("impresion", "Vaciar la cola de impresión", "Reparar", "Para cuando un documento se queda atascado y no deja imprimir. Quita todos los que estén esperando."),
	Tarea("busqueda", "Rehacer el índice de búsqueda", "Reparar", "Para cuando el menú Inicio o el Explorador no encuentran cosas que sí están. Windows vuelve a hacer el índice por detrás, y hasta que acabe encontrará menos."),
	Tarea("hora", "Poner en hora el reloj", "Reparar", "Pregunta la hora a los servidores de Microsoft. Con el reloj mal, muchas webs no se abren. Necesita Internet."),
	Tarea("wmi", "Comprobar la base de datos de administración", "Reparar", "Es la que contesta cuando un programa pregunta qué equipo tienes. Si está dañada, la recompone sin perder nada."),
	Tarea("recuperacion", "Activar el entorno de recuperación", "Reparar", "Es el que sale al encender cuando Windows no arranca, y el que permite restablecer el equipo. A veces una actualización lo deja desactivado."),
	Tarea("temporales", "Archivos temporales", "Limpiar", "Lo que los programas dejan olvidado en las carpetas de temporales. Lo de la última semana se respeta, por si algo lo está usando.", de_siempre=True),
	Tarea("descargado", "Actualizaciones ya descargadas", "Limpiar", "Los archivos con los que Windows se actualizó. Ya no hacen falta. Si queda alguna sin instalar, la descargará otra vez.", de_siempre=True),
	Tarea("entrega", "Copias para otros equipos", "Limpiar", "Trozos de actualizaciones que Windows guarda para repartirlos entre los equipos de tu red.", de_siempre=True),
	Tarea("errores", "Informes de errores y volcados de memoria", "Limpiar", "Lo que Windows guarda cuando un programa o el propio Windows se cierran de golpe. Pueden ocupar varios gigas.", "si estás investigando un pantallazo azul, déjalos: son los que dicen la causa."),
	Tarea("almacen", "Versiones viejas de los archivos de Windows", "Limpiar", "Windows guarda la versión anterior de cada archivo que actualiza. Quita las que ya están sustituidas. Tarda varios minutos.", "las actualizaciones que ya tienes no se podrán desinstalar."),
	Tarea("anterior", "El Windows anterior", "Limpiar", "La carpeta Windows.old y las que deja el instalador al cambiar de versión. Suelen ocupar más de 20 GB.", "ya no podrás volver a la versión de Windows que tenías antes, ni recuperar archivos de esa carpeta."),
	Tarea("papelera", "La papelera de reciclaje", "Limpiar", "Vacía tu papelera en todas las unidades. Las de otras cuentas no se tocan.", "lo que haya dentro no se puede recuperar."),
)

# Cómo arrancan de fábrica en Windows 11 25H2: 2, solo; 3, cuando hace falta. WlanSvc es 3 si no hay tarjeta wifi
IMPRESCINDIBLES = {
	"wuauserv": 3, "BITS": 2, "UsoSvc": 2, "DoSvc": 2, "TrustedInstaller": 3, "msiserver": 3, "CryptSvc": 2,                    # actualizarse e instalar
	"AppXSvc": 2, "ClipSVC": 3, "InstallService": 3, "LicenseManager": 3, "AppReadiness": 3, "StateRepository": 2, "TokenBroker": 3,  # aplicaciones de la Tienda
	"Dhcp": 2, "Dnscache": 2, "nsi": 2, "NlaSvc": 3, "netprofm": 3, "WlanSvc": 2, "BFE": 2, "mpssvc": 2,                           # red y cortafuegos
	"Audiosrv": 2, "AudioEndpointBuilder": 2,                                                                                   # sonido
	"Winmgmt": 2, "EventLog": 2, "Schedule": 2, "ProfSvc": 2, "Appinfo": 3, "gpsvc": 2, "Themes": 2, "VSS": 3, "swprv": 3, "W32Time": 3,
}


def buscar(id_: str) -> Tarea:
	return next(t for t in TAREAS if t.id == id_)


# ── Lo que ocupa cada cosa ───────────────────────────────────────────────────
def _windows() -> Path:
	return Path(os.environ["SystemRoot"])


def _unidades() -> list[Path]:
	from app.services import discos
	return [Path(f"{x}:\\") for x in discos._letras() if discos.k32.GetDriveTypeW(x + ":\\") in (2, 3)]


def carpetas(id_: str, temporal: str, sid: str) -> list[Path]:
	"""Lo que borra cada limpieza. ``temporal`` y ``sid`` son los de quien abrió la aplicación, que puede no ser quien da los permisos."""
	w, sistema = _windows(), Path(os.environ["SystemDrive"] + "\\")
	datos = Path(os.environ.get("ProgramData", str(sistema / "ProgramData")))
	r = {
		"temporales": [w / "Temp"] + ([Path(temporal)] if temporal and Path(temporal).name.lower() in ("temp", "tmp") else []),
		"descargado": [w / "SoftwareDistribution" / "Download"],
		"entrega": [w / "ServiceProfiles" / "NetworkService" / "AppData" / "Local" / "Microsoft" / "Windows" / "DeliveryOptimization" / "Cache"],
		"errores": [datos / "Microsoft" / "Windows" / "WER" / x for x in ("ReportArchive", "ReportQueue")] + [w / "Minidump", w / "LiveKernelReports", w / "MEMORY.DMP"],
		"anterior": [sistema / x for x in ("Windows.old", "$Windows.~BT", "$Windows.~WS", "$WINDOWS.~Q")],
		"papelera": [u / "$Recycle.Bin" / sid for u in _unidades()] if re.fullmatch(r"S-1-[\d-]+", sid or "") else [],
	}.get(id_, [])
	return [p for p in r if os.path.lexists(p)]


def _reciente(s: os.stat_result) -> bool:
	return max(s.st_mtime, s.st_birthtime) > time.time() - VIEJO


def pesar(ruta: Path, solo_viejo: bool = False) -> tuple[int, bool]:
	"""Los bytes, sin entrar en los enlaces, y si se ha podido mirar todo."""
	if not ruta.is_dir():
		return (ruta.stat().st_size, True) if ruta.is_file() else (0, True)
	total, entero, pendientes = 0, True, [str(ruta)]
	while pendientes:
		try:
			with os.scandir(pendientes.pop()) as dentro:
				for x in dentro:
					if x.is_symlink() or x.is_junction():
						continue
					if x.is_dir(follow_symlinks=False):
						pendientes.append(x.path)
					elif not solo_viejo or not _reciente(x.stat(follow_symlinks=False)):
						total += x.stat(follow_symlinks=False).st_size
		except OSError:
			entero = False
	return total, entero


def tamanos(temporal: str, sid: str, detener=lambda: False) -> dict[str, tuple[int, bool]]:
	"""Sin permisos de administrador: lo que Windows no deja mirar sale como incompleto."""
	r = {}
	for t in TAREAS:
		if t.tipo == "Limpiar" and t.id != "almacen" and not detener():
			partes = [pesar(p, t.id == "temporales") for p in carpetas(t.id, temporal, sid)]
			r[t.id] = sum(b for b, _e in partes), all(e for _b, e in partes)
	return r


def vaciar(carpeta: Path, solo_viejo: bool = False) -> int:
	"""Borra lo de dentro y deja la carpeta. Devuelve cuántas cosas no se han dejado borrar, que suele ser porque están en uso."""
	quedan = 0
	try:
		dentro = list(os.scandir(carpeta))
	except OSError:
		return 1
	for x in dentro:
		try:
			if solo_viejo and not (x.is_symlink() or x.is_junction()):
				if x.is_dir(follow_symlinks=False):
					era_vieja = not _reciente(x.stat(follow_symlinks=False))     # al vaciarla cambia su fecha
					quedan += vaciar(Path(x.path), True)
					if era_vieja:
						os.rmdir(x.path)                       # si no se ha quedado vacía, Windows no deja, y está bien así
					continue
				if _reciente(x.stat(follow_symlinks=False)):
					continue
			permisos.borrar(Path(x.path))
		except OSError as e:
			if getattr(e, "winerror", 0) != 145:              # 145: la carpeta no está vacía
				quedan += 1
				log.info("Se queda %s: %s", x.path, e)
	return quedan


# ── Servicios ────────────────────────────────────────────────────────────────
def corriendo(nombre: str) -> bool:
	r = subprocess.run(["sc.exe", "query", nombre], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	return bool(re.search(rb":\s+4\s+RUNNING", r.stdout))


def _net(orden: str, nombre: str) -> None:
	subprocess.run(["net.exe", orden, nombre, *(["/y"] if orden == "stop" else [])], capture_output=True, creationflags=SIN_VENTANA, timeout=180)


class Parados:
	"""Para unos servicios mientras dura el ``with`` y vuelve a encender los que estaban encendidos, pase lo que pase."""

	def __init__(self, *nombres: str):
		self.nombres, self.antes = nombres, []

	def __enter__(self) -> Parados:
		self.antes = [n for n in self.nombres if corriendo(n)]
		for n in self.antes:
			_net("stop", n)
		return self

	def __exit__(self, *_e) -> None:
		for n in reversed(self.antes):
			if not corriendo(n):
				_net("start", n)


# ── Órdenes largas ───────────────────────────────────────────────────────────
def _texto(salida: bytes) -> str:
	"""Unas herramientas escriben en UTF-16 cuando nadie las ve, y otras con las letras de la consola."""
	return salida.decode("utf-16-le", "replace") if salida.count(0) > len(salida) // 4 else salida.decode("oem", "replace")


def seguir(o, orden: list[str], buenos: tuple[int, ...] = (0,), se_puede_parar: bool = True) -> str:
	"""Ejecuta algo que cuenta su avance con un tanto por ciento. Devuelve lo que ha dicho."""
	p = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=SIN_VENTANA)
	salida = b""
	while c := p.stdout.read1(4096):
		salida += c
		if hay := re.findall(rb"(\d{1,3})(?:[.,]\d+)? ?%", salida[-300:].replace(b"\0", b"")):
			o.avance(int(hay[-1]) / 100)
		if se_puede_parar and o.cancelado():
			p.terminate()
			p.wait(60)
			raise iso.Cancelado
	codigo = p.wait()
	texto = _texto(salida)
	log.info("%s: código %s\n%s", orden[:3], codigo, texto[-1500:])
	if codigo not in buenos:
		lineas = [x.strip() for x in re.split(r"[\r\n]+", texto) if x.strip() and "%" not in x]
		raise OSError(" ".join(lineas[-2:])[-300:] or f"código {codigo}")
	return texto


def leer_cbs(texto: str, desde: str) -> tuple[list[str], list[str]]:
	"""(reparados, sin reparar). Lo que dice SFC en pantalla cambia con el idioma; lo que apunta en CBS.log, no."""
	bien, mal = {}, {}
	for linea in texto.splitlines():
		# El registro de un Windows apagado (/offlogfile) es solo de esta vez y no lleva fechas
		if "[SR]" not in linea or (linea[4:5] == "-" and linea[:19] < desde):
			continue
		que = linea.partition("[SR]")[2].strip()
		nombre = re.search(r"""\[l:[^\]]*\]['"]([^'"]+)['"]""", que) or re.search(r"""\\([^\\/:*?"<>|\s]+)(?:["']?\s+(?:from|by)\b|["']?\s*$)""", que)
		if not nombre:
			continue
		n = nombre[1].rpartition("\\")[2]
		if que.startswith(("Cannot repair member file", "Could not reproject corrupted file")):
			mal[n.lower()] = n
		elif que.startswith(("Repairing", "Repaired file")):
			bien[n.lower()] = n
	return list(bien.values()), [n for k, n in mal.items() if k not in bien]


def sfc(o, *mas: str, registro: Path | None = None) -> None:
	desde = time.strftime("%Y-%m-%d %H:%M:%S")
	error = None
	try:
		seguir(o, [str(_windows() / "System32" / "sfc.exe"), "/scannow", *mas])
	except OSError as e:                                        # también sale así cuando queda algo sin reparar: lo dice el registro
		error = e
	try:
		with open(registro or _windows() / "Logs" / "CBS" / "CBS.log", "rb") as f:
			f.seek(max(0, f.seek(0, 2) - 16 * 1024 * 1024))
			bien, mal = leer_cbs(f.read().decode("utf-8", "replace"), desde)
	except OSError:
		log.exception("No se puede leer el registro de sfc")
		if error:
			raise error from None
		o.informe.append("Archivos de Windows comprobados. No se ha podido leer el detalle")
		return
	if bien:
		o.hecho(f"Archivos de Windows reparados: {len(bien)}, como {', '.join(bien[:5])}")
	if mal:
		o.fallo(f"Archivos de Windows que siguen dañados: {', '.join(mal[:10])}. Repara antes el almacén de componentes y prueba otra vez")
	if not bien and not mal:
		if error:
			raise error
		o.hecho("Los archivos de Windows están bien")


# ── Las tareas ───────────────────────────────────────────────────────────────
def _disco(o) -> None:
	unidad = os.environ["SystemDrive"]
	r = vivo.powershell(f"Repair-Volume -DriveLetter {unidad[0]} -Scan")
	if "NoErrorsFound" in r:
		o.hecho(f"La unidad {unidad} no tiene errores")
		return
	vivo._orden("fsutil.exe", "dirty", "set", unidad)
	o.hecho(f"La unidad {unidad} tiene errores. Windows la reparará la próxima vez que enciendas el equipo. Si es un disco viejo, haz copia de lo importante cuanto antes")


def _componentes(o) -> None:
	t = o.dism("/Online", "/Cleanup-Image", "/RestoreHealth")
	o.hecho("El almacén de componentes tenía daños y está reparado" if "corruption was repaired" in t else "El almacén de componentes está bien")


def _servicios(o) -> None:
	abrir = vivo.abrir_vivo(o.datos.get("sid", ""))
	hecha = devueltos.aplicada()
	propios = {x.lower() for x in hecha[0].servicios} if hecha else set()
	if hecha:
		propios |= {c["clave"].rpartition("\\")[2].lower() for a in hecha[0].elegidos("ajustes") for c in a.datos["registro"] if c["valor"] == "Start"}
	diario = vivo.Diario(o.datos.get("sid", ""), "Servicios imprescindibles")
	vueltos = []
	for nombre, inicio in IMPRESCINDIBLES.items():
		raiz, base = abrir("SYSTEM")
		ahora = vivo._leer(raiz, vivo.rw._une(base, rf"Services\{nombre}"), "Start")
		if ahora and ahora[0] == 4 and nombre.lower() not in propios:
			vivo._servicio(nombre, inicio, abrir, diario)
			vueltos.append(nombre)
	o.hecho(f"Servicios que estaban apagados y vuelven a funcionar al reiniciar: {', '.join(vueltos)}" if vueltos else "No había ningún servicio imprescindible apagado")


def _cambiar_por_nueva(carpeta: Path) -> None:
	"""La aparta y la borra. Windows crea otra al necesitarla; si algo la tiene en uso, se queda como estaba."""
	if not carpeta.exists():
		return
	vieja = carpeta.with_name(carpeta.name + ".WinAlquimia")
	if vieja.exists():
		permisos.borrar(vieja)
	for intento in range(5):
		try:
			carpeta.rename(vieja)
			break
		except OSError:
			if intento == 4:
				raise
			time.sleep(2)
	try:
		permisos.borrar(vieja)
	except OSError:
		log.warning("Queda por borrar %s", vieja)


def _actualizaciones(o) -> None:
	w = _windows()
	with Parados("UsoSvc", "wuauserv", "BITS", "DoSvc", "CryptSvc", "msiserver"):
		_cambiar_por_nueva(w / "SoftwareDistribution")
		_cambiar_por_nueva(w / "System32" / "catroot2")
	o.hecho("Windows Update empieza de cero. La próxima búsqueda de actualizaciones tardará más de lo normal")


def _red(o) -> None:
	vivo._orden("netsh.exe", "winsock", "reset")
	# Suele acabar con «Acceso denegado» en una clave que Windows protege, aunque haya hecho todo lo demás
	r = subprocess.run(["netsh.exe", "int", "ip", "reset"], capture_output=True, creationflags=SIN_VENTANA, timeout=120)
	log.info("netsh int ip reset: %s %s", r.returncode, r.stdout.decode("oem", "replace"))
	vivo._orden("ipconfig.exe", "/flushdns")
	o.hecho("Configuración de red reiniciada. Reinicia el equipo para que haga efecto")


def _sonido(o) -> None:
	with Parados("Audiosrv", "AudioEndpointBuilder"):
		pass
	for n in ("AudioEndpointBuilder", "Audiosrv"):
		if not corriendo(n):
			_net("start", n)
	if not corriendo("Audiosrv"):
		raise OSError("El servicio de sonido no arranca. Prueba con «Devolver los servicios imprescindibles»")
	o.hecho("Sonido reiniciado")


def _impresion(o) -> None:
	with Parados("Spooler"):
		vaciar(_windows() / "System32" / "spool" / "PRINTERS")
	o.hecho("Cola de impresión vacía")


def _busqueda(o) -> None:
	import winreg
	como = vivo._leer(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\WSearch", "Start")
	if como is None or como[0] == 4:
		raise OSError("el servicio de búsqueda está desactivado")
	with Parados("WSearch"):
		# Con este valor a cero, el propio servicio tira el índice y lo hace de nuevo al arrancar
		vivo._orden("reg.exe", "add", r"HKLM\SOFTWARE\Microsoft\Windows Search", "/v", "SetupCompletedSuccessfully", "/t", "REG_DWORD", "/d", "0", "/f")
	_net("start", "WSearch")
	o.hecho("Windows está rehaciendo el índice de búsqueda")


def desfase(servidor: str = "time.windows.com") -> float:
	"""Los segundos que hay que sumar al reloj, preguntando por SNTP."""
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
		s.settimeout(5)
		salida = time.time()
		s.sendto(b"\x1b" + bytes(47), (servidor, 123))
		datos = s.recv(512)
		vuelta = time.time()
	if len(datos) < 48:
		raise OSError("respuesta incompleta")
	entero, parte = struct.unpack_from(">II", datos, 40)
	return entero - 2208988800 + parte / 2 ** 32 - (salida + vuelta) / 2


def _hora(o) -> None:
	# w32tm termina «bien» aunque no haya podido preguntar a nadie: hay que comprobarlo aparte
	try:
		antes = desfase()
	except OSError as e:
		raise OSError("el servidor de hora no contesta. Mira si hay Internet") from e
	if abs(antes) > 2:
		_net("start", "W32Time")
		vivo._orden("w32tm.exe", "/resync", "/force", tiempo=90)
		if abs(desfase()) > 5:
			raise OSError("Windows no ha cambiado la hora. Ponla a mano en Configuración, Hora e idioma")
	o.hecho("El reloj ya estaba en hora" if abs(antes) <= 2 else "Reloj en hora")


def _wmi(o) -> None:
	def pregunta(que: str) -> int:
		return subprocess.run([str(_windows() / "System32" / "wbem" / "WinMgmt.exe"), que], capture_output=True, creationflags=SIN_VENTANA, timeout=600).returncode
	if pregunta("/verifyrepository") == 0:
		o.hecho("La base de datos de administración está bien")
	elif pregunta("/salvagerepository") == 0:
		o.hecho("La base de datos de administración estaba dañada y se ha recompuesto")
	else:
		raise OSError("Windows no ha podido recomponerla")


def _recuperacion(o) -> None:
	vivo._orden("reagentc.exe", "/enable")
	o.hecho("El entorno de recuperación está activado")


def pendiente_de_reiniciar() -> bool:
	import winreg
	return any(devueltos._hay_clave(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\" + x) for x in (r"WindowsUpdate\Auto Update\RebootRequired", r"Component Based Servicing\RebootPending"))


def _limpia(o, id_: str) -> None:
	d, hay = o.datos, carpetas(id_, o.datos.get("temporal", ""), o.datos.get("sid", ""))
	if id_ == "anterior" and pendiente_de_reiniciar():
		raise OSError("hay una actualización esperando a que reinicies, y puede estar ahí. Reinicia y prueba otra vez")
	antes = sum(pesar(p)[0] for p in hay)
	if id_ == "temporales":
		quedan = sum(vaciar(p, True) for p in hay)
	elif id_ == "descargado":
		with Parados("UsoSvc", "wuauserv", "BITS"):
			quedan = sum(vaciar(p) for p in hay)
	elif id_ == "entrega":
		with Parados("DoSvc"):
			quedan = sum(vaciar(p) for p in hay)
	else:
		quedan = 0
		for p in hay:
			o.comprobar_cancelar()
			try:
				if id_ == "papelera" or p.name in ("Minidump", "LiveKernelReports", "ReportArchive", "ReportQueue"):
					quedan += vaciar(p)
				else:
					permisos.borrar(p)
			except OSError as e:
				log.warning("No se pudo borrar %s: %s", p, e)
				quedan += 1
	from app.services.discos import tamano
	libre = max(0, antes - sum(pesar(p)[0] for p in carpetas(id_, d.get("temporal", ""), d.get("sid", ""))))
	texto = f"{buscar(id_).nombre}: {tamano(libre) + ' menos' if libre >= 50_000_000 else 'casi nada que quitar'}"
	o.hecho(texto + (f". Se quedan {quedan} cosas, porque están en uso" if quedan and id_ != "anterior" else ""))
	if quedan and id_ == "anterior":
		raise OSError("Windows no ha dejado borrar una parte. Reinicia el equipo y prueba otra vez")


def _almacen(o) -> None:
	o.dism("/Online", "/Cleanup-Image", "/StartComponentCleanup")
	o.hecho("Versiones viejas de los archivos de Windows, quitadas")


HACER = {"disco": _disco, "componentes": _componentes, "archivos": sfc, "servicios": _servicios, "actualizaciones": _actualizaciones, "red": _red, "sonido": _sonido, "impresion": _impresion,
		 "busqueda": _busqueda, "hora": _hora, "wmi": _wmi, "recuperacion": _recuperacion, "almacen": _almacen}


def hacer_una(o, t: Tarea, f) -> None:
	"""Como ``_intentar``, pero el motivo del fallo va en el informe: aquí es justo lo que se quiere saber."""
	o.comprobar_cancelar()
	try:
		f()
	except (OSError, ValueError, subprocess.SubprocessError, imagen.ImagenNoValida) as e:
		log.exception("%s", t.id)
		motivo = str(e)
		if motivo[1:2].islower():                               # «DISM» se queda como está
			motivo = motivo[0].lower() + motivo[1:]
		o.fallo(f"{t.nombre}: {motivo}")


def ejecutar(o) -> None:
	"""datos: elegidas (identificadores), sid y temporal de quien ha abierto la aplicación."""
	from app.services.discos import tamano

	elegidas = [t for t in TAREAS if t.id in o.datos["elegidas"]]
	o.pasos = len(elegidas)
	unidad = os.environ["SystemDrive"] + "\\"
	antes = shutil.disk_usage(unidad).free
	for t in elegidas:
		o.paso(t.nombre)
		hacer_una(o, t, lambda t=t: HACER[t.id](o) if t.id in HACER else _limpia(o, t.id))
	libre = shutil.disk_usage(unidad).free - antes
	if any(t.tipo == "Limpiar" for t in elegidas) and libre > 50_000_000:
		o.informe.append(f"En la unidad de Windows hay {tamano(libre)} libres más que antes")


# ── Pausar las actualizaciones ───────────────────────────────────────────────
AJUSTES_WU = r"Microsoft\WindowsUpdate\UX\Settings"
PAUSA = ("PauseUpdatesStartTime", "PauseFeatureUpdatesStartTime", "PauseQualityUpdatesStartTime"), ("PauseUpdatesExpiryTime", "PauseFeatureUpdatesEndTime", "PauseQualityUpdatesEndTime")


def pausadas_hasta() -> str:
	"""La fecha, como la escribe Windows, o nada."""
	import winreg
	v = vivo._leer(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + AJUSTES_WU, PAUSA[1][0])
	return str(v[0]) if v and str(v[0]) > time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) else ""


def pausar(o) -> None:
	"""datos: dias. Con 0 se reanudan. Es lo mismo que hace el botón de Configuración, y se puede reanudar también desde ahí."""
	import winreg

	from app.services import registro_windows as rw
	dias, ahora = int(o.datos["dias"]), time.time()
	o.pasos = 1
	o.paso("Pausando las actualizaciones" if dias else "Reanudando las actualizaciones")
	for nombres, cuando in zip(PAUSA, (ahora, ahora + dias * UN_DIA), strict=True):
		for n in nombres:
			if dias:
				rw._poner(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + AJUSTES_WU, n, winreg.REG_SZ, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(cuando)))
			else:
				rw.quitar_valor(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + AJUSTES_WU, n)
	o.hecho(f"Windows no se actualizará hasta el {time.strftime('%d/%m/%Y', time.localtime(ahora + dias * UN_DIA))}. Los programas y el antivirus siguen actualizándose" if dias else "Windows vuelve a actualizarse como siempre")
