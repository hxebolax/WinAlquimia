"""El archivo ``autounattend.xml``: lo que el instalador de Windows lee para no preguntar."""
from __future__ import annotations

import base64
from xml.sax.saxutils import escape

from app.services.receta import Receta, clave_generica

ZONAS = (
	("Romance Standard Time", "España peninsular y Baleares"), ("GMT Standard Time", "Canarias y Portugal"),
	("Argentina Standard Time", "Argentina"), ("SA Western Standard Time", "Bolivia y República Dominicana"),
	("Pacific SA Standard Time", "Chile"), ("SA Pacific Standard Time", "Colombia, Ecuador, Panamá y Perú"),
	("Central America Standard Time", "Costa Rica, El Salvador, Guatemala, Honduras y Nicaragua"), ("Cuba Standard Time", "Cuba"),
	("Central Standard Time (Mexico)", "México"), ("Paraguay Standard Time", "Paraguay"), ("Montevideo Standard Time", "Uruguay"),
	("Venezuela Standard Time", "Venezuela"), ("Eastern Standard Time", "Estados Unidos, costa este"), ("UTC", "Hora universal"),
)
TECLADOS = (("0c0a:0000040a", "Español de España"), ("080a:0000080a", "Español de Latinoamérica"), ("0409:00000409", "Inglés de Estados Unidos"),
			("0416:00000416", "Portugués de Brasil"), ("040c:0000040c", "Francés"), ("0407:00000407", "Alemán"), ("0410:00000410", "Italiano"))
# Windows mira aquí, y no en el usuario, qué ayuda técnica arrancar en la pantalla de inicio de sesión
NARRADOR_EN_LA_SESION = r'reg.exe add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility" /v Configuration /t REG_SZ /d narrator /f'
# El disco de instalación puede estar en cualquier letra
NVDA_EN_EL_INSTALADOR = r"cmd.exe /c for %d in (C D E F G H I J K L M N O P) do if exist %d:\WinAlquimia\pe.cmd call %d:\WinAlquimia\pe.cmd"
GUION = r"C:\WinAlquimia\primer_inicio.cmd"


def hace_falta(receta: Receta) -> bool:
	i = receta.instalacion
	return i.activa or i.narrador or i.narrador_sesion or bool(i.nvda and i.nvda_config and i.nvda_instalador) or bool(receta.primer_inicio())


def generar(receta: Receta, idioma: str = "es-ES", arquitectura: str = "amd64", contrasena: str = "", indice: int = 1, sin_instalador: bool = False) -> str:
	"""``indice`` 0: la imagen lleva varias ediciones y la elige quien instala."""
	i = receta.instalacion

	def componente(nombre: str, dentro: str) -> str:
		return (f'<component name="{nombre}" processorArchitecture="{arquitectura}" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">{dentro}</component>') if dentro else ""

	def ordenes(etiqueta: str, lista: list[str], campo: str = "Path") -> str:
		if not lista:
			return ""
		hijo = {"RunSynchronous": "RunSynchronousCommand", "FirstLogonCommands": "SynchronousCommand"}[etiqueta]
		return f"<{etiqueta}>" + "".join(f'<{hijo} wcm:action="add"><Order>{n}</Order><{campo}>{escape(o)}</{campo}></{hijo}>' for n, o in enumerate(lista, 1)) + f"</{etiqueta}>"

	def internacional(extra: str = "") -> str:
		return extra + f"<InputLocale>{escape(i.teclado)}</InputLocale><SystemLocale>{idioma}</SystemLocale><UILanguage>{idioma}</UILanguage><UserLocale>{idioma}</UserLocale>"

	# ── 1. El instalador ─────────────────────────────────────────────────────
	previas = []
	if i.nvda and i.nvda_config and i.nvda_instalador:
		previas.append(NVDA_EN_EL_INSTALADOR)
	elif i.narrador:
		previas.append('cmd.exe /c start "" X:\\Windows\\System32\\Narrator.exe')
	if i.activa and i.omitir_requisitos:
		previas += [rf"reg.exe add HKLM\SYSTEM\Setup\LabConfig /v {v} /t REG_DWORD /d 1 /f" for v in ("BypassTPMCheck", "BypassSecureBootCheck", "BypassRAMCheck", "BypassCPUCheck")]
	instalador = ordenes("RunSynchronous", previas)
	if i.activa:
		if i.borrar_disco:
			# (tipo, tamaño en megas o 0 para el resto, formato, nombre, letra)
			partes = [("EFI", 300, "FAT32", "Sistema", ""), ("MSR", 16, "", "", ""), ("Primary", i.particion_windows * 1024, "NTFS", "Windows", "C")]
			if i.particion_windows:
				partes.append(("Primary", 0, "NTFS", "Datos", "D"))
			crear = "".join(f'<CreatePartition wcm:action="add"><Order>{n}</Order><Type>{tipo}</Type>{f"<Size>{megas}</Size>" if megas else "<Extend>true</Extend>"}</CreatePartition>'
							for n, (tipo, megas, _f, _n, _l) in enumerate(partes, 1))
			modificar = "".join(f'<ModifyPartition wcm:action="add"><Order>{n}</Order><PartitionID>{n}</PartitionID>'
								+ (f"<Format>{formato}</Format><Label>{nombre}</Label>" if formato else "") + (f"<Letter>{letra}</Letter>" if letra else "") + "</ModifyPartition>"
								for n, (_t, _m, formato, nombre, letra) in enumerate(partes, 1))
			instalador += (f'<DiskConfiguration><Disk wcm:action="add"><DiskID>0</DiskID><WillWipeDisk>true</WillWipeDisk><CreatePartitions>{crear}</CreatePartitions>'
						   f"<ModifyPartitions>{modificar}</ModifyPartitions></Disk><WillShowUI>OnError</WillShowUI></DiskConfiguration>")
		donde = "<InstallTo><DiskID>0</DiskID><PartitionID>3</PartitionID></InstallTo>" if i.borrar_disco else ""
		cual = f'<InstallFrom><MetaData wcm:action="add"><Key>/IMAGE/INDEX</Key><Value>{indice}</Value></MetaData></InstallFrom>' if indice else ""
		if cual or donde:
			instalador += f"<ImageInstall><OSImage>{cual}{donde}<WillShowUI>OnError</WillShowUI></OSImage></ImageInstall>"
		clave = i.clave or (clave_generica(receta.edicion) if i.sin_clave and indice else "")       # una clave genérica elegiría ella la edición
		clave = f"<ProductKey><Key>{escape(clave)}</Key><WillShowUI>OnError</WillShowUI></ProductKey>" if clave else ""
		instalador += f"<UserData>{clave}<AcceptEula>true</AcceptEula></UserData>"
	pe = componente("Microsoft-Windows-International-Core-WinPE", internacional(f"<SetupUILanguage><UILanguage>{idioma}</UILanguage></SetupUILanguage>") if i.activa else "")
	pe += componente("Microsoft-Windows-Setup", instalador)

	# ── 2. El equipo ─────────────────────────────────────────────────────────
	equipo = ""
	if i.activa:
		equipo = (f"<ComputerName>{escape(i.equipo)}</ComputerName>" if i.equipo else "") + f"<TimeZone>{escape(i.zona)}</TimeZone>"
	equipo = componente("Microsoft-Windows-Shell-Setup", equipo)
	if i.narrador_sesion:
		equipo += componente("Microsoft-Windows-Deployment", ordenes("RunSynchronous", [NARRADOR_EN_LA_SESION]))

	# ── 3. El primer inicio ──────────────────────────────────────────────────
	oobe = ""
	if i.activa:
		oobe += "<OOBE><HideEULAPage>true</HideEULAPage>"
		if i.cuenta:
			oobe += "<HideOnlineAccountScreens>true</HideOnlineAccountScreens><HideWirelessSetupInOOBE>true</HideWirelessSetupInOOBE>"
		oobe += "<ProtectYourPC>3</ProtectYourPC></OOBE>"
		if i.cuenta:
			secreto = base64.b64encode((contrasena + "Password").encode("utf-16-le")).decode()
			oobe += (f'<UserAccounts><LocalAccounts><LocalAccount wcm:action="add"><Password><Value>{secreto}</Value><PlainText>false</PlainText></Password>'
					 f"<DisplayName>{escape(i.cuenta)}</DisplayName><Group>Administrators</Group><Name>{escape(i.cuenta)}</Name></LocalAccount>"
					 + (f'<LocalAccount wcm:action="add"><Password><Value>{base64.b64encode("Password".encode("utf-16-le")).decode()}</Value><PlainText>false</PlainText></Password>'
						f"<DisplayName>{escape(i.segunda_cuenta)}</DisplayName><Group>Users</Group><Name>{escape(i.segunda_cuenta)}</Name></LocalAccount>" if i.segunda_cuenta else "")
					 + "</LocalAccounts></UserAccounts>")
			if i.entrar_solo:
				oobe += (f"<AutoLogon><Password><Value>{secreto}</Value><PlainText>false</PlainText></Password><Enabled>true</Enabled><LogonCount>1</LogonCount>"
						 f"<Username>{escape(i.cuenta)}</Username></AutoLogon>")
	if receta.primer_inicio():
		oobe += ordenes("FirstLogonCommands", [f'cmd.exe /c "{GUION}"'], "CommandLine")
	final = componente("Microsoft-Windows-International-Core", internacional() if i.activa else "") + componente("Microsoft-Windows-Shell-Setup", oobe)

	pases = [("windowsPE", "" if sin_instalador else pe), ("specialize", equipo), ("oobeSystem", final)]
	cuerpo = "".join(f'<settings pass="{p}">{x}</settings>' for p, x in pases if x)
	return ('<?xml version="1.0" encoding="utf-8"?>\n<unattend xmlns="urn:schemas-microsoft-com:unattend" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">'
			+ cuerpo + "</unattend>\n")


def guion_primer_inicio(receta: Receta) -> str:
	"""El .cmd que se ejecuta una vez. Anota lo que pasa en C:\\WinAlquimia\\primer_inicio.log."""
	lineas = ["@echo off", "chcp 65001 >nul", r"set LOG=C:\WinAlquimia\primer_inicio.log", 'echo Inicio %date% %time% > "%LOG%"']
	# winget tarda un rato en existir en una cuenta recién creada. Se le espera justo antes de usarlo: NVDA tiene que hablar cuanto antes
	espera = ["set /a N=0", ":espera", "where winget >nul 2>&1 && goto listo", "set /a N+=1", "if %N% geq 60 goto listo", "ping -n 6 127.0.0.1 >nul", "goto espera", ":listo"]
	# Cada orden escribe en su archivo: un programa que se quede abierto retiene el suyo, y si fuera el común, cmd se saltaría las demás
	for n, orden in enumerate(receta.primer_inicio(), 1):
		if orden.startswith("winget "):
			lineas, espera = lineas + espera, []
		texto = orden.replace("%", "%%")
		lineas += [f'{texto} > "%LOG%.{n}" 2>&1', "set R=%errorlevel%", 'echo. >> "%LOG%"', f'type "%LOG%.{n}" >> "%LOG%" 2>nul', 'echo Resultado: %R% >> "%LOG%"', f'del /q "%LOG%.{n}" >nul 2>&1']
	if receta.instalacion.activa:
		# Windows ya no las necesita, y llevan la clave de producto y los datos de la cuenta
		lineas += [r'del /q "C:\Windows\Panther\unattend.xml" "C:\Windows\Panther\unattend-original.xml" >nul 2>&1']
	return "\r\n".join(lineas) + "\r\n"
