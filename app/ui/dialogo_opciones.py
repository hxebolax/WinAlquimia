"""Opciones: a la izquierda un árbol de categorías; a la derecha, lo de la elegida.

Añadir una opción es añadirla a ``PAGINAS`` y poner su valor de fábrica en ``app/core/config.py``. Nada se guarda hasta pulsar Guardar.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import wx

from app.core import paths
from app.core.config import VALORES_POR_DEFECTO, Configuracion
from app.ui import listas
from app.ui.accesibilidad import crear_campo, crear_selector_ruta, mostrar_error, preparar_dialogo

log = logging.getLogger(__name__)
CASILLA, NUMERO, TEXTO, ELEGIR, CARPETA = "casilla", "numero", "texto", "elegir", "carpeta"


@dataclass(frozen=True)
class Opcion:
	clave: str
	tipo: str
	etiqueta: str
	ayuda: str
	valores: tuple = ()                    # ELEGIR: (valor, texto); NUMERO: (mínimo, máximo)


# (nombre, categoría de la que cuelga, opciones)
PAGINAS: tuple[tuple[str, str, tuple[Opcion, ...]], ...] = (
	("General", "", (
		Opcion("general.anunciar_arranque", CASILLA, "Decir que se está &iniciando", "Al abrir WinAlquimia, el lector de pantalla lo dice mientras se prepara la ventana."),
		Opcion("general.recordar_ventana", CASILLA, "&Recordar el tamaño y el sitio de la ventana", "Se abre como la dejaste, también con el mismo trabajo elegido arriba. Sin marcar, se abre siempre centrada, con el tamaño normal y en el primer trabajo."),
		Opcion("este_windows.avisar_devueltos", CASILLA, "Avisar si &Windows devuelve lo que quité", "Las actualizaciones grandes suelen volver a poner aplicaciones y ajustes. Después de una, WinAlquimia lo compara con la última receta aplicada a este Windows y te avisa."),
	)),
	("Carpetas", "", (
		Opcion("general.carpeta_trabajo", CARPETA, "Carpeta de tra&bajo:", "Donde se monta la imagen mientras se crea una ISO. Hacen falta unos 40 GB libres. En blanco, se usa la carpeta de la ISO nueva."),
		Opcion("descargas.carpeta", CARPETA, "Carpeta de &descargas:", "Donde se guardan las ISO y las actualizaciones bajadas de Microsoft. En blanco, la carpeta Descargas de Windows."),
	)),
	("Listas", "", ()),
	("Lectura por columnas", "Listas", (
		Opcion("listas.numero_fila", CASILLA, "Decir el &número de la fila", "Por ejemplo: Fila 3. Vale para todas las listas al pulsar izquierda, derecha o Control con un número."),
		Opcion("listas.cabecera", CASILLA, "Decir el nombre de la co&lumna", "Por ejemplo: Tamaño."),
		Opcion("listas.contenido", CASILLA, "Decir el contenid&o de la columna", "Por ejemplo: 8 GB. Si quitas las tres, se dice igualmente el contenido."),
		Opcion("listas.ocultas", CASILLA, "Poder consultar también las columnas que no se &ven", "Las columnas que no se ven no se dicen al subir y bajar, pero se llega a ellas con la flecha derecha, detrás de las demás."),
		Opcion("listas.decir_marcas", CASILLA, "&Decir «marcado» o «no marcado» al pulsar Espacio", "Tu lector de pantalla ya suele decirlo. Márcalo solo si el tuyo se calla."),
	)),
	("Columnas de cada lista", "Listas", ()),
	("Actualizaciones", "", (
		Opcion("actualizaciones.al_iniciar", CASILLA, "Buscar actualizaciones &automáticamente", "Al abrir la aplicación y cada cierto tiempo. Si hay una versión nueva te pregunta; nunca se instala sola."),
		Opcion("actualizaciones.cada_horas", NUMERO, "Cada cuántas &horas:", "Entre 1 y 720. Un día son 24.", (1, 720)),
		Opcion("actualizaciones.origen", ELEGIR, "De &dónde se descargan:", "Venga de donde venga, una versión solo se instala si lleva la firma del autor.",
			   (("ambos", "Servidor del autor y, si no responde, GitHub"), ("servidor", "Solo el servidor del autor"), ("github", "Solo GitHub"), ("personalizada", "Otra dirección"))),
		Opcion("actualizaciones.url", TEXTO, "Otra di&rección:", "La dirección completa de un archivo version.json, que empiece por https. Solo se usa si arriba eliges «Otra dirección»."),
	)),
	("Registro", "", (
		Opcion("registro.nivel", ELEGIR, "Cuánto se a&punta:", "El registro sirve para averiguar qué ha fallado. No lleva contraseñas ni claves.",
			   (("INFO", "Lo normal"), ("DEBUG", "Todo, para buscar un fallo"), ("WARNING", "Solo los avisos y errores"))),
	)),
)


def _fabrica(clave: str) -> Any:
	valor: Any = VALORES_POR_DEFECTO
	for parte in clave.split("."):
		valor = valor[parte]
	return valor


class DialogoOpciones(wx.Dialog):
	def __init__(self, padre: wx.Window | None, config: Configuracion, buscar_ahora: Callable[[str, str], None] | None = None, categoria: str = ""):
		super().__init__(padre, title="Opciones", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self._config, self._buscar_ahora = config, buscar_ahora
		self.controles: dict[str, tuple[Opcion, wx.Window]] = {}
		self.nodos: dict[str, wx.TreeItemId] = {}
		orden, medio, izquierda = wx.BoxSizer(wx.VERTICAL), wx.BoxSizer(wx.HORIZONTAL), wx.BoxSizer(wx.VERTICAL)
		_, self.arbol = crear_campo(self, "Ca&tegorías:", wx.TreeCtrl, style=wx.TR_HIDE_ROOT | wx.TR_HAS_BUTTONS | wx.TR_LINES_AT_ROOT | wx.TR_SINGLE,
									ayuda="Flechas para elegir una categoría; derecha la abre e izquierda la cierra. Tabulador pasa a sus opciones.")
		izquierda.Add(self.GetChildren()[0], 0, wx.ALL, 6)
		izquierda.Add(self.arbol, 1, wx.EXPAND | wx.ALL, 6)
		self.arbol.SetMinSize(self.FromDIP(wx.Size(230, 380)))
		# No es un Simplebook: al cambiar de página pone el foco en ella, y las flechas sacarían del árbol a quien está eligiendo
		self.libro, self.paginas = wx.Panel(self), []
		self.libro.SetSizer(wx.BoxSizer(wx.VERTICAL))
		self.libro.SetMinSize(self.FromDIP(wx.Size(520, 380)))
		medio.Add(izquierda, 0, wx.EXPAND)
		medio.Add(self.libro, 1, wx.EXPAND | wx.ALL, 6)
		orden.Add(medio, 1, wx.EXPAND)
		raiz = self.arbol.AddRoot("Opciones")
		for n, (nombre, de, opciones) in enumerate(PAGINAS):
			self.nodos[nombre] = self.arbol.AppendItem(self.nodos[de] if de else raiz, nombre, data=n)
			p = self._pagina(nombre, opciones)
			self.paginas.append(p)
			self.libro.GetSizer().Add(p, 1, wx.EXPAND)
		self.arbol.ExpandAll()
		botones = wx.BoxSizer(wx.HORIZONTAL)
		for id_, texto, ayuda, accion in ((wx.ID_OK, "&Guardar", "Guarda los cambios y los aplica al momento.", self._guardar), (wx.ID_CANCEL, "&Cancelar", "Cierra sin cambiar nada.", None),
										  (wx.ID_ANY, "Valores de &fábrica", "Pone todas las opciones como venían. No se guarda hasta pulsar Guardar.", self._de_fabrica)):
			b = wx.Button(self, id_, texto)
			b.SetHelpText(ayuda)
			if accion:
				b.Bind(wx.EVT_BUTTON, lambda _e, x=accion: x())
			if id_ == wx.ID_OK:
				b.SetDefault()
			botones.Add(b, 0, wx.ALL, 6)
		orden.Add(botones, 0, wx.ALIGN_RIGHT)
		self.SetSizerAndFit(orden)                                 # con todas a la vista: así cabe cualquiera
		alto = max(p.GetBestSize().height for p in self.paginas)
		self.libro.SetMinSize(wx.Size(max(p.GetBestSize().width for p in self.paginas), max(alto, self.FromDIP(380))))
		self._ensenar(0)
		self.SetSizerAndFit(orden)
		self.arbol.Bind(wx.EVT_TREE_SEL_CHANGED, self._al_elegir)
		self.arbol.SelectItem(self.nodos.get(categoria) or self.nodos["General"])
		self._ajustar()
		preparar_dialogo(self, foco_inicial=self.arbol)
		self.CentreOnParent()

	# ── Construir ────────────────────────────────────────────────────────────
	def _pagina(self, nombre: str, opciones: tuple[Opcion, ...]) -> wx.Panel:
		p, orden = wx.Panel(self.libro), wx.BoxSizer(wx.VERTICAL)
		p.SetSizer(orden)
		for o in opciones:
			if o.tipo == CASILLA:
				c = wx.CheckBox(p, label=o.etiqueta)
				c.SetHelpText(o.ayuda)
				orden.Add(c, 0, wx.ALL, 6)
			elif o.tipo == NUMERO:
				_, c = crear_campo(p, o.etiqueta, wx.SpinCtrl, min=o.valores[0], max=o.valores[1], sizer=orden, expandir=False, ayuda=o.ayuda)
			elif o.tipo == ELEGIR:
				_, c = crear_campo(p, o.etiqueta, wx.Choice, choices=[t for _v, t in o.valores], sizer=orden, ayuda=o.ayuda)
			elif o.tipo == CARPETA:
				_, c, boton = crear_selector_ruta(p, o.etiqueta, ayuda=o.ayuda, sizer=orden)
				boton.SetLabel({"general.carpeta_trabajo": "Elegir la de traba&jo...", "descargas.carpeta": "Elegir la de de&scargas..."}[o.clave])
			else:
				_, c = crear_campo(p, o.etiqueta, wx.TextCtrl, sizer=orden, ayuda=o.ayuda)
			self.controles[o.clave] = o, c
			self._poner(o, c, self._config.obtener(o.clave))
		if nombre == "Listas":
			self._texto(p, orden, "&Sobre las listas:", "Todas las listas de WinAlquimia se manejan igual.\n\nArriba y abajo cambian de fila. Izquierda y derecha recorren sus columnas. Control con un número del 1 al 9 lee esa columna.\n\n"
						"Si tiene casillas, Espacio marca o desmarca, Control+A lo marca todo y Control+Mayúsculas+A lo desmarca.\n\nEn Lectura por columnas eliges qué se dice, y en Columnas de cada lista, cuáles se ven y en qué orden.")
		elif nombre == "Columnas de cada lista":
			self._pagina_columnas(p, orden)
		elif nombre == "Actualizaciones" and self._buscar_ahora:
			self._boton(p, orden, "&Buscar ahora", "Mira si hay una versión nueva en el sitio elegido arriba, aunque todavía no hayas guardado.", self._buscar)
			self.controles["actualizaciones.origen"][1].Bind(wx.EVT_CHOICE, lambda _e: self._ajustar())
		elif nombre == "Registro":
			self._boton(p, orden, "&Abrir la carpeta de registros", "La abre en el Explorador.", lambda: os.startfile(paths.ruta_registros()))  # noqa: S606 - carpeta propia
		return p

	def _texto(self, p: wx.Panel, orden: wx.Sizer, etiqueta: str, texto: str) -> None:
		t, c = crear_campo(p, etiqueta, wx.TextCtrl, value=texto, style=wx.TE_MULTILINE | wx.TE_READONLY, ayuda="Se lee con las flechas.")
		orden.Add(t, 0, wx.ALL, 6)
		orden.Add(c, 1, wx.EXPAND | wx.ALL, 6)

	def _boton(self, p: wx.Panel, orden: wx.Sizer, texto: str, ayuda: str, accion: Callable[[], None]) -> wx.Button:
		b = wx.Button(p, label=texto)
		b.SetHelpText(ayuda)
		b.Bind(wx.EVT_BUTTON, lambda _e: accion())
		orden.Add(b, 0, wx.ALL, 6)
		return b

	def _pagina_columnas(self, p: wx.Panel, orden: wx.Sizer) -> None:
		self._definidas = [d for d in listas.DEFINICIONES.values() if len(d.columnas) > 1 and d.clave != "columnas"]
		# De cada lista, todas sus columnas en orden y si se ven
		self._columnas = {d.clave: self._con_ocultas(d, listas.columnas_de(d.clave)) for d in self._definidas}
		_, self.cual = crear_campo(p, "&Lista:", wx.Choice, choices=[d.nombre for d in self._definidas], sizer=orden, ayuda="Elige de qué lista quieres cambiar las columnas.")
		self.cual.SetSelection(0)
		self.cual.Bind(wx.EVT_CHOICE, lambda _e: self._pintar_columnas())
		self.columnas = listas.crear_lista(p, "C&olumnas:", "columnas", "Espacio enseña u oculta una columna. La primera está siempre, porque es la que da nombre a cada fila. Lo que se ve es lo que se dice al subir y bajar.", casillas=True, sizer=orden)
		self.columnas.al_marcar = self._marcar_columna
		fila = wx.BoxSizer(wx.HORIZONTAL)
		orden.Add(fila)
		self._boton(p, fila, "&Subir", "Pone antes la columna elegida.", lambda: self._mover(-1))
		self._boton(p, fila, "&Bajar", "Pone después la columna elegida.", lambda: self._mover(1))
		self._boton(p, fila, "Como v&enían", "Devuelve las columnas de esta lista a como venían de fábrica.", self._columnas_de_fabrica)
		self._pintar_columnas()

	@staticmethod
	def _con_ocultas(d: listas.Definicion, ven: list[int]) -> list[list]:
		return [[c, True] for c in ven] + [[c, False] for c in range(len(d.columnas)) if c not in ven]

	# ── Columnas ─────────────────────────────────────────────────────────────
	@property
	def _definicion(self) -> listas.Definicion:
		return self._definidas[self.cual.GetSelection()]

	def _pintar_columnas(self, foco: int = 0) -> None:
		d = self._definicion
		filas = self._columnas[d.clave]
		self.columnas.poner([(d.cabeceras[c], "Se ve" if si else "No se ve") for c, si in filas], foco, {n for n, (_c, si) in enumerate(filas) if si})

	def _marcar_columna(self, n: int, si: bool) -> None:
		filas = self._columnas[self._definicion.clave]
		if filas[n][0] == 0 and not si:
			self._pintar_columnas(n)                       # la que da nombre a la fila no se puede quitar
			listas.voz.hablar("Esta columna se ve siempre", canal=listas.voz.NAVEGACION)
			return
		filas[n][1] = si
		self.columnas.cambiar(n, 1, "Se ve" if si else "No se ve")

	def _mover(self, cuanto: int) -> None:
		filas, n = self._columnas[self._definicion.clave], self.columnas.elegida()
		if 0 <= n < len(filas) and 0 <= n + cuanto < len(filas):
			filas[n], filas[n + cuanto] = filas[n + cuanto], filas[n]
			self._pintar_columnas(n + cuanto)
			listas.voz.hablar(f"{self._definicion.cabeceras[filas[n + cuanto][0]]}, puesto {n + cuanto + 1} de {len(filas)}", canal=listas.voz.NAVEGACION)

	def _columnas_de_fabrica(self) -> None:
		d = self._definicion
		self._columnas[d.clave] = self._con_ocultas(d, list(range(min(d.visibles, len(d.columnas)))))
		self._pintar_columnas()

	# ── Valores ──────────────────────────────────────────────────────────────
	@staticmethod
	def _poner(o: Opcion, c: wx.Window, valor: Any) -> None:
		if o.tipo == ELEGIR:
			c.SetSelection(next((n for n, (v, _t) in enumerate(o.valores) if v == valor), 0))
		elif o.tipo in (TEXTO, CARPETA):
			c.ChangeValue(str(valor))
		else:
			c.SetValue(valor if o.tipo == CASILLA else int(valor))

	def leer(self, clave: str) -> Any:
		o, c = self.controles[clave]
		if o.tipo == ELEGIR:
			return o.valores[c.GetSelection()][0]
		return c.GetValue().strip() if o.tipo in (TEXTO, CARPETA) else c.GetValue()

	def _ajustar(self) -> None:
		self.controles["actualizaciones.url"][1].Enable(self.leer("actualizaciones.origen") == "personalizada")

	def _al_elegir(self, evento: wx.TreeEvent) -> None:
		if self.arbol and evento.GetItem().IsOk():                # al destruirse el cuadro, el árbol avisa una última vez
			self._ensenar(self.arbol.GetItemData(evento.GetItem()))
		evento.Skip()

	def _ensenar(self, cual: int) -> None:
		for n, p in enumerate(self.paginas):
			p.Show(n == cual)
		self.libro.Layout()

	def ir_a(self, clave: str) -> None:
		"""Enseña la categoría de una opción y pone el foco en ella."""
		self.arbol.SelectItem(self.nodos[next(n for n, _de, oo in PAGINAS if any(o.clave == clave for o in oo))])
		self.controles[clave][1].SetFocus()

	def _de_fabrica(self) -> None:
		for clave, (o, c) in self.controles.items():
			self._poner(o, c, _fabrica(clave))
		for d in self._definidas:
			self._columnas[d.clave] = self._con_ocultas(d, list(range(min(d.visibles, len(d.columnas)))))
		self._pintar_columnas()
		self._ajustar()
		listas.voz.hablar("Opciones como venían. Falta guardarlas", canal=listas.voz.NAVEGACION)

	def problema(self) -> tuple[str, str] | None:
		"""La primera opción que no vale y por qué."""
		if self.leer("actualizaciones.origen") == "personalizada" and not self.leer("actualizaciones.url").lower().startswith("https://"):
			return "actualizaciones.url", "La dirección tiene que ser completa y empezar por https."
		for clave in ("general.carpeta_trabajo", "descargas.carpeta"):
			if (ruta := self.leer(clave)) and not os.path.isdir(ruta):
				return clave, f"No existe la carpeta {ruta}."
		return None

	def _guardar(self) -> None:
		if mal := self.problema():
			mostrar_error(self, mal[1], "Opciones")
			self.ir_a(mal[0])
			return
		self.guardar()
		if self.IsModal():
			self.EndModal(wx.ID_OK)

	def guardar(self) -> None:
		for clave in self.controles:
			self._config.establecer(clave, self.leer(clave))
		for d in self._definidas:
			listas.guardar_columnas(d.clave, [c for c, si in self._columnas[d.clave] if si])
		self._config.guardar()

	def _buscar(self) -> None:
		if (mal := self.problema()) and mal[0] == "actualizaciones.url":
			mostrar_error(self, mal[1], "Opciones")
			self.ir_a(mal[0])
		else:
			self._buscar_ahora(self.leer("actualizaciones.origen"), self.leer("actualizaciones.url"))
