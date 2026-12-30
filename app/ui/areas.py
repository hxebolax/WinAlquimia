"""Los trabajos que se eligen en «¿Qué quieres hacer hoy?». Cada uno enseña solo las secciones que le hacen falta, en el orden en que se usan.

Una sección puede estar en varios: lo que se quita o se cambia de Windows se marca igual para una ISO que para el Windows en marcha.
Lo que cambia es a qué afecta, y por eso lo dice cada trabajo en ``efecto``.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
	clave: str
	nombre: str
	efecto: str                                     # qué Windows se toca y cuál no: sale en la barra de estado y con Ctrl+H
	secciones: tuple[str, ...]                      # por su título
	en_pe: bool = True                              # en un Windows PE no hay un Windows en marcha que cambiar ni cuidar


ELEGIR = ("Quitar aplicaciones", "Quitar componentes", "Características de Windows", "Servicios", "Tareas programadas", "Ajustes",
		  "Programas que se instalan", "Idiomas y herramientas de Microsoft")
GRABAR, BAJAR, PARTIDA = "Grabar en un USB o disco", "Descargar Windows 11", "Windows de partida"

AREAS = (
	Area("medida", "Crear un Windows a medida",
		 "Preparas un Windows 11 a tu gusto para instalarlo después: en una ISO, en un USB o en un disco. El Windows que estás usando no se cambia.",
		 (PARTIDA, BAJAR, *ELEGIR, "Añadir controladores, programas y archivos", "Descargar actualizaciones", "Lector de pantalla", "Instalación automática",
		  "Resumen y crear la ISO", GRABAR, "Windows portátil o ya instalado")),
	Area("cambiar", "Cambiar este Windows sin reinstalar",
		 "Cambias el Windows que estás usando ahora. Marca lo que quieras en cada sección: no se toca nada hasta que lo aplicas en la última. No hace falta ninguna ISO.",
		 (*ELEGIR, "Resumen y aplicar a este Windows"), en_pe=False),
	Area("cuidar", "Reparar y cuidar este Windows",
		 "Trabajas con el Windows que estás usando ahora. Cada sección va por su cuenta y pregunta antes de cambiar algo.",
		 ("Reparar y limpiar este Windows", "Programas de este equipo", "Lo que arranca con Windows", "Copia antes de formatear", "Estado, licencia y actualizaciones"), en_pe=False),
	Area("rescatar", "Arreglar un equipo que no arranca",
		 "La primera sección repara un Windows que ya no entra. Las demás crean el USB con el que se arranca ese equipo, si todavía no lo tienes.",
		 ("Reparar un Windows que no arranca", PARTIDA, BAJAR, "Windows PE con escritorio", GRABAR, "Menú de arranque de este equipo")),
	Area("imagenes", "Descargar, grabar y trabajar con imágenes",
		 "Herramientas sueltas para archivos ISO y WIM y para discos. No hace falta preparar nada antes. El Windows que estás usando no se cambia.",
		 (BAJAR, "Descargar actualizaciones", GRABAR, "Imágenes de Windows")),
)


def disponibles(en_pe: bool) -> tuple[Area, ...]:
	return tuple(a for a in AREAS if a.en_pe or not en_pe)
