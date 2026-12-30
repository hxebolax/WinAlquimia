"""Crea ``maquinas/versiones.iso``: una versión antigua de mentira y la actual, para probar el instalador y la actualización de verdad.

	python hacer_versiones.py            (la actual tiene que estar ya hecha: entorno.bat publicable)

La antigua se compila desde una copia del proyecto con otro número. Lleva la misma clave pública, así que acepta la actual si está bien
firmada. Dentro de la máquina: ``corre instalador`` y ``corre actualizar``, después de haber copiado el banco.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from app.core.version import APP_VERSION  # noqa: E402
from app.services import iso  # noqa: E402

ANTIGUA = "2.0.9"


def principal() -> int:
	actuales = [RAIZ / "build" / x for x in (f"WinAlquimia_v{APP_VERSION}.zip", f"WinAlquimia_v{APP_VERSION}_instalador.msi", "version.json")]
	if faltan := [x.name for x in actuales if not x.is_file()]:
		sys.exit("Falta en build/: " + ", ".join(faltan))
	with tempfile.TemporaryDirectory() as t:
		copia, disco = Path(t) / "copia", Path(t) / "disco"
		copia.mkdir()
		for x in ("app", "tools", "data"):
			shutil.copytree(RAIZ / x, copia / x, ignore=shutil.ignore_patterns("__pycache__", "claves", "logs", "config", "temp", "cache"))
		for x in ("main.py", "setup_cx.py", "LICENSE"):
			shutil.copy2(RAIZ / x, copia / x)
		version = copia / "app" / "core" / "version.py"
		version.write_text(re.sub(r'APP_VERSION = "[^"]+"', f'APP_VERSION = "{ANTIGUA}"', version.read_text(encoding="utf-8")), encoding="utf-8", newline="\n")
		for orden in ("build_exe", "bdist_msi"):
			subprocess.run([sys.executable, "setup_cx.py", orden], cwd=copia, check=True, stdout=subprocess.DEVNULL)
		(disco / "servidor").mkdir(parents=True)
		shutil.copytree(copia / "build" / "WinAlquimia", disco / "antigua")
		shutil.copy2(copia / "build" / f"WinAlquimia_v{ANTIGUA}_instalador.msi", disco / "antigua.msi")
		for x in (actuales[0], actuales[2]):
			shutil.copy2(x, disco / "servidor" / x.name)
		shutil.copy2(actuales[1], disco / "nueva.msi")
		(disco / "boot").mkdir()
		(disco / "boot" / "etfsboot.com").write_bytes(bytes(2048))                # crear_iso exige un arranque, y aquí no hace falta
		print(iso.crear_iso(disco, RAIZ / "maquinas" / "versiones.iso", "VERSIONES") >> 20, "MB")
	return 0


if __name__ == "__main__":
	sys.exit(principal())
