# Necesita, además del banco, la ISO de Windows y la de un Windows PE hecho con la aplicación. Deja dos entradas nuevas en el menú de arranque.
windows = next(x for y in ("sources/install.wim", "sources/install.esd") for x in con_archivo(y))
pe = [x for x in con_archivo("sources/boot.wim") if x != windows]
if pe:
	hazlo("arranque_poner", {"origen": str(pe[0]), "nombre": "Rescate"})
r = Receta(nombre="Virtual", origen=str(windows), indice=6, edicion="Windows 11 Pro")
r.instalacion.activa, r.instalacion.cuenta = True, "Prueba"
datos = {"donde": "vhd", "archivo": "C:/b/virtual.vhdx", "gpt": True, "portatil": False, "aplicar_receta": False, "menu_arranque": True}
hazlo("portatil", {**datos, "gigas": 500}, r)          # tiene que negarse: no cabe
hazlo("portatil", {**datos, "gigas": 32}, r)
di(tareas.entradas())
