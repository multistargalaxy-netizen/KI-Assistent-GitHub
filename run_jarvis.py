"""Start the Windows J.A.R.V.I.S. edition and keep its work data local."""
import ctypes
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def start_original_hud():
    hud = ROOT / "jarvis_hud"
    python = hud / "Python" / "pythonw.exe"
    if not python.is_file():
        ctypes.windll.user32.MessageBoxW(None, "Die lokale Startoberfläche fehlt. Siehe README-JARVIS.md.", "JARVIS", 0x30)
        return
    for folder in ("tmp", "roaming", "local"):
        (ROOT / ".runtime" / folder).mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "JARVIS_EDITION_HUD_PORT": "8776",
           "TEMP": str(ROOT / ".runtime/tmp"), "TMP": str(ROOT / ".runtime/tmp"),
           "PYTHONNOUSERSITE": "1", "PYTHONPATH": str(hud / "backend"),
           "APPDATA": str(ROOT / ".runtime/roaming"), "LOCALAPPDATA": str(ROOT / ".runtime/local")}
    args = [arg for arg in sys.argv[1:] if arg != "--workspace"]
    subprocess.Popen([str(python), "-B", str(hud / "desktop/JARVIS.pyw"), *args], cwd=hud, env=env,
                     creationflags=subprocess.CREATE_NO_WINDOW)



if __name__ == "__main__":
    start_original_hud()
