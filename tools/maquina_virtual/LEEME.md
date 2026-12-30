# Probar en una máquina virtual

Aquí se prueba lo que borra discos, cambia el arranque o toca Windows. Hace falta VMware Workstation y una ISO de Windows 11. Las máquinas van sin ventana, sin red y sin sonido, y quedan en `maquinas/`, que no se sube.

```
python tools\maquina_virtual\hacer_banco.py
python tools\maquina_virtual\maquina.py crear prueba --iso maquinas\banco.iso --iso windows.iso --disco 100
python tools\maquina_virtual\maquina.py arrancar prueba
python tools\maquina_virtual\maquina.py foto prueba foto.png tab:2 k:intro z:3
python tools\maquina_virtual\maquina.py parar prueba
```

Para instalar Windows en ella, usa una ISO de la aplicación con instalación automática. En el Windows de la máquina, abre una consola de administrador, cambia a la unidad del banco y escribe uno de estos:

- `corre ajustes`: aplica casi todo el catálogo, lo comprueba y lo deshace.
- `corre imagen`: copia completa del Windows en marcha.
- `corre arranque`: Windows PE y disco virtual en el menú de arranque.
- `corre quitar`: los quita.

Los guiones se niegan a funcionar fuera de VMware. El resultado queda en `C:\resultado.txt`.

Para las máquinas al terminar y borra las que no necesites: ocupan mucho, y si llevan tu NVDA, llevan tus datos.
