"""Las secciones de la ventana. Cada una lee la receta al enseñarse (``cargar``) y la escribe en cuanto se cambia algo."""
from __future__ import annotations

import logging
from pathlib import Path

import wx

from app.services import catalogo, imagen, respuesta
from app.services.receta import Receta
from app.ui.accesibilidad import crear_campo, elegir_opcion, mostrar_error, pedir_texto

log = logging.getLogger(__name__)
SOLO_LEER = wx.TE_MULTILINE | wx.TE_READONLY


class Seccion(wx.Panel):
	titulo = ""

	def __init__(self, padre: wx.Window, ventana):
		super().__init__(padre)
		self.ventana = ventana
		self.orden = wx.BoxSizer(wx.VERTICAL)
		self.SetSizer(self.orden)
		self.construir()

	@property
	def receta(self) -> Receta:
		return self.ventana.receta

	def construir(self) -> None: ...
	def cargar(self) -> None: ...

	def cambiado(self) -> None:
		self.ventana.marcar_cambio()

	def boton(self, texto: str, ayuda: str, accion, fila: wx.Sizer | None = None) -> wx.Button:
		b = wx.Button(self, label=texto)
		b.SetHelpText(ayuda)
		b.Bind(wx.EVT_BUTTON, lambda _e: accion())
		(fila if fila is not None else self.orden).Add(b, 0, wx.ALL, 4)
		return b

	def casilla(self, texto: str, ayuda: str, objeto: str, campo: str, al_cambiar=None) -> wx.CheckBox:
		"""Una casilla unida a un campo de la receta (``objeto`` vacío) o de su parte de instalación."""
		c = wx.CheckBox(self, label=texto)
		c.SetHelpText(ayuda)
		self.orden.Add(c, 0, wx.ALL, 6)

		def al_marcar(_e):
			setattr(getattr(self.receta, objeto) if objeto else self.receta, campo, c.GetValue())
			self.cambiado()
			if al_cambiar:
				al_cambiar()
		c.Bind(wx.EVT_CHECKBOX, al_marcar)
		return c


class Origen(Seccion):
	titulo = "Windows de partida"

	def construir(self) -> None:
		_, self.campo = crear_campo(self, "&Origen, ISO o carpeta de Windows 11:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden,
									ayuda="La ISO original no se modifica nunca. Se puede bajar gratis de la web de Microsoft.")
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Elegir &ISO...", "Busca un archivo ISO de Windows 11.", self._iso, fila)
		self.boton("Elegir &carpeta...", "Una carpeta o una memoria USB con los archivos de instalación de Windows 11.", self._carpeta, fila)
		_, self.lista = crear_campo(self, "&Ediciones:", wx.ListBox, sizer=self.orden, ayuda="Elige con las flechas la edición que quieres preparar. Debe ser la que corresponde a tu licencia.")
		self.lista.Bind(wx.EVT_LISTBOX, self._elegir)
		self.analizar = self.boton("A&nalizar a fondo...", "Abre la imagen y saca la lista completa de todo lo que trae, para poder quitar también lo que no está en el catálogo. Pide permisos de administrador y tarda varios minutos.",
								   lambda: self.ventana.analizar())
		self.ediciones: list[imagen.Edicion] = []

	def cargar(self) -> None:
		self.campo.SetValue(self.receta.origen)
		self._pintar()

	def _pintar(self) -> None:
		self.lista.Set([f"{e.nombre}, versión {e.version}, {e.idioma}" for e in self.ediciones])
		n = next((i for i, e in enumerate(self.ediciones) if e.indice == self.receta.indice), wx.NOT_FOUND)
		self.lista.SetSelection(n)
		self.analizar.Enable(n != wx.NOT_FOUND)

	def _iso(self) -> None:
		with wx.FileDialog(self, "Elegir ISO de Windows 11", wildcard="Imágenes ISO (*.iso)|*.iso", style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self.leer(d.GetPath())

	def _carpeta(self) -> None:
		with wx.DirDialog(self, "Elegir la carpeta de Windows 11", style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self.leer(d.GetPath())

	def leer(self, ruta: str) -> None:
		self.ventana.decir("Leyendo la imagen")

		def trabajo(_detener):
			try:
				return imagen.leer(Path(ruta))
			except imagen.ImagenNoValida as e:
				return str(e)

		def al_terminar(r):
			if isinstance(r, str):
				mostrar_error(self.ventana, r, "Windows de partida")
				return
			anterior = self.receta.edicion
			self.ediciones, self.receta.origen = r, ruta
			elegida = next((e for e in r if e.nombre == anterior), None) or next((e for e in r if e.nombre == "Windows 11 Pro"), r[0])
			self.poner(elegida)
			self.cargar()
			self.lista.SetFocus()
			self.ventana.decir(f"{len(r)} ediciones" if len(r) > 1 else "Una edición")
		self.ventana.ejecutar_en_segundo_plano("leer la imagen", trabajo, al_terminar)

	def poner(self, e: imagen.Edicion) -> None:
		self.receta.indice, self.receta.edicion = e.indice, e.nombre
		self.ventana.edicion_elegida(e)
		self.cambiado()

	def _elegir(self, _evento) -> None:
		n = self.lista.GetSelection()
		if n != wx.NOT_FOUND:
			self.poner(self.ediciones[n])
			self.analizar.Enable()


class DeCatalogo(Seccion):
	"""Una lista de casillas con buscador y, debajo, qué es cada cosa y qué se pierde."""

	def __init__(self, padre, ventana, titulo: str, secciones: tuple[str, ...], pregunta: str):
		self.titulo, self.secciones, self.pregunta = titulo, secciones, pregunta
		self.visibles: list[catalogo.Elemento] = []
		self._pintando = False
		super().__init__(padre, ventana)

	def construir(self) -> None:
		_, self.buscador = crear_campo(self, "&Buscar:", wx.TextCtrl, sizer=self.orden, ayuda="Escribe parte del nombre o de la explicación y la lista se queda con lo que coincide.")
		self.buscador.Bind(wx.EVT_TEXT, lambda _e: self._pintar())
		self.grupos = sorted({e.grupo for s in self.secciones for e in catalogo.elementos(s) if e.grupo})
		self.grupo = None
		if self.grupos:
			_, self.grupo = crear_campo(self, "&Grupo:", wx.Choice, choices=["Todos", *self.grupos], sizer=self.orden, ayuda="Enseña solo los ajustes de un grupo.")
			self.grupo.SetSelection(0)
			self.grupo.Bind(wx.EVT_CHOICE, lambda _e: self._pintar())
		texto, self.lista = crear_campo(self, self.pregunta, wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, ayuda="Espacio marca o desmarca. Lo marcado se aplicará al crear la ISO.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.lista, 3, wx.EXPAND | wx.ALL, 6)
		self.lista.EnableCheckBoxes(True)
		self.lista.InsertColumn(0, "Nombre", width=self.FromDIP(420))
		self.lista.InsertColumn(1, "Aviso", width=self.FromDIP(120))
		self.lista.Bind(wx.EVT_LIST_ITEM_FOCUSED, self._al_enfocar)
		self.lista.Bind(wx.EVT_LIST_ITEM_CHECKED, lambda e: self._al_marcar(e.GetIndex(), True))
		self.lista.Bind(wx.EVT_LIST_ITEM_UNCHECKED, lambda e: self._al_marcar(e.GetIndex(), False))
		texto, self.explicacion = crear_campo(self, "&Explicación:", wx.TextCtrl, style=SOLO_LEER, ayuda="Para qué sirve el elemento enfocado en la lista y qué pierdes si lo quitas.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.explicacion, 1, wx.EXPAND | wx.ALL, 6)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Marcar &todo", "Marca todo lo que se ve en la lista.", lambda: self._todos(True), fila)
		self.boton("&Desmarcar todo", "Desmarca todo lo que se ve en la lista.", lambda: self._todos(False), fila)

	def todos(self) -> list[catalogo.Elemento]:
		lista = [e for s in self.secciones for e in catalogo.elementos(s)]
		return lista + [e for s in self.secciones for e in self.ventana.elementos_analizados(s)]

	def cargar(self) -> None:
		self._pintar()

	def _pintar(self) -> None:
		busca = self.buscador.GetValue().strip().lower()
		grupo = self.grupos[self.grupo.GetSelection() - 1] if self.grupo is not None and self.grupo.GetSelection() > 0 else ""
		foco = self.lista.GetFocusedItem()
		actual = self.visibles[foco].id if 0 <= foco < len(self.visibles) else ""
		self.visibles = [e for e in self.todos() if (not grupo or e.grupo == grupo) and (busca in e.nombre.lower() or busca in e.que.lower())]
		self._pintando = True
		self.lista.Freeze()
		try:
			self.lista.DeleteAllItems()
			for i, e in enumerate(self.visibles):
				self.lista.InsertItem(i, e.nombre)
				self.lista.SetItem(i, 1, "Con aviso" if e.ojo else "")
				if e.id in getattr(self.receta, e.seccion):
					self.lista.CheckItem(i, True)
		finally:
			self.lista.Thaw()
			self._pintando = False
		n = next((i for i, e in enumerate(self.visibles) if e.id == actual), 0)
		if self.visibles:
			self.lista.Focus(n)
			self.lista.Select(n)
			self._explicar(n)
		else:
			self.explicacion.SetValue("No hay nada que coincida." if busca else "")

	def _explicar(self, n: int) -> None:
		if 0 <= n < len(self.visibles):
			self.explicacion.SetValue(self.visibles[n].explicacion)

	def _al_enfocar(self, evento: wx.ListEvent) -> None:
		if not self._pintando:
			self._explicar(evento.GetIndex())
		evento.Skip()

	def _al_marcar(self, n: int, marcado: bool) -> None:
		if self._pintando or not 0 <= n < len(self.visibles):
			return
		e = self.visibles[n]
		lista = getattr(self.receta, e.seccion)
		if marcado and e.id not in lista:
			lista.append(e.id)
		elif not marcado and e.id in lista:
			lista.remove(e.id)
		self.cambiado()

	def _todos(self, marcado: bool) -> None:
		for n in range(len(self.visibles)):
			self.lista.CheckItem(n, marcado)
			self._al_marcar(n, marcado)
		self.ventana.decir(f"{len(self.visibles)} {'marcados' if marcado else 'desmarcados'}")
		self.lista.SetFocus()


class Anadidos(Seccion):
	titulo = "Añadir controladores, programas y archivos"
	QUE = ("&Carpeta de controladores", "&Actualización de Windows", "&Programa que se instala solo", "Programa de &winget", "A&rchivo o carpeta para copiar", "Archivo de re&gistro, .reg", "Guion para el primer &inicio")

	def construir(self) -> None:
		texto, self.lista = crear_campo(self, "E&lementos añadidos:", wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, ayuda="Lo que se mete en tu Windows. Suprimir quita el elemento enfocado.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.lista, 1, wx.EXPAND | wx.ALL, 6)
		for i, (t, w) in enumerate((("Tipo", 160), ("Qué", 380), ("Detalle", 200))):
			self.lista.InsertColumn(i, t, width=self.FromDIP(w))
		self.lista.Bind(wx.EVT_KEY_DOWN, self._tecla)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Aña&dir...", "Pregunta qué quieres añadir.", self._anadir, fila)
		self.boton("&Quitar", "Quita de la lista el elemento enfocado. No borra ningún archivo.", self._quitar, fila)
		self.instalador = self.casilla("Poner los controladores también en el &instalador", "Hace falta si el instalador de Windows no encuentra tu disco o tu wifi.", "", "controladores_instalador")

	def _filas(self) -> list[tuple[str, str, str, list, object]]:
		r = self.receta
		return ([("Controladores", x, "", r.controladores, x) for x in r.controladores] + [("Actualización", x, "", r.actualizaciones, x) for x in r.actualizaciones]
				+ [("Programa", p["archivo"], p.get("argumentos", ""), r.programas, p) for p in r.programas] + [("Winget", x, "", r.winget, x) for x in r.winget if not catalogo.buscar("winget", x)]
				+ [("Archivo", a["origen"], "en C:\\" + a["destino"], r.archivos, a) for a in r.archivos] + [("Registro", x, "", r.registros, x) for x in r.registros]
				+ [("Guion", x, "", r.guiones, x) for x in r.guiones])

	def cargar(self) -> None:
		n = max(0, self.lista.GetFocusedItem())
		self.lista.DeleteAllItems()
		filas = self._filas()
		for i, (tipo, que, detalle, _l, _x) in enumerate(filas):
			self.lista.InsertItem(i, tipo)
			self.lista.SetItem(i, 1, que)
			self.lista.SetItem(i, 2, detalle)
		if filas:
			n = min(n, len(filas) - 1)
			self.lista.Focus(n)
			self.lista.Select(n)
		self.instalador.SetValue(self.receta.controladores_instalador)

	def _tecla(self, evento: wx.KeyEvent) -> None:
		if evento.GetKeyCode() == wx.WXK_DELETE and not evento.HasAnyModifiers():
			self._quitar()
			return
		evento.Skip()

	def _quitar(self) -> None:
		n, filas = self.lista.GetFocusedItem(), self._filas()
		if 0 <= n < len(filas):
			filas[n][3].remove(filas[n][4])
			self.cambiado()
			self.cargar()
			self.ventana.decir("Quitado")

	def _archivo(self, titulo: str, comodin: str) -> str:
		with wx.FileDialog(self, titulo, wildcard=comodin, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			return d.GetPath() if d.ShowModal() == wx.ID_OK else ""

	def _dir(self, titulo: str) -> str:
		with wx.DirDialog(self, titulo, style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
			return d.GetPath() if d.ShowModal() == wx.ID_OK else ""

	def _anadir(self) -> None:
		n, r = elegir_opcion(self.ventana, "¿Qué quieres añadir?", "Añadir", self.QUE), self.receta
		if n is None:
			return
		if n == 0 and (ruta := self._dir("Carpeta con los controladores, se miran también las de dentro")):
			r.controladores.append(ruta)
		elif n == 1 and (ruta := self._archivo("Actualización de Windows", "Actualizaciones (*.msu;*.cab)|*.msu;*.cab")):
			r.actualizaciones.append(ruta)
		elif n == 2 and (ruta := self._archivo("Programa", "Instaladores (*.exe;*.msi)|*.exe;*.msi")):
			pista = "/qn" if ruta.lower().endswith(".msi") else "/S"
			argumentos = pedir_texto(self.ventana, "&Opciones para que se instale sin preguntar:", "Programa", pista, ayuda="Depende del programa: /S, /silent, /verysilent o /qn son las más comunes. Si no sabes cuál, déjalo en blanco y te preguntará al instalarse.")
			if argumentos is None:
				return
			r.programas.append({"archivo": ruta, "argumentos": argumentos.strip()})
		elif n == 3:
			id_ = pedir_texto(self.ventana, "&Identificador de winget:", "Programa de winget", ayuda="Por ejemplo VideoLAN.VLC o Mozilla.Firefox.es-ES. Hará falta Internet en el primer inicio.")
			if not id_ or not all(c.isalnum() or c in ".-_+" for c in id_.strip()):
				if id_:
					mostrar_error(self.ventana, "Ese identificador no vale. Tiene letras, números, puntos y guiones, sin espacios.", "Programa de winget")
				return
			r.winget.append(id_.strip())
		elif n == 4:
			que = elegir_opcion(self.ventana, "¿Un archivo o una carpeta entera?", "Copiar", ("&Archivo", "Ca&rpeta"))
			ruta = "" if que is None else self._dir("Carpeta para copiar") if que else self._archivo("Archivo para copiar", "Todos (*.*)|*.*")
			if not ruta:
				return
			destino = pedir_texto(self.ventana, "&Carpeta del nuevo Windows, dentro de C:", "Copiar", "Mis cosas", ayuda="Se crea si no existe.")
			if destino is None:
				return
			r.archivos.append({"origen": ruta, "destino": destino.strip().removeprefix("C:").strip("\\/ ")})
		elif n == 5 and (ruta := self._archivo("Archivo de registro", "Archivos de registro (*.reg)|*.reg")):
			r.registros.append(ruta)
		elif n == 6 and (ruta := self._archivo("Guion", "Guiones (*.cmd;*.bat;*.ps1)|*.cmd;*.bat;*.ps1")):
			r.guiones.append(ruta)
		else:
			return
		self.cambiado()
		self.cargar()
		self.lista.Focus(self.lista.GetItemCount() - 1)
		self.lista.SetFocus()


class Automatica(Seccion):
	titulo = "Instalación automática"

	def construir(self) -> None:
		self.activa = self.casilla("Contestar por mí a las preguntas del &instalador", "Con esto marcado se usan los datos de abajo. Lo que dejes en blanco lo preguntará Windows.", "instalacion", "activa", self._activar)
		self.campos = {}
		for campo, etiqueta, ayuda, extra in (
			("cuenta", "&Nombre de la cuenta:", "Crea una cuenta local de administrador, sin cuenta de Microsoft.", 0),
			("", "&Contraseña de la cuenta:", "Se puede dejar en blanco. No se guarda en la receta, pero sí dentro de la ISO: quien tenga la ISO podría leerla.", wx.TE_PASSWORD),
			("segunda_cuenta", "Segunda cuenta, sin per&misos de administrador:", "Otra cuenta local, sin contraseña. En blanco, no se crea.", 0),
			("equipo", "Nombre del &equipo:", "Como mucho 15 letras sin acentos, números o guiones.", 0),
			("clave", "C&lave de producto:", "La de tu licencia. Se puede dejar en blanco.", 0),
		):
			_, c = crear_campo(self, etiqueta, wx.TextCtrl, sizer=self.orden, ayuda=ayuda, style=extra)
			self.campos[campo or "contrasena"] = c
			c.Bind(wx.EVT_TEXT, lambda e, x=campo: self._texto(x, e.GetString()))
		self.sin_clave = self.casilla("Si está en blanco, no pedi&r la clave", "Windows se instala sin preguntarla. Se activa solo si el equipo ya tenía licencia de esta edición. Sin marcar, el instalador la pide.", "instalacion", "sin_clave")
		_, c = crear_campo(self, "&Wifi a la que se conecta:", wx.TextCtrl, sizer=self.orden, ayuda="El nombre de tu red, tal cual. En blanco, te conectas después.")
		self.campos["wifi"] = c
		c.Bind(wx.EVT_TEXT, lambda e: self._dato("wifi", e.GetString().strip()))
		_, c = crear_campo(self, "Contraseña de la wi&fi:", wx.TextCtrl, sizer=self.orden, ayuda="No se guarda en la receta, pero sí dentro de la ISO: quien la tenga podría leerla.", style=wx.TE_PASSWORD)
		self.campos["clave_wifi"] = c
		c.Bind(wx.EVT_TEXT, lambda e: setattr(self.ventana, "clave_wifi", e.GetString()))
		_, self.zona = crear_campo(self, "&Zona horaria:", wx.Choice, choices=[n for _z, n in respuesta.ZONAS], sizer=self.orden, ayuda="La hora de tu país.")
		_, self.teclado = crear_campo(self, "&Teclado:", wx.Choice, choices=[n for _t, n in respuesta.TECLADOS], sizer=self.orden, ayuda="La distribución del teclado durante y después de la instalación.")
		self.zona.Bind(wx.EVT_CHOICE, lambda _e: self._dato("zona", respuesta.ZONAS[self.zona.GetSelection()][0]))
		self.teclado.Bind(wx.EVT_CHOICE, lambda _e: self._dato("teclado", respuesta.TECLADOS[self.teclado.GetSelection()][0]))
		self.entrar = self.casilla("Entrar en la cuenta sin preguntar la primera &vez", "Para que la instalación llegue sola hasta el escritorio. Después pide la contraseña, si la has puesto.", "instalacion", "entrar_solo")
		self.requisitos = self.casilla("Instalar en e&quipos que no cumplen los requisitos", "No comprueba TPM, arranque seguro, memoria ni procesador.", "instalacion", "omitir_requisitos")
		self.disco = wx.CheckBox(self, label="&Borrar entero el disco 0 e instalar sin preguntar")
		self.disco.SetHelpText("Peligroso. En el equipo donde arranques la ISO se borra el primer disco, con todo lo que tenga, sin ninguna pregunta. Si no lo marcas, eliges tú el disco.")
		self.disco.Bind(wx.EVT_CHECKBOX, self._al_disco)
		self.orden.Add(self.disco, 0, wx.ALL, 6)
		_, self.gigas = crear_campo(self, "&Gigas para Windows, 0 es todo el disco:", wx.SpinCtrl, min=0, max=16000, sizer=self.orden, expandir=False, ayuda="Al menos 64, o 0 para todo el disco. Solo si se borra el disco. Con lo que sobre se crea una unidad D para tus datos.")
		self.gigas.Bind(wx.EVT_SPINCTRL, lambda _e: self._dato("particion_windows", self.gigas.GetValue()))

	def cargar(self) -> None:
		i = self.receta.instalacion
		self.activa.SetValue(i.activa)
		for c in ("cuenta", "segunda_cuenta", "equipo", "clave", "wifi"):
			self.campos[c].ChangeValue(getattr(i, c))
		self.campos["contrasena"].ChangeValue(self.ventana.contrasena)
		self.campos["clave_wifi"].ChangeValue(self.ventana.clave_wifi)
		self.entrar.SetValue(i.entrar_solo)
		self.sin_clave.SetValue(i.sin_clave)
		self.gigas.SetValue(i.particion_windows)
		self.zona.SetSelection(max(0, next((n for n, z in enumerate(respuesta.ZONAS) if z[0] == i.zona), 0)))
		self.teclado.SetSelection(max(0, next((n for n, t in enumerate(respuesta.TECLADOS) if t[0] == i.teclado), 0)))
		self.requisitos.SetValue(i.omitir_requisitos)
		self.disco.SetValue(i.borrar_disco)
		self._activar()

	def _activar(self) -> None:
		for c in (*(c for n, c in self.campos.items() if "wifi" not in n), self.sin_clave, self.zona, self.teclado, self.entrar, self.requisitos, self.disco, self.gigas):
			c.Enable(self.receta.instalacion.activa)

	def _dato(self, campo: str, valor) -> None:
		setattr(self.receta.instalacion, campo, valor)
		self.cambiado()

	def _texto(self, campo: str, valor: str) -> None:
		if campo:
			self._dato(campo, valor.strip())
		else:
			self.ventana.contrasena = valor

	def _al_disco(self, _evento) -> None:
		from app.ui.accesibilidad import confirmar
		si = self.disco.GetValue()
		if si and confirmar(self.ventana, "Esta ISO borrará el primer disco de CUALQUIER equipo donde arranque, con todos sus archivos, sin preguntar nada. Úsala solo en equipos vacíos o con copia de seguridad. ¿La quieres así?",
							"Borrar el disco", peligroso=True) != wx.ID_YES:
			self.disco.SetValue(si := False)
		self._dato("borrar_disco", si)


class Crear(Seccion):
	titulo = "Resumen y crear la ISO"

	def construir(self) -> None:
		texto, self.resumen = crear_campo(self, "&Resumen:", wx.TextCtrl, style=SOLO_LEER | wx.TE_RICH2, ayuda="Todo lo que se va a hacer y, al final, los avisos.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.resumen, 1, wx.EXPAND | wx.ALL, 6)
		self.limpiar = self.casilla("&Limpiar los restos de actualizaciones", "Ocupa menos una vez instalado. Alarga el trabajo.", "", "limpiar")
		self.comprimir = self.casilla("C&omprimir al máximo", "La ISO ocupa menos. Alarga el trabajo.", "", "comprimir")
		self.pulsar = self.casilla("&Quitar el aviso de pulsar una tecla al arrancar", "La ISO de Microsoft espera unos segundos a que pulses una tecla, y solo lo dice en pantalla. Con esto arranca directamente. En una máquina virtual, saca la ISO al primer reinicio o volverá a empezar.", "", "sin_pulsar")
		self.firma = self.casilla("Arranque con la firma de &2023", "Para equipos con arranque seguro que ya no aceptan los certificados de 2011. En un equipo sin actualizar podría no arrancar.", "", "firma2023")
		_, self.destino = crear_campo(self, "ISO &nueva:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="Dónde se guardará la ISO terminada.")
		self.boton("Guardar &en...", "Elige nombre y carpeta para la ISO nueva.", self._destino)
		_, self.trabajo = crear_campo(self, "Carpeta de &trabajo:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="Donde se monta la imagen. Hacen falta unos 40 GB libres en un disco NTFS, mejor si es SSD. Al acabar se limpia sola.")
		self.boton("Cambiar carpeta &de trabajo...", "Elige otra carpeta para los archivos temporales.", self._trabajo)
		self.boton("&Crear la ISO", "Empieza el trabajo. Antes repasa que no falte nada.", lambda: self.ventana.crear())

	def cargar(self) -> None:
		self.resumen.SetValue(self.receta.resumen())
		self.limpiar.SetValue(self.receta.limpiar)
		self.comprimir.SetValue(self.receta.comprimir)
		self.pulsar.SetValue(self.receta.sin_pulsar)
		self.firma.SetValue(self.receta.firma2023)
		self.destino.SetValue(self.ventana.destino or "Sin elegir")
		self.trabajo.SetValue(self.ventana.trabajo or "Junto a la ISO nueva")

	def _destino(self) -> bool:
		nombre = "".join(c for c in self.receta.nombre if c not in '<>:"/\\|?*').strip() or "Windows a medida"
		with wx.FileDialog(self, "Guardar la ISO", defaultFile=nombre + ".iso", wildcard="Imágenes ISO (*.iso)|*.iso", style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT) as d:
			if d.ShowModal() != wx.ID_OK:
				return False
			self.ventana.destino = d.GetPath()
		self.cargar()
		return True

	def _trabajo(self) -> None:
		with wx.DirDialog(self, "Carpeta de trabajo", style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
			if d.ShowModal() == wx.ID_OK:
				self.ventana.poner_trabajo(d.GetPath())
				self.cargar()


def crear_todas(padre: wx.Window, ventana) -> list[Seccion]:
	from app.ui.herramientas import EsteWindows, Grabar, Imagenes, Portatil, WindowsPE
	from app.ui.lector import Lector
	return [
		Origen(padre, ventana),
		DeCatalogo(padre, ventana, "Quitar aplicaciones", ("aplicaciones", "especiales"), "Aplicaciones que se &quitan:"),
		DeCatalogo(padre, ventana, "Quitar componentes", ("componentes",), "Componentes que se &quitan:"),
		DeCatalogo(padre, ventana, "Características de Windows", ("caracteristicas",), "Cambios en las característi&cas:"),
		DeCatalogo(padre, ventana, "Servicios", ("servicios",), "Servicios que se desacti&van:"),
		DeCatalogo(padre, ventana, "Ajustes", ("ajustes",), "A&justes que se aplican:"),
		DeCatalogo(padre, ventana, "Programas que se instalan", ("winget",), "Pr&ogramas:"),
		Anadidos(padre, ventana), Lector(padre, ventana), Automatica(padre, ventana), Crear(padre, ventana),
		Grabar(padre, ventana), Portatil(padre, ventana), WindowsPE(padre, ventana), Imagenes(padre, ventana), EsteWindows(padre, ventana),
	]
