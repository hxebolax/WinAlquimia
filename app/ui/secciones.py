"""Las secciones de la ventana. Cada una lee la receta al enseñarse (``cargar``) y la escribe en cuanto se cambia algo."""
from __future__ import annotations

import logging
from pathlib import Path

import wx

from app.services import catalogo, discos, imagen, programas, respuesta
from app.services.receta import Receta
from app.ui import areas
from app.ui.accesibilidad import crear_campo, elegir_opcion, mostrar_error, mostrar_mensaje, pedir_texto
from app.ui.listas import crear_lista

log = logging.getLogger(__name__)
SOLO_LEER = wx.TE_MULTILINE | wx.TE_READONLY
PROCESADORES = {"amd64": "Intel o AMD de 64 bits", "arm64": "ARM", "x86": "32 bits"}


class Seccion(wx.Panel):
	titulo = ""
	ayuda = ""                                             # para qué sirve: es lo que dice Ctrl+H en la lista de secciones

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

	def estado(self) -> str:
		"""En pocas palabras, qué hay elegido aquí. Es una columna de la lista de secciones."""
		return ""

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
	ayuda = "Aquí eliges el Windows que vas a preparar: una ISO o una carpeta de instalación, y qué edición. Es lo primero que hay que hacer para crear una ISO o un Windows PE. La original no se modifica."

	def construir(self) -> None:
		_, self.campo = crear_campo(self, "&Origen, ISO o carpeta de Windows 11:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden,
									ayuda="La ISO original no se modifica nunca. Se puede bajar gratis de la web de Microsoft.")
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Elegir &ISO...", "Busca un archivo ISO de Windows 11.", self._iso, fila)
		self.boton("Elegir &carpeta...", "Una carpeta o una memoria USB con los archivos de instalación de Windows 11.", self._carpeta, fila)
		self.boton("&Descargarlo de Microsoft...", "Va a la sección Descargar Windows 11, que es la siguiente. Ahí se baja el original gratis.", lambda: self.ventana.ir_a(areas.BAJAR), fila)
		self.lista = crear_lista(self, "&Ediciones:", "ediciones", "Elige con las flechas la edición que quieres preparar. Debe ser la que corresponde a tu licencia. "
								 "Si quieres que la ISO lleve varias, márcalas con Espacio: a todas se les hacen los mismos cambios.", casillas=True, sizer=self.orden)
		self.lista.al_enfocar, self.lista.al_marcar = self._elegir, self._marcar
		self.analizar = self.boton("A&nalizar a fondo...", "Abre la imagen y saca la lista completa de todo lo que trae, para poder quitar también lo que no está en el catálogo. Pide permisos de administrador y tarda varios minutos.",
								   lambda: self.ventana.analizar())
		self.ediciones: list[imagen.Edicion] = []

	def estado(self) -> str:
		return ", ".join(self.receta.ediciones) or self.receta.edicion or "Sin elegir"

	def cargar(self) -> None:
		self.campo.SetValue(self.receta.origen)
		self._pintar()

	def _pintar(self) -> None:
		n = next((i for i, e in enumerate(self.ediciones) if e.indice == self.receta.indice), wx.NOT_FOUND)
		self.lista.poner([(e.nombre, e.version, e.idioma, discos.tamano(e.bytes), PROCESADORES.get(e.arquitectura, e.arquitectura)) for e in self.ediciones], n,
						 {i for i, e in enumerate(self.ediciones) if e.nombre in self.receta.ediciones})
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
			self.receta.ediciones = [n for n in self.receta.ediciones if any(e.nombre == n for e in r)]
			self.poner(elegida)
			self.cargar()
			self.lista.SetFocus()
			self.ventana.decir(f"{len(r)} ediciones" if len(r) > 1 else "Una edición")
		self.ventana.ejecutar_en_segundo_plano("leer la imagen", trabajo, al_terminar)

	def poner(self, e: imagen.Edicion) -> None:
		self.receta.indice, self.receta.edicion = e.indice, e.nombre
		self.ventana.edicion_elegida(e)
		self.cambiado()

	def _elegir(self, n: int) -> None:
		if 0 <= n < len(self.ediciones) and self.ediciones[n].indice != self.receta.indice:
			self.poner(self.ediciones[n])
			self.analizar.Enable()

	def _marcar(self, n: int, si: bool) -> None:
		marcadas = set(self.receta.ediciones) - {self.ediciones[n].nombre} | ({self.ediciones[n].nombre} if si else set())
		self.receta.ediciones = [e.nombre for e in self.ediciones if e.nombre in marcadas]
		self.cambiado()


class DeCatalogo(Seccion):
	"""Una lista de casillas con buscador, categorías y, debajo, qué es cada cosa y qué se pierde."""
	SOLO_MARCADO = "Solo lo marcado"
	AYUDA_MARCAR = "Espacio marca o desmarca, Control y A lo marca todo."

	def __init__(self, padre, ventana, titulo: str, secciones: tuple[str, ...], pregunta: str, ayuda: str):
		self.titulo, self.secciones, self.pregunta, self.ayuda = titulo, secciones, pregunta, ayuda
		self.visibles: list[catalogo.Elemento] = []
		super().__init__(padre, ventana)

	def construir(self) -> None:
		_, self.buscador = crear_campo(self, "&Buscar:", wx.TextCtrl, sizer=self.orden, ayuda="Escribe parte del nombre o de la explicación y la lista se queda con lo que coincide. Da igual escribir los acentos o no.")
		self.espera: wx.CallLater | None = None
		self.buscador.Bind(wx.EVT_TEXT, self._al_escribir)
		self.grupos = sorted({e.grupo for e in self._catalogo() if e.grupo}, key=catalogo.sin_acentos)
		_, self.grupo = crear_campo(self, "Cate&goría:", wx.Choice, choices=self._categorias(), sizer=self.orden,
									ayuda="Enseña solo una categoría, o solo lo que ya has marcado. Al lado de cada una pone cuántos llevas marcados.")
		self.grupo.SetSelection(0)
		self.grupo.Bind(wx.EVT_CHOICE, lambda _e: self._pintar())
		self.lista = crear_lista(self, self.pregunta, "catalogo", self.AYUDA_MARCAR, casillas=True, sizer=self.orden, proporcion=3)
		self.lista.al_enfocar, self.lista.al_marcar = self._explicar, self._al_marcar
		texto, self.explicacion = crear_campo(self, "&Explicación:", wx.TextCtrl, style=SOLO_LEER, ayuda="Para qué sirve el elemento enfocado en la lista y qué pierdes si lo quitas.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.explicacion, 1, wx.EXPAND | wx.ALL, 6)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Marcar &todo", "Marca todo lo que se ve en la lista.", lambda: self._todos(True), fila)
		self.boton("&Desmarcar todo", "Desmarca todo lo que se ve en la lista.", lambda: self._todos(False), fila)
		if "winget" in self.secciones:
			self.boton("Marcar los de este e&quipo...", "Mira qué programas tienes instalados ahora y marca los mismos, para que el Windows nuevo los tenga.", self._los_de_aqui, fila)

	def _al_escribir(self, _evento) -> None:
		"""Busca al dejar de escribir: con cientos de filas, hacerlo en cada letra retrasa el teclado."""
		if self.espera is None:
			self.espera = wx.CallLater(200, lambda: self and self._pintar())
		else:
			self.espera.Start(200)

	@property
	def en_vivo(self) -> bool:
		"""¿Se está cambiando el Windows en marcha, y no preparando una ISO?"""
		return getattr(self.ventana, "area", None) is not None and self.ventana.area.clave == "cambiar"

	def _catalogo(self) -> list[catalogo.Elemento]:
		"""Lo del catálogo que sirve para el trabajo elegido: en un Windows en marcha hay cosas que no se pueden hacer."""
		return [e for s in self.secciones for e in catalogo.elementos(s) if not (self.en_vivo and e.datos.get("solo_iso"))]

	def _marcados(self) -> int:
		fuera = {(e.seccion, e.id) for s in self.secciones for e in catalogo.elementos(s) if e.datos.get("solo_iso")} if self.en_vivo else set()
		return sum((s, x) not in fuera for s in self.secciones for x in getattr(self.receta, s))

	def _categorias(self) -> list[str]:
		"""Lo que se elige en Categoría, con cuántos hay marcados en cada una."""
		def cuenta(marcados: int, todos: int) -> str:
			return f"{marcados} de {todos} marcados" if marcados else f"{todos}"
		lista = self._catalogo()
		si = {(e.seccion, e.id) for e in lista if e.id in getattr(self.receta, e.seccion)}
		return ["Todo", f"{self.SOLO_MARCADO}, {self._marcados() or 'nada'}"] + [
			f"{g}, " + cuenta(sum((e.seccion, e.id) in si for e in lista if e.grupo == g), sum(e.grupo == g for e in lista)) for g in self.grupos]

	def _contar(self) -> None:
		for n, texto in enumerate(self._categorias()):
			if self.grupo.GetString(n) != texto:
				self.grupo.SetString(n, texto)

	def estado(self) -> str:
		n = self._marcados()
		return f"{n} marcados" if n > 1 else "Uno marcado" if n else ""

	def todos(self) -> list[catalogo.Elemento]:
		lista = self._catalogo()
		if "winget" in self.secciones:                          # los pedidos por su identificador, en Añadir o al copiar los de este equipo
			lista += [catalogo.Elemento("winget", x, x, "No está en el catálogo: es su identificador de winget.", grupo="Fuera del catálogo") for x in self.receta.winget if not catalogo.buscar("winget", x)]
		return lista + [e for s in self.secciones for e in self.ventana.elementos_analizados(s)]

	def cargar(self) -> None:
		self.lista.ayuda_texto = self.AYUDA_MARCAR + (" Lo marcado se hará en el Windows que estás usando cuando lo apliques, en la última sección." if self.en_vivo else " Lo marcado irá en la ISO que vas a crear.") + " Izquierda y derecha recorren las columnas."
		self._contar()
		self._pintar()
		if set(self.secciones) & {"aplicaciones", "ajustes", "servicios", "tareas", "caracteristicas"}:
			self.ventana.mirar_este_equipo()

	def _pintar(self) -> None:
		busca = catalogo.sin_acentos(self.buscador.GetValue()).split()
		cual = self.grupo.GetSelection()
		grupo = self.grupos[cual - 2] if cual > 1 else ""
		foco = self.lista.elegida()
		actual = self.visibles[foco].id if 0 <= foco < len(self.visibles) else ""
		self.visibles = [e for e in self.todos() if (not grupo or e.grupo == grupo) and (cual != 1 or e.id in getattr(self.receta, e.seccion)) and all(x in e.para_buscar for x in busca)]
		n = next((i for i, e in enumerate(self.visibles) if e.id == actual), 0)
		perfiles = {p["id"]: p["nombre"] for p in catalogo.perfiles()}
		self.lista.poner([(e.nombre, "Con aviso" if e.ojo else "", e.grupo, ", ".join(perfiles[p] for p in e.perfiles if p in perfiles), e.explicacion, self._como_esta(e)) for e in self.visibles], n,
						 {i for i, e in enumerate(self.visibles) if e.id in getattr(self.receta, e.seccion)})
		if self.visibles:
			self._explicar(n)
		else:
			self.explicacion.SetValue("No hay nada que coincida." if busca else "Todavía no has marcado nada." if cual == 1 else "")

	def _explicar(self, n: int) -> None:
		if 0 <= n < len(self.visibles):
			esta = self._como_esta(self.visibles[n])
			self.explicacion.SetValue(self.visibles[n].explicacion + (f"\n\nEn este equipo: {esta[0].lower()}{esta[1:]}." if esta else ""))

	def _como_esta(self, e: catalogo.Elemento) -> str:
		return self.ventana.estado_equipo.get((e.seccion, e.id), (False, ""))[1]

	def poner_estado_equipo(self) -> None:
		"""Llega un rato después de abrir la sección: solo cambia esa columna, sin mover el foco."""
		for n, e in enumerate(self.visibles):
			self.lista.cambiar(n, 5, self._como_esta(e))
		self._explicar(self.lista.elegida())

	def _al_marcar(self, n: int, marcado: bool) -> bool | None:
		if not 0 <= n < len(self.visibles):
			return None
		e = self.visibles[n]
		lista = getattr(self.receta, e.seccion)
		choca = [x for x in catalogo.incompatibles(e.id) if x in lista] if marcado and e.seccion == "ajustes" else []
		if choca and self.lista.en_bloque:
			return False                                         # al marcarlo todo se queda el primero de los que no van juntos
		if choca:
			# marcar uno quita el contrario, como en un grupo de opciones, y se dice cuál
			for x in choca:
				lista.remove(x)
			self.lista.poner_marcas([i for i, v in enumerate(self.visibles) if v.id in choca], False)
			self.ventana.decir("Desmarcado, porque no van juntos: " + ", ".join(catalogo.buscar("ajustes", x).nombre for x in choca))
		if marcado and e.id not in lista:
			lista.append(e.id)
		elif not marcado and e.id in lista:
			lista.remove(e.id)
		if not self.lista.en_bloque:
			self._contar()
			self.cambiado()
		return None

	def _los_de_aqui(self) -> None:
		self.ventana.decir("Mirando los programas de este equipo")

		def trabajo(_detener):
			try:
				return programas.instalados()
			except programas.SinWinget as e:
				return str(e)

		def al_terminar(r) -> None:
			if isinstance(r, str):
				mostrar_error(self.ventana, r, self.titulo)
				return
			conocidos, otros = r
			if not conocidos and not otros:
				mostrar_mensaje(self.ventana, "Winget no conoce ninguno de los programas de este equipo.", self.titulo)
				return
			opciones = [f"&Los {len(conocidos)} que están en el catálogo", f"&Todos, también los {len(otros)} que no están"] if otros and conocidos else ["&Marcarlos"]
			cual = elegir_opcion(self.ventana, f"Winget conoce {len(conocidos) + len(otros)} programas de este equipo. ¿Cuáles marco?" + ("\n\nNo están en el catálogo: " + ", ".join(otros) if otros else ""), self.titulo, opciones)
			if cual is None:
				return
			nuevos = [x for x in conocidos + (otros if cual or not conocidos else []) if x not in self.receta.winget]
			self.receta.winget += nuevos
			self.grupo.SetSelection(1)
			self.cambiado()
			self.cargar()
			self.lista.SetFocus()
			self.ventana.decir(f"{len(nuevos)} marcados" if len(nuevos) != 1 else "Uno marcado")
		self.ventana.ejecutar_en_segundo_plano("mirar los programas de este equipo", trabajo, al_terminar)

	def _todos(self, marcado: bool) -> None:
		self.lista.todas(marcado)
		self._contar()
		self.cambiado()
		self.lista.SetFocus()


class Anadidos(Seccion):
	titulo = "Añadir controladores, programas y archivos"
	ayuda = "Mete en tu Windows cosas tuyas: controladores, actualizaciones, programas que tengas descargados, archivos, claves de registro y guiones."
	QUE = ("&Carpeta de controladores", "&Actualización de Windows", "&Programa que se instala solo", "Programa de &winget", "A&rchivo o carpeta para copiar", "Archivo de re&gistro, .reg", "Guion para el primer &inicio")

	def construir(self) -> None:
		self.lista = crear_lista(self, "E&lementos añadidos:", "anadidos", "Lo que se mete en tu Windows. Suprimir quita los marcados con Espacio o, si no hay ninguno, el que tiene el foco.", casillas=True, sizer=self.orden)
		self.lista.teclas[wx.WXK_DELETE] = self._quitar
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Aña&dir...", "Pregunta qué quieres añadir.", self._anadir, fila)
		self.boton("&Quitar", "Quita de la lista los marcados o, si no hay ninguno, el que tiene el foco. No borra ningún archivo.", self._quitar, fila)
		self.instalador = self.casilla("Poner los controladores también en el &instalador", "Hace falta si el instalador de Windows no encuentra tu disco o tu wifi.", "", "controladores_instalador")

	def _filas(self) -> list[tuple[str, str, str, list, object]]:
		r = self.receta
		return ([("Controladores", x, "", r.controladores, x) for x in r.controladores] + [("Actualización", x, "", r.actualizaciones, x) for x in r.actualizaciones]
				+ [("Programa", p["archivo"], p.get("argumentos", ""), r.programas, p) for p in r.programas] + [("Winget", x, "", r.winget, x) for x in r.winget if not catalogo.buscar("winget", x)]
				+ [("Archivo", a["origen"], "en C:\\" + a["destino"], r.archivos, a) for a in r.archivos] + [("Registro", x, "", r.registros, x) for x in r.registros]
				+ [("Guion", x, "", r.guiones, x) for x in r.guiones])

	def estado(self) -> str:
		n = len(self._filas())
		return f"{n} añadidos" if n > 1 else "Uno añadido" if n else ""

	def cargar(self) -> None:
		self.lista.poner([(que, tipo, detalle) for tipo, que, detalle, _l, _x in self._filas()], self.lista.elegida())
		self.instalador.SetValue(self.receta.controladores_instalador)

	def _quitar(self) -> None:
		filas = self._filas()
		fuera = self.lista.filas_marcadas() or ([self.lista.elegida()] if self.lista.elegida() != wx.NOT_FOUND else [])
		for n in fuera:
			filas[n][3].remove(filas[n][4])
		if fuera:
			self.cambiado()
			self.cargar()
			self.ventana.decir("Quitado" if len(fuera) == 1 else f"{len(fuera)} quitados")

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
		self.lista.elegir(self.lista.GetItemCount() - 1)
		self.lista.SetFocus()


class Automatica(Seccion):
	titulo = "Instalación automática"
	ayuda = "Contesta de antemano a lo que pregunta el instalador: cuenta, idioma, disco, wifi y clave. Así Windows se instala solo, incluso en equipos que no cumplen los requisitos."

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

	def estado(self) -> str:
		return "Activada" if self.receta.instalacion.activa else ""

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
	ayuda = "Repasa todo lo elegido, con sus avisos, y crea la ISO. Es el último paso."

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
	from app.ui.descargar import DescargarActualizaciones, DescargarWindows
	from app.ui.herramientas import Aplicar, EsteWindows, Grabar, Imagenes, MenuArranque, Portatil, WindowsPE
	from app.ui.lector import Lector
	from app.services.tareas import _es_pe
	from app.ui.mantener import AlArrancar, AntesDeFormatear, ProgramasDelEquipo, Reparar, Rescate

	# En un Windows PE no hay Windows en marcha que cuidar, pero sí el que no arranca
	cuidar = [Rescate] if _es_pe() else [Aplicar, Reparar, ProgramasDelEquipo, AlArrancar, AntesDeFormatear, EsteWindows, Rescate, MenuArranque]
	# El orden en que se ven lo pone app/ui/areas.py
	return [
		Origen(padre, ventana),
		DeCatalogo(padre, ventana, "Quitar aplicaciones", ("aplicaciones", "especiales"), "Aplicaciones que se &quitan:",
				   "Las aplicaciones que Windows trae puestas y no quieres: noticias, Copilot, Xbox, Teams, las del fabricante, OneDrive o Edge. Marca las que quieras quitar."),
		DeCatalogo(padre, ventana, "Quitar componentes", ("componentes",), "Componentes que se &quitan:",
				   "Piezas opcionales de Windows que se pueden quitar para que ocupe menos, como el reconocimiento de voz o PowerShell ISE."),
		DeCatalogo(padre, ventana, "Características de Windows", ("caracteristicas",), "Cambios en las característi&cas:",
				   "Partes de Windows que vienen apagadas y puedes activar, como .NET 3.5, el subsistema de Linux o Hyper-V, y otras que puedes quitar."),
		DeCatalogo(padre, ventana, "Servicios", ("servicios",), "Servicios que se desacti&van:",
				   "Programas que Windows tiene siempre funcionando por detrás. Aquí se desactivan los que no necesites, para ganar privacidad y memoria."),
		DeCatalogo(padre, ventana, "Ajustes", ("ajustes",), "A&justes que se aplican:",
				   "Cómo quieres que se comporte y se vea Windows: privacidad, inteligencia artificial, menú Inicio, Explorador, energía, actualizaciones, accesibilidad y más."),
		DeCatalogo(padre, ventana, "Tareas programadas", ("tareas",), "Tareas que se desacti&van:",
				   "Trabajos que Windows hace por su cuenta a ciertas horas, como recoger datos de uso. Aquí se desactivan."),
		DeCatalogo(padre, ventana, "Programas que se instalan", ("winget",), "Pr&ogramas:",
				   "Los programas que quieres tener. Están por categorías y se bajan con winget: en un Windows nuevo, la primera vez que entres en él; en el que estás usando, al aplicarlo. Hace falta Internet."),
		DeCatalogo(padre, ventana, "Idiomas y herramientas de Microsoft", ("anadir",), "Idiomas y herramientas que se &instalan:",
				   "Más idiomas para Windows y herramientas de Microsoft, como las de administrar servidores. Se bajan de Microsoft: en un Windows nuevo, la primera vez que entres en él; en el que estás usando, al aplicarlo."),
		Anadidos(padre, ventana), Lector(padre, ventana), Automatica(padre, ventana), Crear(padre, ventana),
		Grabar(padre, ventana), Portatil(padre, ventana), WindowsPE(padre, ventana), Imagenes(padre, ventana),
		*(c(padre, ventana) for c in cuidar),
		DescargarWindows(padre, ventana), DescargarActualizaciones(padre, ventana),
	]
