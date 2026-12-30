# Necesita versiones.iso. Instala la versión antigua, pone datos, instala encima la nueva, la abre y la quita. Los datos tienen que seguir.
import subprocess

disco = con_archivo("nueva.msi")[0]
sitio = Path(os.environ["LOCALAPPDATA"], "Programs", "WinAlquimia")
accesos = [Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs/WinAlquimia.lnk"), Path(os.environ["USERPROFILE"], "Desktop/WinAlquimia.lnk")]
entorno = {k: v for k, v in os.environ.items() if k != "APP_DATA_DIR"}


def msi(orden, archivo):
	r = subprocess.run(["msiexec.exe", orden, str(archivo), "/qn", "/l*v", f"C:/b/{Path(archivo).stem}{orden[1:]}.log"]).returncode
	di("msiexec", orden, Path(archivo).name, r)


def instaladas():
	r = []
	for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
		with winreg.OpenKey(raiz, r"Software\Microsoft\Windows\CurrentVersion\Uninstall") as k:
			for n in range(winreg.QueryInfoKey(k)[0]):
				with winreg.OpenKey(k, winreg.EnumKey(k, n)) as s:
					try:
						if "alquimia" in winreg.QueryValueEx(s, "DisplayName")[0].lower():
							r.append(("usuario" if raiz == winreg.HKEY_CURRENT_USER else "equipo", winreg.QueryValueEx(s, "DisplayName")[0], winreg.QueryValueEx(s, "DisplayVersion")[0]))
					except OSError:
						pass
	return r


def como_esta(que):
	di(que, "| programa:", (sitio / "WinAlquimia.exe").is_file(), "| accesos:", [a.is_file() for a in accesos], "| instaladas:", instaladas(), "| datos:", (sitio / "data/config/mio.txt").is_file())


msi("/i", disco / "antigua.msi")
(sitio / "data/config").mkdir(parents=True, exist_ok=True)
(sitio / "data/config/mio.txt").write_text("no tocar")
como_esta("antigua")
msi("/i", disco / "nueva.msi")
como_esta("nueva")
di("arranca:", subprocess.run([str(sitio / "WinAlquimia.exe"), "--comprobar-arranque"], env=entorno).returncode)
di(".alquimia:", os.popen("cmd /c assoc .alquimia & cmd /c ftype alquimia.File 2>nul & reg query HKCU\\Software\\Classes\\.alquimia /s").read())
msi("/x", disco / "nueva.msi")
como_esta("quitada")
