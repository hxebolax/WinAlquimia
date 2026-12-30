"""El motor sin tocar Windows: recetas, respuestas, registro de mentira y un DISM de mentira."""
import ctypes
import json
import os
import winreg
import xml.dom.minidom
from ctypes import wintypes
from pathlib import Path

import pytest

from app.services import catalogo, imagen, obrero, registro_windows, respuesta
from app.services.receta import Receta


@pytest.fixture
def colmenas(tmp_path):
	"""Cuatro registros vacíos en archivos propios, sin permisos de administrador y sin rozar el del equipo."""
	cargar = ctypes.WinDLL("advapi32").RegLoadAppKeyW
	cargar.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
	abiertas = {}
	for c in registro_windows.ARCHIVOS:
		h = ctypes.c_void_p()
		assert cargar(str(tmp_path / c), ctypes.byref(h), 0xF003F, 0, 0) == 0
		abiertas[c] = h.value
	yield lambda c: (abiertas[c], "")
	for h in abiertas.values():
		winreg.CloseKey(h)


def valor(abrir, colmena, clave, nombre):
	raiz, _ = abrir(colmena)
	with winreg.OpenKey(raiz, clave) as k:
		return winreg.QueryValueEx(k, nombre)[0]


def test_catalogo_sin_repetidos_y_explicado():
	for s in catalogo.SECCIONES:
		ids = [e.id for e in catalogo.elementos(s)]
		assert ids and len(ids) == len(set(ids))
		for e in catalogo.elementos(s):
			assert e.nombre and e.que.endswith((".", "?")) and (not e.ojo or e.ojo.endswith(".")), e.id
			assert set(e.perfiles) <= {p["id"] for p in catalogo.perfiles()}


def test_perfiles_crecen_y_respetan_el_lector_de_pantalla():
	antes = 0
	for p in ("limpio", "ligero", "minimo"):
		r = Receta()
		r.aplicar_perfil(p)
		n = sum(len(getattr(r, s)) for s in catalogo.SECCIONES)
		assert n > antes
		antes = n
		assert not {"Language.OCR", "Language.TextToSpeech", "Language.Speech", "Windows.WinOcr"} & set(r.componentes)


def test_receta_va_y_vuelve(tmp_path):
	r = Receta(nombre="Prueba", origen="C:\\x.iso", indice=6)
	r.aplicar_perfil("ligero")
	r.instalacion.activa, r.instalacion.cuenta = True, "Ana"
	r.guardar(tmp_path / "r.json")
	assert Receta.abrir(tmp_path / "r.json") == r


def test_receta_ajena_no_rompe():
	r = Receta.de_dict({"indice": "seis", "aplicaciones": [1, "x", None], "programas": [{}, {"archivo": "a.exe"}], "raro": 1, "instalacion": {"activa": "si"}})
	assert r.indice == 0 and r.aplicaciones == ["x"] and r.programas == [{"archivo": "a.exe"}] and r.instalacion.activa is False
	with pytest.raises(ValueError):
		Receta.de_dict([])


def test_registro_escribe_todo_el_catalogo(colmenas):
	r = Receta()
	for s in ("servicios", "ajustes"):
		setattr(r, s, [e.id for e in catalogo.elementos(s)])
	for s in catalogo.elementos("servicios")[:3]:
		with winreg.CreateKey(colmenas("SYSTEM")[0], rf"Services\{s.id}") as k:
			winreg.SetValueEx(k, "Start", 0, winreg.REG_DWORD, 2)
	fallos, informe = [], []

	def intentar(que, f):
		try:
			f()
		except (OSError, ValueError, KeyError) as e:
			fallos.append((que, e))

	obrero.aplicar_registro(r, intentar, informe, colmenas)
	assert not fallos
	assert valor(colmenas, "SYSTEM", r"Services\DiagTrack", "Start") == 4
	assert valor(colmenas, "USUARIO", r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced", "HideFileExt") == 0
	with pytest.raises(FileNotFoundError):                 # un servicio que no estaba no se inventa
		winreg.OpenKey(colmenas("SYSTEM")[0], r"Services\Spooler")


def test_borrar_clave_con_hijas(colmenas):
	winreg.CreateKey(colmenas("SOFTWARE")[0], r"A\B\C").Close()
	assert registro_windows.borrar_clave("SOFTWARE", "A", colmenas)
	assert not registro_windows.borrar_clave("SOFTWARE", "A", colmenas)


def test_traducir_reg_nunca_apunta_a_este_equipo():
	texto, saltadas = registro_windows.traducir_reg("\n".join([
		"Windows Registry Editor Version 5.00", "", r"[HKEY_CURRENT_USER\Software\X]", '"a"=dword:1', r"[-HKEY_LOCAL_MACHINE\SOFTWARE\Y]",
		r"[HKEY_LOCAL_MACHINE\SYSTEM\CurrentControlSet\Services\Z]", '"Start"=dword:4', r"[HKEY_LOCAL_MACHINE\SAM\Malo]", '"b"=dword:1', r"[HKEY_LOCAL_MACHINE\SOFTWAREFALSO\K]", '"c"=dword:1']))
	assert r"[HKEY_LOCAL_MACHINE\WINALQUIMIA_USUARIO\Software\X]" in texto and r"[-HKEY_LOCAL_MACHINE\WINALQUIMIA_SOFTWARE\Y]" in texto
	assert r"[HKEY_LOCAL_MACHINE\WINALQUIMIA_SYSTEM\ControlSet001\Services\Z]" in texto
	assert saltadas == [r"HKEY_LOCAL_MACHINE\SAM\Malo", r"HKEY_LOCAL_MACHINE\SOFTWAREFALSO\K"] and '"b"' not in texto and '"c"' not in texto
	assert all("WINALQUIMIA_" in x for x in texto.splitlines() if x.startswith("["))


def test_respuesta_bien_formada_y_sin_sorpresas():
	r = Receta(indice=6)
	assert not respuesta.hace_falta(r)
	i = r.instalacion
	i.activa, i.cuenta, i.equipo, i.omitir_requisitos, i.narrador = True, "Ana & Luis", "SALON", True, True
	x = respuesta.generar(r, contrasena="secreto<1>", indice=6)
	xml.dom.minidom.parseString(x)
	assert "WillWipeDisk" not in x and "secreto" not in x and "Ana &amp; Luis" in x and "Narrator.exe" in x and "<Value>6</Value>" in x
	i.borrar_disco = True
	assert "<WillWipeDisk>true</WillWipeDisk>" in respuesta.generar(r) and "BORRARÁ" in r.avisos()[0]


def test_narrador_en_el_inicio_de_sesion():
	"""Va en el archivo de respuestas, en la parte común del registro: no hace falta abrir la imagen ni ser administrador."""
	r = Receta(indice=1)
	r.instalacion.narrador_sesion = True
	assert respuesta.hace_falta(r) and not r.toca_imagen
	x = respuesta.generar(r)
	xml.dom.minidom.parseString(x)
	assert 'pass="specialize"' in x and "Microsoft-Windows-Deployment" in x and r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility" in x and "/d narrator" in x


def test_primer_inicio():
	r = Receta(programas=[{"archivo": r"D:\cosas\Visor 50%.msi", "argumentos": "/qn"}], winget=["VideoLAN.VLC"])
	r.ajustes = ["menu_clasico"]
	g = respuesta.guion_primer_inicio(r)
	assert r'msiexec /i "C:\WinAlquimia\Programas\00_Visor 50%%.msi" /qn' in g and "winget install --id VideoLAN.VLC" in g and "reg add" in g and g.count("\r\n") == g.count("\n")


# ── Un trabajo entero con un DISM de mentira ─────────────────────────────────
APPS = "Microsoft.BingNews_4.1_neutral_~_8wekyb3d8bbwe Microsoft.Windows.Photos_24_neutral_~_8wekyb3d8bbwe".split()


class DismFalso:
	def __init__(self, falla=""):
		self.ordenes, self.falla = [], falla

	def __call__(self, *a):
		self.ordenes.append(a)
		if self.falla and self.falla in " ".join(a):
			raise OSError("fallo de mentira")
		if a[0] == "/Export-Image":
			destino = Path(next(x for x in a if x.startswith("/DestinationImageFile:")).split(":", 1)[1])
			destino.parent.mkdir(parents=True, exist_ok=True)
			destino.write_bytes(b"MSWIM")
		if "/Get-ProvisionedAppxPackages" in a:
			return "\r\n".join(f"DisplayName : x\r\nPackageName : {p}" for p in APPS)
		if "/Get-Capabilities" in a:
			return "Capability Identity : MathRecognizer~~~~0.0.1.0\r\nState : Installed\r\n\r\nCapability Identity : WMIC~~~~\r\nState : Not Present\r\n"
		if "/Get-Features" in a:
			return "Feature Name : NetFx3\r\nState : Disabled with Payload Removed\r\n\r\nFeature Name : Recall\r\nState : Enabled\r\n"
		return ""


@pytest.fixture
def disco(tmp_path):
	d = tmp_path / "windows"
	(d / "sources").mkdir(parents=True)
	xml_ = "<WIM><IMAGE INDEX='6'><DISPLAYNAME>Windows 11 Pro</DISPLAYNAME><WINDOWS><ARCH>9</ARCH><LANGUAGES><DEFAULT>es-ES</DEFAULT></LANGUAGES></WINDOWS></IMAGE></WIM>".encode("utf-16")
	cabecera = bytearray(208)
	cabecera[:5] = b"MSWIM"
	cabecera[72:88] = len(xml_).to_bytes(8, "little") + (208).to_bytes(8, "little")
	(d / "sources" / "install.wim").write_bytes(bytes(cabecera) + xml_)
	(d / "sources" / "boot.wim").write_bytes(b"x")
	return d


def trabajar(tmp_path, disco, receta, falso, monkeypatch, accion="crear"):
	receta.origen, receta.indice = str(disco), 6
	monkeypatch.setattr(obrero.iso, "crear_iso", lambda carpeta, destino, *a: (visto.update({p.relative_to(carpeta).as_posix() for p in carpeta.rglob("*") if p.is_file()}), Path(destino).write_bytes(b"iso"), 3)[-1])
	monkeypatch.setattr(obrero.registro_windows, "cargar", lambda m: None)
	monkeypatch.setattr(obrero.registro_windows, "soltar", lambda: [])
	monkeypatch.setattr(obrero, "aplicar_registro", lambda *a: None)
	monkeypatch.setattr(obrero.Obrero, "_espacio", lambda self, *_a: None)
	visto = set()
	(tmp_path / "t").mkdir()
	e = {"receta": receta.a_dict(), "destino": str(tmp_path / "sale.iso"), "trabajo": str(tmp_path / "t"), "progreso": str(tmp_path / "p.jsonl"), "cancelar": str(tmp_path / "no")}
	o = obrero.Obrero(e, falso)
	bien = o.ejecutar(accion)
	lineas = [json.loads(x) for x in (tmp_path / "p.jsonl").read_text(encoding="utf-8").splitlines()]
	assert not list((tmp_path / "t").iterdir()), "la carpeta de trabajo no se ha limpiado"
	return bien, lineas, visto


def test_trabajo_completo(tmp_path, disco, monkeypatch):
	r = Receta(aplicaciones=["Microsoft.BingNews", "Clipchamp.Clipchamp"], componentes=["MathRecognizer", "WMIC"], caracteristicas=["NetFx3", "Recall"], ajustes=["menu_clasico"])
	r.instalacion.activa = True
	falso = DismFalso()
	bien, lineas, visto = trabajar(tmp_path, disco, r, falso, monkeypatch)
	assert bien, lineas[-1]
	todo = [" ".join(o) for o in falso.ordenes]
	assert any("/Remove-ProvisionedAppxPackage /PackageName:Microsoft.BingNews_" in o for o in todo) and not any("Photos" in o for o in todo)
	assert any("/Remove-Capability" in o and "MathRecognizer" in o for o in todo) and not any("/Remove-Capability" in o and "WMIC" in o for o in todo)
	assert any("/Enable-Feature /FeatureName:NetFx3" in o and "/LimitAccess" in o for o in todo) and any("/Disable-Feature /FeatureName:Recall" in o for o in todo)
	assert any(o.startswith("/Unmount-Image") and "/Commit" in o for o in todo) and not any("/Discard" in o for o in todo)
	assert {"sources/install.wim", "autounattend.xml", "sources/$OEM$/$1/WinAlquimia/primer_inicio.cmd"} <= visto
	pasos = [x for x in lineas if "paso" in x]
	assert pasos[-1]["paso"] == pasos[-1]["pasos"] == len(pasos)


def test_un_fallo_suelto_no_para_el_trabajo(tmp_path, disco, monkeypatch):
	bien, lineas, _ = trabajar(tmp_path, disco, Receta(aplicaciones=["Microsoft.BingNews"], componentes=["MathRecognizer"]), DismFalso("BingNews"), monkeypatch)
	assert bien and lineas[-1]["fallidos"] == ["Quitar Noticias"]


def test_un_fallo_grave_no_deja_nada_montado(tmp_path, disco, monkeypatch):
	falso = DismFalso("/Commit")
	bien, lineas, _ = trabajar(tmp_path, disco, Receta(aplicaciones=["Microsoft.BingNews"]), falso, monkeypatch)
	assert not bien and lineas[-1]["fin"] == "error" and "/Discard" in falso.ordenes[-1] and not (tmp_path / "sale.iso").exists()


def test_sin_tocar_la_imagen_no_se_usa_dism(tmp_path, disco, monkeypatch):
	r = Receta()
	r.instalacion.narrador = True
	falso = DismFalso()
	bien, _, visto = trabajar(tmp_path, disco, r, falso, monkeypatch)
	assert bien and not falso.ordenes and {"sources/install.wim", "autounattend.xml"} <= visto


def test_analizar(tmp_path, disco, monkeypatch):
	bien, lineas, _ = trabajar(tmp_path, disco, Receta(), DismFalso(), monkeypatch, "analizar")
	datos = next(x["analisis"] for x in lineas if "analisis" in x)
	assert bien and datos["aplicaciones"] == ["Microsoft.BingNews", "Microsoft.Windows.Photos"] and datos["componentes"] == ["MathRecognizer~~~~0.0.1.0"] and datos["caracteristicas"] == {"NetFx3": False, "Recall": True}


def test_imagen_danada(tmp_path):
	(tmp_path / "x.wim").write_bytes(b"MSWIM" + bytes(300))
	with pytest.raises(imagen.ImagenNoValida):
		imagen.ediciones(tmp_path / "x.wim")


def test_limpieza_antes_de_los_componentes_y_mensaje_claro(tmp_path, disco, monkeypatch):
	"""Windows no limpia una imagen con cambios a medias: va antes, y si aun así no puede, se explica sin códigos."""
	import inspect

	from app.services.obrero import Obrero
	codigo = inspect.getsource(Obrero._cambiar_windows)
	assert codigo.index("self._limpiar") < codigo.index("self._componentes()")
	o = Obrero.__new__(Obrero)

	def falla(*_a):
		raise OSError("DISM, código 0x800f0806. pending")
	o._en_imagen = falla
	with pytest.raises(OSError, match="primer arranque"):
		o._limpiar()


def test_borrar_a_la_fuerza(tmp_path):
	import stat

	from app.services import permisos
	d = tmp_path / "carpeta" / "dentro"
	d.mkdir(parents=True)
	(d / "a.txt").write_text("a")
	os.chmod(d / "a.txt", stat.S_IREAD)
	permisos.borrar(tmp_path / "carpeta")
	assert not (tmp_path / "carpeta").exists()


def test_borrar_no_toca_lo_que_hay_detras_de_un_enlace(tmp_path, monkeypatch):
	"""Una imagen de Windows lleva enlaces a C:\\ProgramData y a C:\\Users: al borrarla, lo de verdad ni se toca."""
	import _winapi
	import stat

	from app.services import obrero, permisos
	fuera = tmp_path / "real"
	fuera.mkdir()
	(fuera / "importante.txt").write_text("a")
	os.chmod(fuera, stat.S_IREAD)
	monkeypatch.setattr(obrero.time, "sleep", lambda _s: None)
	for borra in (permisos.borrar, obrero.borrar_arbol):
		d = tmp_path / "trabajo"
		d.mkdir()
		_winapi.CreateJunction(str(fuera), str(d / "enlace"))
		borra(d)
		assert not d.exists() and (fuera / "importante.txt").read_text() == "a"
	# y aunque el enlace no se deje borrar, no se cambia nada al otro lado
	d = tmp_path / "trabajo"
	d.mkdir()
	_winapi.CreateJunction(str(fuera), str(d / "enlace"))

	def negado(ruta, onexc):
		def f(_r):
			raise PermissionError
		onexc(f, str(d / "enlace"), None)
	monkeypatch.setattr(obrero.shutil, "rmtree", negado)
	obrero.borrar_arbol(d)
	assert fuera.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
	os.rmdir(d / "enlace")
	os.chmod(fuera, stat.S_IWRITE)


# ── Varias ediciones, tareas programadas, idiomas y herramientas ─────────────
def _con_ediciones(disco, *nombres):
	xml_ = ("<WIM>" + "".join(f"<IMAGE INDEX='{n}'><DISPLAYNAME>{x}</DISPLAYNAME><WINDOWS><ARCH>9</ARCH><LANGUAGES><DEFAULT>es-ES</DEFAULT></LANGUAGES></WINDOWS></IMAGE>" for n, x in nombres) + "</WIM>").encode("utf-16")
	cabecera = bytearray(208)
	cabecera[:5] = b"MSWIM"
	cabecera[72:88] = len(xml_).to_bytes(8, "little") + (208).to_bytes(8, "little")
	(disco / "sources" / "install.wim").write_bytes(bytes(cabecera) + xml_)


def test_varias_ediciones_a_la_vez(tmp_path, disco, monkeypatch):
	_con_ediciones(disco, (1, "Windows 11 Home"), (4, "Windows 11 Education"), (6, "Windows 11 Pro"))
	r = Receta(aplicaciones=["Microsoft.BingNews"], ediciones=["Windows 11 Home", "Windows 11 Pro"], edicion="Windows 11 Pro")
	r.instalacion.activa = True
	falso = DismFalso()
	bien, lineas, visto = trabajar(tmp_path, disco, r, falso, monkeypatch)
	assert bien, lineas[-1]
	todo = [" ".join(o) for o in falso.ordenes]
	assert sum("/Mount-Image" in o for o in todo) == 2 and any("/Index:2" in o for o in todo)
	assert [o.split("/SourceIndex:")[1].split()[0] for o in todo if "/Export-Image" in o] == ["1", "6", "1", "2"]
	assert "Windows 11 Home: Quitar Noticias" in lineas[-1]["informe"] and "Windows 11 Pro: Quitar Noticias" in lineas[-1]["informe"]
	assert "sources/ei.cfg" in visto
	pasos = [x for x in lineas if "paso" in x]
	assert pasos[-1]["paso"] == pasos[-1]["pasos"] == len(pasos)


def test_quedarse_con_algunas_ediciones_sin_permisos(tmp_path, disco, monkeypatch):
	_con_ediciones(disco, (1, "Windows 11 Home"), (6, "Windows 11 Pro"))
	hecho = []
	monkeypatch.setattr(obrero.wim, "exportar", lambda origen, indice, destino, **_k: (hecho.append(indice), destino.write_bytes(b"MSWIM")))
	falso = DismFalso()
	bien, lineas, visto = trabajar(tmp_path, disco, Receta(ediciones=["Windows 11 Home"]), falso, monkeypatch)
	assert bien and not falso.ordenes and hecho == [1] and "sources/install.wim" in visto
	pasos = [x for x in lineas if "paso" in x]
	assert pasos[-1]["paso"] == pasos[-1]["pasos"]


def test_con_varias_ediciones_la_elige_quien_instala():
	r = Receta(edicion="Windows 11 Pro")
	r.instalacion.activa = True
	x = respuesta.generar(r, indice=0)
	assert "/IMAGE/INDEX" not in x and "<ProductKey>" not in x and "ImageInstall" not in x
	r.instalacion.borrar_disco = True
	x = respuesta.generar(r, indice=0)
	assert "<InstallTo>" in x and "/IMAGE/INDEX" not in x


def test_tareas_e_idiomas_en_el_primer_inicio():
	r = Receta(tareas=["experiencia", r"=\Microsoft\Windows\Rara\Tarea"], anadir=["idioma_en", "rsat_dns"], edicion="Windows 11 Home")
	assert not r.toca_imagen and r.cambia_windows
	g = respuesta.guion_primer_inicio(r)
	assert r'schtasks /Change /TN "\Microsoft\Windows\Customer Experience Improvement Program\Consolidator" /Disable' in g and r'"\Microsoft\Windows\Rara\Tarea" /Disable' in g
	assert "Install-Language en-US" in g and "/capabilityname:Rsat.Dns.Tools~~~~0.0.1.0" in g
	assert any("Internet" in a for a in r.avisos()) and any("Home" in a for a in r.avisos())
	assert "Servidor DNS" in r.resumen()
	assert Receta.de_dict(r.a_dict()) == r


def test_tareas_de_una_imagen(tmp_path):
	from app.services import tareas_programadas

	d = tmp_path / "Windows" / "System32" / "Tasks" / "Microsoft" / "Windows" / "Maps"
	d.mkdir(parents=True)
	(d / "MapsToastTask").write_text("x")
	assert tareas_programadas.de_una_imagen(tmp_path) == [r"\Microsoft\Windows\Maps\MapsToastTask"]
	assert tareas_programadas.de_una_imagen(tmp_path / "nada") == []
