"""Copia de lo de cada persona antes de formatear, y devolverla después.

La copia es una carpeta normal, que se puede abrir sin WinAlquimia. Al devolverla no se borra nada, y si un archivo ya está y es igual
o más nuevo se queda el que hay.
"""
from __future__ import annotations

import html
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import time
import winreg
from collections.abc import Callable, Iterator
from pathlib import Path

from app.services import controladores, vivo
from app.services.discos import k32, tamano
from app.services.imagen import SIN_VENTANA
from app.services.iso import Cancelado

log = logging.getLogger(__name__)
INDICE = "copia_winalquimia.json"
SOLO_EN_LA_NUBE = 0x400000 | 0x1000                             # leerlo lo descargaría entero
TROZO = 4 * 1024 * 1024
NO_SE_PUEDE = r'[<>:"/\\|?*\x00-\x1f]'

# Identificador, nombre, el valor de User Shell Folders y para qué
CARPETAS = (
	("escritorio", "Escritorio", "Desktop"), ("documentos", "Documentos", "Personal"), ("imagenes", "Imágenes", "My Pictures"), ("musica", "Música", "My Music"),
	("videos", "Vídeos", "My Video"), ("descargas", "Descargas", "{374DE290-123F-4565-9164-39C4925E467B}"),
)
OTRAS = {
	"nvda": ("NVDA", "Tu configuración de NVDA, con la voz, los gestos, los diccionarios, los perfiles y los complementos."),
	"marcadores": ("Marcadores de los navegadores", "Los de Chrome, Edge, Brave y Firefox, en un archivo HTML que se importa desde cualquier navegador. Las contraseñas no se copian: expórtalas tú desde el navegador."),
	"firmas": ("Firmas de Outlook", "Las firmas de los correos."),
	"wifi": ("Redes wifi", "Las redes que conoce este equipo con sus contraseñas, para que el Windows nuevo se conecte solo. Las contraseñas quedan a la vista en la carpeta de la copia: guárdala en un sitio seguro."),
	"controladores": ("Controladores", "Los que se han añadido a este Windows, como la gráfica, el sonido, la red o la impresora."),
}
NAVEGADORES = (("Chrome", r"Google\Chrome\User Data"), ("Edge", r"Microsoft\Edge\User Data"), ("Brave", r"BraveSoftware\Brave-Browser\User Data"))
CON_PERMISOS = {"wifi"}
CON_PERMISOS_AL_DEVOLVER = {"wifi", "controladores"}


def _entorno(nombre: str) -> Path:
	return Path(os.environ.get(nombre, ""))


def carpeta_de(valor: str) -> Path | None:
	v = vivo._leer(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", valor)
	ruta = Path(os.path.expandvars(str(v[0]))) if v else None
	return ruta if ruta and ruta.is_absolute() else None


def rutas() -> dict[str, str]:
	"""Dónde está cada cosa en la cuenta de quien pregunta. El obrero puede correr con otra, así que se le pasan."""
	r = {id_: str(p) for id_, _n, valor in CARPETAS if (p := carpeta_de(valor))}
	return r | {"nvda": str(_entorno("APPDATA") / "nvda"), "firmas": str(_entorno("APPDATA") / "Microsoft" / "Signatures")}


def nombre_de(id_: str) -> str:
	return next((n for i, n, _v in CARPETAS if i == id_), "") or OTRAS[id_][0]


def explicacion(id_: str) -> str:
	return OTRAS[id_][1] if id_ in OTRAS else f"Todo lo que hay en tu carpeta {nombre_de(id_)}. Lo que OneDrive tiene solo en Internet no se copia: seguirá allí."


def _larga(p: Path) -> str:
	t = os.path.abspath(p)
	return t if t.startswith("\\\\?\\") else "\\\\?\\UNC" + t[1:] if t.startswith("\\\\") else "\\\\?\\" + t


def _corta(t: str) -> str:
	return "\\" + t[7:] if t.startswith("\\\\?\\UNC") else t.removeprefix("\\\\?\\")


# ── Archivos ─────────────────────────────────────────────────────────────────
def archivos(carpeta: Path, cerradas: list[str] | None = None) -> Iterator[tuple[Path, os.stat_result]]:
	"""Los archivos de verdad: sin entrar en los enlaces ni bajar lo que solo está en la nube. En ``cerradas`` se apunta lo que no se deja mirar."""
	pendientes = [_larga(carpeta)]                              # con más de 260 letras, Windows no abre la carpeta de otra forma
	while pendientes:
		actual = pendientes.pop()
		try:
			with os.scandir(actual) as dentro:
				for x in dentro:
					if x.is_symlink() or x.is_junction():
						continue
					if x.is_dir(follow_symlinks=False):
						if x.name != "__pycache__":
							pendientes.append(x.path)
					elif not (s := x.stat(follow_symlinks=False)).st_file_attributes & SOLO_EN_LA_NUBE and x.name.lower() != "desktop.ini":
						yield Path(_corta(x.path)), s
		except OSError as e:
			log.warning("No se puede mirar: %s", e)
			if cerradas is not None:
				cerradas.append(_corta(actual))


def partes(detener: Callable[[], bool] = lambda: False) -> list[tuple[str, int]]:
	"""Qué hay en este equipo que se pueda guardar y cuántos bytes ocupa."""
	r, donde = [], rutas()
	for id_ in [c[0] for c in CARPETAS] + ["nvda", "firmas"]:
		if detener():
			break
		if id_ in donde and Path(donde[id_]).is_dir() and (peso := sum(s.st_size for _p, s in archivos(Path(donde[id_])))):
			r.append((id_, peso))
	if marcadores():
		r.append(("marcadores", 0))
	r.append(("wifi", 0))
	if hay := controladores.listar():
		r.append(("controladores", sum(c.bytes for c in hay)))
	return r


def copiar(origen: Path, destino: Path, avance: Callable[[int], None], cancelar: Callable[[], bool]) -> tuple[int, int, list[str]]:
	"""(copiados, los que ya estaban, los que no se han podido leer). Cada archivo se escribe aparte y se le da su nombre al acabar."""
	copiados, estaban, mal, cerradas = 0, 0, [], []
	for p, s in archivos(origen, cerradas):
		if cancelar():
			raise Cancelado
		d = destino / p.relative_to(origen)
		try:
			ya = os.stat(_larga(d)) if os.path.exists(_larga(d)) else None
			if ya and ya.st_mtime >= s.st_mtime - 2:                    # FAT y exFAT redondean la hora a dos segundos
				estaban += 1
				avance(s.st_size)
				continue
			os.makedirs(_larga(d.parent), exist_ok=True)
			temporal = _larga(d) + ".copiando"
			try:
				with open(_larga(p), "rb") as entra, open(temporal, "wb") as sale:
					while t := entra.read(TROZO):
						if cancelar():
							raise Cancelado
						sale.write(t)
						avance(len(t))
				shutil.copystat(_larga(p), temporal)
				os.replace(temporal, _larga(d))
			except BaseException:
				if os.path.exists(temporal):
					os.unlink(temporal)
				raise
			copiados += 1
		except OSError as e:
			if getattr(e, "winerror", 0) == 112 or e.errno == 28:
				raise OSError("no queda sitio en el destino") from None
			log.warning("No se puede copiar %s: %s", p, e)
			mal.append(str(p.relative_to(origen)))
	return copiados, estaban, mal + [f"la carpeta {os.path.relpath(x, origen)}" for x in cerradas]


# ── Marcadores ───────────────────────────────────────────────────────────────
def _de_chrome(nodo: dict) -> list:
	"""(título, dirección) o (título, [lo de dentro])."""
	if nodo.get("type") == "url":
		return [(str(nodo.get("name", "")), str(nodo.get("url", "")))]
	dentro = [x for h in nodo.get("children", ()) if isinstance(h, dict) for x in _de_chrome(h)]
	return [(str(nodo.get("name", "")), dentro)] if dentro else []


def _de_firefox(base: Path) -> list:
	with sqlite3.connect(f"{base.as_uri()}?mode=ro&immutable=1", uri=True) as c:      # así se lee aunque Firefox esté abierto
		filas = c.execute("SELECT b.id, b.type, b.parent, b.title, p.url FROM moz_bookmarks b LEFT JOIN moz_places p ON p.id=b.fk ORDER BY b.position").fetchall()
	c.close()
	hijos: dict[int, list] = {}
	for f in filas:
		if f[0] != f[2]:
			hijos.setdefault(f[2], []).append(f)
	nombres = {"menu": "Menú", "toolbar": "Barra", "unfiled": "Otros", "mobile": "Móvil"}

	def anda(n: int) -> list:
		r = []
		for id_, tipo, _padre, titulo, url in hijos.get(n, ()):
			if tipo == 1 and url and not url.startswith("place:"):
				r.append((titulo or url, url))
			elif tipo == 2 and titulo != "tags" and (dentro := anda(id_)):
				r.append((nombres.get(titulo, titulo or ""), dentro))
		return r
	return anda(1)


def marcadores() -> dict[str, list]:
	r = {}
	for nombre, relativa in NAVEGADORES:
		for p in sorted((_entorno("LOCALAPPDATA") / relativa).glob("*/Bookmarks")):
			try:
				raices = json.loads(p.read_text(encoding="utf-8")).get("roots", {})
				if hay := [x for n in raices.values() if isinstance(n, dict) for x in _de_chrome(n)]:
					r[nombre if p.parent.name == "Default" else f"{nombre}, {p.parent.name}"] = hay
			except (OSError, ValueError):
				log.exception("Marcadores de %s", nombre)
	for n, p in enumerate(sorted((_entorno("APPDATA") / "Mozilla" / "Firefox" / "Profiles").glob("*/places.sqlite"))):
		try:
			if hay := _de_firefox(p):
				r["Firefox" if n == 0 else f"Firefox, {p.parent.name}"] = hay
		except (OSError, sqlite3.Error):
			log.exception("Marcadores de Firefox")
	return r


def a_html(lista: list) -> str:
	"""El formato que importan todos los navegadores."""
	def anda(nodos: list, n: int) -> str:
		s = "\t" * n
		return "".join(f'{s}<DT><A HREF="{html.escape(x)}">{html.escape(t)}</A>\n' if isinstance(x, str) else f"{s}<DT><H3>{html.escape(t)}</H3>\n{s}<DL><p>\n{anda(x, n + 1)}{s}</DL><p>\n" for t, x in nodos)
	return '<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n<TITLE>Bookmarks</TITLE>\n<H1>Bookmarks</H1>\n<DL><p>\n' + anda(lista, 1) + "</DL><p>\n"


# ── Guardar ──────────────────────────────────────────────────────────────────
def _netsh(*partes: str) -> int:
	r = subprocess.run(["netsh.exe", *partes], capture_output=True, creationflags=SIN_VENTANA, timeout=120)
	if r.returncode:
		log.info("netsh %s: %s", partes[:3], r.returncode)
	return r.returncode


def _wifi(destino: Path) -> int:
	destino.mkdir(parents=True, exist_ok=True)
	_netsh("wlan", "export", "profile", "key=clear", f"folder={destino}")
	return len(list(destino.glob("*.xml")))


def guardar(o) -> None:
	"""datos: destino, elegidas, rutas, marcadores (ya leídos, de la cuenta que ha abierto la aplicación)."""
	d = o.datos
	raiz = Path(d["destino"])
	raiz.mkdir(parents=True, exist_ok=True)
	elegidas = [x for x in [c[0] for c in CARPETAS] + list(OTRAS) if x in d["elegidas"]]
	o.pasos = 1 + len(elegidas)
	o.paso("Mirando cuánto ocupa")
	pesos = {x: sum(s.st_size for _p, s in archivos(Path(d["rutas"][x]))) for x in elegidas if x in d["rutas"]}
	libre = shutil.disk_usage(raiz).free
	hechas = _indice(raiz).get("partes", [])
	if not hechas and sum(pesos.values()) > libre:
		from app.services.tareas import Fallo
		raise Fallo(f"No cabe. La copia ocupa {tamano(sum(pesos.values()))} y en esa unidad quedan {tamano(libre)}.")
	for x in elegidas:
		nombre = nombre_de(x)
		o.paso(f"Guardando {nombre}")
		try:
			if x in pesos:
				_una_carpeta(o, nombre, Path(d["rutas"][x]), raiz / nombre, pesos[x])
			elif x == "marcadores":
				(raiz / nombre).mkdir(exist_ok=True)
				for navegador, lista in d.get("marcadores", {}).items():
					(raiz / nombre / (re.sub(NO_SE_PUEDE, "_", navegador) + ".html")).write_text(a_html(lista), encoding="utf-8", newline="\n")
				o.hecho(f"{nombre}: {', '.join(d.get('marcadores', {}))}")
			elif x == "wifi":
				if not (n := _wifi(raiz / nombre)):
					o.informe.append("Redes wifi: este equipo no conoce ninguna")
					shutil.rmtree(raiz / nombre, ignore_errors=True)
					continue
				o.hecho(f"{nombre}: {n}. Sus contraseñas están a la vista en esa carpeta")
			elif x == "controladores":
				n = controladores.copiar([c.carpeta for c in controladores.listar()], raiz / nombre, o.avance, o.cancelado)
				o.hecho(f"{nombre}: {n}")
			if x not in hechas:
				hechas.append(x)
				_apuntar(raiz, hechas)
		except (OSError, ValueError, subprocess.SubprocessError) as e:
			log.exception("Copia de %s", x)
			o.fallo(f"{nombre}: {e}")
	o.informe.append(f"La copia está en {raiz}. Para devolverla en el Windows nuevo, usa Devolver una copia y elige esa carpeta")


def _una_carpeta(o, nombre: str, origen: Path, destino: Path, peso: int) -> None:
	hecho = 0

	def avance(n: int) -> None:
		nonlocal hecho
		hecho += n
		o.avance(hecho / (peso or 1))
	copiados, estaban, mal = copiar(origen, destino, avance, o.cancelado)
	o.hecho(f"{nombre}: " + ("un archivo copiado" if copiados == 1 else f"{copiados} archivos copiados") + (f", {estaban} ya estaban" if estaban else ""))
	if mal:
		o.fallo(f"{nombre}: {len(mal)} que no se han podido copiar, casi siempre porque están abiertos: {', '.join(mal[:10])}")


def _apuntar(raiz: Path, hechas: list[str]) -> None:
	temporal = raiz / (INDICE + ".tmp")
	temporal.write_text(json.dumps({"fecha": time.strftime("%d/%m/%Y"), "partes": hechas}), encoding="utf-8")
	os.replace(temporal, raiz / INDICE)


def _indice(raiz: Path) -> dict:
	try:
		datos = json.loads((Path(raiz) / INDICE).read_text(encoding="utf-8"))
		conocidas = {c[0] for c in CARPETAS} | set(OTRAS)
		return {"fecha": str(datos["fecha"]), "partes": [x for x in datos["partes"] if x in conocidas]}
	except (OSError, ValueError, KeyError, TypeError):
		return {}


def leer(raiz: Path) -> tuple[str, list[str]] | None:
	"""La fecha de una copia y lo que lleva. ``None`` si esa carpeta no es una copia."""
	d = _indice(raiz)
	return (d["fecha"], [x for x in d["partes"] if (Path(raiz) / nombre_de(x)).is_dir()]) if d else None


# ── Devolver ─────────────────────────────────────────────────────────────────
def devolver(o) -> None:
	"""datos: origen, elegidas, rutas."""
	d, raiz = o.datos, Path(o.datos["origen"])
	elegidas = [x for x in (leer(raiz) or ("", []))[1] if x in d["elegidas"]]
	if set(elegidas) & CON_PERMISOS_AL_DEVOLVER:
		from app.services.tareas import _administrador
		_administrador(o)
	o.pasos = len(elegidas)
	for x in elegidas:
		nombre = nombre_de(x)
		o.paso(f"Devolviendo {nombre}")
		try:
			if x in d["rutas"]:
				_una_carpeta(o, nombre, raiz / nombre, Path(d["rutas"][x]), sum(s.st_size for _p, s in archivos(raiz / nombre)))
				if x == "nvda":
					o.informe.append("Para que NVDA use la configuración devuelta, pulsa NVDA y Control y R, y después reinícialo")
			elif x == "marcadores":
				o.informe.append(f"Marcadores: se importan desde cada navegador, en Importar marcadores, Archivo HTML. Están en {raiz / nombre}")
			elif x == "wifi":
				redes = list((raiz / nombre).glob("*.xml"))
				bien = sum(_netsh("wlan", "add", "profile", f"filename={p}", "user=all") == 0 for p in redes)
				o.hecho(f"{nombre}: {bien} de {len(redes)}")
			elif x == "controladores":
				r = subprocess.run(["pnputil.exe", "/add-driver", str(raiz / nombre / "*.inf"), "/subdirs", "/install"], capture_output=True, creationflags=SIN_VENTANA, timeout=3600)
				log.info("pnputil: %s\n%s", r.returncode, r.stdout.decode("oem", "replace")[-3000:])
				if r.returncode not in (0, 259, 3010, 1641):            # 259: ya estaban
					raise OSError("Windows no ha querido instalar alguno. Los demás están puestos")
				o.hecho(nombre)
		except (OSError, ValueError, subprocess.SubprocessError) as e:
			log.exception("Devolver %s", x)
			o.fallo(f"{nombre}: {e}")


def es_de_red(carpeta: str) -> bool:
	"""Un proceso con permisos de administrador no ve las unidades de red de quien lo abrió."""
	return carpeta.startswith("\\\\") or k32.GetDriveTypeW(Path(carpeta).anchor) == 4
