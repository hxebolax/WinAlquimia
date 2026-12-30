# Necesita la ISO ORIGINAL de Windows. Crea con ella un archivo ISO dentro de la máquina y actualiza este Windows. Lo reinicia varias veces.
from app.services import iso

Path("C:/Users/Public/mio.txt").write_text("no tocar")
windows = next(x for x in con_archivo("setup.exe") if (x / "sources/install.wim").is_file() or (x / "sources/install.esd").is_file())
if not Path("C:/b/windows.iso").is_file():
	iso.crear_iso(windows, Path("C:/b/windows.iso"), "WINDOWS")
# La máquina no tiene TPM, y VMware solo lo pone cifrándola entera. Se le dice a Windows que sí: aquí se prueba la aplicación, no el requisito.
import subprocess

BASE = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\AppCompatFlags"
for rama in ("CompatMarkers", "Shared", "TargetVersionUpgradeExperienceIndicators"):
	subprocess.run(["reg.exe", "delete", rf"HKLM\{BASE}\{rama}", "/f"], capture_output=True)
with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, BASE + r"\HwReqChk") as k:
	winreg.SetValueEx(k, "HwReqChkVars", 0, winreg.REG_MULTI_SZ, ["SQ_SecureBootCapable=TRUE", "SQ_SecureBootEnabled=TRUE", "SQ_TpmVersion=2", "SQ_RamMB=8192"])
with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\Setup\MoSetup") as k:
	winreg.SetValueEx(k, "AllowUpgradesWithUnsupportedTPMOrCPU", 0, winreg.REG_DWORD, 1)
hazlo("sitio", {"origen": "C:/b/windows.iso"})
