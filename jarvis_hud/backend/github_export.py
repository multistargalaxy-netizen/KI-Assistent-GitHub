"""Sauberen GitHub-Ordner erstellen – nur Quellcode, keine persönlichen Daten, keine großen Laufzeiten.

Aufruf über „GitHub-Ordner erstellen.bat“. Ergebnis: E:\\KI-Assistent-GitHub (neben dem Hauptordner).
Diesen Ordner lädt man mit GitHub Desktop oder git auf GitHub hoch. Wer ihn herunterlädt, startet
„Installieren.bat“ – der Installer lädt Python, Pakete, Node, Git, Browser, Ollama und Modelle nach.
"""

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

HUD = Path(__file__).resolve().parents[1]
EDITION = HUD.parent
NEUTRAL = {"exe": "KI-Assistent.exe", "start": "KI-Assistent starten.bat", "notfall": "KI-Assistent Notfall-Rueckgaengig.bat"}
LEGACY = {"exe": "J.A.R.V.I.S..exe", "start": "JARVIS starten.bat", "notfall": "JARVIS Notfall-Rueckgaengig.bat"}

# Große Laufzeiten (lädt der Installer), persönliche Daten und Zwischenstände bleiben draußen.
SKIP_DIRS = {".runtime", "Tools", "Python", "Node", "Git", "WebView2", "Browsers", "__pycache__", "_papierkorb",
             "node_modules", "dist", ".git", ".pytest_cache"}
SKIP_DIR_PATTERN = re.compile(r"^backup-")
# Ansagen mit dem eigenen Assistentennamen – der Installer erzeugt sie neu und neutral.
SKIP_PATHS = {"frontend/public/assets/onboarding"}
REPORT = HUD / ".runtime" / "github-pruefung.txt"
SKIP_FILES = re.compile(r"(?i)(^\.env$|\.log$|\.pyc$|\.part$|\.tmp$)")
GITHUB_LIMIT = 95 * 1024 * 1024  # GitHub lehnt Dateien über 100 MB ab
TEXT_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".css", ".html", ".json", ".md", ".txt", ".bat", ".ps1", ".toml",
                 ".yml", ".yaml", ".ini", ".cfg", ".env", ".example", ".sh", ".svg"}

# Zugangsschlüssel – solche Dateien werden nie hochgeladen.
SECRETS = re.compile(
    r"(sk-(?:proj-)?[A-Za-z0-9_-]{24,}|sk-ant-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|AIza[0-9A-Za-z_-]{35}|xox[abposr]-[A-Za-z0-9-]{10,}|\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b|hf_[A-Za-z0-9]{30,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
EMAIL_OK = re.compile(r"(?i)@(example\.(com|org|de)|users\.noreply\.github\.com|anthropic\.com|localhost)$|^(noreply|no-reply|test|user|name|max\.mustermann)@")

GITATTRIBUTES = """# Windows-Startdateien brauchen CRLF, sonst startet die .bat nach dem Herunterladen nicht
*.bat text eol=crlf
*.cmd text eol=crlf
*.ps1 text eol=crlf
*.py text eol=lf
*.js text eol=lf
*.jsx text eol=lf
*.css text eol=lf
*.json text eol=lf
*.md text eol=lf
*.exe binary
*.png binary
*.jpg binary
*.wav binary
*.onnx binary
"""

GITIGNORE = """# Laufzeiten – lädt „Installieren.bat“
/jarvis_hud/Python/
/jarvis_hud/Node/
/jarvis_hud/Git/
/jarvis_hud/WebView2/
/jarvis_hud/Browsers/
/jarvis_hud/Tools/
/jarvis_hud/frontend/node_modules/
/jarvis_hud/frontend/dist/
/Ollama/
/OllamaModels/
/voice_models/

# Persönliche Daten – niemals hochladen
.runtime/
/voice_sample/
.env
*.log
installieren.log

# Zwischenstände
__pycache__/
*.pyc
*.part
"""

START = """@echo off
setlocal
cd /d "%~dp0"
if not exist "jarvis_hud\\Python\\pythonw.exe" (
  echo.
  echo  Der Assistent ist noch nicht installiert.
  echo  Bitte zuerst "Installieren.bat" starten.
  echo.
  pause
  exit /b 1
)
start "" "%~dp0jarvis_hud\\Python\\pythonw.exe" -B "%~dp0run_jarvis.py" %*
"""

README = """# KI-Assistent

Ein lokaler KI-Assistent für Windows im HUD-Stil – mit Sprachsteuerung, Gedächtnis, Lernbuch,
3D-Viewer, Web-Recherche und der Fähigkeit, sich selbst neue Fähigkeiten zu bauen und Fehler zu reparieren.
Beim ersten Start geben Sie Ihrem Assistenten einen eigenen Namen, ein Logo, eine Farbe und einen Hintergrund.
Er versteht und spricht rund 40 Sprachen – Sie wählen selbst, welche benutzt werden; passende Stimmen lädt er nach.

## Installation

1. Oben rechts auf **Code → Download ZIP** klicken (oder mit Git klonen) und an einen Ort mit
   mindestens **30 GB** freiem Platz entpacken – am besten auf eine SSD, Pfad ohne Sonderzeichen.
2. **`Installieren.bat`** doppelklicken. Der Installer lädt alles Nötige in diesen Ordner:
   Python 3.12 mit allen Paketen, PyTorch (mit NVIDIA-Grafikkarte oder ohne), Node, Git, einen Browser
   für die Web-Recherche, Ollama mit einem passenden Denkmodell sowie Spracherkennung und Stimmen.
   Das dauert je nach Internet 15 bis 60 Minuten.
3. **`KI-Assistent.exe`** starten und Name, Logo, Farbe und Hintergrund wählen.
4. Die Sprach-Einrichtung durchgehen: Name, Anrede, **Sprachen** (Hauptsprache und bis zu 5 weitere –
   nur diese werden erkannt und gesprochen), Stimme, Mikrofon.

Bricht die Installation ab, einfach `Installieren.bat` erneut starten – fertige Schritte werden übersprungen.
Erscheint kein Installer-Fenster oder klappt es dort nicht, **`Installieren (Textfenster).bat`** starten –
das ist derselbe Installer im normalen Textfenster.
Optionen: `Installieren.bat -NurCPU` (ohne Grafikkarte), `Installieren.bat -OhneDenkmodell`.

## Voraussetzungen

- Windows 10 oder 11, 64 Bit, Internet für die Installation
- Empfohlen: NVIDIA-Grafikkarte mit mindestens 8 GB Speicher; ab 24 GB lädt der Installer das große Denkmodell

## Datenschutz

Alles läuft lokal. Gespräche, Gedächtnis, Stimm-Signaturen und Anmeldungen bleiben auf Ihrem PC
(Unterordner `.runtime` bzw. Ihr Windows-Benutzerprofil) und werden nie hochgeladen.

## Notfall

Startet der Assistent nach einem Selbst-Upgrade nicht mehr: `KI-Assistent Notfall-Rueckgaengig.bat`.

## Team

Entwickelt von **Team Roland und Kati**.

## Lizenzen

Basiert auf PyGPT (MIT-Lizenz, siehe `LICENSE`). Die geladenen Modelle haben eigene Lizenzen,
u. a. Whisper (MIT), Piper-Stimmen, Kokoro (Apache 2.0), Qwen (Qwen-Lizenz) und
XTTS-v2 (Coqui Public Model License – nur nicht-kommerzielle Nutzung).
"""


def private_words():
    """Wörter, die nicht im Quellcode stehen sollten: Windows-Benutzername und eingetragene Personen."""
    words = set()
    for value in (os.environ.get("USERNAME"), os.environ.get("USER"), os.environ.get("COMPUTERNAME")):
        if value and len(value) >= 3:
            words.add(value)
    for path in (HUD / ".runtime").rglob("*.json"):
        if "people" not in path.name and "personen" not in path.name:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # verschlüsselt oder unlesbar
        if isinstance(data, dict):
            for profile in data.values():
                if isinstance(profile, dict):
                    for key in ("name", "origin", "anrede"):
                        value = profile.get(key)
                        if isinstance(value, str) and len(value.strip()) >= 3:
                            words.add(value.strip())
    return words


def check_file(path, words):
    """Datei auf Schlüssel und persönliche Angaben prüfen: (geheim, [Hinweise])."""
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in ("LICENSE",):
        return False, []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False, []
    if SECRETS.search(text):
        return True, []
    notes = []
    for word in words:
        if re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text, re.IGNORECASE):
            notes.append(f"enthält „{word}“")
    mails = {mail for mail in EMAIL.findall(text) if not EMAIL_OK.search(mail)}
    if mails:
        notes.append("E-Mail-Adresse " + ", ".join(sorted(mails)[:3]))
    return False, notes


def launcher_names():
    try:
        files = json.loads((HUD / ".runtime/startdateien.json").read_text(encoding="utf-8")).get("files")
        if isinstance(files, dict):
            return files
    except (OSError, ValueError):
        pass
    return LEGACY


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ziel", default=str(EDITION.parent / "KI-Assistent-GitHub"))
    args = parser.parse_args()
    target = Path(args.ziel)
    if target.exists():
        # Nur einen früheren Export ersetzen – nie einen fremden Ordner.
        if not (target / "Installieren.bat").is_file():
            print(f"Der Ordner {target} existiert schon und ist kein früherer Export. Bitte umbenennen oder löschen.")
            return 1
        for child in target.iterdir():
            if child.name == ".git":
                continue  # vorhandene Git-Geschichte (GitHub Desktop) behalten
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    target.mkdir(parents=True, exist_ok=True)

    copied, too_big, secret, notes = 0, [], [], []
    words = private_words()
    for folder, dirs, files in os.walk(HUD):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not SKIP_DIR_PATTERN.match(name)
                   and (Path(folder) / name).relative_to(HUD).as_posix() not in SKIP_PATHS]
        for name in files:
            if SKIP_FILES.search(name):
                continue
            source = Path(folder) / name
            if source.stat().st_size > GITHUB_LIMIT:
                too_big.append(source.relative_to(EDITION).as_posix())
                continue
            has_secret, hints = check_file(source, words)
            if has_secret:
                secret.append(source.relative_to(EDITION).as_posix())
                continue
            if hints:
                notes.append(source.relative_to(EDITION).as_posix() + ": " + "; ".join(hints))
            destination = target / "jarvis_hud" / source.relative_to(HUD)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
    if (EDITION / "installer").is_dir():
        shutil.copytree(EDITION / "installer", target / "installer", dirs_exist_ok=True)
    for name in ("Installieren.bat", "Installieren (Textfenster).bat", "run_jarvis.py", "LICENSE"):
        if (EDITION / name).is_file():
            shutil.copy2(EDITION / name, target / name)

    names = launcher_names()
    exe = EDITION / names.get("exe", LEGACY["exe"])
    if not exe.is_file():
        exe = EDITION / LEGACY["exe"]
    if exe.is_file():
        shutil.copy2(exe, target / NEUTRAL["exe"])
    (target / NEUTRAL["start"]).write_text(START, encoding="utf-8", newline="\r\n")
    emergency = EDITION / names.get("notfall", LEGACY["notfall"])
    if emergency.is_file():
        label = Path(names.get("exe", "")).stem.rstrip(".")
        text = emergency.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"J\.A\.R\.V\.I\.S\.?|JARVIS" + (r"|\b" + re.escape(label) + r"\b" if label else ""), "KI-Assistent", text)
        (target / NEUTRAL["notfall"]).write_text(text, encoding="utf-8", newline="\r\n")
    (target / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (target / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8")
    (target / "README.md").write_text(README, encoding="utf-8")

    print(f"\nFertig: {target}")
    print(f"  {copied} Programmdateien, dazu Installer, Startdateien, README und .gitignore.")
    if too_big:
        print("  Zu groß für GitHub und deshalb weggelassen: " + ", ".join(too_big))
    report = [f"Export nach {target}", f"Dateien: {copied}", "Zu groß: " + (", ".join(too_big) or "keine"),
              "Mit Schlüssel (nicht kopiert): " + (", ".join(secret) or "keine"), "Hinweise:", *notes]
    try:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
    except OSError:
        pass
    print("\nDatenschutz-Prüfung:")
    if secret:
        print("  Enthielten Zugangsschlüssel und wurden NICHT kopiert:")
        for item in secret:
            print("    - " + item)
    if notes:
        print("  Bitte vor dem Hochladen ansehen (mögliche persönliche Angaben):")
        for item in notes[:40]:
            print("    - " + item)
        if len(notes) > 40:
            print(f"    … und {len(notes) - 40} weitere")
    if not secret and not notes:
        print("  Keine Schlüssel, Namen oder E-Mail-Adressen gefunden.")
    print("\nDiesen Ordner mit GitHub Desktop als neues Repository hochladen (Anleitung siehe Chat).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
