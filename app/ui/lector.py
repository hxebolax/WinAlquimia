"""La sección del lector de pantalla: el Narrador o el NVDA de la persona, con su voz y sus complementos."""
from __future__ import annotations

from pathlib import Path

import wx

from app.services import discos, nvda
from app.ui.accesibilidad import crear_campo, mostrar_error
from app.ui.secciones import Seccion


class Lector(Seccion):
	titulo = "Lector de pantalla"

	def construir(self) -> None:
		_, self.nvda = crear_campo(self, "N&VDA:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="El NVDA que se pondrá en el Windows nuevo. Arranca solo, también en la pantalla de inicio de sesión.")
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Usar &mi NVDA", "El instalado en este equipo, con tu voz, tus gestos, tus diccionarios y tu configuración.", self._mio, fila)
		self.boton("Una copia p&ortátil...", "La carpeta de un NVDA portátil, con la configuración que lleve dentro.", self._copia, fila)
		self.boton("Un i&nstalador...", "El que hayas bajado de nvaccess.org. Se instala con la configuración de fábrica y no puede hablar durante la instalación.", self._instalador, fila)
		self.boton("&Quitar NVDA", "No poner NVDA.", lambda: self._poner("", "", []), fila)
		self.durante = self.casilla("NVDA habla durante la ins&talación de Windows", "Desde la primera pantalla del instalador, con tu misma voz. No va con el Narrador a la vez.", "instalacion", "nvda_instalador")
		texto, self.lista = crear_campo(self, "&Complementos que lleva:", wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL,
										ayuda="Espacio marca o desmarca. Van al Windows nuevo. Durante la instalación solo se usa el que da la voz.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.lista, 1, wx.EXPAND | wx.ALL, 6)
		self.lista.EnableCheckBoxes(True)
		self.lista.InsertColumn(0, "Complemento", width=self.FromDIP(380))
		self.lista.InsertColumn(1, "Tamaño", width=self.FromDIP(100))
		self.lista.Bind(wx.EVT_LIST_ITEM_CHECKED, lambda e: self._marcar(e.GetIndex(), True))
		self.lista.Bind(wx.EVT_LIST_ITEM_UNCHECKED, lambda e: self._marcar(e.GetIndex(), False))
		self.narrador = self.casilla("El Na&rrador habla durante la instalación", "El de Windows, con voz en tu idioma, desde la primera pantalla. Si has elegido que hable NVDA, el Narrador no se abre.", "instalacion", "narrador")
		self.sesion = self.casilla("El Narrador habla en la pantalla de &inicio de sesión", "Para escribir la contraseña con voz. Con NVDA no hace falta.", "instalacion", "narrador_sesion")
		self.hay: list[nvda.Complemento] = []
		self._de, self._pintando = "", False

	def cargar(self) -> None:
		i = self.receta.instalacion
		self.narrador.SetValue(i.narrador)
		self.sesion.SetValue(i.narrador_sesion)
		self.durante.SetValue(i.nvda_instalador)
		self.durante.Enable(bool(i.nvda_config))
		self.nvda.SetValue((f"{i.nvda}, con la configuración de {i.nvda_config}" if i.nvda_config else i.nvda) or "Ninguno")
		if self._de != i.nvda_config:
			self._de = i.nvda_config
			self.hay = nvda.complementos(Path(i.nvda_config)) if i.nvda_config else []
		self._pintando = True
		self.lista.DeleteAllItems()
		for n, c in enumerate(self.hay):
			self.lista.InsertItem(n, f"{c.nombre}{'' if c.activo else ', desactivado'}{', da una voz' if c.voces else ''}")
			self.lista.SetItem(n, 1, discos.tamano(c.bytes) if c.bytes > 10 ** 8 else f"{max(1, c.bytes // 10 ** 6)} MB")
			self.lista.CheckItem(n, c.carpeta in i.nvda_complementos)
		if self.hay:
			self.lista.Focus(0)
			self.lista.Select(0)
		self._pintando = False

	def _marcar(self, n: int, si: bool) -> None:
		if self._pintando or not 0 <= n < len(self.hay):
			return
		van, c = self.receta.instalacion.nvda_complementos, self.hay[n].carpeta
		if si and c not in van:
			van.append(c)
		elif not si and c in van:
			van.remove(c)
		self.cambiado()

	def _poner(self, programa: str, config: str, complementos: list[str]) -> None:
		i = self.receta.instalacion
		i.nvda, i.nvda_config, i.nvda_complementos = programa, config, complementos
		self.cambiado()
		self.cargar()
		self.nvda.SetFocus()

	def _de_carpeta(self, donde: Path) -> None:
		config = nvda.configuracion_de(donde)
		self._poner(str(donde), str(config), nvda.recomendados(config))
		self.ventana.decir(f"{len(self.hay)} complementos, {len(self.receta.instalacion.nvda_complementos)} marcados")

	def _mio(self) -> None:
		if donde := nvda.instalado():
			self._de_carpeta(donde)
		else:
			mostrar_error(self.ventana, "No hay ningún NVDA instalado en este equipo. Si usas una copia portátil, elige su carpeta.", self.titulo)

	def _copia(self) -> None:
		with wx.DirDialog(self, "Carpeta del NVDA portátil", style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			donde = Path(d.GetPath())
		if nvda.es_copia(donde):
			self._de_carpeta(donde)
		else:
			mostrar_error(self.ventana, "En esa carpeta no hay un NVDA portátil: falta nvda.exe.", self.titulo)

	def _instalador(self) -> None:
		with wx.FileDialog(self, "Instalador de NVDA", wildcard="NVDA (nvda*.exe)|nvda*.exe", style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self._poner(d.GetPath(), "", [])
