# Cifra con BitLocker el Windows del segundo disco (después de «corre rescatar»), lo cierra y lo abre con la clave de recuperación.
# «corre bitlocker cerrado» lo deja cerrado, para probar a abrirlo desde el Windows PE. La clave sale en serie.txt.
import re
import subprocess

from app.services import rescate


def bde(*x):
	r = subprocess.run(["manage-bde.exe", *x], capture_output=True)
	return r.returncode, r.stdout.decode("oem", "replace")


w = rescate.instalados()[0]
if not w.bloqueada and not re.search(r"\d{6}(?:-\d{6}){7}", bde("-protectors", "-get", w.letra)[1]):
	di(bde("-on", w.letra, "-RecoveryPassword", "-UsedSpaceOnly", "-SkipHardwareTest"))
	for _ in range(200):
		if re.search(r"100[,.]0", bde("-status", w.letra)[1]):
			break
		time.sleep(3)
clave = re.search(r"\d{6}(?:-\d{6}){7}", bde("-protectors", "-get", w.letra)[1])[0]
di("clave", clave)
di(bde("-lock", w.letra, "-ForceDismount")[0])
if "cerrado" not in sys.argv:
	di("cerrada:", rescate.instalados())
	otra = clave[:-6] + ("000011" if clave[-6:] != "000011" else "000022")
	hazlo("desbloquear", {"letra": w.letra, "clave": otra})                               # bien escrita, pero de otro disco
	di("sigue cerrada:", rescate.instalados()[0].bloqueada)
	hazlo("desbloquear", {"letra": w.letra, "clave": rescate.normalizar(clave.replace("-", " "))})
	di("abierta:", rescate.instalados())
	hazlo("rescate", {"letra": w.letra, "marca": rescate.marca(w.letra), "iso": "", "elegidas": ["disco", "arranque"]})
