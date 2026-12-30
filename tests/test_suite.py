"""Los módulos de la suite: imágenes, discos, NVDA, wifi, Windows PE y este Windows. Nada toca discos ni ajustes reales."""
import ctypes
import json
import subprocess
import winreg
import xml.dom.minidom
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import catalogo, dependencias, discos, grabar, mudo, nvda, pe, red, respuesta, vivo, wim
from app.services import registro_windows as rw
from app.services.colmena import Colmena
from app.services.obrero import Obrero
from app.services.receta import Receta
from tests.test_motor import colmenas  # noqa: F401


def test_wim_ida_y_vuelta(tmp_path):
	origen, fuera = tmp_path / "o", tmp_path / "f"
	(origen / "Windows" / "Año").mkdir(parents=True)
	(origen / "Windows" / "Año" / "ñandú.txt").write_text("hola", encoding="utf-8")
	fuera.mkdir()
	wim.capturar(str(origen), tmp_path / "a.wim", "Una")
	wim.exportar(tmp_path / "a.wim", 1, tmp_path / "b.wim", "maxima")
	(tmp_path / "nuevo.txt").write_text("x", encoding="utf-8")
	wim.actualizar(tmp_path / "b.wim", 1, [f'add "{tmp_path / "nuevo.txt"}" "\\con espacio.txt"'])
	wim.verificar(tmp_path / "b.wim")
	wim.extraer(tmp_path / "b.wim", 1, fuera, ["\\Windows\\Año\\ñandú.txt", "\\con espacio.txt"])
	assert {p.name for p in fuera.rglob("*.txt")} == {"ñandú.txt", "con espacio.txt"}
	with pytest.raises(OSError):
		wim.verificar(tmp_path / "no.wim")


def test_colmena_sin_permisos_de_administrador(tmp_path):
	h = ctypes.c_void_p()
	assert ctypes.WinDLL("advapi32").RegLoadAppKeyW(str(tmp_path / "S"), ctypes.byref(h), 0xF003F, 0, 0) == 0        # un registro vacío
	winreg.CloseKey(h.value)
	with Colmena(tmp_path / "S") as c:
		c.poner("A\\Ñ", "texto", "hola")
		c.poner("A\\Ñ", "numero", 7)
		c.crear("A\\B\\C")
		c.guardar(tmp_path / "S1")
	with Colmena(tmp_path / "S1") as c:
		assert c.texto("A\\Ñ", "texto") == "hola" and c.numero("A\\Ñ", "numero") == 7 and set(c.hijas("A")) == {"Ñ", "B"}
		assert c.borrar("A\\B") and not c.existe("A\\B\\C") and not c.borrar("A\\B")


def test_dependencias_de_un_programa_real():
	import os
	directas, tardias, _ = dependencias.importa(Path(os.environ["SystemRoot"]) / "System32" / "notepad.exe")
	assert "kernel32.dll" in {d.lower() for d in directas | tardias} or any(d.startswith("api-ms-") for d in directas)


def test_programa_mudo_es_un_ejecutable():
	b = mudo.ejecutable()
	assert b[:2] == b"MZ" and b[int.from_bytes(b[60:64], "little"):][:4] == b"PE\0\0"


INI = """schemaVersion = 13
[general]
	language = es
	showWelcomeDialogAtStartup = True
[speech]
	synth = tiresias
	outputDevice = Mis altavoces
	[[tiresias]]
		rate = 80
[audio]
	outputDevice = Mis altavoces
[remote]
	[[connections]]
		key = SECRETO
	[[controlServer]]
		password = SECRETO
[update]
	autoCheck = True
[vision]
	[[screenCurtain]]
		autoEnable = True
"""


def test_nvda_no_se_lleva_claves_ni_tarjeta_de_sonido():
	for silencioso in (True, False):
		t = nvda.sanear(INI, silencioso)
		assert "SECRETO" not in t and "altavoces" not in t and "rate = 80" in t and "language = es" in t
		assert nvda.sintetizador(t) == "tiresias" and t.count("[update]") == 1
	assert "showWelcomeDialogAtStartup = False" in nvda.sanear(INI) and "askedAllowUsageStats = True" in nvda.sanear(INI)
	assert "autoCheck = True" in nvda.sanear(INI, False)


def test_nvda_copia_solo_lo_elegido(tmp_path):
	c = tmp_path / "nvda"
	for n in ("voz", "juego", "viejo"):
		(c / "addons" / n).mkdir(parents=True)
		(c / "addons" / n / "manifest.ini").write_text(f'name = {n}\nsummary = "{n.title()}"\nversion = 1.0\n', encoding="utf-8")
	(c / "addons" / "voz" / "synthDrivers").mkdir()
	(c / "addons" / "voz" / "synthDrivers" / "tiresias.py").write_text("", encoding="utf-8")
	(c / "nvda.ini").write_text(INI, encoding="utf-8")
	(c / "addonsState.json").write_text(json.dumps({"disabledAddons": ["viejo"]}), encoding="utf-8")
	assert [x.carpeta for x in nvda.complementos(c) if x.voces] == ["voz"]
	assert set(nvda.recomendados(c)) == {"voz", "juego"}
	nvda.copiar_configuracion(c, tmp_path / "d", ["voz", "juego"], solo_voces=True)
	assert [p.name for p in (tmp_path / "d" / "addons").iterdir()] == ["voz"]
	assert "SECRETO" not in (tmp_path / "d" / "nvda.ini").read_text(encoding="utf-8")


def test_wifi_se_entiende_en_cualquier_idioma():
	redes = red.entender("Nombre de interfaz : Wi-Fi\n\nSSID 1 : Casa: Ñ\n    Autenticación : WPA2-Personal\n    Cifrado : CCMP\n    Señal : 40%\n    Señal : 88%\n"
						 "SSID 2 : Bar\n    Authentication : Open\n    Signal : 90%\nSSID 3 : \n    Signal : 10%\n")
	assert [(r.nombre, r.abierta, r.senal) for r in redes] == [("Bar", True, 90), ("Casa: Ñ", False, 88)]
	x = red.perfil("A&B", "cl<ave", True)
	assert xml.dom.minidom.parseString(x) and "WPA3SAE" in x and "cl&lt;ave" in x


def test_nunca_se_elige_el_disco_de_windows(monkeypatch):
	mio, usb = discos.Disco(1, "Interno", "NVMe", 10 ** 12, False, True), discos.Disco(2, "Lápiz", "USB", 10 ** 10, True, False)
	monkeypatch.setattr(discos, "listar", lambda: [mio, usb])
	assert discos.buscar(usb.firma) is usb
	for mala in (mio.firma, [2, "Otro", 10 ** 10], [3, "Lápiz", 10 ** 10]):
		with pytest.raises(discos.DiscoCambiado):
			discos.buscar(mala)


def test_ordenes_de_particiones():
	p = [discos.Particion(300, "fat32", "ARRANQUE", True, True), discos.Particion(0, "ntfs", "Windows")]
	gpt, mbr, usb = discos._particiones(True, p, ["S", "T"], False), discos._particiones(False, p, ["S", "T"], False), discos._particiones(True, p, ["S", "T"], True)
	assert gpt[0] == "create partition efi size=300" and "active" not in gpt and gpt[3] == "create partition primary"
	assert "active" in mbr and usb[0].startswith("create partition primary")


def test_los_discos_de_este_equipo_se_leen_sin_permisos():
	hay = discos.listar()
	assert sum(d.sistema for d in hay) == 1 and all(d.bytes for d in hay)


def test_grabar_copia_y_descubre_lo_estropeado(tmp_path):
	o, d = tmp_path / "o", tmp_path / "d"
	(o / "sources").mkdir(parents=True)
	(o / "sources" / "a.bin").write_bytes(b"x" * 9_000_001)
	(o / "vacio").write_bytes(b"")
	huellas = grabar.copiar(o, d, lambda _f: None, lambda: False)
	assert grabar.comprobar(huellas, lambda _f: None, lambda: False) == []
	(d / "sources" / "a.bin").write_bytes(b"x" * 9_000_000 + b"y")
	assert len(grabar.comprobar(huellas, lambda _f: None, lambda: False)) == 1


def test_arrancar_sin_pulsar_una_tecla(tmp_path):
	e = tmp_path / "efi" / "microsoft" / "boot"
	e.mkdir(parents=True)
	(tmp_path / "boot").mkdir()
	(e / "efisys.bin").write_bytes(b"pregunta")
	(e / "efisys_noprompt.bin").write_bytes(b"directo")
	(tmp_path / "boot" / "bootfix.bin").write_bytes(b"pregunta")
	grabar.sin_pulsar(tmp_path)
	assert (e / "efisys.bin").read_bytes() == b"directo" and not (tmp_path / "boot" / "bootfix.bin").exists()


def test_guion_del_windows_pe(tmp_path):
	c = pe.Constructor(pe.Opciones(instalacion=tmp_path / "i.wim", indice=1, trabajo=tmp_path / "t", destino=tmp_path / "b.wim", inicio=["start X:\\NVDA\\nvda.exe"]))
	(tmp_path / "t" / "nuevo" / "Windows" / "System32").mkdir(parents=True)
	c.guiones()
	g = next((tmp_path / "t").rglob("winalquimia.cmd")).read_text(encoding="utf-8", errors="replace")
	assert "wpeinit" in g and "X:\\NVDA\\nvda.exe" in g and "--escritorio" in g


def test_respuesta_con_todo_es_xml_correcto():
	r = Receta(indice=1, guiones=["C:\\x.cmd"])
	i = r.instalacion
	i.activa, i.cuenta, i.segunda_cuenta, i.entrar_solo, i.particion_windows, i.borrar_disco = True, "Ana & Co", "Otra", True, 100, True
	i.nvda, i.nvda_config, i.nvda_instalador = "C:\\NVDA", "C:\\NVDA\\config", True
	x = respuesta.generar(r, contrasena="a<b&c")
	xml.dom.minidom.parseString(x.encode("utf-8"))
	assert "Ana &amp; Co" in x and "Otra" in x and "pe.cmd" in x and "AutoLogon" in x and "102400" in x


def test_vivo_apunta_y_deshace(colmenas, tmp_path):  # noqa: F811
	d = vivo.Diario("", "Prueba", tmp_path)
	c = {"colmena": "USUARIO", "clave": "Software\\X", "valor": "a", "tipo": "REG_DWORD", "dato": 5}
	b = {"colmena": "USUARIO", "clave": "Software\\X", "valor": "b", "tipo": "REG_BINARY", "dato": "00ff"}
	rw.escribir({**c, "dato": 1}, colmenas)
	for x in (c, b, c):
		vivo.escribir(x, colmenas, d)
	assert len(d.datos["registro"]) == 2                    # lo que ya estaba igual no se apunta
	def lee(v):
		return vivo._leer(colmenas("USUARIO")[0], "Software\\X", v)
	assert lee("a")[0] == 5 and lee("b") == ["00ff", winreg.REG_BINARY]
	o = SimpleNamespace(datos={"diario": str(vivo.diarios(tmp_path)[0][0])}, pasos=0, informe=[], paso=lambda _t: None, avance=lambda _f: None, fallo=pytest.fail, hecho=lambda _t: None)
	with pytest.MonkeyPatch.context() as m:
		m.setattr(vivo, "abrir_vivo", lambda _sid: colmenas)
		vivo.deshacer(o)
	assert lee("a")[0] == 1 and lee("b") is None and not vivo.diarios(tmp_path)


def test_los_programas_tienen_nombre_en_el_resumen():
	e = catalogo.elementos("winget")[0]
	r = Receta(origen="C:\\x.iso", indice=1, winget=[e.id, "Raro.Programa"])
	assert e.nombre in r.resumen() and "Raro.Programa" in r.resumen(vivo=True) and "C:\\x.iso" not in r.resumen(vivo=True)


def test_las_ordenes_del_catalogo_no_llevan_comillas_escapadas():
	"""PowerShell no entiende \\' : la orden fallaría en el equipo de quien la use."""
	for a in catalogo.elementos("ajustes"):
		for orden in a.datos["primer_inicio"]:
			assert "\\'" not in orden, a.id
			assert orden.count("'") % 2 == 0 and orden.count('"') % 2 == 0, a.id


def test_quitar_un_valor_protegido_pide_mas_permisos(monkeypatch):
	"""En un Windows de verdad se podía escribir en una clave protegida, pero no deshacerlo."""
	class Clave:
		def __enter__(self):
			return self

		def __exit__(self, *_a):
			return False
	hechos = []

	def borra(k, valor):
		if isinstance(k, Clave):
			raise PermissionError(5, "Acceso denegado")
		hechos.append((k, valor))
	monkeypatch.setattr(rw, "winreg", SimpleNamespace(OpenKey=lambda *_a: Clave(), DeleteValue=borra, CloseKey=lambda h: hechos.append(h), KEY_SET_VALUE=2))
	monkeypatch.setattr(rw.permisos, "abrir_clave", lambda _raiz, _ruta: 77)
	rw.quitar_valor(1, "x", "Valor")
	assert hechos == [(77, "Valor"), 77]


@pytest.mark.parametrize(("cuenta", "segunda", "equipo", "mal"), [
	("Prueba", "", "PRUEBA", True), ("Ana", "Prueba", "prueba", True), ("Administrador", "", "SALON", True), ("Ana", "Luis", "SALON", False), ("", "", "", False)])
def test_nombres_de_cuenta_que_windows_no_admite(tmp_path, cuenta, segunda, equipo, mal):
	"""Con la cuenta y el equipo iguales, Windows crea la cuenta sin permisos y NVDA no llega a instalarse. Visto en una instalación."""
	r = Receta(origen=str(tmp_path), indice=1)
	r.instalacion.activa, r.instalacion.cuenta, r.instalacion.segunda_cuenta, r.instalacion.equipo = True, cuenta, segunda, equipo
	assert bool(r.problemas()) is mal


def test_la_clave_generica_solo_si_no_hay_otra():
	r = Receta(edicion="Windows 11 Pro")
	r.instalacion.activa = True
	assert "<Key>VK7JG" in respuesta.generar(r)
	r.instalacion.clave = "AAAAA-BBBBB-CCCCC-DDDDD-EEEEE"
	assert "<Key>AAAAA" in respuesta.generar(r)
	r.instalacion.clave, r.instalacion.sin_clave = "", False
	assert "<ProductKey>" not in respuesta.generar(r)
	r.instalacion.sin_clave, r.edicion = True, "Mi edición rara"
	assert "<ProductKey>" not in respuesta.generar(r)


def test_diskpart_dice_la_causa_y_no_deja_discos_a_medias(tmp_path, monkeypatch):
	texto = "Microsoft DiskPart\r\n\r\nDiskPart ha detectado un error: Acceso denegado.\r\nConsulte el registro de eventos del sistema para obtener más información.\r\n"
	assert discos.motivo(texto).endswith("Acceso denegado.")
	medias = tmp_path / "a.vhdx"
	medias.write_bytes(b"x")
	o = Obrero({"receta": Receta().a_dict(), "destino": "", "trabajo": str(tmp_path), "progreso": str(tmp_path / "p"), "cancelar": str(tmp_path / "c")})
	o.trabajo.mkdir(parents=True)
	o.vhds.append(medias)

	def falla(*_a):
		raise OSError("no estaba conectado")
	monkeypatch.setattr(discos, "soltar_vhd", falla)
	o.recoger()
	assert not medias.exists() and not o.vhds


def test_nvda_va_primero_y_no_espera_a_nadie():
	r = Receta()
	r.instalacion.nvda, r.instalacion.nvda_config, r.winget = "C:\\NVDA", "C:\\conf", ["7zip.7zip", "Git.Git"]
	guion = respuesta.guion_primer_inicio(r)
	assert "nvda_nvda_v1" in guion and "--install-silent" in guion and guion.count(":espera\r\n") == 1
	assert guion.index("nvda.exe") < guion.index(":espera") < guion.index("7zip.7zip")
	assert '%%d in ("C:\\Program Files"' in guion and "%%ProgramFiles" not in guion


def test_el_primer_inicio_sigue_aunque_algo_se_quede_abierto(tmp_path, monkeypatch):
	"""Un programa que no se cierra retiene su archivo de salida; con uno común, cmd se saltaba las órdenes siguientes."""
	hecho = tmp_path / "hecho.txt"
	monkeypatch.setattr(Receta, "primer_inicio", lambda _s: ['start "" /b ping -n 3 127.0.0.1', "cmd /c exit 5", f'copy nul "{hecho}"'])
	guion = respuesta.guion_primer_inicio(Receta()).replace("C:\\WinAlquimia\\primer_inicio.log", str(tmp_path / "x.log"))
	(tmp_path / "g.cmd").write_text(guion, encoding="utf-8", newline="")
	subprocess.run(["cmd.exe", "/c", str(tmp_path / "g.cmd")], creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL, timeout=30, check=False)
	assert hecho.exists() and "Resultado: 5" in (tmp_path / "x.log").read_text(encoding="utf-8", errors="replace")
