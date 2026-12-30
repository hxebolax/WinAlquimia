"""Pruebas de los diálogos (se crean sin mostrarse; nunca ShowModal)."""

from __future__ import annotations

import sys
import types

import wx

from app.core.version import APP_VERSION, NOMBRE_APLICACION
from app.ui.acerca_de import texto_acerca_de
from app.ui import dialogo_texto
from app.ui.dialogo_texto import DialogoTexto


def _botones(ventana: wx.Window) -> dict[int, str]:
	return {hijo.GetId(): hijo.GetLabel() for hijo in ventana.GetChildren() if isinstance(hijo, wx.Button)}


def test_dialogo_texto_accesible(app_wx):
	dialogo = DialogoTexto(None, "Título", "&Contenido:", "línea 1\nlínea 2", copiable=True)
	try:
		campo = dialogo.campo
		assert campo.IsMultiLine() and not campo.IsEditable(), "texto largo: multilínea de solo lectura"
		hijos = list(dialogo.GetChildren())
		anterior = hijos[hijos.index(campo) - 1]
		assert isinstance(anterior, wx.StaticText) and anterior.GetLabel() == "&Contenido:"
		botones = _botones(dialogo)
		assert botones[wx.ID_CANCEL] == "C&errar"
		assert "Co&piar al portapapeles" in botones.values()
		assert dialogo.GetEscapeId() == wx.ID_CANCEL
		assert campo.GetInsertionPoint() == 0
	finally:
		dialogo.Destroy()


def test_texto_acerca_de():
	texto = texto_acerca_de()
	assert NOMBRE_APLICACION in texto and APP_VERSION in texto
	assert "Carpeta de datos" in texto


def _capturar_message_dialog(monkeypatch) -> list[tuple[str, str, str]]:
	"""Sustituye ``ShowModal`` de ``wx.MessageDialog``: anota título, mensaje y botón."""
	vistos: list[tuple[str, str, str]] = []

	def mostrar(dialogo):
		vistos.append((dialogo.GetTitle(), dialogo.GetMessage(), dialogo.GetOKLabel()))
		return wx.ID_OK

	monkeypatch.setattr(wx.MessageDialog, "ShowModal", mostrar)
	return vistos


def _sin_dialogos(monkeypatch):
	"""Como si el módulo no existiera, aunque otra prueba ya lo haya importado."""
	import app.ui.accesibilidad as paquete
	monkeypatch.setitem(sys.modules, "app.ui.accesibilidad.dialogos", None)  # import → ImportError
	monkeypatch.delattr(paquete, "dialogos", raising=False)


def test_mensajes_con_boton_en_espanol(app_wx, monkeypatch):
	"""Sin ``app/ui/accesibilidad/dialogos.py``, un MessageDialog con «Aceptar» (nunca wx.MessageBox)."""
	_sin_dialogos(monkeypatch)
	vistos = _capturar_message_dialog(monkeypatch)
	dialogo_texto.mostrar_mensaje(None, "Hola", "Ayuda")
	dialogo_texto.mostrar_error(None, "Fallo")
	assert vistos == [("Ayuda", "Hola", "&Aceptar"), ("Error", "Fallo", "&Aceptar")]


def test_mensajes_usan_los_dialogos_del_proyecto_si_existen(app_wx, monkeypatch):
	recibidos = []
	falso = types.SimpleNamespace(
		mostrar_mensaje=lambda padre, mensaje, titulo, icono=None: recibidos.append(("mensaje", mensaje, titulo)),
		mostrar_error=lambda padre, mensaje, titulo: recibidos.append(("error", mensaje, titulo)),
	)
	paquete = types.ModuleType("app.ui.accesibilidad")
	paquete.dialogos = falso
	monkeypatch.setitem(sys.modules, "app.ui.accesibilidad", paquete)
	monkeypatch.setitem(sys.modules, "app.ui.accesibilidad.dialogos", falso)
	dialogo_texto.mostrar_mensaje(None, "Hola", "Ayuda")
	dialogo_texto.mostrar_error(None, "Fallo", "Abrir")
	assert recibidos == [("mensaje", "Hola", "Ayuda"), ("error", "Fallo", "Abrir")]


def test_documento_inexistente_avisa_en_espanol(app_wx, monkeypatch):
	_sin_dialogos(monkeypatch)
	vistos = _capturar_message_dialog(monkeypatch)
	assert dialogo_texto.mostrar_documento(None, "no_existe_nunca", "Manual") is False
	assert len(vistos) == 1 and vistos[0][0] == "Manual" and vistos[0][2] == "&Aceptar"
	assert "no_existe_nunca" in vistos[0][1]


def test_f1_no_ensena_el_globo_de_wx(app_wx):
	"""El globo se quedaba con el foco y tapaba el manual, que se abre con la misma tecla."""
	marco = wx.Frame(None)
	boton = wx.Button(marco, label="Prueba")
	boton.SetHelpText("Para qué sirve")
	antes = len(wx.GetTopLevelWindows())
	evento = wx.HelpEvent(wx.wxEVT_HELP, boton.GetId(), wx.Point(1, 1))
	evento.SetEventObject(boton)
	boton.GetEventHandler().ProcessEvent(evento)
	assert boton.GetHelpText() == "Para qué sirve"
	assert len(wx.GetTopLevelWindows()) == antes and not marco.GetChildren()[1:]
	marco.Destroy()


def test_los_mensajes_hablan_de_tu():
	"""Unos textos venían de otro proyecto y trataban de usted; el resto de la aplicación, no."""
	import re
	from pathlib import Path

	usted = re.compile(r"\b(Muévase|Pulse|Inténtelo|Elija|Escriba|Compruebe|Reinicie|Vuelva|Seleccione|Recórralo|Actívelo|Márquela|Ábrala|usted)\b")
	for ruta in Path(__file__).parents[1].joinpath("app").rglob("*.py"):
		for texto in re.findall(r'_\(\s*"([^"]*)"', ruta.read_text(encoding="utf-8")):
			assert not usted.search(texto), f"{ruta.name}: {texto}"


def test_intro_acepta_aunque_el_foco_este_en_el_mensaje(app_wx, monkeypatch):
	from app.ui.accesibilidad import dialogos

	d = dialogos.DialogoMensaje(None, "Una\nDos", "Título", wx.YES | wx.NO, wx.ID_NO)
	try:
		pulsados = []
		monkeypatch.setattr(d, "EndModal", pulsados.append)
		monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: d.cuerpo))
		e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
		e.SetKeyCode(wx.WXK_RETURN)
		d.ProcessEvent(e)
		assert pulsados == [wx.ID_NO], "en lo peligroso, Intro es que no"
	finally:
		d.Destroy()


def test_cerrar_la_aplicacion_con_un_dialogo_abierto(app_wx, monkeypatch):
	"""La ventana se lleva sus diálogos: no se pueden destruir otra vez."""
	marco = wx.Frame(None)

	def se_cierra(dialogo):
		dialogo.Destroy()
		for _ in range(3):
			wx.GetApp().ProcessPendingEvents()
		wx.GetApp().DeletePendingEvents()
		return wx.ID_CANCEL
	monkeypatch.setattr(DialogoTexto, "ShowModal", se_cierra)
	try:
		dialogo_texto.mostrar_texto(marco, "Título", "&Texto:", "hola")
	finally:
		marco.Destroy()
