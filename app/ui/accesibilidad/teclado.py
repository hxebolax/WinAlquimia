"""Teclado: atajos, menú contextual y Escape en ventanas principales.

Reglas:

- Toda acción del ratón o de una barra de herramientas tiene equivalente de
  teclado (menú con acelerador ``"&Abrir...\\tCtrl+O"`` o tabla de atajos).
- El menú contextual se abre con ``EVT_CONTEXT_MENU`` (tecla Aplicaciones y
  Mayús+F10), NUNCA solo con ``EVT_RIGHT_UP``.
- ``EVT_CHAR_HOOK`` siempre termina en ``evento.Skip()`` para lo que no se
  gestiona; si no, deja de funcionar todo el teclado de la ventana.

PLANTILLA del agente «accesibilidad-wx».
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import wx


def vincular_menu_contextual(control: wx.Window, crear_menu: Callable[[], wx.Menu | None]) -> None:
	"""Abre el menú contextual con ratón, tecla Aplicaciones o Mayús+F10.

	Si el evento viene del teclado, la posición es ``wx.DefaultPosition``: el
	menú se coloca junto al elemento enfocado (en listas y árboles) para que
	el lector lo asocie con él.
	"""

	def al_pedir_menu(evento: wx.ContextMenuEvent) -> None:
		menu = crear_menu()
		if menu is None:
			return
		posicion = evento.GetPosition()
		if posicion == wx.DefaultPosition:
			posicion = wx.Point(0, 0)
			if isinstance(control, wx.ListCtrl) and control.GetFocusedItem() != wx.NOT_FOUND:
				posicion = control.GetItemRect(control.GetFocusedItem()).GetBottomLeft()
			elif isinstance(control, wx.TreeCtrl) and control.GetFocusedItem().IsOk():
				rectangulo = control.GetBoundingRect(control.GetFocusedItem())
				if rectangulo:
					posicion = rectangulo.GetBottomLeft()
		else:
			posicion = control.ScreenToClient(posicion)
		control.PopupMenu(menu, posicion)
		menu.Destroy()

	control.Bind(wx.EVT_CONTEXT_MENU, al_pedir_menu)


def instalar_atajos(ventana: wx.Window, atajos: Sequence[tuple[int, int, Callable[[], None]]]) -> list[int]:
	"""Crea una tabla de aceleradores para acciones sin elemento de menú.

	::

		instalar_atajos(self, [
			(wx.ACCEL_CTRL, ord("F"), self.buscar),
			(wx.ACCEL_NORMAL, wx.WXK_F5, self.actualizar),
		])

	Documente cada atajo en la ayuda o en la lista de teclas del manual.
	Una segunda llamada SUSTITUYE la tabla anterior: pase todos los atajos de
	la ventana de una vez. Los atajos quedan anotados en
	``ventana._atajos_accesibles`` para que ``revisar_teclado`` busque
	repeticiones y teclas reservadas. Devuelve los ids creados.
	"""
	entradas, ids, anotados = [], [], []
	for modificadores, tecla, accion in atajos:
		identificador = wx.NewIdRef()
		ventana.Bind(wx.EVT_MENU, lambda _e, a=accion: a(), id=identificador)
		entradas.append(wx.AcceleratorEntry(modificadores, tecla, identificador))
		ids.append(int(identificador))
		anotados.append((modificadores, tecla, int(identificador)))
	ventana.SetAcceleratorTable(wx.AcceleratorTable(entradas))
	ventana._atajos_accesibles = anotados
	return ids


def _letra(control: wx.Window) -> str:
	"""Letra de acceso de un botón o de una etiqueta, en mayúscula; vacía si no tiene."""
	etiqueta = control.GetLabel().replace("&&", "")
	n = etiqueta.find("&")
	return etiqueta[n + 1:n + 2].upper() if n >= 0 else ""


def seguir_letra(ventana: wx.Window, evento: wx.KeyEvent) -> bool:
	"""Alt+letra de un control que está fuera del panel del foco. Devuelve si lo ha hecho.

	Windows solo busca la letra en el panel del foco y en los que tiene dentro.
	Con paneles uno dentro de otro, desde el de dentro no se llega a lo de fuera:
	ni a la lista de secciones ni a los botones del diálogo. Lo que está en el
	mismo panel se deja a Windows.
	"""
	foco = wx.Window.FindFocus()
	if evento.GetModifiers() != wx.MOD_ALT or not foco or not 0x20 < evento.GetKeyCode() < 0x100:
		return False
	letra, dentro = chr(evento.GetKeyCode()).upper(), foco.GetParent()
	while dentro and dentro is not ventana:
		hijos = [h for h in dentro.GetChildren() if h.IsShown()]
		if any(_letra(h) == letra for h in hijos if isinstance(h, (wx.StaticText, wx.AnyButton, wx.CheckBox, wx.RadioButton))):
			return dentro is not foco.GetParent() and _usar(hijos, letra)
		dentro = dentro.GetParent()
	return bool(dentro) and dentro is not foco.GetParent() and _usar([h for h in dentro.GetChildren() if h.IsShown()], letra)


def _usar(hijos: list[wx.Window], letra: str) -> bool:
	"""Pulsa el botón de esa letra, o lleva el foco al control que va detrás de la etiqueta."""
	for n, h in enumerate(hijos):
		if _letra(h) != letra or not h.IsEnabled():
			continue
		if isinstance(h, wx.StaticText):
			if n + 1 < len(hijos) and hijos[n + 1].IsEnabled():
				hijos[n + 1].SetFocus()
				return True
		elif isinstance(h, wx.Button):
			h.SetFocus()
			h.Command(wx.CommandEvent(wx.wxEVT_BUTTON, h.GetId()))
			return True
		elif isinstance(h, (wx.CheckBox, wx.RadioButton)):
			h.SetFocus()                                   # solo ir: marcarla sin oírla antes confunde
			return True
	return False


def cerrar_con_escape(ventana: wx.TopLevelWindow) -> None:
	"""Escape cierra una ventana que no es diálogo (los diálogos: ``preparar_dialogo``)."""

	def al_pulsar(evento: wx.KeyEvent) -> None:
		if evento.GetKeyCode() == wx.WXK_ESCAPE and not evento.HasAnyModifiers():
			ventana.Close()
			return
		evento.Skip()

	ventana.Bind(wx.EVT_CHAR_HOOK, al_pulsar)
