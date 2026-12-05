"""Sprachen des Assistenten: welche Sprachen er hört, spricht und in welchen er antwortet.

Gespeichert in .runtime/voice/sprachen.json als {"aktiv": ["de", "en"]} – die erste Sprache ist die
Hauptsprache. Nur diese Sprachen werden erkannt und für Antworten genutzt.

Stimmen: Deutsch (ausgewählte Piper-Stimmen) und Englisch (Kokoro) sind fest hinterlegt. Für alle anderen
Sprachen kommt das offizielle Piper-Verzeichnis (voices.json von rhasspy/piper-voices) zum Einsatz; es wird
einmal geladen und in .runtime/voice/piper-voices.json zwischengespeichert.
"""

import json
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / ".runtime/voice/sprachen.json"
CATALOG_FILE = ROOT / ".runtime/voice/piper-voices.json"
CATALOG_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"
DEFAULT = ["de", "en"]
_LOCK = threading.Lock()

NAMES = {
    "de": "Deutsch", "en": "Englisch", "fr": "Französisch", "es": "Spanisch", "it": "Italienisch", "pt": "Portugiesisch",
    "nl": "Niederländisch", "pl": "Polnisch", "ru": "Russisch", "uk": "Ukrainisch", "tr": "Türkisch", "sv": "Schwedisch",
    "da": "Dänisch", "no": "Norwegisch", "fi": "Finnisch", "cs": "Tschechisch", "sk": "Slowakisch", "sl": "Slowenisch",
    "hu": "Ungarisch", "ro": "Rumänisch", "el": "Griechisch", "ar": "Arabisch", "fa": "Persisch", "zh": "Chinesisch",
    "vi": "Vietnamesisch", "ca": "Katalanisch", "cy": "Walisisch", "is": "Isländisch", "ka": "Georgisch", "kk": "Kasachisch",
    "lb": "Luxemburgisch", "lv": "Lettisch", "ne": "Nepalesisch", "sr": "Serbisch", "sw": "Suaheli", "hi": "Hindi",
    "ml": "Malayalam", "id": "Indonesisch", "ko": "Koreanisch", "ja": "Japanisch", "he": "Hebräisch", "bg": "Bulgarisch",
    "hr": "Kroatisch", "lt": "Litauisch", "et": "Estnisch", "sq": "Albanisch", "bs": "Bosnisch", "mk": "Mazedonisch",
}
# Kurzer Satz zum Probehören in jeder Sprache
GREETINGS = {
    "de": "Hallo. So klingt meine deutsche Stimme.", "en": "Hello. This is how my English voice sounds.",
    "fr": "Bonjour. Voici ma voix française.", "es": "Hola. Así suena mi voz en español.",
    "it": "Ciao. Questa è la mia voce italiana.", "pt": "Olá. Esta é a minha voz em português.",
    "nl": "Hallo. Zo klinkt mijn Nederlandse stem.", "pl": "Cześć. Tak brzmi mój polski głos.",
    "ru": "Привет. Так звучит мой русский голос.", "uk": "Привіт. Так звучить мій український голос.",
    "tr": "Merhaba. Türkçe sesim böyle.", "sv": "Hej. Så här låter min svenska röst.",
    "da": "Hej. Sådan lyder min danske stemme.", "no": "Hei. Slik høres min norske stemme ut.",
    "fi": "Hei. Tältä kuulostaa suomenkielinen ääneni.", "cs": "Ahoj. Takto zní můj český hlas.",
    "hu": "Szia. Így hangzik a magyar hangom.", "ro": "Salut. Așa sună vocea mea în română.",
    "el": "Γεια σας. Έτσι ακούγεται η ελληνική μου φωνή.", "ar": "مرحبا. هكذا يبدو صوتي العربي.",
    "zh": "你好。这是我的中文声音。", "vi": "Xin chào. Đây là giọng tiếng Việt của tôi.",
}

_STATE = {"mtime": None, "active": list(DEFAULT)}
_CATALOG = {"mtime": None, "data": {}}


def active():
    """Aktive Sprachen, Hauptsprache zuerst."""
    try:
        mtime = FILE.stat().st_mtime
    except OSError:
        return list(DEFAULT)
    if mtime != _STATE["mtime"]:
        try:
            data = json.loads(FILE.read_text(encoding="utf-8")).get("aktiv")
            codes = [code for code in data if isinstance(code, str) and code in NAMES] if isinstance(data, list) else []
            _STATE["active"] = codes or list(DEFAULT)
        except (OSError, ValueError, AttributeError):
            _STATE["active"] = list(DEFAULT)
        _STATE["mtime"] = mtime
    return list(_STATE["active"])


def primary():
    return active()[0]


def set_active(codes):
    codes = [code for code in dict.fromkeys(codes) if code in NAMES][:6]
    if not codes:
        raise ValueError("Bitte mindestens eine Sprache wählen.")
    with _LOCK:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text(json.dumps({"aktiv": codes}, ensure_ascii=False), encoding="utf-8")
    return codes


def name(code):
    return NAMES.get(code, code)


def catalog():
    """Piper-Verzeichnis (voices.json) – geladen und zwischengespeichert; leer, solange es offline nicht vorliegt."""
    try:
        mtime = CATALOG_FILE.stat().st_mtime
    except OSError:
        return {}
    if mtime != _CATALOG["mtime"]:
        try:
            _CATALOG["data"] = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _CATALOG["data"] = {}
        _CATALOG["mtime"] = mtime
    return _CATALOG["data"]


def fetch_catalog():
    """Piper-Verzeichnis aus dem Internet holen (einmalig, ca. 0,5 MB)."""
    import httpx

    with httpx.Client(timeout=httpx.Timeout(30, connect=10), follow_redirects=True) as client:
        response = client.get(CATALOG_URL)
        response.raise_for_status()
        data = response.json()
    CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = CATALOG_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    temporary.replace(CATALOG_FILE)
    return data


QUALITY = {"high": "hoch", "medium": "mittel", "low": "einfach", "x_low": "sehr einfach"}
QUALITY_ORDER = {"high": 0, "medium": 1, "low": 2, "x_low": 3}


def piper_voices(code):
    """Alle Piper-Stimmen einer Sprache, beste Qualität zuerst: [(Schlüssel, Anzeige, Ordner, Dateien)]."""
    result = []
    for key, entry in catalog().items():
        language = entry.get("language") or {}
        if language.get("family") != code:
            continue
        files = [path for path in (entry.get("files") or {}) if path.endswith((".onnx", ".onnx.json"))]
        if len(files) < 2:
            continue
        region = language.get("country_english") or language.get("region") or ""
        quality = entry.get("quality", "")
        label = f"{str(entry.get('name', key)).replace('_', ' ').title()} – {region}, Qualität {QUALITY.get(quality, quality)}"
        result.append((key, label, quality, files))
    result.sort(key=lambda item: (QUALITY_ORDER.get(item[2], 9), item[1]))
    return [(key, label, files) for key, label, _quality, files in result]


def available_languages():
    """Sprachen, für die es eine Stimme gibt (Deutsch und Englisch immer)."""
    families = {(entry.get("language") or {}).get("family") for entry in catalog().values()}
    codes = ["de", "en", *sorted((code for code in families if code in NAMES and code not in ("de", "en")), key=name)]
    return [{"code": code, "name": name(code)} for code in codes]
