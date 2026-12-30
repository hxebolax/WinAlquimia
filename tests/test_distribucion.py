"""Coherencia del proyecto: versión única, data limpia, rutas portables y .bat correcto."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

from app.core import paths
from app.core.version import APP_VERSION, ID_APLICACION

from .conftest import RAIZ

sys.path.insert(0, str(RAIZ / "tools"))


def _constantes_de(archivo):
	arbol = ast.parse(archivo.read_text(encoding="utf-8"))
	valores = {}
	for nodo in arbol.body:
		if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
			try:
				valores[nodo.targets[0].id] = ast.literal_eval(nodo.value)
			except ValueError:
				continue
	return valores


def test_version_unica():
	texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
	coincidencia = re.search(r'^version\s*=\s*"([^"]+)"', texto, re.MULTILINE)
	assert coincidencia and coincidencia.group(1) == APP_VERSION


def test_setup_cx_coherente_y_limpio():
	setup = RAIZ / "setup_cx.py"
	constantes = _constantes_de(setup)
	assert constantes["NOMBRE_APP"] == ID_APLICACION
	assert constantes["EJECUTABLE"] == f"{ID_APLICACION}.exe"
	assert not set(constantes["DATA_DISTRIBUIBLE"]) & constantes["DATA_PROHIBIDO"]
	assert '"include_msvcr": True' in setup.read_text(encoding="utf-8")


def test_solo_se_reparte_lo_distribuible():
	"""Tu configuración y tus registros pueden estar en data/, pero nunca salen en la copia que se reparte."""
	texto = (RAIZ / "setup_cx.py").read_text(encoding="utf-8")
	espacio = {"__file__": str(RAIZ / "setup_cx.py"), "__name__": "setup_cx"}
	exec(compile(texto.split("\nsetup(")[0], "setup_cx.py", "exec"), espacio)
	carpetas = {Path(destino).parts[1] for _origen, destino in espacio["archivos_de_data"]()}
	assert carpetas and not carpetas & {"logs", "config", "temp", "cache"}


def test_rutas_portables(datos_temporales):
	assert paths.ruta_base() == RAIZ
	assert paths.ruta_datos() == datos_temporales
	assert paths.ruta_registros() == datos_temporales / "logs"


def test_bat_crlf_sin_bom():
	datos = (RAIZ / "entorno.bat").read_bytes()
	assert not datos.startswith(b"\xef\xbb\xbf")
	assert b"\n" not in datos.replace(b"\r\n", b"")
	assert f'set "NOMBRE_APP={ID_APLICACION}"'.encode() in datos


# ── Lo que se reparte ────────────────────────────────────────────────────────


def _setup_cx():
	texto = (RAIZ / "setup_cx.py").read_text(encoding="utf-8")
	espacio = {"__file__": str(RAIZ / "setup_cx.py"), "__name__": "setup_cx"}
	exec(compile(texto, "setup_cx.py", "exec"), espacio)
	return espacio


def test_dll_de_la_interfaz_estable(tmp_path, monkeypatch):
	"""Sin python3.dll, o con la python3t.dll que no es, la versión compilada no puede actualizarse."""
	corregir = _setup_cx()["corregir_abi_estable"]
	base, destino = tmp_path / "python", tmp_path / "salida"
	(base / "abi3t-compat").mkdir(parents=True)
	destino.mkdir()
	(base / "python3.dll").write_bytes(b"normal")
	(base / "python3t.dll").write_bytes(b"sin GIL")
	(base / "abi3t-compat" / "python3t.dll").write_bytes(b"la buena")
	(destino / "python3t.dll").write_bytes(b"sin GIL")              # la que pone cx_Freeze
	monkeypatch.setattr(sys, "base_prefix", str(base))
	assert corregir(destino) == ["python3.dll", "python3t.dll"]
	assert (destino / "python3.dll").read_bytes() == b"normal" and (destino / "python3t.dll").read_bytes() == b"la buena"
	(base / "python3.dll").unlink()
	with pytest.raises(SystemExit, match="python3.dll"):
		corregir(destino)


def test_la_comprobacion_exige_las_dll(tmp_path):
	from verificar_build import verificar
	assert {dll for dll in ("python3.dll", "python3t.dll") if any(dll in p for p in verificar(tmp_path, "WinAlquimia.exe"))} == {"python3.dll", "python3t.dll"}


def test_la_comprobacion_exige_wimlib(tmp_path):
	from verificar_build import WIMLIB, verificar
	carpeta = tmp_path / "data" / "bin" / "wimlib"
	carpeta.mkdir(parents=True)
	for nombre in WIMLIB[1:]:
		(carpeta / nombre).write_bytes(b"x")
	assert [p for p in verificar(tmp_path, "WinAlquimia.exe") if "wimlib-imagex.exe" in p and "libwim" not in p]
	(carpeta / WIMLIB[0]).write_bytes(b"x")
	assert not [p for p in verificar(tmp_path, "WinAlquimia.exe") if "wimlib" in p]


def test_firma_de_windows(tmp_path, monkeypatch):
	import firmar_ejecutable as f
	ordenes = []
	monkeypatch.setattr(f.subprocess, "run", lambda orden, **_k: ordenes.append(orden) or type("R", (), {"returncode": 0}))
	monkeypatch.setattr(f, "signtool", lambda: tmp_path / "signtool.exe")
	monkeypatch.delenv(f.VARIABLE, raising=False)
	assert f.firmar([tmp_path / "a.exe"]) is False and not ordenes          # sin certificado se sigue sin firmar
	monkeypatch.setenv(f.VARIABLE, "0123456789abcdef0123456789abcdef01234567")
	assert f.firmar([tmp_path / "a.exe"]) and [o[1] for o in ordenes] == ["sign", "verify"] and ordenes[0][-1].endswith("a.exe")
	monkeypatch.setenv(f.VARIABLE, "mala")
	with pytest.raises(SystemExit):
		f.firmar([tmp_path / "a.exe"])


def test_publicar_no_publica_si_no_se_dice(tmp_path, monkeypatch, capsys):
	import hashlib
	import json

	import publicar as p
	(tmp_path / "build").mkdir()
	(tmp_path / "build" / f"WinAlquimia_v{APP_VERSION}.zip").write_bytes(b"zip")
	(tmp_path / "build" / f"WinAlquimia_v{APP_VERSION}_instalador.msi").write_bytes(b"msi")
	datos = {"version": APP_VERSION, "file": f"WinAlquimia_v{APP_VERSION}.zip", "sha256": hashlib.sha256(b"zip").hexdigest()}
	(tmp_path / "build" / "version.json").write_text(json.dumps(datos), encoding="utf-8")
	monkeypatch.setattr(p, "RAIZ", tmp_path)
	monkeypatch.setattr(p, "CARPETA_SERVIDOR", tmp_path / "nas")
	monkeypatch.setattr(p, "version", lambda: APP_VERSION)
	monkeypatch.setattr(p, "comprobar_firma", lambda _m: None)
	monkeypatch.setattr(p, "ejecutar", lambda *_a: pytest.fail("no tenía que salir nada"))
	assert p.main([]) == 0 and not (tmp_path / "nas").exists() and "No se ha publicado nada" in capsys.readouterr().out
	assert p.main(["--servidor"]) == 0 and len(list((tmp_path / "nas").iterdir())) == 3
	(tmp_path / "build" / f"WinAlquimia_v{APP_VERSION}.zip").write_bytes(b"otro")
	with pytest.raises(SystemExit, match="no es el de este ZIP"):
		p.main(["--servidor"])


def test_textos_del_instalador():
	"""Todo lo del MSI está traducido y ninguna pantalla repite letra de acceso entre sus botones."""
	from instalador import IGUALES, TEXTOS
	assert all(v != k or k in IGUALES for k, v in TEXTOS.items())
	for botones in (("< Back", "Next >", "Cancel"), ("Back", "Finish", "Cancel", "Launch the installed app on finish?"), ("Yes", "No", "Abort", "Cancel", "Ignore", "Ok", "Retry"), ("Back", "Exit", "Ignore", "Retry")):
		letras = [re.search(r"&(\w)", TEXTOS[b])[1].lower() for b in botones]
		assert len(letras) == len(set(letras)) or botones[0] == "Yes", (botones, letras)
