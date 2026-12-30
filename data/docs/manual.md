# WinAlquimia: manual

WinAlquimia trabaja con la ISO oficial de Windows 11. Con ella puedes:

- Crear otra ISO a tu gusto, sin lo que no quieres y con lo que echas en falta.
- Instalar Windows oyendo NVDA con tu voz y tu configuración, o el Narrador, desde la primera pantalla.
- Grabarla en un USB o en un disco.
- Hacer un Windows portátil, que llevas en un disco externo y arranca en cualquier equipo.
- Hacer un Windows PE: un Windows pequeño con escritorio, Explorador, tus programas y tu lector de pantalla, para rescatar equipos desde un USB.
- Aplicar los mismos cambios al Windows que ya tienes instalado, y deshacerlos.

La ISO original no se modifica nunca.

## Lo más rápido

1. En «Windows de partida», pulsa «Elegir ISO» y elige la edición que corresponde a tu licencia. Si no tienes la ISO, en «Este Windows» hay una acción que abre la página de Microsoft.
2. Abre el menú Perfiles y elige Limpio, Ligero o Mínimo.
3. En «Lector de pantalla», pulsa «Usar mi NVDA» y marca que hable durante la instalación.
4. Pulsa F9, elige dónde guardar la ISO y acepta el aviso de Windows que pide permisos de administrador.
5. En «Grabar en un USB o disco», elige tu USB y pulsa «Borrar el disco y grabar».

Al terminar cada trabajo sale un informe con lo que se ha hecho y, si algo no se ha podido, qué ha sido.

## Moverse

A la izquierda está la lista de secciones y a la derecha la sección elegida. F6 o Intro entran en la sección, y F6 vuelve a la lista. Control y H explica el control en el que estás.

En las listas, Espacio marca o desmarca. Con Tabulador llegas a la explicación: para qué sirve lo que tienes enfocado y qué pierdes si lo quitas. Lo que tiene riesgos lleva «Con aviso».

## Los perfiles

- Limpio: Windows completo, sin propaganda ni programas de regalo y con la telemetría al mínimo.
- Ligero: lo anterior y además fuera lo que casi nadie usa.
- Mínimo: todo lo que se puede quitar sin romper Windows.

Ninguno quita las voces, el reconocimiento de texto ni nada que necesite un lector de pantalla. Después de elegir uno puedes cambiar lo que quieras.

## Analizar a fondo

El catálogo tiene lo más conocido. Si quieres poder tocar todo, elige la edición y pulsa «Analizar a fondo»: se abre la imagen y sale la lista completa de lo que trae esa versión. Lo que no está en el catálogo aparece al final de cada lista con su nombre técnico. Solo hace falta una vez por versión.

## Programas que se instalan

Marca los que quieras en la lista. Se descargan con winget, el instalador oficial de Microsoft, la primera vez que entras en el Windows nuevo, así que hará falta Internet. Si falta alguno, en «Añadir» puedes escribir cualquier otro identificador de winget.

## Añadir cosas

- Carpeta de controladores: se buscan en ella y en las de dentro. Marca también «en el instalador» si el instalador no ve tu disco o tu wifi.
- Actualización: archivos msu o cab del catálogo de Microsoft.
- Programa que se instala solo: se copia dentro de la ISO y se instala la primera vez que entras.
- Archivo o carpeta: se copia al disco C del nuevo Windows.
- Archivo de registro: tus propios ajustes en un archivo reg.
- Guion: un archivo cmd, bat o ps1 tuyo, que se ejecuta en el primer inicio.

Lo que pase en el primer inicio queda escrito en C:\WinAlquimia\primer_inicio.log. Cuando todo esté instalado puedes borrar la carpeta C:\WinAlquimia.

## Lector de pantalla

«Usar mi NVDA» copia el que tienes instalado: voz, velocidad, gestos, diccionarios, perfiles y los complementos que dejes marcados. También puedes elegir la carpeta de una copia portátil. Tu NVDA no se cambia.

No se copian las conexiones de NVDA Remoto con sus claves, ni la tarjeta de sonido elegida, ni la pantalla apagada: son de este equipo y en otro darían problemas.

- NVDA habla durante la instalación: arranca en la primera pantalla del instalador. Solo lleva el complemento que da la voz.
- En el Windows nuevo, NVDA se abre en la pantalla de inicio de sesión y al entrar en la cuenta principal. En la segunda cuenta hay que abrirlo con Control, Alt y N.
- El Narrador habla durante la instalación: si has elegido NVDA, el Narrador no se abre.

Si no oyes nada, el instalador no tiene el controlador de tu tarjeta de sonido. Prueba con unos auriculares o un altavoz USB, o añade el controlador marcando «en el instalador».

La licencia de una voz o un complemento de pago puede ir en la copia. No compartas una ISO que lleve tu NVDA.

## Instalación automática

Si marcas «Contestar por mí», el instalador usa los datos que pongas y pregunta el resto. Con un nombre de cuenta se crea una cuenta local, sin cuenta de Microsoft.

«Borrar entero el disco 0» hace que la instalación no pregunte nada sobre discos. Es peligroso: en cualquier equipo donde arranques esa ISO se perderá todo lo que tenga el primer disco. Úsalo solo en equipos vacíos. Con «Gigas para Windows», lo que sobre del disco queda como unidad D.

La contraseña de la cuenta, la de la wifi y la clave de producto quedan dentro de la ISO. No la compartas si las has puesto.

Si no pones clave de producto, Windows se instala sin preguntarla. Se activa solo si el equipo ya tenía licencia de esa edición; si no, tendrás que activarlo después.

El nombre del equipo y el de la cuenta tienen que ser distintos.

## Crear la ISO

La ISO de Microsoft espera unos segundos a que pulses una tecla, y solo lo dice en la pantalla. Marca «Quitar el aviso de pulsar una tecla al arrancar» y arrancará directamente. En una máquina virtual, saca entonces la ISO cuando se reinicie por primera vez, o volverá a empezar.

«Arranque con la firma de 2023» es para equipos que ya no aceptan los certificados antiguos del arranque seguro, que caducan en 2026. Si tu equipo arranca bien, no lo marques.

## Grabar en un USB o disco

Sirve para la ISO que acabas de crear, para un Windows PE o para cualquier ISO de Windows 10 u 11. En la lista solo salen los discos externos, y F5 la actualiza. El disco del Windows que estás usando no se puede elegir nunca.

Grabar BORRA el disco entero. Antes se te dice qué contiene y tienes que escribir «borrar».

El arranque ocupa como mucho 32 GB. Con lo que sobre se crea otra unidad para tus archivos. Con «Comprobar lo grabado» se vuelve a leer todo del disco: así se descubren los USB defectuosos.

«Copiar en una unidad sin borrarla» añade los archivos a un USB que ya usas. Si tiene formato FAT32, los equipos con UEFI arrancan de él.

## Windows portátil

Pone un Windows completo en un disco, sin pasar por el instalador. Necesitas un disco externo SSD de 64 GB o más: en un USB corriente funciona, pero va muy lento.

- Para llevarlo de un equipo a otro: no toca los discos internos del equipo donde arranca, que ni siquiera se ven.
- Para un solo equipo: queda como recién instalado.
- En un disco virtual VHDX: un solo archivo, que arranca desde el menú de tu equipo o en una máquina virtual. Para arrancar desde él, tiene que haber libre en tu disco todo el tamaño que le des. La primera vez Windows puede reiniciarse: vuelve a elegirlo en el menú.

La primera vez que arranca tarda unos minutos y se prepara para ese equipo. Lleva tus cuentas, tus programas y NVDA, como la ISO.

## Windows PE con escritorio

Es un Windows que arranca desde un USB y funciona en la memoria, sin instalar nada. Sirve para sacar archivos de un equipo que no arranca, preparar discos o instalar Windows. Se construye con tu ISO: no hay que descargar nada ni hacen falta permisos.

Al arrancar habla tu lector de pantalla y aparece el escritorio de WinAlquimia, con dos listas: los programas y las ventanas abiertas. Trae Explorador de archivos, Bloc de notas, símbolo del sistema, administrador de tareas, editor del registro y WinAlquimia completa. Control, Alt y D vuelve siempre al escritorio. En los menús están la wifi, el volumen y apagar.

Puedes añadirle programas portátiles, archivos y controladores. «Los controladores de este equipo» mete los de red, sonido y discos. Además, si pones programas portátiles en una carpeta llamada Programas de cualquier USB, también salen en la lista.

El Windows PE tiene límites de Microsoft: se reinicia solo a los tres días, lo que cambies se pierde al apagar y no funciona ningún programa de la Tienda.

## Imágenes de Windows

Para trabajar con archivos WIM y ESD: sacar una edición, quitarla, partir una imagen para que quepa en FAT32, juntarla, extraer archivos o comprobarla. También hace una copia completa de una unidad con Windows, aunque esté en marcha, y la devuelve a un disco.

## Este Windows

- Aplicar la receta: hace los cambios en el Windows que estás usando. Antes crea un punto de restauración y apunta cómo estaba cada ajuste.
- Deshacer cambios: devuelve ajustes y servicios a como estaban. Las aplicaciones quitadas y las órdenes que ejecuta algún ajuste no vuelven solas; el informe te dice cuáles.
- Guardar los controladores: para tenerlos después de formatear.
- Windows PE en el menú de arranque: un sistema de rescate dentro del propio disco, sin USB.

Las actualizaciones grandes de Windows devuelven algunas cosas. Guarda la receta y vuelve a aplicarla cuando pase.

## Recetas

Una receta guarda todo lo elegido en un archivo pequeño, sin las contraseñas. Sirve para repetir el trabajo con la próxima versión de Windows o para pasársela a otra persona. Ojo: la clave de producto sí se guarda; bórrala antes de compartir la receta.

## Sin ventanas

Para crear una ISO desde la consola o una tarea programada, abre un símbolo del sistema como administrador y escribe:

WinAlquimia.exe --crear "C:\recetas\mia.alquimia" --destino "D:\Windows.iso" --trabajo "D:\trabajo"

## Cuánto tarda y qué necesita

Para crear una ISO hacen falta unos 40 GB libres en un disco NTFS y entre media hora y dos horas; si desmarcas «Limpiar» y «Comprimir», bastante menos. Un Windows PE se crea en uno o dos minutos. Se puede cancelar en cualquier momento. Solo si cancelas mientras se escribe en un disco, ese disco queda a medias y hay que volver a grabarlo.

Prueba tu ISO en una máquina virtual antes de usarla en un equipo de verdad, y haz siempre copia de tus archivos.

## Si algo falla

- «Otro programa tiene abierto el registro de la imagen»: suele ser el antivirus. Repite el trabajo o excluye la carpeta de trabajo.
- Un cambio sale en «No se ha podido hacer»: la ISO vale igual, solo falta ese cambio.
- El USB no arranca: entra en el menú de arranque del equipo, casi siempre con F12, F11, F8 o Escape nada más encender, y elige el USB. Si el equipo dice algo del arranque seguro, prueba con la firma de 2023.
- Los detalles están en Herramientas, Abrir la carpeta de registros.
