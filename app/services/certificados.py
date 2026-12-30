"""¿Está este equipo listo para los certificados de arranque seguro de 2023? Solo se mira: nada de esto cambia el arranque.

Los certificados con los que arranca Windows desde 2011 caducan en 2026. Windows los cambia solo, por fases, y va apuntando
por dónde va en el registro (support.microsoft.com/help/5068202).
"""
from __future__ import annotations

import winreg
from dataclasses import dataclass

CLAVE = r"SYSTEM\CurrentControlSet\Control\SecureBoot"


@dataclass(frozen=True)
class Estado:
	uefi: bool                             # el equipo arranca con UEFI
	seguro: bool                           # arranque seguro activado
	fase: str = ""                         # NotStarted, InProgress o Updated
	error: int = 0
	arranca2023: bool = False              # ya ha arrancado con el gestor firmado en 2023


def _dato(clave: str, valor: str):
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, clave) as k:
			return winreg.QueryValueEx(k, valor)[0]
	except OSError:
		return None


def leer() -> Estado:
	seguro, error = _dato(CLAVE + r"\State", "UEFISecureBootEnabled"), _dato(CLAVE + r"\Servicing", "UEFICA2023Error")
	return Estado(seguro is not None, seguro == 1, str(_dato(CLAVE + r"\Servicing", "UEFICA2023Status") or ""),
				  error if isinstance(error, int) else 0, _dato(CLAVE + r"\Servicing", "WindowsUEFICA2023Capable") == 2)


def explicar(e: Estado) -> str:
	t = ["Los certificados con los que Windows arranca de forma segura desde 2011 caducan en 2026. Microsoft los está cambiando por los de 2023 con las actualizaciones de cada mes.", ""]
	if not e.uefi:
		return "\n".join([*t, "Este equipo arranca en modo clásico, sin arranque seguro. Los certificados no le afectan y no tienes que hacer nada."])
	t += [f"Arranque seguro: {'activado' if e.seguro else 'desactivado'}.",
		  "Certificados de 2023: " + {"Updated": "puestos.", "InProgress": "a medias. Windows los está poniendo.", "NotStarted": "sin poner todavía."}.get(e.fase, "este Windows no dice cómo van.")]
	if e.arranca2023:
		t.append("Este equipo ya arranca con el gestor de arranque firmado en 2023.")
	if e.error:
		t.append(f"Windows ha tenido un error al ponerlos: 0x{e.error & 0xFFFFFFFF:08X}.")
	t += ["", "Qué hacer:"]
	if e.fase == "Updated":
		t.append("Nada. Está listo. Puedes grabar los USB con la firma de 2023.")
	elif e.error:
		t.append("Busca en la web del fabricante una versión nueva de la BIOS o UEFI, instálala y deja que Windows se actualice. Es la solución más habitual a este error.")
	elif not e.seguro:
		t += ["Mientras el arranque seguro siga desactivado, el equipo arrancará igual que ahora, con certificados nuevos o sin ellos.",
			  "Si un día lo activas, instala antes todas las actualizaciones de Windows y la última BIOS del fabricante."]
	elif e.fase == "InProgress":
		t.append("Deja que Windows termine: instala las actualizaciones y reinicia cuando lo pida.")
	else:
		t += ["Mantén Windows al día. Los pone él solo, y el equipo seguirá arrancando mientras tanto.", "Si pasan los meses y sigue igual, busca una BIOS nueva en la web del fabricante."]
	if e.seguro and e.fase != "Updated":
		t.append("En este equipo no uses todavía los USB grabados con la firma de 2023.")
	return "\n".join(t + ["", "WinAlquimia solo lo mira. No cambia nada del arranque."])
