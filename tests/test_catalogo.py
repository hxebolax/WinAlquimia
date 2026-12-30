"""El catálogo: cifrado al compilar, categorías, ajustes que no van juntos y programas de este equipo."""
from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from app.core import cifrado, paths
from app.services import activacion, catalogo, programas, vivo
from app.services.receta import AL_ENTRAR, Receta

ARCHIVOS = sorted((paths.ruta_base() / "data" / "catalogo").glob("*.json"))


@pytest.fixture
def compilada(tmp_path, monkeypatch):
	"""Una carpeta como la que deja la compilación."""
	import setup_cx

	carpeta = tmp_path / "data" / "catalogo"
	carpeta.mkdir(parents=True)
	for a in ARCHIVOS:
		(carpeta / a.name).write_bytes(a.read_bytes())
	assert setup_cx.cifrar_catalogo(tmp_path) == len(ARCHIVOS)
	monkeypatch.setattr(paths, "CONGELADA", True)
	monkeypatch.setattr(paths, "ruta_base", lambda: tmp_path)
	return carpeta


def test_compilado_no_lleva_json_y_se_lee_igual(compilada):
	assert not list(compilada.glob("*.json"))
	for a in ARCHIVOS:
		assert catalogo.leer(a.stem) == json.loads(a.read_text(encoding="utf-8"))
		assert b"nombre" not in (compilada / f"{a.stem}.dat").read_bytes()


def test_un_catalogo_cambiado_no_se_acepta(compilada):
	ruta = compilada / "winget.dat"
	bueno = ruta.read_bytes()
	(compilada / "winget.json").write_text("[]", encoding="utf-8")            # un JSON al lado no lo sustituye
	assert catalogo.leer("winget")
	ruta.write_bytes(bueno[:-1] + bytes([bueno[-1] ^ 1]))
	with pytest.raises(cifrado.Danado, match="winget"):
		catalogo.leer("winget")
	(compilada / "ajustes.dat").write_bytes(bueno)                          # uno no puede pasar por otro
	with pytest.raises(cifrado.Danado):
		catalogo.leer("ajustes")
	ruta.unlink()
	with pytest.raises(cifrado.Danado):
		catalogo.leer("winget")


def test_programas_por_categorias():
	p = catalogo.elementos("winget")
	grupos = {e.grupo for e in p}
	assert len(p) > 400 and len(grupos) > 20 and "" not in grupos
	assert len({e.id.lower() for e in p}) == len(p) and len({e.nombre.lower() for e in p}) == len(p)
	for e in p:
		assert re.fullmatch(r"[\w.+\-]+", e.id), e.id
		assert e.que.endswith(".") and (not e.ojo or e.ojo.endswith(".")), e.id


def test_aplicaciones_por_grupos_y_con_comodines():
	assert all(e.grupo and e.patrones for e in catalogo.elementos("aplicaciones"))
	hp = catalogo.buscar("aplicaciones", "fab_hp")
	assert catalogo.encaja("AD2F1837.HPSupportAssistant", hp.patrones) and not catalogo.encaja("Microsoft.Paint", hp.patrones)
	assert catalogo.encaja("king.com.CandyCrushSaga", catalogo.buscar("aplicaciones", "juegos_regalo").patrones)
	# un comodín no puede llevarse nada de Windows
	for e in catalogo.elementos("aplicaciones"):
		for patron in (p for p in e.patrones if "*" in p):
			assert not any(catalogo.encaja(x, (patron,)) for x in ("Microsoft.WindowsStore", "Microsoft.SecHealthUI", "MicrosoftWindows.Client.CBS", "Microsoft.UI.Xaml.2.8")), patron


def test_ajustes_que_no_van_juntos():
	assert "dns_google" in catalogo.incompatibles("dns_cloudflare") and "dns_cifrado" not in catalogo.incompatibles("dns_cloudflare")
	assert "inicio_cuadricula" in catalogo.incompatibles("inicio_categorias") and "barra_vertical" in catalogo.incompatibles("barra_arriba")
	r = Receta(ajustes=["texto_125", "texto_150"])
	assert any("No van juntos" in a for a in r.avisos())
	for p in catalogo.perfiles():
		r = Receta()
		r.aplicar_perfil(p["id"])
		assert not r.choques(), p["id"]


def test_menu_clasico_vale_para_26h2():
	"""Desde 26H2 el menú nuevo lo pinta otro componente: con quitar solo el de antes ya no basta."""
	ordenes = " ".join(catalogo.buscar("ajustes", "menu_clasico").datos["primer_inicio"])
	assert "86ca1aa0-34aa-4e8b-a509-50c905bae2a2" in ordenes and "51668040-5e31-4023-bbe3-149163bd80f1" in ordenes


def test_lo_que_no_admite_administrador_se_deja_para_despues():
	o = Receta(winget=["Spotify.Spotify", "7zip.7zip"]).primer_inicio()
	assert o[0].startswith("winget install --id 7zip.7zip") and o[1].startswith("reg add") and AL_ENTRAR in o[1] and "Spotify.Spotify" in o[1]
	assert len(re.search('/d "([^"]+)"', o[1])[1]) < 260                    # Windows no hace caso a uno más largo


def test_lo_que_solo_vale_en_una_iso_no_se_anuncia_en_vivo():
	r = Receta(ajustes=["carpetas_d", "telemetria"])
	nombre = catalogo.buscar("ajustes", "carpetas_d").nombre
	assert nombre in r.resumen() and nombre not in r.resumen(vivo=True)


def test_programas_de_este_equipo(monkeypatch, tmp_path):
	monkeypatch.setattr(paths, "ruta_temporales", lambda: tmp_path)

	def winget(orden, **_k):
		(tmp_path / "x").touch()
		datos = {"Sources": [{"Packages": [{"PackageIdentifier": "videolan.vlc"}, {"PackageIdentifier": "Raro.Cosa"}], "SourceDetails": {"Name": "winget"}}, {"Packages": [{"PackageIdentifier": "9NBLGGH"}], "SourceDetails": {"Name": "msstore"}}]}
		with open(orden[orden.index("-o") + 1], "w", encoding="utf-8") as f:
			json.dump(datos, f)
		return SimpleNamespace(returncode=0)
	monkeypatch.setattr(programas.subprocess, "run", winget)
	assert programas.instalados() == (["VideoLAN.VLC"], ["Raro.Cosa"])
	assert not list(tmp_path.glob("programas_*"))

	def no_hay(*_a, **_k):
		raise FileNotFoundError
	monkeypatch.setattr(programas.subprocess, "run", no_hay)
	with pytest.raises(programas.SinWinget):
		programas.instalados()


# ── Licencia ─────────────────────────────────────────────────────────────────
def test_clave_de_producto(monkeypatch):
	assert activacion.normalizar("abcde fghij-12345 klmno pqrst") == "ABCDE-FGHIJ-12345-KLMNO-PQRST"
	assert not activacion.normalizar("ABCDE") and not activacion.normalizar("ABCDE-FGHIJ-12345-KLMNO-PQRST'; calc") and not activacion.normalizar("")
	hechas = []
	monkeypatch.setattr(vivo, "powershell", lambda o: hechas.append(o) or "")
	with pytest.raises(ValueError):
		activacion.poner_clave("no vale'")
	assert not hechas
	activacion.poner_clave("abcdefghij12345klmnopqrst")
	assert "ABCDE-FGHIJ-12345-KLMNO-PQRST" in hechas[0]


def test_los_errores_de_licencia_se_explican_sin_la_clave(monkeypatch):
	def falla(_orden):
		raise OSError("0xC004F050 El servicio notificó que la clave no es válida")
	monkeypatch.setattr(vivo, "powershell", falla)
	with pytest.raises(OSError, match="La clave no es válida") as e:
		activacion.poner_clave("ABCDE-FGHIJ-12345-KLMNO-PQRST")
	assert "ABCDE" not in str(e.value)


def test_explicar_la_licencia():
	t = activacion.explicar(activacion.Licencia("Microsoft Windows 11 Pro", 1, "Retail", "ABCDE"))
	assert "Activado" in t and "termina en ABCDE" in t and "no trae ninguna clave" in t
	assert "la licencia es digital" in activacion.explicar(activacion.Licencia("Windows 11 Pro", 1, "Retail", "3V66T"))
	assert "hace falta" in activacion.explicar(activacion.Licencia("Windows 11 Pro", 5, "Retail", "3V66T")), "sin activar no se dice que ya la tiene"
	assert "Quedan 10 días" in activacion.explicar(activacion.Licencia("Windows 11 Home", 2, minutos=14400))
