# Pone un Windows entero en el segundo disco, lo estropea como se estropean de verdad y lo repara con la sección de rescate.
# «corre rescatar mbr» lo hace con un disco MBR, y «corre rescatar romper» lo deja estropeado, para repararlo desde el Windows PE.
# Con «rapido» detrás se salta el almacén de componentes, que tarda un cuarto de hora y no depende del tipo de disco. Después hay que arrancar la máquina solo con ese disco para comprobar que entra.
import subprocess

from app.services import imagen, mantenimiento, rescate
from app.services.receta import Instalacion


def corre(*x):
	r = subprocess.run(list(x), capture_output=True)
	return r.returncode, (r.stdout + r.stderr).decode("oem", "replace").strip()[-300:]


def ensenando(texto, desde, leer=mantenimiento.leer_cbs):
	"""Lo que apunta SFC, tal cual, para ver si se entiende bien."""
	di("SFC, desde", desde, *[x for x in texto.splitlines() if "[SR]" in x and not any(k in x for k in ("erifying", "eginning", "erify complete"))][-12:], *[x for x in texto.splitlines() if "notepad" in x.lower()][:6], sep="\n")
	return leer(texto, desde)


mantenimiento.leer_cbs = ensenando
iso_ = con_archivo("sources/install.wim")[0]
d = next(x for x in discos.listar() if not x.sistema)
if not rescate.instalados():
	hazlo("portatil", {"donde": "disco", "disco": d.firma, "portatil": False, "gpt": "mbr" not in sys.argv}, Receta(nombre="Roto", origen=str(iso_), indice=6, edicion="Windows 11 Pro", instalacion=Instalacion(activa=True, cuenta="Prueba", entrar_solo=True)))
hay = rescate.instalados()
di("encontrados:", hay, "sin terminar:", [rescate.sin_terminar(Path(w.letra + "/")) for w in hay], [rescate.particiones(w.disco) for w in hay])
w = hay[0]
raiz = Path(w.letra + "\\")

# Estropear: archivos de Windows, el arranque entero y el modo seguro
nota = raiz / "Windows/System32/notepad.exe"
di(corre("takeown", "/f", str(nota)), corre("icacls", str(nota), "/grant", "*S-1-5-32-544:F"))
nota.unlink()
nota.write_bytes(b"roto")
p = rescate.de_arranque(w.disco)
di("arranque en", p)
with rescate.ConLetra(p, Path("C:/b")) as e:
	di("había", [x.name for x in e.iterdir()])
	for x in ("EFI", "Boot"):
		di(corre("cmd", "/c", f"attrib -r -s -h {e}{x}\\* /s /d & rmdir /s /q {e}{x}"))
	di("queda", [x.name for x in e.iterdir()])
di("letras después de prestar una:", discos._letras())
if "romper" in sys.argv:
	raise SystemExit("Estropeado y sin reparar")

datos = {"letra": w.letra, "marca": rescate.marca(w.letra), "iso": ""}
hazlo("rescate", datos | {"marca": [1, 2, 3], "elegidas": ["disco"]})                       # otro disco: tiene que negarse
hazlo("rescate", datos | {"elegidas": ["seguro"]})                                         # sin arranque: tiene que decirlo
hazlo("rescate", datos | {"elegidas": [t.id for t in rescate.TAREAS if "rapido" not in sys.argv or t.id != "componentes"], "iso": str(iso_)})
di("notepad:", nota.stat().st_size, "carpetas de trabajo olvidadas:", [x.name for x in raiz.glob("WinAlquimia_*")])

# Y ahora el modo seguro de verdad
with rescate.ConLetra(p, Path("C:/b")) as e:
	bcd = next(x for x in (e / "EFI/Microsoft/Boot/BCD", e / "Boot/BCD") if x.is_file())
	di(corre("bcdedit", "/store", str(bcd), "/set", "{default}", "safeboot", "minimal"))
hazlo("rescate", datos | {"elegidas": ["seguro"]})
with rescate.ConLetra(p, Path("C:/b")) as e:
	di(corre("bcdedit", "/store", str(bcd), "/enum", "{default}"))
di("letras al final:", discos._letras())
