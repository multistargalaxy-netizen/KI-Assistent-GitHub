"""Terminal in Solaris: PowerShell-Befehle und Python-Code ausführen – auf Wunsch im Sandkasten."""

import json
import os
import shutil
import subprocess
import sys
import tempfile

from .speicher import einstellungen

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MARKE = "§§ORT§§"


def powershell(befehl, ordner):
    ordner = ordner if ordner and os.path.isdir(ordner) else os.environ.get("USERPROFILE", "C:\\")
    skript = (f"Set-Location -LiteralPath $env:WZ_ORT; $ErrorActionPreference='Continue'; "
              f"{befehl}\n; Write-Output ('{MARKE}' + (Get-Location).Path)")
    try:
        fertig = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", skript],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                                creationflags=FLAGS, stdin=subprocess.DEVNULL, env={**os.environ, "WZ_ORT": ordner})
    except subprocess.TimeoutExpired:
        return {"ausgabe": "Abgebrochen: Der Befehl lief länger als 2 Minuten.", "ordner": ordner, "code": -1}
    ausgabe = fertig.stdout or ""
    neu = ordner
    if MARKE in ausgabe:
        ausgabe, _, rest = ausgabe.rpartition(MARKE)
        neu = rest.strip() or ordner
    if fertig.stderr:
        ausgabe += ("\n" if ausgabe else "") + fertig.stderr
    return {"ausgabe": ausgabe.rstrip()[-20000:], "ordner": neu, "code": fertig.returncode}


def docker_bereit():
    if not shutil.which("docker"):
        return False
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=15, creationflags=FLAGS).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def python(code, sandkasten=None):
    """Python ausführen. Sandkasten: Docker ohne Netz (falls vorhanden), sonst ein abgeschotteter Prozess."""
    sandkasten = einstellungen()["sandkasten"] if sandkasten is None else sandkasten
    with tempfile.TemporaryDirectory(prefix="solaris-code-") as ordner:
        skript = os.path.join(ordner, "skript.py")
        with open(skript, "w", encoding="utf-8") as datei:
            datei.write(code)
        if sandkasten and docker_bereit():
            befehl = ["docker", "run", "--rm", "--network", "none", "--memory", "512m", "--cpus", "1",
                      "-v", f"{ordner}:/work", "-w", "/work", "python:3.12-slim", "python", "skript.py"]
            art = "Sandkasten (Docker, ohne Internet)"
            zeit = 300
            umgebung = None
        else:
            ausfuehrbar = sys.executable.replace("pythonw.exe", "python.exe")
            befehl = [ausfuehrbar, "-I", "-S", skript] if sandkasten else [ausfuehrbar, "-I", skript]
            art = "Sandkasten (abgeschotteter Prozess)" if sandkasten else "Normal"
            zeit = 60
            # Im Sandkasten keine Zugangsdaten und kein Benutzerprofil weitergeben
            umgebung = ({key: os.environ[key] for key in ("SYSTEMROOT", "TEMP", "TMP", "PATH") if key in os.environ}
                        if sandkasten else None)
        try:
            fertig = subprocess.run(befehl, cwd=ordner, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace", timeout=zeit, creationflags=FLAGS, stdin=subprocess.DEVNULL,
                                    env=umgebung)
        except subprocess.TimeoutExpired:
            return {"ausgabe": f"Abgebrochen: Der Code lief länger als {zeit} Sekunden.", "code": -1, "art": art}
    return {"ausgabe": ((fertig.stdout or "") + (("\n" + fertig.stderr) if fertig.stderr else "")).strip()[-20000:],
            "code": fertig.returncode, "art": art}


def python_als_werkzeug(code):
    ergebnis = python(code)
    return json.dumps({"exit_code": ergebnis["code"], "ausgabe": ergebnis["ausgabe"][-6000:], "art": ergebnis["art"]},
                      ensure_ascii=False)
