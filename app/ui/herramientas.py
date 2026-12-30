"""Las secciones que no son la receta: grabar en USB, Windows portátil, Windows PE, imágenes, el menú de arranque y el Windows en marcha."""
from __future__ import annotations

import logging
from pathlib import Path

import wx

from app.services import activacion, certificados, controladores, devueltos, discos, equipo, imagen, mantenimiento, nvda, tareas, vivo
from app.ui.accesibilidad import confirmar, crear_campo, elegir_opcion, mostrar_error, mostrar_mensaje, pedir_texto
from app.ui.dialogo_texto import mostrar_texto
from app.ui.listas import crear_lista
from app.ui.secciones import PROCESADORES, SOLO_LEER, Seccion

log = logging.getLogger(__name__)
ISOS = "Imágenes ISO (*.iso)|*.iso"
IMAGENES = "Imágenes de Windows (*.wim;*.esd;*.swm)|*.wim;*.esd;*.swm"


class ConArchivos(Seccion):
	"""Lo que comparten: pedir archivos y elegir un disco."""

	def abrir_archivo(self, titulo: str, comodin: str) -> str:
		with wx.FileDialog(self, titulo, wildcard=comodin, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			return d.GetPath() if d.ShowModal() == wx.ID_OK else ""

	def guardar_archivo(self, titulo: str, comodin: str, nombre: str) -> str:
		with wx.FileDialog(self, titulo, defaultFile=nombre, wildcard=comodin, style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT) as d:
			return d.GetPath() if d.ShowModal() == wx.ID_OK else ""

	def abrir_carpeta(self, titulo: str) -> str:
		with wx.DirDialog(self, titulo, style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST) as d:
			return d.GetPath() if d.ShowModal() == wx.ID_OK else ""

	def lista_discos(self, etiqueta: str, interna: str) -> None:
		self.discos = crear_lista(self, etiqueta, "discos", "Los discos conectados, con su tamaño y lo que contienen. F5 vuelve a buscar. El disco del Windows que estás usando no sale nunca.", sizer=self.orden)
		self.discos.teclas[wx.WXK_F5] = self._otra_vez
		self.internos = wx.CheckBox(self, label=interna)
		self.internos.SetHelpText("Normalmente solo salen los USB y los discos externos, para no borrar por error uno de dentro del equipo.")
		self.internos.Bind(wx.EVT_CHECKBOX, lambda _e: self.buscar_discos())
		self.orden.Add(self.internos, 0, wx.ALL, 6)
		self.hay: list[discos.Disco] = []

	def _otra_vez(self) -> None:
		self.buscar_discos()
		self.ventana.decir(f"{len(self.hay)} discos" if self.hay else "No hay ningún disco externo")

	def buscar_discos(self) -> None:
		antes = self.disco()
		self.hay = [d for d in discos.listar() if not d.sistema and (d.externo or self.internos.GetValue())]
		filas = [(d.nombre, discos.tamano(d.bytes), d.bus, ", ".join(f"{u.letra} {u.etiqueta}".strip() for u in d.unidades) or "Sin letras de unidad", str(d.numero)) for d in self.hay]
		self.discos.poner(filas or [("No hay ningún disco externo conectado. Conéctalo y pulsa F5",)], next((n for n, d in enumerate(self.hay) if antes and d.firma == antes.firma), 0))

	def disco(self) -> discos.Disco | None:
		n = self.discos.elegida()
		return self.hay[n] if 0 <= n < len(self.hay) else None

	def lista_acciones(self) -> None:
		"""La lista de ``ACCIONES``: Intro hace la elegida."""
		self.acciones = crear_lista(self, "Accio&nes:", "acciones", "Intro hace la acción elegida. Debajo se explica cada una.", sizer=self.orden, proporcion=2)
		self.acciones.poner([(a[1], a[2]) for a in self.ACCIONES])
		self.acciones.al_entrar, self.acciones.al_enfocar = lambda: self._hacer(), self._explicar

	def _explicar(self, n: int = 0) -> None:
		self.explicacion.SetValue(self.ACCIONES[n][2])

	def seguro_de_borrar(self, d: discos.Disco, para: str) -> bool:
		"""Borrar un disco no tiene vuelta atrás: no basta con un Intro."""
		dentro = "\n".join(f"- {u.letra} {u.etiqueta or 'sin nombre'}, {discos.tamano(u.bytes - u.libres)} ocupados" for u in d.unidades) or "- nada que Windows reconozca"
		texto = f"Se BORRARÁ ENTERO este disco para {para}:\n\nDisco {d.numero}, {d.nombre}, {discos.tamano(d.bytes)}, {d.bus}\n\nContiene:\n{dentro}\n\nNo se puede deshacer. ¿Seguir?"
		if confirmar(self.ventana, texto, "Borrar un disco", peligroso=True) != wx.ID_YES:
			return False
		escrito = pedir_texto(self.ventana, "Para confirmarlo, escribe &borrar:", "Borrar un disco", ayuda="Cualquier otra cosa lo cancela, y no se toca nada.")
		if (escrito or "").strip().lower() != "borrar":
			self.ventana.decir("Cancelado. No se ha tocado nada")
			return False
		return True


class Grabar(ConArchivos):
	titulo = "Grabar en un USB o disco"
	ayuda = "Pasa una ISO a una memoria USB o a un disco para poder arrancar con él e instalar Windows. Vale cualquier ISO de Windows, no solo las creadas aquí."
	RESTO = (("exfat", "Una unidad de datos exFAT, para usar en cualquier equipo"), ("ntfs", "Una unidad de datos NTFS, solo para Windows"), ("", "Dejarlo sin usar"))

	def construir(self) -> None:
		_, self.origen = crear_campo(self, "&Qué se graba:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="La ISO que has creado, un Windows PE o cualquier ISO de Windows 10 u 11.")
		self.boton("&Elegir ISO...", "Busca la ISO que quieres grabar.", self._elegir)
		self.lista_discos("&Disco:", "Enseñar también los discos in&ternos")
		_, self.resto = crear_campo(self, "Con el espacio que so&bre:", wx.Choice, choices=[n for _i, n in self.RESTO], sizer=self.orden, ayuda="El arranque va en una partición FAT32, que como mucho puede tener 32 GB.")
		self.resto.SetSelection(0)
		self.gpt = self._opcion("Usar particiones &GPT", "Hace falta en discos de más de 2 TB. A cambio, el disco solo arranca en equipos con UEFI. Sin marcar, arranca en todos.")
		self.firma = self._opcion("Arranque con la &firma de 2023", "Para equipos con arranque seguro que ya no aceptan los certificados de 2011. En un equipo sin actualizar podría no arrancar. Si dudas, no lo marques.")
		self.comprobar = self._opcion("&Comprobar lo grabado", "Vuelve a leerlo todo del disco y lo compara. Tarda más, pero descubre los USB defectuosos.")
		self.comprobar.SetValue(True)
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Bo&rrar el disco y grabar...", "Borra el disco elegido y lo deja listo para arrancar.", self._borrar, fila)
		self.boton("Cop&iar en una unidad sin borrarla...", "Añade los archivos a una unidad que ya tenga formato. Si es FAT32, los equipos con UEFI arrancan de ella.", self._copiar, fila)

	def _opcion(self, texto: str, ayuda: str) -> wx.CheckBox:
		c = wx.CheckBox(self, label=texto)
		c.SetHelpText(ayuda)
		self.orden.Add(c, 0, wx.ALL, 6)
		return c

	def cargar(self) -> None:
		if not self.ventana.para_grabar and self.ventana.destino and Path(self.ventana.destino).is_file():
			self.ventana.para_grabar = self.ventana.destino
		self.origen.SetValue(self.ventana.para_grabar or "Sin elegir")
		self.buscar_discos()

	def _elegir(self) -> None:
		if ruta := self.abrir_archivo("ISO para grabar", ISOS):
			self.ventana.para_grabar = ruta
			self.cargar()
			self.origen.SetFocus()

	def _listo(self) -> bool:
		if not self.ventana.para_grabar:
			mostrar_error(self.ventana, "Elige primero la ISO que quieres grabar.", self.titulo)
		return bool(self.ventana.para_grabar)

	def _borrar(self) -> None:
		d = self.disco()
		if not self._listo():
			return
		if d is None:
			mostrar_error(self.ventana, "No hay ningún disco elegido. Conecta el USB y pulsa F5 en la lista.", self.titulo)
			return
		if self.seguro_de_borrar(d, f"grabar {Path(self.ventana.para_grabar).name}"):
			self.ventana.hacer("grabar", "Grabar en un disco", {"origen": self.ventana.para_grabar, "modo": "borrar", "disco": d.firma, "gpt": self.gpt.GetValue(), "resto": self.RESTO[self.resto.GetSelection()][0],
							   "comprobar": self.comprobar.GetValue(), "firma2023": self.firma.GetValue()}, elevar=True)
			self.buscar_discos()

	def _copiar(self) -> None:
		if self._listo() and (carpeta := self.abrir_carpeta("Unidad donde copiar, por ejemplo E:")):
			raiz = Path(carpeta).anchor
			if confirmar(self.ventana, f"Se copiarán los archivos en {raiz}, sin borrar lo que haya. Los que se llamen igual se cambian por los nuevos. ¿Seguir?", self.titulo) == wx.ID_YES:
				self.ventana.hacer("grabar", "Copiar en una unidad", {"origen": self.ventana.para_grabar, "modo": "copiar", "carpeta": raiz, "comprobar": self.comprobar.GetValue(), "firma2023": self.firma.GetValue()}, elevar=False)


class Portatil(ConArchivos):
	titulo = "Windows portátil o ya instalado"
	ayuda = "Pone un Windows completo en un disco externo o en un disco virtual, listo para arrancar, sin pasar por el instalador."
	DONDE = ("En un disco, para llevarlo de un equipo a otro", "En un disco, instalado para un solo equipo", "En un archivo de disco virtual, VHDX")

	def construir(self) -> None:
		_, self.que = crear_campo(self, "Windows y &receta:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="Se usan la ISO y la edición elegidas en Windows de partida.")
		_, self.donde = crear_campo(self, "Dón&de:", wx.Choice, choices=list(self.DONDE), sizer=self.orden, ayuda="Portátil: arranca en cualquier equipo y no toca sus discos. Para un solo equipo: queda como recién instalado, sin pasar por el instalador. VHDX: un archivo que arranca desde el menú de este equipo o en una máquina virtual.")
		self.donde.SetSelection(0)
		self.donde.Bind(wx.EVT_CHOICE, lambda _e: self._ajustar())
		self.lista_discos("D&isco:", "Enseñar también los discos in&ternos")
		_, self.gigas = crear_campo(self, "&Gigas del disco virtual:", wx.SpinCtrl, min=40, max=2000, initial=100, sizer=self.orden, expandir=False, ayuda="El tamaño máximo. El archivo empieza pequeño y crece según se llena.")
		self.receta_ = wx.CheckBox(self, label="Aplicar los cambios de la rec&eta")
		self.receta_.SetHelpText("Quita y ajusta lo mismo que en la ISO. Las cuentas, los programas y NVDA se ponen siempre.")
		self.receta_.SetValue(True)
		self.menu = wx.CheckBox(self, label="Añadirlo al &menú de arranque de este equipo")
		self.menu.SetHelpText("Al encender podrás elegir entre tu Windows y este. El tuyo sigue siendo el que arranca solo. Se quita en «Arreglar un equipo que no arranca», Menú de arranque de este equipo.")
		self.gpt = wx.CheckBox(self, label="Usar partici&ones GPT")
		self.gpt.SetHelpText("Solo arranca en equipos con UEFI. Hace falta en discos de más de 2 TB y para arrancar un VHDX en un equipo con UEFI.")
		for c in (self.receta_, self.menu, self.gpt):
			self.orden.Add(c, 0, wx.ALL, 6)
		self.boton("&Crear Windows...", "Prepara el disco y copia Windows. Tarda entre diez minutos y una hora, según el disco.", self._crear)

	def cargar(self) -> None:
		r = self.receta
		self.que.SetValue(f"{r.edicion}, receta {r.nombre}" if r.indice else "Falta elegir la ISO en Windows de partida")
		self.buscar_discos()
		self._ajustar()

	def _ajustar(self) -> None:
		vhd = self.donde.GetSelection() == 2
		for c in (self.discos, self.internos):
			c.Enable(not vhd)
		for c in (self.gigas, self.menu):
			c.Enable(vhd)

	def _crear(self) -> None:
		r, n, d = self.receta, self.donde.GetSelection(), self.disco()
		if problemas := r.problemas():
			mostrar_error(self.ventana, "\n".join(problemas), self.titulo)
			return
		datos = {"donde": "vhd" if n == 2 else "disco", "gpt": self.gpt.GetValue(), "portatil": n == 0, "aplicar_receta": self.receta_.GetValue()}
		if n == 2:
			archivo = self.guardar_archivo("Disco virtual", "Disco virtual (*.vhdx)|*.vhdx", f"{r.nombre}.vhdx")
			if not archivo:
				return
			datos |= {"archivo": archivo, "gigas": self.gigas.GetValue(), "menu_arranque": self.menu.GetValue()}
		elif d is None:
			mostrar_error(self.ventana, "No hay ningún disco elegido. Conéctalo y pulsa F5 en la lista.", self.titulo)
			return
		elif not self.seguro_de_borrar(d, f"poner {r.edicion}"):
			return
		else:
			datos["disco"] = d.firma
		self.ventana.hacer("portatil", "Crear Windows", datos, elevar=True)


class WindowsPE(ConArchivos):
	titulo = "Windows PE con escritorio"
	ayuda = "Crea un Windows pequeño que arranca desde un USB, con voz y escritorio, para arreglar equipos, rescatar archivos o instalar."
	QUE = ("Programa &portátil", "&Archivo o carpeta", "&Controladores")

	def construir(self) -> None:
		_, self.que = crear_campo(self, "&Windows de partida:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden,
								  ayuda="Un Windows PE arranca desde un USB sin instalar nada, para rescatar archivos o preparar equipos. Se construye con la ISO elegida en Windows de partida, y no hacen falta permisos de administrador.")
		_, self.lector = crear_campo(self, "&Lector de pantalla:", wx.Choice, choices=["NVDA, con mi voz y mi configuración", "El Narrador", "Ninguno"], sizer=self.orden, ayuda="El que habla en cuanto arranca. NVDA es el instalado en este equipo, salvo que hayas elegido otro en «Crear un Windows a medida», Lector de pantalla.")
		self.lector.Bind(wx.EVT_CHOICE, lambda _e: self._dato("lector", self.lector.GetSelection()))
		self.lista = crear_lista(self, "Programas, archi&vos y controladores:", "pe", "Lo que va dentro. Suprimir quita los marcados con Espacio o, si no hay ninguno, el que tiene el foco. Los programas salen en el escritorio del Windows PE.", casillas=True, sizer=self.orden)
		self.lista.teclas[wx.WXK_DELETE] = self._quitar
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Añad&ir...", "Un programa portátil, un archivo o una carpeta de controladores.", self._anadir, fila)
		self.boton("&Quitar", "Quita de la lista los marcados o, si no hay ninguno, el que tiene el foco. No borra nada de tu disco.", self._quitar, fila)
		self.boton("Los controladores de &este equipo", "Añade los de red, sonido y discos de este equipo, para que el Windows PE lo reconozca todo.", self._de_aqui, fila)
		self.instalador = wx.CheckBox(self, label="Llevar también el instalador de Win&dows")
		self.instalador.SetHelpText("El mismo USB sirve para rescatar un equipo y para instalar Windows. Ocupa unos 7 GB más.")
		self.instalador.Bind(wx.EVT_CHECKBOX, lambda _e: self._dato("instalador", self.instalador.GetValue()))
		self.orden.Add(self.instalador, 0, wx.ALL, 6)
		_, self.wifi = crear_campo(self, "Conectarse solo a la wi&fi:", wx.TextCtrl, sizer=self.orden, ayuda="El nombre de tu red, tal cual. En blanco, te conectas tú desde el escritorio. La contraseña se pide al crear y queda dentro del Windows PE.")
		self.wifi.Bind(wx.EVT_TEXT, lambda _e: self._dato("wifi", self.wifi.GetValue().strip()))
		_, self.memoria = crear_campo(self, "&Megas libres en la unidad X:", wx.SpinCtrl, min=512, max=8192, initial=1024, sizer=self.orden, expandir=False, ayuda="El espacio para escribir mientras funciona. Sale de la memoria del equipo: con 1024 basta un equipo de 4 GB.")
		self.memoria.Bind(wx.EVT_SPINCTRL, lambda _e: self._dato("memoria", self.memoria.GetValue()))
		self.boton("&Crear el Windows PE...", "Crea una ISO. Después puedes grabarla en un USB.", self._crear)

	def _dato(self, clave: str, valor) -> None:
		if self.receta.pe.get(clave) != valor:
			self.receta.pe[clave] = valor
			self.cambiado()

	def _filas(self) -> list[tuple[str, str, str, list, object]]:
		p = self.receta.pe
		return ([(x["nombre"], "Programa", x["origen"], p["programas"], x) for x in p.get("programas", [])] + [(x["origen"], "Archivos", f"En X:\\{x['destino']}", p["archivos"], x) for x in p.get("archivos", [])]
				+ [(Path(x).name, "Controladores", x, p["controladores"], x) for x in p.get("controladores", [])])

	def cargar(self) -> None:
		r = self.receta
		self.que.SetValue(r.edicion if r.indice else "Falta elegir la ISO en Windows de partida")
		self.lector.SetSelection(int(r.pe.get("lector", 0 if self._nvda() else 1)))
		self.lista.poner([f[:3] for f in self._filas()], self.lista.elegida())
		self.instalador.SetValue(bool(r.pe.get("instalador")))
		self.wifi.ChangeValue(str(r.pe.get("wifi", "")))
		self.memoria.SetValue(int(r.pe.get("memoria", 1024)))

	def _nvda(self) -> tuple[str, str, list[str]] | None:
		i = self.receta.instalacion
		if i.nvda and i.nvda_config:
			return i.nvda, i.nvda_config, i.nvda_complementos
		if donde := nvda.instalado():
			config = nvda.configuracion_de(donde)
			return str(donde), str(config), nvda.recomendados(config)
		return None

	def _quitar(self) -> None:
		filas = self._filas()
		fuera = self.lista.filas_marcadas() or ([self.lista.elegida()] if self.lista.elegida() != wx.NOT_FOUND else [])
		for n in fuera:
			filas[n][3].remove(filas[n][4])
		if fuera:
			self.cambiado()
			self.cargar()
			self.ventana.decir("Quitado" if len(fuera) == 1 else f"{len(fuera)} quitados")

	def _meter(self, clave: str, valor) -> None:
		self.receta.pe.setdefault(clave, []).append(valor)
		self.cambiado()
		self.cargar()
		self.lista.SetFocus()

	def _anadir(self) -> None:
		n = elegir_opcion(self.ventana, "¿Qué quieres añadir al Windows PE?", "Añadir", self.QUE)
		if n == 0:
			if ruta := self.abrir_archivo("El .exe del programa", "Programas (*.exe)|*.exe"):
				p = Path(ruta)
				que = elegir_opcion(self.ventana, f"¿{p.name} necesita los demás archivos de su carpeta, {p.parent.name}?", "Programa portátil", ("&Sí, toda la carpeta", "&No, solo ese archivo"))
				nombre = None if que is None else pedir_texto(self.ventana, "&Nombre en el escritorio:", "Programa portátil", p.stem)
				if nombre and nombre.strip():
					self._meter("programas", {"nombre": nombre.strip(), "origen": str(p.parent if que == 0 else p), "ejecutable": p.name, "argumentos": ""})
		elif n == 1:
			que = elegir_opcion(self.ventana, "¿Un archivo o una carpeta entera?", "Añadir", ("&Archivo", "Ca&rpeta"))
			ruta = "" if que is None else self.abrir_carpeta("Carpeta") if que else self.abrir_archivo("Archivo", "Todos (*.*)|*.*")
			if ruta:
				self._meter("archivos", {"origen": ruta, "destino": "Archivos"})
		elif n == 2 and (ruta := self.abrir_carpeta("Carpeta con los controladores, se miran también las de dentro")):
			self._meter("controladores", ruta)

	def _de_aqui(self) -> None:
		utiles = [c for c in controladores.listar() if c.clase in ("Red", "Sonido", "Discos", "Bluetooth", "USB") and c.bytes < 60 * discos.MB]
		if not utiles:
			mostrar_mensaje(self.ventana, "Este equipo funciona con los controladores que ya trae Windows. No hace falta añadir nada.", self.titulo)
			return
		peso = discos.tamano(sum(c.bytes for c in utiles))
		if confirmar(self.ventana, f"Se añadirán {len(utiles)} controladores, {peso}. Los más grandes, como los de la gráfica, se quedan fuera porque el Windows PE no los necesita. ¿Seguir?", self.titulo) == wx.ID_YES:
			for c in utiles:
				self.receta.pe.setdefault("controladores", []).append(str(controladores.almacen() / c.carpeta))
			self.cambiado()
			self.cargar()
			self.ventana.decir(f"{len(utiles)} controladores añadidos")

	def _crear(self) -> None:
		r, p = self.receta, self.receta.pe
		if not r.origen or not r.indice:
			mostrar_error(self.ventana, "Elige antes la ISO y la edición en Windows de partida.", self.titulo)
			return
		n, copia = self.lector.GetSelection(), self._nvda()
		if n == 0 and copia is None:
			mostrar_error(self.ventana, "No hay ningún NVDA instalado en este equipo. Elige aquí el Narrador, o una copia portátil en «Crear un Windows a medida», Lector de pantalla.", self.titulo)
			return
		datos = {**p, "nvda": "", "narrador": n == 1, "wifi": {}}
		if n == 0:
			datos |= {"nvda": copia[0], "nvda_config": copia[1], "nvda_complementos": list(copia[2])}
		if p.get("wifi"):
			clave = pedir_texto(self.ventana, f"&Contraseña de {p['wifi']}:", "Wifi", contrasena=True, ayuda="Queda escrita dentro del Windows PE: quien tenga el USB podría leerla.")
			if clave is None:
				return
			datos["wifi"] = {"nombre": p["wifi"], "clave": clave}
		if destino := self.guardar_archivo("Guardar el Windows PE", ISOS, "Windows PE.iso"):
			if Path(destino).resolve() == Path(r.origen).resolve():
				mostrar_error(self.ventana, "La ISO nueva no puede ser la misma que la original. Elige otro nombre.", self.titulo)
			elif self.ventana.hacer("pe", "Crear Windows PE", datos, elevar=False, destino=destino):
				self.ventana.para_grabar = destino


class Imagenes(ConArchivos):
	titulo = "Imágenes de Windows"
	ayuda = "Trabaja con archivos WIM, ESD y SWM: ver qué llevan, sacar una edición, unirlas, partirlas, convertirlas o hacer una imagen de un disco."
	ACCIONES = (
		("exportar", "Copiar una edición a otro archivo, WIM o ESD", "Saca una edición sola, la añade a otra imagen o cambia de formato. ESD ocupa menos y tarda más."),
		("borrar", "Quitar una edición de la imagen", "La quita del archivo elegido y recupera su espacio."),
		("partir", "Partir la imagen en trozos", "Para que quepa en un USB con formato FAT32, que no admite archivos de 4 GB."),
		("juntar", "Juntar trozos en una sola imagen", "Elige el primero de los trozos, el que no lleva número."),
		("extraer", "Sacar archivos de una edición", "Por ejemplo Windows\\Media. Admite asteriscos."),
		("verificar", "Comprobar que la imagen no está dañada", "La lee entera y compara sus huellas."),
		("iso", "Crear una ISO con una carpeta", "Con los archivos de un disco de Windows copiados en una carpeta."),
		("capturar", "Hacer copia de una unidad con Windows", "Guarda en una imagen el Windows entero, con programas y archivos, aunque esté en marcha."),
		("restaurar", "Devolver una copia a un disco", "Borra el disco elegido, le pone esa imagen y la deja lista para arrancar."),
	)

	def construir(self) -> None:
		_, self.archivo = crear_campo(self, "&Imagen:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="Un archivo WIM, ESD o SWM, como el install.wim que va en la carpeta sources de la ISO.")
		self.boton("E&legir imagen...", "Busca el archivo.", self._elegir)
		self.lista = crear_lista(self, "&Ediciones que contiene:", "ediciones", "La acción se hace con la elegida.", sizer=self.orden)
		self.lista_acciones()
		self.lista_discos("Disco para de&volver una copia:", "Enseñar también los discos in&ternos")
		_, self.explicacion = crear_campo(self, "E&xplicación:", wx.TextCtrl, style=SOLO_LEER, sizer=self.orden, ayuda="Qué hace la acción elegida.")
		self.boton("Ha&cer...", "Hace la acción elegida.", self._hacer)
		self.ruta, self.ediciones = "", []
		self._explicar()

	def cargar(self) -> None:
		self.archivo.SetValue(self.ruta or "Sin elegir")
		self.lista.poner([(e.nombre, e.version, e.idioma, discos.tamano(e.bytes), PROCESADORES.get(e.arquitectura, e.arquitectura)) for e in self.ediciones], self.lista.elegida())
		self.buscar_discos()

	def _elegir(self) -> None:
		if ruta := self.abrir_archivo("Imagen de Windows", IMAGENES):
			self.leer(ruta)

	def leer(self, ruta: str) -> None:
		try:
			self.ediciones, self.ruta = imagen.ediciones(Path(ruta)), ruta
		except imagen.ImagenNoValida as e:
			mostrar_error(self.ventana, str(e), self.titulo)
			return
		self.cargar()
		self.lista.SetFocus()

	def _hacer(self) -> None:
		que, titulo, _ = self.ACCIONES[self.acciones.elegida()]
		n = self.lista.elegida()
		if que not in ("iso", "capturar") and not self.ruta:
			mostrar_error(self.ventana, "Elige primero una imagen.", self.titulo)
			return
		datos, elevar = {"que": que, "archivo": self.ruta, "indice": self.ediciones[n].indice if 0 <= n < len(self.ediciones) else 0}, que in ("capturar", "restaurar")
		base = Path(self.ruta).stem or "imagen"
		if que == "exportar":
			destino = self.guardar_archivo("Copiar la edición en", "Imagen WIM (*.wim)|*.wim|Imagen ESD, más pequeña (*.esd)|*.esd", f"{base}_{datos['indice']}")
		elif que == "partir":
			destino = self.guardar_archivo("Primer trozo", "Trozos (*.swm)|*.swm", base + ".swm")
		elif que == "juntar":
			destino = self.guardar_archivo("Imagen completa", "Imagen WIM (*.wim)|*.wim", base + ".wim")
		elif que == "extraer":
			rutas = pedir_texto(self.ventana, "&Archivos o carpetas, uno en cada línea:", titulo, "Windows\\Media", multilinea=True)
			destino = self.abrir_carpeta("Dónde dejarlos") if rutas and rutas.strip() else ""
			datos["rutas"] = [x.strip() for x in (rutas or "").splitlines() if x.strip()]
		elif que == "iso":
			datos["archivo"] = self.abrir_carpeta("Carpeta con los archivos del disco de Windows")
			destino = self.guardar_archivo("ISO nueva", ISOS, "Windows.iso") if datos["archivo"] else ""
		elif que == "capturar":
			datos["archivo"] = self.abrir_carpeta("Unidad con Windows, por ejemplo C:")
			destino = self.guardar_archivo("Guardar la copia, mejor en otro disco", "Imagen WIM (*.wim)|*.wim", "Copia de Windows.wim") if datos["archivo"] else ""
			if destino and Path(destino).anchor.lower() == Path(datos["archivo"]).anchor.lower():
				mostrar_error(self.ventana, "La copia no se puede guardar en la misma unidad que se copia.", titulo)
				return
		else:
			destino = "-"
			if que == "borrar" and (len(self.ediciones) < 2 or confirmar(self.ventana, f"Se quitará «{self.ediciones[n].nombre}» de {Path(self.ruta).name}. No se puede deshacer. ¿Seguir?", titulo, peligroso=True) != wx.ID_YES):
				if len(self.ediciones) < 2:
					mostrar_error(self.ventana, "Es la única edición: no se puede quitar.", titulo)
				return
			if que == "restaurar":
				d = self.disco()
				if d is None:
					mostrar_error(self.ventana, "Elige el disco en la lista de discos.", titulo)
					return
				if not self.seguro_de_borrar(d, f"poner la copia {Path(self.ruta).name}"):
					return
				datos["disco"] = d.firma
		if not destino:
			return
		if que in ("exportar", "partir", "juntar", "iso") and Path(destino).resolve() == Path(self.ruta or ".").resolve():
			mostrar_error(self.ventana, "El archivo nuevo no puede ser el mismo que el original.", titulo)
			return
		datos["destino"] = "" if destino == "-" else destino
		if self.ventana.hacer("imagen", titulo, datos, elevar=elevar) and que == "borrar":
			self.leer(self.ruta)


class ConAcciones(ConArchivos):
	"""Una lista de acciones con su explicación. Cada una la hace el método que se llama como ella."""
	ACCIONES: tuple[tuple[str, str, str], ...] = ()

	def construir(self) -> None:
		self.lista_acciones()
		_, self.explicacion = crear_campo(self, "E&xplicación:", wx.TextCtrl, style=SOLO_LEER, sizer=self.orden, ayuda="Qué hace la acción elegida.")
		self.boton("Ha&cer...", "Hace la acción elegida.", self._hacer)
		self._explicar()

	def _hacer(self) -> None:
		getattr(self, "_" + self.ACCIONES[self.acciones.elegida()][0])()


class Aplicar(ConArchivos):
	titulo = "Resumen y aplicar a este Windows"
	ayuda = "Repasa todo lo que has marcado en las secciones de arriba y lo hace en el Windows que estás usando. También deshace los cambios, y vuelve a quitar lo que hayan devuelto las actualizaciones."

	def construir(self) -> None:
		texto, self.resumen = crear_campo(self, "&Resumen:", wx.TextCtrl, style=SOLO_LEER | wx.TE_RICH2, ayuda="Todo lo que se va a cambiar en este Windows y, al final, los avisos.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.resumen, 1, wx.EXPAND | wx.ALL, 6)
		self.boton("Aplicar a es&te Windows...", "Hace en el Windows que estás usando todo lo marcado. Antes te lo enseña, pregunta y crea un punto de restauración.", self._aplicar)
		self.boton("&Deshacer cambios...", "Devuelve los ajustes, los servicios y las tareas a como estaban antes de aplicarlos. Las aplicaciones quitadas hay que volver a instalarlas.", self._deshacer)
		self.boton("&Volver a quitar lo que ha devuelto Windows...", "Las actualizaciones grandes suelen poner otra vez aplicaciones y ajustes. Compara este Windows con lo que le aplicaste y te enseña lo que ha cambiado, para quitarlo de nuevo. "
				   "Los componentes no se pueden comparar.", self._devueltos)

	def cargar(self) -> None:
		self.resumen.SetValue(self.receta.resumen(vivo=True) if self._hay_que_hacer() else "Todavía no has marcado nada. Hazlo en las secciones de arriba, o elige un perfil en el menú Perfiles.")

	def _hay_que_hacer(self) -> bool:
		"""Puede haber algo marcado que solo sirva para una ISO: entonces aquí no hay nada que hacer."""
		return self.receta.cambia_windows and "\n- " in self.receta.resumen(vivo=True)

	def _aplicar(self) -> None:
		r = self.receta
		if not self._hay_que_hacer():
			mostrar_mensaje(self.ventana, "No has marcado nada que cambiar. Hazlo en las secciones de aplicaciones, servicios, ajustes o programas, o elige un perfil.", self.titulo)
			return
		texto = "Se harán estos cambios EN ESTE WINDOWS, el que estás usando.\n\n" + r.resumen(vivo=True) + "\nAntes se crea un punto de restauración. ¿Empezar?"
		if confirmar(self.ventana, texto, "Aplicar a este Windows", peligroso=True) == wx.ID_YES:
			self.ventana.hacer("vivo", "Aplicar a este Windows", {"sid": vivo.mi_sid(), "restauracion": True}, elevar=True)

	def _deshacer(self) -> None:
		hay = vivo.diarios()[:9]
		if not hay:
			mostrar_mensaje(self.ventana, "No hay cambios que deshacer.", self.titulo)
			return
		n = elegir_opcion(self.ventana, "¿Qué cambios quieres deshacer?", "Deshacer", [f"{d['fecha']}, receta {d['nombre']}, {len(d['registro'])} valores".replace("&", "&&") for _r, d in hay])
		if n is not None:
			self.ventana.hacer("deshacer", "Deshacer cambios", {"diario": str(hay[n][0])}, elevar=True)

	def _devueltos(self) -> None:
		if (hecho := devueltos.aplicada()) is None:
			mostrar_mensaje(self.ventana, "Todavía no has aplicado ninguna receta a este Windows, así que no hay nada que comparar.", self.titulo)
			return
		self.ventana.decir("Comparando")

		def al_terminar(hay) -> None:
			devueltos.visto()
			if hay:
				self.ventana.ensenar_devueltos(hay)
			else:
				mostrar_mensaje(self.ventana, "Windows no ha devuelto nada. Todo sigue como lo dejaste.", self.titulo)
		self.ventana.ejecutar_en_segundo_plano("comparar este Windows", lambda _d: devueltos.comparar(*hecho), al_terminar)


class EsteWindows(ConAcciones):
	titulo = "Estado, licencia y actualizaciones"
	ayuda = "Dice cómo está el Windows que estás usando y si tiene licencia, pausa sus actualizaciones, lo pasa a una versión más nueva sin perder nada y guarda sus controladores."
	ACCIONES = (
		("informe", "Ver cómo está este equipo", "Dice si hay algo que mirar, como un disco que falla, poco sitio, pantallazos azules o un dispositivo sin controlador, y los datos del equipo. No cambia nada ni envía nada."),
		("sitio", "Actualizar este Windows con una ISO, sin perder nada", "Pasa a una versión más nueva, o repara la que tienes, conservando programas, archivos y ajustes. Hace falta la ISO original de Microsoft, del mismo idioma y edición. Primero comprueba que se puede."),
		("licencia", "Ver y activar la licencia de Windows", "Dice si este Windows está activado, con qué clave y cuál trae la placa del equipo. También cambia la clave por otra tuya, o lo activa con la licencia que ya tiene el equipo."),
		("certificados", "Mirar los certificados de arranque de 2023", "Dice si este equipo está listo para los certificados nuevos del arranque seguro y qué hacer si no lo está. No cambia nada."),
		("pausar", "Pausar o reanudar las actualizaciones", "Deja de actualizar Windows una, dos o cinco semanas, que es el máximo que permite Microsoft. Después sigue solo. También sirve para reanudarlas antes."),
		("controladores", "Guardar los controladores de este equipo", "Los copia en una carpeta, para añadirlos a una ISO o a un Windows PE, o para después de formatear."),
	)

	def _controladores(self) -> None:
		hay = controladores.listar()
		if not hay:
			mostrar_mensaje(self.ventana, "Este equipo no tiene controladores añadidos.", self.titulo)
			return
		peso = discos.tamano(sum(c.bytes for c in hay))
		n = elegir_opcion(self.ventana, f"Hay {len(hay)} controladores, {peso} en total. ¿Cuáles guardo?", "Controladores", ("&Todos", "Solo &red, sonido y discos"))
		if n is not None and (destino := self.abrir_carpeta("Carpeta donde guardarlos")):
			elegidos = [c.carpeta for c in hay if n == 0 or c.clase in ("Red", "Sonido", "Discos", "Bluetooth", "USB")]
			self.ventana.hacer("controladores", "Guardar controladores", {"elegidos": elegidos, "destino": destino}, elevar=False)

	def _licencia(self) -> None:
		self.ventana.decir("Mirando la licencia")

		def al_terminar(x: activacion.Licencia) -> None:
			opciones = ["&Ver los datos", "Cambiar la &clave..."] + ([] if x.estado == 1 else ["&Activar ahora por Internet"])
			n = elegir_opcion(self.ventana, activacion.ESTADOS.get(x.estado, "Estado desconocido") + ". ¿Qué quieres hacer?", "Licencia de Windows", opciones)
			clave = ""
			if n == 0:
				mostrar_texto(self.ventana, "Licencia de Windows", "&Datos de la licencia:", activacion.explicar(x), copiable=True)
			if n == 1:
				escrita = pedir_texto(self.ventana, "&Clave de producto:", "Licencia de Windows", ayuda="Las 25 letras y números de tu licencia. Los guiones se ponen solos. Hace falta Internet para activarla.")
				if escrita and not (clave := activacion.normalizar(escrita)):
					mostrar_error(self.ventana, "Esa clave no vale. Tiene 25 letras y números, en cinco grupos de cinco.", "Licencia de Windows")
				if clave and confirmar(self.ventana, f"Se cambiará la clave de este Windows por la que termina en {clave[-5:]} y se activará por Internet. ¿Seguir?", "Licencia de Windows") != wx.ID_YES:
					clave = ""
			if clave or n == 2:
				self.ventana.hacer("licencia", "Licencia de Windows", {"clave": clave}, elevar=True)
		self.ventana.ejecutar_en_segundo_plano("mirar la licencia", lambda _d: activacion.leer(), al_terminar)

	def _certificados(self) -> None:
		mostrar_texto(self.ventana, "Certificados de arranque de 2023", "&Cómo está este equipo:", certificados.explicar(certificados.leer()), copiable=True)

	def _informe(self) -> None:
		self.ventana.decir("Mirando el equipo")
		self.ventana.ejecutar_en_segundo_plano("mirar cómo está el equipo", lambda _d: equipo.informe(),
											   lambda texto: mostrar_texto(self.ventana, "Cómo está este equipo", "&Informe:", texto, copiable=True))

	def _pausar(self) -> None:
		hasta = equipo.en_claro(mantenimiento.pausadas_hasta())
		texto = f"Las actualizaciones están pausadas hasta el {hasta}." if hasta else "Windows se está actualizando con normalidad."
		n = elegir_opcion(self.ventana, texto + " Mientras estén pausadas tampoco llegan los arreglos de seguridad. ¿Qué quieres hacer?", "Pausar actualizaciones",
						  ["Pausar &una semana", "Pausar &dos semanas", "Pausar &cinco semanas"] + (["&Reanudarlas ahora"] if hasta else []))
		if n is not None:
			self.ventana.hacer("pausar", "Pausar actualizaciones", {"dias": (7, 14, 35, 0)[n]}, elevar=True)

	def _sitio(self) -> None:
		if not (ruta := self.abrir_archivo("ISO original de Windows 11", ISOS)):
			return
		texto = (f"Se usará {Path(ruta).name} para actualizar ESTE WINDOWS, el que estás usando.\n\nSe conservan tus programas, tus archivos y tus ajustes. Aun así, haz antes una copia de lo importante.\n\n"
				 "Primero se comprueba que se puede, y eso no cambia nada. Si sale bien, se abre el instalador de Windows y sigue él solo: tarda alrededor de una hora y reinicia el equipo varias veces. "
				 "Después podrás volver a tu Windows de antes durante diez días, desde Configuración, Sistema, Recuperación.\n\n¿Empezar?")
		if confirmar(self.ventana, texto, "Actualizar este Windows", peligroso=True) == wx.ID_YES:
			self.ventana.hacer("sitio", "Actualizar este Windows", {"origen": ruta}, elevar=True)


class MenuArranque(ConAcciones):
	titulo = "Menú de arranque de este equipo"
	ayuda = "Deja un Windows PE dentro de este equipo, para poder repararlo sin ningún USB si un día Windows no arranca. También quita del menú lo que haya puesto WinAlquimia."
	ACCIONES = (
		("arranque", "Poner un Windows PE en el menú de arranque", "Al encender podrás entrar en él sin ningún USB, por si un día Windows no arranca. Tu Windows sigue arrancando solo."),
		("quitar", "Quitar del menú de arranque lo que puso WinAlquimia", "Solo quita lo suyo. Lo demás no se toca."),
	)

	def _arranque(self) -> None:
		if (ruta := self.abrir_archivo("ISO del Windows PE", ISOS)) and (nombre := pedir_texto(self.ventana, "&Nombre en el menú de arranque:", "Menú de arranque", "Rescate")):
			if confirmar(self.ventana, f"Se copiará el Windows PE a este disco, alrededor de 1 GB, y se añadirá «{nombre}» al menú de arranque. Si tienes BitLocker activado, guarda antes tu clave de recuperación: Windows puede pedirla. ¿Seguir?", "Menú de arranque", peligroso=True) == wx.ID_YES:
				self.ventana.hacer("arranque_poner", "Menú de arranque", {"origen": ruta, "nombre": nombre.strip()}, elevar=True)

	def _quitar(self) -> None:
		if not (hay := [e["nombre"] for e in tareas.entradas() if e["nombre"]]):
			mostrar_mensaje(self.ventana, "WinAlquimia no ha puesto nada en el menú de arranque.", self.titulo)
		elif confirmar(self.ventana, "Se quitará del menú de arranque: " + ", ".join(hay) + ". ¿Seguir?", self.titulo) == wx.ID_YES:
			self.ventana.hacer("arranque_quitar", "Menú de arranque", {}, elevar=True)
