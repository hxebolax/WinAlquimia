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
from app.services import activacion, colmena, controladores, copia, descargas, devueltos, discos, grabar, imagen, inicio, iso, mantenimiento, nvda, pe, programas, rescate, vivo, wim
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
	devueltos.apuntar(o.receta, o.datos.get("sid", ""), vivo.aplicar(o).name)


def deshacer_vivo(o) -> None:
	_administrador(o)
	vivo.deshacer(o)
	if not Path(o.datos["diario"]).exists():                   # si algo no se dejó devolver, el diario sigue ahí
		devueltos.olvidar(Path(o.datos["diario"]).name)


# Lo que responde setup.exe cuando solo se le pide que mire (0xC1900210 es que todo va bien)
RESPUESTAS = {
	0xC1900208: "Hay un programa o un controlador que no es compatible con ese Windows. Quítalo o actualízalo y prueba otra vez.",
	0xC1900204: "Con esa ISO no se puede conservar todo. Tiene que ser del mismo idioma, de la misma edición y de una versión igual o más nueva que tu Windows.",
	0xC1900200: "Este equipo no cumple los requisitos de esa versión de Windows 11.",
	0xC1900202: "Este equipo no cumple los requisitos de esa versión de Windows 11.",
	0xC190020E: "No hay sitio en la unidad de Windows. Deja libres al menos 25 GB y prueba otra vez.",
}


def actualizar_sitio(o) -> None:
	"""datos: origen (ISO). Mira si este Windows se puede actualizar con ella conservándolo todo y, si se puede, abre su instalador."""
	from app.services.montar_iso import Montada

	_administrador(o)
	o.pasos = 2
	o.paso("Comprobando que tus programas y tus archivos se pueden conservar. Tarda varios minutos")
	m = Montada(Path(o.datos["origen"]), queda=True)
	sigue = False
	try:
		instalador = m.raiz / "setup.exe"
		if not instalador.is_file():
			raise Fallo("En esa ISO no hay un instalador de Windows.")
		if any((m.raiz / x).exists() for x in ("autounattend.xml", "sources/unattend.xml")):
			# Con un archivo de respuestas, el instalador podría borrar el disco en lugar de actualizar
			raise Fallo("Esa ISO instala Windows sin preguntar y no sirve para actualizar. Usa la original de Microsoft.")
		comun = ["/auto", "upgrade", "/dynamicupdate", "disable", "/eula", "accept"]
		p = subprocess.Popen([str(instalador), *comun, "/quiet", "/compat", "scanonly"], creationflags=SIN_VENTANA)
		while True:
			try:
				codigo = p.wait(1) & 0xFFFFFFFF
				break
			except subprocess.TimeoutExpired:
				if o.cancelado():
					subprocess.run(["taskkill.exe", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=SIN_VENTANA, timeout=60)
					raise iso.Cancelado from None
		log.info("Comprobación para actualizar en el sitio: 0x%08X", codigo)
		if codigo != 0xC1900210:
			raise Fallo(RESPUESTAS.get(codigo, f"El instalador de Windows dice que no se puede actualizar. Código 0x{codigo:08X}."))
		o.hecho("Se pueden conservar tus programas, tus archivos y tus ajustes")
		o.paso("Abriendo el instalador de Windows")
		subprocess.Popen([str(instalador), *comun])
		sigue = True
		o.hecho("El instalador de Windows está abierto y sigue él solo. El equipo se reiniciará varias veces: guarda antes lo que tengas abierto")
		o.informe.append("La ISO queda abierta como un disco hasta que se reinicie. No la borres ni la muevas mientras tanto")
	finally:
		if not sigue:
			m.soltar()
		m.cerrar()


# ── Descargar de Microsoft ───────────────────────────────────────────────────
def bajar_windows(o) -> None:
	"""datos: imagen (la de ``descargas.Imagen``), destino (ISO), carpeta (de descargas), conservar (el archivo ESD)."""
	i, destino = descargas.Imagen(**o.datos["imagen"]), Path(o.destino)
	descarga = Path(o.datos["carpeta"])
	for donde, gigas in ((descarga, 1), (o.trabajo, 2), (destino.parent, 1)):
		if shutil.disk_usage(donde).free < i.bytes * gigas + 2 * GB:
			raise Fallo(f"No hay sitio en {donde.anchor}. Hacen falta unos {round((i.bytes * gigas + 2 * GB) / GB)} GB libres.")
	o.pasos = 3
	o.paso(f"Descargando Windows 11 {i.version} en {i.idioma}, {discos.tamano(i.bytes)}")
	esd = descargas.bajar(i.url, descarga / Path(i.archivo).name, i.sha256, total=i.bytes, avance=o.avance, cancelar=o.cancelado)
	o.hecho("Descargado de Microsoft y comprobado: es idéntico al original")
	o.paso("Preparando los archivos de instalación")
	esd_a_disco(o, esd, o.disco)
	o.paso("Creando la ISO")
	n = iso.crear_iso(o.disco, destino, f"WIN11_{i.version}_{i.codigo[:2]}".upper(), o.avance, o.cancelado)
	o.hecho(f"ISO creada: {destino.name}, {discos.tamano(n)}")
	if not o.datos.get("conservar"):
		esd.unlink()


def esd_a_disco(o, esd: Path, disco: Path) -> None:
	"""Un ESD de Microsoft lleva dentro el disco entero: la imagen 1 son sus archivos, la 2 y la 3 el instalador, y las demás, Windows."""
	hay = imagen.ediciones(esd)
	if len(hay) < 4:
		raise Fallo("La imagen de Microsoft no tiene la forma que se esperaba.")
	disco.mkdir(parents=True, exist_ok=True)
	k = {"cancelar": o.cancelado}
	wim.ejecutar("apply", esd, 1, disco, "--no-acls", "--no-attributes", avance=lambda f: o.avance(f * .1), **k)
	fuente = disco / "sources"
	fuente.mkdir(exist_ok=True)
	for n in (2, 3):                                           # el equipo arranca con la segunda, que es la que instala
		wim.exportar(esd, n, fuente / "boot.wim", arrancable=n == 3, avance=lambda f, n=n: o.avance((n - 1 + f) * .1), **k)
	for n in range(4, len(hay) + 1):
		wim.exportar(esd, n, fuente / "install.esd", avance=lambda f, n=n: o.avance(.3 + .7 * (n - 4 + f) / (len(hay) - 3)), **k)


def bajar_actualizaciones(o) -> None:
	"""datos: elegidas ([{id, titulo, kb}]), carpeta. Cada una va en su carpeta, porque DISM busca ahí lo que necesite de antes."""
	elegidas, listas = o.datos["elegidas"], []
	o.pasos = len(elegidas)
	for e in elegidas:
		o.paso(f"Descargando {e['titulo']}")

		def baja(e=e):
			archivos = descargas.archivos_de(e["id"])
			carpeta = Path(o.datos["carpeta"]) / (e["kb"] or e["id"])
			carpeta.mkdir(parents=True, exist_ok=True)
			hechos = [descargas.bajar(a.url, carpeta / a.nombre, a.huella, a.algoritmo, avance=lambda f, n=n: o.avance((n + f) / len(archivos)), cancelar=o.cancelado)
					  for n, a in enumerate(archivos)]
			listas.append(str(descargas.principal(hechos, e["kb"])))
		o._intentar(e["titulo"], baja)
	o.informe.append(f"Están en {o.datos['carpeta']}")
	o.contar(analisis={"archivos": listas})


def comprobar_iso(o) -> None:
	"""datos: archivo. Compara su huella con las que publica Microsoft hoy."""
	ruta = Path(o.datos["archivo"])
	o.pasos = 2
	o.paso("Pidiendo a Microsoft las huellas de sus ISO")
	oficiales = descargas.huellas_oficiales()
	o.paso(f"Leyendo {ruta.name} entera")
	huella = descargas.huella_de(ruta, avance=o.avance, cancelar=o.cancelado)
	if huella in oficiales:
		o.hecho(f"Es la original de Microsoft, sin ningún cambio: {oficiales[huella]}")
	else:
		o.informe += ["No coincide con ninguna de las ISO que Microsoft ofrece hoy en su página.",
					  "Eso no quiere decir que esté mal. También pasa con las de una versión anterior, con las que crea WinAlquimia y con las de otras herramientas.",
					  "Si la acabas de bajar de la página de Microsoft, está dañada: vuelve a descargarla."]
	o.informe.append(f"Su SHA-256 es {huella}")


def sacar_controladores(o) -> None:
	"""datos: destino, elegidos (carpetas del almacén de controladores)."""
	o.pasos = 1
	o.paso("Copiando los controladores")
	n = controladores.copiar(o.datos["elegidos"], Path(o.datos["destino"]), o.avance, o.cancelado)
	o.hecho(("Un controlador copiado" if n == 1 else f"{n} controladores copiados") + ". La carpeta se puede añadir tal cual en Añadir controladores")


def licencia(o) -> None:
	"""datos: clave (vacía para activar con la que ya hay o con la licencia digital del equipo)."""
	_administrador(o)
	clave = o.datos.get("clave", "")
	o.pasos = 1 + bool(clave)
	try:
		if clave:
			o.paso("Poniendo la clave")
			activacion.poner_clave(clave)
			o.hecho("La clave es buena y está puesta")
		o.paso("Activando con los servidores de Microsoft")
		activacion.activar()
	except (OSError, ValueError) as e:
		raise Fallo(("La clave está puesta, pero no se ha activado. " if o.informe else "") + str(e)) from None
	o.hecho("Windows está activado")


def _con_permisos(funcion):
	def hacer(o) -> None:
		_administrador(o)
		funcion(o)
	return hacer


def lo_que_arranca(o) -> None:
	"""Lo de esta cuenta se cambia sin permisos de administrador."""
	if any(c["colmena"] == "SOFTWARE" for c in o.datos["cambios"]):
		_administrador(o)
	inicio.aplicar(o)


ACCIONES = {"licencia": licencia, "grabar": grabar_disco, "portatil": portatil, "pe": crear_pe, "imagen": imagenes, "vivo": aplicar_vivo, "deshacer": deshacer_vivo,
			"controladores": sacar_controladores, "arranque_poner": arranque_poner, "arranque_quitar": arranque_quitar,
			"sitio": actualizar_sitio, "bajar_windows": bajar_windows, "bajar_actualizaciones": bajar_actualizaciones, "comprobar_iso": comprobar_iso,
			"reparar": _con_permisos(mantenimiento.ejecutar), "pausar": _con_permisos(mantenimiento.pausar), "rescate": rescate.ejecutar, "desbloquear": rescate.desbloquear,
			"inicio": lo_que_arranca, "programas": programas.hacer, "copia": copia.guardar, "copia_devolver": copia.devolver}
