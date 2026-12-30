"""Compilación con cx_Freeze: ``python setup_cx.py build`` (``--debug`` = con consola). El instalador: ``python setup_cx.py bdist_msi``.

Genera ``build/WinAlquimia`` con:

- El ejecutable sin consola (``base="gui"``).
- Los runtimes de Visual C++ (``include_msvcr``), para que arranque en un
  Windows recién instalado sin el redistribuible.
- ``python3.dll`` y la ``python3t.dll`` correcta: sin ellas no carga ``cryptography`` y las
  actualizaciones fallan.
- El catálogo, cifrado: en la carpeta ``data`` compilada no hay ningún JSON que tocar.
- Una carpeta ``data`` LIMPIA por lista blanca: solo lo que hace falta para
  arrancar. Nunca configuración, registros ni nada generado al probar.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

from cx_Freeze import Executable, setup

RAIZ = Path(__file__).resolve().parent

# ── CONFIGURACIÓN DEL PROYECTO ───────────────────────────────────────────────

NOMBRE_APP = "WinAlquimia"
EJECUTABLE = "WinAlquimia.exe"
DESCRIPCION = "Windows 11 a medida, accesible con lector de pantalla"
ICONO = RAIZ / "data" / "icons" / "app.ico"

# Subcarpetas de data/ que SÍ se distribuyen (lista blanca).
DATA_DISTRIBUIBLE = ["bin", "sounds", "locales", "docs", "icons", "catalogo"]
# Subcarpetas que JAMÁS pueden distribuirse: si alguien las añade arriba, se para.
DATA_PROHIBIDO = {"config", "logs", "db", "cache", "temp", "sessions", "backups", "downloads"}
# Archivos que nunca se copian aunque estén en una carpeta distribuible.
PATRONES_EXCLUIDOS = ("__pycache__", "*.pyc", "*.log", "*.tmp", "*.bak", "*.db", "*.key", ".gitkeep", "desktop.ini", "Thumbs.db")

PAQUETES = ["wx", "app", "comtypes", "cryptography"]
PAQUETES_OPCIONALES = ["accessible_output2"]
EXCLUDES = ["tkinter", "unittest", "pydoc_data", "pip", "pytest", "_pytest", "ruff", "cx_Freeze"]

# Une todas las versiones del instalador: con él Windows sabe que una nueva sustituye a la anterior. No se cambia nunca.
CODIGO_INSTALADOR = "{6B1F6B62-2E0B-4C1E-9C55-7A0D3C9E41F2}"

# ─────────────────────────────────────────────────────────────────────────────

DESTINO = RAIZ / "build" / NOMBRE_APP


def leer_constante(nombre: str) -> str:
	"""Lee una constante de version.py con una expresión regular: importar la app arrastraría wx."""
	texto = (RAIZ / "app" / "core" / "version.py").read_text(encoding="utf-8")
	coincidencia = re.search(nombre + r"\s*=\s*[\"']([^\"']+)[\"']", texto)
	if not coincidencia:
		raise SystemExit(f"ERROR: falta {nombre} en app/core/version.py")
	return coincidencia.group(1)


def _excluido(ruta: Path) -> bool:
	return any(Path(parte).match(patron) for parte in ruta.parts for patron in PATRONES_EXCLUIDOS)


def archivos_de_data() -> list[tuple[str, str]]:
	"""Lista ``include_files`` de data/ archivo a archivo, filtrando lo excluido."""
	prohibidas = DATA_PROHIBIDO.intersection(DATA_DISTRIBUIBLE)
	if prohibidas:
		raise SystemExit("ERROR: DATA_DISTRIBUIBLE incluye carpetas personales: " + ", ".join(sorted(prohibidas)))
	resultado = []
	for nombre in DATA_DISTRIBUIBLE:
		carpeta = RAIZ / "data" / nombre
		for archivo in sorted(carpeta.rglob("*")) if carpeta.is_dir() else []:
			relativo = archivo.relative_to(RAIZ)
			if archivo.is_file() and not _excluido(relativo):
				resultado.append((str(archivo), relativo.as_posix()))
	return resultado


def corregir_abi_estable(destino: Path) -> list[str]:
	"""Pone junto al ejecutable las DLL de la interfaz estable que corresponden a ESTE Python.

	Python 3.15 trae dos ``python3t.dll``: la de su carpeta raíz reenvía a ``python315t.dll``, el intérprete sin GIL, y la de
	``abi3t-compat`` reenvía a ``python315.dll``, el normal. cx_Freeze copia la primera, y entonces ``cryptography``, que es la que
	comprueba la firma de las actualizaciones, no carga en la versión compilada: «DLL load failed». ``python3.dll`` hace falta
	para lo mismo y tampoco va siempre.
	"""
	import sysconfig

	if sysconfig.get_config_var("Py_GIL_DISABLED"):
		return []                                              # en un Python sin GIL, las de la raíz son las buenas
	base, hechos = Path(sys.base_prefix), []
	for origen in (base / "python3.dll", base / "abi3t-compat" / "python3t.dll"):
		if origen.is_file():
			shutil.copy2(origen, destino / origen.name)
			hechos.append(origen.name)
	if "python3.dll" not in hechos:
		raise SystemExit(f"ERROR: no está python3.dll en {base}. Sin ella fallan las actualizaciones.")
	return hechos


def cifrar_catalogo(destino: Path) -> int:
	"""Cambia los JSON del catálogo por su versión cifrada: en lo que se reparte no se pueden leer ni cambiar a mano."""
	from app.core import cifrado

	hechos = sorted((destino / "data" / "catalogo").glob("*.json"))
	if not hechos:
		raise SystemExit("ERROR: no hay catálogo en la compilación.")
	for ruta in hechos:
		nuevo = cifrado.cifrar(ruta.stem, ruta.read_bytes())
		if cifrado.descifrar(ruta.stem, nuevo) != ruta.read_bytes():
			raise SystemExit(f"ERROR: {ruta.name} no se puede volver a leer una vez cifrado.")
		ruta.with_suffix(cifrado.EXTENSION).write_bytes(nuevo)
		ruta.unlink()
	return len(hechos)


def _disponible(modulo: str) -> bool:
	import importlib.util

	return importlib.util.find_spec(modulo) is not None


if __name__ == "__main__":
	MODO_DEBUG = "--debug" in sys.argv
	if MODO_DEBUG:
		sys.argv.remove("--debug")
	if any(orden.startswith("build") for orden in sys.argv[1:]) and DESTINO.exists():
		# Si se probó la copia compilada, su data/ tiene configuración y registros.
		print(f"Limpiando la compilación anterior: {DESTINO}")
		shutil.rmtree(DESTINO)

	ES_INSTALADOR = "bdist_msi" in sys.argv
	if ES_INSTALADOR:
		# Se instala lo ya compilado y comprobado, no otra cosa
		if not (DESTINO / EJECUTABLE).is_file():
			raise SystemExit("ERROR: compila antes con python setup_cx.py build_exe")
		sys.path.insert(0, str(RAIZ / "tools"))
		from instalador import Instalador
		from verificar_build import verificar

		if problemas := verificar(DESTINO, EJECUTABLE):
			raise SystemExit("ERROR: la compilación no está limpia:\n" + "\n".join(problemas))
		if "--skip-build" not in sys.argv:
			sys.argv.append("--skip-build")

	AUTOR, VERSION = leer_constante("AUTOR"), leer_constante("APP_VERSION")
	setup(
		name=NOMBRE_APP,
		version=VERSION,
		description=DESCRIPCION,
		author=AUTOR,
		url=leer_constante("WEB"),
		cmdclass={"bdist_msi": Instalador} if ES_INSTALADOR else {},
		options={
			"build_exe": {
				"build_exe": str(DESTINO),
				"packages": PAQUETES + [p for p in PAQUETES_OPCIONALES if _disponible(p)],
				"excludes": EXCLUDES,
				"include_files": archivos_de_data() + [(str(RAIZ / "LICENSE"), "LICENSE")],
				"include_msvcr": True,
				# Trazas con rutas relativas, sin las carpetas del equipo donde se compiló.
				"replace_paths": [("*", "")],
				# optimize=2 quita las docstrings y rompe bibliotecas que las leen.
				"optimize": 1,
			},
			"bdist_msi": {
				"dist_dir": str(RAIZ / "build"),
				"output_name": f"{NOMBRE_APP}_v{VERSION}_instalador.msi",
				"product_name": NOMBRE_APP,
				"upgrade_code": CODIGO_INSTALADOR,
				"initial_target_dir": r"[LocalAppDataFolder]Programs\WinAlquimia",
				"install_icon": str(ICONO),
				"launch_on_finish": True,
				"directories": [("ProgramMenuFolder", "TARGETDIR", "."), ("DesktopFolder", "TARGETDIR", ".")],
				"data": {"Shortcut": [("S_ESCRITORIO", "DesktopFolder", NOMBRE_APP, "TARGETDIR", f"[TARGETDIR]{EJECUTABLE}", None, None, None, None, None, None, "TARGETDIR")]},
				"extensions": [{"extension": "alquimia", "verb": "open", "executable": EJECUTABLE, "context": "&Abrir", "argument": '"%1"'}],
				"summary_data": {"author": AUTOR, "comments": DESCRIPCION},
			},
		},
		executables=[
			Executable(
				script=str(RAIZ / "main.py"),
				base=None if MODO_DEBUG else "gui",
				target_name=EJECUTABLE,
				icon=str(ICONO),
				copyright=f"© 2026 {AUTOR}",
				shortcut_name=NOMBRE_APP,
				shortcut_dir="ProgramMenuFolder",
			)
		],
	)
	if any(orden.startswith("build") for orden in sys.argv[1:]) and DESTINO.is_dir():
		print("Interfaz estable de Python: " + ", ".join(corregir_abi_estable(DESTINO)))
		print(f"Catálogo cifrado: {cifrar_catalogo(DESTINO)} archivos")
		sys.path.insert(0, str(RAIZ / "tools"))
		from firmar_ejecutable import firmar

		firmar([DESTINO / EJECUTABLE])
