# Necesita la ISO original y un segundo disco vacío. Crea una ISO con dos ediciones cambiadas y la graba en ese disco, para arrancar otra máquina con él.
windows = next(x for x in con_archivo("setup.exe") if (x / "sources/install.wim").is_file())
r = Receta(nombre="Varias", origen=str(windows), indice=1, edicion="Windows 11 Home", ediciones=["Windows 11 Home", "Windows 11 Pro"], limpiar=False, comprimir=False, sin_pulsar=True)
for s in ("aplicaciones", "ajustes", "servicios"):
	setattr(r, s, [e.id for e in catalogo.elementos(s) if "limpio" in e.perfiles])
if hazlo("crear", {}, r, "C:/b/varias.iso"):
	from app.services import imagen
	di([(e.nombre, e.indice) for e in imagen.leer(Path("C:/b/varias.iso"))])
	di([(d.numero, d.nombre) for d in discos.listar()])
	d = next(d for d in discos.listar() if not d.sistema)
	hazlo("grabar", {"origen": "C:/b/varias.iso", "modo": "borrar", "disco": d.firma, "carpeta": "", "gpt": True, "resto": "", "comprobar": True, "firma2023": False})
