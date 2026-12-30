# Quita del menú de arranque lo que puso «arranque» y enseña cómo queda.
hazlo("arranque_quitar", {})
di(tareas.entradas())
di(os.popen("bcdedit /enum").read())
