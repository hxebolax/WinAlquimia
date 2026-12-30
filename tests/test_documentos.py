"""El manual, las teclas y su visor. Lo que dicen los documentos tiene que ser verdad."""

from __future__ import annotations

import re

import pytest

from app.core import documentacion
from app.core.version import APP_VERSION
from app.ui import dialogo_opciones, visor
from app.ui import ventana_principal as vp
from app.ui.accesibilidad import afirmar_teclado_correcto
from tests.conftest import RAIZ

DOCS = RAIZ / "data" / "docs"
MANUAL = (DOCS / "manual.md").read_text(encoding="utf-8")
NOMBRES = {"Control": "Ctrl", "Mayúsculas": "Shift"}


def test_sin_marcas():
	texto, apartados = visor.sin_marcas("# Uno\n\nHola **mundo** y `cosa` en [sitio](https://x.y/z).\n\n## Dos\n\n```\n# no soy título\n```\n")
	assert "Hola mundo y cosa en sitio (https://x.y/z)." in texto and "# no soy título" in texto
	assert [(t, n) for t, n, _p in apartados] == [("Uno", 1), ("Dos", 2)] and all(texto[p:].startswith(t) for t, _n, p in apartados)


def test_visor(app_wx, monkeypatch):
	v = visor.Visor(None, "Manual", MANUAL)
	try:
		afirmar_teclado_correcto(v, teclas_propias=("Ctrl+F", "F3"))
		assert v.lista.GetItemCount() == len(v.apartados) > 15
		v.ir_a(5)
		assert v.texto[v.campo.GetInsertionPoint():].startswith(v.apartados[5][0])
		monkeypatch.setattr(visor, "pedir_texto", lambda *_a, **_k: "PORTATIL")
		v.buscar()
		primera = v.campo.GetSelection()
		assert v.texto[primera[0]:primera[1]].lower() == "portátil"
		v.siguiente()
		assert v.campo.GetSelection()[0] > primera[0]
	finally:
		v.Destroy()


def test_todos_los_atajos_estan_en_la_lista_de_teclas():
	teclas = (DOCS / "teclas.md").read_text(encoding="utf-8")
	escritas = {"+".join(NOMBRES.get(p, p) for p in re.split(r", | y ", m)) for m in re.findall(r"^- ([^:]+):", teclas, re.MULTILINE)}
	for _titulo, elementos in vp.MENUS:
		for e in filter(None, elementos):
			if "\t" in e[1]:
				assert e[1].split("\t")[1] in escritas, e[1]


def test_el_manual_explica_todas_las_secciones_y_acciones(app_wx):
	from app.core.config import Configuracion
	from app.ui.herramientas import EsteWindows, Imagenes, MenuArranque
	v = vp.VentanaPrincipal(Configuracion())
	try:
		titulos = [s.titulo for s in v.secciones] + [a.nombre for a in v.areas]
	finally:
		v.Destroy()
	acciones = [a[1] for a in (*EsteWindows.ACCIONES, *MenuArranque.ACCIONES, *Imagenes.ACCIONES)]
	opciones = [n for n, _d, _o in dialogo_opciones.PAGINAS]
	faltan = [x for x in (*titulos, *acciones, *opciones) if x.lower() not in MANUAL.lower()]
	assert not faltan, faltan


def test_novedades_de_esta_version():
	versiones = documentacion.leer_novedades((DOCS / "novedades.md").read_text(encoding="utf-8"))
	assert versiones[0].numero == APP_VERSION and "- " in versiones[0].texto


@pytest.mark.parametrize("nombre", ["manual.md", "teclas.md", "novedades.md"])
def test_documentos_para_leer_seguidos(nombre):
	"""Sin tablas ni imágenes, que con lector de pantalla se leen mal, y sin saltarse niveles de encabezado."""
	texto = (DOCS / nombre).read_text(encoding="utf-8")
	assert "|--" not in texto and "![" not in texto
	niveles = [len(m) for m in re.findall(r"^(#+) ", texto, re.MULTILINE)]
	assert niveles[0] == 1 and niveles.count(1) == 1 and all(b <= a + 1 for a, b in zip(niveles, niveles[1:], strict=False))


