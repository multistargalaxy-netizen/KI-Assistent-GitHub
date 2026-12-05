"""Portable-Paket für andere Nutzer erstellen – ohne persönliche Daten.

Aufruf über „Portable-Paket erstellen.bat“ im Hauptordner. Ergebnis: KI-Assistent-Portable.zip
neben dem Hauptordner (z. B. E:\\KI-Assistent-Portable.zip), darin der Ordner „KI-Assistent-Portable“.

Nie im Paket: Gespräche, Gedächtnis, Lernbuch, Fehlerliste, Stimm-Signaturen und Stimmprobe, gewählter
Name und Personen, Anmeldungen (Claude/Codex), Zugangsschlüssel, Protokolle, Zwischenspeicher, Git-Geschichte.
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

HUD = Path(__file__).resolve().parents[1]          # …\jarvis_hud
EDITION = HUD.parent                               # …\PyGPT
TOP = "KI-Assistent-Portable"
NEUTRAL = {"exe": "KI-Assistent.exe", "start": "KI-Assistent starten.bat", "notfall": "KI-Assistent Notfall-Rueckgaengig.bat"}
LEGACY = {"exe": "J.A.R.V.I.S..exe", "start": "JARVIS starten.bat", "notfall": "JARVIS Notfall-Rueckgaengig.bat"}

# Ordner innerhalb von jarvis_hud, die nie mitgehen (persönlich, groß und neu ladbar, oder Zwischenstände).
HUD_SKIP_DIRS = {".runtime", "Tools", "__pycache__", "_papierkorb", "backup-vor-animation", ".git", ".pytest_cache"}
SKIP_FILES = re.compile(r"(?i)(^\.env$|\.log$|\.pyc$|\.part$|\.tmp$|^desktop-display\.txt$|^ui-autozoom\.txt$)")
ALREADY_PACKED = re.compile(r"(?i)\.(onnx|bin|pth|ckpt|gguf|safetensors|zip|7z|png|jpg|jpeg|wasm|mp3|mp4|glb)$")

FIRST_SETUP = r"""@echo off
chcp 65001 >nul
title KI-Assistent - Modelle laden (erste Einrichtung)
cd /d "%~dp0"
echo.
echo  Erste Einrichtung: Die KI-Modelle werden einmalig aus dem Internet geladen.
echo  Das sind je nach Auswahl mehrere Gigabyte - bitte etwas Geduld.
echo.
set "OLLAMA_MODELS=%~dp0OllamaModels"
set "OLLAMA_HOST=127.0.0.1:11434"
set "OLLAMA_NO_CLOUD=1"
set "OLLAMA=%~dp0Ollama\program\ollama.exe"
echo  [1/2] Sprachmodelle fuer Hoeren und Sprechen ...
pushd "%~dp0jarvis_hud\backend"
set "JARVIS_VOICE_MODELS=%~dp0voice_models"
"%~dp0jarvis_hud\Python\python.exe" -m voice.setup_assets
popd
echo.
echo  [2/2] Schnelles Denkmodell (qwen2.5:7b, ca. 4,7 GB) und Suchmodell ...
"%OLLAMA%" list >nul 2>&1
if errorlevel 1 (
  start "" /b "%OLLAMA%" serve >nul 2>&1
  timeout /t 6 /nobreak >nul
)
"%OLLAMA%" pull qwen2.5:7b
"%OLLAMA%" pull nomic-embed-text
echo.
echo  Fertig. Jetzt "KI-Assistent.exe" starten.
pause
"""

README = """KI-ASSISTENT – PORTABLE
=======================

Ein lokaler KI-Assistent für Windows mit Sprachsteuerung, Gedächtnis und Selbst-Erweiterung.

ERSTER START
1. Den Ordner an einen Ort mit genug Platz entpacken (am besten eine SSD, Pfad ohne Sonderzeichen).
{models_step}
3. „KI-Assistent.exe“ starten.
4. Im Auswahlfenster einen Namen, ein Logo, eine Farbe und einen Hintergrund wählen.
   Danach heißen auch die Startdateien so wie Ihr Assistent.
5. Die Sprach-Einrichtung durchgehen (Name, Anrede, Stimme, Mikrofon).

VORAUSSETZUNGEN
- Windows 10 oder 11, 64 Bit
- Empfohlen: NVIDIA-Grafikkarte mit mindestens 8 GB Speicher (für schnelle Antworten und Spracherkennung)

DATENSCHUTZ
Alles läuft lokal. Ihre Gespräche, Ihr Gedächtnis und Ihre Stimme bleiben in diesem Ordner
(Unterordner „.runtime“) bzw. in Ihrem Windows-Benutzerprofil. Dieses Paket enthält keine Daten
des Erstellers.

NOTFALL
Wenn nach einem Selbst-Upgrade etwas nicht mehr startet: „KI-Assistent Notfall-Rueckgaengig.bat“.

LIZENZEN
Die Software basiert auf PyGPT (MIT-Lizenz, siehe LICENSE). Die KI-Modelle haben eigene Lizenzen,
u. a. Whisper (MIT), Piper-Stimmen, Kokoro (Apache 2.0), Qwen (Qwen-Lizenz) und XTTS-v2
(Coqui Public Model License – nur nicht-kommerzielle Nutzung).
"""


def launcher_names():
    try:
        files = json.loads((HUD / ".runtime/startdateien.json").read_text(encoding="utf-8")).get("files")
        if isinstance(files, dict):
            return files
    except (OSError, ValueError):
        pass
    return LEGACY


def collect(with_models):
    """Liste aus (Quelle, Name im Paket). Text-Einträge: (None, Name, Inhalt)."""
    items = []

    def add_tree(base, arcbase, skip_dirs=frozenset(), keep=None):
        for folder, dirs, files in os.walk(base):
            dirs[:] = [name for name in dirs if name not in skip_dirs and not name.startswith(".git")]
            for name in files:
                if SKIP_FILES.search(name):
                    continue
                path = Path(folder) / name
                if keep and not keep(path):
                    continue
                items.append((path, f"{arcbase}/{path.relative_to(base).as_posix()}"))

    # Programm (ohne persönliche Laufzeitdaten)
    add_tree(HUD, f"{TOP}/jarvis_hud", HUD_SKIP_DIRS)
    # Ollama-Programm, Modelle nur auf Wunsch
    if (EDITION / "Ollama").is_dir():
        add_tree(EDITION / "Ollama", f"{TOP}/Ollama")
    if with_models and (EDITION / "OllamaModels").is_dir():
        add_tree(EDITION / "OllamaModels", f"{TOP}/OllamaModels")
    # Sprachmodelle: Aufweckwort immer (klein), Rest nur mit Modellen
    if (EDITION / "voice_models").is_dir():
        add_tree(EDITION / "voice_models", f"{TOP}/voice_models",
                 keep=None if with_models else (lambda path: "wake" in path.parts))
    # Startdateien unter neutralem Namen
    names = launcher_names()
    for key, neutral in NEUTRAL.items():
        source = EDITION / names.get(key, LEGACY[key])
        if not source.is_file():
            source = EDITION / LEGACY[key]
        if not source.is_file():
            continue
        if key == "exe":
            items.append((source, f"{TOP}/{neutral}"))
        else:
            text = source.read_text(encoding="utf-8", errors="replace")
            label = Path(names.get("exe", "")).stem.rstrip(".")
            text = re.sub(r"J\.A\.R\.V\.I\.S\.?|JARVIS" + (r"|\b" + re.escape(label) + r"\b" if label else ""), "KI-Assistent", text)
            items.append((None, f"{TOP}/{neutral}", text))
    for name in ("run_jarvis.py", "LICENSE", "README-JARVIS.md", "Schnelles Modell laden.bat"):
        if (EDITION / name).is_file():
            items.append((EDITION / name, f"{TOP}/{name}"))
    items.append((None, f"{TOP}/Modelle laden (erste Einrichtung).bat", FIRST_SETUP))
    step = ("2. Die Modelle sind bereits enthalten – nichts weiter zu tun." if with_models else
            "2. Einmalig „Modelle laden (erste Einrichtung).bat“ starten (Internet nötig, mehrere GB).")
    items.append((None, f"{TOP}/LIESMICH.txt", README.format(models_step=step)))
    return items


def human(size):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelle", action="store_true", help="KI-Modelle mitpacken")
    parser.add_argument("--ziel", default=str(EDITION.parent / f"{TOP}.zip"))
    parser.add_argument("--ja", action="store_true", help="ohne Rückfrage packen")
    args = parser.parse_args()
    target = Path(args.ziel)

    print("Sammle Dateien (ohne persönliche Daten) ...", flush=True)
    items = collect(args.modelle)
    total = sum(item[0].stat().st_size if item[0] else len(item[2].encode("utf-8")) for item in items)
    free = shutil.disk_usage(target.parent).free
    print(f"\n  Dateien:        {len(items):,}".replace(",", "."))
    print(f"  Datenmenge:     {human(total)} ({'mit' if args.modelle else 'ohne'} KI-Modelle)")
    print(f"  Freier Platz:   {human(free)} auf {target.anchor or target.parent}")
    print(f"  Ziel:           {target}\n")
    if free < total * 1.05:
        print("Zu wenig freier Speicherplatz. Bitte Platz schaffen oder ein anderes Laufwerk wählen.")
        return 1
    if not args.ja and input("Jetzt packen? (j/n) ").strip().lower() not in ("j", "ja", "y"):
        print("Abgebrochen.")
        return 0

    temporary = target.with_suffix(".zip.part")
    done, started, skipped = 0, time.time(), []
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for index, item in enumerate(items, 1):
            if item[0] is None:
                archive.writestr(item[1], item[2].replace("\r\n", "\n").replace("\n", "\r\n") if item[1].endswith(".bat") else item[2])
                continue
            source, name = item
            method = zipfile.ZIP_STORED if ALREADY_PACKED.search(source.name) else zipfile.ZIP_DEFLATED
            try:
                archive.write(source, name, compress_type=method)
                done += source.stat().st_size
            except (OSError, PermissionError) as error:
                skipped.append(f"{name}: {error}")
            if index % 500 == 0 or index == len(items):
                percent = done / max(1, total) * 100
                print(f"\r  {percent:5.1f} %  ({index:,} von {len(items):,} Dateien, {human(done)})".replace(",", "."), end="", flush=True)
    os.replace(temporary, target)
    print(f"\n\nFertig in {int(time.time() - started) // 60} Min.: {target} ({human(target.stat().st_size)})")
    if skipped:
        print(f"{len(skipped)} Datei(en) waren gesperrt und fehlen im Paket, z. B.: {skipped[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
