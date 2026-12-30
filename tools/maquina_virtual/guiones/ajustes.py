# Aplica al Windows en marcha casi todo el catálogo, comprueba valor por valor que ha quedado puesto, lo deshace y comprueba que ha vuelto.
# Entre medias hace como si una actualización de Windows hubiera devuelto algunas cosas, y mira que se detecten.
from app.services import devueltos, tareas_programadas

FUERA = ("explorador_descargas", "avisar_descarga", "escritorio_remoto", "sin_reinicio_error")


def estado():
	r, abrir = {}, vivo.abrir_vivo(vivo.mi_sid())
	for a in catalogo.elementos("ajustes"):
		for c in a.datos["registro"]:
			raiz, base = abrir(c["colmena"])
			r[c["colmena"], c["clave"], c["valor"]] = vivo._leer(raiz, vivo.rw._une(base, c["clave"]), c["valor"])
	return r


def activas():
	e = {k.lower(): v for k, v in tareas_programadas.listar().items()}
	return {q for _n, p in r.rutas_de_tareas() for q in p if e.get(q.lower())}


antes = estado()
r = Receta(nombre="Viva")
r.ajustes, luego = [], []
for a in catalogo.elementos("ajustes"):
	if a.id not in FUERA:
		(luego if catalogo.incompatibles(a.id) & set(r.ajustes) else r.ajustes).append(a.id)
r.servicios = [s.id for s in catalogo.elementos("servicios")][:6]
r.aplicaciones = [a.id for a in catalogo.elementos("aplicaciones")][:3]
r.componentes = [a.id for a in catalogo.elementos("componentes")][:1]
r.tareas = [t.id for t in catalogo.elementos("tareas")]
for _n, rutas in r.rutas_de_tareas():
	for q in rutas:
		tareas_programadas.cambiar(q, True)
tareas_antes = activas()


def puestos(receta):
	ahora = estado()
	for a in receta.elegidos("ajustes"):
		for c in a.datos["registro"]:
			v = ahora[c["colmena"], c["clave"], c["valor"]]
			if v is None or (v[0] != c["dato"] and str(v[0]).lower() != str(c["dato"]).lower()):
				di("no puesto:", a.id, c["valor"], v, c["dato"])


# Los que no van juntos no caben en la misma receta: se prueban aparte, y se deshacen antes de empezar
while luego:
	otra, quedan = Receta(nombre="Los otros"), []
	for x in luego:
		(quedan if catalogo.incompatibles(x) & set(otra.ajustes) else otra.ajustes).append(x)
	hazlo("vivo", {"sid": vivo.mi_sid(), "restauracion": False}, otra)
	puestos(otra)
	hazlo("deshacer", {"diario": str(vivo.diarios()[0][0])})
	luego = quedan
di("otra vez como al principio:", [k for k, v in estado().items() if v != antes[k]])

# Las carpetas en otra unidad: aquí D es el lector, así que tiene que negarse; y con C, moverlas
orden = catalogo.buscar("ajustes", "carpetas_d").datos["primer_inicio"][0]
for texto, x in (("en un lector:", orden), ("en un disco:", orden.replace("DriveLetter D", "DriveLetter C").replace("'D:'", "'C:'"))):
	try:
		vivo._consola(x)
		di("carpetas", texto, "hecho")
	except OSError as e:
		di("carpetas", texto, str(e)[:200])
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
	di("carpetas:", [winreg.QueryValueEx(k, x) for x in ("Personal", "{374DE290-123F-4565-9164-39C4925E467B}")], Path("C:/", os.environ["USERNAME"], "Documents").is_dir())

hazlo("vivo", {"sid": vivo.mi_sid(), "restauracion": True}, r)
puestos(r)
di("tareas activas antes y después:", len(tareas_antes), len(activas()), sorted(activas()))
di("devuelto sin tocar nada:", [(x.tipo, x.nombre) for x in devueltos.comparar(r, vivo.mi_sid())])
una, ajuste = sorted(tareas_antes)[0], next(a for a in r.elegidos("ajustes") if a.datos["registro"][0]["colmena"] == "SOFTWARE")
tareas_programadas.cambiar(una, True)
c = ajuste.datos["registro"][0]
raiz, base = vivo.abrir_vivo(vivo.mi_sid())(c["colmena"])
with winreg.OpenKey(raiz, vivo.rw._une(base, c["clave"]), 0, winreg.KEY_SET_VALUE) as k:
	winreg.DeleteValue(k, c["valor"])
di("devuelto a mano:", una, ajuste.nombre, "| detectado:", [(x.tipo, x.nombre) for x in devueltos.comparar(r, vivo.mi_sid())])
d = vivo.diarios()
di("diarios", [(p.name, len(x["registro"]), x["claves"], x["sin_vuelta"]) for p, x in d])
hazlo("deshacer", {"diario": str(d[0][0])})
fin = estado()
di("no devueltos:", [(k, antes[k], fin[k]) for k in antes if antes[k] != fin[k]])
di("tareas que no han vuelto:", sorted(tareas_antes - activas()))
