"""Las listas: recorrer columnas, casillas, qué se dice y qué columnas se ven."""

from __future__ import annotations

import pytest
import wx

from app.core.config import Configuracion
from app.ui import listas
from app.ui.accesibilidad import voz


@pytest.fixture
def dicho(monkeypatch):
	r = []
	monkeypatch.setattr(voz, "hablar", lambda texto, **_k: r.append(texto))
	return r


@pytest.fixture
def config(monkeypatch):
	c = Configuracion()
	monkeypatch.setattr(listas, "_config", c)
	return c


@pytest.fixture
def marco(app_wx, config):
	m = wx.Frame(None)
	yield m
	m.Destroy()


def pulsa(lista, tecla, mods=wx.MOD_NONE, tipo=None):
	e = wx.KeyEvent(tipo or wx.wxEVT_KEY_DOWN)
	e.SetEventObject(lista)
	e.SetKeyCode(tecla)
	e.SetControlDown(bool(mods & wx.MOD_CONTROL))
	e.SetShiftDown(bool(mods & wx.MOD_SHIFT))
	lista.GetEventHandler().ProcessEvent(e)


def nueva(marco, casillas=False, clave="discos"):
	lista = listas.crear_lista(marco, "&Lista:", clave, "Una lista.", casillas=casillas)
	lista.poner([("Uno", "8 GB", "USB", "E:", "1"), ("Dos", "2 TB", "SATA", "F:", "2")])
	return lista


def test_flechas_y_numeros_leen_columnas(marco, dicho):
	lista = nueva(marco)
	pulsa(lista, wx.WXK_RIGHT)
	pulsa(lista, wx.WXK_RIGHT)
	pulsa(lista, wx.WXK_LEFT)
	pulsa(lista, ord("4"), wx.MOD_CONTROL)
	pulsa(lista, ord("9"), wx.MOD_CONTROL)
	assert [d.lower() for d in dicho[:4]] == [x.lower() for x in ("Tamaño, 8 GB", "Conexión, USB", "Tamaño, 8 GB", "Contiene, E:")] and "9" in dicho[4]


def test_las_columnas_que_no_se_ven_tambien_se_consultan(marco, dicho, config):
	lista = nueva(marco)
	assert lista.GetColumnCount() == 4
	pulsa(lista, ord("5"), wx.MOD_CONTROL)
	assert "1" in dicho[-1] and "úmero" in dicho[-1]
	config.establecer("listas.ocultas", False)
	pulsa(lista, ord("5"), wx.MOD_CONTROL)
	assert "No existe" in dicho[-1]


def test_que_se_dice(marco, dicho, config):
	lista = nueva(marco)
	config.establecer("listas.cabecera", False)
	config.establecer("listas.numero_fila", True)
	pulsa(lista, ord("2"), wx.MOD_CONTROL)
	assert "8 GB" in dicho[-1] and "amaño" not in dicho[-1] and "1" in dicho[-1]


def test_elegir_columnas_y_su_orden(marco, dicho, config):
	lista = nueva(marco, casillas=True)
	lista.CheckItem(1, True)
	lista.elegir(1)
	listas.guardar_columnas("discos", [0, 4, 1])
	listas.refrescar_todas()
	assert [lista.GetColumn(n).GetText() for n in range(lista.GetColumnCount())] == ["Disco", "Número", "Tamaño"]
	assert lista.elegida() == 1 and lista.filas_marcadas() == [1], "cambiar las columnas no mueve ni desmarca nada"
	pulsa(lista, ord("2"), wx.MOD_CONTROL)
	assert dicho[-1].endswith("2")
	assert Configuracion and config.obtener("listas.columnas") == {"discos": ["Disco", "Número", "Tamaño"]}
	listas.guardar_columnas("discos", [0, 1, 2, 3])
	assert config.obtener("listas.columnas") == {}, "lo de fábrica no se guarda"


def test_casillas_y_marcar_todo(marco, dicho):
	lista, visto = nueva(marco, casillas=True), []
	lista.al_marcar = lambda n, si: visto.append((n, si))
	assert not visto, "poner filas no avisa"
	lista.CheckItem(0, True)
	pulsa(lista, ord("A"), wx.MOD_CONTROL, wx.wxEVT_CHAR_HOOK)
	assert lista.filas_marcadas() == [0, 1] and visto[0] == (0, True) and dicho[-1] == "2 marcados"
	pulsa(lista, ord("A"), wx.MOD_CONTROL | wx.MOD_SHIFT, wx.wxEVT_CHAR_HOOK)
	assert lista.filas_marcadas() == [] and dicho[-1] == "2 desmarcados"


def test_teclas_propias(marco):
	lista, hecho = nueva(marco), []
	lista.al_entrar, lista.teclas[wx.WXK_DELETE] = lambda: hecho.append("intro"), lambda: hecho.append("suprimir")
	pulsa(lista, wx.WXK_RETURN, tipo=wx.wxEVT_CHAR_HOOK)
	pulsa(lista, wx.WXK_DELETE, tipo=wx.wxEVT_CHAR_HOOK)
	assert hecho == ["intro", "suprimir"]


def test_lista_vacia(marco, dicho):
	lista = listas.crear_lista(marco, "&Lista:", "discos", "Una lista.")
	pulsa(lista, ord("1"), wx.MOD_CONTROL)
	assert dicho == ["Lista vacía"] and lista.elegida() == wx.NOT_FOUND


def test_toda_la_aplicacion_usa_la_lista_comun():
	"""Ni wx.ListBox ni wx.ListCtrl sueltos: no se podrían recorrer por columnas."""
	from pathlib import Path

	raiz = Path(listas.__file__).parent
	for p in raiz.glob("*.py"):
		texto = p.read_text(encoding="utf-8")
		assert "wx.ListBox" not in texto and "wx.ListCtrl" not in texto and "CheckListBox(" not in texto, p.name
