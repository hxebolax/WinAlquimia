# Copia completa del Windows en marcha, y comprobarla. Con el disco cargado puede tardar media hora.
hazlo("imagen", {"que": "capturar", "archivo": "C:/", "destino": "C:/b/copia.wim", "nombre": "Mi copia"})
hazlo("imagen", {"que": "verificar", "archivo": "C:/b/copia.wim"})
