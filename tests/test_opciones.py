"""El cuadro de Opciones: categorías, valores, columnas de las listas y de dónde se actualiza."""

from __future__ import annotations

import pytest
import wx

from app.core.config import VALORES_POR_DEFECTO, Configuracion
from app.ui import dialogo_opciones as opciones
from app.ui import listas
from app.ui.accesibilidad import afirmar_teclado_correcto


@pytest.fixture
def dialogo(app_wx, monkeypatch):
	c = Configuracion()
	monkeypatch.setattr(listas, "_config", c)
	d = opciones.DialogoOpciones(None, c, lambda *_a: None)
	d.config = c
	yield d
	d.Destroy()


def test_letras_y_ayuda_en_todas_las_categorias(dialogo):
	for nodo in dialogo.nodos.values():
		dialogo.arbol.SelectItem(nodo)
		afirmar_teclado_correcto(dialogo)

	def recorrer(w):
		for h in w.GetChildren():
			yield h
			yield from recorrer(h)
	for c in recorrer(dialogo):
		if isinstance(c, (wx.CheckBox, wx.Choice, wx.Button, wx.TreeCtrl, wx.ListCtrl, wx.SpinCtrl)):
			assert c.GetHelpText(), c.GetLabel() or c.GetName()


def test_el_arbol_cambia_de_pagina(dialogo):
	for n, (nombre, _de, _o) in enumerate(opciones.PAGINAS):
		dialogo.arbol.SelectItem(dialogo.nodos[nombre])
		assert [p.IsShown() for p in dialogo.paginas] == [i == n for i in range(len(opciones.PAGINAS))]
	# Los libros de wx mueven el foco a la página al cambiar: las flechas sacarían del árbol
	assert not isinstance(dialogo.libro, wx.BookCtrlBase)


def test_guardar_y_volver_a_leer(dialogo):
	dialogo.controles["listas.numero_fila"][1].SetValue(True)
	dialogo.controles["actualizaciones.origen"][1].SetSelection(2)
	dialogo.controles["actualizaciones.cada_horas"][1].SetValue(48)
	dialogo.guardar()
	c = Configuracion()
	assert c.obtener("listas.numero_fila") is True and c.obtener("actualizaciones.origen") == "github" and c.obtener("actualizaciones.cada_horas") == 48


def test_columnas(dialogo):
	n = next(i for i, d in enumerate(dialogo._definidas) if d.clave == "discos")
	dialogo.cual.SetSelection(n)
	dialogo._pintar_columnas()
	assert dialogo.columnas.filas_marcadas() == [0, 1, 2, 3]
	dialogo.columnas.CheckItem(0, False)
	assert 0 in dialogo.columnas.filas_marcadas(), "la columna que da nombre no se quita"
	dialogo.columnas.CheckItem(1, False)
	dialogo.columnas.elegir(2)
	dialogo._mover(-1)
	assert dialogo.columnas.elegida() == 1
	dialogo.guardar()
	assert dialogo.config.obtener("listas.columnas") == {"discos": ["Disco", "Conexión", "Contiene"]}
	dialogo._columnas_de_fabrica()
	dialogo.guardar()
	assert dialogo.config.obtener("listas.columnas") == {}


def test_direccion_propia_y_carpetas_se_comprueban(dialogo):
	assert dialogo.problema() is None and not dialogo.controles["actualizaciones.url"][1].IsEnabled()
	dialogo.controles["actualizaciones.origen"][1].SetSelection(3)
	dialogo._ajustar()
	assert dialogo.controles["actualizaciones.url"][1].IsEnabled()
	dialogo.controles["actualizaciones.url"][1].SetValue("http://ejemplo.invalid/version.json")
	assert dialogo.problema()[0] == "actualizaciones.url"
	dialogo.controles["actualizaciones.url"][1].SetValue("https://ejemplo.invalid/version.json")
	assert dialogo.problema() is None
	dialogo.controles["descargas.carpeta"][1].SetValue(r"Z:\no\existe")
	assert dialogo.problema()[0] == "descargas.carpeta"


def test_valores_de_fabrica(dialogo):
	dialogo.controles["listas.contenido"][1].SetValue(False)
	dialogo._de_fabrica()
	dialogo.guardar()
	assert dialogo.config.obtener("listas") == VALORES_POR_DEFECTO["listas"]


def test_novedades_solo_despues_de_actualizar(datos_temporales):
	from app.core import documentacion as doc

	assert doc.pendientes("2.1.0") == "", "la primera vez no se enseña nada"
	doc.marcar_vista("1.0.0")
	assert "2.0.0" in doc.pendientes("2.0.0")
	assert doc.pendientes("2.0.0") == ""


def test_urls_de_cada_origen():
	from app.services import actualizador as a

	assert [u.split("/")[2] for u in a.urls_de_origen("ambos")] == ["xebolax.synology.me", "github.com"]
	assert a.urls_de_origen("personalizada", "https://x.invalid/version.json") == ["https://x.invalid/version.json"]
	assert all("WinAlquimia" in u for u in a.urls_de_origen("ambos"))


def test_dialogo_de_devueltos(app_wx):
	from app.services.devueltos import Devuelto
	from app.ui.dialogo_devueltos import DialogoDevueltos

	hay = [Devuelto("servicios", "a", "Uno", "Arranca solo"), Devuelto("ajustes", "b", "Dos", "Cambiado")]
	d = DialogoDevueltos(None, hay)
	try:
		afirmar_teclado_correcto(d)
		assert d.elegidos() == hay
		d.lista.CheckItem(0, False)
		assert d.elegidos() == hay[1:]
	finally:
		d.Destroy()


def test_se_cierra_sin_errores(app_wx):
	"""Al destruirse, el árbol avisa de un cambio cuando ya no existe. No puede acabar en un cartel de error."""
	d = opciones.DialogoOpciones(None, Configuracion(), lambda *_a: None, "Carpetas")
	d.Destroy()
	wx.GetTopLevelWindows()                                    # aquí saltaría lo que hubiera fallado dentro de wx
