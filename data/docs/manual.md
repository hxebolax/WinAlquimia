# Manual de WinAlquimia

WinAlquimia trabaja con la ISO oficial de Windows 11. Con ella puedes:

- Descargar Windows 11 y sus actualizaciones desde los servidores de Microsoft.
- Crear otra ISO a tu gusto, sin lo que no quieres y con lo que echas en falta.
- Instalar Windows oyendo NVDA con tu voz y tu configuración, o el Narrador, desde la primera pantalla.
- Grabarla en un USB o en un disco.
- Hacer un Windows portátil, que llevas en un disco externo y arranca en cualquier equipo.
- Hacer un Windows PE: un Windows pequeño con escritorio, Explorador, tus programas y tu lector de pantalla, para rescatar equipos desde un USB.
- Aplicar los mismos cambios al Windows que ya tienes instalado, deshacerlos y volver a quitar lo que devuelvan las actualizaciones.
- Actualizar el Windows que ya tienes sin perder programas ni archivos.
- Repararlo y limpiarlo, poner al día sus programas y decidir qué arranca con él.
- Reparar un Windows que ya no arranca, oyendo tu lector de pantalla.
- Guardar lo tuyo antes de formatear y devolverlo después.

La ISO original no se modifica nunca.

## Lo más rápido

Para crear tu Windows a medida:

1. Arriba, en «¿Qué quieres hacer hoy?», deja «Crear un Windows a medida».
2. En «Windows de partida», pulsa «Elegir ISO» y elige la edición que corresponde a tu licencia. Si no tienes la ISO, pulsa «Descargarlo de Microsoft».
3. Abre el menú Perfiles y elige Limpio, Ligero o Mínimo.
4. En «Lector de pantalla», pulsa «Usar mi NVDA» y marca que hable durante la instalación.
5. Pulsa F9, elige dónde guardar la ISO y acepta el aviso de Windows que pide permisos de administrador.
6. En «Grabar en un USB o disco», elige tu USB y pulsa «Borrar el disco y grabar».

Para cambiar el Windows que ya tienes, sin ISO ni reinstalar:

1. En «¿Qué quieres hacer hoy?», elige «Cambiar este Windows sin reinstalar».
2. Abre el menú Perfiles y elige uno, o marca lo que quieras en cada sección.
3. En «Resumen y aplicar a este Windows», repasa y pulsa «Aplicar a este Windows».

Al terminar cada trabajo sale un informe con lo que se ha hecho y, si algo no se ha podido, qué ha sido.

## Instalar WinAlquimia

Necesita Windows 10 u 11 de 64 bits, en un equipo Intel o AMD. Se ha probado en Windows 11; en Windows 10, todavía no.

Hay dos formas, y hacen lo mismo:

- El instalador, el archivo que termina en «instalador.msi». Pregunta la carpeta, pone accesos directos en el escritorio y en el menú Inicio, y hace que las recetas se abran con Intro. Instala solo para tu cuenta y no pide permisos de administrador.
- El archivo ZIP. Descomprímelo en una carpeta tuya, por ejemplo en Documentos, y abre WinAlquimia.exe. Sirve también en un USB. No lo pongas en Archivos de programa: ahí no podría guardar tu configuración.

Al abrirlo, Windows puede decir que protegió tu PC porque no conoce el programa. Comprueba que lo has bajado de la página del autor. Después, para abrirlo, elige «Más información» y «Ejecutar de todas formas».

Para quitarlo, en Configuración, Aplicaciones, Aplicaciones instaladas, busca WinAlquimia. Tu configuración y tus recetas se quedan en su carpeta; si no las quieres, bórrala. La copia del ZIP se quita borrando su carpeta.

## Moverse

La ventana tiene tres partes, y Tabulador las recorre en este orden:

1. «¿Qué quieres hacer hoy?»: un desplegable con cinco trabajos. Se cambia con las flechas.
2. La lista de secciones. Solo salen las del trabajo elegido, en el orden en que se usan.
3. La sección elegida.

F6 o Intro entran en la sección, y F6 vuelve a la lista. Alt e Y va a los trabajos y Alt y S a las secciones, estés donde estés.

Control y H explica el control en el que estás. En la lista de secciones, dice para qué sirve la elegida y si el trabajo cambia o no el Windows que estás usando.

### ¿Qué quieres hacer hoy?

- Crear un Windows a medida: preparas una ISO, un USB o un disco para instalar o llevarte un Windows a tu gusto. El Windows que estás usando no se cambia.
- Cambiar este Windows sin reinstalar: quitas aplicaciones y cambias ajustes en el Windows que estás usando ahora. No hace falta ninguna ISO, y no se toca nada hasta que lo aplicas en la última sección.
- Reparar y cuidar este Windows: arreglar lo que va mal, limpiar, poner al día los programas, elegir lo que arranca y hacer copia de lo tuyo.
- Arreglar un equipo que no arranca: reparar un Windows que ya no entra, y crear el USB de rescate.
- Descargar, grabar y trabajar con imágenes: herramientas sueltas para ISO, USB y archivos WIM.

Algunas secciones salen en varios trabajos porque hacen falta en todos ellos. «Quitar aplicaciones» y «Ajustes», por ejemplo, sirven para una ISO y para el Windows que ya tienes. Lo que marcas es lo mismo en los dos: si lo haces para una ISO, también saldrá marcado en «Cambiar este Windows sin reinstalar». No se hace nada en ninguno hasta que lo aplicas o creas la ISO, y antes siempre se te enseña la lista.

La aplicación se abre con el último trabajo que usaste.

Con Tabulador llegas a la explicación de lo que tienes enfocado: para qué sirve y qué pierdes si lo quitas. Lo que tiene riesgos lleva «Con aviso».

### Las listas

Todas las listas se manejan igual:

- Arriba y abajo cambian de fila.
- Izquierda y derecha recorren las columnas de esa fila.
- Control y un número del 1 al 9 lee esa columna.
- Espacio marca o desmarca, en las que tienen casillas. Control y A lo marca todo; Control, Mayúsculas y A lo desmarca.
- Las letras van a la fila que empieza por ellas.

Al subir y bajar solo se dicen las columnas que se ven. Las demás están detrás, con la flecha derecha. En Opciones eliges cuáles se ven, en qué orden y qué se dice de cada una.

## Crear un Windows a medida

Aquí preparas un Windows 11 a tu gusto. Las secciones van en orden: eliges el Windows de partida, marcas lo que quitas y lo que añades, y al final creas la ISO y la grabas. No hace falta pasar por todas. El Windows que estás usando no se cambia.

### Windows de partida

Elige la ISO, o una carpeta con sus archivos, y después la edición con las flechas. Tiene que ser la de tu licencia.

#### Varias ediciones en la misma ISO

Marca con Espacio las que quieras llevar. A todas se les hacen los mismos cambios, y el instalador preguntará cuál poner. Cada edición alarga el trabajo. Si no marcas ninguna, la ISO lleva solo la elegida.

#### Analizar a fondo

El catálogo tiene lo más conocido. Si quieres poder tocar todo, elige la edición y pulsa «Analizar a fondo»: se abre la imagen y sale la lista completa de lo que trae esa versión. Lo que no está en el catálogo aparece al final de cada lista con su nombre técnico. Solo hace falta una vez por versión.

### Descargar Windows 11

1. Elige el idioma y pulsa «Buscar en Microsoft». No se conecta con nada hasta que lo pulsas.
2. En la lista, elige la versión y el procesador. Casi todos los equipos son «Intel o AMD».
3. Pulsa «Descargar y crear la ISO» y di dónde guardarla.

Se descarga de los servidores de Microsoft, se comprueba que ha llegado sin ningún cambio y se crea una ISO que arranca. Si se corta, al repetirlo sigue por donde iba. Si dejas marcado «Usarla después como Windows de partida», queda elegida en esa sección.

«Comprobar una ISO» sirve para una que ya tengas: dice si es idéntica a una de las que publica Microsoft. Las creadas por WinAlquimia no lo son, porque se crean en tu equipo.

### Los perfiles

- Limpio: Windows completo, sin propaganda ni programas de regalo y con la telemetría al mínimo.
- Ligero: lo anterior y además fuera lo que casi nadie usa.
- Mínimo: todo lo que se puede quitar sin romper Windows.

Ninguno quita las voces, el reconocimiento de texto ni nada que necesite un lector de pantalla. Después de elegir uno puedes cambiar lo que quieras.

### Qué se quita y qué se cambia

- Quitar aplicaciones: las que Windows trae puestas.
- Quitar componentes: partes de Windows. No vuelven solas y algunas cuesta recuperarlas, así que lee la explicación.
- Características de Windows: partes opcionales que se activan o se quitan.
- Servicios: programas que Windows deja siempre en marcha.
- Tareas programadas: trabajos que Windows hace por su cuenta, casi todos para enviar datos de uso o enseñar propaganda. Se desactivan una a una y no se borran.
- Ajustes: privacidad, inteligencia artificial, menú Inicio, Explorador, red, energía, accesibilidad y actualizaciones.

#### Buscar y elegir por categorías

Estas secciones, y también «Programas que se instalan», se manejan igual:

- En «Buscar», escribe una o varias palabras y la lista se queda con lo que coincide. Da igual poner los acentos o no.
- En «Categoría» eliges ver una sola. Al lado de cada una pone cuántos tiene y cuántos llevas marcados.
- «Solo lo marcado», dentro de «Categoría», enseña lo que has elegido hasta ahora, de todas las categorías. Si ahí desmarcas algo por error, sigue en la lista para volver a marcarlo hasta que cambies de categoría.
- «Marcar todo» y «Desmarcar todo» actúan solo sobre lo que se ve en la lista.
- La explicación termina diciendo cómo está eso en el equipo que usas ahora: si ya está puesto, si la aplicación está instalada o si el servicio está desactivado. Tarda unos segundos en salir. También hay una columna, «En este equipo», que puedes hacer visible en Opciones.

Hay ajustes que no van juntos, como dos servidores DNS distintos. Al marcar uno se desmarca el otro, y se te dice.

#### Aplicaciones de otras empresas y del fabricante

En «Quitar aplicaciones» hay categorías para las que traen puestas muchos equipos nuevos: juegos de promoción, redes sociales y las de HP, Lenovo, Dell, ASUS, Acer, MSI, Samsung y LG. Sirven sobre todo en «Cambiar este Windows sin reinstalar», porque la ISO original de Microsoft no las lleva. Las del fabricante no las marca ningún perfil: alguna sirve para actualizar la BIOS o cuidar la batería.

### Programas que se instalan

Hay más de 450, repartidos en 26 categorías: accesibilidad, navegadores, oficina, música, programación, juegos y muchas más. Elige una en «Categoría», marca los que quieras y pasa a otra: lo marcado se conserva. Con «Solo lo marcado» repasas todos los que llevas.

Se descargan con winget, el instalador oficial de Microsoft, la primera vez que entras en el Windows nuevo, así que hará falta Internet.

- «Marcar los de este equipo» mira qué programas tienes instalados ahora y marca los mismos. Los que no estén en el catálogo se pueden añadir también.
- Si falta alguno, en «Añadir» puedes escribir cualquier otro identificador de winget.
- Los que llevan «Con aviso» abren una ventana al instalarse o tienen alguna particularidad. Spotify, por ejemplo, no se puede instalar con permisos de administrador, y se pone solo la siguiente vez que inicias sesión.
- Los programas de pago necesitan su licencia.

### Idiomas y herramientas de Microsoft

Aquí están otros idiomas para los menús de Windows, con su voz, y las herramientas de administración remota, que se llaman RSAT y sirven para manejar servidores y dominios. También se descargan de Microsoft la primera vez que entras, y pueden tardar bastante. Las de administración remota no se pueden poner en la edición Home.

### Añadir controladores, programas y archivos

- Carpeta de controladores: se buscan en ella y en las de dentro. Marca también «en el instalador» si el instalador no ve tu disco o tu wifi.
- Actualización: archivos msu o cab del catálogo de Microsoft.
- Programa que se instala solo: se copia dentro de la ISO y se instala la primera vez que entras.
- Archivo o carpeta: se copia al disco C del nuevo Windows.
- Archivo de registro: tus propios ajustes en un archivo reg.
- Guion: un archivo cmd, bat o ps1 tuyo, que se ejecuta en el primer inicio.

Lo que pase en el primer inicio queda escrito en C:\WinAlquimia\primer_inicio.log. Cuando todo esté instalado puedes borrar la carpeta C:\WinAlquimia.

### Descargar actualizaciones

Una ISO con las últimas actualizaciones dentro se instala ya al día.

1. En «Qué necesitas» elige la acumulativa, la de .NET u otra cosa. El texto se rellena solo para tu Windows de partida, en inglés, porque el catálogo de Microsoft está en inglés. También puedes escribir un número, como KB5043080.
2. Pulsa «Buscar en Microsoft» y marca con Espacio las que quieras.
3. Pulsa «Descargar las marcadas». Con «Añadirlas a la receta» quedan puestas en tu ISO.

Las que llevan «Preview» en el nombre son versiones de prueba: mejor las otras.

### Lector de pantalla

«Usar mi NVDA» copia el que tienes instalado: voz, velocidad, gestos, diccionarios, perfiles y los complementos que dejes marcados. También puedes elegir la carpeta de una copia portátil. Tu NVDA no se cambia.

No se copian las conexiones de NVDA Remoto con sus claves, ni la tarjeta de sonido elegida, ni la pantalla apagada: son de este equipo y en otro darían problemas.

- NVDA habla durante la instalación: arranca en la primera pantalla del instalador. Solo lleva el complemento que da la voz.
- En el Windows nuevo, NVDA se abre en la pantalla de inicio de sesión y al entrar en la cuenta principal. En la segunda cuenta hay que abrirlo con Control, Alt y N.
- El Narrador habla durante la instalación: si has elegido NVDA, el Narrador no se abre.

Si no oyes nada, el instalador no tiene el controlador de tu tarjeta de sonido. Prueba con unos auriculares o un altavoz USB, o añade el controlador marcando «en el instalador».

La licencia de una voz o un complemento de pago puede ir en la copia. No compartas una ISO que lleve tu NVDA.

### Instalación automática

Si marcas «Contestar por mí», el instalador usa los datos que pongas y pregunta el resto. Con un nombre de cuenta se crea una cuenta local, sin cuenta de Microsoft.

«Borrar entero el disco 0» hace que la instalación no pregunte nada sobre discos. Es peligroso: en cualquier equipo donde arranques esa ISO se perderá todo lo que tenga el primer disco. Úsalo solo en equipos vacíos. Con «Gigas para Windows», lo que sobre del disco queda como unidad D.

La contraseña de la cuenta, la de la wifi y la clave de producto quedan dentro de la ISO. No la compartas si las has puesto.

Si no pones clave de producto, Windows se instala sin preguntarla. Se activa solo si el equipo ya tenía licencia de esa edición; si no, tendrás que activarlo después.

El nombre del equipo y el de la cuenta tienen que ser distintos.

### Resumen y crear la ISO

Aquí se lee todo lo que se va a hacer y, al final, los avisos. Con F9 se empieza desde cualquier sección.

La ISO de Microsoft espera unos segundos a que pulses una tecla, y solo lo dice en la pantalla. Marca «Quitar el aviso de pulsar una tecla al arrancar» y arrancará directamente. En una máquina virtual, saca entonces la ISO cuando se reinicie por primera vez, o volverá a empezar.

«Arranque con la firma de 2023» es para equipos que ya no aceptan los certificados antiguos del arranque seguro. Si tu equipo arranca bien, no lo marques.

### Grabar en un USB o disco

Sirve para la ISO que acabas de crear, para un Windows PE o para cualquier ISO de Windows 10 u 11. En la lista solo salen los discos externos, y F5 la actualiza. El disco del Windows que estás usando no se puede elegir nunca.

Grabar BORRA el disco entero. Antes se te dice qué contiene y tienes que escribir «borrar».

El arranque ocupa como mucho 32 GB. Con lo que sobre se crea otra unidad para tus archivos. Con «Comprobar lo grabado» se vuelve a leer todo del disco: así se descubren los USB defectuosos.

«Copiar en una unidad sin borrarla» añade los archivos a un USB que ya usas. Si tiene formato FAT32, los equipos con UEFI arrancan de él.

### Windows portátil o ya instalado

Pone un Windows completo en un disco, sin pasar por el instalador. Necesitas un disco externo SSD de 64 GB o más: en un USB corriente funciona, pero va muy lento.

- Para llevarlo de un equipo a otro: no toca los discos internos del equipo donde arranca, que ni siquiera se ven.
- Para un solo equipo: queda como recién instalado.
- En un disco virtual VHDX: un solo archivo, que arranca desde el menú de tu equipo o en una máquina virtual. Para arrancar desde él, tiene que haber libre en tu disco todo el tamaño que le des. La primera vez Windows puede reiniciarse: vuelve a elegirlo en el menú. Para quitarlo de ahí, ve a «Menú de arranque de este equipo».

La primera vez que arranca tarda unos minutos y se prepara para ese equipo. Lleva tus cuentas, tus programas y NVDA, como la ISO.

## Cambiar este Windows sin reinstalar

Hace en el Windows que estás usando los mismos cambios que se pueden hacer en una ISO: quitar aplicaciones y componentes, cambiar ajustes, servicios y tareas, e instalar programas. No hace falta ninguna ISO.

Las secciones para elegir son las mismas de «Crear un Windows a medida», y se manejan igual. Los perfiles también valen. No sale lo que solo se puede hacer en una ISO, como quitar Edge, porque en un Windows en marcha se vuelve a instalar solo.

Cuando lo tengas todo marcado, ve a la última sección.

### Resumen y aplicar a este Windows

Es la última sección. Lee todo lo que has marcado y, al final, los avisos. «Aplicar a este Windows» lo hace. Antes crea un punto de restauración y apunta cómo estaba cada cosa.

#### Deshacer cambios

El botón «Deshacer cambios» devuelve los ajustes, los servicios y las tareas a como estaban. Las aplicaciones quitadas y las órdenes que ejecuta algún ajuste no vuelven solas; el informe te dice cuáles.

#### Volver a quitar lo que ha devuelto Windows

Las actualizaciones grandes, una o dos veces al año, suelen poner otra vez aplicaciones y ajustes. Después de una, al abrir WinAlquimia, se compara tu Windows con la última receta que le aplicaste y, si algo ha vuelto, te avisa. También puedes mirarlo cuando quieras con este botón.

Sale una lista con todo marcado. Desmarca lo que quieras dejar y pulsa «Quitar otra vez lo marcado». Los componentes no se pueden comparar. El aviso se quita en Opciones, General.

## Reparar y cuidar este Windows

Para el Windows que estás usando. Cada sección va por su cuenta: entra en la que necesites. Antes de cambiar algo se pregunta siempre.

### Reparar y limpiar este Windows

Una lista con lo que se puede arreglar y lo que se puede borrar. Marca lo que quieras y pulsa «Hacer lo marcado». Se hace una cosa detrás de otra, y si una falla se sigue con las demás. Al final, el informe dice qué ha pasado con cada una.

«Marcar lo recomendado» elige lo que sirve en cualquier equipo y no hace perder nada. Si Windows va mal y no sabes por qué, empieza por ahí.

Lo que se repara:

- Comprobar el disco de Windows.
- Reparar el almacén de componentes y reparar los archivos de Windows. Son las órdenes DISM y SFC. Las dos juntas pueden tardar media hora.
- Devolver los servicios imprescindibles, si algún programa para «acelerar» Windows los apagó.
- Reiniciar Windows Update, cuando las actualizaciones no avanzan.
- Reiniciar la configuración de red, el sonido, la cola de impresión o el índice de búsqueda.
- Poner en hora el reloj, comprobar la base de datos de administración y activar el entorno de recuperación.

Lo que se limpia, con lo que ocupa cada cosa:

- Archivos temporales de más de una semana.
- Actualizaciones ya descargadas y copias para otros equipos.
- Informes de errores y volcados de memoria.
- Versiones viejas de los archivos de Windows.
- El Windows anterior, la carpeta Windows.old. Después ya no se puede volver a él.
- Tu papelera de reciclaje.

Lo que se limpia no va a la papelera: se borra. Al reiniciar el sonido, el lector de pantalla se queda callado unos segundos.

No hay limpiador del registro. No arregla nada y puede estropear programas.

### Programas de este equipo

Los programas que tienes instalados, con la versión nueva si la hay. «Buscar» y «Enseñar» acortan la lista. Lo que marcas sigue marcado aunque dejes de verlo.

- «Marcar los que tienen versión nueva» y después «Actualizar lo marcado» los pone todos al día de una vez.
- «Desinstalar lo marcado» los quita. Alguno puede abrir su propio desinstalador.

Se hace con winget, el instalador de Microsoft, y hace falta Internet. Los que winget no conoce salen con origen «Otro»: se pueden desinstalar, pero no actualizar. NVDA no se actualiza desde aquí, porque se cerraría a mitad: hazlo desde su menú Ayuda.

### Lo que arranca con Windows

Todo lo que se abre solo al entrar en tu cuenta. Lo marcado arranca. Desmarca lo que no necesites y pulsa «Guardar los cambios». Es lo mismo que hace el Administrador de tareas: no borra nada, y puedes volver a marcarlo cuando quieras.

La explicación dice qué abre cada uno. Si desmarcas tu lector de pantalla, no hablará al entrar.

### Copia antes de formatear

Guarda lo tuyo en otro disco y lo devuelve en el Windows nuevo:

- Escritorio, Documentos, Imágenes, Música, Vídeos y Descargas. Lo que OneDrive tiene solo en Internet no se copia, porque seguirá allí.
- NVDA, con tu voz, tus perfiles, tus diccionarios y tus complementos.
- Los marcadores de Chrome, Edge, Brave y Firefox, en archivos HTML que se importan desde el navegador. Las contraseñas no se copian: expórtalas tú.
- Las firmas de Outlook.
- Las redes wifi con sus contraseñas. No van marcadas de fábrica, porque quedan a la vista en la carpeta de la copia.
- Los controladores.

«Guardar la copia» pregunta dónde. Usa un disco externo: si la dejas en el disco de Windows, se borrará al formatear. La copia es una carpeta normal, que se abre sin WinAlquimia. Si más adelante eliges la misma carpeta, solo se añade lo que haya cambiado.

«Devolver una copia» la pone en el Windows que estás usando, entera o una parte. No borra nada: si aquí hay un archivo más nuevo, se queda. Después de devolver NVDA, pulsa NVDA, Control y R para que lea la configuración, y reinícialo.

«Hacer una receta con este equipo» prepara una receta con tus programas y con los ajustes, servicios y tareas que ya tienes como los dejaría WinAlquimia. Te lleva a «Crear un Windows a medida». Repásala, elige la ISO y el Windows nuevo saldrá parecido al de ahora. Las aplicaciones de Windows que habías quitado no se pueden saber: márcalas tú.

Esta copia no sustituye a una copia de seguridad de todo el disco. Los programas guardan datos en muchos sitios: mira si alguno tuyo tiene los suyos en otra carpeta.

### Estado, licencia y actualizaciones

Una lista de acciones. Elige una y pulsa Intro.

#### Ver cómo está este equipo

Un informe que empieza por lo que conviene mirar: un disco que avisa de que falla, una unidad casi llena, pantallazos azules de los últimos 30 días, un dispositivo sin controlador, la batería gastada o una actualización que espera a que reinicies. Detrás vienen los datos: versión de Windows, procesador, memoria, discos, BIOS, arranque seguro y antivirus. No cambia nada y no sale de tu equipo. Se puede copiar para enviárselo a quien te ayude.

#### Actualizar este Windows con una ISO, sin perder nada

Pasa a una versión más nueva, o repara la que tienes si va mal, y conserva programas, archivos y ajustes. Necesitas:

- La ISO original de Microsoft, no una creada aquí. Puedes bajarla en «Descargar Windows 11».
- Que sea del mismo idioma y de la misma edición que tu Windows.
- Unos 30 GB libres en el disco C y el equipo enchufado.

Primero se comprueba que se puede, sin cambiar nada; tarda varios minutos. Si se puede, se abre el instalador de Windows y sigue él solo: alrededor de una hora y varios reinicios. Guarda antes lo que tengas abierto y haz copia de tus archivos importantes. No borres ni muevas la ISO hasta que se reinicie.

Si después algo no te convence, tienes diez días para volver, en Configuración, Sistema, Recuperación.

#### Ver y activar la licencia de Windows

Dice si tu Windows está activado, cómo termina la clave que tiene puesta y cuál trae grabada la placa del equipo, si trae alguna. Es útil apuntarla antes de reinstalar.

También puedes cambiar la clave por otra que hayas comprado, o activar con la licencia que Microsoft ya tenga unida a tu equipo, por ejemplo después de reinstalar. Hacen falta Internet y permisos de administrador. WinAlquimia usa las órdenes propias de Windows: no activa equipos que no tengan licencia.

#### Mirar los certificados de arranque de 2023

El arranque seguro comprueba con unos certificados que lo que arranca es de fiar. Los antiguos, de 2011, caducan en 2026, y Windows Update va poniendo los de 2023. Esta acción dice cómo está tu equipo y qué hacer si le falta algo. Solo mira: no cambia nada.

#### Pausar o reanudar las actualizaciones

Windows deja de actualizarse una, dos o cinco semanas, que es el máximo que permite Microsoft. Es lo mismo que el botón de Configuración. Mientras tanto tampoco llegan los arreglos de seguridad. Al cumplirse el plazo vuelve solo, y puedes reanudarlas antes desde el mismo sitio.

#### Guardar los controladores de este equipo

Los copia en una carpeta, para tenerlos después de formatear o para añadirlos a una ISO.

## Arreglar un equipo que no arranca

La primera sección repara. Las siguientes crean el USB con el que se arranca el equipo estropeado, si todavía no lo tienes: es buena idea hacerlo ahora, antes de que haga falta. «Windows de partida», «Descargar Windows 11» y «Grabar en un USB o disco» son las mismas de «Crear un Windows a medida».

### Reparar un Windows que no arranca

Para cuando el equipo no pasa del arranque, se reinicia sin parar o se queda en azul. Tus archivos no se borran.

1. En un equipo que funcione, crea el USB: elige la ISO en «Windows de partida», crea el Windows PE en «Windows PE con escritorio» y grábalo en «Grabar en un USB o disco». Están justo debajo de esta sección.
2. Arranca con ese USB el equipo estropeado. Hablará tu lector de pantalla. Si no habla y el equipo sigue arrancando desde su disco, elige el USB en su menú de arranque: suele salir pulsando F12, F11, F9 o Escape nada más encender.
3. En la lista de programas, elige «Reparar un Windows que no arranca».
4. En «Windows encontrados» sale el que hay en el disco. Marca las reparaciones y pulsa «Hacer lo marcado».
5. Quita el USB y enciende.

También puedes sacar el disco y conectarlo a otro equipo: la sección es la misma, dentro de WinAlquimia. El Windows que estás usando no sale en esa lista.

Las reparaciones:

- Comprobar y reparar el disco. Si crees que el disco se está muriendo, saca antes tus archivos con el Explorador.
- Deshacer una actualización a medias, si se quedó en «Trabajando en las actualizaciones».
- Quitar la última actualización mensual, si dejó de arrancar justo después. La que ya venía al instalar Windows no se puede quitar.
- Reparar el almacén de componentes. Funciona mejor si eliges la ISO de esa misma versión de Windows.
- Reparar los archivos de Windows.
- Rehacer el arranque.
- Salir del modo seguro.

«Marcar lo recomendado» elige el disco, los archivos y el arranque.

Si sale «Bloqueada con BitLocker», el disco está cifrado. Pulsa «Desbloquear con la clave» y escribe la clave de recuperación, de 48 cifras. Suele estar guardada en tu cuenta de Microsoft, en account.microsoft.com/devices/recoverykey. WinAlquimia no la guarda, y sin ella no se puede entrar.

### Windows PE con escritorio

Es un Windows que arranca desde un USB y funciona en la memoria, sin instalar nada. Sirve para sacar archivos de un equipo que no arranca, preparar discos o instalar Windows. Se construye con tu ISO: no hay que descargar nada ni hacen falta permisos.

Al arrancar habla tu lector de pantalla y aparece el escritorio de WinAlquimia, con dos listas: los programas y las ventanas abiertas. Trae «Reparar un Windows que no arranca», Explorador de archivos, Bloc de notas, símbolo del sistema, administrador de tareas, editor del registro y WinAlquimia completa. Control, Alt y D vuelve siempre al escritorio. En los menús están la wifi, el volumen y apagar.

Puedes añadirle programas portátiles, archivos y controladores. «Los controladores de este equipo» mete los de red, sonido y discos. Además, si pones programas portátiles en una carpeta llamada Programas de cualquier USB, también salen en la lista.

El Windows PE tiene límites de Microsoft: se reinicia solo a los tres días, lo que cambies se pierde al apagar y no funciona ningún programa de la Tienda.

### Menú de arranque de este equipo

#### Poner un Windows PE en el menú de arranque

Un sistema de rescate dentro del propio disco, sin USB. Al encender podrás elegirlo, y tu Windows sigue arrancando solo. Hace falta la ISO de un Windows PE creado aquí.

#### Quitar del menú de arranque lo que puso WinAlquimia

Quita los Windows PE y los discos virtuales que hayas añadido desde aquí. Lo demás no se toca.

## Descargar, grabar y trabajar con imágenes

Herramientas sueltas, para usarlas sin preparar nada antes. «Descargar Windows 11», «Descargar actualizaciones» y «Grabar en un USB o disco» son las mismas de «Crear un Windows a medida», y están explicadas ahí.

### Imágenes de Windows

Para trabajar con archivos WIM y ESD, que es donde va Windows dentro de una ISO. Elige una acción y pulsa Intro:

- Copiar una edición a otro archivo, WIM o ESD.
- Quitar una edición de la imagen.
- Partir la imagen en trozos, para que quepa en un USB con formato FAT32.
- Juntar trozos en una sola imagen.
- Sacar archivos de una edición.
- Comprobar que la imagen no está dañada.
- Crear una ISO con una carpeta.
- Hacer copia de una unidad con Windows, aunque esté en marcha.
- Devolver una copia a un disco. Borra ese disco.

## Recetas

Una receta guarda todo lo elegido en un archivo pequeño, sin las contraseñas. Sirve para repetir el trabajo con la próxima versión de Windows o para pasársela a otra persona. Ojo: la clave de producto sí se guarda; bórrala antes de compartir la receta.

## Opciones

Se abren con Control y P. A la izquierda están las categorías y con Tabulador se pasa a lo de cada una. Nada cambia hasta que pulsas Guardar. «Valores de fábrica» lo pone todo como venía.

- General: si se dice que se está iniciando, si se recuerda la ventana como la dejaste, con su trabajo, y si se avisa de lo que devuelve Windows.
- Carpetas: dónde se trabaja y dónde se guardan las descargas. En blanco, se elige sola.
- Listas: cómo se manejan, y dentro, dos categorías más.
- Lectura por columnas: si al recorrer las columnas se dice el número de la fila, el nombre de la columna y su contenido.
- Columnas de cada lista: elige una lista, marca con Espacio las columnas que quieras ver y ordénalas con Subir y Bajar. Las que se ven son las que tu lector dice en cada fila.
- Actualizaciones: cuándo se buscan y de dónde se descargan.
- Registro: cuánto se apunta para averiguar un fallo.

## Actualizar WinAlquimia

Una vez al día mira si hay una versión nueva. Si la hay, te enseña sus novedades y puedes instalarla, dejarla para más tarde o saltártela. Nunca se instala sola. En el menú Ayuda, «Buscar actualizaciones» lo mira al momento.

En Opciones, Actualizaciones, eliges de dónde se descarga:

- Servidor del autor y, si no responde, GitHub. Es lo normal.
- Solo el servidor del autor.
- Solo GitHub.
- Otra dirección: la de un archivo version.json que te hayan dado.

Venga de donde venga, solo se instala si lleva la firma del autor. Si al abrir la versión nueva algo falla, vuelve sola la anterior. Tu configuración y tus recetas no se tocan.

## Sin ventanas

Para crear una ISO desde la consola o una tarea programada, abre un símbolo del sistema como administrador y escribe:

```
WinAlquimia.exe --crear "C:\recetas\mia.alquimia" --destino "D:\Windows.iso" --trabajo "D:\trabajo"
```

## Cuánto tarda y qué necesita

- Crear una ISO: unos 40 GB libres en un disco NTFS y entre media hora y dos horas por edición. Si desmarcas «Limpiar» y «Comprimir», bastante menos.
- Descargar Windows y crear la ISO: unos 30 GB libres, y lo que tarde tu conexión en bajar entre 4 y 7 GB.
- Un Windows PE: uno o dos minutos.

Se puede cancelar en cualquier momento. Solo si cancelas mientras se escribe en un disco, ese disco queda a medias y hay que volver a grabarlo.

Prueba tu ISO en una máquina virtual antes de usarla en un equipo de verdad, y haz siempre copia de tus archivos.

## Privacidad

WinAlquimia no envía datos tuyos a nadie. Se conecta a Internet para mirar si hay una versión nueva, en el servidor del autor o en GitHub. Se puede quitar en Opciones. Lo demás solo se hace cuando tú lo pides: preguntar, descargar o activar con Microsoft, los programas de winget y poner en hora el reloj. La lista de programas de tu equipo se queda en él. Si cambias la clave de Windows, no se guarda ni se apunta en los registros.

## Si algo falla

- «Otro programa tiene abierto el registro de la imagen»: suele ser el antivirus. Repite el trabajo o excluye la carpeta de trabajo.
- Un cambio sale en «No se ha podido hacer»: la ISO vale igual, solo falta ese cambio.
- El USB no arranca: entra en el menú de arranque del equipo, casi siempre con F12, F11, F8 o Escape nada más encender, y elige el USB. Si el equipo dice algo del arranque seguro, mira «Mirar los certificados de arranque de 2023».
- No se conecta con Microsoft: prueba más tarde o usa «Abrir la página de Microsoft» y baja la ISO a mano.
- «La descarga no es idéntica al original»: se cortó o alguien la cambió por el camino. Repítela.
- No se puede actualizar WinAlquimia: descarga la última versión de su página y ponla encima. Tu configuración se conserva.
- «El archivo del catálogo falta, está dañado o se ha cambiado»: los archivos de la carpeta catálogo no se pueden modificar a mano. Vuelve a instalar WinAlquimia encima; tus recetas y tu configuración se conservan.
- Un programa no se ha instalado: puede que ese día su descarga fallara. Lo que pasó está en C:\WinAlquimia\primer_inicio.log.
- Los detalles están en Herramientas, Abrir la carpeta de registros. Si pides ayuda, adjunta el más reciente: no lleva contraseñas ni claves.
