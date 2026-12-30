# Necesita versiones.iso. La versión antigua encuentra la nueva en un servidor de esta misma máquina, la descarga, comprueba la firma, se cambia
# y se vuelve a abrir. Aquí solo se pulsa el botón «Actualizar ahora».
import ctypes
import functools
import http.server
import shutil
import subprocess
import threading

u = ctypes.windll.user32
disco = con_archivo("servidor/version.json")[0]
os.system("taskkill /f /im WinAlquimia.exe >nul 2>nul")
sitio = Path(f"C:/b/instalada{int(time.time())}/WinAlquimia")              # carpeta nueva: la de una prueba anterior puede seguir en uso
shutil.copytree(disco / "antigua", sitio)
os.system(f'attrib -r "{sitio}\\*" /s /d')
servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(disco / "servidor")))
threading.Thread(target=servidor.serve_forever, daemon=True).start()
nueva = json.loads((disco / "servidor/version.json").read_text("utf-8"))["version"]
config = sitio / "data/config"
config.mkdir(parents=True, exist_ok=True)
(config / "config.json").write_text(json.dumps({"actualizaciones": {"al_iniciar": True, "origen": "personalizada", "url": f"http://127.0.0.1:{servidor.server_address[1]}/version.json"}, "listas": {"numero_fila": False}}))
(config / "mio.txt").write_text("no tocar")


def ventanas(titulo, de=None):
	r = []

	@ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
	def una(h, _x):
		b = ctypes.create_unicode_buffer(200)
		u.GetWindowTextW(ctypes.c_void_p(h), b, 200)
		if titulo in b.value and u.IsWindowVisible(ctypes.c_void_p(h)):
			r.append(h)
		return True
	(u.EnumChildWindows(ctypes.c_void_p(de), una, None) if de else u.EnumWindows(una, None))
	return r


def espera(que, segundos):
	hasta = time.time() + segundos
	while time.time() < hasta:
		if x := que():
			return x
		time.sleep(.5)
	raise TimeoutError(que.__name__)


def confirmada():
	try:
		return json.loads((config / "actualizaciones.json").read_text("utf-8")).get("version_confirmada") == nueva
	except (OSError, ValueError):
		return False


def dialogo():
	return ventanas("Actualización disponible")


subprocess.Popen([str(sitio / "WinAlquimia.exe")], cwd=sitio, env={k: v for k, v in os.environ.items() if k != "APP_DATA_DIR"})
try:
	d = espera(dialogo, 90)[0]
	di("diálogo abierto")
	time.sleep(2)
	u.PostMessageW(ctypes.c_void_p(ventanas("Actualizar ahora", d)[0]), 0xF5, None, None)
	espera(confirmada, 240)
	di("ACTUALIZADA a", nueva)
	time.sleep(3)
finally:
	di("datos:", (config / "mio.txt").read_text(), "| opción:", json.loads((config / "config.json").read_text("utf-8"))["listas"].get("numero_fila"))
	di("ventanas:", len(ventanas("WinAlquimia")), "| copia anterior:", (sitio / "data/temp/version_anterior").exists())
	for x in sorted((sitio / "data/logs").glob("*.log"))[-3:]:
		di("---", x.name, *x.read_text("utf-8", "replace").splitlines()[-25:], sep="\n")
	os.system("taskkill /im WinAlquimia.exe >nul 2>nul")
