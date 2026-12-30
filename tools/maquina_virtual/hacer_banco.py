"""Crea ``maquinas/banco.iso``: el código de la aplicación, un Python y los guiones de prueba, para usarlos dentro de una máquina virtual.

	python hacer_banco.py

Dentro de la máquina, en una consola de administrador, se cambia a la unidad de esa ISO y se escribe ``corre ajustes`` (o el guion que toque).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
sys.path.insert(0, str(RAIZ))

from app.services import iso  # noqa: E402

FUERA = shutil.ignore_patterns("__pycache__", "site-packages", "test", "idlelib", "tkinter", "ensurepip", "turtledemo", "*.pyc")


def principal() -> int:
	destino = RAIZ / "maquinas" / "banco.iso"
	destino.parent.mkdir(exist_ok=True)
	python = Path(sys.base_prefix)
	with tempfile.TemporaryDirectory() as t:
		banco = Path(t) / "banco"
		shutil.copytree(AQUI / "guiones", banco, ignore=FUERA)
		shutil.copytree(RAIZ / "app", banco / "src" / "app", ignore=FUERA)
		for x in ("catalogo", "bin"):
			shutil.copytree(RAIZ / "data" / x, banco / "src" / "data" / x)
		import comtypes

		shutil.copytree(Path(comtypes.__file__).parent, banco / "src" / "comtypes", ignore=FUERA)
		for x in ("Lib", "DLLs"):
			shutil.copytree(python / x, banco / "py" / x, ignore=FUERA)
		for x in [*python.glob("*.dll"), python / "python.exe"]:
			shutil.copy2(x, banco / "py" / x.name)
		# crear_iso exige un arranque. Este disco solo se lee desde un Windows ya en marcha, así que basta con uno vacío.
		(banco / "boot").mkdir()
		(banco / "boot" / "etfsboot.com").write_bytes(bytes(2048))
		print(iso.crear_iso(banco, destino, "BANCO") >> 20, "MB en", destino)
	return 0


if __name__ == "__main__":
	sys.exit(principal())
