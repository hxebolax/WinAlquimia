# Mira cómo ha quedado un Windows recién instalado con una receta que desactiva tareas: tiene que estar hecho todo lo del primer inicio.
from app.services import tareas_programadas

estado = tareas_programadas.listar()
r = Receta(tareas=[t.id for t in catalogo.elementos("tareas")])
di("tareas que hay:", len(estado), "| del catálogo, desactivadas y activas:", *[sum(1 for _n, p in r.rutas_de_tareas() for q in p if estado.get(q) is v) for v in (False, True)])
di("siguen activas:", [q for _n, p in r.rutas_de_tareas() for q in p if estado.get(q)])
di(Path("C:/WinAlquimia/primer_inicio.log").read_text("utf-8", "replace")[-3000:])
