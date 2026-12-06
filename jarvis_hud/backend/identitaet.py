"""Name des Assistenten – einer für alle Personen.

Gespeichert in .runtime/identitaet.json. Solange kein Name gewählt ist, heißt er sichtbar
„Assistent“ und die App zeigt das Auswahlfenster. Intern bleiben alle Befehle auf „Jarvis“
ausgerichtet; der gewählte Name wird beim Hören und Lesen darauf abgebildet und in jeder
Ausgabe wieder eingesetzt. „JARVIS“ selbst ist nicht mehr wählbar.
"""

import json
import re
import threading

from runtime_config import ROOT

FILE = ROOT / ".runtime/identitaet.json"
DEFAULT = "JARVIS"     # nur noch interner Rufname der Befehle
FALLBACK = "Assistent"  # sichtbar, bis ein Name gewählt ist
SUGGESTIONS = [
    {"name": "Talos", "logo": "talos", "hintergrund": "schmiede", "text": "Der bronzene Wächter-Roboter der griechischen Sage – der erste künstliche Diener."},
    {"name": "Kairo", "logo": "kairo", "hintergrund": "duene", "text": "Griechisch für „der richtige Moment“. Kurz, klar, gut zu rufen."},
    {"name": "Zephyr", "logo": "zephyr", "hintergrund": "himmel", "text": "Der Westwind: leicht, schnell und immer da."},
    {"name": "Solaris", "logo": "solaris", "hintergrund": "korona", "text": "Nach dem Science-Fiction-Klassiker – ruhig und etwas geheimnisvoll."},
    {"name": "Lyra", "logo": "lyra", "hintergrund": "sterne", "text": "Ein Sternbild am Sommerhimmel – weich und elegant."},
]
AVATAR_DEFAULTS = {"avatar": "auge", "avatar_groesse": "gross_mitte", "avatar_bewegung": "lebhaft", "akzentfarbe": None}
AVATAR_CHOICES = {
    "avatar": {"auge", "reaktor", "welle", "sonne", "robot", "partikel", "kristall", "pixel", "eigenes_bild"},
    "avatar_groesse": {"gross_mitte", "klein_ecke", "aus"},
    "avatar_bewegung": {"lebhaft", "ruhig", "still"},
}
APPEARANCE_FIELDS = AVATAR_DEFAULTS.keys()
_LOCK = threading.RLock()
_CACHE = {"mtime": None, "name": None, "logo": "auge", "farbe": None, "hintergrund": "stadt", **AVATAR_DEFAULTS}
BACKGROUNDS = {"stadt", "schmiede", "duene", "himmel", "korona", "sterne"}
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
LOGOS = {"auge", "talos", "kairo", "zephyr", "solaris", "lyra"}
GENERATED = re.compile(r"gen:[0-3]:\d{1,3}")  # selbst entworfenes Logo für eigene Namen


def valid_logo(value):
    return isinstance(value, str) and (value in LOGOS or bool(GENERATED.fullmatch(value)))
VALID = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß .\-]{1,23}")
# Fremdwörter und Alltagswörter, die als Aufweckwort ständig falsch auslösen würden.
BLOCKED = {"alexa", "siri", "google", "cortana", "ja", "nein", "hallo", "okay", "ok", "computer", "stop", "stopp"}
# Teile von Dateinamen und Pfaden („JARVIS Notfall-Rueckgaengig.bat“) bleiben unverändert.
_OLD = re.compile(r"(?<![\\/\w])(?:J\.A\.R\.V\.I\.S\.?|JARVIS|Jarvis)(?![\w\\/]|\.(?:py|bat|exe|md)\b|\s+Notfall)")


def _is_jarvis(value):
    return str(value or "").casefold().replace(".", "").replace(" ", "") == "jarvis"


def chosen_name():
    """Der gewählte Name oder None, solange noch keiner gewählt ist."""
    with _LOCK:
        try:
            mtime = FILE.stat().st_mtime_ns
        except OSError:
            _CACHE.update(mtime=None, name=None)
            return None
        if mtime != _CACHE["mtime"]:
            try:
                data = json.loads(FILE.read_text(encoding="utf-8"))
                value = data.get("name") or ""
                _CACHE["name"] = value if VALID.fullmatch(value) and not _is_jarvis(value) else None
                _CACHE["logo"] = data.get("logo") if valid_logo(data.get("logo")) else "auge"
                _CACHE["farbe"] = data.get("farbe") if isinstance(data.get("farbe"), str) and COLOR.fullmatch(data["farbe"]) else None
                _CACHE["hintergrund"] = data.get("hintergrund") if data.get("hintergrund") in BACKGROUNDS else "stadt"
                for key, default in AVATAR_DEFAULTS.items():
                    option = data.get(key)
                    _CACHE[key] = option if _valid_avatar(key, option) else default
            except (OSError, ValueError, AttributeError, TypeError):
                _CACHE["name"] = None
            _CACHE["mtime"] = mtime
        return _CACHE["name"]


def name():
    return chosen_name() or FALLBACK


def chosen():
    return chosen_name() is not None


def custom():
    # „JARVIS“ gibt es sichtbar nicht mehr – auch ohne Wahl wird es ersetzt.
    return True


def logo():
    chosen_name()
    return _CACHE["logo"] if _CACHE["name"] else "auge"


def farbe():
    chosen_name()
    return _CACHE["farbe"] if _CACHE["name"] else None


def hintergrund():
    chosen_name()
    return _CACHE["hintergrund"] if _CACHE["name"] else "stadt"


def _valid_avatar(key, value):
    if key == "akzentfarbe":
        return value is None or (isinstance(value, str) and bool(COLOR.fullmatch(value)))
    return isinstance(value, str) and value in AVATAR_CHOICES[key]


def _avatar_values(updates):
    current = {key: _CACHE[key] for key in AVATAR_DEFAULTS} if chosen_name() else AVATAR_DEFAULTS.copy()
    for key, value in (updates or {}).items():
        if key not in APPEARANCE_FIELDS or not _valid_avatar(key, value):
            raise ValueError("Bitte ein gültiges Aussehen auswählen.")
        current[key] = value
    return current


def _write(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(FILE)
    _CACHE["mtime"] = None


def set_avatar(updates):
    with _LOCK:
        if not chosen_name():
            raise ValueError("Bitte zuerst einen Namen wählen.")
        _write({"name": name(), "logo": logo(), "farbe": farbe(), "hintergrund": hintergrund(), **_avatar_values(updates)})


def set_hintergrund(background):
    """Nur den Hintergrund wechseln – Name, Logo, Farbe und Gesicht bleiben."""
    with _LOCK:
        if not chosen_name():
            raise ValueError("Bitte zuerst einen Namen wählen.")
        if background not in BACKGROUNDS:
            raise ValueError("Unbekannter Hintergrund.")
        _write({"name": name(), "logo": logo(), "farbe": farbe(), "hintergrund": background, **_avatar_values({})})


def set_name(value, logo_id=None, color=None, background=None, avatar_updates=None):
    value = " ".join(str(value or "").split()).strip(" .-")
    if not value or _is_jarvis(value):
        raise ValueError("Bitte einen eigenen Namen wählen.")
    if not VALID.fullmatch(value):
        raise ValueError("Bitte einen Namen mit 2 bis 24 Buchstaben eingeben.")
    if value.casefold() in BLOCKED:
        raise ValueError("Dieser Name würde ständig aus Versehen auslösen. Bitte einen anderen wählen.")
    with _LOCK:
        if not valid_logo(logo_id):
            logo_id = next((item["logo"] for item in SUGGESTIONS if item["name"].casefold() == value.casefold()), "auge")
        color = color if isinstance(color, str) and COLOR.fullmatch(color) else None
        if background not in BACKGROUNDS:
            background = next((item["hintergrund"] for item in SUGGESTIONS if item["name"].casefold() == value.casefold()), "stadt")
        _write({"name": value, "logo": logo_id, "farbe": color, "hintergrund": background, **_avatar_values(avatar_updates)})
    return value


def _name_pattern():
    words = [re.escape(part) for part in name().split()]
    return r"\s+".join(words)


def canonical(text):
    """Eigenen Namen am Satzanfang auf „Jarvis“ abbilden, damit alle Befehle weiter greifen."""
    if not custom() or not isinstance(text, str):
        return text
    return re.sub(rf"^(\s*(?:hey|hallo|ok|okay)?[\s,]*){_name_pattern()}\b", r"\1Jarvis", text, count=1, flags=re.I)


def rebrand(text):
    """„JARVIS“ in Ausgaben durch den eigenen Namen ersetzen."""
    if not custom() or not isinstance(text, str) or not text:
        return text
    return _OLD.sub(name(), text)


def check(value):
    """Name prüfen, ohne ihn zu speichern (für das Probehören)."""
    value = " ".join(str(value or "").split()).strip(" .-")
    return value if VALID.fullmatch(value) and not _is_jarvis(value) and value.casefold() not in BLOCKED else None


def state():
    with _LOCK:
        return {"name": name(), "chosen": chosen(), "logo": logo(), "farbe": farbe(), "hintergrund": hintergrund(),
                **_avatar_values(None), "suggestions": SUGGESTIONS}
