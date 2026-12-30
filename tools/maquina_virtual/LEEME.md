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
- `corre cuidar`: estropea Windows a propósito y lo repara, lo limpia, cambia lo que arranca, pausa las actualizaciones y hace y devuelve una copia. Tarda.
- `corre rescatar`: pone un Windows en el segundo disco, le quita el arranque y lo repara. `corre rescatar mbr`, con un disco MBR. Al acabar, arranca la máquina solo con ese disco. `corre rescatar romper` lo deja estropeado, para repararlo desde el Windows PE, y `rapido` se salta el almacén de componentes.
- `corre bitlocker`: cifra el Windows del segundo disco, lo cierra y lo abre con la clave de recuperación.
- `corre imagen`: copia completa del Windows en marcha.
- `corre arranque`: Windows PE y disco virtual en el menú de arranque.
- `corre quitar`: los quita.
- `corre primero`: comprueba lo que hizo el primer inicio.
- `corre instalador`: instala una versión, pone otra encima y la quita. Lleva dentro los MSI de `build`.
- `corre actualizar`: actualiza la aplicación de principio a fin contra un servidor dentro de la máquina. Se lanza sin administrador. Necesita `versiones.iso`, que hace `hacer_versiones.py`.
- `corre varias`: crea una ISO con varias ediciones y la graba en un disco virtual.
- `corre sitio`: comprueba si el Windows de la máquina se puede actualizar con una ISO. Déjalo para el final.

Las máquinas no tienen TPM. Si vas a instalar a mano desde una ISO de la aplicación, crea la ISO con «Instalar en equipos que no cumplen los requisitos». `corre sitio` ya se ocupa él solo.

Los nombres de los guiones van sin guion bajo: el teclado de `maquina.py` no sabe escribirlo.

Los guiones se niegan a funcionar fuera de VMware. El resultado sale en `maquinas/NOMBRE/serie.txt` según se va haciendo, y queda en `C:\resultado.txt` o, sin administrador, en `C:\b\resultado_usuario.txt`.

Para las máquinas al terminar y borra las que no necesites: ocupan mucho, y si llevan tu NVDA, llevan tus datos.
