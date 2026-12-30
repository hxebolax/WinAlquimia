"""La receta: todo lo que se ha elegido, en un JSON que se puede guardar, compartir y volver a usar con otra ISO.

La contraseña de la cuenta nunca se guarda en la receta. Un elemento que no esté en el catálogo pero sí en la imagen
analizada se apunta como ``=NombreReal``.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from app.services import catalogo

VERSION = 1


# Cuentas que ya existen en cualquier Windows, en español y en inglés
RESERVADAS = frozenset(("administrador", "administrator", "invitado", "guest", "system", "sistema", "defaultaccount", "defaultuser0", "wdagutilityaccount", "public"))


# Claves genéricas de instalación, públicas: solo eligen la edición para que el instalador no pregunte. No activan Windows.
CLAVES_GENERICAS = {
	"home": "YTMG3-N6DKC-DKB77-7M9GH-8HVX7",
	"home n": "4CPRK-NM3K3-X6XXQ-RXX86-WXCHW",
	"home single language": "BT79Q-G7N6G-PGBYW-4YWX6-6F4BT",
	"education": "YNMGQ-8RYV3-4PGQ3-C8XTP-7CFBY",
	"education n": "84NGF-MHBT6-FXBX8-QWJK7-DRR8H",
	"pro": "VK7JG-NPHTM-C97JM-9MPGT-3V66T",
	"pro n": "2B87N-8KFHP-DKV6R-Y2C8J-PKCKT",
	"pro education": "8PTT6-RNW4C-6V7J2-C2D3X-MHBPB",
	"pro education n": "GJTYN-HDMQY-FRR76-HVGC7-QPF8P",
	"pro for workstations": "DXG7C-N36C4-C4HTG-X4T3X-2YV77",
	"pro n for workstations": "WYPNQ-8C467-V2W6J-TX4WX-WT2RQ",
	"enterprise": "XGVPP-NMH47-7TTHJ-W3FW7-8HV2C",
	"enterprise n": "WGGHN-J84D6-QYCPR-T7PJ7-X766F",
}


def clave_generica(edicion: str) -> str:
	"""La de «Windows 11 Pro», por ejemplo. Vacía si la edición no se conoce, y entonces el instalador pregunta."""
	return CLAVES_GENERICAS.get(edicion.lower().removeprefix("windows 11").removeprefix("windows 10").strip(), "")


# --enable-start-on-logon solo vale para la pantalla de inicio de sesión: al entrar en la cuenta, NVDA no se abriría
NVDA_AL_ENTRAR = r'reg add "HKCU\Software\Microsoft\Windows NT\CurrentVersion\Accessibility" /v Configuration /t REG_SZ /d nvda_nvda_v1 /f'
# Con --install, NVDA acaba en un cartel que pide reiniciar y todo lo demás se queda esperando. Con --install-silent termina solo,
# pero no se abre. Lo abre el Explorador para que no herede los permisos de administrador del primer inicio.
ABRIR_NVDA = r'for %d in ("C:\Program Files" "C:\Program Files (x86)") do if exist "%~d\NVDA\nvda.exe" start "" explorer.exe "%~d\NVDA\nvda.exe"'

# Se hace una vez, al volver a iniciar sesión y sin permisos de administrador
AL_ENTRAR = r"Software\Microsoft\Windows\CurrentVersion\RunOnce"


@dataclass
class Instalacion:
	"""Lo que el instalador hará solo, sin preguntar."""
	activa: bool = False
	cuenta: str = ""
	equipo: str = ""
	zona: str = "Romance Standard Time"
	teclado: str = "0c0a:0000040a"
	clave: str = ""
	sin_clave: bool = True                 # si no hay clave, usar la genérica de la edición para que el instalador no la pida
	borrar_disco: bool = False             # disco 0 entero; si no, se elige durante la instalación
	omitir_requisitos: bool = False        # TPM, arranque seguro, memoria y procesador
	narrador: bool = False                 # que el Narrador hable desde la primera pantalla
	narrador_sesion: bool = False          # y en la pantalla de inicio de sesión
	nvda: str = ""                         # instalador de NVDA, o carpeta de un NVDA instalado o portátil
	nvda_config: str = ""                  # carpeta de configuración, si se parte de una copia
	nvda_complementos: list[str] = field(default_factory=list)
	nvda_instalador: bool = True           # que hable también durante la instalación (solo con una copia)
	particion_windows: int = 0             # gigas para Windows; lo demás, una unidad de datos. 0: todo para Windows
	segunda_cuenta: str = ""               # otra cuenta local, sin permisos de administrador y sin contraseña
	entrar_solo: bool = False              # la primera vez entra en la cuenta sin preguntar
	wifi: str = ""                         # nombre de la red; su contraseña no se guarda en la receta


@dataclass
class Receta:
	nombre: str = "Mi Windows"
	origen: str = ""                       # ISO o carpeta
	indice: int = 0                        # edición dentro de la imagen
	edicion: str = ""
	ediciones: list[str] = field(default_factory=list)      # si la ISO lleva varias, sus nombres; vacía: solo la elegida
	aplicaciones: list[str] = field(default_factory=list)
	componentes: list[str] = field(default_factory=list)
	caracteristicas: list[str] = field(default_factory=list)
	servicios: list[str] = field(default_factory=list)
	ajustes: list[str] = field(default_factory=list)
	especiales: list[str] = field(default_factory=list)
	tareas: list[str] = field(default_factory=list)         # tareas programadas que se desactivan
	anadir: list[str] = field(default_factory=list)         # idiomas y herramientas de Microsoft que se instalan
	controladores: list[str] = field(default_factory=list)
	controladores_instalador: bool = True
	actualizaciones: list[str] = field(default_factory=list)
	registros: list[str] = field(default_factory=list)
	programas: list[dict] = field(default_factory=list)     # {"archivo", "argumentos"}
	winget: list[str] = field(default_factory=list)
	archivos: list[dict] = field(default_factory=list)      # {"origen", "destino"}
	guiones: list[str] = field(default_factory=list)        # .cmd, .ps1 o .reg propios, en el primer inicio
	limpiar: bool = True
	comprimir: bool = True
	sin_pulsar: bool = False               # la ISO arranca sin el «pulsa una tecla», que no se oye
	firma2023: bool = False
	pe: dict = field(default_factory=dict)                  # lo elegido para el Windows PE
	instalacion: Instalacion = field(default_factory=Instalacion)

	# ── Guardar y abrir ──────────────────────────────────────────────────────
	def a_dict(self) -> dict:
		return {"version": VERSION, **asdict(self)}

	@classmethod
	def de_dict(cls, d: dict) -> Receta:
		"""Tolera claves que faltan, sobran o son de otro tipo: una receta puede venir de otra versión."""
		if not isinstance(d, dict):
			raise ValueError("No es una receta de WinAlquimia")
		r = cls()
		_rellenar(r, d, {"instalacion"})
		_rellenar(r.instalacion, d.get("instalacion") or {}, set())
		return r

	def guardar(self, ruta: Path) -> None:
		ruta = Path(ruta)
		temporal = ruta.with_name(ruta.name + ".tmp")
		with open(temporal, "w", encoding="utf-8", newline="\n") as f:
			json.dump(self.a_dict(), f, ensure_ascii=False, indent="\t")
			f.flush()
			os.fsync(f.fileno())
		os.replace(temporal, ruta)

	@classmethod
	def abrir(cls, ruta: Path) -> Receta:
		with open(ruta, encoding="utf-8-sig") as f:
			return cls.de_dict(json.load(f))

	# ── Lo que significa ─────────────────────────────────────────────────────
	def aplicar_perfil(self, perfil: str) -> None:
		for seccion, ids in catalogo.de_perfil(perfil).items():
			setattr(self, seccion, list(ids))

	def elegidos(self, seccion: str) -> list[catalogo.Elemento]:
		return [e for e in catalogo.elementos(seccion) if e.id in getattr(self, seccion)]

	def crudos(self, seccion: str) -> list[str]:
		"""Los elegidos por su nombre real, fuera del catálogo."""
		return [x[1:] for x in getattr(self, seccion) if x.startswith("=")]

	@property
	def toca_imagen(self) -> bool:
		"""¿Hay que montar la imagen de Windows? Si no, basta con añadir el archivo de respuestas."""
		return bool(any(getattr(self, s) for s in catalogo.SECCIONES if s not in catalogo.SIN_IMAGEN) or self.controladores or self.actualizaciones or self.registros)

	@property
	def cambia_windows(self) -> bool:
		"""¿Hay algo que se pueda aplicar a un Windows en marcha?"""
		return bool(self.toca_imagen or self.winget or self.tareas or self.anadir)

	def rutas_de_tareas(self) -> list[tuple[str, tuple[str, ...]]]:
		return [(e.nombre, e.patrones) for e in self.elegidos("tareas")] + [(x, (x,)) for x in self.crudos("tareas")]

	def primer_inicio(self) -> list[str]:
		"""Órdenes que se ejecutan una vez, al entrar por primera vez en el Windows instalado."""
		ordenes = []
		i = self.instalacion
		if i.nvda and i.nvda_config:
			ordenes.append(r'"C:\WinAlquimia\NVDA\nvda.exe" --install-silent --copy-portable-config --config-path=C:\WinAlquimia\NVDA_conf --enable-start-on-logon=True')
		elif i.nvda:
			ordenes.append(rf'"C:\WinAlquimia\{Path(i.nvda).name}" --install-silent --enable-start-on-logon=True')
		if i.nvda:
			ordenes += [NVDA_AL_ENTRAR, ABRIR_NVDA]
		if i.wifi:
			ordenes += [r'netsh wlan add profile filename="C:\WinAlquimia\wifi.xml" user=all', r'del /q "C:\WinAlquimia\wifi.xml"']
		for a in self.elegidos("ajustes"):
			ordenes += a.datos.get("primer_inicio", [])
		ordenes += [f'schtasks /Change /TN "{ruta}" /Disable' for _nombre, rutas in self.rutas_de_tareas() for ruta in rutas]
		for i, p in enumerate(self.programas):
			nombre = f"{i:02d}_{Path(p['archivo']).name}"
			lanza = "msiexec /i " if nombre.lower().endswith(".msi") else ""
			ordenes.append(rf'{lanza}"C:\WinAlquimia\Programas\{nombre}" {p.get("argumentos", "")}'.strip())
		for x in self.guiones:
			ruta = rf'"C:\WinAlquimia\Guiones\{Path(x).name}"'
			ordenes.append({".ps1": f"powershell -NoProfile -ExecutionPolicy Bypass -File {ruta}", ".reg": f"reg import {ruta}"}.get(Path(x).suffix.lower(), f"call {ruta}"))
		ordenes += [e.datos["orden"] for e in self.elegidos("anadir")]
		# en los dos grupos, para que winget no se espere más que una vez y las que se dejan para luego no estorben
		ordenes += [orden_winget(w) for w in self.winget if not sin_admin(w)]
		ordenes += [f'reg add "HKCU\\{AL_ENTRAR}" /v "WinAlquimia {w}" /t REG_SZ /d "{orden_winget(w)}" /f' for w in self.winget if sin_admin(w)]
		return ordenes

	def choques(self) -> list[tuple[str, str]]:
		"""Parejas de ajustes marcados que se pisan. Si se dejan, vale el último de la lista."""
		e = self.elegidos("ajustes")
		return [(a.nombre, b.nombre) for n, a in enumerate(e) for b in e[n + 1:] if b.id in catalogo.incompatibles(a.id)]

	def avisos(self) -> list[str]:
		"""Lo que conviene saber antes de crear la ISO."""
		r = [f"{e.nombre}: {e.ojo}" for s in catalogo.SECCIONES for e in self.elegidos(s) if e.ojo]
		i = self.instalacion
		if i.activa and i.borrar_disco:
			r.insert(0, "La instalación BORRARÁ ENTERO el disco 0 del equipo donde arranque, sin preguntar.")
		if i.activa and not i.clave and i.sin_clave and clave_generica(self.edicion):
			r.append("Windows se instala sin preguntar la clave. Se activa solo si el equipo ya tenía licencia de esta edición; si no, tendrás que activarlo después.")
		elif i.activa and not i.clave:
			r.append("No has puesto clave de producto: el instalador la pedirá, y ahí puedes elegir «No tengo clave de producto».")
		if i.activa and i.omitir_requisitos:
			r.append("Microsoft no garantiza las actualizaciones en equipos que no cumplen los requisitos de Windows 11.")
		r += [f"No van juntos: «{a}» y «{b}». Quedará el segundo." for a, b in self.choques()]
		r += [f"{e.nombre}: {e.ojo}" for e in self.elegidos("winget") if e.ojo]
		if self.winget and "Microsoft.DesktopAppInstaller" in self.aplicaciones:
			r.append("Has pedido programas de winget y también quitar winget: no se instalarán.")
		if self.anadir:
			r.append("Los idiomas y las herramientas de Microsoft se bajan en el primer inicio: hará falta Internet, y tardan un rato.")
		if "home" in " ".join(self.ediciones or [self.edicion]).lower() and any(e.grupo == "Administrar servidores" for e in self.elegidos("anadir")):
			r.append("Las herramientas para administrar servidores no existen en Windows Home: ahí no se instalarán.")
		if len(self.ediciones) > 1 and i.activa:
			r.append("La ISO lleva varias ediciones, así que el instalador preguntará cuál quieres.")
		return r

	def problemas(self) -> list[str]:
		"""Lo que impide empezar."""
		r = []
		if not self.origen:
			r.append("Falta elegir la ISO o la carpeta de Windows.")
		elif not Path(self.origen).exists():
			r.append(f"No se encuentra el origen: {self.origen}")
		if not self.indice:
			r.append("Falta elegir la edición de Windows.")
		listas = [("el controlador", self.controladores), ("la actualización", self.actualizaciones), ("el archivo de registro", self.registros),
				  ("el programa", [p["archivo"] for p in self.programas]), ("el archivo", [a["origen"] for a in self.archivos]), ("el guion", self.guiones)]
		for que, rutas in listas:
			r += [f"No se encuentra {que}: {x}" for x in rutas if not Path(x).exists()]
		if self.instalacion.nvda and not Path(self.instalacion.nvda).exists():
			r.append(f"No se encuentra NVDA: {self.instalacion.nvda}")
		if self.instalacion.nvda_config and not Path(self.instalacion.nvda_config).is_dir():
			r.append(f"No se encuentra la configuración de NVDA: {self.instalacion.nvda_config}")
		i = self.instalacion
		for c in (i.cuenta, i.segunda_cuenta):
			if i.activa and c and (len(c) > 20 or set(c) & set('"/\\[]:;|=,+*?<>@')):
				r.append(f"El nombre de cuenta «{c}» no vale: como mucho 20 letras y sin signos raros.")
		if i.activa and i.cuenta and i.cuenta.lower() == i.segunda_cuenta.lower():
			r.append("Las dos cuentas no pueden llamarse igual.")
		for c in (i.cuenta, i.segunda_cuenta):
			if i.activa and c and c.lower() == i.equipo.lower():
				# Windows confunde la cuenta con el equipo: la crea sin permisos de administrador y no ejecuta el primer inicio
				r.append(f"El equipo y la cuenta no pueden llamarse igual: cambia uno de los dos «{c}».")
			if i.activa and c.lower() in RESERVADAS:
				r.append(f"El nombre de cuenta «{c}» lo usa el propio Windows. Elige otro.")
		if i.activa and i.borrar_disco and 0 < i.particion_windows < 64:
			r.append("Para Windows hacen falta al menos 64 GB. Pon más o déjalo en 0.")
		if i.activa and i.equipo and (len(i.equipo) > 15 or not all(c.isascii() and (c.isalnum() or c == "-") for c in i.equipo) or i.equipo.isdigit()):
			r.append("El nombre del equipo no vale: como mucho 15 letras sin acentos, números o guiones.")
		return r

	def resumen(self, vivo: bool = False) -> str:
		"""La receta contada con palabras, para repasarla antes de crear nada. ``vivo``: solo lo que se puede hacer en un Windows en marcha."""
		def lista(titulo, cosas):
			return [f"{titulo}: {len(cosas)}"] + [f"- {c}" for c in cosas] + [""] if cosas else []
		def nombres(s):
			return [e.nombre for e in self.elegidos(s) if not (vivo and e.datos.get("solo_iso"))] + self.crudos(s)
		t = [f"Receta: {self.nombre}", f"Windows de partida: {', '.join(self.ediciones) or self.edicion or 'sin elegir'}", ""]
		t += lista("Aplicaciones que se quitan", nombres("aplicaciones") + nombres("especiales"))
		t += lista("Componentes que se quitan", nombres("componentes"))
		t += lista("Características", nombres("caracteristicas"))
		t += lista("Servicios que se desactivan", nombres("servicios"))
		t += lista("Ajustes que se cambian", nombres("ajustes"))
		t += lista("Tareas programadas que se desactivan", nombres("tareas"))
		t += lista("Archivos de registro propios", self.registros)
		t += lista("Idiomas y herramientas de Microsoft que se instalan", [e.nombre for e in self.elegidos("anadir")])
		if vivo:
			t += lista("Programas que se instalan", [nombre_de_programa(w) for w in self.winget])
			avisos = [f"{e.nombre}: {e.ojo}" for s in (*catalogo.SECCIONES, "winget") for e in self.elegidos(s) if e.ojo and not e.datos.get("solo_iso")]
			avisos += [f"No van juntos: «{a}» y «{b}». Quedará el segundo." for a, b in self.choques()]
			return "\n".join(t[:1] + t[2:] + (["Avisos:"] + [f"- {a}" for a in avisos] if avisos else [])).strip() + "\n"
		t += lista("Carpetas de controladores", self.controladores)
		t += lista("Actualizaciones", self.actualizaciones)
		t += lista("Programas que se instalan en el primer inicio", [Path(p["archivo"]).name for p in self.programas] + [nombre_de_programa(w) for w in self.winget])
		t += lista("Archivos que se copian", [f"{a['origen']} en C:\\{a['destino']}" for a in self.archivos])
		t += lista("Guiones propios", self.guiones)
		i, auto = self.instalacion, []
		if i.narrador:
			auto.append("El Narrador habla desde la primera pantalla del instalador")
		if i.narrador_sesion:
			auto.append("El Narrador habla en la pantalla de inicio de sesión")
		if i.nvda and i.nvda_config and i.nvda_instalador:
			auto.append("NVDA habla durante la instalación, con tu voz y tu configuración")
		if i.nvda:
			auto.append("NVDA se instala solo" + (f" con tu configuración y {len(i.nvda_complementos)} complementos" if i.nvda_config else "") + " y arranca al iniciar sesión")
		if i.wifi:
			auto.append(f"Se conecta solo a la wifi {i.wifi}")
		if i.activa:
			auto.append("Borra entero el disco 0 e instala ahí" if i.borrar_disco else "El disco lo eliges tú durante la instalación")
			auto += [f"{i.particion_windows} GB para Windows y el resto en una unidad de datos"] if i.borrar_disco and i.particion_windows else []
			auto += [f"Cuenta local: {i.cuenta}" + (", entra sola la primera vez" if i.entrar_solo else "")] if i.cuenta else []
			auto += [f"Segunda cuenta, sin permisos de administrador: {i.segunda_cuenta}"] if i.segunda_cuenta else []
			auto += [f"Nombre del equipo: {i.equipo}"] if i.equipo else []
			auto += ["Sin comprobar TPM, arranque seguro, memoria ni procesador"] if i.omitir_requisitos else []
		t += lista("Instalación", auto)
		avisos = self.avisos()
		if avisos:
			t += ["Avisos:"] + [f"- {a}" for a in avisos]
		return "\n".join(t).strip() + "\n"


def orden_winget(id_: str) -> str:
	return f"winget install --id {id_} -e --silent --accept-package-agreements --accept-source-agreements"


def sin_admin(id_: str) -> bool:
	"""¿Se niega a instalarse como administrador? Entonces se deja para la siguiente vez que se inicie sesión."""
	e = catalogo.buscar("winget", id_)
	return bool(e and e.datos.get("sin_admin"))


def nombre_de_programa(id_: str) -> str:
	e = catalogo.buscar("winget", id_)
	return e.nombre if e else id_


def _rellenar(objeto, d: dict, saltar: set[str]) -> None:
	for c in fields(objeto):
		if c.name in saltar or c.name not in d:
			continue
		valor, actual = d[c.name], getattr(objeto, c.name)
		if type(valor) is not type(actual):
			continue
		if isinstance(valor, list):
			tipo = dict if c.name in ("programas", "archivos") else str
			valor = [x for x in valor if isinstance(x, tipo)]
			if c.name == "programas":
				valor = [x for x in valor if isinstance(x.get("archivo"), str)]
			if c.name == "archivos":
				valor = [x for x in valor if isinstance(x.get("origen"), str) and isinstance(x.get("destino"), str)]
		setattr(objeto, c.name, valor)
