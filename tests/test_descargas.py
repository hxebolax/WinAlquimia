"""Descargar de Microsoft, lo que devuelve Windows, los certificados y actualizar en el sitio. Sin Internet y sin tocar este Windows."""

from __future__ import annotations

import base64
import hashlib
import http.server
import re
import threading
import winreg
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import certificados, descargas, devueltos, imagen, tareas, tareas_programadas, vivo, wim
from app.services.iso import Cancelado
from app.services.obrero import Obrero
from app.services.receta import Receta
from tests.test_motor import colmenas  # noqa: F401


class Servidor:
	"""Sirve ``contenido``. Con ``cortes`` cierra la conexión a la mitad esas veces, y puede no saber seguir por donde iba."""

	def __init__(self, contenido: bytes, cortes: int = 0, sigue: bool = True):
		self.contenido, self.cortes, self.sigue, self.pedidos = contenido, cortes, sigue, []
		yo = self

		class Manejador(http.server.BaseHTTPRequestHandler):
			def do_GET(self):
				rango = self.headers.get("Range")
				yo.pedidos.append(rango)
				desde = int(re.search(r"\d+", rango)[0]) if rango and yo.sigue else 0
				if desde >= len(yo.contenido):
					self.send_error(416)
					return
				resto = yo.contenido[desde:]
				self.send_response(206 if desde else 200)
				self.send_header("Content-Length", str(len(resto)))
				self.end_headers()
				if yo.cortes:
					yo.cortes -= 1
					self.wfile.write(resto[: len(resto) // 2])
					return
				self.wfile.write(resto)

			def log_message(self, *_a):
				pass
		self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
		threading.Thread(target=self.http.serve_forever, daemon=True).start()
		self.url = f"http://127.0.0.1:{self.http.server_address[1]}/archivo.esd"


@pytest.fixture
def servir(monkeypatch):
	monkeypatch.setattr(descargas, "SITIOS", ("127.0.0.1",))
	vivos = []

	def crear(*a, **k):
		vivos.append(Servidor(*a, **k))
		return vivos[-1]
	yield crear
	for s in vivos:
		s.http.shutdown()
		s.http.server_close()


DATOS = bytes(range(256)) * 20000
HUELLA = hashlib.sha256(DATOS).hexdigest()


@pytest.mark.parametrize("sigue", [True, False])
def test_bajar_aguanta_cortes(servir, tmp_path, sigue):
	s, avances = servir(DATOS, 2, sigue), []
	r = descargas.bajar(s.url, tmp_path / "a.esd", HUELLA, total=len(DATOS), avance=avances.append, pausa=0)
	assert r.read_bytes() == DATOS and len(s.pedidos) == 3 and s.pedidos[1] and avances[-1] == 1
	assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["a.esd"]
	descargas.bajar(s.url, tmp_path / "a.esd", HUELLA, total=len(DATOS))
	assert len(s.pedidos) == 3, "si ya está y es bueno, no se vuelve a bajar"


def test_bajar_rechaza_lo_danado_y_cancela(servir, tmp_path):
	s = servir(DATOS)
	with pytest.raises(descargas.ErrorDescarga, match="dañado"):
		descargas.bajar(s.url, tmp_path / "a.esd", "0" * 64, total=len(DATOS))
	assert not [p for p in tmp_path.iterdir() if p.is_file()]
	with pytest.raises(Cancelado):
		descargas.bajar(s.url, tmp_path / "a.esd", HUELLA, total=len(DATOS), cancelar=lambda: True)
	assert not (tmp_path / "a.esd").exists()


def test_bajar_se_rinde_si_siempre_se_corta(servir, tmp_path):
	class Vacio(bytes):
		pass
	s = servir(DATOS, 10 ** 6, False)
	s.contenido = Vacio(b"x")                              # la mitad de un byte es nada: nunca avanza
	with pytest.raises(descargas.ErrorDescarga, match="se corta"):
		descargas.bajar(s.url, tmp_path / "a.esd", HUELLA, total=5, pausa=0)


@pytest.mark.parametrize("url", ["https://ejemplo.invalid/a.esd", "https://microsoft.com.ejemplo.invalid/a", "file:///C:/Windows/win.ini", "https://nomicrosoft.com/a"])
def test_solo_se_baja_de_microsoft(url, tmp_path):
	assert not descargas.de_microsoft(url)
	with pytest.raises(descargas.ErrorDescarga):
		descargas.bajar(url, tmp_path / "a", HUELLA)


def _file(nombre, edicion, url="http://dl.delivery.mp.microsoft.com/x/a.esd", huella="A" * 64):
	return (f"<File><FileName>{nombre}</FileName><LanguageCode>es-es</LanguageCode><Language>Spanish</Language><Edition>{edicion}</Edition>"
			f"<Architecture>x64</Architecture><Size>5219971152</Size><Sha256>{huella}</Sha256><FilePath>{url}</FilePath></File>")


def test_lista_de_imagenes():
	a = "26300.9457.260913-1737.26h2_CLIENTCONSUMER_RET_x64FRE_es-es.esd"
	xml = "<PublishedMedia><Files>" + _file(a, "Core") + _file(a, "Professional") + _file("26300.1.CLIENTBUSINESS_VOL_x64FRE_es-es.esd", "Enterprise") \
		+ _file("..\\malo.esd", "Core") + _file("otro.esd", "Core", "https://ejemplo.invalid/a.esd") + _file("corto.esd", "Core", huella="AB") + "</Files></PublishedMedia>"
	hay = descargas.entender_lista(xml, "26H2")
	assert [(i.nombre, i.compilacion, i.idioma, i.sha256) for i in hay] == [("Windows 11 Home, Pro y Education", "26300.9457", "Español de España", "a" * 64), ("Windows 11 Enterprise", "26300.1", "Español de España", "a" * 64)]
	for mal in ("no es xml", "<!DOCTYPE x [<!ENTITY a 'b'>]><x>&a;</x>"):
		with pytest.raises(descargas.ErrorDescarga):
			descargas.entender_lista(mal, "26H2")


def test_catalogo_de_actualizaciones():
	id_ = "11111111-2222-3333-4444-555555555555"
	pagina = (f'<tr id="{id_}_R0" class="x"><td id="{id_}_C0_R0"></td><td class="y" id="{id_}_C1_R0"><a href="#">\n 2026-12 Cumulative Update &amp; m&#225;s (KB5143899)\n</a></td>'
			  f'<td id="{id_}_C2_R0">Windows 11</td><td id="{id_}_C3_R0">Security Updates</td><td id="{id_}_C4_R0">12/9/2026</td><td id="{id_}_C6_R0"><span id="{id_}_size">1 MB</span><span class="n" id="{id_}_originalSize">1048576</span></td></tr>')
	(a,) = descargas.entender_busqueda(pagina)
	assert (a.titulo, a.kb, a.fecha, a.bytes, a.clase) == ("2026-12 Cumulative Update & más (KB5143899)", "KB5143899", "2026-12-09", 1048576, "Security Updates")
	b64 = base64.b64encode(b"\1" * 32).decode()
	js = "".join(f"downloadInformation[0].files[{n}].url = 'https://catalog.sf.dl.delivery.mp.microsoft.com/a/{x}';downloadInformation[0].files[{n}].sha256 = '{b64}';downloadInformation[0].files[{n}].fileName = '{x}';"
				 for n, x in enumerate(("windows11.0-kb5143899-x64.msu", "windows11.0-kb5043080-x64.msu")))
	r = descargas.entender_archivos(js)
	assert [x.nombre for x in r] == ["windows11.0-kb5143899-x64.msu", "windows11.0-kb5043080-x64.msu"] and r[0].huella == "01" * 32
	assert descargas.principal([Path(x.nombre) for x in r][::-1], a.kb).name == r[0].nombre
	for mal in (js.replace("catalog.sf.dl.delivery.mp.microsoft.com", "ejemplo.invalid"), js.replace(b64, "AAAA"), js.replace("windows11.0-kb5143899-x64.msu", "a.ps1")):
		with pytest.raises(descargas.ErrorDescarga):
			descargas.entender_archivos(mal)


def test_huellas_de_la_pagina():
	assert descargas.entender_huellas(f"<table><tr><td>Espa&ntilde;ol 64-bit</td><td>{'AB' * 32}</td></tr></table>") == {"ab" * 32: "Español 64-bit"}


def _obrero(tmp_path, datos, destino=""):
	(tmp_path / "t").mkdir()
	return Obrero({"receta": {}, "progreso": str(tmp_path / "p.jsonl"), "cancelar": str(tmp_path / "c"), "trabajo": str(tmp_path / "t"), "destino": destino, "datos": datos})


def test_de_un_esd_de_microsoft_a_una_iso(servir, tmp_path, monkeypatch):
	"""La forma de los ESD de Microsoft: 1, los archivos del disco; 2 y 3, el instalador; de la 4 en adelante, Windows."""
	esd = tmp_path / "origen.esd"
	for n in range(1, 6):
		c = tmp_path / f"i{n}"
		if n == 1:
			for x in ("boot/etfsboot.com", "efi/microsoft/boot/efisys.bin", "setup.exe"):
				(c / x).parent.mkdir(parents=True, exist_ok=True)
				(c / x).write_bytes(b"\0" * 4096)
		else:
			(c / "Windows").mkdir(parents=True)
			(c / "Windows" / f"soy{n}.txt").write_text(f"imagen {n}" * 50, encoding="utf-8")
		wim.capturar(str(c), tmp_path / "todo.wim", f"Imagen {n}")
	wim.exportar(tmp_path / "todo.wim", "all", esd)
	datos = esd.read_bytes()
	s = servir(datos)
	i = descargas.Imagen("prueba.esd", "26H2", "26300.1", "es-es", "Español de España", "x64", "Windows 11", "", len(datos), hashlib.sha256(datos).hexdigest(), s.url)
	bajados, iso_ = tmp_path / "bajados", tmp_path / "w.iso"
	bajados.mkdir()
	monkeypatch.setattr(tareas, "GB", 1)
	o = _obrero(tmp_path, {"imagen": i.a_dict(), "carpeta": str(bajados), "conservar": False}, str(iso_))
	visto = {}

	def mira(carpeta, *_a, **_k):
		visto["archivos"] = {p.relative_to(carpeta).as_posix() for p in carpeta.rglob("*") if p.is_file()}
		visto["instala"] = [e.nombre for e in imagen.ediciones(carpeta / "sources" / "install.esd")]
		visto["arranca"] = wim.ejecutar("info", carpeta / "sources" / "boot.wim")
		wim.verificar(carpeta / "sources" / "install.esd")
		iso_.write_bytes(b"iso")
		return 3
	monkeypatch.setattr(tareas.iso, "crear_iso", mira)
	assert o.ejecutar("bajar_windows"), (tmp_path / "p.jsonl").read_text(encoding="utf-8")
	assert visto["archivos"] == {"boot/etfsboot.com", "efi/microsoft/boot/efisys.bin", "setup.exe", "sources/boot.wim", "sources/install.esd"}
	assert visto["instala"] == ["Imagen 4", "Imagen 5"] and re.search(r"Boot Index:\s+2", visto["arranca"])
	assert not list(bajados.iterdir()), "el ESD se borra si no se pide guardarlo"


def test_bajar_actualizaciones_sigue_si_una_falla(servir, tmp_path, monkeypatch):
	s = servir(DATOS)

	def archivos(id_):
		if id_ == "mala":
			raise descargas.ErrorDescarga("no está")
		return [descargas.Archivo("windows11.0-kb1111111-x64.msu", s.url, "sha256", HUELLA), descargas.Archivo("windows11.0-kb2222222-x64.msu", s.url, "sha256", HUELLA)]
	monkeypatch.setattr(descargas, "archivos_de", archivos)
	o = _obrero(tmp_path, {"elegidas": [{"id": "mala", "titulo": "Mala", "kb": "KB3333333"}, {"id": "b", "titulo": "Buena", "kb": "KB1111111"}], "carpeta": str(tmp_path / "act")})
	assert o.ejecutar("bajar_actualizaciones")
	assert o.fallidos == ["Mala"] and "Buena" in o.informe
	assert len(list((tmp_path / "act" / "KB1111111").iterdir())) == 2
	assert "kb1111111" in (tmp_path / "p.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize(("oficial", "dice"), [(True, "Es la original"), (False, "No coincide")])
def test_comprobar_una_iso(tmp_path, monkeypatch, oficial, dice):
	(tmp_path / "a.iso").write_bytes(DATOS)
	monkeypatch.setattr(descargas, "huellas_oficiales", lambda: {HUELLA if oficial else "0" * 64: "Español"})
	o = _obrero(tmp_path, {"archivo": str(tmp_path / "a.iso")})
	assert o.ejecutar("comprobar_iso") and o.informe[0].startswith(dice)


# ── Lo que devuelve Windows ──────────────────────────────────────────────────
def test_comparar_con_lo_aplicado(colmenas, monkeypatch):  # noqa: F811
	r = Receta(aplicaciones=["Microsoft.BingNews", "=Otra.App"], servicios=["DiagTrack"], ajustes=["extensiones"], tareas=["=\\Una\\Tarea", "=\\Otra"], caracteristicas=["WorkFolders-Client"])
	if not r.elegidos("ajustes"):
		r.ajustes = [next(a.id for a in __import__("app.services.catalogo", fromlist=["x"]).elementos("ajustes") if a.datos.get("registro"))]
	monkeypatch.setattr(devueltos, "_aplicaciones", lambda: {"otra.app"})
	monkeypatch.setattr(devueltos, "_caracteristicas", lambda: {"workfolders-client": True})
	monkeypatch.setattr(tareas_programadas, "listar", lambda: {"\\Una\\Tarea": True, "\\Otra": False})
	raiz, base = colmenas("SYSTEM")
	with winreg.CreateKey(raiz, (base + "\\" if base else "") + r"Services\DiagTrack") as k:
		winreg.SetValueEx(k, "Start", 0, winreg.REG_DWORD, 2)
	hay = devueltos.comparar(r, "", colmenas)
	assert {(d.tipo, d.id) for d in hay} == {("Aplicación", "=Otra.App"), ("Servicio", "DiagTrack"), ("Ajuste", r.ajustes[0]), ("Tarea programada", "=\\Una\\Tarea"), ("Característica", "WorkFolders-Client")}
	diario = SimpleNamespace(datos={"registro": [], "claves": []}, apuntar=lambda *_a: None, guardar_clave=lambda *_a: None)
	for c in r.elegidos("ajustes")[0].datos["registro"]:
		vivo.escribir(c, colmenas, diario)
	assert "Ajuste" not in {d.tipo for d in devueltos.comparar(r, "", colmenas)}
	otra = devueltos.receta_de(hay, "x")
	assert otra.aplicaciones == ["=Otra.App"] and otra.tareas == ["=\\Una\\Tarea"] and otra.cambia_windows


def test_recordar_lo_aplicado(monkeypatch):
	monkeypatch.setattr(devueltos, "compilacion", lambda: "26200")
	assert devueltos.aplicada() is None and not devueltos.ha_cambiado()
	devueltos.apuntar(Receta(nombre="Una", ajustes=["a"]), "S-1", "d1.json")
	devueltos.apuntar(Receta(nombre="Dos", ajustes=["a", "b"], tareas=["t"]), "S-1", "d2.json")
	r, sid = devueltos.aplicada()
	assert (r.ajustes, r.tareas, sid) == (["a", "b"], ["t"], "S-1") and not devueltos.ha_cambiado()
	monkeypatch.setattr(devueltos, "compilacion", lambda: "26300")
	assert devueltos.ha_cambiado()
	devueltos.visto()
	assert not devueltos.ha_cambiado() and devueltos.aplicada()
	devueltos.olvidar("d2.json")
	assert devueltos.aplicada()[0].ajustes == ["a"]
	devueltos.olvidar("d1.json")
	assert devueltos.aplicada() is None


def test_tareas_en_vivo_van_y_vuelven(tmp_path, monkeypatch):
	hechas = []
	monkeypatch.setattr(tareas_programadas, "cambiar", lambda ruta, activar: hechas.append((ruta, activar)) or True)
	d = vivo.Diario("", "x", tmp_path)
	for ruta in ("\\Activa", "\\Parada", "\\NoEsta"):
		vivo._tarea(ruta, {"\\activa": True, "\\parada": False}, d)
	d.guardar()
	assert hechas == [("\\Activa", False)]
	o = SimpleNamespace(datos={"diario": str(d.ruta)}, informe=[], paso=lambda _t: None, avance=lambda _f: None, fallo=pytest.fail, hecho=hechas.append)
	vivo.deshacer(o)
	assert hechas[1:] == [("\\Activa", True), "1 cambios devueltos"]


# ── Certificados y actualizar en el sitio ────────────────────────────────────
@pytest.mark.parametrize(("estado", "dice", "no_dice"), [
	(certificados.Estado(False, False), "no le afectan", "Qué hacer"),
	(certificados.Estado(True, True, "Updated", 0, True), "Está listo", "no uses"),
	(certificados.Estado(True, True, "InProgress", 5), "0x00000005", "Está listo"),
	(certificados.Estado(True, True, "NotStarted"), "no uses todavía", "Está listo"),
	(certificados.Estado(True, False, "NotStarted"), "desactivado", "no uses"),
])
def test_certificados(estado, dice, no_dice):
	t = certificados.explicar(estado)
	assert dice in t and no_dice not in t


@pytest.mark.parametrize(("codigo", "respuestas", "bien"), [(0xC1900210, False, True), (0xC1900208, False, False), (0xC1900210, True, False)])
def test_actualizar_en_el_sitio(tmp_path, monkeypatch, codigo, respuestas, bien):
	"""El instalador es de mentira: aquí nunca se lanza el de Windows."""
	from app.services import montar_iso
	disco, lanzados, soltadas = tmp_path / "disco", [], []
	disco.mkdir()
	(disco / "setup.exe").touch()
	if respuestas:
		(disco / "autounattend.xml").touch()

	class Falsa:
		def __init__(self, _iso, queda=False):
			assert queda
			self.raiz = disco

		def soltar(self):
			soltadas.append(1)

		def cerrar(self):
			pass

	class Proceso:
		pid = 0

		def __init__(self, orden, **_k):
			lanzados.append(orden)

		def wait(self, _t):
			return codigo
	monkeypatch.setattr(montar_iso, "Montada", Falsa)
	monkeypatch.setattr(tareas.subprocess, "Popen", Proceso)
	monkeypatch.setattr(tareas, "_administrador", lambda _o: None)
	o = _obrero(tmp_path, {"origen": "x.iso"})
	assert o.ejecutar("sitio") is bien
	assert len(lanzados) == (0 if respuestas else 2 if bien else 1) and bool(soltadas) is not bien
	if lanzados:
		assert lanzados[0][-2:] == ["/compat", "scanonly"] and "/auto" in lanzados[0]
	if bien:
		assert "scanonly" not in lanzados[1]


def test_un_servicio_desactivado_aparte_no_es_un_ajuste_devuelto(colmenas, monkeypatch):  # noqa: F811
	"""«No arranca solo» y «desactivado» se pueden elegir a la vez: gana el segundo, y no es que Windows lo haya cambiado."""
	r = Receta(servicios=["WSAIFabricSvc"], ajustes=["ia_servicio"])
	raiz, base = colmenas("SYSTEM")
	with winreg.CreateKey(raiz, (base + "\\" if base else "") + r"Services\WSAIFabricSvc") as k:
		winreg.SetValueEx(k, "Start", 0, winreg.REG_DWORD, 4)
	assert not devueltos.comparar(r, "", colmenas)
	r.servicios = []
	assert [d.id for d in devueltos.comparar(r, "", colmenas)] == ["ia_servicio"]
