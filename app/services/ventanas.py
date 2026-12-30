"""Las ventanas abiertas, para un escritorio que no tiene barra de tareas."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

u = ctypes.WinDLL("user32")
u.GetWindow.restype, u.GetWindow.argtypes = wintypes.HWND, [wintypes.HWND, wintypes.UINT]
u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
for _f in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
	getattr(u, _f).argtypes = [wintypes.HWND]
u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_CADA = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def abiertas(menos: int = 0) -> list[tuple[int, str]]:
	"""(identificador, título) de lo que saldría en Alt+Tab."""
	r: list[tuple[int, str]] = []

	def mira(h, _):
		estilo = u.GetWindowLongW(h, -20)
		if h != menos and u.IsWindowVisible(h) and not estilo & 0x80 and (not u.GetWindow(h, 4) or estilo & 0x40000):
			b = ctypes.create_unicode_buffer(300)
			if u.GetWindowTextW(h, b, 300):
				r.append((h, b.value))
		return True
	u.EnumWindows(_CADA(mira), 0)
	return r


def ir(h: int) -> None:
	if u.IsIconic(h):
		u.ShowWindow(h, 9)
	u.SetForegroundWindow(h)


def cerrar(h: int) -> None:
	u.PostMessageW(h, 0x10, 0, 0)
