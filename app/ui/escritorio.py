"""El escritorio de los Windows PE que crea WinAlquimia.

El Explorador de Windows sabe abrir carpetas en un PE, pero su barra de tareas y su menú Inicio no: dependen de piezas que solo hay
en un Windows instalado. Esta ventana hace ese papel, con lo que un lector de pantalla necesita: listas y menús corrientes.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
from pathlib import Path

import wx

from app.core import paths, voz
from app.services import red, ventanas
from app.services.imagen import SIN_VENTANA
from app.ui.accesibilidad import confirmar, crear_campo, elegir_opcion, mostrar_error, mostrar_mensaje, pedir_texto
from app.ui.dialogo_texto import mostrar_documento, mostrar_texto

log = logging.getLogger(__name__)
S32 = os.path.join(os.environ.get("SystemRoot", r"X:\Windows"), "System32")
HERRAMIENTAS = (
	("Explorador de archivos", ["explorer.exe", "X:\\"], "explorer.exe"), ("Símbolo del sistema", ["cmd.exe", "/k", "cd /d X:\\"], "cmd.exe"), ("Bloc de notas", ["notepad.exe"], "notepad.exe"),
	("Administrador de tareas", ["taskmgr.exe"], "taskmgr.exe"), ("Editor del registro", ["regedit.exe"], "regedit.exe"), ("Particiones de disco, con diskpart", ["diskpart.exe"], "diskpart.exe"),
	("Teclado en pantalla", ["osk.exe"], "osk.exe"), ("Lupa", ["magnify.exe"], "magnify.exe"),
)
MENUS = (
	("&Sistema", (("tecla_windows", "&Ejecutar...\tCtrl+E"), ("suite", "WinAlquimia, la suite &completa...\tCtrl+M"), ("reiniciar", "&Reiniciar...\tCtrl+Shift+R"), ("apagar", "&Apagar...\tCtrl+Shift+A"))),
	("&Red y sonido", (("wifi", "Conectar a una &wifi...\tCtrl+W"), ("direcciones", "&Datos de la conexión"), ("subir", "Subir el &volumen\tCtrl+Up"), ("bajar", "&Bajar el volumen\tCtrl+Down"), ("mudo", "&Silenciar o devolver el sonido"))),
	("&Lector de pantalla", (("nvda", "Arrancar &NVDA\tCtrl+Alt+N"), ("narrador", "Arrancar el Narra&dor"))),
	("Ay&uda", (("ayuda", "&Manual\tF1"),)),
)


def _es_pe() -> bool:
	import winreg
	try:
		winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\MiniNT"))
		return True
	except OSError:
		return False


def unidades() -> list[Path]:
	bits = ctypes.WinDLL("kernel32").GetLogicalDrives()
	return [Path(f"{chr(65 + n)}:\\") for n in range(26) if bits >> n & 1]


def programas(datos: list[dict]) -> list[tuple[str, list[str]]]:
	"""Los que van en la imagen y los que haya en una carpeta Programas de cualquier unidad."""
	r = [(p["nombre"], [p["ejecutable"], *([p["argumentos"]] if p.get("argumentos") else [])]) for p in datos if Path(p["ejecutable"]).is_file()]
	vistos = {Path(x[1][0]) for x in r}
	for u in unidades():
		try:
			carpetas = sorted((u / "Programas").iterdir()) if (u / "Programas").is_dir() else []
		except OSError:
			continue
		for c in carpetas:
			sueltos = [c] if c.suffix.lower() == ".exe" else sorted(c.glob("*.exe")) if c.is_dir() else []
			propios = [e for e in sueltos if e.stem.lower().startswith(c.stem.lower()[:4])] or sueltos[:3]
			r += [(e.stem if len(propios) > 1 or c.is_file() else c.name, [str(e)]) for e in propios if e not in vistos]
	return r


class Escritorio(wx.Frame):
	def __init__(self) -> None:
		super().__init__(None, title="Escritorio de WinAlquimia", size=wx.Size(760, 560))
		try:
			self.datos = json.loads((paths.ruta_base() / "data" / "escritorio.json").read_text(encoding="utf-8"))
		except (OSError, ValueError):
			self.datos = {}
		barra = wx.MenuBar()
		for titulo, elementos in MENUS:
			menu = wx.Menu()
			for nombre, etiqueta in elementos:
				self.Bind(wx.EVT_MENU, lambda _e, n=nombre: self._sin_caerse(getattr(self, "_" + n)), menu.Append(wx.ID_ANY, etiqueta))
			barra.Append(menu, titulo)
		self.SetMenuBar(barra)
		panel = wx.Panel(self)
		orden = wx.BoxSizer(wx.VERTICAL)
		texto, self.lista = crear_campo(panel, "&Programas:", wx.ListBox, ayuda="Entrar abre el programa. F5 vuelve a buscar, por si has conectado un USB con una carpeta Programas.")
		orden.Add(texto, 0, wx.LEFT | wx.TOP, 6)
		orden.Add(self.lista, 2, wx.EXPAND | wx.ALL, 6)
		texto, self.abiertas = crear_campo(panel, "&Ventanas abiertas:", wx.ListBox, ayuda="Entrar va a la ventana. Suprimir la cierra. También puedes usar Alt y Tabulador.")
		orden.Add(texto, 0, wx.LEFT, 6)
		orden.Add(self.abiertas, 1, wx.EXPAND | wx.ALL, 6)
		panel.SetSizer(orden)
		self.lista.Bind(wx.EVT_CHAR_HOOK, self._tecla_programas)         # con EVT_KEY_DOWN, Windows se queda el Intro para un botón que no hay
		self.lista.Bind(wx.EVT_LISTBOX_DCLICK, lambda _e: self._abrir())
		self.abiertas.Bind(wx.EVT_CHAR_HOOK, self._tecla_ventanas)
		self.Bind(wx.EVT_ACTIVATE, self._al_activar)
		self.Bind(wx.EVT_CLOSE, self._al_cerrar)
		self._abiertas: list[tuple[int, str]] = []
		self._cargar()
		self._reloj = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, lambda _e: self._ventanas(), self._reloj)
		self._reloj.Start(1500)
		self.RegisterHotKey(1, wx.MOD_CONTROL | wx.MOD_ALT, ord("D"))       # sin tecla Windows ni barra de tareas, algo tiene que traerlo delante
		self.Bind(wx.EVT_HOTKEY, lambda _e: self._traer(), id=1)
		self.Centre()

	def _sin_caerse(self, funcion) -> None:
		try:
			funcion()
		except (OSError, subprocess.SubprocessError) as e:
			log.exception("Falló una orden del escritorio")
			mostrar_error(self, f"No se ha podido hacer: {e}", "Escritorio")

	def _traer(self) -> None:
		if self.IsIconized():
			self.Iconize(False)
		self.Raise()
		ventanas.ir(self.GetHandle())
		self.lista.SetFocus()

	def _cargar(self) -> None:
		self.programas = [("WinAlquimia, la suite completa", [])] + programas(self.datos.get("programas", [])) + [(n, o) for n, o, e in HERRAMIENTAS if e == "explorer.exe" or (os.path.exists(os.path.join(S32, e)) or os.path.exists(os.path.join(os.path.dirname(S32), e)))]
		for u in unidades():                             # el disco de arranque puede llevar también el instalador
			if (u / "sources" / "setup.exe").is_file() and any((u / "sources" / n).is_file() for n in ("install.wim", "install.esd", "install.swm")):
				self.programas.insert(1, ("Instalar Windows", [str(u / "sources" / "setup.exe")]))
				break
		self.lista.Set([p[0] for p in self.programas])
		self.lista.SetSelection(0)

	def _al_activar(self, evento: wx.ActivateEvent) -> None:
		if evento.GetActive():
			self._ventanas()
		evento.Skip()

	def _ventanas(self) -> None:
		hay = ventanas.abiertas(self.GetHandle())
		if hay == self._abiertas:                        # rehacer la lista sin cambios haría que el lector la leyera otra vez
			return
		n = self.abiertas.GetSelection()
		cual = self._abiertas[n][0] if 0 <= n < len(self._abiertas) else 0
		self._abiertas = hay
		self.abiertas.Set([t for _h, t in hay])
		if hay:
			self.abiertas.SetSelection(next((k for k, (h, _t) in enumerate(hay) if h == cual), min(max(0, n), len(hay) - 1)))

	def _tecla_programas(self, evento: wx.KeyEvent) -> None:
		if evento.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			self._abrir()
		elif evento.GetKeyCode() == wx.WXK_F5:
			self._cargar()
			voz.hablar(f"{len(self.programas)} programas")
		else:
			evento.Skip()

	def _tecla_ventanas(self, evento: wx.KeyEvent) -> None:
		n, t = self.abiertas.GetSelection(), evento.GetKeyCode()
		if n != wx.NOT_FOUND and t in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
			ventanas.ir(self._abiertas[n][0])
		elif n != wx.NOT_FOUND and t == wx.WXK_DELETE:
			ventanas.cerrar(self._abiertas[n][0])
			wx.CallLater(600, self._ventanas)
		else:
			evento.Skip()

	def _abrir(self) -> None:
		n = self.lista.GetSelection()
		if n == wx.NOT_FOUND:
			return
		orden = self.programas[n][1]
		self._sin_caerse(lambda: self._lanzar(orden) if orden else self._suite())

	def _lanzar(self, orden: list[str]) -> None:
		donde = str(Path(orden[0]).parent) if os.path.isabs(orden[0]) else "X:\\"
		subprocess.Popen(orden if len(orden) < 2 or orden[0] in ("explorer.exe", "cmd.exe") else f'"{orden[0]}" {orden[1]}', cwd=donde if os.path.isdir(donde) else None)

	# ── Menús ────────────────────────────────────────────────────────────────
	def _suite(self) -> None:
		from app.services.lanzador import orden
		subprocess.Popen(orden())

	def _tecla_windows(self) -> None:
		if texto := pedir_texto(self, "&Programa, carpeta o archivo:", "Ejecutar"):
			os.startfile(texto.strip().strip('"'))  # noqa: S606 - lo escribe la persona

	def _reiniciar(self) -> None:
		self._fin("reboot", "¿Reiniciar el equipo?", "Reiniciar")

	def _apagar(self) -> None:
		self._fin("shutdown", "¿Apagar el equipo?", "Apagar")

	def _fin(self, orden: str, pregunta: str, titulo: str) -> None:
		if confirmar(self, pregunta + " Lo que hayas guardado en la unidad X se pierde.", titulo) == wx.ID_YES:
			subprocess.Popen([os.path.join(S32, "wpeutil.exe"), orden], creationflags=SIN_VENTANA)

	def _wifi(self) -> None:
		voz.hablar("Buscando redes")
		redes = red.buscar()
		if not redes:
			mostrar_mensaje(self, "No se ve ninguna red inalámbrica. Puede faltar el controlador de tu tarjeta: añádelo al crear el Windows PE.", "Wifi")
			return
		n = elegir_opcion(self, "Elige la red:", "Wifi", [f"{r.nombre}, señal {r.senal} %{', abierta' if r.abierta else ''}".replace("&", "&&") for r in redes[:12]])
		if n is None:
			return
		clave = "" if redes[n].abierta else pedir_texto(self, "&Contraseña de la red:", redes[n].nombre)
		if clave is None:
			return
		error = red.conectar(redes[n], clave)
		if error:
			mostrar_error(self, error, "Wifi")
		else:
			voz.hablar("Conectando")
			wx.CallLater(6000, self._direcciones)

	def _direcciones(self) -> None:
		mostrar_texto(self, "Conexión", "&Datos de la red:", red.direcciones(), copiable=True)

	def _volumen(self, tecla: int) -> None:
		for _ in range(3 if tecla != 0xAD else 1):
			ctypes.windll.user32.keybd_event(tecla, 0, 0, 0)
			ctypes.windll.user32.keybd_event(tecla, 0, 2, 0)

	def _subir(self) -> None:
		self._volumen(0xAF)

	def _bajar(self) -> None:
		self._volumen(0xAE)

	def _mudo(self) -> None:
		self._volumen(0xAD)

	def _nvda(self) -> None:
		if not os.path.isfile(r"X:\Windows\System32\nvda.cmd"):
			mostrar_mensaje(self, "Este Windows PE se creó sin NVDA.", "Lector de pantalla")
			return
		subprocess.Popen(["cmd.exe", "/c", r"X:\Windows\System32\nvda.cmd"], creationflags=SIN_VENTANA)

	def _narrador(self) -> None:
		subprocess.Popen([os.path.join(S32, "Narrator.exe")])

	def _ayuda(self) -> None:
		mostrar_documento(self, "manual", "Manual de usuario")

	def _al_cerrar(self, evento: wx.CloseEvent) -> None:
		if evento.CanVeto() and _es_pe():
			evento.Veto()                                # Alt+F4 en el escritorio es apagar, como en Windows
			self._apagar()
			return
		self.Destroy()


def abrir() -> Escritorio:
	e = Escritorio()
	e.Show()
	e.Raise()
	wx.CallAfter(e.lista.SetFocus)
	return e
