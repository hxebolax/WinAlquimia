"""El visor del manual y los demás documentos: a la izquierda sus apartados, a la derecha el texto. Control+F busca.

El texto va en un campo de solo lectura para recorrerlo con las flechas. Como ahí no hay encabezados que saltar, la lista de
apartados hace ese papel: Intro lleva al principio del que se elija.
"""
from __future__ import annotations

import re
import unicodedata

import wx

from app.ui.accesibilidad import crear_campo, mostrar_mensaje, pedir_texto, preparar_dialogo, voz
from app.ui.listas import crear_lista


def sin_marcas(markdown: str) -> tuple[str, list[tuple[str, int, int]]]:
	"""El documento sin signos de Markdown y sus apartados: título, nivel y posición en el texto."""
	lineas, apartados, largo, codigo = [], [], 0, False
	for linea in markdown.splitlines():
		if linea.startswith("```"):
			codigo = not codigo
			continue
		if not codigo:
			m = re.match(r"(#+)\s+(.*)", linea)
			linea = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 (\2)", m[2] if m else linea)
			linea = re.sub(r"\*\*([^*]+)\*\*|`([^`]+)`", lambda x: x[1] or x[2], linea)
			if m:
				apartados.append((linea, len(m[1]), largo))
		lineas.append(linea)
		largo += len(linea) + 1
	return "\n".join(lineas) + "\n", apartados


def _llano(texto: str) -> str:
	"""Sin tildes ni mayúsculas, letra por letra para que las posiciones sigan valiendo."""
	return "".join((unicodedata.normalize("NFD", c)[0] or c).lower()[0] for c in texto)


class Visor(wx.Dialog):
	def __init__(self, padre: wx.Window | None, titulo: str, markdown: str):
		super().__init__(padre, title=titulo, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX)
		self.texto, self.apartados = sin_marcas(markdown)
		self._busca, self._llano = "", _llano(self.texto)
		orden, fila, izquierda, derecha = wx.BoxSizer(wx.VERTICAL), wx.BoxSizer(wx.HORIZONTAL), wx.BoxSizer(wx.VERTICAL), wx.BoxSizer(wx.VERTICAL)
		self.lista = crear_lista(self, "&Apartados:", "apartados", "Intro lleva al principio del apartado. Tabulador pasa al texto donde estuvieras.", sizer=izquierda)
		self.lista.SetMinSize(self.FromDIP(wx.Size(270, 420)))
		dentro, filas = {0: ""}, []
		for t, nivel, _p in self.apartados:
			dentro[nivel] = t
			filas.append((t, dentro.get(nivel - 1, "") if nivel > 2 else ""))
		self.lista.poner(filas)
		self.lista.al_entrar = lambda: self.ir_a(self.lista.elegida())
		_, self.campo = crear_campo(self, "&Texto:", wx.TextCtrl, value=self.texto, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 | wx.TE_NOHIDESEL, ayuda="Se lee con las flechas. Control+F busca y F3 va a la siguiente.")
		derecha.Add(self.GetChildren()[-2], 0, wx.LEFT | wx.TOP, 6)
		derecha.Add(self.campo, 1, wx.EXPAND | wx.ALL, 6)
		self.campo.SetMinSize(self.FromDIP(wx.Size(520, 420)))
		fila.Add(izquierda, 0, wx.EXPAND)
		fila.Add(derecha, 1, wx.EXPAND)
		orden.Add(fila, 1, wx.EXPAND)
		botones = wx.BoxSizer(wx.HORIZONTAL)
		for id_, nombre, ayuda, accion in ((wx.ID_ANY, "&Buscar...", "Busca una palabra en todo el documento. También con Control+F.", self.buscar), (wx.ID_ANY, "&Siguiente", "Va a la siguiente aparición. También con F3.", self.siguiente),
										   (wx.ID_CANCEL, "&Cerrar", "Vuelve a la ventana.", None)):
			b = wx.Button(self, id_, nombre)
			b.SetHelpText(ayuda)
			if accion:
				b.Bind(wx.EVT_BUTTON, lambda _e, x=accion: x())
			botones.Add(b, 0, wx.ALL, 6)
		orden.Add(botones, 0, wx.ALIGN_RIGHT)
		self.SetSizerAndFit(orden)
		self.Bind(wx.EVT_CHAR_HOOK, self._al_tecla)
		preparar_dialogo(self, foco_inicial=self.campo)
		self.campo.SetInsertionPoint(0)
		self.CentreOnParent()

	def _al_tecla(self, evento: wx.KeyEvent) -> None:
		if evento.GetKeyCode() == ord("F") and evento.GetModifiers() == wx.MOD_CONTROL:
			self.buscar()
		elif evento.GetKeyCode() == wx.WXK_F3 and not evento.HasAnyModifiers():
			self.siguiente()
		else:
			evento.Skip()

	def _poner(self, desde: int, hasta: int) -> None:
		self.campo.SetFocus()
		self.campo.SetSelection(desde, hasta)
		self.campo.ShowPosition(desde)

	def ir_a(self, n: int) -> None:
		if 0 <= n < len(self.apartados):
			self._poner(self.apartados[n][2], self.apartados[n][2])

	def buscar(self) -> None:
		que = pedir_texto(self, "&Qué buscas:", "Buscar", self._busca, ayuda="Da igual escribirlo con tildes o sin ellas.")
		if que and que.strip():
			self._busca = que.strip()
			self.siguiente()

	def siguiente(self) -> None:
		if not self._busca:
			self.buscar()
			return
		desde = self.campo.GetSelection()[1]
		donde = self._llano.find(_llano(self._busca), desde)
		if donde < 0:
			donde = self._llano.find(_llano(self._busca))
			if donde < 0:
				mostrar_mensaje(self, f"No está «{self._busca}» en este documento.", "Buscar")
				return
			voz.hablar("Desde el principio", canal=voz.NAVEGACION)
		self._poner(donde, donde + len(self._busca))
