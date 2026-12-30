"""La lista de WinAlquimia: todas las de la aplicación son esta, para que se manejen igual en todas partes.

- Flechas arriba y abajo cambian de fila; izquierda y derecha recorren las columnas de esa fila.
- Control y un número del 1 al 9 lee esa columna.
- El lector de pantalla dice al subir y bajar todas las columnas que se ven, así que de fábrica solo se ven las cortas. Las demás
  se consultan igual: están detrás de las que se ven.
- Si la lista tiene casillas, Espacio marca o desmarca, Control+A lo marca todo y Control+Mayúsculas+A lo desmarca.

Qué se dice al recorrer las columnas, qué columnas hay y en qué orden se elige en Opciones, Listas. Se guarda por lista y se
aplica al momento a las que ya estén abiertas.
"""
from __future__ import annotations

import weakref
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

import wx

from app.core.config import VALORES_POR_DEFECTO, Configuracion
from app.ui.accesibilidad import crear_campo, voz
from app.ui.accesibilidad.composicion import PreferenciasLectura, componer_anuncio_celda
from app.ui.accesibilidad.lista import ListaAccesible

_config: Configuracion | None = None
_vivas: weakref.WeakSet[Lista] = weakref.WeakSet()


@dataclass(frozen=True)
class Definicion:
	"""Una lista de la aplicación, para poder ofrecer sus columnas en Opciones aunque no esté abierta."""
	clave: str
	nombre: str
	columnas: tuple[tuple[str, int], ...]           # cabecera y ancho; la primera es la que da nombre a la fila y no se puede quitar
	visibles: int = 9                               # cuántas se ven de fábrica

	@property
	def cabeceras(self) -> tuple[str, ...]:
		return tuple(c for c, _a in self.columnas)


DEFINICIONES: dict[str, Definicion] = {d.clave: d for d in (
	Definicion("secciones", "Secciones de la ventana", (("Sección", 260), ("Estado", 160)), 1),
	Definicion("ediciones", "Ediciones de Windows", (("Edición", 260), ("Versión", 130), ("Idioma", 80), ("Tamaño", 90), ("Arquitectura", 100)), 3),
	Definicion("catalogo", "Aplicaciones, componentes, servicios, ajustes y programas", (("Nombre", 420), ("Aviso", 100), ("Grupo", 150), ("Perfiles", 160), ("Para qué sirve", 400), ("En este equipo", 160)), 2),
	Definicion("anadidos", "Elementos añadidos a la ISO", (("Qué", 380), ("Tipo", 160), ("Detalle", 200))),
	Definicion("complementos", "Complementos de NVDA", (("Complemento", 380), ("Tamaño", 100), ("Estado", 120), ("Voz", 100))),
	Definicion("discos", "Discos", (("Disco", 260), ("Tamaño", 90), ("Conexión", 90), ("Contiene", 300), ("Número", 80)), 4),
	Definicion("pe", "Contenido del Windows PE", (("Qué", 380), ("Tipo", 140), ("Dónde", 200))),
	Definicion("acciones", "Acciones", (("Acción", 360), ("Explicación", 460)), 1),
	Definicion("imagenes", "Imágenes oficiales de Microsoft", (("Windows", 260), ("Versión", 120), ("Idioma", 160), ("Procesador", 110), ("Tamaño", 90), ("Ediciones", 300)), 5),
	Definicion("actualizaciones", "Actualizaciones oficiales de Microsoft", (("Actualización", 520), ("Fecha", 100), ("Tamaño", 90), ("Clase", 160), ("Producto", 160)), 3),
	Definicion("devueltos", "Lo que ha devuelto Windows", (("Nombre", 380), ("Tipo", 140), ("Cómo está ahora", 200))),
	Definicion("mantenimiento", "Reparaciones y limpiezas", (("Tarea", 340), ("Tipo", 90), ("Ocupa", 130), ("Para qué sirve", 460)), 3),
	Definicion("instalados", "Windows de otros discos", (("Windows", 320), ("Unidad", 80), ("Estado", 150), ("Disco", 70)), 3),
	Definicion("rescate", "Reparaciones de un Windows que no arranca", (("Reparación", 360), ("Tipo", 100), ("Para qué sirve", 460)), 1),
	Definicion("programas_equipo", "Programas de este equipo", (("Programa", 340), ("Versión nueva", 130), ("Versión", 130), ("Origen", 90), ("Identificador", 280)), 2),
	Definicion("inicio", "Lo que arranca con Windows", (("Programa", 320), ("Estado", 90), ("Para quién", 140), ("Qué abre", 460)), 2),
	Definicion("copia", "Copia antes de formatear", (("Qué", 300), ("Ocupa", 110), ("Qué lleva", 460)), 2),
	Definicion("apartados", "Apartados del manual", (("Apartado", 250), ("Dentro de", 200)), 1),
	Definicion("programas", "Programas del escritorio de Windows PE", (("Programa", 380), ("Dónde está", 300)), 1),
	Definicion("ventanas", "Ventanas abiertas en Windows PE", (("Ventana", 500),)),
	Definicion("columnas", "Columnas de cada lista, en Opciones", (("Columna", 300), ("Se enseña", 120))),
)}


def usar(config: Configuracion) -> None:
	"""De dónde salen las preferencias. Sin llamarla valen las de fábrica."""
	global _config
	_config = config


def _opcion(clave: str) -> bool:
	return bool(_config.obtener(f"listas.{clave}", True) if _config else VALORES_POR_DEFECTO["listas"][clave])


def preferencias() -> PreferenciasLectura:
	return PreferenciasLectura(_opcion("numero_fila"), _opcion("cabecera"), _opcion("contenido"))


def columnas_de(clave: str) -> list[int]:
	"""Las columnas que se enseñan, por su posición en la definición y en el orden elegido. La primera está siempre."""
	cabeceras = DEFINICIONES[clave].cabeceras
	guardadas = _config.obtener("listas.columnas", {}).get(clave) if _config else None
	if not isinstance(guardadas, list):
		return list(range(min(DEFINICIONES[clave].visibles, len(cabeceras))))
	orden = list(dict.fromkeys(cabeceras.index(c) for c in guardadas if c in cabeceras))
	return orden if 0 in orden else [0, *orden]


def guardar_columnas(clave: str, orden: Sequence[int]) -> None:
	"""Si es lo de fábrica no se guarda nada, por si otra versión lo cambia."""
	if _config is None:
		return
	todas, cabeceras = _config.obtener("listas.columnas", {}), DEFINICIONES[clave].cabeceras
	if list(orden) == list(range(min(DEFINICIONES[clave].visibles, len(cabeceras)))):
		todas.pop(clave, None)
	else:
		todas[clave] = [cabeceras[c] for c in orden]
	_config.establecer("listas.columnas", todas)


def refrescar_todas() -> None:
	"""Pone al día las listas abiertas después de cambiar las opciones."""
	for lista in list(_vivas):
		if lista:
			lista.aplicar_columnas()


class Lista(ListaAccesible):
	"""Una lista con columnas. Las filas se dan siempre en el orden de la definición; lo que se ve lo decide quien la usa."""

	def __init__(self, padre: wx.Window, clave: str, nombre: str = "", casillas: bool = False, name: str = ""):
		self.definicion, self._filas, self._orden = DEFINICIONES[clave], [], []
		self.pintando = False
		self.al_entrar: Callable[[], None] | None = None                # Intro o doble clic
		self.al_marcar: Callable[[int, bool], bool | None] | None = None   # ``False``: esa no se puede marcar
		self.en_bloque = False                                           # se están marcando todas a la vez
		self.al_enfocar: Callable[[int], None] | None = None
		self.teclas: dict[int, Callable[[], None]] = {}                  # Suprimir, F5...
		super().__init__(padre, nombre or name, con_casillas=casillas, leer_preferencias=preferencias, anunciar_casillas=False)
		self._poner_columnas()
		self.SetMinSize(self.FromDIP(wx.Size(-1, 90)))
		# El Intro no llega a EVT_KEY_DOWN en una ventana: Windows lo reserva para el botón por defecto, aunque no haya ninguno
		self.Bind(wx.EVT_CHAR_HOOK, self._al_gancho)
		self.Bind(wx.EVT_LEFT_DCLICK, self._al_doble_clic)
		self.Bind(wx.EVT_LIST_ITEM_FOCUSED, self._al_foco)
		if casillas:
			self.Bind(wx.EVT_LIST_ITEM_CHECKED, lambda e: self._marcada(e, True))
			self.Bind(wx.EVT_LIST_ITEM_UNCHECKED, lambda e: self._marcada(e, False))
		_vivas.add(self)

	# ── Columnas ─────────────────────────────────────────────────────────────
	def _poner_columnas(self) -> None:
		self._orden = columnas_de(self.definicion.clave)
		for n, c in enumerate(self._orden):
			cabecera, ancho = self.definicion.columnas[c]
			self.InsertColumn(n, cabecera, width=self.FromDIP(ancho))

	def aplicar_columnas(self) -> None:
		if columnas_de(self.definicion.clave) == self._orden:
			return
		foco, marcadas = self.fila_actual(), set(self.filas_marcadas())
		self.pintando = True
		try:
			self.DeleteAllItems()
			self.DeleteAllColumns()
			self.reiniciar_columna()
			self._poner_columnas()
		finally:
			self.pintando = False
		self.poner(self._filas, foco, marcadas)

	def _orden_columnas(self) -> list[int]:
		"""Las que se ven y, detrás, las que no: se pueden consultar sin que el lector las diga en cada fila."""
		return list(range(len(self.definicion.columnas) if _opcion("ocultas") else len(self._orden)))

	def _cual(self, posicion: int) -> int:
		return [*self._orden, *(c for c in range(len(self.definicion.columnas)) if c not in self._orden)][posicion]

	def anunciar_celda(self, fila: int, columna: int) -> None:
		if not self._filas:
			voz.hablar("Lista vacía", canal=voz.NAVEGACION)
		elif 0 <= fila < len(self._filas):
			c = self._cual(columna)
			dato = self._filas[fila][c] if c < len(self._filas[fila]) else ""
			voz.hablar(componer_anuncio_celda(fila, self.definicion.columnas[c][0], dato, preferencias()), canal=voz.NAVEGACION)

	# ── Contenido ────────────────────────────────────────────────────────────
	def poner(self, filas: Sequence[Sequence[str]], foco: int = 0, marcadas: set[int] | frozenset[int] = frozenset()) -> None:
		"""Cambia todo el contenido sin avisar de cada marca ni de cada foco."""
		self._filas = [tuple(f) for f in filas]
		self.pintando = True
		try:
			self.reemplazar_filas([[f[c] if c < len(f) else "" for c in self._orden] for f in self._filas], conservar_foco=False)
			for n in marcadas:
				if 0 <= n < len(self._filas):
					self.CheckItem(n, True)
			if self._filas:
				self.enfocar_fila(min(max(0, foco), len(self._filas) - 1), anunciar=False)
		finally:
			self.pintando = False

	def elegida(self) -> int:
		"""La fila en la que se está, o -1 si la lista está vacía."""
		n = self.fila_actual()
		return n if 0 <= n < len(self._filas) else wx.NOT_FOUND

	def elegir(self, n: int) -> None:
		"""Va a una fila sin que cuente como un movimiento de la persona."""
		self.pintando = True
		try:
			self.enfocar_fila(n, anunciar=False)
		finally:
			self.pintando = False

	def cambiar(self, n: int, columna: int, texto: str) -> None:
		"""Cambia una celda por su posición en la definición, se enseñe o no."""
		if 0 <= n < len(self._filas):
			fila = list(self._filas[n]) + [""] * (columna + 1 - len(self._filas[n]))
			if fila[columna] == texto:
				return
			fila[columna] = texto
			self._filas[n] = tuple(fila)
			if columna in self._orden:
				self.actualizar_celda(n, self._orden.index(columna), texto)

	# ── Teclado ──────────────────────────────────────────────────────────────
	def _al_gancho(self, evento: wx.KeyEvent) -> None:
		tecla, mods = evento.GetKeyCode(), evento.GetModifiers()
		if mods == wx.MOD_NONE and tecla in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and self.al_entrar:
			self.al_entrar()
		elif mods == wx.MOD_NONE and tecla in self.teclas:
			self.teclas[tecla]()
		elif tecla == ord("A") and self._con_casillas and mods in (wx.MOD_CONTROL, wx.MOD_CONTROL | wx.MOD_SHIFT):
			self.todas(mods == wx.MOD_CONTROL)
		else:
			evento.Skip()

	def _al_doble_clic(self, evento: wx.MouseEvent) -> None:
		if self.al_entrar and self.elegida() != wx.NOT_FOUND:
			self.al_entrar()
		else:
			evento.Skip()

	def _al_foco(self, evento: wx.ListEvent) -> None:
		if not self.pintando and self.al_enfocar:
			self.al_enfocar(evento.GetIndex())
		evento.Skip()

	# ── Casillas ─────────────────────────────────────────────────────────────
	def _marcada(self, evento: wx.ListEvent, si: bool) -> None:
		n = evento.GetIndex()
		if not self.pintando:
			if self.al_marcar:
				self.al_marcar(n, si)
			if _opcion("decir_marcas") and self.HasFocus():
				voz.hablar("marcado" if si else "no marcado", canal=voz.NAVEGACION)
		evento.Skip()

	def todas(self, marcar: bool) -> None:
		"""Marca o desmarca todo lo que se ve y lo dice una sola vez."""
		if not self._con_casillas:
			return
		self.poner_marcas(range(len(self._filas)), marcar)
		fuera = []
		if self.al_marcar:
			self.en_bloque = True
			try:
				fuera = [n for n in range(len(self._filas)) if self.al_marcar(n, marcar) is False]
			finally:
				self.en_bloque = False
			self.poner_marcas(fuera, not marcar)
		voz.hablar(f"{len(self._filas) - len(fuera)} {'marcados' if marcar else 'desmarcados'}" + (f". {len(fuera)} no, porque no van con otros" if fuera else ""), canal=voz.NAVEGACION)

	def poner_marcas(self, filas: Iterable[int], marcar: bool) -> None:
		"""Cambia casillas sin avisar a nadie."""
		self.pintando = True
		try:
			for n in filas:
				self.CheckItem(n, marcar)
		finally:
			self.pintando = False


def crear_lista(padre: wx.Window, etiqueta: str, clave: str, ayuda: str, casillas: bool = False, sizer: wx.Sizer | None = None, proporcion: int = 1) -> Lista:
	"""La etiqueta y, justo después, la lista: así el lector de pantalla le da nombre."""
	mas = " Izquierda y derecha recorren las columnas, y Control con un número lee esa columna."
	texto, lista = crear_campo(padre, etiqueta, Lista, clave, casillas=casillas, ayuda=ayuda + mas + (" Espacio marca o desmarca." if casillas and "Espacio" not in ayuda else ""))
	if sizer is not None:
		sizer.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		sizer.Add(lista, proporcion, wx.EXPAND | wx.ALL, 6)
	return lista
