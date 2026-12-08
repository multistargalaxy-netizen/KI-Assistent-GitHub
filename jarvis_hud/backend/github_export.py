"""Sauberen GitHub-Ordner erstellen – nur Quellcode, keine persönlichen Daten, keine großen Laufzeiten.

Aufruf über „GitHub-Ordner erstellen.bat“. Ergebnis: E:\\KI-Assistent-GitHub (neben dem Hauptordner).
Diesen Ordner lädt man mit GitHub Desktop oder git auf GitHub hoch. Wer ihn herunterlädt, startet
„Installieren.bat“ – der Installer lädt Python, Pakete, Node, Git, Browser, Ollama und Modelle nach.
"""

import argparse
import hashlib
import time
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

README = """# Solaris II

Solaris II ist ein KI-Assistent für Windows. Der Assistent heißt standardmäßig Talos.
Er hört auf Ihre Stimme, antwortet mit eigener Stimme und lernt dazu.
Er läuft auf fast jedem PC: Das „Denken“ übernimmt ein kostenloser Online-Anbieter (Groq oder Google Gemini),
Stimme, Gedächtnis und PC-Steuerung bleiben auf Ihrem Rechner. Wer möchte, lädt stattdessen ein lokales Denkmodell
und arbeitet komplett offline.

Entwickelt von **Team Roland und Kati**.

---

## Was er kann

- **Eigener Name und eigenes Design:** Beim ersten Start geben Sie ihm einen Namen und wählen Logo, Farbe und Hintergrund.
- **Sprachsteuerung:** Er hört auf seinen Namen, versteht gesprochene Befehle und antwortet mit Stimme.
- **Viele Sprachen:** Sie wählen eine Hauptsprache und bis zu 5 weitere (rund 40 stehen zur Auswahl).
  Nur diese werden erkannt und gesprochen. Passende Stimmen lädt er selbst nach.
- **Eigene Stimme:** Auf Wunsch spricht er nach einer kurzen Sprachprobe mit Ihrer eigenen Stimme.
- **Mehrere Personen:** Alle nutzen dasselbe Wissen, private Dinge bleiben pro Person getrennt.
- **Gedächtnis und Lernbuch:** Er merkt sich, was Sie ihm sagen, und lernt Neues dazu. Alles bleibt lokal gespeichert.
- **Zwei KI-Modi:** Schnellstart mit kostenlosem API-Schlüssel (Standard) oder lokales Denkmodell (Offline-Modus).
  Wechsel jederzeit unter Einstellungen → KI-Modell & API.
- **Vorschläge:** Unter Einstellungen → Entwicklung & Vorschläge gelangen Sie zu GitHub Issues. Dort können Sie Ideen einreichen oder Fehler melden.
- **Updates:** Neue Versionen lassen sich unter Einstellungen → Update installieren.
- **Schlafmodus:** Komplett stumm, Aufgaben laufen im Hintergrund weiter.
- **Web-Recherche, 3D-Viewer, Erinnerungen, Timer** und mehr.

## Voraussetzungen

| | Schnellstart (Cloud, Standard) | Lokales Modell (Offline-Modus) |
|---|---|---|
| System | Windows 10 oder 11, 64 Bit | Windows 10 oder 11, 64 Bit |
| Arbeitsspeicher | 4 GB (8 GB empfohlen) | 16 GB |
| Freier Speicher | 8 GB | 30 GB, besser SSD mit 50 GB |
| Grafikkarte | nicht nötig | NVIDIA mit 8 GB oder mehr empfohlen |
| Internet | dauerhaft (für die KI-Antworten) | nur für die Installation |
| Kosten | 0 € – kostenloser Schlüssel von Groq oder Google | 0 € |

Spracherkennung und Stimmen laufen in beiden Modi auf Ihrem PC – Ihre Stimme verlässt den Rechner nicht.
Ab 24 GB Grafikspeicher lädt der Installer im Offline-Modus automatisch das große, klügere Denkmodell.

### Kostenlosen KI-Schlüssel einrichten (2 Minuten)

Beim ersten Start fragt der Assistent danach. Sie brauchen nur einen der beiden:

- **Groq:** 1. Auf console.groq.com ein Konto anlegen. 2. Links „API Keys“ → „Create API Key“. 3. Schlüssel kopieren und einfügen.
- **Google Gemini:** 1. Mit dem Google-Konto bei aistudio.google.com anmelden. 2. „Get API key“ wählen. 3. Schlüssel kopieren und einfügen.

Mit **„Verbindung testen“** prüft Solaris den Schlüssel sofort. Er wird nur auf Ihrem PC gespeichert (Ordner `.runtime`).
Gratistarife haben ein Tageslimit; ist es erreicht, geht es am nächsten Tag weiter.

## Installation

Diese Anleitung gibt es auch als **`Anleitung.txt`** im Ordner.

1. Öffnen Sie die [aktuelle Version auf GitHub](https://github.com/multistargalaxy-netizen/Solaris-II/releases/latest) und laden Sie die ZIP herunter.
2. Die ZIP in einen Ordner mit genug Platz **entpacken**, z. B. `D:\\KI-Assistent`
   (am besten ohne Umlaute und Sonderzeichen im Pfad).
3. **`Installieren.bat`** doppelklicken.
   - Zeigt Windows „Der Computer wurde durch Windows geschützt“: **Weitere Informationen → Trotzdem ausführen**.
   - Es öffnet sich das Installer-Fenster. **Schnellstart** (empfohlen) oder **Lokales Denkmodell** wählen
     und **„Installation starten“** klicken.
4. Warten, bis alle 10 Schritte grün sind (Schnellstart ca. 10–25 Minuten, lokales Modell 15–60 Minuten).
   Bei großen Downloads sehen Sie den Fortschritt in Prozent.
5. **„Assistent jetzt starten“** klicken – oder später **`KI-Assistent.exe`** doppelklicken.

### Die zwei Installer – was ist der Unterschied?

Beide installieren **genau dasselbe** in denselben Ordner. Sie unterscheiden sich nur in der Anzeige:

| | `Installieren.bat` (empfohlen) | `Installieren (Textfenster).bat` (Sicherheit) |
|---|---|---|
| Aussehen | Eigenes Fenster mit Logo | Normales schwarzes Textfenster |
| Fortschritt | Balken, Häkchen pro Schritt, Prozent bei Downloads | Textzeilen, z. B. „[3/10] …“ und „45 %“ |
| Start | Knopf „Installation starten“ | Startet sofort |
| Am Ende | Knopf „Assistent jetzt starten“ | Hinweis, `KI-Assistent.exe` zu starten |
| Bei einem Fehler | „Erneut versuchen“ oder „Im Textfenster ausführen“ | Fehlermeldung im Fenster, einfach erneut starten |
| Wann nehmen? | Normalfall | Wenn kein Installer-Fenster erscheint oder es dort hängt |

Man kann jederzeit wechseln: Was einer schon fertig hat, überspringt der andere.
Das Protokoll beider Installer steht in `installieren.log`.

### Wenn das Installer-Fenster nicht erscheint oder hängt

Starten Sie **`Installieren (Textfenster).bat`**. Das ist derselbe Installer im normalen Textfenster.
Bricht die Installation ab, einfach erneut starten – fertige Schritte werden übersprungen.

Optionen (für beide Installer): `-Cloud` (Schnellstart ohne Denkmodell), `-Lokal` (lokales Denkmodell),
`-NurCPU` (ohne Grafikkarte), `-OhneDenkmodell` (Denkmodell später laden).

## Erster Start

1. **Name und Design** wählen – einer der Vorschläge oder ein eigener Name.
   Im Schnellstart folgt danach **„KI einrichten“**: kostenlosen Schlüssel einfügen und „Verbindung testen“.
2. **Einrichtung** durchgehen: Ihr Name und Ihre Anrede, **Sprachen**, Stimme, Mikrofon kalibrieren.
3. Optional **Stimme einlernen**, damit er nur auf Sie hört, und eine **Sprachprobe** für die eigene Stimme aufnehmen.

Alles lässt sich später unter **Einstellungen** ändern.

## Aktualisieren

Die Desktop-App prüft beim Start automatisch auf Updates. Sie können auch unter **Einstellungen → Update** danach suchen.
Ihre Daten (Gespräche, Gedächtnis, Stimme) liegen im Unterordner `.runtime` und bleiben erhalten.

## Entfernen

Den Assistenten schließen und den ganzen Ordner löschen. Es wird nichts systemweit installiert
(außer ggf. der Microsoft-Anzeige-Laufzeit WebView2, die Windows meist schon mitbringt).

## Probleme?

| Problem | Lösung |
|---|---|
| Beim Doppelklick passiert nichts | `Installieren (Textfenster).bat` starten |
| Installation bricht ab | Einfach erneut starten; Details stehen in `installieren.log` |
| „Zu wenig Platz“ | Schnellstart braucht 8 GB, das lokale Modell 30 GB freien Platz |
| Er antwortet „kein KI-Zugang eingerichtet“ | Unter Einstellungen → KI-Modell & API einen kostenlosen Schlüssel hinterlegen |
| Er kann im Schnellstart keine PC-Aktionen ausführen | Unter Einstellungen → KI-Modell & API „Gedächtnis & PC-Steuerung über Cloud“ einschalten |
| Assistent startet nach einem Selbst-Upgrade nicht | `KI-Assistent Notfall-Rueckgaengig.bat` starten |
| Er hört nicht | Unter Einstellungen das Mikrofon neu kalibrieren |

## Datenschutz

Gespräche, Gedächtnis, Stimm-Signaturen, Schlüssel und Anmeldungen werden auf Ihrem PC gespeichert
(Unterordner `.runtime` bzw. Ihr Windows-Benutzerprofil) und nie hochgeladen. Ihre Stimme wird lokal erkannt.

Im **Schnellstart** geht der Text Ihrer Fragen an den gewählten Online-Anbieter (Groq oder Google).
Erinnerungen, Dateien und PC-Aktionen bleiben dabei standardmäßig auf dem PC. Erst wenn Sie unter
Einstellungen → KI-Modell & API **„Gedächtnis & PC-Steuerung über Cloud“** einschalten, bekommt der Anbieter
passende Erinnerungen und den Gesprächsverlauf mitgeschickt und darf Aktionen auslösen (ausgeführt wird immer lokal).
Bei Gratistarifen können Anbieter Eingaben auswerten. Wer das nicht möchte, nutzt das lokale Denkmodell (komplett offline).

## Team

Entwickelt von **Team Roland und Kati**.

## Lizenzen

Der Lizenztext für PyGPT liegt in [LICENSE](LICENSE). Die [Lizenzübersicht](jarvis_hud/LIZENZEN.md)
nennt die mitgelieferten Komponenten, Quellen und Lizenzen der einzelnen Modelle und Stimmen.
Das optionale Stimmenklonen mit XTTS-v2 und seine Sprachausgabe sind auf nicht-kommerzielle Nutzung beschränkt.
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


def _repo_aus_git(target):
    try:
        text = (target / ".git/config").read_text(encoding="utf-8")
    except OSError:
        return ""
    treffer = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?\s", text)
    return treffer.group(1) if treffer else ""


def version_pflegen(target):
    """version.json pflegen: bei geändertem Programm die letzte Stelle hochzählen (1.1.0 → 1.1.1)."""
    datei = HUD / "version.json"
    try:
        daten = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        daten = {}
    daten.setdefault("version", "1.1.0")
    # Nie hinter die bereits veröffentlichte Version zurückfallen (sonst sehen Nutzer kein Update).
    def _nummer(text):
        return tuple(([int(x) for x in re.findall(r"\d+", str(text))[:3]] + [0, 0, 0])[:3])
    try:
        veroeffentlicht = json.loads((Path(target) / "jarvis_hud" / "version.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, TypeError):
        veroeffentlicht = None
    if veroeffentlicht and _nummer(veroeffentlicht) > _nummer(daten["version"]):
        daten["version"] = ".".join(map(str, _nummer(veroeffentlicht)))
    daten["repo"] = _repo_aus_git(target) or daten.get("repo", "")
    daten.setdefault("branch", "main")
    summe = hashlib.sha256()
    for folder, dirs, files in os.walk(HUD):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS and not SKIP_DIR_PATTERN.match(name)
                         and (Path(folder) / name).relative_to(HUD).as_posix() not in SKIP_PATHS)
        for name in sorted(files):
            pfad = Path(folder) / name
            if SKIP_FILES.search(name) or pfad == datei:
                continue
            summe.update(pfad.relative_to(HUD).as_posix().encode())
            summe.update(hashlib.sha256(pfad.read_bytes()).digest())
    stand_datei = HUD / ".runtime" / "github-stand.json"
    try:
        alt = json.loads(stand_datei.read_text(encoding="utf-8")).get("summe")
    except (OSError, ValueError):
        alt = None
    if alt and alt != summe.hexdigest():
        teile = [int(x) for x in re.findall(r"\d+", daten["version"])[:3]] + [0, 0, 0]
        daten["version"] = f"{teile[0]}.{teile[1]}.{teile[2] + 1}"
    if alt != summe.hexdigest():
        daten["datum"] = time.strftime("%d.%m.%Y")
    datei.write_text(json.dumps(daten, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    stand_datei.parent.mkdir(parents=True, exist_ok=True)
    stand_datei.write_text(json.dumps({"summe": summe.hexdigest(), "version": daten["version"]}), encoding="utf-8")
    return daten["version"]


def _erste_datei(kandidaten, muster):
    """Erste vorhandene Datei: zuerst die bekannten Namen, sonst die einzige passende im Hauptordner."""
    for pfad in kandidaten:
        if pfad.is_file():
            return pfad
    treffer = sorted(EDITION.glob(muster))
    return treffer[0] if len(treffer) == 1 else None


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
    # Startdatei und Notfall-Datei aus dem letzten Export merken – falls sie hier fehlen, bleiben sie erhalten
    alte_startdateien = {}
    for name in (NEUTRAL["exe"], NEUTRAL["notfall"]):
        try:
            alte_startdateien[name] = (target / name).read_bytes()
        except OSError:
            pass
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
    version = version_pflegen(target)
    print(f"  Version: {version}")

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
    manifest = target / "jarvis_hud/version.json"
    release = json.loads(manifest.read_text(encoding="utf-8"))
    release["distribution"] = "public"
    manifest.write_text(json.dumps(release, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if (EDITION / "installer").is_dir():
        shutil.copytree(EDITION / "installer", target / "installer", dirs_exist_ok=True)
    for name in ("Installieren.bat", "Installieren (Textfenster).bat", "run_jarvis.py", "LICENSE"):
        if (EDITION / name).is_file():
            shutil.copy2(EDITION / name, target / name)

    names = launcher_names()
    exe = _erste_datei([EDITION / names.get("exe", LEGACY["exe"]), EDITION / LEGACY["exe"]], "*.exe")
    if exe:
        shutil.copy2(exe, target / NEUTRAL["exe"])
    elif NEUTRAL["exe"] in alte_startdateien:
        (target / NEUTRAL["exe"]).write_bytes(alte_startdateien[NEUTRAL["exe"]])
    (target / NEUTRAL["start"]).write_text(START, encoding="utf-8", newline="\r\n")
    emergency = _erste_datei([EDITION / names.get("notfall", LEGACY["notfall"]), EDITION / LEGACY["notfall"]],
                             "* Notfall-Rueckgaengig.bat")
    if not emergency and NEUTRAL["notfall"] in alte_startdateien:
        (target / NEUTRAL["notfall"]).write_bytes(alte_startdateien[NEUTRAL["notfall"]])
    if emergency:
        label = Path(emergency.name).stem.replace(" Notfall-Rueckgaengig", "").rstrip(".")
        text = emergency.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"J\.A\.R\.V\.I\.S\.?|JARVIS" + (r"|\b" + re.escape(label) + r"\b" if label else ""), "KI-Assistent", text)
        (target / NEUTRAL["notfall"]).write_text(text, encoding="utf-8", newline="\r\n")
    (target / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (target / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8")
    (target / "README.md").write_text(README, encoding="utf-8")
    # Dieselbe Anleitung als Textdatei – öffnet sich unter Windows per Doppelklick im Editor
    anleitung = re.sub(r"\*\*|`", "", README)
    (target / "Anleitung.txt").write_text(anleitung, encoding="utf-8-sig", newline="\r\n")

    for name in (NEUTRAL["exe"], NEUTRAL["notfall"]):
        if not (target / name).is_file():
            print(f"  ACHTUNG: {name} fehlt im Export – bitte NICHT hochladen und Bescheid geben.")
    print(f"\nFertig: {target}")
    print(f"  {copied} Programmdateien, dazu Installer, Startdateien, README und .gitignore.")
    if too_big:
        print("  Zu groß für GitHub und deshalb weggelassen: " + ", ".join(too_big))
    report = [f"Export nach {target}", f"Version: {version}", f"Dateien: {copied}", "Zu groß: " + (", ".join(too_big) or "keine"),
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
