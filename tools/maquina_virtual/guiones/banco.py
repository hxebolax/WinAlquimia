"""Se ejecuta DENTRO de un Windows instalado en la máquina virtual, como administrador: prueba lo que toca el Windows en marcha.

Los resultados salen en pantalla y se añaden a ``C:\\resultado.txt``. Cada guion es un archivo suelto que usa lo que se define aquí.
"""
import json
import os
import sys
import time
import traceback
import winreg
from pathlib import Path

sys.path.insert(0, "C:/b/src")


def en_maquina_virtual() -> bool:
	with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
		return "vmware" in str(winreg.QueryValueEx(k, "SystemManufacturer")[0]).lower()


if not en_maquina_virtual():
	sys.exit("Esto cambia Windows de verdad: solo funciona dentro de una máquina virtual de VMware.")

from app.services import catalogo, discos, obrero, tareas, vivo  # noqa: E402, F401
from app.services.receta import Receta  # noqa: E402

try:
	RESULTADO = open("C:/resultado.txt", "a", encoding="utf-8", buffering=1)
except PermissionError:                                     # sin administrador, con el que creó antes el administrador
	RESULTADO = open("C:/b/resultado_usuario.txt", "a", encoding="utf-8", buffering=1)


try:
	SERIE = open(r"\\.\COM1", "wb", buffering=0)                 # llega a serie.txt, en la carpeta de la máquina
except OSError:
	SERIE = None


def di(*cosas, **k):
	print(*cosas, file=RESULTADO, **k)
	if SERIE:
		SERIE.write((k.get("sep", " ").join(map(str, cosas)) + "\r\n").encode("utf-8"))
	print(*cosas, **k)


def con_archivo(relativa: str) -> list[Path]:
	return [Path(f"{x}:/") for x in "DEFGHIJKL" if Path(f"{x}:/{relativa}").is_file()]


def hazlo(accion: str, datos: dict, receta: Receta | None = None, destino: str = "") -> bool:
	"""Lanza un trabajo como lo haría la ventana y enseña los pasos y el informe."""
	progreso = Path("C:/b/progreso.jsonl")
	progreso.unlink(missing_ok=True)
	Path("C:/b/trabajo").mkdir(exist_ok=True)
	inicio = time.time()
	o = obrero.Obrero({"receta": (receta or Receta()).a_dict(), "datos": datos, "trabajo": "C:/b/trabajo", "destino": destino, "contrasena": "",
					   "progreso": str(progreso), "cancelar": "C:/b/parar"})
	bien = o.ejecutar(accion)
	di("==", accion, datos.get("que", ""), bien, round(time.time() - inicio), "s")
	di(*[x for x in progreso.read_text("utf-8").splitlines() if "avance" not in json.loads(x)], sep="\n")
	os.fsync(RESULTADO.fileno())
	return bien


try:
	exec(compile(Path(f"C:/b/{sys.argv[1]}.py").read_text("utf-8"), sys.argv[1], "exec"))
except BaseException:
	di(traceback.format_exc())
di("FIN", sys.argv[1])
