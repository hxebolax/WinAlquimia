"""El instalador de Windows, un MSI, con sus textos en español y una pantalla de carpeta que se puede usar con lector.

Se crea con ``python setup_cx.py bdist_msi`` (o ``entorno.bat instalador``). Instala solo para quien lo abre, en
``%LOCALAPPDATA%\\Programs\\WinAlquimia``: así no hacen falta permisos de administrador y la aplicación puede guardar su
configuración en su propia carpeta y actualizarse sola, igual que la copia portátil.

cx_Freeze hace el trabajo; aquí se cambia su pantalla para elegir carpeta, que es un árbol muy incómodo, y se traduce lo demás.
"""
from __future__ import annotations

import gc
import tempfile
from pathlib import Path

from cx_Freeze.command._pydialog import PyDialog
from cx_Freeze.command.bdist_msi import bdist_msi

# Si algún texto de cx_Freeze cambia y se queda en inglés, la compilación se para (ver ``traducir``)
TEXTOS = {
	"[ProductName] Setup": "Instalar [ProductName]",
	"Are you sure you want to cancel [ProductName] installation?": "¿Quieres dejar de instalar [ProductName]?",
	"Yes": "&Sí", "No": "&No", "Abort": "&Anular", "Cancel": "&Cancelar", "Ignore": "&Omitir", "Ok": "&Aceptar", "Retry": "&Reintentar", "Exit": "&Salir", "Return": "&Volver",
	"< Back": "&Atrás", "Back": "&Atrás", "Next >": "&Siguiente", "Next": "&Siguiente", "Finish": "&Terminar",
	r"{\VerdanaBold10}Completing the [ProductName] installer": r"{\VerdanaBold10}[ProductName]: terminado",
	"Click the Finish button to exit the installer.": "Pulsa Terminar para cerrar el instalador.",
	r"{\VerdanaBold10}[ProductName] installer ended prematurely": r"{\VerdanaBold10}[ProductName] no se ha instalado",
	"[ProductName] setup ended prematurely because of an error. Your system has not been modified. To install this program at a later time, please run the installation again.":
		"Ha habido un error y no se ha cambiado nada en tu equipo. Puedes volver a abrir el instalador cuando quieras.",
	r"{\VerdanaBold10}[ProductName] installer was interrupted": r"{\VerdanaBold10}Instalación cancelada",
	"[ProductName] setup was interrupted. Your system has not been modified. To install this program at a later time, please run the installation again.":
		"No se ha cambiado nada en tu equipo. Puedes volver a abrir el instalador cuando quieras.",
	r"{\DlgFontBold8}Files in Use": r"{\DlgFontBold8}Hay archivos en uso",
	"Some files that need to be updated are currently in use.": "Hay archivos que se tienen que cambiar y están abiertos.",
	"The following applications are using files that need to be updated by this setup. Close these applications and then click Retry to continue the installation or Cancel to exit it.":
		"Estos programas los están usando. Ciérralos y pulsa Reintentar para seguir, o Salir para dejarlo.",
	r"{\VerdanaBold10}Welcome to the [ProductName] Setup Wizard": r"{\VerdanaBold10}[ProductName] ya está instalado",
	"Select whether you want to repair or remove [ProductName].": "Elige si quieres repararlo o quitarlo. Tu configuración y tus recetas no se borran.",
	"&Repair [ProductName]": "&Reparar [ProductName]", "Re&move [ProductName]": "&Quitar [ProductName]",
	"Please wait while the installer prepares to guide you through the installation.": "Espera un momento mientras se prepara la instalación.",
	r"{\VerdanaBold10}Welcome to the [ProductName] installer": r"{\VerdanaBold10}Instalar [ProductName]",
	"Pondering...": "Preparando...",
	r"{\DlgFontBold8}[Progress1] [ProductName]": r"{\DlgFontBold8}[Progress1] [ProductName]",
	"Please wait while the installer [Progress2] [ProductName].": "Espera mientras se [Progress2] [ProductName]. Tarda alrededor de un minuto.",
	"Status:": "Estado:", "Progress done": "Avance",
	"Please wait while the installer finishes determining your disk space requirements.": "Espera mientras se calcula el espacio que hace falta.",
	"Launch the installed app on finish?": "A&brir [ProductName] al terminar",
	"Install": "Instalando", "installs": "instala", "Repairing": "Reparando", "repairs": "repara", "Removing": "Quitando", "removes": "quita",
}
IGUALES = {r"{\DlgFontBold8}[Progress1] [ProductName]"}
# Lo que se lee en la línea de estado mientras trabaja
ACCIONES = {
	"CostInitialize": "Calculando el espacio", "FileCost": "Calculando el espacio", "CostFinalize": "Calculando el espacio", "InstallValidate": "Comprobando el equipo",
	"InstallInitialize": "Empezando", "RemoveExistingProducts": "Quitando la versión anterior", "ProcessComponents": "Preparando los archivos", "RemoveFiles": "Quitando archivos",
	"InstallFiles": "Copiando archivos", "CreateShortcuts": "Creando los accesos directos", "RemoveShortcuts": "Quitando los accesos directos", "WriteRegistryValues": "Guardando los datos de la instalación",
	"RegisterProduct": "Guardando los datos de la instalación", "PublishFeatures": "Terminando", "PublishProduct": "Terminando", "InstallFinalize": "Terminando",
}


class Instalador(bdist_msi):
	"""El de cx_Freeze con una sola casilla para la carpeta."""

	title = "[ProductName] Setup"

	def add_select_directory_dialog(self) -> None:
		d = PyDialog(self.db, "SelectDirectoryDlg", x=self.x, y=self.y, w=self.width, h=self.height, attr=self.modal, title=self.title, first="PathEdit", default="Next", cancel="Cancel")
		d.title("Welcome to the [ProductName] installer")
		d.text("Explica", 15, 60, 330, 40, 0x30003, "ES:Se instala solo para tu cuenta y no hacen falta permisos de administrador. Si no sabes qué carpeta poner, deja la que hay.")
		d.text("Etiqueta", 15, 112, 330, 12, 3, "ES:&Carpeta donde se instala:")            # justo antes de la casilla: el lector le da este nombre
		d.control("PathEdit", "PathEdit", 15, 126, 330, 16, 3, "TARGETDIR", None, "Next", None)
		d.backbutton("< Back", None, active=False)
		b = d.nextbutton("Next >", "Cancel")
		b.event("SetTargetPath", "TARGETDIR", ordering=1)
		b.event("SpawnWaitDialog", "WaitForCostingDlg", ordering=2)
		b.event("EndDialog", "Return", ordering=3)
		d.cancelbutton("Cancel", "PathEdit").event("SpawnDialog", "CancelDlg")

	def run(self) -> None:
		super().run()
		ruta = Path(self.dist_dir) / self.output_name
		traducir(ruta)
		from firmar_ejecutable import firmar

		firmar([ruta])
		print(f"Instalador creado: {ruta}")


def _filas(base, consulta: str) -> list[tuple]:
	vista = base.OpenView(consulta)
	vista.Execute()
	r = []
	while (f := vista.Fetch()) is not None:
		r.append(tuple(_dato(f, n) for n in range(1, f.FieldCount + 1)))
	vista.Close()
	return r


def traducir(msi: Path) -> None:
	"""Cambia los textos dentro del MSI ya creado. Falla si queda alguno en inglés."""
	_traducir(msi)
	gc.collect()                                               # mientras viva algo de aquello, el archivo sigue abierto y no se puede firmar


def _traducir(msi: Path) -> None:
	import comtypes.client

	inst = comtypes.client.CreateObject("WindowsInstaller.Installer", dynamic=True)
	base = inst.OpenDatabase(str(msi.resolve()), 1)
	with tempfile.TemporaryDirectory() as t:                   # sin decir la página de códigos, las tildes se perderían
		(Path(t) / "codigo.idt").write_bytes(b"\r\n\r\n1252\t_ForceCodepage\r\n")
		base.Import(t, "codigo.idt")
	sin = []

	def cambiar(tabla: str, claves: tuple[str, ...], columna: str, donde: str = "") -> None:
		for *cuales, texto in _filas(base, f"SELECT {', '.join(f'`{x}`' for x in (*claves, columna))} FROM `{tabla}`{donde}"):
			if not texto:
				continue
			nuevo = texto[3:] if texto.startswith("ES:") else TEXTOS.get(texto)
			if nuevo is None:
				sin.append(f"{tabla}: {texto}")
				continue
			v = base.OpenView(f"UPDATE `{tabla}` SET `{columna}` = ? WHERE " + " AND ".join(f"`{c}` = ?" for c in claves))
			f = inst.CreateRecord(1 + len(claves))
			for n, x in enumerate((nuevo, *cuales), 1):
				_poner(f, n, x)
			v.Execute(f)
			v.Close()
	cambiar("Dialog", ("Dialog",), "Title")
	cambiar("Control", ("Dialog_", "Control"), "Text")
	cambiar("RadioButton", ("Property", "Value"), "Text")
	for p in ("Progress1", "Progress2"):
		cambiar("Property", ("Property",), "Value", f" WHERE `Property` = '{p}'")
	for argumento in ("Repairing", "repairs", "Removing", "removes"):
		_rehacer(inst, base, argumento, TEXTOS[argumento])
	base.OpenView("DELETE FROM `ActionText`").Execute()
	for accion, texto in ACCIONES.items():
		f = inst.CreateRecord(2)
		_poner(f, 1, accion)
		_poner(f, 2, texto)
		base.OpenView("INSERT INTO `ActionText` (`Action`, `Description`) VALUES (?, ?)").Execute(f)
	base.OpenView("UPDATE `Property` SET `Value` = '3082' WHERE `Property` = 'ProductLanguage'").Execute()
	if sin:
		raise SystemExit("ERROR: el instalador tiene textos sin traducir:\n" + "\n".join(sorted(set(sin))))
	base.Commit()


def _dato(registro, n: int) -> str:
	"""``StringData`` es una propiedad con argumento, y comtypes no las sabe leer sin la descripción del objeto."""
	return registro._comobj.Invoke(registro._comobj.GetIDsOfNames("StringData")[0], n, _invkind=2)


def _poner(registro, n: int, texto: str) -> None:
	registro._comobj.Invoke(registro._comobj.GetIDsOfNames("StringData")[0], n, texto, _invkind=4)


def _rehacer(inst, base, viejo: str, nuevo: str) -> None:
	"""El argumento de un botón es parte de su clave: no se puede cambiar, hay que poner la fila de nuevo."""
	columnas = ("Dialog_", "Control_", "Event", "Argument", "Condition", "Ordering")
	todas = ", ".join(f"`{c}`" for c in columnas)
	filas = _filas(base, f"SELECT {todas} FROM `ControlEvent` WHERE `Argument` = '{viejo}'")
	base.OpenView(f"DELETE FROM `ControlEvent` WHERE `Argument` = '{viejo}'").Execute()
	for fila in filas:
		f = inst.CreateRecord(len(columnas))
		for n, x in enumerate(fila, 1):
			if columnas[n - 1] == "Ordering":
				f._comobj.Invoke(f._comobj.GetIDsOfNames("IntegerData")[0], n, int(x), _invkind=4)
			else:
				_poner(f, n, nuevo if columnas[n - 1] == "Argument" else x)
		base.OpenView(f"INSERT INTO `ControlEvent` ({todas}) VALUES (?, ?, ?, ?, ?, ?)").Execute(f)
