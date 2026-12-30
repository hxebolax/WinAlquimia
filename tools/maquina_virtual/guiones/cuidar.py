# Reparar, limpiar, lo que arranca, pausar, programas, copia e informe, en el Windows en marcha. Antes se estropean cosas a propósito.
import shutil
import subprocess

from app.services import copia, equipo, inicio, mantenimiento, permisos, programas

SID = vivo.mi_sid()


def corre(*x):
	r = subprocess.run(list(x), capture_output=True)
	return r.returncode, (r.stdout + r.stderr).decode("oem", "replace").strip()[-200:]


# Los valores de fábrica que lleva escritos el programa, contra los de este Windows recién instalado
raiz, base = vivo.abrir_vivo(SID)("SYSTEM")
for n, quiero in mantenimiento.IMPRESCINDIBLES.items():
	v = vivo._leer(raiz, rf"{base}\Services\{n}", "Start")
	if not v or v[0] != quiero:
		di("servicio distinto de fábrica:", n, v, quiero)

# Estropear: servicios apagados, archivos de sobra, un archivo de Windows cambiado
for n in ("BITS", "InstallService", "WlanSvc"):
	di("apagar", n, corre("reg", "add", rf"HKLM\SYSTEM\CurrentControlSet\Services\{n}", "/v", "Start", "/t", "REG_DWORD", "/d", "4", "/f"))
viejo = Path("C:/Windows.old/Windows/System32")
if os.path.lexists("C:/Windows.old"):                          # de una pasada anterior
	permisos.borrar(Path("C:/Windows.old"))
viejo.mkdir(parents=True, exist_ok=True)
(viejo / "x.dll").write_bytes(bytes(60_000_000))
import _winapi  # noqa: E402

Path("C:/no_tocar").mkdir(exist_ok=True)
Path("C:/no_tocar/mio.txt").write_text("mío")
_winapi.CreateJunction("C:/no_tocar", "C:/Windows.old/enlace")
di("dueño de Windows.old", corre("icacls", "C:\\Windows.old", "/setowner", "NT SERVICE\\TrustedInstaller", "/t", "/l"), corre("icacls", "C:\\Windows.old", "/inheritance:r"))
temp = Path(os.environ["TEMP"])
(temp / "reciente.tmp").write_text("x")
Path("C:/Windows/System32/spool/PRINTERS/00002.SPL").write_bytes(b"x")
Path("C:/Windows/SoftwareDistribution/Download").mkdir(parents=True, exist_ok=True)
Path("C:/Windows/SoftwareDistribution/Download/prueba.cab").write_bytes(bytes(1000))
dll = Path("C:/Windows/System32/notepad.exe")
di("cambiar notepad", corre("takeown", "/f", str(dll)), corre("icacls", str(dll), "/grant", "*S-1-5-32-544:F"))
dll.unlink()
dll.write_bytes(b"roto")
di("tamaños", mantenimiento.tamanos(str(temp), SID))

# «corre cuidar rapido» se salta las tres que tardan minutos
todas = [t.id for t in mantenimiento.TAREAS if "rapido" not in sys.argv or t.id not in ("componentes", "archivos", "almacen")]
inicio_t = time.time()
hazlo("reparar", {"elegidas": todas, "sid": SID, "temporal": str(temp)})
di("ha tardado", round(time.time() - inicio_t))
di("notepad:", dll.stat().st_size, "| Windows.old:", Path("C:/Windows.old").exists(), "| lo del enlace:", Path("C:/no_tocar/mio.txt").exists(), "| reciente:", (temp / "reciente.tmp").exists(),
   "| cola:", list(Path("C:/Windows/System32/spool/PRINTERS").iterdir()), "| descargado:", Path("C:/Windows/SoftwareDistribution/Download/prueba.cab").exists())
di("servicios:", {n: vivo._leer(raiz, rf"{base}\Services\{n}", "Start")[0] for n in ("BITS", "InstallService", "WlanSvc")}, {n: mantenimiento.corriendo(n) for n in ("wuauserv", "CryptSvc", "Audiosrv", "Spooler", "WSearch", "EventLog")})
di("catroot2 y SoftwareDistribution:", Path("C:/Windows/System32/catroot2").exists(), [p.name for p in Path("C:/Windows").glob("SoftwareDistribution*")], [p.name for p in Path("C:/Windows/System32").glob("catroot2*")])
di("fsutil:", corre("fsutil", "dirty", "query", "C:"))

# Lo que arranca
corre("reg", "add", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "Prueba", "/d", "notepad.exe", "/f")
corre("reg", "add", r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "PruebaTodos", "/d", "notepad.exe", "/f")
hay = inicio.listar()
di("arrancan:", [(e.nombre, e.activa, e.de, e.tienda) for e in hay])
cambios = [{"nombre": e.nombre, "colmena": e.colmena, "clave": e.clave, "valor": e.valor, "tienda": e.tienda, "activar": False} for e in hay]
hazlo("inicio", {"sid": SID, "cambios": cambios})
di("siguen activos:", [e.nombre for e in inicio.listar() if e.activa])
hazlo("deshacer", {"diario": str(vivo.diarios()[0][0])})
di("han vuelto todos:", [e.activa for e in inicio.listar()] == [e.activa for e in hay])

# Pausar
hazlo("pausar", {"dias": 35})
di("pausadas hasta", mantenimiento.pausadas_hasta())
hazlo("pausar", {"dias": 0})
di("y ahora", repr(mantenimiento.pausadas_hasta()))
hazlo("pausar", {"dias": 7})

# Copia y devolución
rutas = copia.rutas()
doc = Path(rutas["documentos"])
larga = doc / ("a" * 100) / ("b" * 100) / ("c" * 60)
os.makedirs("\\\\?\\" + str(larga), exist_ok=True)
with open("\\\\?\\" + str(larga / "ñandú.txt"), "w") as f:
	f.write("largo")
(doc / "normal.txt").write_text("hola")
di("partes", copia.partes())
hazlo("copia", {"destino": "C:/copia", "elegidas": [p for p, _b in copia.partes()], "rutas": rutas, "marcadores": copia.marcadores()})
di("índice", copia.leer(Path("C:/copia")))
shutil.rmtree("\\\\?\\" + str(doc), ignore_errors=True)
hazlo("copia_devolver", {"origen": "C:/copia", "elegidas": copia.leer(Path("C:/copia"))[1], "rutas": rutas})
di("vuelto:", (doc / "normal.txt").exists(), os.path.exists("\\\\?\\" + str(larga / "ñandú.txt")))

# Mirar
di(equipo.informe())
e = equipo.estado(SID)
di("estado:", len(e), sum(v[0] for v in e.values()), sorted(k[1] for k, v in e.items() if v[0] and k[0] == "ajustes"))
rec, faltan = equipo.receta()
di("receta:", rec.resumen()[:1500], faltan)
try:
	di("programas:", programas.en_este_equipo())
except programas.SinWinget as x:
	di("programas:", x)
