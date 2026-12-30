"""Lo que Windows ha vuelto a poner, para elegir qué se quita otra vez."""
from __future__ import annotations

import wx

from app.services.devueltos import Devuelto
from app.ui.accesibilidad import preparar_dialogo
from app.ui.listas import crear_lista


class DialogoDevueltos(wx.Dialog):
	def __init__(self, padre: wx.Window | None, hay: list[Devuelto]):
		super().__init__(padre, title="Lo que ha devuelto Windows", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.hay = hay
		orden = wx.BoxSizer(wx.VERTICAL)
		self.lista = crear_lista(self, "&Ha cambiado desde que aplicaste la receta:", "devueltos", "Está todo marcado. Desmarca con Espacio lo que quieras dejar como está ahora.", casillas=True, sizer=orden)
		self.lista.SetMinSize(self.FromDIP(wx.Size(620, 320)))
		self.lista.poner([(d.nombre, d.tipo, d.ahora) for d in hay], 0, set(range(len(hay))))
		fila = wx.BoxSizer(wx.HORIZONTAL)
		for id_, texto, ayuda in ((wx.ID_OK, "&Quitar otra vez lo marcado", "Vuelve a aplicar solo eso. Pide permisos de administrador."), (wx.ID_CANCEL, "&Cerrar", "Cierra sin cambiar nada.")):
			b = wx.Button(self, id_, texto)
			b.SetHelpText(ayuda)
			if id_ == wx.ID_OK:
				b.SetDefault()
			fila.Add(b, 0, wx.ALL, 6)
		orden.Add(fila, 0, wx.ALIGN_RIGHT)
		self.SetSizerAndFit(orden)
		preparar_dialogo(self, foco_inicial=self.lista)
		self.CentreOnParent()

	def elegidos(self) -> list[Devuelto]:
		return [self.hay[n] for n in self.lista.filas_marcadas()]
