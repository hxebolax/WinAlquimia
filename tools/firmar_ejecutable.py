"""Firma digital de Windows (Authenticode) para el programa y su instalador, si se tiene un certificado.

Es otra cosa que la firma de ``firmar_version.py``: aquella la comprueba el actualizador de WinAlquimia; esta la mira Windows, y es
lo que evita el aviso de «editor desconocido». Hace falta un certificado de una autoridad que Windows reconozca. En el README se
explica cómo conseguirlo.

El certificado tiene que estar en el almacén de la cuenta o en su llave USB. Se elige por su huella SHA-1, en una variable:

	set WINALQUIMIA_CERTIFICADO=0123456789ABCDEF0123456789ABCDEF01234567

Sin esa variable no se firma nada y todo lo demás funciona igual. Aquí no se guardan ni se piden contraseñas.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

VARIABLE = "WINALQUIMIA_CERTIFICADO"
SELLO = "http://timestamp.digicert.com"                        # con sello de tiempo, la firma sigue valiendo cuando el certificado caduque


def signtool() -> Path | None:
	"""El más nuevo de los que haya instalado el SDK de Windows."""
	base = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"
	hay = [p for p in base.glob("10.*/x64/signtool.exe")]
	return max(hay, key=lambda p: tuple(int(x) for x in p.parts[-3].split(".")), default=None)


def firmar(rutas: Iterable[Path]) -> bool:
	"""``True`` si ha quedado todo firmado. Si hay certificado y algo falla, se para: no se reparte algo a medio firmar."""
	huella = os.environ.get(VARIABLE, "").replace(" ", "")
	if not huella:
		print(f"Sin firma de Windows: no está puesta la variable {VARIABLE}.")
		return False
	if not re.fullmatch(r"[0-9A-Fa-f]{40}", huella):
		raise SystemExit(f"ERROR: {VARIABLE} tiene que ser la huella SHA-1 del certificado, 40 letras y números.")
	programa = signtool()
	if programa is None:
		raise SystemExit("ERROR: no está signtool.exe. Viene con el SDK de Windows.")
	archivos = [str(r) for r in rutas]
	for orden in (["sign", "/sha1", huella, "/fd", "SHA256", "/tr", SELLO, "/td", "SHA256", "/d", "WinAlquimia"], ["verify", "/pa", "/q"]):
		if subprocess.run([str(programa), *orden, *archivos]).returncode:
			raise SystemExit("ERROR: no se ha podido firmar.")
	print(f"Firmados: {len(archivos)}")
	return True


if __name__ == "__main__":
	firmar([Path(x) for x in sys.argv[1:]])
