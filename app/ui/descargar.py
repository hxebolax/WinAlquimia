"""Las dos secciones que descargan de Microsoft: Windows 11 y sus actualizaciones. No se conecta nada hasta pulsar Buscar."""
from __future__ import annotations

import logging
from pathlib import Path

import wx

from app.services import descargas, discos
from app.ui.accesibilidad import confirmar, crear_campo, mostrar_error
from app.ui.herramientas import ISOS, ConArchivos
from app.ui.listas import crear_lista

log = logging.getLogger(__name__)
NOMBRES_PROCESADOR = {"x64": "Intel o AMD", "ARM64": "ARM"}


def carpeta_de_descargas(config) -> Path:
	"""La elegida en Opciones o, si no hay, la carpeta Descargas de la cuenta."""
	elegida = str(config.obtener("descargas.carpeta", ""))
	if elegida and Path(elegida).is_dir():
		return Path(elegida)
	suya = Path(wx.StandardPaths.Get().GetUserDir(wx.StandardPaths.Dir_Downloads))
	return suya if suya.is_dir() else Path.home()


class DescargarWindows(ConArchivos):
	titulo = "Descargar Windows 11"
	ayuda = "Baja gratis el Windows 11 original de los servidores de Microsoft y crea la ISO, para usarlo como punto de partida."

	def construir(self) -> None:
		self.todas: list[descargas.Imagen] = []
		self.codigos = list(descargas.IDIOMAS)
		_, self.idioma = crear_campo(self, "&Idioma:", wx.Choice, choices=list(descargas.IDIOMAS.values()), sizer=self.orden, ayuda="El idioma del Windows que quieres descargar.")
		self.idioma.SetSelection(0)
		self.idioma.Bind(wx.EVT_CHOICE, lambda _e: self._pintar())
		self.boton("&Buscar en Microsoft", "Pregunta a Microsoft qué imágenes ofrece hoy. No descarga ninguna.", self._buscar)
		self.lista = crear_lista(self, "&Windows que se pueden descargar:", "imagenes", "Vienen de los servidores de Microsoft y no hacen falta cuentas ni claves. Intro descarga la elegida.", sizer=self.orden)
		self.lista.al_entrar = self._descargar
		self.partida = wx.CheckBox(self, label="Usarla después como Windows de pa&rtida")
		self.partida.SetHelpText("Al terminar, la ISO queda elegida en Windows de partida, lista para prepararla a tu gusto.")
		self.partida.SetValue(True)
		self.conservar = wx.CheckBox(self, label="Guardar también el archivo &ESD descargado")
		self.conservar.SetHelpText("Es el que da Microsoft, con el que se crea la ISO. Normalmente no hace falta y ocupa unos 6 GB.")
		for c in (self.partida, self.conservar):
			self.orden.Add(c, 0, wx.ALL, 6)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("&Descargar y crear la ISO...", "Descarga la elegida, comprueba que ha llegado bien y crea con ella una ISO que arranca. Si se corta, al repetirlo sigue por donde iba.", self._descargar, fila)
		self.boton("&Comprobar una ISO...", "Dice si una ISO que ya tienes es la original de Microsoft, sin ningún cambio.", self._comprobar, fila)
		self.boton("Abrir la pá&gina de Microsoft", "La página oficial, en el navegador, por si prefieres bajarla a mano.", lambda: wx.LaunchDefaultBrowser(descargas.PAGINA), fila)
		self._pintar()

	def hay(self) -> list[descargas.Imagen]:
		return [i for i in self.todas if i.codigo == self.codigos[self.idioma.GetSelection()]]

	def _pintar(self) -> None:
		filas = [(i.nombre, f"{i.version}, {i.compilacion}", i.idioma, NOMBRES_PROCESADOR.get(i.procesador, i.procesador), discos.tamano(i.bytes), i.ediciones) for i in self.hay()]
		self.lista.poner(filas or [("No hay ninguna en ese idioma" if self.todas else "Pulsa Buscar en Microsoft para ver las que hay",)])

	def _buscar(self) -> None:
		self.ventana.decir("Preguntando a Microsoft")

		def al_terminar(r) -> None:
			if isinstance(r, str):
				mostrar_error(self.ventana, r, self.titulo)
				return
			self.todas = r
			self._pintar()
			self.lista.SetFocus()
			self.ventana.decir(f"{len(self.hay())} imágenes en {self.idioma.GetStringSelection()}")
		self.ventana.preguntar_a_internet(descargas.imagenes, al_terminar)

	def _descargar(self) -> None:
		n, hay = self.lista.elegida(), self.hay()
		if not 0 <= n < len(hay):
			mostrar_error(self.ventana, "Pulsa antes Buscar en Microsoft y elige una de la lista.", self.titulo)
			return
		i = hay[n]
		destino = self.guardar_archivo("Guardar la ISO", ISOS, f"Windows 11 {i.version} {i.codigo} {i.procesador}.iso")
		if not destino:
			return
		carpeta = carpeta_de_descargas(self.ventana._config)
		texto = (f"Se descargará {i.nombre}, versión {i.version}, en {i.idioma}: {discos.tamano(i.bytes)}.\n\nDespués se crea la ISO. Mientras tanto hacen falta unos {round(i.bytes * 4 / 1024 ** 3)} GB libres, "
				 f"que se recuperan al terminar menos lo que ocupe la ISO.\n\nEl uso de Windows está sujeto a la licencia de Microsoft. ¿Empezar?")
		if confirmar(self.ventana, texto, self.titulo) != wx.ID_YES:
			return
		if self.ventana.hacer("bajar_windows", self.titulo, {"imagen": i.a_dict(), "carpeta": str(carpeta), "conservar": self.conservar.GetValue()}, elevar=False, destino=destino) and self.partida.GetValue():
			self.ventana.usar_de_partida(destino)

	def _comprobar(self) -> None:
		if ruta := self.abrir_archivo("ISO para comprobar", ISOS):
			self.ventana.hacer("comprobar_iso", "Comprobar una ISO", {"archivo": ruta}, elevar=False)


class DescargarActualizaciones(ConArchivos):
	titulo = "Descargar actualizaciones"
	ayuda = "Busca en Microsoft las actualizaciones de Windows y las baja, para meterlas en la ISO o instalarlas a mano."
	# Los títulos del catálogo están en inglés, así que se busca en inglés
	HABITUALES = (
		("La última actualización acumulativa", "Cumulative Update for Windows 11 version {v} {p}"),
		("La última de .NET", ".NET Framework Cumulative Update Windows 11 version {v} {p}"),
		("Las del entorno de recuperación y del instalador", "Dynamic Update Windows 11 version {v} {p}"),
		("Otra cosa", ""),
	)

	def construir(self) -> None:
		self.halladas: list[descargas.Actualizacion] = []
		_, self.que = crear_campo(self, "&Qué necesitas:", wx.Choice, choices=[n for n, _b in self.HABITUALES], sizer=self.orden, ayuda="Rellena la búsqueda de abajo para la versión de tu Windows de partida.")
		self.que.SetSelection(0)
		self.que.Bind(wx.EVT_CHOICE, lambda _e: self._rellenar())
		_, self.texto = crear_campo(self, "&Texto que se busca:", wx.TextCtrl, sizer=self.orden, ayuda="También vale el número de una actualización, como KB5043080. En inglés, porque el catálogo de Microsoft está en inglés.")
		self.boton("&Buscar en Microsoft", "Busca en el catálogo de Microsoft Update. No descarga nada.", self._buscar)
		self.lista = crear_lista(self, "Actuali&zaciones:", "actualizaciones", "Las más nuevas, primero. Marca con Espacio las que quieras descargar.", casillas=True, sizer=self.orden)
		self.a_receta = wx.CheckBox(self, label="Añadirlas a la &receta")
		self.a_receta.SetHelpText("Al terminar quedan puestas en Añadir controladores, programas y archivos, y tu ISO llevará Windows ya actualizado.")
		self.a_receta.SetValue(True)
		self.orden.Add(self.a_receta, 0, wx.ALL, 6)
		self.boton("&Descargar las marcadas...", "Las guarda en la carpeta de descargas elegida en Opciones y comprueba que han llegado bien.", self._descargar)
		self.lista.poner([("Pulsa Buscar en Microsoft",)])
		self._sugerida = ""
		self._rellenar()

	def cargar(self) -> None:
		if self.texto.GetValue() == self._sugerida:            # si la persona lo ha cambiado, se respeta
			self._rellenar()

	def _version(self) -> tuple[str, str]:
		"""La versión y el procesador del Windows de partida; si no hay, lo más nuevo para Intel y AMD."""
		from app.ui.secciones import Origen
		origen = next((s for s in getattr(self.ventana, "secciones", ()) if isinstance(s, Origen)), None)
		e = next((e for e in origen.ediciones if e.indice == self.receta.indice), None) if origen else None
		if e is None:
			return descargas.VERSIONES[0][0], "x64"
		return {"26300": "26H2", "26200": "25H2", "26100": "24H2", "28000": "26H1", "22631": "23H2"}.get(e.version.split(".")[2], descargas.VERSIONES[0][0]), "arm64" if e.arquitectura == "arm64" else "x64"

	def _rellenar(self) -> None:
		plantilla = self.HABITUALES[self.que.GetSelection()][1]
		if plantilla:
			v, p = self._version()
			self._sugerida = plantilla.format(v=v, p=p)
			self.texto.ChangeValue(self._sugerida)

	def _buscar(self) -> None:
		texto = self.texto.GetValue().strip()
		if len(texto) < 3:
			mostrar_error(self.ventana, "Escribe qué actualización buscas.", self.titulo)
			self.texto.SetFocus()
			return
		self.ventana.decir("Buscando en el catálogo de Microsoft")

		def al_terminar(r) -> None:
			if isinstance(r, str):
				mostrar_error(self.ventana, r, self.titulo)
				return
			self.halladas = r
			self.lista.poner([(a.titulo, "/".join(reversed(a.fecha.split("-"))), discos.tamano(a.bytes), a.clase, a.producto) for a in r] or [("No hay ninguna con ese texto",)])
			self.lista.SetFocus()
			self.ventana.decir(f"{len(r)} actualizaciones" if len(r) != 1 else "Una actualización")
		self.ventana.preguntar_a_internet(lambda: descargas.buscar_actualizaciones(texto), al_terminar)

	def _descargar(self) -> None:
		elegidas = [self.halladas[n] for n in self.lista.filas_marcadas() if n < len(self.halladas)]
		if not elegidas:
			mostrar_error(self.ventana, "Busca y marca con Espacio al menos una actualización.", self.titulo)
			return
		carpeta = carpeta_de_descargas(self.ventana._config) / "Actualizaciones de Windows"
		peso = sum(a.bytes for a in elegidas)
		if confirmar(self.ventana, f"Se descargarán {len(elegidas)}, {discos.tamano(peso)}, en {carpeta}. ¿Empezar?", self.titulo) != wx.ID_YES:
			return
		if self.ventana.hacer("bajar_actualizaciones", self.titulo, {"elegidas": [{"id": a.id, "titulo": a.titulo, "kb": a.kb} for a in elegidas], "carpeta": str(carpeta)}, elevar=False) and self.a_receta.GetValue():
			nuevas = [x for x in self.ventana.ultimos_datos.get("archivos", []) if x not in self.receta.actualizaciones]
			if nuevas:
				self.receta.actualizaciones += nuevas
				self.cambiado()
				self.ventana.decir(f"{len(nuevas)} añadidas a la receta" if len(nuevas) > 1 else "Añadida a la receta")
