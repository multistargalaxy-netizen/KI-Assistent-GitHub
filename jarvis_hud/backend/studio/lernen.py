"""Lernen ohne Nachtrainieren: Lernbuch (Begriffe, Korrekturen), Wunschliste und vorbereitete Fähigkeiten.

Alles liegt nachvollziehbar in .runtime/studio/lernen.json und lässt sich in der Werkstatt ansehen und löschen.
"""

import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from runtime_config import ROOT

STORE = ROOT / ".runtime/studio/lernen.json"
PREPARED = ROOT / ".runtime/studio/vorbereitet"
_LOCK = threading.Lock()
MAX_ENTRIES = 300
MAX_WISHES = 100


def _plain(text):
    text = unicodedata.normalize("NFKC", str(text or "")).casefold()
    text = re.sub(r"[^\w\säöüß-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _load():
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("eintraege", [])
    data.setdefault("wuensche", [])
    data.setdefault("vorbau", {"tag": "", "anzahl": 0})
    return data


def _save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STORE.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(STORE)


def state():
    with _LOCK:
        data = _load()
    return {"eintraege": data["eintraege"], "wuensche": data["wuensche"], "vorbau": data["vorbau"]}


# ------------------------------------------------------------------ Lernbuch
def learn(phrase, meaning, source="nutzer"):
    phrase, meaning = str(phrase or "").strip()[:200], str(meaning or "").strip()[:600]
    key = _plain(phrase)
    if len(key) < 2 or not meaning or _plain(meaning) == key:
        return None
    with _LOCK:
        data = _load()
        entries = [entry for entry in data["eintraege"] if _plain(entry["phrase"]) != key]
        entry = {"id": uuid.uuid4().hex[:10], "phrase": phrase, "bedeutung": meaning, "quelle": source,
                 "erstellt": time.time(), "genutzt": 0}
        data["eintraege"] = [entry, *entries][:MAX_ENTRIES]
        _save(data)
    return entry


def forget(ident):
    with _LOCK:
        data = _load()
        data["eintraege"] = [entry for entry in data["eintraege"] if entry["id"] != ident]
        _save(data)


def translate(prompt):
    """Bekannte Ausdrücke durch ihre gelernte Bedeutung ersetzen. Gibt (neuer Text, Eintrag) oder (Text, None) zurück."""
    key = _plain(prompt)
    key = re.sub(r"^(?:hey\s+)?jarvis\s+", "", key)
    if not key:
        return prompt, None
    with _LOCK:
        data = _load()
        best = None
        for entry in data["eintraege"]:
            phrase = _plain(entry["phrase"])
            if key == phrase:
                best = (entry, entry["bedeutung"])
                break
            if len(phrase) >= 4 and len(key.split()) <= len(phrase.split()) + 2 and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", key) and (best is None or len(phrase) > len(_plain(best[0]["phrase"]))):
                best = (entry, re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", entry["bedeutung"], key, count=1))
        if best is None:
            return prompt, None
        best[0]["genutzt"] = int(best[0].get("genutzt", 0)) + 1
        _save(data)
    return best[1], best[0]


def vocabulary(limit=40):
    """Wörter aus dem Lernbuch für die Spracherkennung (Namen und eigene Begriffe)."""
    words = []
    for entry in state()["eintraege"]:
        for word in re.findall(r"[A-Za-zÄÖÜäöüß][\wÄÖÜäöüß-]{2,}", entry["phrase"]):
            if word.casefold() not in {item.casefold() for item in words}:
                words.append(word)
    return words[:limit]


TEACH = re.compile(r"^\s*(?:(?:hey\s+)?jarvis[,\s]+)?(?:merk\s+dir\s*[:,]?\s*)?(?:wenn\s+ich\s+(?:sage|schreibe|frage)\s+)[„\"']?(?P<phrase>.+?)[“\"']?"
                   r"\s*[,:]?\s+(?:dann\s+)?(?:meine\s+ich(?:\s+damit)?|hei(?:ss|ß)t\s+das|bedeutet\s+das|sollst\s+du)\s*[:,]?\s*(?P<meaning>.+?)\s*[.!]?\s*$",
                   re.I | re.S)
TEACH_SIMPLE = re.compile(r"^\s*(?:(?:hey\s+)?jarvis[,\s]+)?merk\s+dir\s*[:,]?\s*[„\"']?(?P<phrase>.+?)[“\"']?\s+(?:bedeutet|hei(?:ss|ß)t|ist)\s+"
                          r"(?P<meaning>.+?)\s*[.!]?\s*$", re.I | re.S)
CORRECTION = re.compile(r"^\s*(?:nein|nee|falsch|quatsch|nicht\s+(?:das|so))?[,.!\s]*(?:ich\s+meinte|ich\s+meine|gemeint\s+war|damit\s+meine\s+ich)\s*[:,]?\s*(?P<meaning>.{3,})$",
                        re.I | re.S)
CLARIFY = re.compile(r"(?:mein(?:en|st)\s+(?:sie|du)|was\s+genau|wie\s+meinen|was\s+meinen|nicht\s+(?:ganz\s+)?verstanden|verstehe\s+(?:ich\s+)?nicht|"
                     r"k(?:ö|oe)nnen\s+sie\s+das\s+(?:genauer|n(?:ä|ae)her)|welche[nrs]?\s+\w+\s+meinen)", re.I)
YES_NO = re.compile(r"^\s*(?:ja|nein|ne|nee|jo|okay|ok|gerne|bitte|danke|stopp|egal)\b[\s.!?]*$", re.I)


# ------------------------------------------------------------------ Wunschliste
WISH = re.compile(r"^\s*(?:(?:hey\s+)?jarvis[,\s]+)?(?:setz|schreib|pack)\w*\s+(?:das\s+|bitte\s+)?(?:auf\s+die\s+)?wunschliste\s*[:,]?\s*(?P<text>.*)$|"
                  r"^\s*(?:(?:hey\s+)?jarvis[,\s]+)?wunschliste\s*[:,]\s*(?P<text2>.+)$", re.I | re.S)


def wish(text, source="nutzer"):
    text = str(text or "").strip()[:600]
    if len(text) < 6:
        return None
    key = _plain(text)
    with _LOCK:
        data = _load()
        if any(_plain(item["text"]) == key and item["status"] in ("offen", "vorbereitet") for item in data["wuensche"]):
            return None
        item = {"id": uuid.uuid4().hex[:10], "text": text, "quelle": source, "erstellt": time.time(), "status": "offen"}
        data["wuensche"] = [item, *data["wuensche"]][:MAX_WISHES]
        _save(data)
    return item


def set_wish(ident, **changes):
    with _LOCK:
        data = _load()
        for item in data["wuensche"]:
            if item["id"] == ident:
                item.update(changes)
        _save(data)


def drop_wish(ident):
    with _LOCK:
        data = _load()
        data["wuensche"] = [item for item in data["wuensche"] if item["id"] != ident]
        _save(data)
    (PREPARED / f"{ident}.json").unlink(missing_ok=True)


def next_wish():
    for item in reversed(state()["wuensche"]):
        if item["status"] == "offen":
            return item
    return None


def budget_left(limit):
    today = time.strftime("%Y-%m-%d")
    with _LOCK:
        data = _load()
        used = data["vorbau"]["anzahl"] if data["vorbau"].get("tag") == today else 0
    return max(0, int(limit) - used)


def count_build():
    today = time.strftime("%Y-%m-%d")
    with _LOCK:
        data = _load()
        if data["vorbau"].get("tag") != today:
            data["vorbau"] = {"tag": today, "anzahl": 0}
        data["vorbau"]["anzahl"] += 1
        _save(data)


def save_prepared(ident, patch, digests, summary, builder):
    PREPARED.mkdir(parents=True, exist_ok=True)
    payload = {"patch": {path.as_posix(): text for path, text in patch.items()},
               "digests": {path.as_posix(): value for path, value in digests.items()},
               "summary": summary[-1200:], "builder": builder, "erstellt": time.time()}
    (PREPARED / f"{ident}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def load_prepared(ident):
    try:
        payload = json.loads((PREPARED / f"{ident}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    payload["patch"] = {Path(path): text for path, text in payload.get("patch", {}).items()}
    payload["digests"] = {Path(path): value for path, value in payload.get("digests", {}).items()}
    return payload
