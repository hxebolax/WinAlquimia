"""Los trabajos que no son «crear la ISO»: grabar en USB, Windows portátil, Windows PE, imágenes y cambios en este Windows.

Cada función recibe el ``Obrero``, que cuenta el avance, monta, deshace y recoge; lo que se ha elegido viene en ``o.datos``.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

from app.core import paths
from app.services import colmena, controladores, discos, grabar, imagen, iso, nvda, pe, vivo, wim
from app.services.imagen import SIN_VENTANA

log = logging.getLogger(__name__)
GB = 1024 ** 3


class Fallo(Exception):
	"""Un error que impide seguir. El mensaje se enseña tal cual."""


def _administrador(o) -> None:
	import ctypes
	if not ctypes.windll.shell32.IsUserAnAdmin():
		raise Fallo("Para esto hacen falta permisos de administrador.")


def _k(o) -> dict:
	return {"avance": o.avance, "cancelar": o.cancelado}


# ── Grabar en un USB o disco ─────────────────────────────────────────────────
def grabar_disco(o) -> None:
	"""datos: origen, modo («borrar» o «copiar»), disco (firma), carpeta, gpt, resto («», «exfat», «ntfs»), comprobar, firma2023."""
	d = o.datos
	borrar = d["modo"] == "borrar"
	if borrar:
		_administrador(o)
	o.pasos = 2 + borrar + bool(d.get("comprobar")) + bool(d.get("firma2023"))
	with imagen.abierta(Path(d["origen"])) as raiz:
		if not (raiz / "bootmgr").exists() and not (raiz / "efi").exists() and not (raiz / "sources" / "boot.wim").exists():
			raise Fallo("Ahí no hay un disco arrancable de Windows: faltan los archivos de arranque.")
		ocupa = grabar.ocupa(raiz)
		o.paso("Comprobando el espacio")
		if borrar:
			disco = discos.buscar(d["disco"])
			if disco.bytes < ocupa + 300 * discos.MB:
				raise Fallo(f"No cabe: hacen falta {discos.tamano(ocupa)} y el disco tiene {discos.tamano(disco.bytes)}.")
			if ocupa > (discos.FAT32_MAXIMO - 500) * discos.MB:
				raise Fallo("Ese disco de instalación ocupa más de lo que admite una partición de arranque, 32 GB.")
			todo = disco.bytes // discos.MB
			resto = d.get("resto") if todo > ocupa // discos.MB + 3000 else ""
			primera = ocupa * 105 // 100 // discos.MB + 1024 if resto else min(discos.FAT32_MAXIMO, todo - 8)
			if not resto and todo - 8 <= discos.FAT32_MAXIMO:
				primera = 0
			partes = [discos.Particion(primera, "fat32", "WINDOWS", arranque=True)] + ([discos.Particion(0, resto, "DATOS")] if resto else [])
			o.paso(f"Borrando y preparando el disco {disco.numero}, {disco.nombre}")
			destino = discos.preparar(d["disco"], bool(d.get("gpt")), partes, o.trabajo)[0]
		else:
			destino = Path(d["carpeta"])
			if shutil.disk_usage(destino).free < ocupa + 100 * discos.MB:
				raise Fallo(f"No cabe: hacen falta {discos.tamano(ocupa)} libres.")
		grande = grabar.imagen_grande(raiz) if borrar or discos._unidad(str(destino)[0]).formato.upper() == "FAT32" else None
		o.paso("Copiando los archivos")
		huellas = grabar.copiar(raiz, destino, lambda f: o.avance(f * (.35 if grande else 1)), o.cancelado, lambda p: p == grande)
		if grande:
			fuente = grande
			if grande.suffix.lower() == ".esd":                   # los .esd no se pueden trocear: antes hay que volver a comprimirlos
				fuente = o.trabajo / "install.wim"
				wim.exportar(grande, "all", fuente, "rapida", avance=lambda f: o.avance(.35 + f * .35), cancelar=o.cancelado)
			wim.partir(fuente, destino / "sources" / "install.swm", avance=lambda f: o.avance(.7 + f * .3), cancelar=o.cancelado)
			o.hecho("La imagen de Windows va en trozos, porque FAT32 no admite archivos de más de 4 GB")
	if d.get("firma2023"):
		o.paso("Cambiando el arranque por el de la firma de 2023")
		if grabar.poner_firma_2023(destino, o.trabajo):
			o.hecho("Arranque firmado con el certificado de 2023")
			huellas = {p: h for p, h in huellas.items() if p.suffix.lower() not in (".efi", ".ttf", ".bin")}
		else:
			o.fallo("Este Windows no trae el arranque con la firma de 2023")
	if borrar and not d.get("gpt"):
		o._intentar("Arranque en equipos antiguos, sin UEFI", lambda: _bios(o, destino))
	if d.get("comprobar"):
		o.paso("Releyendo lo grabado para comprobarlo")
		malos = grabar.comprobar(huellas, o.avance, o.cancelado)
		if grande:
			wim.ejecutar("verify", destino / "sources" / "install.swm", f"--ref={destino / 'sources' / 'install*.swm'}", **_k(o))
		if malos:
			raise Fallo(f"El disco no guarda bien lo que se escribe: {len(malos)} archivos han salido distintos, como {malos[0]}. Usa otro USB.")
		o.hecho("Comprobado: lo grabado es igual al original")
	o.hecho(f"Listo para arrancar: unidad {str(destino)[:2]}")


def _bios(o, unidad: Path) -> None:
	grabar.arranque_bios(unidad, unidad)


# ── Windows portátil o instalado directamente en un disco ────────────────────
def portatil(o) -> None:
	"""datos: donde («disco» o «vhd»), disco (firma), archivo, gigas, fijo, gpt, portatil (bool), aplicar_receta, cuenta, menu_arranque."""
	d, r = o.datos, o.receta
	_administrador(o)
	if problemas := r.problemas():
		raise Fallo("\n".join(problemas))
	vhd = d["donde"] == "vhd"
	gpt = bool(d.get("gpt"))
	cambia = bool(d.get("aplicar_receta")) and r.toca_imagen
	o.pasos = 5 + (cambia and 4 + bool(r.limpiar))
	partes = [discos.Particion(350, "fat32", "ARRANQUE", arranque=True, efi=True), discos.Particion(0, "ntfs", "Windows")]
	with imagen.abierta(Path(r.origen)) as raiz:
		archivo = imagen.archivo_de_instalacion(raiz)
		edicion = next((e for e in imagen.ediciones(archivo) if e.indice == r.indice), None)
		if edicion is None:
			raise Fallo("La edición elegida no está en esa imagen. Vuelve a elegirla.")
		necesita = edicion.bytes + 6 * GB
		if vhd:
			destino = Path(d["archivo"])
			if destino.exists():
				raise Fallo("Ya existe un archivo con ese nombre. Elige otro.")
			# Al arrancar desde él, Windows lo estira hasta su tamaño entero; si no cabe, se queda en una pantalla azul
			falta = int(d["gigas"]) * GB if d.get("menu_arranque") or d.get("fijo") else necesita
			if shutil.disk_usage(destino.parent).free < falta + GB:
				raise Fallo(f"No cabe: en esa unidad hacen falta {discos.tamano(falta + GB)} libres. Elige otra o haz el disco virtual más pequeño.")
			o.paso("Creando el disco virtual")
			o.vhds.append(destino)
			arranque, windows = discos.crear_vhd(destino, int(d["gigas"]) * 1024, bool(d.get("fijo")), gpt, partes, o.trabajo)
		else:
			disco = discos.buscar(d["disco"])
			if disco.bytes < necesita:
				raise Fallo(f"El disco es pequeño: hacen falta al menos {discos.tamano(necesita)}.")
			o.paso(f"Borrando y preparando el disco {disco.numero}, {disco.nombre}")
			arranque, windows = discos.preparar(d["disco"], gpt, partes, o.trabajo)
		o.paso("Copiando Windows. Este paso es largo")
		wim.aplicar(archivo, r.indice, str(windows), **_k(o))
		o.hecho(f"{edicion.nombre} copiado")
		if cambia:
			o.montaje, o.fuente_sxs = windows, raiz / "sources" / "sxs"
			o._cambiar_windows()
	o.paso("Preparando el primer arranque")
	_ajustes_portatil(o, windows, bool(d.get("portatil")))
	o._preparar_primer_arranque(windows, edicion)
	o.paso("Poniendo el arranque")
	_bcdboot(windows, arranque, edicion.idioma)
	o.hecho("Arranca en equipos con UEFI" + ("" if gpt else " y en los antiguos"))
	if vhd:
		o.soltar_vhds()
		o.hecho(f"Disco virtual creado: {destino.name}")
		if d.get("menu_arranque"):
			_menu_vhd(o, destino, r.nombre)
	else:
		o.hecho(f"Listo para arrancar desde el disco {disco.nombre}")


def _ajustes_portatil(o, windows: Path, es_portatil: bool) -> None:
	ruta = windows / "Windows" / "System32" / "config" / "SYSTEM"
	nueva = o.trabajo / "SYSTEM"
	with colmena.Colmena(ruta) as s:
		s.poner("ControlSet001\\Control\\BitLocker", "PreventDeviceEncryption", 1)
		if es_portatil:
			s.poner("ControlSet001\\Control", "PortableOperatingSystem", 1)
			# 4: los discos internos del equipo prestado se quedan desconectados, para no tocar nada en casa ajena
			s.poner("ControlSet001\\Services\\partmgr\\Parameters", "SanPolicy", 4)
			s.poner("ControlSet001\\Control\\Power", "HibernateEnabled", 0)
		s.guardar(nueva)
	shutil.copyfile(nueva, ruta)
	if es_portatil:
		o.hecho("Preparado para llevarlo de un equipo a otro. Los discos internos de cada equipo no se ven, para no tocarlos por error")


def _bcdboot(windows: Path, arranque: Path | None, idioma: str, *mas: str) -> None:
	programa = Path(os.environ["SystemRoot"]) / "System32" / "bcdboot.exe"
	orden = [str(programa), str(windows / "Windows"), "/l", idioma, *(["/s", str(arranque)[:2], "/f", "ALL"] if arranque else []), *mas]
	r = subprocess.run(orden, capture_output=True, creationflags=SIN_VENTANA, timeout=300)
	log.info("%s: %s", orden, r.stdout.decode("oem", "replace").strip())
	if r.returncode:
		raise OSError("No se pudo poner el arranque: " + r.stdout.decode("oem", "replace").strip()[-300:])


def _bcdedit(*argumentos: str) -> str:
	r = subprocess.run(["bcdedit.exe", *argumentos], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
	texto = r.stdout.decode("oem", "replace").strip()
	if r.returncode:
		raise OSError(f"bcdedit {argumentos[0]}: {texto}")
	return texto


def _id(texto: str) -> str:
	import re
	m = re.search(r"\{[0-9a-fA-F-]{36}\}", texto)
	if not m:
		raise OSError("bcdedit no ha dado un identificador: " + texto)
	return m[0]


def _menu_vhd(o, archivo: Path, nombre: str) -> None:
	"""Una entrada más en el menú de arranque de este equipo. El Windows de siempre sigue siendo el que arranca solo."""
	def pon():
		id_ = _id(_bcdedit("/copy", "{current}", "/d", nombre))
		dentro = f"[{str(archivo)[:2]}]{str(archivo)[2:]}"
		_bcdedit("/set", id_, "device", f"vhd={dentro}")
		_bcdedit("/set", id_, "osdevice", f"vhd={dentro}")
		_bcdedit("/set", id_, "detecthal", "on")
		_apuntar_entrada(id_, nombre)
	o._intentar(f"Entrada «{nombre}» en el menú de arranque de este equipo", pon)


# ── Entradas propias en el menú de arranque ──────────────────────────────────
def _entradas() -> Path:
	return paths.subcarpeta("backups") / "arranque.json"


def entradas() -> list[dict]:
	try:
		return json.loads(_entradas().read_text(encoding="utf-8"))
	except (OSError, ValueError):
		return []


def _apuntar_entrada(id_: str, nombre: str, carpeta: str = "") -> None:
	_entradas().write_text(json.dumps([*entradas(), {"id": id_, "nombre": nombre, "carpeta": carpeta}], ensure_ascii=False), encoding="utf-8")


def arranque_poner(o) -> None:
	"""datos: origen (ISO o carpeta con boot.wim), nombre. Mete un Windows PE en el menú de arranque, sin USB."""
	_administrador(o)
	d, o.pasos = o.datos, 2
	unidad = os.environ["SystemDrive"]
	carpeta = Path(unidad + "\\") / f"WinAlquimia_{o.trabajo.name[-8:]}"
	with imagen.abierta(Path(d["origen"])) as raiz:
		o.paso("Copiando Windows PE a este equipo")
		if not (raiz / "sources" / "boot.wim").is_file() or not (raiz / "boot" / "boot.sdi").is_file():
			raise Fallo("Ahí no hay un Windows PE: faltan boot.wim o boot.sdi.")
		carpeta.mkdir()
		grabar.copiar(raiz, carpeta, o.avance, o.cancelado, lambda p: p.name.lower() not in ("boot.wim", "boot.sdi"))
	o.paso("Añadiéndolo al menú de arranque")
	efi = "efi" if _es_uefi() else "exe"
	ram = _id(_bcdedit("/create", "/d", "WinAlquimia, disco en memoria", "/device"))
	_bcdedit("/set", ram, "ramdisksdidevice", f"partition={unidad}")
	_bcdedit("/set", ram, "ramdisksdipath", f"\\{carpeta.name}\\boot\\boot.sdi")
	id_ = _id(_bcdedit("/create", "/d", d["nombre"], "/application", "osloader"))
	donde = f"ramdisk=[{unidad}]\\{carpeta.name}\\sources\\boot.wim,{ram}"
	for x in (("device", donde), ("osdevice", donde), ("path", f"\\windows\\system32\\boot\\winload.{efi}"), ("systemroot", "\\windows"), ("winpe", "yes"), ("detecthal", "yes")):
		_bcdedit("/set", id_, *x)
	_bcdedit("/displayorder", id_, "/addlast")
	_apuntar_entrada(id_, d["nombre"], str(carpeta))
	_apuntar_entrada(ram, "")
	o.hecho(f"«{d['nombre']}» está en el menú de arranque. Este Windows sigue arrancando solo; el menú sale unos segundos al encender")


def arranque_quitar(o) -> None:
	"""Quita del menú de arranque todo lo que puso WinAlquimia, y solo eso."""
	_administrador(o)
	o.pasos = 1
	o.paso("Quitando las entradas del menú de arranque")
	quedan = []
	for e in entradas():
		if not o._intentar(f"Quitar {e['nombre'] or 'datos internos'}", lambda e=e: _bcdedit("/delete", e["id"], "/f")):
			quedan.append(e)
		elif e.get("carpeta") and Path(e["carpeta"]).name.startswith("WinAlquimia_"):
			from app.services.obrero import borrar_arbol
			borrar_arbol(Path(e["carpeta"]))
	_entradas().write_text(json.dumps(quedan, ensure_ascii=False), encoding="utf-8")


def _es_uefi() -> bool:
	import ctypes
	tipo = ctypes.c_uint()
	ctypes.windll.kernel32.GetFirmwareType(ctypes.byref(tipo))
	return tipo.value == 2


# ── Windows PE ───────────────────────────────────────────────────────────────
def aplicacion() -> Path | None:
	"""La carpeta de WinAlquimia compilada, que es el escritorio del PE."""
	if paths.CONGELADA:
		return Path(sys.executable).parent
	hecha = paths.ruta_base() / "build" / "WinAlquimia"
	return hecha if (hecha / "WinAlquimia.exe").is_file() else None


def crear_pe(o) -> None:
	"""datos: salida («iso» o «carpeta»), nvda (carpeta o «»), nvda_config, nvda_complementos, narrador, controladores, programas
	[{nombre, origen, ejecutable, argumentos}], archivos [{origen, destino}], memoria, instalador, wifi {nombre, clave}, guion, firma2023, fondo."""
	d, r = o.datos, o.receta
	if not r.origen or not Path(r.origen).exists() or not r.indice:
		raise Fallo("Falta elegir la ISO y la edición de Windows de partida.")
	app = aplicacion()
	if app is None:
		raise Fallo("Falta la versión compilada de WinAlquimia, que es el escritorio del Windows PE.")
	o.pasos = 3 + bool(d.get("nvda")) + bool(d.get("programas") or d.get("archivos") or d.get("controladores"))
	aporta = o.trabajo / "aporta"
	aporta.mkdir()
	guion: list[str] = []
	with imagen.abierta(Path(r.origen)) as raiz:
		instalacion = imagen.archivo_de_instalacion(raiz)
		edicion = next((e for e in imagen.ediciones(instalacion) if e.indice == r.indice), None)
		if edicion is None or edicion.arquitectura != "amd64":
			raise Fallo("Hace falta un Windows 11 de 64 bits para procesadores Intel o AMD.")
		o.paso("Reuniendo el escritorio")
		shutil.copytree(app, aporta / "WinAlquimia", ignore=_sin_datos(app))
		mete = [(aporta / "WinAlquimia", "\\WinAlquimia")]
		if d.get("nvda"):
			o.paso("Preparando NVDA con tu configuración")
			nvda.copiar_programa(Path(d["nvda"]), aporta / "NVDA" / "NVDA", True)
			van = nvda.copiar_configuracion(Path(d["nvda_config"]), aporta / "NVDA" / "conf", d.get("nvda_complementos", []))
			(aporta / "NVDA" / "sys").mkdir()                       # aquí esas bibliotecas van en su sitio
			mete.append((aporta / "NVDA", "\\NVDA"))
			(aporta / "nvda.cmd").write_text("\r\n".join(["@echo off", *nvda.ordenes_pe("X:\\NVDA")]) + "\r\n", encoding="cp850", newline="")
			mete.append((aporta / "nvda.cmd", "\\Windows\\System32\\nvda.cmd"))
			guion.append("call nvda.cmd")
			o.hecho("NVDA con tu configuración" + (f" y {len(van)} complementos" if van else ""))
		elif d.get("narrador"):
			guion.append("start Narrator.exe")
			o.hecho("El Narrador habla al arrancar")
		lista = []
		if d.get("programas") or d.get("archivos") or d.get("controladores"):
			o.paso("Reuniendo programas, archivos y controladores")
			for n, x in enumerate(d.get("controladores", [])):
				mete.append((Path(x), f"\\Controladores\\{n:02d}"))
				o.hecho(f"Controladores de {Path(x).name}")
			for p in d.get("programas", []):
				nombre = "".join(c for c in p["nombre"] if c.isalnum() or c in " -_").strip() or "Programa"
				origen = Path(p["origen"])
				mete.append((origen, f"\\Programas\\{nombre}" + ("" if origen.is_dir() else f"\\{origen.name}")))
				lista.append({"nombre": p["nombre"], "ejecutable": f"X:\\Programas\\{nombre}\\{p['ejecutable'] if origen.is_dir() else origen.name}", "argumentos": p.get("argumentos", "")})
				o.hecho(f"Programa: {p['nombre']}")
			for a in d.get("archivos", []):
				origen, donde = Path(a["origen"]), a["destino"].strip("\\/ ")
				if ".." in Path(donde).parts:
					raise Fallo(f"Esa carpeta de destino no vale: {donde}")
				mete.append((origen, "\\" + (donde + "\\" if donde else "") + origen.name))
				o.hecho(f"Copiado: {origen.name}")
		if d.get("wifi", {}).get("nombre"):
			from app.services import red
			(aporta / "wifi.xml").write_text(red.perfil(d["wifi"]["nombre"], d["wifi"].get("clave", "")), encoding="utf-8")
			mete.append((aporta / "wifi.xml", "\\WinAlquimia\\wifi.xml"))
		if d.get("guion"):
			mete.append((Path(d["guion"]), "\\WinAlquimia\\propio.cmd"))
		(aporta / "WinAlquimia" / "data" / "escritorio.json").write_text(json.dumps({"programas": lista}, ensure_ascii=False), encoding="utf-8")
		o.paso("Construyendo Windows PE")
		op = pe.Opciones(instalacion, r.indice, o.trabajo / "pe", o.disco / "sources" / "boot.wim", int(d.get("memoria") or 1024), mete, guion, nvda.BIBLIOTECAS if d.get("nvda") else ())
		try:
			pe.Constructor(op, lambda f, _t: o.avance(f), o.cancelado).crear()
		except wim.Cancelada as e:
			raise iso.Cancelado from e
		o.paso("Creando el disco de arranque")
		entero = bool(d.get("instalador"))
		def saltar(p: Path) -> bool:
			x = p.relative_to(raiz).as_posix().lower()
			return x == "sources/boot.wim" or not (entero or x.startswith(("boot/", "efi/")) or x in ("bootmgr", "bootmgr.efi"))
		grabar.copiar(raiz, o.disco, lambda f: o.avance(f / 2), o.cancelado, saltar)
	if entero:
		o.hecho("Lleva también el instalador de Windows")
	if d.get("firma2023") and grabar.poner_firma_2023(o.disco, o.trabajo):
		o.hecho("Arranque firmado con el certificado de 2023")
	grabar.sin_pulsar(o.disco)
	n = iso.crear_iso(o.disco, o.destino, "WINALQUIMIA_PE", lambda f: o.avance(.5 + f / 2), o.cancelado)
	o.hecho(f"ISO creada: {o.destino.name}, {discos.tamano(n)}")


def _sin_datos(app: Path):
	"""La aplicación viaja sin la configuración ni los registros de quien la crea."""
	def fuera(carpeta, nombres):
		return [n for n in nombres if n in ("config", "logs", "temp", "cache", "backups", "db", "sessions", "downloads", "escritorio.json")] if Path(carpeta) == app / "data" else []
	return fuera


# ── Imágenes ─────────────────────────────────────────────────────────────────
def imagenes(o) -> None:
	"""datos: que (exportar, borrar, partir, juntar, verificar, capturar, restaurar, iso, extraer, sumar), archivo, indice, destino, nombre, compresion."""
	d, que, o.pasos = o.datos, o.datos["que"], 1
	a, destino = Path(d.get("archivo") or "."), Path(d.get("destino") or ".")
	k = _k(o)
	if que == "exportar":
		o.paso("Copiando la edición")
		wim.exportar(a, d.get("indice") or "all", destino, d.get("compresion", "normal"), **k)
		o.hecho(f"Guardado en {destino.name}, {discos.tamano(destino.stat().st_size)}")
	elif que == "borrar":
		o.paso("Quitando la edición y recuperando el espacio")
		wim.borrar_edicion(a, d["indice"], **k)
		o.hecho(f"Edición quitada de {a.name}")
	elif que == "partir":
		o.paso("Partiendo la imagen")
		wim.partir(a, destino, int(d.get("megas") or 3800), **k)
		o.hecho(f"Partida en {len(list(destino.parent.glob(destino.stem + '*.swm')))} trozos")
	elif que == "juntar":
		o.paso("Juntando los trozos")
		wim.juntar(a, destino, **k)
		o.hecho(f"Creada {destino.name}")
	elif que == "verificar":
		o.paso("Comprobando la imagen entera")
		wim.verificar(a, **k)
		o.hecho(f"{a.name} está bien")
	elif que == "extraer":
		o.paso("Sacando los archivos")
		wim.extraer(a, d["indice"], destino, d["rutas"], **k)
		o.hecho(f"Archivos en {destino}")
	elif que == "iso":
		o.paso("Creando la ISO")
		if not (a / "sources" / "boot.wim").is_file():
			raise Fallo("En esa carpeta no hay un disco de Windows: falta sources\\boot.wim.")
		n = iso.crear_iso(a, destino, d.get("nombre") or "WINDOWS", o.avance, o.cancelado)
		o.hecho(f"ISO creada: {destino.name}, {discos.tamano(n)}")
	elif que == "capturar":
		_administrador(o)
		o.paso("Copiando la unidad entera a una imagen. Este paso es largo")
		unidad = d["archivo"][:2] + "\\"
		wim.capturar(unidad, destino, d.get("nombre") or "Copia de Windows", instantanea=not _es_pe(), **k)
		o.hecho(f"Copia guardada en {destino.name}, {discos.tamano(destino.stat().st_size)}")
	elif que == "restaurar":
		_administrador(o)
		o.pasos = 3
		disco = discos.buscar(d["disco"])
		gpt = _es_uefi()
		o.paso(f"Borrando y preparando el disco {disco.numero}, {disco.nombre}")
		arranque, windows = discos.preparar(d["disco"], gpt, [discos.Particion(350, "fat32", "ARRANQUE", True, True), discos.Particion(0, "ntfs", "Windows")], o.trabajo)
		o.paso("Devolviendo la copia al disco. Este paso es largo")
		wim.aplicar(a, d["indice"], str(windows), **k)
		o.paso("Poniendo el arranque")
		_bcdboot(windows, arranque, "es-ES")
		o.hecho(f"Copia devuelta al disco {disco.nombre}")


def _es_pe() -> bool:
	with contextlib.suppress(OSError):
		winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\MiniNT"))
		return True
	return False


# ── Este Windows ─────────────────────────────────────────────────────────────
def aplicar_vivo(o) -> None:
	_administrador(o)
	vivo.aplicar(o)


def deshacer_vivo(o) -> None:
	_administrador(o)
	vivo.deshacer(o)


def sacar_controladores(o) -> None:
	"""datos: destino, elegidos (carpetas del almacén de controladores)."""
	o.pasos = 1
	o.paso("Copiando los controladores")
	n = controladores.copiar(o.datos["elegidos"], Path(o.datos["destino"]), o.avance, o.cancelado)
	o.hecho(("Un controlador copiado" if n == 1 else f"{n} controladores copiados") + ". La carpeta se puede añadir tal cual en Añadir controladores")


ACCIONES = {"grabar": grabar_disco, "portatil": portatil, "pe": crear_pe, "imagen": imagenes, "vivo": aplicar_vivo, "deshacer": deshacer_vivo,
			"controladores": sacar_controladores, "arranque_poner": arranque_poner, "arranque_quitar": arranque_quitar}
