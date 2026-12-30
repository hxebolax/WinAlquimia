# Aplica al Windows en marcha casi todo el catálogo, comprueba valor por valor que ha quedado puesto, lo deshace y comprueba que ha vuelto.
FUERA = ("explorador_descargas", "avisar_descarga", "escritorio_remoto", "sin_reinicio_error")


def estado():
	r, abrir = {}, vivo.abrir_vivo(vivo.mi_sid())
	for a in catalogo.elementos("ajustes"):
		for c in a.datos["registro"]:
			raiz, base = abrir(c["colmena"])
			r[c["colmena"], c["clave"], c["valor"]] = vivo._leer(raiz, vivo.rw._une(base, c["clave"]), c["valor"])
	return r


antes = estado()
r = Receta(nombre="Viva")
r.ajustes = [a.id for a in catalogo.elementos("ajustes") if not a.id.startswith("dns_") and a.id not in FUERA]
r.servicios = [s.id for s in catalogo.elementos("servicios")][:6]
r.aplicaciones = [a.id for a in catalogo.elementos("aplicaciones")][:3]
r.componentes = [a.id for a in catalogo.elementos("componentes")][:1]
hazlo("vivo", {"sid": vivo.mi_sid(), "restauracion": True}, r)
ahora = estado()
for a in r.elegidos("ajustes"):
	for c in a.datos["registro"]:
		v = ahora[c["colmena"], c["clave"], c["valor"]]
		if v is None or (v[0] != c["dato"] and str(v[0]).lower() != str(c["dato"]).lower()):
			di("no puesto:", a.id, c["valor"], v, c["dato"])
d = vivo.diarios()
di("diarios", [(p.name, len(x["registro"]), x["claves"], x["sin_vuelta"]) for p, x in d])
hazlo("deshacer", {"diario": str(d[0][0])})
fin = estado()
di("no devueltos:", [(k, antes[k], fin[k]) for k in antes if antes[k] != fin[k]])
