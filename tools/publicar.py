"""Publica una versión ya compilada: la copia al servidor del autor y crea la release de GitHub. Sin decirle dónde, no publica nada.

Uso (desde la raíz del proyecto)::

	python tools\\publicar.py                       (repasa lo que hay en build/ y dice qué falta)
	python tools\\publicar.py --servidor            (lo copia a la carpeta que se sincroniza con el servidor)
	python tools\\publicar.py --github              (crea la release)
	python tools\\publicar.py --servidor --github

Antes hay que tenerlo todo hecho, con ``entorno.bat publicable``: compilar, empaquetar, firmar el ``version.json`` y crear el instalador.
Aquí se vuelve a comprobar la firma con la clave que lleva la aplicación y el ZIP con su huella. El ``version.json`` se copia el
último: así nadie ve una versión nueva cuyo ZIP todavía no está.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PYTHON = sys.executable
CARPETA_SERVIDOR = Path.home() / "SynologyDrive" / "web" / "WinAlquimia"
REPOSITORIO = "hxebolax/WinAlquimia"


def version() -> str:
	texto = (RAIZ / "app" / "core" / "version.py").read_text(encoding="utf-8")
	return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', texto).group(1)


def ejecutar(orden: list[str], **opciones) -> None:
	print("> " + " ".join(orden))
	resultado = subprocess.run(orden, cwd=RAIZ, **opciones)
	if resultado.returncode != 0:
		raise SystemExit(f"Falló: {' '.join(orden)} (código {resultado.returncode})")


#: La release de GitHub lleva las novedades de la versión y de las tres anteriores (como la aplicación tras actualizar).
VERSIONES_EN_NOTAS = 4


def bajar_encabezados(texto: str) -> str:
	"""Baja un nivel los encabezados del cuerpo (``###`` → ``####``) para que queden bajo su versión."""
	return re.sub(r"^(#{1,5}) ", r"#\1 ", texto, flags=re.MULTILINE)


def notas(version_actual: str) -> str:
	"""Lo que se lee en la página de la versión en GitHub: sus novedades y las de las anteriores."""
	sys.path.insert(0, str(RAIZ))
	from app.core import documentacion as doc

	texto = (RAIZ / "data" / "docs" / "novedades.md").read_text(encoding="utf-8")
	versiones = doc.novedades_entre(doc.leer_novedades(texto), None, version_actual)[:VERSIONES_EN_NOTAS]
	return "\n\n".join(f"## {v.encabezado}\n\n{bajar_encabezados(v.texto)}".rstrip() for v in versiones) + "\n"


def comprobar_firma(ruta_json: Path) -> None:
	sys.path.insert(0, str(RAIZ))
	from app.services import actualizador

	manifiesto = json.loads(ruta_json.read_text(encoding="utf-8"))
	actualizador.verificar_firma(manifiesto, actualizador.CLAVES_PUBLICAS_ED25519)
	print("Firma del version.json correcta con la clave pública de la aplicación.")


def main(argumentos: list[str] | None = None) -> int:
	analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	analizador.add_argument("--servidor", action="store_true", help="copia la versión a la carpeta del servidor")
	analizador.add_argument("--github", action="store_true", help="crea la release en GitHub")
	opciones = analizador.parse_args(argumentos)
	actual = version()
	zip_, instalador, manifiesto = (RAIZ / "build" / x for x in (f"WinAlquimia_v{actual}.zip", f"WinAlquimia_v{actual}_instalador.msi", "version.json"))
	faltan = [x.name for x in (zip_, instalador, manifiesto) if not x.is_file()]
	if faltan:
		raise SystemExit("Falta en build/: " + ", ".join(faltan) + ". Se crean con entorno.bat publicable.")
	comprobar_firma(manifiesto)
	datos = json.loads(manifiesto.read_text(encoding="utf-8"))
	if datos["version"] != actual or datos["file"] != zip_.name or datos["sha256"] != hashlib.sha256(zip_.read_bytes()).hexdigest():
		raise SystemExit("El version.json no es el de este ZIP. Vuelve a empaquetar.")
	print(f"WinAlquimia {actual} está lista: {zip_.name}, {instalador.name} y version.json.")
	if not (opciones.servidor or opciones.github):
		print("No se ha publicado nada. Añade --servidor, --github o los dos.")
	if opciones.servidor:
		CARPETA_SERVIDOR.mkdir(parents=True, exist_ok=True)
		for archivo in (zip_, instalador, manifiesto):
			shutil.copy2(archivo, CARPETA_SERVIDOR / archivo.name)
		print(f"Copiado al servidor: {CARPETA_SERVIDOR}")
	if opciones.github:
		archivo_notas = RAIZ / "build" / "notas_release.md"
		archivo_notas.write_text(notas(actual), encoding="utf-8")
		ejecutar(["gh", "release", "create", f"v{actual}", str(zip_), str(instalador), str(manifiesto), "--repo", REPOSITORIO,
			"--title", f"WinAlquimia {actual}", "--notes-file", str(archivo_notas), "--latest"])
		print(f"Release v{actual} creada en https://github.com/{REPOSITORIO}/releases/tag/v{actual}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
