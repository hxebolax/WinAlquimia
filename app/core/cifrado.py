"""Los archivos del catálogo, cifrados, en la versión compilada.

Desde el código se usan los JSON tal cual. Al compilar, ``setup_cx.py`` los cambia por ``.dat``: comprimidos, cifrados y con
una marca que descubre cualquier cambio. Evita que se toquen por error o por curiosidad, y que alguien reparta un catálogo
cambiado como si fuera el bueno. No es un secreto: la clave tiene que ir dentro del programa para poder leerlos.
"""
from __future__ import annotations

import hashlib
import os
import zlib

EXTENSION = ".dat"
CABECERA = b"WALQ1"
_CLAVE = hashlib.sha256(b"WinAlquimia/catalogo/1/6d1f0b7e52c94a0f9f3b").digest()


class Danado(Exception):
	"""El archivo falta, está incompleto o alguien lo ha cambiado."""

	def __init__(self, nombre: str):
		super().__init__(f"El archivo «{nombre}» del catálogo falta, está dañado o se ha cambiado. Vuelve a instalar WinAlquimia: tus recetas y tu configuración se conservan.")


def cifrar(nombre: str, contenido: bytes) -> bytes:
	from cryptography.hazmat.primitives.ciphers.aead import AESGCM

	aleatorio = os.urandom(12)
	return CABECERA + aleatorio + AESGCM(_CLAVE).encrypt(aleatorio, zlib.compress(contenido, 9), nombre.encode())


def descifrar(nombre: str, datos: bytes) -> bytes:
	"""``nombre`` forma parte de la comprobación: un archivo no se puede hacer pasar por otro."""
	from cryptography.exceptions import InvalidTag
	from cryptography.hazmat.primitives.ciphers.aead import AESGCM

	n = len(CABECERA)
	if not datos.startswith(CABECERA):
		raise Danado(nombre)
	try:
		return zlib.decompress(AESGCM(_CLAVE).decrypt(datos[n:n + 12], datos[n + 12:], nombre.encode()))
	except (InvalidTag, ValueError, zlib.error) as e:
		raise Danado(nombre) from e
