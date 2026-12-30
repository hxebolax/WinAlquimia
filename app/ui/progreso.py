"""El diálogo que acompaña a un trabajo largo: por dónde va, cuánto falta y un botón para parar.

La voz solo dice los cambios de paso y cada cuarta parte. Lo demás está escrito: el campo se puede releer cuando se quiera, y
el título lleva el porcentaje para oírlo con Alt y Tabulador.
"""
from __future__ import annotations

import logging
import time

import wx

from app.core import voz
from app.services.lanzador import Trabajo
from app.ui.accesibilidad import confirmar, crear_campo, preparar_dialogo

log = logging.getLogger(__name__)


class DialogoProgreso(wx.Dialog):
	def __init__(self, padre: wx.Window, titulo: str, trabajo: Trabajo):
		super().__init__(padre, title=titulo, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.titulo, self.trabajo = titulo, trabajo
		self.resultado: dict = {"fin": "error", "texto": "El trabajo se ha interrumpido. Los detalles están en la carpeta de registros."}
		self.analisis: dict | None = None
		self._inicio, self._cuarto, self._paso, self._muerto, self._lineas = time.monotonic(), 0, "", 0, []
		orden = wx.BoxSizer(wx.VERTICAL)
		_, self.estado = crear_campo(self, "&Estado:", wx.TextCtrl, style=wx.TE_MULTILINE | wx.TE_READONLY, sizer=orden, size=self.FromDIP(wx.Size(560, 200)),
									 ayuda="Los pasos hechos y el que está en marcha. Se puede releer con las flechas.")
		_, self.barra = crear_campo(self, "Avance del paso:", wx.Gauge, range=100, sizer=orden)
		self.boton = wx.Button(self, wx.ID_CANCEL, "&Cancelar")
		self.boton.SetHelpText("Para el trabajo y deshace lo que esté a medias. No deja nada montado.")
		orden.Add(self.boton, 0, wx.ALIGN_RIGHT | wx.ALL, 10)
		self.SetSizerAndFit(orden)
		self.CentreOnParent()
		preparar_dialogo(self, foco_inicial=self.estado)
		self.Bind(wx.EVT_BUTTON, self._al_cancelar, self.boton)
		self.Bind(wx.EVT_CLOSE, self._al_cancelar)
		self.Bind(wx.EVT_CHAR_HOOK, self._al_tecla)
		self._reloj = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, self._al_mirar, self._reloj)
		self._reloj.Start(300)

	def _al_tecla(self, evento: wx.KeyEvent) -> None:
		if evento.GetKeyCode() == wx.WXK_ESCAPE:             # Escape pregunta, no corta horas de trabajo por accidente
			self._al_cancelar(None)
			return
		evento.Skip()

	def _al_cancelar(self, _evento) -> None:
		if not self.boton.IsEnabled():
			return
		if confirmar(self, "¿Parar el trabajo? Lo hecho hasta ahora se pierde.", self.titulo, peligroso=True) == wx.ID_YES and self.IsModal():
			self.boton.Disable()
			self.trabajo.cancelar()
			self._anotar("Parando. Puede tardar unos minutos en soltar la imagen.")
			self.estado.SetFocus()

	def _anotar(self, texto: str) -> None:
		self._lineas.append(texto)
		self.estado.AppendText(("\n" if len(self._lineas) > 1 else "") + texto)
		voz.hablar(texto)

	def _al_mirar(self, _evento) -> None:
		try:
			vivo = self.trabajo.vivo()
			for n in self.trabajo.novedades():
				self.atender(n)
				if "fin" in n:
					self._terminar()
					return
			if not vivo:
				self._muerto += 1
				if self._muerto > 5:
					self._terminar()
		except Exception:
			log.exception("No se pudo leer el progreso")

	def atender(self, n: dict) -> None:
		if "paso" in n:
			self._cuarto = 0
			self.barra.SetValue(0)
			self._paso = f"Paso {n['paso']} de {n['pasos']}"
			self.SetTitle(f"{self._paso}. {self.titulo}")
			self._anotar(f"{self._paso}: {n['texto']}.")
		elif "avance" in n:
			tanto = int(n["avance"] * 100)
			self.barra.SetValue(tanto)
			self.SetTitle(f"{tanto} %, {self._paso}. {self.titulo}")
			if tanto // 25 > self._cuarto and tanto < 100:
				self._cuarto = tanto // 25
				voz.hablar(f"{tanto} %")
		elif "analisis" in n:
			self.analisis = n["analisis"]
		elif "fin" in n:
			self.resultado = {**n, "minutos": round((time.monotonic() - self._inicio) / 60)}

	def _terminar(self) -> None:
		self._reloj.Stop()
		self.trabajo.cerrar()
		if self.IsModal():
			self.EndModal(wx.ID_OK)
