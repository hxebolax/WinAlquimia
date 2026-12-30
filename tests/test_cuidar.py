"""Reparar, limpiar, rescatar, copiar y mirar el equipo. Nada de esto toca el Windows de verdad: archivos temporales y respuestas de mentira."""
from __future__ import annotations

import json
import os
import sqlite3
import struct
import subprocess
import time
import winreg

import pytest

from app.services import catalogo, copia, equipo, inicio, iso, mantenimiento, programas, rescate, tareas, vivo
from app.services.obrero import Obrero

listar_inicio, estado_de_verdad = inicio.listar, equipo.estado          # antes de que conftest los sustituya


@pytest.fixture
def obrero(tmp_path):
	def crear(datos):
		o = Obrero({"datos": datos, "trabajo": str(tmp_path / "trabajo"), "progreso": str(tmp_path / "p.jsonl"), "cancelar": str(tmp_path / "parar")})
		o.trabajo.mkdir(parents=True)
		return o
	return crear


def envejecer(ruta, dias):
	t = time.time() - dias * 86400
	os.utime(ruta, (t, t))


# ── Limpiar ──────────────────────────────────────────────────────────────────
def test_vaciar_respeta_lo_reciente_y_no_entra_en_enlaces(tmp_path, monkeypatch):
	fuera, dentro = tmp_path / "fuera", tmp_path / "temp"
	(dentro / "vieja").mkdir(parents=True)
	fuera.mkdir()
	(fuera / "mio.txt").write_text("no se toca")
	for n in ("viejo.tmp", "nuevo.tmp", "vieja/a.tmp"):
		(dentro / n).write_text("x")
	import _winapi
	_winapi.CreateJunction(str(fuera), str(dentro / "enlace"))
	for n in ("viejo.tmp", "vieja/a.tmp", "vieja"):
		envejecer(dentro / n, 30)
	monkeypatch.setattr(mantenimiento, "_reciente", lambda s: s.st_mtime > time.time() - mantenimiento.VIEJO)      # recién creados lo son todos
	assert mantenimiento.pesar(dentro, True)[0] == 2 and mantenimiento.pesar(dentro)[0] == 3
	assert mantenimiento.vaciar(dentro, True) == 0
	assert [p.name for p in dentro.iterdir()] == ["nuevo.tmp"]
	assert (fuera / "mio.txt").read_text() == "no se toca"


def test_lo_recien_creado_es_reciente_aunque_tenga_fecha_vieja(tmp_path):
	p = tmp_path / "copiado.dll"
	p.write_text("x")
	envejecer(p, 400)
	assert mantenimiento._reciente(p.stat())


def test_solo_se_limpian_carpetas_de_temporales(tmp_path):
	(tmp_path / "Documentos").mkdir()
	(tmp_path / "Temp").mkdir()
	assert tmp_path / "Documentos" not in mantenimiento.carpetas("temporales", str(tmp_path / "Documentos"), "")
	assert tmp_path / "Temp" in mantenimiento.carpetas("temporales", str(tmp_path / "Temp"), "")
	assert mantenimiento.carpetas("papelera", "", "") == [] == mantenimiento.carpetas("papelera", "", r"..\Users")


def test_cada_tarea_sabe_hacerse_y_lo_recomendado_no_quita_nada():
	assert all((t.id in mantenimiento.HACER) or t.tipo == "Limpiar" for t in mantenimiento.TAREAS)
	assert not [t.id for t in mantenimiento.TAREAS if t.de_siempre and t.ojo]
	assert set(rescate.HACER) == {t.id for t in rescate.TAREAS}


def test_una_que_falla_no_para_las_demas_y_dice_por_que(obrero, monkeypatch):
	def mal(_o):
		raise OSError("No hay red")
	monkeypatch.setattr(mantenimiento, "HACER", {"hora": mal, "wmi": lambda o: o.hecho("bien")})
	o = obrero({"elegidas": ["hora", "wmi"]})
	mantenimiento.ejecutar(o)
	assert o.fallidos == ["Poner en hora el reloj: no hay red"] and o.informe == ["bien"]


def test_registro_de_sfc():
	texto = r"""2026-12-30 09:00:00, Info                  CSI    00000001 [SR] Cannot repair member file [l:9]'viejo.dll' of Algo
2026-12-30 10:00:01, Info                  CSI    00000002 [SR] Cannot repair member file [l:11]'notepad.exe' of Microsoft-Windows-Notepad, version 10.0
2026-12-30 10:00:02, Info                  CSI    00000003 [SR] Repairing corrupted file \??\C:\WINDOWS\System32\notepad.exe from store
2026-12-30 10:00:02, Info                  CSI    00000004 [SR] Cannot repair member file [l:9]'otro1.dll' of Cosa, version 10.0
2026-12-30 10:00:03, Info                  CSI    00000005 [SR] Verify complete
"""
	bien, mal = mantenimiento.leer_cbs(texto, "2026-12-30 10:00:00")
	assert bien == ["notepad.exe"] and mal == ["otro1.dll"]


def test_la_hora_no_miente_sin_red(obrero, monkeypatch):
	def sin_red():
		raise TimeoutError
	monkeypatch.setattr(mantenimiento, "desfase", sin_red)
	o = obrero({"elegidas": ["hora"]})
	mantenimiento.ejecutar(o)
	assert not o.informe and "no contesta" in o.fallidos[0]
	respuestas = [40.0, 0.1]
	monkeypatch.setattr(mantenimiento, "desfase", lambda: respuestas.pop(0))
	monkeypatch.setattr(mantenimiento, "_net", lambda *_a: None)
	monkeypatch.setattr(vivo, "_orden", lambda *_a, **_k: "")
	mantenimiento.ejecutar(o)
	assert o.informe == ["Reloj en hora"]


def test_texto_de_las_herramientas():
	assert mantenimiento._texto("Protección".encode("utf-16-le")) == "Protección"
	assert mantenimiento._texto("Protección".encode("oem")) == "Protección"


# ── Rescate ──────────────────────────────────────────────────────────────────
def distribucion(estilo, partes):
	d = struct.pack("<II", estilo, len(partes)) + bytes(40)
	for numero, inicio_, tam, que in partes:
		d += struct.pack("<IIqqI", estilo, 0, inicio_, tam, numero) + bytes(4) + (que if estilo else bytes([7, que]) + bytes(14)) + bytes(96)
	return d


def test_particion_de_arranque():
	gpt = rescate.entender_particiones(1, distribucion(1, [(1, 1048576, 100 << 20, rescate.EFI), (2, 105906176, 50 << 30, bytes(16)), (0, 0, 0, bytes(16))]))
	assert [(p.numero, p.arranque, p.gpt) for p in gpt] == [(1, True, True), (2, False, True)]
	mbr = rescate.entender_particiones(0, distribucion(0, [(1, 1048576, 100 << 20, 1), (2, 105906176, 50 << 30, 0)]))
	assert [(p.numero, p.arranque, p.gpt) for p in mbr] == [(1, True, False), (2, False, False)]


def test_la_actualizacion_que_venia_con_windows(obrero):
	paquete = "Package Identity : Package_for_RollupFix~31bf3856ad364e35~amd64~~26200.8037.1.1\nState : Installed\n"

	def dism(*x):
		if "/Get-Packages" in x:
			return paquete
		raise OSError("DISM, código 0x800f0825. Error")
	o = obrero({})
	o.dism = dism
	w = rescate.Instalado("Q:", "Windows 11 Pro", 1, False)
	mantenimiento.hacer_una(o, rescate.TAREAS[2], lambda: rescate._ultima(o, w))
	assert "no se puede quitar" in o.fallidos[0]

	def falla():
		raise OSError("DISM, código 5")
	mantenimiento.hacer_una(o, rescate.TAREAS[2], falla)
	assert o.fallidos[1].endswith(": DISM, código 5")


def test_sfc_de_un_windows_apagado_no_lleva_fechas():
	texto = "\n".join([
		"000058c1 Hashes for file member [l:11]'notepad.exe' do not match.",
		r"000058c2 [SR] Repairing file \??\X:\Windows\System32\\notepad.exe from store",
		"000058c5 [SR] Repairing 1 components", "000058ca [SR] Repair complete"])
	assert mantenimiento.leer_cbs(texto, "2026-12-30 17:21:55") == (["notepad.exe"], [])


def test_la_clave_de_bitlocker_no_llega_al_registro(obrero, monkeypatch, caplog):
	from app.services import tareas
	clave = "-".join(["000011"] * 8)

	def colgado(orden, **_k):
		raise subprocess.TimeoutExpired(orden, 120)
	monkeypatch.setattr(tareas, "_administrador", lambda _o: None)
	monkeypatch.setattr(rescate.subprocess, "run", colgado)
	with pytest.raises(tareas.Fallo) as e:
		rescate.desbloquear(obrero({"letra": "Q:", "clave": clave}))
	assert clave not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__ and clave not in caplog.text


def test_no_se_deshace_una_instalacion_sin_acabar(obrero, monkeypatch, tmp_path):
	from app.services import colmena
	estado = ["IMAGE_STATE_SPECIALIZE_RESEAL_TO_OOBE"]

	class Falsa:
		def __init__(self, _ruta):
			if not estado:
				raise OSError
		def __enter__(self):
			return self
		def __exit__(self, *_e):
			pass
		def texto(self, _clave, _valor):
			return estado[0]
	monkeypatch.setattr(colmena, "Colmena", Falsa)
	ordenes = []
	o = obrero({})
	o.dism = lambda *x: ordenes.append(x) or ""
	w = rescate.Instalado("Q:", "Windows 11 Pro", 1, False)
	with pytest.raises(OSError, match="terminar de instalarse"):
		rescate._pendientes(o, w)
	assert not ordenes
	estado[0] = "IMAGE_STATE_COMPLETE"
	rescate._pendientes(o, w)
	estado.clear()                                          # con el registro roto se intenta igual
	rescate._pendientes(o, w)
	assert len(ordenes) == 2


def test_ultima_actualizacion_mensual():
	def p(version, estado):
		return f"Package Identity : Package_for_RollupFix~31bf3856ad364e35~amd64~~{version}\nState : {estado}\nRelease Type : Security Update\n\n"
	texto = p("26100.1742.1.10", "Superseded") + p("26100.9999.1.1", "Installed") + p("26100.10001.1.3", "Installed") + p("26100.20000.1.1", "Staged")
	assert rescate.ultima_acumulativa(texto).endswith("~~26100.10001.1.3")
	assert rescate.ultima_acumulativa("nada") == ""


def test_clave_de_bitlocker():
	buena = "-".join(["111111", "222222", "333333", "444444", "555555", "000011", "000022", "000000"])
	assert rescate.normalizar(buena.replace("-", " ")) == buena
	assert not rescate.normalizar(buena[:-1] + "1") and not rescate.normalizar("123") and not rescate.normalizar(buena + "-111111")


def test_no_se_repara_si_el_disco_ha_cambiado(obrero, monkeypatch):
	monkeypatch.setattr(tareas, "_administrador", lambda _o: None)
	monkeypatch.setattr(rescate, "instalados", lambda: [rescate.Instalado("X:", "Windows 11 Pro", 5)])
	monkeypatch.setattr(rescate, "marca", lambda _l: [1, 5, 0])
	monkeypatch.setattr(rescate, "HACER", {"disco": lambda *_a: pytest.fail("no tenía que tocar nada")})
	with pytest.raises(tareas.Fallo):
		rescate.ejecutar(obrero({"elegidas": ["disco"], "letra": "X:", "marca": [2, 5, 0]}))


# ── Lo que arranca ───────────────────────────────────────────────────────────
@pytest.fixture
def registro():
	ruta = r"Software\WinAlquimiaPruebas"
	yield ruta
	from app.services import registro_windows as rw
	rw.borrar_clave("USUARIO", ruta, lambda _c: (winreg.HKEY_CURRENT_USER, ""))


def test_encender_y_apagar(registro):
	e = {"nombre": "Algo", "colmena": "USUARIO", "clave": registro + r"\Run", "valor": "Algo", "tienda": False}
	apagada = inicio.cambio(e, False)
	assert apagada["tipo"] == "REG_BINARY" and len(apagada["dato"]) == 24 and apagada["dato"].startswith("03000000")
	assert inicio.cambio(e, True)["dato"] == "02" + "0" * 22
	assert inicio.cambio(e | {"tienda": True}, False)["dato"] == 1
	abrir, diario = vivo.abrir_vivo(""), vivo.Diario("", "prueba")
	assert inicio._encendida(winreg.HKEY_CURRENT_USER, e["clave"], "Algo")
	inicio._uno(e | {"activar": False}, abrir, diario)
	assert not inicio._encendida(winreg.HKEY_CURRENT_USER, e["clave"], "Algo")
	assert diario.datos["registro"] == [["USUARIO", e["clave"], "Algo", None]]


def test_carpetas_de_inicio(tmp_path):
	(tmp_path / "mia").mkdir()
	(tmp_path / "mia" / "Mi programa.lnk").write_text("")
	(tmp_path / "mia" / "desktop.ini").write_text("")
	hay = listar_inicio((str(tmp_path / "mia"), str(tmp_path / "no")))
	e = next(x for x in hay if x.orden.startswith(str(tmp_path)))
	assert (e.nombre, e.valor, e.activa, e.admin) == ("Mi programa", "Mi programa.lnk", True, False)
	assert not [x for x in hay if "desktop" in x.nombre.lower() and x.orden.startswith(str(tmp_path))]


# ── Programas ────────────────────────────────────────────────────────────────
TABLA = """\r   - \r                                                                       \rNombre                Id                  Versión   Disponible Origen
---------------------------------------------------------------------
7-Zip 26.03 (x64)     7zip.7zip           26.03     26.07      winget
Programa propio       ARP\\User\\X64\\Algo   0.5.0
微信 WeChat           Tencent.WeChat      3.9                  winget
Bloc de notas         MSIX\\Microsoft.X    11.0

Hay 1 actualizaciones disponibles.
"""


def test_tabla_de_winget():
	hay = programas.entender_tabla(TABLA)
	assert [(p.nombre, p.id, p.version, p.nueva, p.origen) for p in hay[:3]] == [
		("7-Zip 26.03 (x64)", "7zip.7zip", "26.03", "26.07", "winget"), ("Programa propio", r"ARP\User\X64\Algo", "0.5.0", "", ""), ("微信 WeChat", "Tencent.WeChat", "3.9", "", "winget")]
	assert len(hay) == 4 and hay[0].se_actualiza and not hay[1].se_actualiza
	assert programas.entender_tabla("algo raro") == []


def test_actualizar_cuenta_cada_fallo(obrero, monkeypatch):
	class R:
		stdout = b""
	ordenes = []

	def corre(orden, **_k):
		ordenes.append(orden)
		r = R()
		r.returncode = 0 if orden[3] == "uno" else 0x8A150101 - (1 << 32)
		return r
	monkeypatch.setattr(programas.subprocess, "run", corre)
	o = obrero({"que": "actualizar", "programas": [["uno", "Uno"], ["dos", "Dos"]]})
	programas.hacer(o)
	assert o.informe == ["Uno: actualizado"] and o.fallidos == ["Dos: está abierto. Ciérralo y prueba otra vez"]
	assert ordenes[0][:4] == ["winget.exe", "upgrade", "--id", "uno"]


# ── Copia ────────────────────────────────────────────────────────────────────
def test_copia_ida_y_vuelta(tmp_path, obrero):
	casa, copia_, nueva = tmp_path / "casa", tmp_path / "copia", tmp_path / "nueva"
	(casa / "sub").mkdir(parents=True)
	(casa / "a.txt").write_text("a")
	(casa / "sub" / "b.txt").write_text("b")
	(casa / "desktop.ini").write_text("no")
	envejecer(casa / "a.txt", 10)
	datos = {"destino": str(copia_), "elegidas": ["documentos", "marcadores"], "rutas": {"documentos": str(casa)}, "marcadores": {"Edge": [("Barra", [("NV <Access>", "https://www.nvaccess.org/?a=1&b=2")])]}}
	o = obrero(datos)
	copia.guardar(o)
	assert not o.fallidos and (copia_ / "Documentos" / "sub" / "b.txt").read_text() == "b"
	assert not (copia_ / "Documentos" / "desktop.ini").exists()
	pagina = (copia_ / "Marcadores de los navegadores" / "Edge.html").read_text("utf-8")
	assert "NV &lt;Access&gt;" in pagina and "a=1&amp;b=2" in pagina and "<H3>Barra</H3>" in pagina
	assert copia.leer(copia_)[1] == ["documentos", "marcadores"]
	# Al devolver: lo más nuevo del equipo se queda, lo que falta vuelve
	nueva.mkdir()
	(nueva / "a.txt").write_text("más nuevo")
	o.datos = {"origen": str(copia_), "elegidas": ["documentos"], "rutas": {"documentos": str(nueva)}}
	copia.devolver(o)
	assert (nueva / "a.txt").read_text() == "más nuevo" and (nueva / "sub" / "b.txt").read_text() == "b"
	assert not list(copia_.rglob("*.copiando")) + list(nueva.rglob("*.copiando"))


def test_copia_rutas_muy_largas(tmp_path):
	larga = tmp_path / "casa" / ("a" * 100) / ("b" * 100) / ("c" * 100)
	os.makedirs(copia._larga(larga))
	with open(copia._larga(larga / "ñandú.txt"), "w") as f:
		f.write("x")
	assert copia.copiar(tmp_path / "casa", tmp_path / "copia", lambda _n: None, lambda: False) == (1, 0, [])
	assert os.path.exists(copia._larga(tmp_path / "copia" / larga.relative_to(tmp_path / "casa") / "ñandú.txt"))
	assert copia._corta(copia._larga(r"\\nas\cosas\a")) == r"\\nas\cosas\a" and copia._larga(r"\\nas\cosas\a") == r"\\?\UNC\nas\cosas\a"


def test_copia_cancelada_no_deja_medio_archivo(tmp_path):
	casa = tmp_path / "casa"
	casa.mkdir()
	(casa / "a.bin").write_bytes(bytes(copia.TROZO * 2))
	llamadas = []

	def cancelar():
		llamadas.append(1)
		return len(llamadas) > 2
	with pytest.raises(iso.Cancelado):
		copia.copiar(casa, tmp_path / "copia", lambda _n: None, cancelar)
	assert not [p for p in (tmp_path / "copia").rglob("*") if p.is_file()]


def test_no_es_una_copia(tmp_path):
	assert copia.leer(tmp_path) is None
	(tmp_path / copia.INDICE).write_text(json.dumps({"fecha": "hoy", "partes": ["documentos", "../../algo"]}))
	assert copia.leer(tmp_path) == ("hoy", [])                       # ni lo que no se conoce ni lo que no está


def test_marcadores(tmp_path, monkeypatch):
	monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "l"))
	monkeypatch.setenv("APPDATA", str(tmp_path / "r"))
	b = tmp_path / "l" / "Google" / "Chrome" / "User Data" / "Default"
	b.mkdir(parents=True)
	(b / "Bookmarks").write_text(json.dumps({"roots": {"bookmark_bar": {"type": "folder", "name": "Barra", "children": [{"type": "url", "name": "Uno", "url": "https://uno.es"}]}, "other": {"type": "folder", "name": "Otros", "children": []}}}), encoding="utf-8")
	f = tmp_path / "r" / "Mozilla" / "Firefox" / "Profiles" / "x.default"
	f.mkdir(parents=True)
	c = sqlite3.connect(f / "places.sqlite")
	c.executescript("""CREATE TABLE moz_places(id INTEGER, url TEXT); CREATE TABLE moz_bookmarks(id INTEGER, type INTEGER, fk INTEGER, parent INTEGER, position INTEGER, title TEXT);
		INSERT INTO moz_places VALUES(1,'https://dos.es'),(2,'place:sort=8'); INSERT INTO moz_bookmarks VALUES(1,2,NULL,0,0,''),(2,2,NULL,1,0,'menu'),(3,1,1,2,0,'Dos'),(4,1,2,2,1,'Recientes'),(5,2,NULL,1,1,'tags'),(6,1,1,5,0,'x')""")
	c.close()
	assert copia.marcadores() == {"Chrome": [("Barra", [("Uno", "https://uno.es")])], "Firefox": [("Menú", [("Dos", "https://dos.es")])]}


# ── Mirar el equipo ──────────────────────────────────────────────────────────
def test_estado_distingue_lo_que_no_se_puede_saber(registro, monkeypatch):
	monkeypatch.setattr(equipo.devueltos, "_aplicaciones", lambda: set())
	monkeypatch.setattr(equipo.devueltos, "_caracteristicas", lambda: {})
	monkeypatch.setattr(equipo.tareas_programadas, "listar", lambda: {})
	def abrir(colmena):
		return winreg.HKEY_CURRENT_USER, f"{registro}\\{colmena}"
	a = next(x for x in catalogo.elementos("ajustes") if x.datos["registro"] and not x.datos["borrar_claves"])
	assert estado_de_verdad("", abrir)["ajustes", a.id] == (False, "Sin poner")
	from app.services import registro_windows as rw
	for c in a.datos["registro"]:
		rw.escribir(c, abrir)
	r = estado_de_verdad("", abrir)
	assert r["ajustes", a.id] == (True, "Ya está puesto")
	solo_orden = [x.id for x in catalogo.elementos("ajustes") if not x.datos["registro"] and not x.datos["borrar_claves"]]
	assert solo_orden and not [x for x in solo_orden if ("ajustes", x) in r]


def test_informe_avisa_de_lo_importante():
	d = {k: [] for k in equipo.PREGUNTAS}
	assert "Nada. Todo está bien" in equipo.redactar(d, {})
	d |= {"discos": [{"FriendlyName": "Viejo", "Size": 10 ** 12, "Salud": "Warning", "Tipo": "HDD"}], "unidades": [{"DriveLetter": "C", "Size": 100, "SizeRemaining": 5}],
		  "fallan": [{"Name": "Wifi", "ConfigManagerErrorCode": 28}, {"Name": "Apagado", "ConfigManagerErrorCode": 22}], "cierres": [{"Id": 1001, "Cuando": "01/12/2026"}, {"Id": 41}, {"Id": 41}],
		  "bateria": [{"EstimatedChargeRemaining": 80, "De": 50000, "Ahora": 20000}]}
	arriba = equipo.redactar(d, {"reiniciar": True}).split("\n\n")[0]
	for x in ("Viejo", "10 % libre", "Wifi: no tiene controlador", "azules en los últimos 30 días: 1", "de golpe 1", "batería", "reinicies"):
		assert x in arriba
	assert "Apagado" not in arriba


def test_pausar_se_puede_reanudar(obrero, registro, monkeypatch):
	monkeypatch.setattr(mantenimiento, "AJUSTES_WU", "x")
	puestos = {}
	from app.services import registro_windows as rw
	monkeypatch.setattr(rw, "_poner", lambda _r, _ruta, v, _t, d: puestos.__setitem__(v, d))
	monkeypatch.setattr(rw, "quitar_valor", lambda _r, _ruta, v: puestos.pop(v))
	mantenimiento.pausar(obrero({"dias": 7}))
	assert len(puestos) == 6 and puestos["PauseUpdatesExpiryTime"] > puestos["PauseUpdatesStartTime"]
	mantenimiento.pausar(type("O", (), {"datos": {"dias": 0}, "paso": lambda *_a: None, "hecho": lambda *_a: None})())
	assert not puestos


# ── La ventana ───────────────────────────────────────────────────────────────
@pytest.fixture
def ventana(app_wx, tmp_path):
	from app.core.config import Configuracion
	from app.ui.ventana_principal import VentanaPrincipal
	v = VentanaPrincipal(Configuracion(tmp_path / "c.json"))
	yield v
	v._saliendo = True
	v.Destroy()


def seccion(ventana, clase):
	return next(s for s in ventana.secciones if isinstance(s, clase))


def test_reparar_pregunta_y_manda_lo_marcado(ventana, monkeypatch):
	import wx

	from app.ui import mantener
	s, dicho, hecho = seccion(ventana, mantener.Reparar), [], []
	monkeypatch.setattr(mantener, "confirmar", lambda _v, texto, *_a, **_k: dicho.append(texto) or wx.ID_YES)
	monkeypatch.setattr(ventana, "hacer", lambda *a, **k: hecho.append((a, k)))
	s.cargar()
	s._poner_marcas({"anterior", "red"}, "")
	s._hacer()
	assert "Cuidado: ya no podrás volver" in dicho[0]
	assert hecho[0][0][2]["elegidas"] == ["red", "anterior"] and hecho[0][1] == {"elevar": True}


def test_nvda_no_se_actualiza_a_si_mismo(ventana, monkeypatch):
	import wx

	from app.ui import mantener
	s, dicho, hecho = seccion(ventana, mantener.ProgramasDelEquipo), [], []
	monkeypatch.setattr(mantener, "confirmar", lambda _v, texto, *_a, **_k: dicho.append(texto) or wx.ID_YES)
	monkeypatch.setattr(ventana, "hacer", lambda *a, **k: hecho.append(a[2]["programas"]))
	s.hay = {i: programas.Programa(i, n, "1", "2", "winget") for i, n in (("NVAccess.NVDA", "NVDA"), ("7zip.7zip", "7-Zip"))}
	s._mostrar()
	s._marcar_nuevos()
	assert s.marcas == {"7zip.7zip"}
	s.marcas.add("NVAccess.NVDA")
	s._hacer("actualizar")
	assert hecho == [[["7zip.7zip", "7-Zip"]]] and "menú Ayuda" in dicho[0]


def test_buscar_no_pierde_las_marcas(ventana):
	from app.ui import mantener
	s = seccion(ventana, mantener.ProgramasDelEquipo)
	s.hay = {i: programas.Programa(i, i, "1", "", "winget") for i in ("uno", "dos")}
	s._mostrar()
	s._poner_marcas({"uno"}, "")
	s.buscador.SetValue("dos")
	assert s.ids == ["dos"] and s.marcas == {"uno"}
	s.buscador.SetValue("")
	assert s.lista.filas_marcadas() == [s.ids.index("uno")]


def test_copia_dentro_de_si_misma_no(ventana, monkeypatch, tmp_path):
	from app.ui import mantener
	s, dicho = seccion(ventana, mantener.AntesDeFormatear), []
	s.partes, s.marcas = {"documentos": 1}, {"documentos"}
	monkeypatch.setattr(copia, "rutas", lambda: {"documentos": str(tmp_path)})
	monkeypatch.setattr(s, "abrir_carpeta", lambda _t: str(tmp_path / "dentro"))
	monkeypatch.setattr(mantener, "mostrar_error", lambda _v, texto, *_a: dicho.append(texto))
	monkeypatch.setattr(ventana, "hacer", lambda *_a, **_k: pytest.fail("no tenía que empezar"))
	s._guardar()
	assert "dentro de Documentos" in dicho[0]


def test_en_windows_pe_solo_sale_el_rescate(app_wx, tmp_path, monkeypatch):
	from app.core.config import Configuracion
	from app.ui import mantener
	from app.ui.ventana_principal import VentanaPrincipal
	monkeypatch.setattr(tareas, "_es_pe", lambda: True)
	monkeypatch.setattr("app.ui.ventana_principal._es_pe", lambda: True)
	v = VentanaPrincipal(Configuracion(tmp_path / "c.json"))
	try:
		assert [type(s) for s in v.secciones if type(s).__module__ == mantener.__name__] == [mantener.Rescate]
		assert [a.clave for a in v.areas] == ["medida", "rescatar", "imagenes"] and v.area.clave == "rescatar" and isinstance(v.actual, mantener.Rescate)
	finally:
		v._saliendo = True
		v.Destroy()


def test_el_catalogo_dice_como_esta_este_equipo(ventana):
	from app.ui.secciones import DeCatalogo
	s = next(x for x in ventana.secciones if isinstance(x, DeCatalogo) and x.titulo == "Ajustes")
	s.cargar()
	ventana.estado_equipo = {("ajustes", s.visibles[0].id): (True, "Ya está puesto")}
	s.poner_estado_equipo()
	assert s.lista._filas[0][5] == "Ya está puesto" and "En este equipo: ya está puesto." in s.explicacion.GetValue()
