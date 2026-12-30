"""Las secciones para cuidar un Windows ya instalado: repararlo y limpiarlo, sus programas, lo que arranca con él y la copia antes de formatear."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import wx

from app.services import copia, discos, equipo, inicio, mantenimiento, programas, rescate, vivo
from app.services.receta import sin_admin
from app.ui.areas import PARTIDA
from app.ui.accesibilidad import confirmar, crear_campo, elegir_opcion, mostrar_error, mostrar_mensaje, pedir_texto
from app.ui.dialogo_texto import mostrar_texto
from app.ui.herramientas import ISOS, ConArchivos
from app.ui.listas import Lista, crear_lista
from app.ui.secciones import SOLO_LEER

log = logging.getLogger(__name__)
CONTANDO = "Contando"


class ConCasillas(ConArchivos):
	"""Una lista de casillas con su explicación debajo. Las marcas se guardan por identificador: al volver a pintar no se pierden."""

	def _lista(self, etiqueta: str, clave: str, ayuda: str, proporcion: int = 3) -> Lista:
		self.marcas: set[str] = set()
		self.ids: list[str] = []
		self.lista = crear_lista(self, etiqueta, clave, ayuda, casillas=True, sizer=self.orden, proporcion=proporcion)
		self.lista.al_marcar, self.lista.al_enfocar = self._marcar, self._explicar
		texto, self.explicacion = crear_campo(self, "E&xplicación:", wx.TextCtrl, style=SOLO_LEER, ayuda="Qué hace el elemento enfocado en la lista y qué conviene saber antes.")
		self.orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		self.orden.Add(self.explicacion, 1, wx.EXPAND | wx.ALL, 6)
		return self.lista

	def _marcar(self, n: int, si: bool) -> None:
		if 0 <= n < len(self.ids):
			(self.marcas.add if si else self.marcas.discard)(self.ids[n])

	def _explicar(self, n: int = 0) -> None:
		self.explicacion.SetValue(self.explica(self.ids[n]) if 0 <= n < len(self.ids) else "")

	def explica(self, id_: str) -> str:
		raise NotImplementedError

	def _pintar(self, ids: list[str], filas: list[tuple[str, ...]]) -> None:
		n = self.lista.elegida()
		actual = self.ids[n] if 0 <= n < len(self.ids) else ""
		self.ids = ids
		n = ids.index(actual) if actual in ids else 0
		self.lista.poner(filas, n, {i for i, x in enumerate(ids) if x in self.marcas})
		self._explicar(n)

	def _poner_marcas(self, ids: set[str], decir: str) -> None:
		self.marcas = ids
		self.lista.poner_marcas(range(len(self.ids)), False)
		self.lista.poner_marcas([n for n, x in enumerate(self.ids) if x in ids], True)
		self.lista.SetFocus()
		self.ventana.decir(decir)

	def _hay_algo(self, que: str) -> bool:
		if not self.marcas:
			mostrar_mensaje(self.ventana, f"No has marcado {que}. Se marca con Espacio en la lista.", self.titulo)
		return bool(self.marcas)


class Reparar(ConCasillas):
	titulo = "Reparar y limpiar este Windows"
	ayuda = "Arregla lo que más se estropea en Windows, como las actualizaciones, la red, el sonido o los archivos dañados, y quita lo que solo ocupa sitio."

	def construir(self) -> None:
		self._lista("Repara&ciones y limpiezas:", "mantenimiento", "Espacio marca lo que quieras hacer. En lo que limpia pone cuánto ocupa. F5 vuelve a contarlo.")
		self.lista.teclas[wx.WXK_F5] = self._contar_otra_vez
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("Marcar lo &recomendado", "Marca lo que sirve en cualquier equipo y no hace perder nada.", self._recomendado, fila)
		self.boton("&Desmarcar todo", "Quita todas las marcas.", lambda: self._poner_marcas(set(), "Todo desmarcado"), fila)
		self.boton("Hacer lo &marcado...", "Hace todo lo marcado, una cosa detrás de otra. Antes te lo enseña y pregunta.", self._hacer, fila)
		self.pesos: dict[str, tuple[int, bool]] = {}
		self.contando = self.contado = False

	def explica(self, id_: str) -> str:
		return mantenimiento.buscar(id_).explicacion

	def _ocupa(self, t: mantenimiento.Tarea) -> str:
		if t.tipo != "Limpiar" or t.id == "almacen":
			return ""
		if t.id not in self.pesos:
			return CONTANDO if self.contando else ""
		b, entero = self.pesos[t.id]
		return ("Nada" if entero else "No se sabe") if b < 1_000_000 else ("" if entero else "Al menos ") + (f"{b // 1_000_000} MB" if b < 10 ** 9 else discos.tamano(b))

	def _temporal(self) -> str:
		return os.environ.get("TEMP", "")

	def cargar(self) -> None:
		if not self.contado and not self.contando:
			self._contar()
		self._pintar([t.id for t in mantenimiento.TAREAS], [(t.nombre, t.tipo, self._ocupa(t), t.que) for t in mantenimiento.TAREAS])

	def _contar(self) -> None:
		self.contando, temporal = True, self._temporal()

		def al_terminar(r) -> None:
			self.pesos, self.contando, self.contado = r, False, True
			for n, t in enumerate(mantenimiento.TAREAS):
				self.lista.cambiar(n, 2, self._ocupa(t))
		self.ventana.ejecutar_en_segundo_plano("contar lo que ocupa cada cosa", lambda d: mantenimiento.tamanos(temporal, vivo.mi_sid(), d.is_set), al_terminar)

	def _contar_otra_vez(self) -> None:
		if not self.contando:
			self.pesos = {}
			self._contar()
			self.cargar()
		self.ventana.decir("Contando otra vez")

	def _recomendado(self) -> None:
		ids = {t.id for t in mantenimiento.TAREAS if t.de_siempre}
		self._poner_marcas(ids, f"{len(ids)} marcados")

	def _hacer(self) -> None:
		if not self._hay_algo("nada que hacer"):
			return
		elegidas = [t for t in mantenimiento.TAREAS if t.id in self.marcas]
		partes = [f"- {t.nombre}" + (f". Cuidado: {t.ojo}" if t.ojo else "") for t in elegidas]
		texto = "Se hará esto en el Windows que estás usando:\n\n" + "\n".join(partes) + "\n\nLo que se limpia se borra del todo. Guarda lo que tengas abierto. ¿Empezar?"
		if confirmar(self.ventana, texto, self.titulo, peligroso=any(t.ojo for t in elegidas)) == wx.ID_YES:
			self.ventana.hacer("reparar", "Reparar y limpiar", {"elegidas": [t.id for t in elegidas], "sid": vivo.mi_sid(), "temporal": self._temporal()}, elevar=True)
			self.contado, self.pesos = False, {}
			self.cargar()


class Rescate(ConCasillas):
	titulo = "Reparar un Windows que no arranca"
	ayuda = "Para un equipo que ya no entra en Windows. Se arranca con un USB de Windows PE, que se crea en las secciones de debajo, o se conecta su disco a este equipo. Desde aquí se repara. No borra tus archivos."

	def construir(self) -> None:
		self.windows = crear_lista(self, "&Windows encontrados:", "instalados", "Los Windows que hay en los demás discos. El que estás usando no sale. F5 vuelve a buscar. Intro abre uno bloqueado con BitLocker.", sizer=self.orden)
		self.windows.teclas[wx.WXK_F5] = self._otra
		self.windows.al_entrar = self._abrir
		self._lista("Repara&ciones:", "rescate", "Espacio marca lo que quieras hacer. Se hacen en el orden de la lista. Si no sabes cuál, empieza por las recomendadas.", 2)
		_, self.iso = crear_campo(self, "&ISO de esa versión de Windows, si la tienes:", wx.TextCtrl, style=wx.TE_READONLY, sizer=self.orden, ayuda="Solo la usa «Reparar el almacén de componentes», para sacar de ahí los archivos buenos.")
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("&Elegir ISO...", "Busca la ISO original de esa versión de Windows.", self._elegir, fila)
		self.boton("Desbloquear con la cla&ve...", "Abre un disco cifrado con BitLocker con su clave de recuperación de 48 cifras.", self._abrir, fila)
		self.boton("Marcar lo &recomendado", "Marca lo que sirve casi siempre: el disco, los archivos y el arranque.", self._recomendado, fila)
		self.boton("Hacer lo &marcado...", "Repara el Windows elegido. Antes te lo enseña y pregunta.", self._hacer, fila)
		self.hay: list[rescate.Instalado] = []

	def explica(self, id_: str) -> str:
		return next(t for t in rescate.TAREAS if t.id == id_).explicacion

	def cargar(self) -> None:
		n = self.windows.elegida()
		antes = self.hay[n].letra if 0 <= n < len(self.hay) else ""
		self.hay = rescate.instalados()
		filas = [(w.nombre, w.letra, "Bloqueado" if w.bloqueada else "Se puede reparar", str(w.disco)) for w in self.hay]
		self.windows.poner(filas or [("No hay ningún otro Windows. Conecta el disco y pulsa F5",)], next((i for i, w in enumerate(self.hay) if w.letra == antes), 0))
		self._pintar([t.id for t in rescate.TAREAS], [(t.nombre, t.tipo, t.que) for t in rescate.TAREAS])

	def _otra(self) -> None:
		self.cargar()
		self.ventana.decir(f"{len(self.hay)} encontrados" if len(self.hay) != 1 else "Uno encontrado")

	def _elegir(self) -> None:
		if ruta := self.abrir_archivo("ISO original de Windows", ISOS):
			self.iso.SetValue(ruta)
			self.iso.SetFocus()

	def _recomendado(self) -> None:
		ids = {t.id for t in rescate.TAREAS if t.de_siempre}
		self._poner_marcas(ids, f"{len(ids)} marcados")

	def _windows(self) -> rescate.Instalado | None:
		n = self.windows.elegida()
		if 0 <= n < len(self.hay):
			return self.hay[n]
		mostrar_error(self.ventana, "No hay ningún Windows elegido. Conecta el disco y pulsa F5 en la lista.", self.titulo)
		return None

	def _abrir(self) -> None:
		if (w := self._windows()) is None:
			return
		if not w.bloqueada:
			mostrar_mensaje(self.ventana, "Ese disco no está bloqueado. Marca las reparaciones y pulsa Hacer lo marcado.", self.titulo)
			return
		escrita = pedir_texto(self.ventana, "&Clave de recuperación:", "Desbloquear", ayuda="Las 48 cifras de la clave de recuperación de BitLocker. Está en account.microsoft.com/devices/recoverykey. Los guiones se ponen solos. No se guarda.")
		if not escrita:
			return
		if not (clave := rescate.normalizar(escrita)):
			mostrar_error(self.ventana, "Esa clave no vale. Son 48 cifras, en ocho grupos de seis, y alguna está mal o falta.", "Desbloquear")
			return
		self.ventana.hacer("desbloquear", "Desbloquear", {"letra": w.letra, "clave": clave}, elevar=True)
		self.cargar()

	def _hacer(self) -> None:
		if (w := self._windows()) is None or not self._hay_algo("ninguna reparación"):
			return
		if w.bloqueada:
			mostrar_error(self.ventana, "Ese disco está cifrado con BitLocker. Desbloquéalo antes con su clave de recuperación.", self.titulo)
			return
		elegidas = [t for t in rescate.TAREAS if t.id in self.marcas]
		texto = f"Se reparará {w.nombre}, en la unidad {w.letra}, disco {w.disco}:\n\n" + "\n".join(f"- {t.nombre}" + (f". Cuidado: {t.ojo}" if t.ojo else "") for t in elegidas) + "\n\nTus archivos no se borran. ¿Empezar?"
		if confirmar(self.ventana, texto, self.titulo, peligroso=True) == wx.ID_YES:
			self.ventana.hacer("rescate", "Reparar un Windows", {"elegidas": [t.id for t in elegidas], "letra": w.letra, "marca": rescate.marca(w.letra), "iso": self.iso.GetValue()}, elevar=True)
			self.cargar()


class ProgramasDelEquipo(ConCasillas):
	titulo = "Programas de este equipo"
	ayuda = "Los programas que tienes instalados. Pon al día de una vez los que tengan versión nueva, o quita los que no quieras. Se hace con winget."
	NVDA = "NVAccess.NVDA"

	def construir(self) -> None:
		_, self.buscador = crear_campo(self, "&Buscar:", wx.TextCtrl, sizer=self.orden, ayuda="Escribe parte del nombre y la lista se queda con lo que coincide.")
		self.buscador.Bind(wx.EVT_TEXT, lambda _e: self._mostrar())
		_, self.cuales = crear_campo(self, "&Enseñar:", wx.Choice, choices=["Todos", "Los que tienen versión nueva", "Los marcados"], sizer=self.orden, ayuda="Qué programas salen en la lista.")
		self.cuales.SetSelection(0)
		self.cuales.Bind(wx.EVT_CHOICE, lambda _e: self._mostrar())
		self._lista("Pro&gramas:", "programas_equipo", "Espacio marca. F5 vuelve a mirar. Las aplicaciones que trae Windows no salen aquí: están en «Cambiar este Windows sin reinstalar», Quitar aplicaciones.")
		self.lista.teclas[wx.WXK_F5] = self._mirar
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("&Marcar los que tienen versión nueva", "Marca todos los que se pueden actualizar.", self._marcar_nuevos, fila)
		self.boton("Ac&tualizar lo marcado...", "Baja e instala la versión nueva de los marcados. Hace falta Internet.", lambda: self._hacer("actualizar"), fila)
		self.boton("&Desinstalar lo marcado...", "Quita del equipo los programas marcados. Antes pregunta.", lambda: self._hacer("quitar"), fila)
		self.hay: dict[str, programas.Programa] = {}
		self.mirando, self.aviso = False, ""

	def explica(self, id_: str) -> str:
		p = self.hay[id_]
		partes = [p.nombre, f"Versión: {p.version or 'no se sabe'}", f"Versión nueva: {p.nueva}" if p.nueva else "No hay una versión más nueva" if p.origen else "winget no lo conoce, así que no sabe si hay una versión más nueva. Se puede desinstalar"]
		return "\n".join([*partes, f"Identificador: {p.id}"] + ([self.POR_QUE_NO] if id_ == self.NVDA else []))

	POR_QUE_NO = "NVDA no se actualiza desde aquí, porque se cerraría a mitad. Hazlo desde su menú Ayuda, Buscar actualización."

	def cargar(self) -> None:
		if not self.hay and not self.aviso:
			self._mirar()
		else:
			self._mostrar()

	def _mirar(self) -> None:
		if self.mirando:
			return
		self.mirando, self.aviso = True, "Mirando los programas"
		self._mostrar()
		self.ventana.decir(self.aviso)

		def trabajo(_d):
			try:
				return programas.en_este_equipo()
			except programas.SinWinget as e:
				return str(e)

		def al_terminar(r) -> None:
			self.mirando = False
			self.hay, self.aviso = ({}, r) if isinstance(r, str) else ({p.id: p for p in r}, "")
			self.marcas &= set(self.hay)
			self._mostrar()
			if self.ventana.actual is self:
				nuevos = sum(p.se_actualiza for p in self.hay.values())
				self.ventana.decir(self.aviso or f"{len(self.hay)} programas, {nuevos or 'ninguno'} con versión nueva")
		self.ventana.ejecutar_en_segundo_plano("mirar los programas de este equipo", trabajo, al_terminar)

	def _mostrar(self) -> None:
		from app.services.catalogo import sin_acentos
		busca, cual = sin_acentos(self.buscador.GetValue()).split(), self.cuales.GetSelection()
		ver = [p for p in self.hay.values() if (cual != 1 or p.se_actualiza) and (cual != 2 or p.id in self.marcas) and all(x in sin_acentos(p.nombre + " " + p.id) for x in busca)]
		if ver:
			self._pintar([p.id for p in ver], [(p.nombre, p.nueva, p.version, {"winget": "winget", "msstore": "Tienda"}.get(p.origen, "Otro"), p.id) for p in ver])
		else:
			self._pintar([], [(self.aviso or "No hay ninguno",)])

	def _marcar_nuevos(self) -> None:
		ids = {p.id for p in self.hay.values() if p.se_actualiza and p.id != self.NVDA}
		self._poner_marcas(ids, f"{len(ids)} marcados" if ids else "Todo está al día")

	def _hacer(self, que: str) -> None:
		quitar = que == "quitar"
		if not self._hay_algo("ningún programa"):
			return
		van = [self.hay[x] for x in self.hay if x in self.marcas and (quitar or (self.hay[x].se_actualiza and x != self.NVDA))]
		notas = [] if quitar or self.NVDA not in self.marcas else [self.POR_QUE_NO]
		if not van:
			mostrar_mensaje(self.ventana, "\n\n".join(["De lo que has marcado no hay nada que actualizar.", *notas]), self.titulo)
			return
		if quitar and self.NVDA in self.marcas:
			notas.append("CUIDADO: vas a quitar NVDA. Si es el lector que usas, te quedarás sin voz.")
		if quitar:
			notas.append("Algún programa puede abrir su propio desinstalador. Tus documentos no se borran.")
		else:
			notas.append("Cierra antes los programas que se van a actualizar.")
		texto = f"{'Se quitarán de este equipo' if quitar else 'Se pondrán al día'} {len(van)}:\n\n" + "\n".join(f"- {p.nombre}" + ("" if quitar else f", de la {p.version} a la {p.nueva}") for p in van) + "\n\n" + "\n".join(notas) + "\n\n¿Seguir?"
		if confirmar(self.ventana, texto, self.titulo, peligroso=quitar) != wx.ID_YES:
			return
		# Unos pocos se niegan a instalarse como administrador: van aparte
		for elevar, grupo in ((True, [p for p in van if not sin_admin(p.id)]), (False, [p for p in van if sin_admin(p.id)])):
			if grupo:
				self.ventana.hacer("programas", "Desinstalar programas" if quitar else "Actualizar programas", {"que": que, "programas": [[p.id, p.nombre] for p in grupo]}, elevar=elevar)
		self.marcas = set()
		self._mirar()


class AlArrancar(ConCasillas):
	titulo = "Lo que arranca con Windows"
	ayuda = "Los programas que se abren solos al entrar en tu cuenta. Desmarca los que no necesites y Windows tardará menos en estar listo. No se borra nada y se puede volver atrás."

	def construir(self) -> None:
		self._lista("Arrancan c&on Windows:", "inicio", "Lo marcado arranca con Windows. Espacio lo cambia, y no se hace hasta que pulses Guardar los cambios. F5 vuelve a mirar.")
		self.lista.teclas[wx.WXK_F5] = self._otra
		self.boton("&Guardar los cambios...", "Aplica lo que has marcado y desmarcado. Para volver atrás, cámbialo otra vez aquí.", self._hacer)
		self.hay: list[inicio.Entrada] = []

	def explica(self, id_: str) -> str:
		e = self.hay[int(id_)]
		ojo = "\n\nCuidado: parece tu lector de pantalla. Si lo apagas, no hablará al entrar en Windows." if "nvda" in (e.nombre + e.orden).lower() or "jfw" in e.orden.lower() else ""
		return f"{e.nombre}\nAhora {'arranca' if e.activa else 'no arranca'} con Windows. Es para: {e.de.lower()}\nAbre: {e.orden}{ojo}"

	def cargar(self) -> None:
		self.hay = inicio.listar()
		self.marcas = {str(n) for n, e in enumerate(self.hay) if e.activa}
		self._pintar([str(n) for n in range(len(self.hay))], [(e.nombre, "Arranca" if e.activa else "Apagado", e.de, e.orden) for e in self.hay])

	def _otra(self) -> None:
		self.cargar()
		self.ventana.decir(f"{len(self.hay)} programas, arrancan {len(self.marcas)}")

	def _hacer(self) -> None:
		cambian = [(e, str(n) in self.marcas) for n, e in enumerate(self.hay) if (str(n) in self.marcas) != e.activa]
		if not cambian:
			mostrar_mensaje(self.ventana, "No has cambiado nada.", self.titulo)
			return
		trozos = [f"{texto}:\n" + "\n".join(f"- {e.nombre}" for e, si in cambian if si is cual) for cual, texto in ((False, "Dejarán de arrancar con Windows"), (True, "Arrancarán con Windows")) if any(si is cual for _e, si in cambian)]
		if confirmar(self.ventana, "\n\n".join([*trozos, "¿Seguir?"]), self.titulo) == wx.ID_YES:
			admin = any(e.admin for e, _si in cambian)
			datos = [{"nombre": e.nombre, "colmena": e.colmena, "clave": e.clave, "valor": e.valor, "tienda": e.tienda, "activar": si} for e, si in cambian]
			self.ventana.hacer("inicio", self.titulo, {"cambios": datos, "sid": vivo.mi_sid() if admin else ""}, elevar=admin)
			self.cargar()


class AntesDeFormatear(ConCasillas):
	titulo = "Copia antes de formatear"
	ayuda = "Guarda en otro disco tus carpetas, NVDA, los marcadores, las redes wifi y los controladores, y los devuelve después en el Windows nuevo. También hace una receta con lo que tiene este equipo."

	def construir(self) -> None:
		self._lista("&Lo que se guarda:", "copia", "Espacio marca o desmarca. Pone cuánto ocupa cada cosa. F5 vuelve a contarlo.")
		self.lista.teclas[wx.WXK_F5] = self._contar
		fila = wx.BoxSizer(wx.HORIZONTAL)
		self.orden.Add(fila)
		self.boton("&Guardar la copia...", "Pregunta dónde y copia todo lo marcado. Si eliges una copia ya hecha, solo añade lo que ha cambiado.", self._guardar, fila)
		self.boton("De&volver una copia...", "Pone en este Windows lo que guardaste. No borra nada: si un archivo de aquí es más nuevo, se queda.", self._devolver, fila)
		self.boton("Hacer una &receta con este equipo...", "Prepara una receta con los programas y los ajustes que tienes ahora, para que el Windows nuevo quede igual.", self._receta, fila)
		self.partes: dict[str, int] = {}
		self.contando = False
		self.marcas = {c[0] for c in copia.CARPETAS} | set(copia.OTRAS) - {"wifi"}

	def explica(self, id_: str) -> str:
		return copia.explicacion(id_)

	def _pintar_partes(self) -> None:
		def ocupa(b: int) -> str:
			return "" if not b else f"{max(1, b // 1_000_000)} MB" if b < 10 ** 9 else discos.tamano(b)
		if self.partes:
			self._pintar(list(self.partes), [(copia.nombre_de(x), ocupa(b), copia.explicacion(x)) for x, b in self.partes.items()])
		else:
			self._pintar([], [("Contando lo que ocupa cada cosa" if self.contando else "No hay nada que guardar",)])

	def cargar(self) -> None:
		if self.partes:
			self._pintar_partes()
		else:
			self._contar()

	def _contar(self) -> None:
		if self.contando:
			return
		self.contando = True
		self._pintar_partes()

		def al_terminar(r) -> None:
			self.contando, self.partes = False, dict(r)
			self._pintar_partes()
			if self.ventana.actual is self:
				self.ventana.decir(f"{discos.tamano(sum(self.partes.values()))} en total")
		self.ventana.ejecutar_en_segundo_plano("contar lo que se puede guardar", lambda d: copia.partes(d.is_set), al_terminar)

	def _guardar(self) -> None:
		elegidas = [x for x in self.partes if x in self.marcas]
		if not elegidas:
			mostrar_mensaje(self.ventana, "Espera a que termine de contar." if self.contando else "No has marcado nada que guardar. Se marca con Espacio en la lista.", self.titulo)
			return
		if not (carpeta := self.abrir_carpeta("Dónde guardar la copia, mejor en un disco externo")):
			return
		rutas = copia.rutas()
		dentro = next((copia.nombre_de(x) for x in elegidas if x in rutas and Path(carpeta).resolve().is_relative_to(Path(rutas[x]).resolve())), "")
		if dentro:
			mostrar_error(self.ventana, f"Esa carpeta está dentro de {dentro}, que es una de las que se copian. Elige otro disco.", self.titulo)
			return
		if copia.CON_PERMISOS & set(elegidas) and copia.es_de_red(carpeta):
			mostrar_error(self.ventana, "Las redes wifi no se pueden guardar en una carpeta de red. Desmárcalas, o elige un disco o un USB.", self.titulo)
			return
		ya = copia.leer(Path(carpeta))
		destino = Path(carpeta) if ya else Path(carpeta) / f"Copia de {os.environ.get('COMPUTERNAME', 'mi equipo')} {time.strftime('%Y-%m-%d')}"
		notas = []
		if Path(carpeta).drive.lower() == os.environ.get("SystemDrive", "C:").lower():
			notas.append("CUIDADO: esa carpeta está en el disco de Windows. Si formateas, la copia se borrará. Usa otro disco, o llévatela antes.")
		if "wifi" in elegidas:
			notas.append("Las contraseñas de las redes wifi quedarán a la vista dentro de la copia.")
		texto = (f"Se pondrá al día la copia del {ya[0]}" if ya else "Se guardará una copia") + f" en {destino}:\n\n" + "\n".join(f"- {copia.nombre_de(x)}" for x in elegidas) + f"\n\nOcupa {discos.tamano(sum(self.partes[x] for x in elegidas))}. " + " ".join(notas) + "\n\n¿Empezar?"
		if confirmar(self.ventana, texto, self.titulo, peligroso=bool(notas)) == wx.ID_YES:
			datos = {"destino": str(destino), "elegidas": elegidas, "rutas": rutas, "marcadores": copia.marcadores() if "marcadores" in elegidas else {}}
			self.ventana.hacer("copia", "Guardar una copia", datos, elevar=bool(copia.CON_PERMISOS & set(elegidas)))

	def _devolver(self) -> None:
		if not (carpeta := self.abrir_carpeta("Carpeta de la copia")):
			return
		if not (hay := copia.leer(Path(carpeta))) or not hay[1]:
			mostrar_error(self.ventana, "En esa carpeta no hay una copia hecha con WinAlquimia. Elige la que empieza por «Copia de».", self.titulo)
			return
		n = elegir_opcion(self.ventana, f"Copia del {hay[0]}. No se borra nada, y si aquí hay un archivo más nuevo se queda. ¿Qué devuelvo?", "Devolver una copia", ["&Todo", *(copia.nombre_de(x) for x in hay[1])])
		if n is None:
			return
		elegidas = hay[1] if n == 0 else [hay[1][n - 1]]
		admin = bool(copia.CON_PERMISOS_AL_DEVOLVER & set(elegidas))
		if admin and copia.es_de_red(carpeta):
			mostrar_error(self.ventana, "Las redes wifi y los controladores no se pueden devolver desde una carpeta de red. Copia antes la carpeta a este equipo.", self.titulo)
			return
		self.ventana.hacer("copia_devolver", "Devolver una copia", {"origen": carpeta, "elegidas": elegidas, "rutas": copia.rutas()}, elevar=admin)

	def _receta(self) -> None:
		self.ventana.decir("Mirando este equipo")

		def al_terminar(x) -> None:
			r, faltan = x
			if not self.ventana.cambiar_receta(r):
				return
			partes = ["Esta es la receta de este equipo. Al cerrar irás a «Crear un Windows a medida»: elige ahí la ISO, repasa las secciones y guárdala con Control y S.", "", r.resumen()]
			if faltan:
				partes += ["No se ha podido mirar:", *(f"- {f}" for f in faltan), ""]
			partes.append("Las aplicaciones de Windows que habías quitado no se pueden saber. Márcalas en Quitar aplicaciones.")
			mostrar_texto(self.ventana, "Receta de este equipo", "&Lo que lleva:", "\n".join(partes), copiable=True)
			self.ventana.poner_area("medida")
			self.ventana.ir_a(PARTIDA)
		self.ventana.ejecutar_en_segundo_plano("mirar este equipo", lambda _d: equipo.receta(), al_terminar)
