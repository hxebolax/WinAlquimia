"""Pruebas de la ventana principal con wx real, SIN mostrarla en pantalla."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
import wx

from app.core.config import Configuracion
from app.core.version import NOMBRE_APLICACION
from app.services.receta import Receta
from app.ui import ventana_principal as vp

from .conftest import procesar_eventos

MENUS_ESPERADOS = ["&Archivo", "&Perfiles", "&Herramientas", "Ay&uda"]
# nombre del elemento → (modificadores, tecla)
ATAJOS_ESPERADOS = {
	"nueva": (wx.ACCEL_CTRL, ord("N")),
	"abrir": (wx.ACCEL_CTRL, ord("O")),
	"guardar": (wx.ACCEL_CTRL, ord("S")),
	"crear": (wx.ACCEL_NORMAL, wx.WXK_F9),
	"resumen": (wx.ACCEL_CTRL, ord("R")),
	"manual": (wx.ACCEL_NORMAL, wx.WXK_F1),
	"teclas": (wx.ACCEL_CTRL, wx.WXK_F1),
	"ayuda_contextual": (wx.ACCEL_CTRL, ord("H")),
}
PALABRAS_EN_INGLES = {"file", "edit", "view", "tools", "help", "open", "exit", "quit", "copy", "select", "about", "options", "refresh"}


@pytest.fixture
def ventana(app_wx):
	marco = vp.VentanaPrincipal(Configuracion())
	yield marco
	if marco:
		marco.salir()
		procesar_eventos(lambda: not marco, 2)


def _elementos(menu: wx.Menu):
	for item in menu.GetMenuItems():
		if not item.IsSeparator():
			yield item


def test_arranca_sin_mostrarse(ventana):
	assert ventana.GetTitle().endswith(NOMBRE_APLICACION)
	assert not ventana.IsShown()
	assert ventana.GetStatusBar() is not None


def test_menus_en_espanol_con_teclas_de_acceso(ventana):
	barra = ventana.GetMenuBar()
	assert [barra.GetMenuLabel(i) for i in range(barra.GetMenuCount())] == MENUS_ESPERADOS
	for i in range(barra.GetMenuCount()):
		letras = []
		for item in _elementos(barra.GetMenu(i)):
			etiqueta = item.GetItemLabel()
			assert "&" in etiqueta, f"«{etiqueta}» no tiene tecla de acceso"
			letras.append(etiqueta[etiqueta.index("&") + 1].lower())
			palabras = {p.lower().strip(".&") for p in item.GetItemLabelText().split()}
			assert not palabras & PALABRAS_EN_INGLES, f"«{etiqueta}» parece estar en inglés"
			assert item.GetHelp(), f"«{etiqueta}» no tiene texto de ayuda"
		assert len(letras) == len(set(letras)), f"teclas de acceso repetidas en {barra.GetMenuLabel(i)}: {letras}"


def test_atajos_de_teclado(ventana):
	for nombre, (modificadores, tecla) in ATAJOS_ESPERADOS.items():
		atajo = ventana.elementos_menu[nombre].GetAccel()
		assert atajo is not None, f"{nombre} no tiene atajo"
		assert (atajo.GetFlags(), atajo.GetKeyCode()) == (modificadores, tecla), nombre
	# Escape nunca cierra la ventana principal: ningún elemento lo usa.
	for item in ventana.elementos_menu.values():
		atajo = item.GetAccel()
		assert atajo is None or atajo.GetKeyCode() != wx.WXK_ESCAPE


def test_cierre_guarda_la_geometria(app_wx, datos_temporales):
	config = Configuracion()
	marco = vp.VentanaPrincipal(config)
	marco.SetSize(wx.Size(640, 480))
	marco._rect_normal = marco.GetRect()
	marco.Close()
	assert procesar_eventos(lambda: not marco), "la ventana debe destruirse"
	guardada = Configuracion()
	assert guardada.obtener("ventana.ancho") == 640
	assert guardada.obtener("ventana.alto") == 480
	assert (datos_temporales / "config" / "config.json").is_file()


def test_posicion_fuera_de_pantalla_se_centra(app_wx):
	config = Configuracion()
	config.establecer("ventana.x", 30000)
	config.establecer("ventana.y", 30000)
	config.establecer("ventana.ancho", 50)  # demasiado pequeña: se usa el tamaño estándar
	marco = vp.VentanaPrincipal(config)
	try:
		assert marco.GetPosition().x != 30000
		assert marco.GetSize().width >= vp.TAMANO_MINIMO[0]
	finally:
		marco.salir()
		procesar_eventos(lambda: not marco)


def test_tarea_en_segundo_plano_vuelve_al_hilo_principal(ventana):
	resultado = {}

	def trabajo(detener):
		return threading.current_thread().name

	def al_terminar(nombre_hilo):
		resultado["hilo_trabajo"] = nombre_hilo
		resultado["hilo_entrega"] = threading.current_thread() is threading.main_thread()

	ventana.ejecutar_en_segundo_plano("prueba", trabajo, al_terminar)
	assert procesar_eventos(lambda: "hilo_entrega" in resultado)
	assert resultado["hilo_trabajo"] == "tarea-prueba"
	assert resultado["hilo_entrega"] is True


def test_ayuda_contextual_sin_ayuda(ventana, monkeypatch):
	mensajes = []
	from app.ui import ventana_principal

	monkeypatch.setattr(ventana_principal, "mostrar_mensaje", lambda padre, texto, *a, **k: mensajes.append(texto))
	monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: None))
	ventana._al_ayuda_contextual(None)
	assert mensajes and "F1" in mensajes[0]


def test_documento_inexistente_avisa(ventana, monkeypatch):
	mensajes = []
	from app.ui import dialogo_texto

	monkeypatch.setattr(dialogo_texto, "mostrar_mensaje", lambda padre, texto, *a, **k: mensajes.append(texto))
	assert dialogo_texto.mostrar_documento(ventana, "no_existe", "Prueba") is False
	assert mensajes and "no_existe" in mensajes[0]


def test_documento_markdown_se_muestra_como_texto(ventana, monkeypatch, datos_temporales):
	mostrados = []
	from app.ui import dialogo_texto

	(datos_temporales / "docs").mkdir(parents=True)
	(datos_temporales / "docs" / "manual.md").write_text("# Manual\n\nHola", encoding="utf-8")
	monkeypatch.setattr(dialogo_texto, "mostrar_texto", lambda padre, titulo, etiqueta, texto, copiable=False: mostrados.append(texto))
	assert dialogo_texto.mostrar_documento(ventana, "manual", "Manual") is True
	assert mostrados == ["# Manual\n\nHola"]
	assert Path(dialogo_texto.buscar_documento("manual")).suffix == ".md"


# ── Lo propio de WinAlquimia ────────────────────────────────────────────────────


def _seccion(ventana, titulo):
	n = next(i for i, s in enumerate(ventana.secciones) if s.titulo == titulo)
	ventana.ensenar(n)
	return ventana.secciones[n]


def test_letras_y_etiquetas_en_todas_las_secciones(ventana):
	from app.ui.accesibilidad import afirmar_teclado_correcto

	for n in range(len(ventana.secciones)):
		ventana.ensenar(n)
		afirmar_teclado_correcto(ventana, teclas_propias=("F6",))


def test_todo_control_tiene_ayuda(ventana):
	def recorrer(w):
		for h in w.GetChildren():
			yield h
			yield from recorrer(h)

	for s in ventana.secciones:
		for c in recorrer(s):
			if c.AcceptsFocusFromKeyboard() and isinstance(c, (wx.TextCtrl, wx.Button, wx.CheckBox, wx.Choice, wx.ListBox, wx.ListCtrl)):
				assert c.GetHelpText(), f"{s.titulo}: {c.GetLabel() or c.GetName()} no tiene ayuda"


def test_marcar_y_buscar(ventana):
	s = _seccion(ventana, "Quitar aplicaciones")
	total = s.lista.GetItemCount()
	s.buscador.SetValue("solitario")
	assert 0 < s.lista.GetItemCount() < total
	s.lista.CheckItem(0, True)
	assert ventana.receta.aplicaciones == ["Microsoft.MicrosoftSolitaireCollection"] and ventana.cambios
	s.buscador.SetValue("")
	assert s.lista.GetItemCount() == total
	n = next(i for i, e in enumerate(s.visibles) if "Solitaire" in e.id)
	assert s.lista.IsItemChecked(n), "la marca sigue ahí al quitar el filtro"
	assert ventana.receta.aplicaciones == ["Microsoft.MicrosoftSolitaireCollection"], "repintar no cambia la receta"
	s.lista.CheckItem(n, False)
	assert ventana.receta.aplicaciones == []


def test_perfil_y_resumen(ventana):
	_seccion(ventana, "Ajustes")
	ventana.poner_perfil("ligero")
	assert "telemetria" in ventana.receta.ajustes
	texto = _seccion(ventana, "Resumen y crear la ISO").resumen.GetValue()
	assert "Reducir la telemetría" in texto and "Avisos:" in texto


def test_lo_analizado_aparece_sin_repetir_el_catalogo(ventana):
	ventana._analisis = {"aplicaciones": ["Microsoft.BingNews", "Contoso.Regalo"], "componentes": ["WMIC~~~~", "Rara.Cosa~~~~0.0.1.0"], "caracteristicas": {"NetFx3": False, "Otra": True}}
	assert [e.id for e in ventana.elementos_analizados("aplicaciones")] == ["=Contoso.Regalo"]
	assert [e.id for e in ventana.elementos_analizados("componentes")] == ["=Rara.Cosa~~~~0.0.1.0"]
	assert [e.id for e in ventana.elementos_analizados("caracteristicas")] == ["=-Otra"]


def test_borrar_disco_se_pregunta(ventana, monkeypatch):
	from app.ui import accesibilidad

	s = _seccion(ventana, "Instalación automática")
	ventana.receta.instalacion.activa = True
	s.cargar()
	for respuesta, queda in ((wx.ID_NO, False), (wx.ID_YES, True)):
		monkeypatch.setattr(accesibilidad, "confirmar", lambda *a, r=respuesta, **k: r)
		s.disco.SetValue(True)
		s._al_disco(None)
		assert ventana.receta.instalacion.borrar_disco is queda and s.disco.GetValue() is queda


def test_guardar_y_abrir_receta(ventana, tmp_path):
	ventana.poner_perfil("limpio")
	ventana.archivo, ventana.contrasena = str(tmp_path / "x.alquimia"), "secreta"
	assert ventana._al_guardar(None) and not ventana.cambios
	assert "secreta" not in (tmp_path / "x.alquimia").read_text(encoding="utf-8")
	hecho = ventana.receta.a_dict()
	ventana._poner_receta(Receta(), "")
	ventana.abrir_receta(tmp_path / "x.alquimia")
	assert ventana.receta.a_dict() == hecho


def test_crear_sin_origen_avisa(ventana, monkeypatch):
	avisos = []
	monkeypatch.setattr(vp, "mostrar_error", lambda _p, texto, *_a: avisos.append(texto))
	ventana.crear()
	assert "Falta elegir la ISO" in avisos[0]


def test_dialogo_de_progreso(ventana, tmp_path):
	from app.ui.accesibilidad import afirmar_teclado_correcto
	from app.ui.progreso import DialogoProgreso

	class TrabajoFalso:
		def vivo(self):
			return True

		def novedades(self):
			return []

	d = DialogoProgreso(ventana, "Crear la ISO", TrabajoFalso())
	afirmar_teclado_correcto(d)
	d.atender({"paso": 1, "pasos": 3, "texto": "Copiando"})
	d.atender({"avance": 0.5})
	d.atender({"fin": "bien", "informe": [], "fallidos": []})
	assert "50 %" in d.GetTitle() and "Paso 1 de 3: Copiando." in d.estado.GetValue() and d.resultado["fin"] == "bien"
	d._reloj.Stop()
	d.Destroy()


def test_cerrar_con_cambios_pregunta(ventana, monkeypatch):
	ventana.marcar_cambio()
	monkeypatch.setattr(vp, "confirmar", lambda *a, **k: wx.ID_CANCEL)
	ventana.Close()
	procesar_eventos(segundos=0.2)
	assert ventana, "Cancelar deja la ventana abierta"
	ventana.cambios = False


def test_intro_hace_la_accion(ventana, monkeypatch):
	"""Con EVT_KEY_DOWN el Intro no llegaba: Windows lo reserva para el botón por defecto, aunque no haya ninguno."""
	from app.ui import escritorio

	def intro(control):
		e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
		e.SetEventObject(control)
		e.SetKeyCode(wx.WXK_RETURN)
		control.GetEventHandler().ProcessEvent(e)

	hecho = []
	for s in ventana.secciones:
		if hasattr(s, "acciones"):
			monkeypatch.setattr(s, "_hacer", lambda t=s.titulo: hecho.append(t))
			intro(s.acciones)
	assert hecho == ["Imágenes de Windows", "Este Windows"]
	monkeypatch.setattr(escritorio.Escritorio, "RegisterHotKey", lambda *_a: True)
	e = escritorio.Escritorio()
	monkeypatch.setattr(e, "_suite", lambda: hecho.append("suite"))
	intro(e.lista)
	e.Destroy()
	assert hecho[-1] == "suite"
