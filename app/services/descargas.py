"""Descargar de Microsoft: Windows 11, sus actualizaciones y las huellas con las que se comprueba una ISO.

Solo se usan los sitios públicos de Microsoft, sin fingir ser un navegador ni saltarse nada:

- Las listas ``products.xml`` que publica en su centro de descargas para la herramienta de creación de medios. Dan un archivo
  ESD por idioma y procesador, con su tamaño y su SHA-256.
- El catálogo de Microsoft Update, que es donde están todas las actualizaciones sueltas.
- La página de descarga de Windows 11, que enseña el SHA-256 de cada ISO.

Los archivos grandes vienen por http desde los servidores de reparto de Microsoft. Por eso ninguno se da por bueno sin
comprobar su huella, que sí ha llegado por https.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from app.services.iso import Cancelado

log = logging.getLogger(__name__)

PAGINA = "https://www.microsoft.com/es-es/software-download/windows11"
CATALOGO = "https://www.catalog.update.microsoft.com/"
# De la más nueva a la más antigua. Cada versión tiene su lista en el centro de descargas (details.aspx?id=108844 y 108396).
VERSIONES = (
	("26H2", "https://download.microsoft.com/download/94d0e279-394d-40cf-a23a-3f466694fe27/products.xml"),
	("25H2", "https://download.microsoft.com/download/eb1cc454-1c9a-4c94-adf8-b30c7f3d03d1/products.xml"),
)
SITIOS = ("microsoft.com", "windowsupdate.com")
MB = 1024 ** 2
TROZO = MB
ESPERA = 30
INTENTOS = 6
IDIOMAS = {
	"es-es": "Español de España", "es-mx": "Español de México", "ar-sa": "Árabe", "bg-bg": "Búlgaro", "cs-cz": "Checo", "da-dk": "Danés", "de-de": "Alemán", "el-gr": "Griego",
	"en-gb": "Inglés del Reino Unido", "en-us": "Inglés de Estados Unidos", "et-ee": "Estonio", "fi-fi": "Finés", "fr-ca": "Francés de Canadá", "fr-fr": "Francés de Francia",
	"he-il": "Hebreo", "hr-hr": "Croata", "hu-hu": "Húngaro", "it-it": "Italiano", "ja-jp": "Japonés", "ko-kr": "Coreano", "lt-lt": "Lituano", "lv-lv": "Letón", "nb-no": "Noruego",
	"nl-nl": "Neerlandés", "pl-pl": "Polaco", "pt-br": "Portugués de Brasil", "pt-pt": "Portugués de Portugal", "ro-ro": "Rumano", "ru-ru": "Ruso", "sk-sk": "Eslovaco", "sl-si": "Esloveno",
	"sr-latn-rs": "Serbio", "sv-se": "Sueco", "th-th": "Tailandés", "tr-tr": "Turco", "uk-ua": "Ucraniano", "zh-cn": "Chino simplificado", "zh-tw": "Chino tradicional",
}
# Qué ediciones trae cada clase de archivo. La lista de Microsoft nombra también ediciones que ya no existen.
CLASES = {
	"CLIENTCONSUMER": ("Windows 11 Home, Pro y Education", "Home, Pro, Education, Pro Education y Pro para estaciones de trabajo, con sus versiones N y Home para un solo idioma"),
	"CLIENTBUSINESS": ("Windows 11 Enterprise", "Enterprise, con licencia por volumen de una empresa"),
	"CLIENTCHINA": ("Windows 11 Home para China", "Home para China"),
}


class ErrorDescarga(Exception):
	"""No se ha podido descargar. El mensaje se enseña tal cual."""


@dataclass(frozen=True)
class Imagen:
	archivo: str
	version: str
	compilacion: str
	codigo: str                            # es-es
	idioma: str
	procesador: str                        # x64 o ARM64
	nombre: str
	ediciones: str
	bytes: int
	sha256: str
	url: str

	def a_dict(self) -> dict:
		return asdict(self)


@dataclass(frozen=True)
class Actualizacion:
	id: str
	titulo: str
	producto: str
	clase: str
	fecha: str                             # aaaa-mm-dd
	bytes: int

	@property
	def kb(self) -> str:
		m = re.search(r"KB\d{6,8}", self.titulo, re.IGNORECASE)
		return m[0].upper() if m else ""


@dataclass(frozen=True)
class Archivo:
	nombre: str
	url: str
	algoritmo: str
	huella: str                            # en hexadecimal


def de_microsoft(url: str) -> bool:
	"""Nada de lo que diga una página nos lleva fuera de Microsoft."""
	p = urllib.parse.urlsplit(url)
	sitio = (p.hostname or "").lower()
	return p.scheme in ("http", "https") and any(sitio == s or sitio.endswith("." + s) for s in SITIOS)


class _SoloMicrosoft(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not de_microsoft(newurl):
			raise ErrorDescarga("La descarga lleva fuera de los servidores de Microsoft. Se ha parado.")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abrir(url: str, datos: bytes | None = None, cabeceras: dict[str, str] | None = None):
	if not de_microsoft(url):
		raise ErrorDescarga("Esa dirección no es de Microsoft.")
	pedido = urllib.request.Request(url, datos, {"User-Agent": "WinAlquimia", "Accept-Language": "en-US,en;q=0.8", **(cabeceras or {})})
	return urllib.request.build_opener(_SoloMicrosoft()).open(pedido, timeout=ESPERA)  # noqa: S310 - solo http y https, comprobado arriba


def _texto(url: str, datos: bytes | None = None, maximo: int = 20 * MB, cabeceras: dict[str, str] | None = None) -> str:
	try:
		with _abrir(url, datos, cabeceras) as r:
			leido = r.read(maximo + 1)
	except (OSError, urllib.error.URLError) as e:
		log.warning("No se pudo leer %s: %s", url.split("?")[0], e)
		raise ErrorDescarga("Microsoft no responde. Comprueba la conexión a Internet y prueba dentro de un rato.") from e
	if len(leido) > maximo:
		raise ErrorDescarga("La respuesta de Microsoft es demasiado grande para lo que se esperaba.")
	return leido.decode("utf-8-sig", "replace")


# ── Windows 11 ───────────────────────────────────────────────────────────────
def entender_lista(xml: str, version: str) -> list[Imagen]:
	"""Las imágenes de un ``products.xml``. El mismo archivo sale una vez por edición: aquí, una sola."""
	if "<!DOCTYPE" in xml[:2000].upper():
		raise ErrorDescarga("La lista de Microsoft no tiene la forma que se esperaba.")
	try:
		raiz = ET.fromstring(xml)
	except ET.ParseError as e:
		raise ErrorDescarga("La lista de Microsoft no se entiende. Puede que la hayan cambiado.") from e
	hay: dict[str, Imagen] = {}
	for f in raiz.iter("File"):
		x = {k: (f.findtext(k) or "").strip() for k in ("FileName", "LanguageCode", "Language", "Architecture", "Size", "Sha256", "FilePath")}
		nombre, codigo = x["FileName"], x["LanguageCode"].lower()
		if nombre in hay or not re.fullmatch(r"[\w.\-]+\.esd", nombre, re.IGNORECASE) or not re.fullmatch(r"[0-9a-fA-F]{64}", x["Sha256"]) or not x["Size"].isdigit() or not de_microsoft(x["FilePath"]):
			continue
		clase = next((v for k, v in CLASES.items() if k in nombre.upper()), ("Windows 11", ""))
		hay[nombre] = Imagen(nombre, version, ".".join(nombre.split(".")[:2]), codigo, IDIOMAS.get(codigo, x["Language"]), x["Architecture"], *clase, int(x["Size"]), x["Sha256"].lower(), x["FilePath"])
	return sorted(hay.values(), key=lambda i: (i.idioma, i.procesador != "x64", i.nombre != CLASES["CLIENTCONSUMER"][0], i.nombre))


def imagenes() -> list[Imagen]:
	"""Todas las que ofrece Microsoft ahora. Si falla una lista, se enseñan las demás."""
	r, error = [], None
	for version, url in VERSIONES:
		try:
			r += entender_lista(_texto(url), version)
		except ErrorDescarga as e:
			error = e
	if not r:
		raise error or ErrorDescarga("Microsoft no ofrece ninguna imagen ahora mismo.")
	return r


def entender_huellas(pagina: str) -> dict[str, str]:
	"""SHA-256 de cada ISO que se puede bajar hoy, con su idioma."""
	return {h.lower(): html.unescape(re.sub(r"<[^>]+>", "", n)).strip() for n, h in re.findall(r"<tr>\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>\s*([0-9A-Fa-f]{64})\s*</td>", pagina, re.DOTALL)}


def huellas_oficiales() -> dict[str, str]:
	r = entender_huellas(_texto(PAGINA, cabeceras={"Accept-Language": "es-ES,es;q=0.9"}))
	if not r:
		raise ErrorDescarga("La página de Microsoft no enseña ahora las huellas de sus ISO.")
	return r


# ── Actualizaciones ──────────────────────────────────────────────────────────
def entender_busqueda(pagina: str) -> list[Actualizacion]:
	r = []
	for id_, fila in re.findall(r'<tr id="([0-9a-fA-F-]{36})_R\d+"[^>]*>(.*?)</tr>', pagina, re.DOTALL):
		def celda(n: int, fila=fila, id_=id_) -> str:
			m = re.search(rf'<td[^>]*id="{id_}_C{n}_R\d+"[^>]*>(.*?)</td>', fila, re.DOTALL)
			return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", m[1])).split()) if m else ""
		peso = re.search(rf'id="{id_}_originalSize"[^>]*>\s*(\d+)', fila)
		fecha = re.fullmatch(r"(\d+)/(\d+)/(\d{4})", celda(4))
		if celda(1):
			r.append(Actualizacion(id_.lower(), celda(1), celda(2), celda(3), f"{fecha[3]}-{int(fecha[1]):02}-{int(fecha[2]):02}" if fecha else celda(4), int(peso[1]) if peso else 0))
	return sorted(r, key=lambda a: a.fecha, reverse=True)


def buscar_actualizaciones(texto: str) -> list[Actualizacion]:
	return entender_busqueda(_texto(CATALOGO + "Search.aspx?" + urllib.parse.urlencode({"q": texto})))


def entender_archivos(pagina: str) -> list[Archivo]:
	campos: dict[str, dict[str, str]] = {}
	for n, campo, valor in re.findall(r"downloadInformation\[0\]\.files\[(\d+)\]\.(url|digest|sha256|fileName)\s*=\s*'([^']*)'", pagina):
		campos.setdefault(n, {})[campo] = valor
	r = []
	for c in campos.values():
		nombre = Path(urllib.parse.unquote(c.get("fileName") or urllib.parse.urlsplit(c.get("url", "")).path)).name
		algoritmo, dato, largo = ("sha256", c["sha256"], 32) if c.get("sha256") else ("sha1", c.get("digest", ""), 20)
		try:
			huella = base64.b64decode(dato, validate=True)
		except ValueError:
			huella = b""
		if not de_microsoft(c.get("url", "")) or not re.fullmatch(r"[\w.\-]+\.(msu|cab|exe|msi)", nombre, re.IGNORECASE) or len(huella) != largo:
			raise ErrorDescarga("El catálogo de Microsoft no da los datos para comprobar esa actualización. No se descarga.")
		r.append(Archivo(nombre, c["url"], algoritmo, huella.hex()))
	return r


def archivos_de(id_: str) -> list[Archivo]:
	"""Los archivos de una actualización. Una acumulativa puede traer varios: los de antes que necesita para instalarse."""
	if not re.fullmatch(r"[0-9a-fA-F-]{36}", id_):
		raise ErrorDescarga("Esa actualización no existe.")
	datos = urllib.parse.urlencode({"updateIDs": json.dumps([{"size": 0, "languages": "", "uidInfo": id_, "updateID": id_}])}).encode()
	r = entender_archivos(_texto(CATALOGO + "DownloadDialog.aspx", datos))
	if not r:
		raise ErrorDescarga("El catálogo de Microsoft no ofrece ningún archivo para esa actualización.")
	return r


def principal(archivos: list[Path], kb: str) -> Path:
	"""El que hay que instalar. DISM encuentra solo los demás si están en su misma carpeta."""
	return next((a for a in archivos if kb and kb.lower() in a.name.lower()), archivos[-1])


# ── Bajar ────────────────────────────────────────────────────────────────────
def huella_de(ruta: Path, algoritmo: str = "sha256", avance: Callable[[float], None] = lambda _f: None, cancelar: Callable[[], bool] = lambda: False) -> str:
	h, total, hecho = hashlib.new(algoritmo), max(1, ruta.stat().st_size), 0
	with ruta.open("rb") as f:
		while trozo := f.read(4 * MB):
			if cancelar():
				raise Cancelado
			h.update(trozo)
			hecho += len(trozo)
			avance(hecho / total)
	return h.hexdigest()


def bajar(url: str, destino: Path, huella: str, algoritmo: str = "sha256", total: int = 0,
		  avance: Callable[[float], None] = lambda _f: None, cancelar: Callable[[], bool] = lambda: False, pausa: float = 3) -> Path:
	"""Baja un archivo y solo le pone su nombre si la huella coincide.

	Lo que se quede a medias se guarda como ``.parcial`` y la próxima vez sigue por donde iba. Si se corta la conexión, se
	reintenta sin avisar: en seis gigas es lo normal.
	"""
	destino = Path(destino)
	if destino.is_file() and huella_de(destino, algoritmo, cancelar=cancelar) == huella:
		return destino
	parcial = destino.with_name(destino.name + ".parcial")
	fallos = 0
	while True:
		tengo = parcial.stat().st_size if parcial.exists() else 0
		if total and tengo >= total:
			break
		try:
			with _abrir(url, cabeceras={"Range": f"bytes={tengo}-"} if tengo else {}) as r:
				if tengo and r.status != 206:             # no sabe seguir por la mitad: se empieza otra vez
					tengo = 0
				entero = total or tengo + int(r.headers.get("Content-Length") or 0)
				with parcial.open("ab" if tengo else "wb") as f:
					while trozo := r.read(TROZO):
						if cancelar():
							raise Cancelado
						f.write(trozo)
						tengo += len(trozo)
						fallos = 0
						if entero:
							avance(tengo / entero)
			if not entero or tengo >= entero:
				break
			raise OSError("la conexión se ha cortado")
		except urllib.error.HTTPError as e:
			if e.code == 416:                             # ya estaba entero, o lo que hay no es de este archivo: lo dirá la huella
				break
			if e.code in (403, 404, 410):
				raise ErrorDescarga("Microsoft ya no ofrece ese archivo. Vuelve a buscar para ver los que hay ahora.") from e
			error: Exception = e
		except OSError as e:
			if e.errno == 28:
				raise ErrorDescarga(f"No queda sitio en {destino.anchor}.") from e
			error = e
		fallos += 1
		log.warning("Descarga cortada (%d): %s", fallos, error)
		if fallos >= INTENTOS:
			raise ErrorDescarga("La conexión se corta una y otra vez. Lo descargado se guarda: al repetirlo seguirá por donde iba.") from error
		for _n in range(int(pausa * fallos * 10)):
			if cancelar():
				raise Cancelado
			time.sleep(.1)
	if huella_de(parcial, algoritmo, cancelar=cancelar) != huella:
		parcial.unlink()
		raise ErrorDescarga(f"{destino.name} ha llegado dañado y se ha borrado. Vuelve a descargarlo.")
	os.replace(parcial, destino)
	return destino
