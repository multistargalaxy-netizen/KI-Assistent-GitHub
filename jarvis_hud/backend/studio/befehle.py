"""Selbst gebaute Befehle: jede Datei in backend/skills/befehle ist ein eigener kleiner Befehl.

Aufbau einer Befehlsdatei (nur Python-Standardbibliothek):

    BESCHREIBUNG = "Würfelt eine Zahl von 1 bis 6"
    MUSTER = r"\\bw(?:ü|ue)rf(?:el|le|eln)\\b"      # erkennt den Satz des Nutzers (Groß/Klein egal)
    def ausfuehren(text: str) -> str:              # gibt die deutsche Antwort zurück
        import random
        return f"Eine {random.randint(1, 6)}, Sir."

Neue oder geänderte Dateien werden ohne Neustart geladen.
"""

import ast
import importlib.util
import logging
import re
from pathlib import Path

from runtime_config import ROOT

FOLDER = ROOT / "backend/skills/befehle"
LOGGER = logging.getLogger("jarvis.befehle")
_CACHE = {}

CONTRACT = (
    "Contract for a JARVIS command file backend/skills/befehle/<short_snake_name>.py (Python 3 standard library only): "
    "BESCHREIBUNG = short German description; MUSTER = raw-string regex matching the German trigger words in the user's "
    "sentence (searched case-insensitively, keep it specific); def ausfuehren(text: str) -> str returning the short German "
    "answer that JARVIS speaks, addressing the user as Sir. No network, no subprocess, no file writes, finish within seconds. "
    "Example: BESCHREIBUNG = \"Wirft eine Münze\"\\nMUSTER = r\"\\\\bm(?:ü|ue)nz(?:e|wurf)\\\\b\"\\n"
    "def ausfuehren(text):\\n    import random\\n    return f\"{random.choice(['Kopf', 'Zahl'])}, Sir.\""
)


def is_command_path(path):
    parts = Path(path).parts
    return len(parts) == 4 and parts[:3] == ("backend", "skills", "befehle") and parts[3].endswith(".py") and not parts[3].startswith("_")


def check_source(text):
    """Prüft eine Befehlsdatei ohne sie auszuführen. Gibt eine Fehlermeldung oder None zurück."""
    try:
        tree = ast.parse(text)
    except SyntaxError as error:
        return f"Syntaxfehler: {error}"
    muster = None
    has_run = False
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "MUSTER" for target in node.targets):
            try:
                muster = ast.literal_eval(node.value)
            except ValueError:
                return "MUSTER muss ein fester Text sein."
        if isinstance(node, ast.FunctionDef) and node.name == "ausfuehren":
            has_run = len(node.args.args) >= 1
    if not isinstance(muster, str) or not muster.strip():
        return "MUSTER fehlt."
    try:
        compiled = re.compile(muster, re.I)
    except re.error as error:
        return f"MUSTER ist kein gültiger Suchausdruck: {error}"
    if compiled.search(""):
        return "MUSTER passt auf jeden Text und wäre zu allgemein."
    if not has_run:
        return "Die Funktion ausfuehren(text) fehlt."
    return None


def _load(path):
    spec = importlib.util.spec_from_file_location(f"jarvis_befehl_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pattern = getattr(module, "MUSTER", None)
    if not isinstance(pattern, str) or not callable(getattr(module, "ausfuehren", None)):
        raise ValueError("MUSTER oder ausfuehren fehlt")
    return module, re.compile(pattern, re.I)


def commands():
    FOLDER.mkdir(parents=True, exist_ok=True)
    found = []
    seen = set()
    for path in sorted(FOLDER.glob("*.py")):
        if path.name.startswith("_"):
            continue
        seen.add(path)
        stamp = path.stat().st_mtime_ns
        cached = _CACHE.get(path)
        if cached is None or cached[0] != stamp:
            try:
                module, pattern = _load(path)
                cached = (stamp, module, pattern)
            except Exception as error:  # Eine kaputte Datei darf JARVIS nicht stören.
                LOGGER.warning("Befehl %s konnte nicht geladen werden: %s", path.name, error)
                try:  # für die Selbstheilung merken
                    from studio import fehler as FEHLER
                    FEHLER.record("befehl", f"backend/skills/befehle/{path.name}", getattr(error, "lineno", 0) or 0,
                                  type(error).__name__, f"Befehl lässt sich nicht laden: {error}")
                except Exception:
                    pass
                cached = (stamp, None, None)
            _CACHE[path] = cached
        if cached[1] is not None:
            found.append((path.stem, cached[1], cached[2]))
    for path in list(_CACHE):
        if path not in seen:
            _CACHE.pop(path, None)
    return found


def match(text):
    for name, module, pattern in commands():
        if pattern.search(text):
            return name, module
    return None


def describe():
    return [(name, str(getattr(module, "BESCHREIBUNG", "") or name)) for name, module, _ in commands()]


# --- Werkstatt: Zuordnung und Verwaltung ---------------------------------------------------------
_ABILITY = re.compile(r"\b(?:befehl\w*|f(?:ä|ae)higkeit\w*|dir|dich|jarvis|wenn\s+ich\s+(?:sage|frage|tippe)|kannst|beibringen|"
                      r"lerne?n?|einbauen|erweiter\w*)\b", re.I)
_PROJECT = re.compile(r"\b(?:website|webseite|homepage|landingpage|html|internetseite|programm|app|anwendung|spiel|game|"
                      r"skript|script|tool)\b", re.I)
_WEB = re.compile(r"website|webseite|homepage|landingpage|html|internetseite|seite", re.I)


def build_target(text):
    """Neue Fähigkeit für JARVIS oder eigenes Projekt? Gibt ("ability", None) oder ("project", "website"|"python") zurück."""
    if _ABILITY.search(text or ""):
        return "ability", None
    if _PROJECT.search(text or ""):
        return "project", "website" if _WEB.search(text) else "python"
    return "ability", None


def listing():
    items = []
    for name, module, pattern in commands():
        items.append({"name": name, "beschreibung": str(getattr(module, "BESCHREIBUNG", "") or name)[:200],
                      "muster": pattern.pattern[:120]})
    return items


def run(name, text="test"):
    for found, module, _ in commands():
        if found == name:
            return str(module.ausfuehren(text) or "Erledigt, Sir.")[:2000]
    raise ValueError("Diesen Befehl gibt es nicht mehr.")


def remove(name):
    """Verschiebt einen Befehl in den Papierkorb-Ordner statt ihn endgültig zu löschen."""
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}", str(name or "")):
        raise ValueError("Ungültiger Befehlsname.")
    source = FOLDER / f"{name}.py"
    if not source.is_file():
        raise ValueError("Diesen Befehl gibt es nicht mehr.")
    bin_folder = FOLDER / "_papierkorb"
    bin_folder.mkdir(parents=True, exist_ok=True)
    import time
    source.replace(bin_folder / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.py")
    _CACHE.pop(source, None)


_RISKY = re.compile(r"\b(?:urllib|requests|http\.client|socket|subprocess|ctypes|shutil|os\.(?:system|remove|unlink|rmdir|popen|startfile)|"
                    r"open\s*\(|pathlib|webbrowser|winreg)\b")


def risky_source(text):
    """True, wenn ein Befehl ins Internet geht, Programme startet oder Dateien anfasst – dann immer nachfragen."""
    return bool(_RISKY.search(text or ""))
