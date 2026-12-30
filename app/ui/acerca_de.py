"""Diálogo «Acerca de»: nombre, versión y datos técnicos útiles para soporte.

No se usa ``wx.adv.AboutBox``: su ventana nativa mezcla etiquetas estáticas
que el lector no siempre recorre y no deja copiar el texto. Aquí va todo en
un campo de solo lectura con «Copiar al portapapeles», que es lo que el
usuario necesita para pegar en un correo de soporte.
"""

from __future__ import annotations

import builtins
import platform

import wx

from app.core import paths
from app.core.version import APP_VERSION, AUTOR, CAFE, MASTODON, NOMBRE_APLICACION, WEB
from app.ui.dialogo_texto import mostrar_texto


def _(texto: str) -> str:
	traducir = getattr(builtins, "_", None)
	return traducir(texto) if callable(traducir) else texto


QUE_HACE = (
	("Hacer una ISO a tu medida", "Quita aplicaciones, componentes, servicios y tareas que no usas, cambia ajustes y mete tus programas, controladores e idiomas. La ISO original no se toca."),
	("Instalar Windows sin ayuda", "NVDA habla con tu voz desde la primera pantalla y el instalador puede contestar solo a todas las preguntas."),
	("Grabar en un USB", "Prepara el disco para que arranque en equipos nuevos y antiguos, y comprueba que lo grabado está bien."),
	("Llevar Windows en un disco", "Un Windows completo que arranca en cualquier equipo, o en un archivo de disco virtual."),
	("Crear un Windows PE con escritorio", "Un sistema de rescate que arranca desde un USB, con tu NVDA, tus programas y conexión a Internet."),
	("Cambiar el Windows que ya tienes", "Aplica la misma receta sin reinstalar, deshaz los cambios y vuelve a quitar lo que devuelven las actualizaciones."),
	("Descargar de Microsoft", "Baja Windows 11 y sus actualizaciones de los servidores oficiales y comprueba que no están dañados."),
	("Trabajar con imágenes", "Copia, parte, junta y comprueba archivos WIM y ESD, y haz copias completas de tu Windows."),
)


def texto_acerca_de() -> str:
	"""Compone el texto del diálogo (sin wx en la lógica, para poder probarlo)."""
	lineas = [
		NOMBRE_APLICACION,
		f"Versión: {APP_VERSION}",
		f"Autor: {AUTOR}",
		f"Copyright (C) 2026 {AUTOR}",
		"Licencia: GPL 3 o posterior (Licencia Pública General de GNU)",
		"",
		"Windows 11 a tu gusto, pensado para usarse entero con lector de pantalla.",
		"",
		f"Qué puedes hacer con {NOMBRE_APLICACION}:",
		*(x for que, como in QUE_HACE for x in ("", que, como)),
		"",
		"Y además: recetas que se guardan y se comparten, listas que se recorren por columnas con la lectura a tu gusto, y actualizaciones firmadas.",
		"",
		f"Web: {WEB}",
		f"Mastodon: {MASTODON}",
		f"Invítame a un café: {CAFE}",
		"",
		"Datos técnicos, por si hay que contar un fallo:",
		f"Python {platform.python_version()} ({platform.architecture()[0]}), wxPython {wx.version()}",
		f"Sistema: {platform.platform()}",
		f"Versión compilada: {'sí' if paths.CONGELADA else 'no'}",
		f"Carpeta de datos: {paths.ruta_datos()}",
	]
	return "\n".join(lineas)


def mostrar_acerca_de(padre: wx.Window | None) -> None:
	"""Abre el diálogo «Acerca de» de forma modal."""
	mostrar_texto(
		padre,
		_("Acerca de {nombre}").format(nombre=NOMBRE_APLICACION),
		_("&Información:"),
		texto_acerca_de(),
		copiable=True,
	)
