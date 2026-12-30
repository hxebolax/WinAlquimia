"""El que hace el trabajo: copia, monta, cambia, guarda y crea la ISO.

Corre en un proceso aparte (``WinAlquimia.exe --obrero encargo.json``), con permisos de administrador cuando hay que tocar la
imagen. La ventana sigue sin permisos especiales, así que el lector de pantalla se lleva bien con ella. Se hablan por archivos:
el obrero va añadiendo líneas JSON al de progreso, y la ventana crea el de cancelar si se pide parar.

Regla de la casa: si falla algo suelto (una aplicación que no se deja quitar), se apunta y se sigue; si falla algo del que
depende todo lo demás, se deshace el montaje y no queda nada enganchado.
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from app.services import catalogo, descargas, discos, grabar, imagen, iso, nvda, permisos, red, registro_windows, respuesta, tareas, tareas_programadas, wim
from app.services.imagen import SIN_VENTANA
from app.services.receta import Receta
from app.services.tareas import Fallo

log = logging.getLogger(__name__)

GB = 1024 ** 3


def es_administrador() -> bool:
	return bool(ctypes.windll.shell32.IsUserAnAdmin())


class Obrero:
	def __init__(self, encargo: dict, dism: Callable | None = None):
		self.receta = Receta.de_dict(encargo.get("receta") or {})
		self.datos: dict = encargo.get("datos") or {}
		self.contrasena, self.clave_wifi = encargo.get("contrasena", ""), encargo.get("clave_wifi", "")
		self.destino = Path(encargo["destino"]) if encargo.get("destino") else None
		self.progreso, self.senal = Path(encargo["progreso"]), Path(encargo["cancelar"])
		self.trabajo = Path(encargo["trabajo"]) / f"WinAlquimia_{uuid.uuid4().hex[:8]}"
		self.montaje, self.montaje_instalador = self.trabajo / "montaje", self.trabajo / "instalador"
		self.disco, self.wim = self.trabajo / "disco", self.trabajo / "install.wim"
		self.dism = dism or self._dism
		self.informe: list[str] = []
		self.fallidos: list[str] = []
		self.montados: list[Path] = []
		self.vhds: list[Path] = []
		self.fuente_sxs = self.disco / "sources" / "sxs"
		self.colmenas = False
		self.paso_n, self.pasos = 0, 1
		self._ultimo = 0.0
		self._instalador_listo = False
		self._cual = ""                        # delante de lo que se cuenta, si se cambian varias ediciones

	# ── Contar lo que pasa ───────────────────────────────────────────────────
	def contar(self, **datos) -> None:
		with open(self.progreso, "a", encoding="utf-8") as f:
			f.write(json.dumps(datos, ensure_ascii=False) + "\n")

	def paso(self, texto: str) -> None:
		self.comprobar_cancelar()
		self.paso_n += 1
		log.info("Paso %d de %d: %s", self.paso_n, self.pasos, texto)
		self.contar(paso=self.paso_n, pasos=self.pasos, texto=texto)

	def avance(self, parte: float) -> None:
		ahora = time.monotonic()
		if ahora - self._ultimo > .4 or parte >= 1:
			self._ultimo = ahora
			self.contar(avance=round(min(1.0, parte), 3))

	def cancelado(self) -> bool:
		return self.senal.exists()

	def comprobar_cancelar(self) -> None:
		if self.cancelado():
			raise iso.Cancelado

	def hecho(self, texto: str) -> None:
		log.info("%s", texto)
		self.informe.append(self._cual + texto)

	def fallo(self, texto: str, error: object = "") -> None:
		log.warning("%s: %s", texto, error)
		self.fallidos.append(self._cual + texto)

	# ── DISM ─────────────────────────────────────────────────────────────────
	def _dism(self, *argumentos: str) -> str:
		"""Ejecuta DISM en inglés (su salida cambia con el idioma) y devuelve lo que dice. Se puede cancelar a medias."""
		orden = [os.path.join(os.environ["SystemRoot"], "System32", "dism.exe"), "/English", *argumentos, f"/ScratchDir:{self.trabajo / 'temporal'}"]
		(self.trabajo / "temporal").mkdir(parents=True, exist_ok=True)
		p = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=SIN_VENTANA)
		salida, linea = [], b""
		while True:
			c = p.stdout.read1(4096)
			if not c:
				break
			linea += c
			for m in re.finditer(rb"(\d+(?:\.\d+)?)%", linea[-200:]):
				self.avance(float(m[1]) / 100)
			salida.append(c)
			linea = linea[-200:]
			if self.cancelado() and argumentos[0] not in ("/Unmount-Image", "/Commit-Image"):
				p.terminate()
				p.wait(60)
				raise iso.Cancelado
		codigo = p.wait()
		texto = b"".join(salida).decode("utf-8", errors="replace")
		if codigo not in (0, 3010):
			errores = [x.strip() for x in texto.splitlines() if x.strip() and "%" not in x][-4:]
			log.error("DISM %s: código %s\n%s", argumentos, codigo, texto[-3000:])
			raise OSError(f"DISM, código {codigo & 0xFFFFFFFF:#x}. " + " ".join(errores))
		return texto

	def _en_imagen(self, *argumentos: str) -> str:
		return self.dism(f"/Image:{self.montaje}", *argumentos)

	def montar(self, wim: Path, indice: int, donde: Path, solo_leer: bool = False) -> None:
		donde.mkdir(parents=True, exist_ok=True)
		self.montados.append(donde)
		self.dism("/Mount-Image", f"/ImageFile:{wim}", f"/Index:{indice}", f"/MountDir:{donde}", *(["/ReadOnly"] if solo_leer else []))

	def desmontar(self, donde: Path, guardar: bool) -> None:
		self.dism("/Unmount-Image", f"/MountDir:{donde}", "/Commit" if guardar else "/Discard")
		self.montados.remove(donde)

	# ── Entradas ─────────────────────────────────────────────────────────────
	def ejecutar(self, accion: str) -> bool:
		try:
			self.trabajo.mkdir(parents=True)
			if accion == "analizar":
				self.analizar()
			elif accion == "crear":
				self.crear()
			else:
				tareas.ACCIONES[accion](self)
			self.contar(fin="bien", informe=self.informe, fallidos=self.fallidos)
			return True
		except iso.Cancelado:
			log.info("Cancelado")
			self.contar(fin="cancelado")
		except (Fallo, imagen.ImagenNoValida, discos.DiscoCambiado, descargas.ErrorDescarga) as e:
			log.error("%s", e)
			self.contar(fin="error", texto=str(e))
		except Exception as e:
			log.exception("El trabajo ha fallado")
			self.contar(fin="error", texto=f"{e}")
		finally:
			self.recoger()
		return False

	def recoger(self) -> None:
		"""Pase lo que pase, no queda nada montado ni carpetas de gigas olvidadas."""
		if self.colmenas:
			registro_windows.soltar()
			self.colmenas = False
		for v in list(self.vhds):                              # los que quedan aquí están a medias: los hemos creado y no sirven
			self.vhds.remove(v)
			try:
				if v.exists():
					discos.soltar_vhd(v, self.trabajo)
			except Exception:
				log.exception("No se pudo soltar %s", v)
			try:
				v.unlink(missing_ok=True)
			except OSError:
				log.exception("No se pudo borrar %s", v)
		for donde in list(self.montados):
			try:
				self.desmontar(donde, False)
			except Exception:
				log.exception("No se pudo desmontar %s", donde)
		if self.montados:
			log.error("La carpeta de trabajo se conserva porque sigue montada: %s", self.trabajo)
			return
		borrar_arbol(self.trabajo)

	def soltar_vhds(self) -> None:
		for v in list(self.vhds):
			self.vhds.remove(v)
			if v.exists():
				discos.soltar_vhd(v, self.trabajo)

	# ── Analizar: la lista completa de lo que trae la imagen ─────────────────
	def analizar(self) -> None:
		self.pasos = 4
		with imagen.abierta(Path(self.receta.origen)) as raiz:
			wim = imagen.archivo_de_instalacion(raiz)
			self.paso("Sacando la edición elegida")
			self._exportar(wim, self.receta.indice)
		self.paso("Abriendo la imagen")
		self.montar(self.wim, 1, self.montaje, solo_leer=True)
		self.paso("Leyendo aplicaciones, componentes y características")
		datos = {
			"aplicaciones": sorted({p.split("_")[0] for p in self._paquetes()}),
			"componentes": [c for c, instalada in self._capacidades() if instalada],
			"caracteristicas": self._caracteristicas(),
			"tareas": tareas_programadas.de_una_imagen(self.montaje),
		}
		self.paso("Cerrando la imagen")
		self.desmontar(self.montaje, False)
		self.contar(analisis=datos)

	# ── Crear ────────────────────────────────────────────────────────────────
	def crear(self) -> None:
		r = self.receta
		problemas = r.problemas()
		if problemas:
			raise Fallo("\n".join(problemas))
		if r.toca_imagen and self.dism == self._dism and not es_administrador():
			raise Fallo("Para modificar la imagen hacen falta permisos de administrador.")
		with imagen.abierta(Path(r.origen)) as raiz:
			archivo = imagen.archivo_de_instalacion(raiz)
			hay = imagen.ediciones(archivo)
			ediciones = [e for e in hay if e.nombre in r.ediciones] or [e for e in hay if e.indice == r.indice]
			if not ediciones:
				raise Fallo("La edición elegida no está en esa imagen. Vuelve a elegirla.")
			varias = len(ediciones) > 1
			self._espacio(len(ediciones))
			instalador = bool(r.controladores and r.controladores_instalador)
			escoger = bool(r.ediciones) and len(ediciones) < len(hay)       # sin cambios dentro, pero quedándose solo con algunas
			self.pasos = 3 + (len(ediciones) * (7 + bool(r.limpiar) + bool(r.comprimir)) + instalador if r.toca_imagen else int(escoger))
			self.paso("Copiando los archivos de Windows")
			self._copiar_disco(raiz, incluir_imagen=not (r.toca_imagen or escoger))
			for e in ediciones if r.toca_imagen else ():
				self.paso(f"Sacando {e.nombre}" if varias else "Sacando la edición elegida")
				self._exportar(archivo, e.indice)
			if escoger and not r.toca_imagen:
				self.paso("Sacando las ediciones elegidas")
				self._escoger(archivo, ediciones)
		if r.toca_imagen:
			self._modificar([e.nombre for e in ediciones])
		self.paso("Preparando la instalación")
		suyo = 1 if r.toca_imagen or escoger else ediciones[0].indice
		self._preparar_instalacion(ediciones[0], suyo, varias)
		self.paso("Creando la ISO")
		etiqueta = re.sub(r"[^A-Z0-9_]", "_", r.nombre.upper())[:32] or "WINDOWS"
		bytes_ = iso.crear_iso(self.disco, self.destino, etiqueta, self.avance, self.cancelado)
		self.hecho(f"ISO creada: {self.destino.name}, {f'{bytes_ / GB:.1f}'.replace('.', ',')} GB")

	def _espacio(self, ediciones: int = 1) -> None:
		necesita = 40 + 8 * (ediciones - 1) if self.receta.toca_imagen else 10
		libre = shutil.disk_usage(self.trabajo).free / GB
		if libre < necesita:
			raise Fallo(f"Hacen falta unos {necesita} GB libres en la carpeta de trabajo y solo quedan {libre:.0f}.")

	def _copiar_disco(self, raiz: Path, incluir_imagen: bool) -> None:
		archivos = [p for p in raiz.rglob("*") if p.is_file() and (incluir_imagen or not re.fullmatch(r"install\d*\.(wim|esd|swm)", p.name.lower()))]
		total, hecho = sum(p.stat().st_size for p in archivos) or 1, 0
		for p in archivos:
			destino = self.disco / p.relative_to(raiz)
			destino.parent.mkdir(parents=True, exist_ok=True)
			with open(p, "rb") as entra, open(destino, "wb") as sale:
				while trozo := entra.read(8 * 1024 * 1024):
					self.comprobar_cancelar()
					sale.write(trozo)
					hecho += len(trozo)
					self.avance(hecho / total)

	def _exportar(self, origen: Path, indice: int) -> None:
		"""Añade una edición a la imagen de trabajo; las que comparten no ocupan dos veces."""
		partes = [f"/SWMFile:{origen.with_name('install*.swm')}"] if origen.suffix.lower() == ".swm" else []
		self.dism("/Export-Image", f"/SourceImageFile:{origen}", *partes, f"/SourceIndex:{indice}", f"/DestinationImageFile:{self.wim}", "/Compress:fast")

	def _escoger(self, origen: Path, ediciones: list[imagen.Edicion]) -> None:
		"""Una imagen con solo algunas ediciones, sin tocarlas por dentro: para esto basta wimlib, sin permisos."""
		final = self.disco / "sources" / "install.wim"
		final.parent.mkdir(parents=True, exist_ok=True)
		for n, e in enumerate(ediciones):
			wim.exportar(origen, e.indice, final, avance=lambda f, n=n: self.avance((n + f) / len(ediciones)), cancelar=self.cancelado)
		self.hecho("La ISO lleva solo: " + ", ".join(e.nombre for e in ediciones))

	def _modificar(self, nombres: list[str]) -> None:
		r = self.receta
		for n, nombre in enumerate(nombres, 1):
			self._cual = f"{nombre}: " if len(nombres) > 1 else ""
			self.paso(f"Abriendo {nombre}" if self._cual else "Abriendo la imagen")
			self.montar(self.wim, n, self.montaje)
			self._cambiar_windows()
			self.paso("Guardando la imagen. Este paso es largo")
			self.desmontar(self.montaje, True)
		self._cual = ""
		final = self.disco / "sources" / "install.wim"
		if r.comprimir:
			for n in range(1, len(nombres) + 1):
				self.paso("Comprimiendo la imagen. Este paso es largo")
				self.dism("/Export-Image", f"/SourceImageFile:{self.wim}", f"/SourceIndex:{n}", f"/DestinationImageFile:{final}", "/Compress:max")
			self.wim.unlink()
		else:
			os.replace(self.wim, final)

	def _cambiar_windows(self) -> None:
		"""Todos los cambios de la receta en el Windows que hay en ``self.montaje``: una imagen montada o un disco recién escrito."""
		r = self.receta
		self.paso("Quitando aplicaciones")
		self._quitar_aplicaciones()
		self.paso("Añadiendo controladores y actualizaciones")
		for ruta in r.controladores:
			self._intentar(f"Controladores de {ruta}", lambda x=ruta: self._en_imagen("/Add-Driver", f"/Driver:{x}", "/Recurse"))
		for ruta in r.actualizaciones:
			self._intentar(f"Actualización {Path(ruta).name}", lambda x=ruta: self._en_imagen("/Add-Package", f"/PackagePath:{x}"))
		if r.controladores and r.controladores_instalador and (self.disco / "sources" / "boot.wim").exists() and not self._instalador_listo:
			self._instalador_listo = True                      # con varias ediciones el instalador es el mismo
			self.paso("Añadiendo los controladores al instalador")
			self._intentar("Controladores en el instalador", self._controladores_instalador)
		if r.limpiar:                                # antes de los componentes: Windows no limpia una imagen con cambios a medias
			self.paso("Limpiando restos de actualizaciones. Este paso es largo")
			self._intentar("Limpieza de la imagen", self._limpiar)
		self.paso("Quitando componentes y cambiando características")
		self._componentes()
		self.paso("Cambiando servicios y ajustes")
		self._registro()
		self._especiales()

	def _limpiar(self) -> None:
		try:
			self._en_imagen("/Cleanup-Image", "/StartComponentCleanup")
		except OSError as e:
			if "0x800f0806" not in str(e).lower():
				raise
			raise OSError("hay cambios que terminan de instalarse en el primer arranque. Windows hará la limpieza por su cuenta más adelante.") from e

	def _intentar(self, que: str, funcion: Callable[[], object]) -> bool:
		self.comprobar_cancelar()
		try:
			funcion()
		except (OSError, ValueError, subprocess.SubprocessError, descargas.ErrorDescarga) as e:
			self.fallo(que, e)
			return False
		self.hecho(que)
		return True

	# ── Cada cosa ────────────────────────────────────────────────────────────
	def _paquetes(self) -> list[str]:
		return re.findall(r"(?m)^PackageName : (\S+)", self._en_imagen("/Get-ProvisionedAppxPackages"))

	def _capacidades(self) -> list[tuple[str, bool]]:
		return [(n, e == "Installed") for n, e in re.findall(r"Capability Identity : (\S+)\s+State : ([^\r\n]+)", self._en_imagen("/Get-Capabilities"))]

	def _caracteristicas(self) -> dict[str, bool]:
		return {n: e.startswith("Enable") for n, e in re.findall(r"Feature Name : (\S+)\s+State : ([^\r\n]+)", self._en_imagen("/Get-Features"))}

	def _quitar_aplicaciones(self) -> None:
		r = self.receta
		quitar = [(e.nombre, e.patrones) for e in r.elegidos("aplicaciones")] + [(x, (x,)) for x in r.crudos("aplicaciones")]
		if not quitar:
			return
		paquetes = self._paquetes()
		for n, (nombre, patrones) in enumerate(quitar):
			suyos = [p for p in paquetes if catalogo.encaja(p.split("_")[0], patrones)]
			if not suyos:
				self.informe.append(f"{nombre}: esta edición no lo traía")
			for p in suyos:
				self._intentar(f"Quitar {nombre}" + (f" ({p.split('_')[0]})" if len(suyos) > 1 else ""), lambda x=p: self._en_imagen("/Remove-ProvisionedAppxPackage", f"/PackageName:{x}"))
			self.avance((n + 1) / len(quitar))

	def _componentes(self) -> None:
		r = self.receta
		quitar = [(e.nombre, e.patrones) for e in r.elegidos("componentes")] + [(x, (x,)) for x in r.crudos("componentes")]
		if quitar:
			instaladas = [n for n, si in self._capacidades() if si]
			for nombre, patrones in quitar:
				suyas = [c for c in instaladas if any(c.lower().startswith(p.lower()) for p in patrones)]
				if not suyas:
					self.informe.append(f"{nombre}: esta edición no lo traía")
				for c in suyas:
					self._intentar(f"Quitar {nombre}", lambda x=c: self._en_imagen("/Remove-Capability", f"/CapabilityName:{x}"))
		cambios = [(e.nombre, e.id, e.datos["accion"] == "activar") for e in r.elegidos("caracteristicas")]
		cambios += [(x, x.lstrip("+-"), x.startswith("+")) for x in r.crudos("caracteristicas")]
		if cambios:
			hay = self._caracteristicas()
			for nombre, id_, activar in cambios:
				if id_ not in hay:
					self.informe.append(f"{nombre}: esta edición no lo tiene")
				elif hay[id_] == activar:
					self.informe.append(f"{nombre}: ya estaba así")
				elif activar:
					fuente = ["/LimitAccess", f"/Source:{self.fuente_sxs}"] if id_ == "NetFx3" else []
					self._intentar(nombre, lambda i=id_, f=fuente: self._en_imagen("/Enable-Feature", f"/FeatureName:{i}", "/All", *f))
				else:
					self._intentar(nombre, lambda i=id_: self._en_imagen("/Disable-Feature", f"/FeatureName:{i}"))

	def _controladores_instalador(self) -> None:
		arranque = self.disco / "sources" / "boot.wim"
		self.montar(arranque, 2, self.montaje_instalador)
		try:
			for ruta in self.receta.controladores:
				self.dism(f"/Image:{self.montaje_instalador}", "/Add-Driver", f"/Driver:{ruta}", "/Recurse")
		except OSError:
			self.desmontar(self.montaje_instalador, False)
			raise
		self.desmontar(self.montaje_instalador, True)

	def _registro(self) -> None:
		r, rw = self.receta, registro_windows
		if not (r.servicios or r.ajustes or r.registros or r.especiales):
			return
		self.colmenas = True
		rw.cargar(self.montaje)
		aplicar_registro(r, self._intentar, self.informe)
		for ruta in r.registros:
			def importa(x=ruta):
				saltadas = rw.importar(Path(x), self.trabajo / "importar.reg")
				if saltadas:
					self.informe.append(f"{Path(x).name}: {len(saltadas)} claves no se pueden poner en una imagen y se han saltado")
			self._intentar(f"Archivo de registro {Path(ruta).name}", importa)
		fallos = rw.soltar()
		if fallos:
			raise Fallo("Otro programa, quizá un antivirus, tiene abierto el registro de la imagen. Vuelve a intentarlo.")
		self.colmenas = False

	def _especiales(self) -> None:
		if "onedrive" in self.receta.especiales:
			self._intentar("Quitar OneDrive", lambda: self._borrar_en_imagen(r"Windows\System32\OneDriveSetup.exe", r"Windows\SysWOW64\OneDriveSetup.exe"))
		if "edge" in self.receta.especiales:
			self._intentar("Quitar el navegador Edge", lambda: self._borrar_en_imagen(r"Program Files (x86)\Microsoft\Edge", r"ProgramData\Microsoft\Windows\Start Menu\Programs\Microsoft Edge.lnk"))

	def _borrar_en_imagen(self, *relativas: str) -> None:
		"""Borra archivos del sistema dentro de la imagen."""
		for relativa in relativas:
			ruta = self.montaje / relativa
			if not ruta.exists():
				continue
			permisos.borrar(ruta)
			if ruta.exists():
				raise OSError(f"No se ha podido borrar {relativa}")

	def _preparar_instalacion(self, edicion: imagen.Edicion, indice: int, varias: bool = False) -> None:
		"""El archivo de respuestas y lo que viaja con la ISO: el instalador copia ``$OEM$\\$1`` a la raíz de C."""
		r = self.receta
		self._lo_de_c(self.disco / "sources" / "$OEM$" / "$1")
		if r.instalacion.nvda and r.instalacion.nvda_instalador and Path(r.instalacion.nvda).is_dir():
			self._intentar("NVDA habla durante la instalación, con tu configuración", lambda: self._nvda_en_el_instalador(edicion, indice))
		if respuesta.hace_falta(r):
			xml = respuesta.generar(r, edicion.idioma, edicion.arquitectura, self.contrasena, 0 if varias else indice)
			(self.disco / "autounattend.xml").write_text(xml, encoding="utf-8")
			self.hecho("Archivo de respuestas añadido")
		if varias and r.instalacion.activa and r.instalacion.sin_clave and not r.instalacion.clave:
			# Así el instalador enseña la lista de ediciones en vez de pedir una clave para saber cuál poner
			(self.disco / "sources" / "ei.cfg").write_text("[Channel]\r\nRetail\r\n[VL]\r\n0\r\n", encoding="ascii", newline="")
		if r.firma2023:
			if grabar.poner_firma_2023(self.disco, self.trabajo):
				self.hecho("Arranque firmado con el certificado de 2023")
			else:
				self.fallo("Este Windows no trae el arranque con la firma de 2023")
		if r.sin_pulsar:                                       # después de la firma, para que use el arranque ya cambiado
			grabar.sin_pulsar(self.disco)
			self.hecho("La ISO arranca sin pedir que pulses una tecla")

	def _nvda_en_el_instalador(self, edicion: imagen.Edicion, indice: int) -> None:
		i, donde = self.receta.instalacion, self.disco / "WinAlquimia"
		nvda.copiar_programa(Path(i.nvda), donde / "NVDA", True)
		nvda.copiar_configuracion(Path(i.nvda_config), donde / "conf", i.nvda_complementos, solo_voces=True)
		nvda.bibliotecas(imagen.archivo_de_instalacion(self.disco), indice, donde / "sys")
		(donde / "pe.cmd").write_text("\r\n".join(["@echo off", *nvda.ordenes_pe("%~dp0.")]) + "\r\n", encoding="cp850", newline="")

	def _preparar_primer_arranque(self, windows: Path, edicion: imagen.Edicion) -> None:
		"""Lo mismo cuando Windows se ha volcado ya en su disco y no pasa por el instalador."""
		self._lo_de_c(windows)
		if respuesta.hace_falta(self.receta):
			panther = windows / "Windows" / "Panther"
			panther.mkdir(parents=True, exist_ok=True)
			(panther / "unattend.xml").write_text(respuesta.generar(self.receta, edicion.idioma, edicion.arquitectura, self.contrasena, 1, sin_instalador=True), encoding="utf-8")

	def _lo_de_c(self, c: Path) -> None:
		"""Lo que tiene que acabar en la unidad C: del Windows nuevo."""
		r = self.receta
		propia = c / "WinAlquimia"
		if r.primer_inicio():
			propia.mkdir(parents=True, exist_ok=True)
			(propia / "primer_inicio.cmd").write_bytes(respuesta.guion_primer_inicio(r).encode("utf-8"))
		n = r.instalacion.nvda
		if n and Path(n).is_file():
			shutil.copyfile(n, propia / Path(n).name)
		elif n:
			nvda.copiar_programa(Path(n), propia / "NVDA", False)
			shutil.copyfile(propia / "NVDA" / "nvda_noUIAccess.exe", propia / "NVDA" / "nvda.exe")      # fuera de Archivos de programa, el otro no arranca
			van = nvda.copiar_configuracion(Path(r.instalacion.nvda_config), propia / "NVDA_conf", r.instalacion.nvda_complementos)
			self.hecho(f"NVDA con tu configuración y {len(van)} complementos")
		for x in r.guiones:
			(propia / "Guiones").mkdir(parents=True, exist_ok=True)
			shutil.copyfile(x, propia / "Guiones" / Path(x).name)
		if r.instalacion.wifi:
			propia.mkdir(parents=True, exist_ok=True)
			(propia / "wifi.xml").write_text(red.perfil(r.instalacion.wifi, self.clave_wifi), encoding="utf-8")
		for i, p in enumerate(r.programas):
			(propia / "Programas").mkdir(parents=True, exist_ok=True)
			shutil.copyfile(p["archivo"], propia / "Programas" / f"{i:02d}_{Path(p['archivo']).name}")
			self.hecho(f"Programa incluido: {Path(p['archivo']).name}")
		for a in r.archivos:
			destino = (c / a["destino"].strip("\\/")).resolve()
			if not destino.is_relative_to(c.resolve()):
				raise Fallo(f"Esa carpeta de destino no vale: {a['destino']}")
			origen = Path(a["origen"])
			destino.mkdir(parents=True, exist_ok=True)
			if origen.is_dir():
				shutil.copytree(origen, destino / origen.name, dirs_exist_ok=True)
			else:
				shutil.copyfile(origen, destino / origen.name)
			self.hecho(f"Copiado: {origen.name}")


def aplicar_registro(r: Receta, intentar: Callable, informe: list[str], abrir: registro_windows.Abrir = registro_windows.abrir_cargada) -> None:
	"""Servicios y ajustes de la receta sobre unas colmenas ya abiertas. Aparte para poder probarlo con registros de mentira."""
	rw = registro_windows
	for s in r.elegidos("servicios"):
		def pon(s=s):
			if not rw.poner_servicio(s.id, s.datos["valor"], abrir):
				informe.append(f"{s.nombre}: esta edición no lo tiene")
		intentar(f"Servicio: {s.nombre}", pon)
	for x in r.crudos("servicios"):
		intentar(f"Servicio: {x}", lambda x=x: rw.poner_servicio(x, 4, abrir))
	for a in r.elegidos("ajustes"):
		def cambia(a=a):
			for c in a.datos["registro"]:
				rw.escribir(c, abrir)
			for b in a.datos["borrar_claves"]:
				rw.borrar_clave(b["colmena"], b["clave"], abrir)
		intentar(f"Ajuste: {a.nombre}", cambia)
	if "onedrive" in r.especiales:
		def sin_onedrive():
			raiz, base = abrir("USUARIO")
			import winreg
			try:
				with winreg.OpenKey(raiz, (base + "\\" if base else "") + r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
					winreg.DeleteValue(k, "OneDriveSetup")
			except FileNotFoundError:
				pass
		intentar("OneDrive no se instala al crear una cuenta", sin_onedrive)


def borrar_arbol(ruta: Path) -> None:
	"""Borra una carpeta aunque tenga archivos de solo lectura (los de una ISO lo son)."""
	def otra_vez(funcion, camino, _error):
		try:
			if not (os.path.islink(camino) or os.path.isjunction(camino)):
				os.chmod(camino, stat.S_IWRITE)      # en un enlace tocaría la carpeta real a la que apunta: las imágenes de Windows llevan enlaces al disco C
			funcion(camino)
		except OSError:
			log.warning("No se pudo borrar %s", camino)
	for espera in (0, 1, 3, 6):                    # un antivirus puede tardar unos segundos en soltar un archivo recién escrito
		time.sleep(espera)
		if not ruta.exists():
			return
		shutil.rmtree(ruta, onexc=otra_vez)


def principal(ruta_encargo: str) -> int:
	"""Entrada del proceso obrero. El encargo puede llevar una contraseña: se borra en cuanto se ha leído."""
	ruta = Path(ruta_encargo)
	with open(ruta, encoding="utf-8") as f:
		encargo = json.load(f)
	ruta.unlink(missing_ok=True)
	catalogo.elementos("ajustes")
	return 0 if Obrero(encargo).ejecutar(encargo["accion"]) else 1


def desde_la_consola(argumentos: list[str]) -> int:
	"""``--crear receta --destino iso [--trabajo carpeta]``. El resultado queda en un .txt junto a la ISO y en el código de salida."""
	import tempfile

	def valor(nombre: str) -> str:
		return argumentos[argumentos.index(nombre) + 1] if nombre in argumentos and argumentos.index(nombre) + 1 < len(argumentos) else ""
	receta, destino = valor("--crear"), Path(valor("--destino") or "nueva.iso").resolve()
	with tempfile.TemporaryDirectory() as t:
		progreso = Path(t) / "progreso"
		o = Obrero({"receta": Receta.abrir(Path(receta)).a_dict(), "destino": str(destino), "trabajo": valor("--trabajo") or str(destino.parent), "progreso": str(progreso), "cancelar": str(Path(t) / "parar")})
		bien = o.ejecutar("crear")
		fin = json.loads(progreso.read_text(encoding="utf-8").splitlines()[-1])
	destino.with_suffix(".txt").write_text("\n".join([fin.get("texto") or ("Terminado" if bien else "No se ha podido crear"), *o.informe, *(f"No se ha podido: {x}" for x in o.fallidos)]) + "\n", encoding="utf-8")
	return 0 if bien else 1
