"""La ventana: a la izquierda qué se quiere hacer y las secciones que hacen falta para eso; a la derecha, la elegida y nada más.

F6 salta de un lado a otro. La receta se cambia sobre la marcha; el título lleva un asterisco si falta guardarla.
El trabajo lo hace otro proceso (``app/services/obrero.py``), así que esta ventana nunca necesita permisos de administrador.
"""

from __future__ import annotations

import builtins
import json
import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import wx

from app.core import paths, voz
from app.core.config import Configuracion
from app.core.instancia_unica import ORDEN_ABRIR, ORDEN_MOSTRAR, InstanciaUnica, traer_al_frente
from app.core.version import APP_VERSION, CAFE, NOMBRE_APLICACION
from app.services import catalogo
from app.services.lanzador import SinPermiso, Trabajo
from app.services.receta import Receta
from app.ui import areas, listas
from app.ui.accesibilidad import confirmar, crear_campo, seguir_letra
from app.ui.accesibilidad.ayuda import ayuda_efectiva
from app.ui.dialogo_texto import mostrar_documento, mostrar_error, mostrar_mensaje, mostrar_texto
from app.ui.listas import crear_lista
from app.ui.progreso import DialogoProgreso
from app.ui.secciones import Crear, DeCatalogo, Origen, Seccion, crear_todas

log = logging.getLogger(__name__)


def _(texto: str) -> str:
	traducir = getattr(builtins, "_", None)
	return traducir(texto) if callable(traducir) else texto


INTERVALO_BUZON_MS = 500
TAMANO_MINIMO = (400, 300)
EXTENSION = ".alquimia"
YA_HECHO = ("Reparar y limpiar", "Reparar un Windows", "Actualizar programas", "Desinstalar programas", "Guardar una copia", "Devolver una copia")
AYUDA_LISTA = "Flechas para cambiar de sección. Tabulador, Intro o F6 para entrar en ella. F6 vuelve aquí. Mayúsculas y Tabulador va a elegir otro trabajo."
AYUDA_TRABAJO = "Flechas para cambiar de trabajo. Debajo salen solo las secciones de ese trabajo, en el orden en que se usan. Intro o Tabulador para ir a ellas."
COMODIN = "Recetas de WinAlquimia (*.alquimia;*.amedida)|*.alquimia;*.amedida"

MENUS: list[tuple[str, list[tuple[str, str, str] | None]]] = [
	("&Archivo", [
		("nueva", "&Nueva receta\tCtrl+N", "Empieza de cero."),
		("abrir", "&Abrir receta...\tCtrl+O", "Abre una receta guardada o que te hayan pasado."),
		("guardar", "&Guardar receta\tCtrl+S", "Guarda lo elegido en un archivo pequeño que puedes compartir."),
		("guardar_como", "Guardar receta &como...\tCtrl+Shift+S", "Guarda la receta con otro nombre."),
		None,
		("salir", "&Salir", "Cierra la aplicación."),
	]),
	("&Perfiles", [
		("perfil_limpio", "&Limpio", "Marca lo que quita propaganda y telemetría."),
		("perfil_ligero", "L&igero", "Marca lo del perfil Limpio y lo que casi nadie usa."),
		("perfil_minimo", "&Mínimo", "Marca todo lo que se puede quitar sin romper Windows."),
		None,
		("perfil_nada", "&Desmarcar todo", "Quita todas las marcas de aplicaciones, componentes, servicios y ajustes."),
	]),
	("&Herramientas", [
		("crear", "&Crear la ISO...\tF9", "Empieza el trabajo con lo que hay elegido."),
		("resumen", "&Resumen de la receta\tCtrl+R", "Lee todo lo elegido, con sus avisos."),
		None,
		("opciones", "&Opciones...\tCtrl+P", "Carpetas, listas, actualizaciones y lo demás que se puede configurar."),
		None,
		("carpeta_datos", "Abrir la carpeta de &datos", "Abre en el Explorador la carpeta data de la aplicación."),
		("carpeta_registros", "Abrir la carpeta de r&egistros", "Abre en el Explorador la carpeta de registros."),
	]),
	("Ay&uda", [
		("manual", "&Manual de usuario\tF1", "Abre el manual de usuario."),
		("teclas", "&Lista de teclas\tCtrl+F1", "Muestra todos los atajos de teclado."),
		("novedades", "&Novedades de la versión", "Muestra los cambios de cada versión."),
		("ayuda_contextual", "Ayuda del control &enfocado\tCtrl+H", "Explica para qué sirve el control que tiene el foco."),
		None,
		("actualizaciones", "&Buscar actualizaciones...", "Mira si hay una versión nueva de WinAlquimia."),
		("cafe", "&Invítame a un café si te gusta mi trabajo", "Abre en el navegador la página de donaciones del autor."),
		("acerca_de", "&Acerca de {nombre}...", "Muestra la versión y los datos técnicos de la aplicación."),
	]),
]


def _es_pe() -> bool:
	"""En Windows PE todo se ejecuta ya con todos los permisos, y no hay ventana de Control de cuentas."""
	from app.ui.escritorio import _es_pe as mira
	return mira()


class VentanaPrincipal(wx.Frame):
	def __init__(self, configuracion: Configuracion, instancia: InstanciaUnica | None = None) -> None:
		super().__init__(None, title=NOMBRE_APLICACION)
		self._config, self._instancia = configuracion, instancia
		self._saliendo = False
		self._detener = threading.Event()
		self._hilos: list[threading.Thread] = []
		self._rect_normal: wx.Rect | None = None
		self.elementos_menu: dict[str, wx.MenuItem] = {}
		self.receta, self.archivo, self.cambios = Receta(), "", False
		self.contrasena = self.clave_wifi = self.destino = self.para_grabar = ""
		self.trabajo = str(configuracion.obtener("general.carpeta_trabajo", ""))
		self._analisis: dict = {}
		self._clave_analisis = ""
		self._comprobador = None
		self.estado_equipo: dict[tuple[str, str], tuple[bool, str]] = {}
		self._equipo_mirado = False
		self.areas = areas.disponibles(_es_pe())
		self._ultimas: dict[str, str] = {}                 # trabajo → la sección en la que se dejó
		self.ultimos_datos: dict = {}                      # lo que ha devuelto el último trabajo, además del informe

		listas.usar(configuracion)
		self._crear_menus()
		self._crear_contenido()
		self.CreateStatusBar()
		self.SetStatusText(self.area.efecto)
		self._aplicar_icono()
		self._restaurar_geometria()
		self._titular()
		self.Bind(wx.EVT_CLOSE, self._al_cerrar)
		self.Bind(wx.EVT_SIZE, self._al_cambiar_geometria)
		self.Bind(wx.EVT_MOVE, self._al_cambiar_geometria)
		self.Bind(wx.EVT_CHAR_HOOK, self._al_tecla)
		self._temporizador_buzon = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self._al_revisar_buzon, self._temporizador_buzon)
		if self._instancia is not None:
			self._temporizador_buzon.Start(INTERVALO_BUZON_MS)

	# ── Construcción ─────────────────────────────────────────────────────────

	def _crear_menus(self) -> None:
		barra = wx.MenuBar()
		for titulo, elementos in MENUS:
			menu = wx.Menu()
			for elemento in elementos:
				if elemento is None:
					menu.AppendSeparator()
					continue
				nombre, etiqueta, ayuda = elemento
				item = menu.Append(wx.ID_ANY, _(etiqueta).format(nombre=NOMBRE_APLICACION), _(ayuda))
				if nombre.startswith("perfil_"):
					self.Bind(wx.EVT_MENU, lambda _e, x=nombre[7:]: self.poner_perfil(x), item)
				else:
					self.Bind(wx.EVT_MENU, getattr(self, f"_al_{nombre}"), item)
				self.elementos_menu[nombre] = item
			barra.Append(menu, _(titulo))
		self.SetMenuBar(barra)

	def _crear_contenido(self) -> None:
		self.panel = wx.Panel(self)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		izquierda = wx.BoxSizer(wx.VERTICAL)
		pregunta, self.trabajos = crear_campo(self.panel, _("¿Qué quieres hacer ho&y?"), wx.Choice, choices=[a.nombre for a in self.areas], ayuda=AYUDA_TRABAJO)
		izquierda.Add(pregunta, 0, wx.LEFT | wx.TOP, 6)
		izquierda.Add(self.trabajos, 0, wx.EXPAND | wx.ALL, 6)
		self.trabajos.Bind(wx.EVT_CHOICE, lambda _e: self.poner_area(self.areas[self.trabajos.GetSelection()].clave))
		self.lista = crear_lista(self.panel, _("&Secciones:"), "secciones", AYUDA_LISTA, sizer=izquierda)
		self.lista.SetMinSize(self.FromDIP(wx.Size(290, -1)))
		fila.Add(izquierda, 0, wx.EXPAND)
		self.secciones = crear_todas(self.panel, self)
		for s in self.secciones:
			fila.Add(s, 1, wx.EXPAND | wx.ALL, 6)
			s.Hide()
		self.panel.SetSizer(fila)
		self.actual = self.secciones[0]
		self.lista.al_enfocar, self.lista.al_entrar = self._al_recorrer, lambda: self.actual.SetFocus()
		ultima = str(self._config.obtener("ventana.trabajo", "")) if self._config.obtener("general.recordar_ventana", True) else ""
		if ultima not in [a.clave for a in self.areas]:
			ultima = "rescatar" if _es_pe() else self.areas[0].clave
		self.poner_area(ultima)

	def poner_area(self, clave: str) -> None:
		"""Cambia de trabajo sin mover el foco. Cada uno vuelve a la sección en la que se dejó."""
		self.area = next(a for a in self.areas if a.clave == clave)
		self.trabajos.SetSelection(self.areas.index(self.area))
		self.trabajos.ayuda_texto = f"{self.area.nombre}. {self.area.efecto}\n\n{AYUDA_TRABAJO}"
		por_titulo = {s.titulo: s for s in self.secciones}
		self.en_area = [por_titulo[t] for t in self.area.secciones if t in por_titulo]
		s = next((s for s in self.en_area if s.titulo == self._ultimas.get(clave)), self.en_area[0])
		self.ensenar(s)                                     # antes que la lista, para que su columna Estado cuente ya para este trabajo
		self.lista.poner([(x.titulo, x.estado()) for x in self.en_area], self.en_area.index(s))
		self._config.establecer("ventana.trabajo", clave)
		if self.GetStatusBar():
			self.SetStatusText(self.area.efecto)

	def _al_recorrer(self, n: int) -> None:
		if 0 <= n < len(self.en_area):
			self.ensenar(self.en_area[n])

	def ensenar(self, s: Seccion) -> None:
		"""Enseña una sección sin mover el foco: se puede recorrer la lista oyendo solo los títulos."""
		self.actual.Hide()
		self.actual = s
		self._ultimas[self.area.clave] = s.titulo
		# la de Ctrl+H, distinta en cada sección. Termina diciendo a qué Windows afecta el trabajo elegido
		self.lista.ayuda_texto = f"{s.titulo}. {s.ayuda}\n\nEstás en «{self.area.nombre}». {self.area.efecto}\n\n{AYUDA_LISTA}"
		self.actual.cargar()
		self.actual.Show()
		self.panel.Layout()
		self.panel.Refresh()                               # al colocarse, los controles arrastran trozos de lo que había debajo

	def _al_tecla(self, evento: wx.KeyEvent) -> None:
		tecla, foco = evento.GetKeyCode(), wx.Window.FindFocus()
		if tecla in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and foco is self.trabajos and not evento.HasAnyModifiers():
			self.lista.SetFocus()
			return
		if tecla == wx.WXK_F6 and not evento.HasAnyModifiers():
			if foco is self.lista:
				self.actual.SetFocus()
			else:
				self.lista.SetFocus()
			return
		if not seguir_letra(self, evento):
			evento.Skip()

	def _aplicar_icono(self) -> None:
		"""Usa ``data/icons/app.ico`` si existe (barra de tareas y Alt+Tab)."""
		ruta = paths.ruta_iconos() / "app.ico"
		if ruta.is_file():
			icono = wx.Icon(str(ruta), wx.BITMAP_TYPE_ICO)
			if icono.IsOk():
				self.SetIcon(icono)

	# ── Lo que usan las secciones ────────────────────────────────────────────

	def decir(self, texto: str) -> None:
		self.SetStatusText(texto)
		voz.hablar(texto)

	def marcar_cambio(self) -> None:
		self._poner_estados()
		if not self.cambios:
			self.cambios = True
			self._titular()

	def _poner_estados(self) -> None:
		"""La columna Estado de la lista de secciones: cuánto hay elegido en cada una."""
		for n, s in enumerate(self.en_area):
			self.lista.cambiar(n, 1, s.estado())

	def _titular(self) -> None:
		self.SetTitle(f"{self.receta.nombre}{' *' if self.cambios else ''} - {NOMBRE_APLICACION}")

	def poner_trabajo(self, ruta: str) -> None:
		self.trabajo = ruta
		self._config.establecer("general.carpeta_trabajo", ruta)

	def edicion_elegida(self, e) -> None:
		"""Recupera, si lo hay, el análisis a fondo que se hizo de esta misma versión y edición."""
		self._clave_analisis = "".join(c if c.isalnum() else "_" for c in f"{e.version}_{e.idioma}_{e.nombre}")
		self._analisis = {}
		ruta = paths.subcarpeta("cache") / f"{self._clave_analisis}.json"
		if ruta.is_file():
			try:
				self._analisis = json.loads(ruta.read_text(encoding="utf-8"))
			except (OSError, ValueError):
				log.exception("Análisis guardado ilegible")

	def elementos_analizados(self, seccion: str) -> list[catalogo.Elemento]:
		"""Lo que trae la imagen y no está en el catálogo, con su nombre técnico."""
		datos = self._analisis.get(seccion)
		if not datos:
			return []
		conocidos = [p.lower() for e in catalogo.elementos(seccion) for p in (e.patrones or (e.id,))]
		que = "No está en el catálogo: es el nombre técnico que le da Windows. Cámbialo solo si sabes para qué sirve."
		if seccion == "caracteristicas":
			return [catalogo.Elemento(seccion, f"={'-' if activa else '+'}{n}", f"{'Desactivar' if activa else 'Activar'} {n}", que) for n, activa in datos.items() if n.lower() not in conocidos]
		return [catalogo.Elemento(seccion, "=" + n, n, que) for n in datos if not any(n.lower().startswith(c) or catalogo.encaja(n, (c,)) for c in conocidos)]

	def ir_a(self, titulo: str) -> None:
		"""Pasa a otra sección y pone el foco en ella. Si no es de este trabajo, cambia al primero que la tenga y lo dice."""
		s = next(s for s in self.secciones if s.titulo == titulo)
		otra = s not in self.en_area
		if otra:
			self.poner_area(next(a.clave for a in self.areas if titulo in a.secciones))
		self.lista.elegir(self.en_area.index(s))
		self.ensenar(s)
		self.actual.SetFocus()
		self.decir(f"{self.area.nombre}, {titulo}" if otra else titulo)

	def usar_de_partida(self, ruta: str) -> None:
		self.ir_a(Origen.titulo)
		next(s for s in self.secciones if isinstance(s, Origen)).leer(ruta)

	def preguntar_a_internet(self, que: Callable[[], Any], al_terminar: Callable[[Any], None]) -> None:
		"""Sin bloquear la ventana. Si no se puede, ``al_terminar`` recibe el motivo como texto."""
		from app.services.descargas import ErrorDescarga

		def trabajo(_detener):
			try:
				return que()
			except ErrorDescarga as e:
				return str(e)
		self.ejecutar_en_segundo_plano("preguntar a Microsoft", trabajo, al_terminar)

	# ── Opciones y actualizaciones ───────────────────────────────────────────

	def _al_opciones(self, _e, categoria: str = "") -> None:
		from app.ui.dialogo_opciones import DialogoOpciones

		d = DialogoOpciones(self, self._config, self._buscar_actualizaciones, categoria)
		try:
			if d.ShowModal() != wx.ID_OK:
				return
		finally:
			if d:                                          # si se ha cerrado la aplicación, ya no existe
				d.Destroy()
		self.aplicar_opciones()
		self.decir("Opciones guardadas")

	def aplicar_opciones(self) -> None:
		"""Lo que se puede cambiar sin volver a abrir la aplicación, que es todo."""
		self.trabajo = str(self._config.obtener("general.carpeta_trabajo", ""))
		listas.refrescar_todas()
		if "APP_DEPURACION" not in os.environ:
			logging.getLogger().setLevel(self._config.obtener("registro.nivel", "INFO"))
		self._vigilar_actualizaciones()
		self.actual.cargar()

	def _actualizador(self, origen: str = "", url: str = ""):
		from app.services import actualizador

		c = actualizador.configuracion_por_defecto(APP_VERSION)
		c.extra["urls"] = actualizador.urls_de_origen(origen or self._config.obtener("actualizaciones.origen", "ambos"), url or self._config.obtener("actualizaciones.url", ""))
		return c

	def _buscar_actualizaciones(self, origen: str = "", url: str = "") -> None:
		from app.ui.dialogo_actualizacion import comprobar_manualmente

		comprobar_manualmente(self, self._actualizador(origen, url), self.decir)

	def _al_actualizaciones(self, _e) -> None:
		self._buscar_actualizaciones()

	def _vigilar_actualizaciones(self) -> None:
		from app.ui.dialogo_actualizacion import ComprobadorPeriodico

		if self._comprobador is not None:
			self._comprobador.detener()
			self._comprobador = None
		if self._config.obtener("actualizaciones.al_iniciar", True):
			self._comprobador = ComprobadorPeriodico(self, self._actualizador(), max(1, int(self._config.obtener("actualizaciones.cada_horas", 24))), 8, self.decir)
			self._comprobador.al_encontrar = self._hay_version_nueva
			self._comprobador.iniciar()

	def _hay_version_nueva(self, info) -> None:
		"""No se interrumpe un trabajo ni un cuadro abierto: se espera a que se cierre."""
		if any(isinstance(v, wx.Dialog) and v.IsShown() for v in wx.GetTopLevelWindows()):
			wx.CallLater(30000, self._en_hilo_principal, self._hay_version_nueva, info)
		elif self._comprobador is not None:
			self._comprobador._mostrar(info)

	def tras_abrir(self) -> None:
		"""Lo que se hace una vez con la ventana ya a la vista. En un Windows PE nada de esto tiene sentido."""
		if _es_pe():
			return
		from app.core import documentacion
		from app.ui.dialogo_actualizacion import al_arrancar

		al_arrancar(self, self._actualizador(), self.decir)
		self._vigilar_actualizaciones()
		if texto := documentacion.pendientes(APP_VERSION):
			wx.CallLater(1500, self._en_hilo_principal, self._ensenar_novedades, texto)
		elif self._config.obtener("este_windows.avisar_devueltos", True):
			wx.CallLater(4000, self._en_hilo_principal, self._mirar_devueltos)

	def _ensenar_novedades(self, texto: str) -> None:
		mostrar_texto(self, "WinAlquimia se ha actualizado", "&Lo que trae esta versión:", texto)

	def _mirar_devueltos(self) -> None:
		"""Después de una actualización grande de Windows, una sola vez: ¿ha vuelto a poner lo que se quitó?"""
		from app.services import devueltos

		if not devueltos.ha_cambiado() or not (hecho := devueltos.aplicada()):
			return

		def al_terminar(hay) -> None:
			devueltos.visto()
			if hay and confirmar(self, f"Windows se ha actualizado a una versión nueva y ha cambiado {len(hay)} cosas de las que elegiste. ¿Quieres verlas?", "Lo que ha cambiado Windows") == wx.ID_YES:
				self.ensenar_devueltos(hay)
		self.ejecutar_en_segundo_plano("mirar qué ha devuelto Windows", lambda _d: devueltos.comparar(*hecho), al_terminar)

	def ensenar_devueltos(self, hay: list) -> None:
		from app.services import devueltos, vivo
		from app.ui.dialogo_devueltos import DialogoDevueltos

		d = DialogoDevueltos(self, hay)
		try:
			elegidos = d.elegidos() if d.ShowModal() == wx.ID_OK else []
		finally:
			if d:                                          # si se ha cerrado la aplicación, ya no existe
				d.Destroy()
		if elegidos:
			self.hacer("vivo", "Volver a quitar", {"sid": vivo.mi_sid(), "restauracion": True}, elevar=True, receta=devueltos.receta_de(elegidos, "Volver a quitar"))

	def _al_cafe(self, _e) -> None:
		if wx.LaunchDefaultBrowser(CAFE):
			self.decir("Gracias. Se ha abierto la página de donaciones en el navegador.")
		else:
			mostrar_mensaje(self, f"No se ha podido abrir el navegador. La página es {CAFE}", "Invítame a un café")

	# ── Trabajos largos ──────────────────────────────────────────────────────

	def _lanzar(self, accion: str, titulo: str, elevar: bool, datos: dict | None = None, destino: str = "", trabajo: str = "", receta: Receta | None = None) -> DialogoProgreso | None:
		destino = destino or self.destino
		trabajo = trabajo or self.trabajo or (str(Path(destino).parent) if destino else "")
		if not trabajo:
			with wx.DirDialog(self, "Carpeta de trabajo, con unos 40 GB libres", style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
				if d.ShowModal() != wx.ID_OK:
					return None
				trabajo = d.GetPath()
				self.poner_trabajo(trabajo)
		try:
			t = Trabajo(accion, receta or self.receta, trabajo, destino, self.contrasena, elevar, self.GetHandle(), datos, self.clave_wifi)
		except SinPermiso:
			mostrar_mensaje(self, "Sin permisos de administrador no se puede hacer. No se ha cambiado nada.", titulo)
			return None
		except OSError as e:
			log.exception("No se pudo arrancar el trabajo")
			mostrar_error(self, f"No se pudo empezar: {e}", titulo)
			return None
		dialogo = DialogoProgreso(self, titulo, t)
		dialogo.ShowModal()
		return dialogo

	def analizar(self) -> None:
		if confirmar(self, "Se abrirá la imagen para sacar la lista completa. Tarda varios minutos y Windows pedirá permisos de administrador. La ISO no se modifica. ¿Empezar?", "Analizar a fondo") != wx.ID_YES:
			return
		d = self._lanzar("analizar", "Analizar a fondo", True)
		if d is None:
			return
		resultado, analisis = d.resultado, d.analisis
		d.Destroy()
		if resultado["fin"] == "bien" and analisis:
			self._analisis = analisis
			(paths.subcarpeta("cache") / f"{self._clave_analisis}.json").write_text(json.dumps(analisis, ensure_ascii=False), encoding="utf-8")
			mostrar_mensaje(self, f"Análisis terminado: {len(analisis['aplicaciones'])} aplicaciones, {len(analisis['componentes'])} componentes, {len(analisis['caracteristicas'])} características y {len(analisis.get('tareas', []))} tareas programadas. Lo que no estaba en el catálogo aparece ahora al final de cada lista.", "Analizar a fondo")
		elif resultado["fin"] == "error":
			mostrar_error(self, resultado["texto"], "Analizar a fondo")

	def crear(self) -> None:
		r = self.receta
		problemas = r.problemas()
		if problemas:
			mostrar_error(self, "\n".join(problemas), "Crear la ISO")
			return
		if not self.destino and not next(s for s in self.secciones if isinstance(s, Crear))._destino():
			return
		if Path(self.destino).resolve() == Path(r.origen).resolve():
			mostrar_error(self, "La ISO nueva no puede ser la misma que la original. Elige otro nombre.", "Crear la ISO")
			return
		permiso = " Windows pedirá permisos de administrador." if r.toca_imagen else ""
		pregunta = r.resumen() + "\n" + ("Puede tardar entre media hora y dos horas, según el equipo." if r.toca_imagen else "Tarda unos minutos.") + permiso + "\n¿Empezar?"
		if confirmar(self, pregunta, "Crear la ISO", peligroso=r.instalacion.activa and r.instalacion.borrar_disco) != wx.ID_YES:
			return
		d = self._lanzar("crear", "Crear la ISO", r.toca_imagen)
		if d is None:
			return
		resultado = d.resultado
		d.Destroy()
		self._contar_resultado(resultado)

	def hacer(self, accion: str, titulo: str, datos: dict, elevar: bool, destino: str = "", receta: Receta | None = None) -> bool:
		"""Un trabajo que no es crear la ISO. Lo pesado va a la carpeta de trabajo; lo demás, a los temporales de la aplicación."""
		pesado = accion in ("pe", "portatil", "bajar_windows")
		d = self._lanzar(accion, titulo, elevar and not _es_pe(), datos, destino, "" if pesado else str(paths.ruta_temporales()), receta)
		if d is None:
			return False
		resultado, self.ultimos_datos = d.resultado, d.analisis or {}
		d.Destroy()
		if accion in ("vivo", "deshacer", "reparar", "programas"):
			self._equipo_mirado = False
		self._contar_resultado(resultado, titulo)
		return resultado["fin"] == "bien"

	# ── Cómo está este equipo ────────────────────────────────────────────────
	def mirar_este_equipo(self) -> None:
		"""Qué hay ya puesto en este Windows, para decirlo en las listas. Una vez, y otra después de cada trabajo que lo cambie."""
		if self._equipo_mirado or _es_pe():
			return
		self._equipo_mirado = True
		from app.services import equipo

		def al_terminar(estado) -> None:
			self.estado_equipo = estado
			if isinstance(self.actual, DeCatalogo):
				self.actual.poner_estado_equipo()
		self.ejecutar_en_segundo_plano("mirar este equipo", lambda _d: equipo.estado(), al_terminar)

	def cambiar_receta(self, receta: Receta) -> bool:
		"""Cambia la que hay por otra sin archivo. ``False`` si se prefiere conservar la que había."""
		if not self._seguro():
			return False
		self._poner_receta(receta, "")
		self.marcar_cambio()
		return True

	def _contar_resultado(self, f: dict, titulo: str = "Crear la ISO") -> None:
		if f["fin"] == "cancelado":
			mostrar_mensaje(self, "Trabajo cancelado." + (" El disco se ha quedado a medias: vuelve a grabarlo antes de usarlo." if titulo.startswith(("Grabar", "Crear Windows")) else " Lo que ya estaba hecho se queda hecho." if titulo in YA_HECHO else " Lo descargado se guarda: al repetirlo seguirá por donde iba." if titulo.startswith("Descargar") else " No ha quedado nada a medias."), titulo)
		elif f["fin"] == "error":
			mostrar_error(self, f["texto"], titulo)
		else:
			partes = ["Terminado en menos de un minuto." if f["minutos"] < 1 else "Terminado en un minuto." if f["minutos"] == 1 else f"Terminado en {f['minutos']} minutos."]
			if f["fallidos"]:
				partes += ["", f"No se ha podido hacer: {len(f['fallidos'])}", *f["fallidos"], "", "Lo demás está hecho."]
			mostrar_texto(self, f"{titulo}: terminado", "&Informe:", "\n".join([*partes, "", "Hecho:", *f["informe"]]), copiable=True)

	# ── Recetas ──────────────────────────────────────────────────────────────

	def poner_perfil(self, perfil: str) -> None:
		if any(getattr(self.receta, s) for s in catalogo.SECCIONES) and confirmar(self, "Se cambiarán las marcas que hay ahora. Lo que hayas añadido y los datos de instalación se conservan. ¿Seguir?", "Perfiles") != wx.ID_YES:
			return
		self.receta.aplicar_perfil(perfil)
		self.marcar_cambio()
		self.actual.cargar()
		datos = next((p for p in catalogo.perfiles() if p["id"] == perfil), None)
		n = sum(len(getattr(self.receta, s)) for s in catalogo.SECCIONES)
		self.decir(f"Perfil {datos['nombre']}: {n} cambios marcados. {datos['que']}" if datos else "Todo desmarcado")

	def _seguro(self) -> bool:
		"""Pregunta si se pierde algo sin guardar. ``True`` si se puede seguir."""
		if not self.cambios:
			return True
		r = confirmar(self, "La receta tiene cambios sin guardar. ¿Guardarla?", NOMBRE_APLICACION, con_cancelar=True)
		return r == wx.ID_NO or (r == wx.ID_YES and self._al_guardar(None))

	def _poner_receta(self, receta: Receta, archivo: str) -> None:
		self.receta, self.archivo, self.cambios, self.contrasena, self.clave_wifi, self.destino = receta, archivo, False, "", "", ""
		origen = next(s for s in self.secciones if isinstance(s, Origen))
		origen.ediciones = []
		self._analisis = {}
		self._titular()
		self._poner_estados()
		self.actual.cargar()

	def _al_nueva(self, _e) -> None:
		if self._seguro():
			self._poner_receta(Receta(), "")
			self.decir("Receta nueva")

	def _al_abrir(self, _e) -> None:
		if not self._seguro():
			return
		with wx.FileDialog(self, "Abrir receta", wildcard=COMODIN, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self.abrir_receta(Path(d.GetPath()))

	def abrir_receta(self, ruta: Path) -> None:
		try:
			receta = Receta.abrir(ruta)
		except (OSError, ValueError):
			log.exception("No se pudo abrir la receta")
			mostrar_error(self, "Ese archivo no es una receta de WinAlquimia o está dañado.", "Abrir receta")
			return
		self._poner_receta(receta, str(ruta))
		self.decir(f"Receta {receta.nombre} abierta")
		if receta.origen and Path(receta.origen).exists():
			cambios = self.cambios
			next(s for s in self.secciones if isinstance(s, Origen)).leer(receta.origen)
			self.cambios = cambios
		elif receta.origen:
			mostrar_mensaje(self, "La receta está bien, pero la ISO con la que se hizo no está en este equipo. Elige la tuya en «Crear un Windows a medida», Windows de partida.", "Abrir receta")

	def abrir_archivos(self, rutas: list[Path]) -> None:
		if rutas and self._seguro():
			self.abrir_receta(rutas[0])

	def _al_guardar(self, _e) -> bool:
		if not self.archivo:
			return self._al_guardar_como(None)
		try:
			self.receta.guardar(Path(self.archivo))
		except OSError as e:
			log.exception("No se pudo guardar la receta")
			mostrar_error(self, f"No se pudo guardar: {e}", "Guardar receta")
			return False
		self.cambios = False
		self._titular()
		self.decir("Receta guardada")
		return True

	def _al_guardar_como(self, _e) -> bool:
		with wx.FileDialog(self, "Guardar receta", defaultFile=self.receta.nombre + EXTENSION, wildcard=COMODIN, style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT) as d:
			if d.ShowModal() != wx.ID_OK:
				return False
			self.archivo = d.GetPath()
		self.receta.nombre = Path(self.archivo).stem
		return self._al_guardar(None)

	def _al_crear(self, _e) -> None:
		self.crear()

	def _al_resumen(self, _e) -> None:
		mostrar_texto(self, "Resumen de la receta", "&Resumen:", self.receta.resumen(), copiable=True)

	# ── Mostrar y cerrar ─────────────────────────────────────────────────────

	def mostrar(self) -> None:
		sitio = wx.GetClientDisplayRect()
		if self.GetSize().x > sitio.width or self.GetSize().y > sitio.height:
			self.Maximize()                                         # la pantalla del Windows PE suele ser pequeña
		elif not sitio.Contains(self.GetRect()):
			self.CentreOnScreen()
		self.Show()
		self.Raise()
		wx.CallAfter(self._en_hilo_principal, traer_al_frente, self.GetHandle())
		wx.CallAfter(self.trabajos.SetFocus)

	def restaurar(self) -> None:
		"""La trae delante cuando se abre la aplicación por segunda vez."""
		if self.IsIconized():
			self.Iconize(False)
		self.Raise()
		if not traer_al_frente(self.GetHandle()):
			self.RequestUserAttention()

	def salir(self) -> None:
		self.Close()

	def _al_salir(self, _e) -> None:
		self.Close()

	def _al_cerrar(self, evento: wx.CloseEvent) -> None:
		if evento.CanVeto() and not self._seguro():
			evento.Veto()
			return
		self._saliendo = True
		self._temporizador_buzon.Stop()
		if self._comprobador is not None:
			self._comprobador.detener()
		self._detener_tareas()
		self._guardar_geometria()
		self._config.guardar()
		log.info("Ventana principal cerrada.")
		self.Destroy()

	# ── Geometría ────────────────────────────────────────────────────────────

	def _restaurar_geometria(self) -> None:
		"""Aplica el tamaño y la posición guardados si siguen siendo visibles."""
		ancho = int(self._config.obtener("ventana.ancho", 900))
		alto = int(self._config.obtener("ventana.alto", 650))
		if ancho < TAMANO_MINIMO[0] or alto < TAMANO_MINIMO[1]:
			ancho, alto = 900, 650
		self.SetSize(wx.Size(ancho, alto))
		if not self._config.obtener("general.recordar_ventana", True):
			self.SetSize(wx.Size(900, 650))
			self.Centre()
			return
		x = int(self._config.obtener("ventana.x", -1))
		y = int(self._config.obtener("ventana.y", -1))
		# Se comprueba un punto de la barra de título: si ese monitor ya no
		# existe, la ventana se centraría en una pantalla que nadie ve.
		if x >= -50 and y >= -50 and wx.Display.GetFromPoint(wx.Point(x + 60, y + 15)) != wx.NOT_FOUND:
			self.SetPosition(wx.Point(x, y))
		else:
			self.Centre()
		if self._config.obtener("ventana.maximizada", False):
			self.Maximize(True)

	def _al_cambiar_geometria(self, evento: wx.Event) -> None:
		"""Recuerda el rectángulo «normal» (ni maximizada ni minimizada)."""
		if self.IsShown() and not self.IsMaximized() and not self.IsIconized():
			self._rect_normal = self.GetRect()
		evento.Skip()

	def _guardar_geometria(self) -> None:
		rect = self._rect_normal or self.GetRect()
		self._config.establecer("ventana.x", rect.x)
		self._config.establecer("ventana.y", rect.y)
		self._config.establecer("ventana.ancho", rect.width)
		self._config.establecer("ventana.alto", rect.height)
		self._config.establecer("ventana.maximizada", bool(self.IsMaximized()))

	def _detener_tareas(self, espera: float = 3.0) -> None:
		"""Pide a los hilos que paren y los espera un tiempo razonable."""
		self._detener.set()
		for hilo in self._hilos:
			hilo.join(timeout=espera)
			if hilo.is_alive():
				log.warning("La tarea %s no terminó a tiempo; se abandona.", hilo.name)

	# ── Tareas en segundo plano ──────────────────────────────────────────────

	def ejecutar_en_segundo_plano(
		self,
		descripcion: str,
		trabajo: Callable[[threading.Event], Any],
		al_terminar: Callable[[Any], None],
	) -> threading.Thread:
		"""Ejecuta ``trabajo(detener)`` en un hilo y entrega el resultado en el hilo principal.

		``trabajo`` NO puede tocar controles; debe consultar ``detener.is_set()``
		en sus bucles para terminar pronto al cerrar la aplicación.
		"""

		def envoltorio() -> None:
			try:
				resultado = trabajo(self._detener)
			except Exception:  # noqa: BLE001 - se registra y se avisa en la interfaz
				log.exception("Falló la tarea «%s»", descripcion)
				wx.CallAfter(self._en_hilo_principal, self._avisar_fallo_tarea, descripcion)
				return
			wx.CallAfter(self._en_hilo_principal, al_terminar, resultado)

		self._hilos = [h for h in self._hilos if h.is_alive()]
		hilo = threading.Thread(target=envoltorio, name=f"tarea-{descripcion}", daemon=True)
		self._hilos.append(hilo)
		hilo.start()
		return hilo

	def _en_hilo_principal(self, funcion: Callable[..., None], *argumentos: Any) -> None:
		"""Ejecuta ``funcion`` solo si la ventana sigue viva (un resultado puede llegar tarde)."""
		if self and not self._saliendo:
			funcion(*argumentos)

	def _avisar_fallo_tarea(self, descripcion: str) -> None:
		self.SetStatusText(_("Error en «{tarea}». Detalles en el registro.").format(tarea=descripcion))
		mostrar_error(
			self,
			_("No se pudo completar «{tarea}». Los detalles están en la carpeta de registros.").format(tarea=descripcion),
			_("Error"),
		)

	# ── Segunda instancia ────────────────────────────────────────────────────

	def _al_revisar_buzon(self, _evento: wx.TimerEvent) -> None:
		"""Atiende las órdenes de una segunda instancia (mostrar, abrir archivos)."""
		try:
			ordenes = self._instancia.recoger_ordenes() if self._instancia else []
			for orden in ordenes:
				if orden.orden == ORDEN_ABRIR:
					self.abrir_archivos([Path(a) for a in orden.argumentos])
				if orden.orden in (ORDEN_MOSTRAR, ORDEN_ABRIR):
					self.restaurar()
		except Exception:  # noqa: BLE001 - el temporizador late toda la sesión; no debe romperla
			log.exception("Error al atender las órdenes de otra instancia")

	# ── Ayuda ────────────────────────────────────────────────────────────────

	def _abrir_carpeta(self, carpeta: Path) -> None:
		if hasattr(os, "startfile"):
			try:
				os.startfile(carpeta)  # noqa: S606 - carpeta propia de la aplicación
			except OSError:
				log.exception("No se pudo abrir la carpeta %s", carpeta)

	def _al_carpeta_datos(self, _evento: wx.CommandEvent | None) -> None:
		self._abrir_carpeta(paths.ruta_datos())

	def _al_carpeta_registros(self, _evento: wx.CommandEvent | None) -> None:
		self._abrir_carpeta(paths.ruta_registros())

	def _al_manual(self, _evento: wx.CommandEvent | None) -> None:
		mostrar_documento(self, "manual", _("Manual de usuario"))

	def _al_teclas(self, _evento: wx.CommandEvent | None) -> None:
		mostrar_documento(self, "teclas", _("Lista de teclas"))

	def _al_novedades(self, _evento: wx.CommandEvent | None) -> None:
		mostrar_documento(self, "novedades", _("Novedades de la versión"))

	def _al_ayuda_contextual(self, _evento: wx.CommandEvent | None) -> None:
		"""Ctrl+H: la ayuda (``SetHelpText``) del control enfocado.

		Requiere ``wx.HelpProvider.Set(ProveedorAyuda())`` al arrancar;
		sin proveedor, ``SetHelpText`` no guarda nada.
		"""
		foco = wx.Window.FindFocus()
		texto = ayuda_efectiva(foco) if foco else ""
		if not texto:
			texto = _("No hay ayuda para este control. Pulsa F1 para abrir el manual.")
		mostrar_mensaje(self, texto, _("Ayuda"))

	def _al_acerca_de(self, _evento: wx.CommandEvent | None) -> None:
		from app.ui.acerca_de import mostrar_acerca_de

		mostrar_acerca_de(self)
