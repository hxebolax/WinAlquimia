"""Pruebas de la ventana principal con wx real, SIN mostrarla en pantalla."""

from __future__ import annotations

import threading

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
	from app.ui import dialogo_texto, visor

	(datos_temporales / "docs").mkdir(parents=True)
	(datos_temporales / "docs" / "manual.md").write_text("# Manual\n\nHola", encoding="utf-8")
	monkeypatch.setattr(visor.Visor, "ShowModal", lambda self: mostrados.append(self.campo.GetValue()))
	assert dialogo_texto.mostrar_documento(ventana, "manual", "Manual") is True
	assert mostrados == ["Manual\n\nHola\n"]


# ── Lo propio de WinAlquimia ────────────────────────────────────────────────────


def _seccion(ventana, titulo):
	s = next(s for s in ventana.secciones if s.titulo == titulo)
	ventana.ensenar(s)
	return s


def _recorrer(ventana):
	"""Todas las secciones de todos los trabajos, como quien baja por la lista."""
	for a in ventana.areas:
		ventana.poner_area(a.clave)
		for n in range(ventana.lista.GetItemCount()):
			ventana._al_recorrer(n)
			yield ventana.actual


def test_letras_y_etiquetas_en_todas_las_secciones(ventana):
	from app.ui.accesibilidad import afirmar_teclado_correcto

	for s in _recorrer(ventana):
		afirmar_teclado_correcto(ventana, teclas_propias=("F6",))
		assert ventana.actual is s


def test_todo_control_tiene_ayuda(ventana):
	def recorrer(w):
		for h in w.GetChildren():
			yield h
			yield from recorrer(h)

	for s in ventana.secciones:
		for c in recorrer(s):
			if c.AcceptsFocusFromKeyboard() and isinstance(c, (wx.TextCtrl, wx.Button, wx.CheckBox, wx.Choice, wx.ListBox, wx.ListCtrl)):
				assert c.GetHelpText(), f"{s.titulo}: {c.GetLabel() or c.GetName()} no tiene ayuda"


def test_cada_trabajo_tiene_sus_secciones(ventana):
	from app.ui import areas

	titulos = [s.titulo for s in ventana.secciones]
	assert len(titulos) == len(set(titulos)) and {t for a in areas.AREAS for t in a.secciones} == set(titulos), "ninguna se queda sin sitio ni hay títulos mal escritos"
	assert [ventana.trabajos.GetString(n) for n in range(ventana.trabajos.GetCount())] == [a.nombre for a in areas.AREAS]
	for n, a in enumerate(areas.AREAS):
		ventana.trabajos.SetSelection(n)
		ventana.trabajos.ProcessEvent(wx.CommandEvent(wx.wxEVT_CHOICE, ventana.trabajos.GetId()))
		assert [f[0] for f in ventana.lista._filas] == list(a.secciones)
		assert ventana.actual.titulo == a.secciones[0] and ventana.lista.elegida() == 0 and ventana.GetStatusBar().GetStatusText() == a.efecto


def test_ir_a_una_seccion_de_otro_trabajo(ventana):
	"""Se queda en el trabajo en que se está si la tiene; si no, cambia al que la tiene."""
	ventana.poner_area("rescatar")
	ventana.ir_a("Descargar Windows 11")
	assert ventana.area.clave == "rescatar" and ventana.lista.elegida() == 2
	ventana.ir_a("Imágenes de Windows")
	assert ventana.area.clave == "imagenes" and ventana.trabajos.GetStringSelection() == ventana.area.nombre
	ventana.usar_de_partida("no_existe.iso")
	assert ventana.area.clave == "medida" and ventana.actual.titulo == "Windows de partida"
	ventana.poner_area("rescatar")
	assert ventana.actual.titulo == "Descargar Windows 11", "cada trabajo vuelve a donde se dejó"


def test_en_este_windows_no_sale_lo_que_solo_va_en_una_iso(ventana):
	ventana.receta.especiales = ["edge"]
	ventana.poner_area("medida")
	s = _seccion(ventana, "Quitar aplicaciones")
	assert "edge" in [e.id for e in s.visibles] and s.estado() == "Uno marcado" and "ISO" in s.lista.ayuda_texto
	ventana.poner_area("cambiar")
	assert ventana.actual is s and "edge" not in [e.id for e in s.visibles] and s.estado() == ""
	assert "Windows que estás usando" in s.lista.ayuda_texto and ventana.lista._filas[0] == ("Quitar aplicaciones", "")
	r = _seccion(ventana, "Resumen y aplicar a este Windows")
	assert "Todavía no has marcado nada" in r.resumen.GetValue()
	ventana.receta.especiales = ["edge", "onedrive"]
	r.cargar()
	assert "OneDrive" in r.resumen.GetValue() and "Edge" not in r.resumen.GetValue()


def test_recuerda_el_trabajo(app_wx, datos_temporales):
	config = Configuracion()
	for recordar, queda in ((True, "cuidar"), (False, "medida")):
		config.establecer("general.recordar_ventana", recordar)
		config.establecer("ventana.trabajo", "cuidar")
		marco = vp.VentanaPrincipal(config)
		assert marco.area.clave == queda
		marco._saliendo = True
		marco.Destroy()


def test_marcar_y_buscar(ventana):
	s = _seccion(ventana, "Quitar aplicaciones")
	total = s.lista.GetItemCount()
	s.buscador.SetValue("solitario")
	s._pintar()                                      # en la ventana espera a que se deje de escribir
	assert 0 < s.lista.GetItemCount() < total
	s.lista.CheckItem(0, True)
	assert ventana.receta.aplicaciones == ["Microsoft.MicrosoftSolitaireCollection"] and ventana.cambios
	s.buscador.SetValue("")
	s._pintar()                                      # en la ventana espera a que se deje de escribir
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
	assert hecho == ["Imágenes de Windows", "Estado, licencia y actualizaciones", "Menú de arranque de este equipo"]
	monkeypatch.setattr(escritorio.Escritorio, "RegisterHotKey", lambda *_a: True)
	e = escritorio.Escritorio()
	monkeypatch.setattr(e, "_suite", lambda: hecho.append("suite"))
	intro(e.lista)
	e.Destroy()
	assert hecho[-1] == "suite"


def test_descargar_windows_y_actualizaciones(ventana, monkeypatch):
	"""Todo menos la red: buscar, elegir, descargar y dejarlo puesto en la receta."""
	from app.services import descargas
	from app.ui import descargar

	hechos = []
	monkeypatch.setattr(descargar, "confirmar", lambda *_a, **_k: wx.ID_YES)
	monkeypatch.setattr(ventana, "preguntar_a_internet", lambda que, al_terminar: al_terminar(que()))
	monkeypatch.setattr(ventana, "hacer", lambda accion, _t, datos, **k: hechos.append((accion, datos, k)) or True)
	imagenes = [descargas.Imagen(f"{c}.esd", "26H2", "26300.1", c, descargas.IDIOMAS[c], "x64", "Windows 11", "Home", 6 * 1024 ** 3, "a" * 64, "http://x") for c in ("fr-fr", "es-es")]
	monkeypatch.setattr(descargas, "imagenes", lambda: imagenes)
	ventana.ir_a("Descargar Windows 11")
	w = ventana.actual
	w._buscar()
	assert w.lista.GetItemCount() == 1
	w.partida.SetValue(False)
	monkeypatch.setattr(w, "guardar_archivo", lambda *_a: "D:\\w.iso")
	w._descargar()
	assert hechos[0][0] == "bajar_windows" and hechos[0][1]["imagen"]["codigo"] == "es-es" and hechos[0][2] == {"elevar": False, "destino": "D:\\w.iso"}

	ventana.ir_a("Descargar actualizaciones")
	a = ventana.actual
	assert "26H2 x64" in a.texto.GetValue()
	monkeypatch.setattr(descargas, "buscar_actualizaciones", lambda _t: [descargas.Actualizacion("1", "Una (KB1234567)", "Windows 11", "Updates", "2026-12-09", 5)])
	a._buscar()
	a.lista.CheckItem(0, True)
	ventana.ultimos_datos = {"archivos": ["D:\\a.msu"]}
	a._descargar()
	assert hechos[1][1]["elegidas"] == [{"id": "1", "titulo": "Una (KB1234567)", "kb": "KB1234567"}] and ventana.receta.actualizaciones == ["D:\\a.msu"]
	ventana.cambios = False


def test_cada_seccion_tiene_su_ayuda(ventana):
	"""Control+H en la lista de secciones explica la elegida, no la lista en general."""
	from app.ui.accesibilidad.ayuda import ayuda_efectiva

	textos = set()
	for s in _recorrer(ventana):
		texto = ayuda_efectiva(ventana.lista)
		assert len(s.ayuda) > 40 and texto.startswith(f"{s.titulo}. {s.ayuda}"), s.titulo
		assert ventana.area.efecto in texto, "también dice a qué Windows afecta"
		textos.add(s.ayuda)
	assert len(textos) == len(ventana.secciones)


def test_categorias_y_solo_lo_marcado(ventana):
	s = _seccion(ventana, "Programas que se instalan")
	s.cargar()
	n = s.grupos.index("Navegadores") + 2
	s.grupo.SetSelection(n)
	s._pintar()
	assert s.visibles and all(e.grupo == "Navegadores" for e in s.visibles)
	s.lista.CheckItem(0, True)
	assert ventana.receta.winget == [s.visibles[0].id] and "1 de" in s.grupo.GetString(n) and s.grupo.GetString(1) == "Solo lo marcado, 1"
	ventana.receta.winget.append("Raro.Programa")
	s.cargar()
	s.grupo.SetSelection(1)
	s._pintar()
	assert {e.id for e in s.visibles} == set(ventana.receta.winget)
	s.lista.CheckItem(0, False)
	assert len(s.visibles) == 2 and len(ventana.receta.winget) == 1              # sigue a la vista por si ha sido sin querer
	s._pintar()
	assert len(s.visibles) == 1


def test_buscar_sin_acentos_y_por_varias_palabras(ventana):
	s = _seccion(ventana, "Ajustes")
	s.cargar()
	s.buscador.SetValue("explorador MENU")
	s._pintar()                                      # en la ventana espera a que se deje de escribir
	assert s.visibles and all("explorador" in e.para_buscar and "menu" in e.para_buscar for e in s.visibles)


def test_marcar_un_ajuste_quita_el_contrario(ventana):
	s = _seccion(ventana, "Ajustes")
	s.cargar()
	donde = {e.id: n for n, e in enumerate(s.visibles)}
	s.lista.CheckItem(donde["dns_cloudflare"], True)
	s.lista.CheckItem(donde["dns_google"], True)
	assert ventana.receta.ajustes == ["dns_google"] and not s.lista.IsItemChecked(donde["dns_cloudflare"])
	s.lista.todas(True)
	assert not ventana.receta.choques() and "dns_google" in ventana.receta.ajustes
	assert {e.id for n, e in enumerate(s.visibles) if s.lista.IsItemChecked(n)} == set(ventana.receta.ajustes)


def test_marcar_los_programas_de_este_equipo(ventana, monkeypatch):
	from app.ui import secciones

	s = _seccion(ventana, "Programas que se instalan")
	s.cargar()
	monkeypatch.setattr(secciones.programas, "instalados", lambda: (["VideoLAN.VLC"], ["Raro.Cosa"]))
	monkeypatch.setattr(ventana, "ejecutar_en_segundo_plano", lambda _q, trabajo, fin: fin(trabajo(None)))
	monkeypatch.setattr(secciones, "elegir_opcion", lambda *_a, **_k: 1)
	s._los_de_aqui()
	assert ventana.receta.winget == ["VideoLAN.VLC", "Raro.Cosa"] and len(s.visibles) == 2


def _alt(ventana, letra, foco, monkeypatch):
	monkeypatch.setattr(wx.Window, "FindFocus", staticmethod(lambda: foco))
	e = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
	e.SetKeyCode(ord(letra))
	e.SetAltDown(True)
	ventana.ProcessEvent(e)
	return e


def test_alt_s_vuelve_a_las_secciones_desde_dentro(ventana, monkeypatch):
	"""Windows no busca la letra fuera del panel del foco: sin esto, Alt+S solo funcionaba desde la propia lista."""
	s = _seccion(ventana, "Programas que se instalan")
	ventana.ensenar(s)
	idas = []
	monkeypatch.setattr(type(ventana.lista), "SetFocus", lambda lista: idas.append(lista))
	_alt(ventana, "S", s.buscador, monkeypatch)
	assert idas == [ventana.lista]
	assert _alt(ventana, "A", s.buscador, monkeypatch).GetSkipped(), "la del menú Archivo se deja a Windows"


def test_las_letras_de_los_botones_funcionan_dentro_de_las_opciones(app_wx, monkeypatch):
	from app.ui.dialogo_opciones import DialogoOpciones

	d = DialogoOpciones(None, Configuracion(), lambda *_a: None)
	try:
		pulsados = []
		cancelar = d.FindWindow(wx.ID_CANCEL)
		cancelar.Bind(wx.EVT_BUTTON, lambda _e: pulsados.append("cancelar"))
		pagina = next(p for p in d.paginas if p.IsShown())
		dentro = next(c for c in pagina.GetChildren() if not isinstance(c, wx.StaticText))
		_alt(d, "C", dentro, monkeypatch)
		assert pulsados == ["cancelar"]
	finally:
		d.Destroy()
