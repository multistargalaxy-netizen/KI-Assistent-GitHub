"""Fehlersammler für die Selbstheilung.

JARVIS sammelt Fehler (abgestürzte eigene Befehle und Code-Fehler im Programm) in
.runtime/studio/fehler.json. Gleiche Fehler werden zusammengefasst und gezählt. Ab der
eingestellten Schwelle (Standard 10) meldet sich JARVIS und repariert sie gesammelt.
"""

import json
import re
import threading
import time
import uuid

from runtime_config import ROOT

STORE = ROOT / ".runtime/studio/fehler.json"
_LOCK = threading.Lock()
MAX_ITEMS = 60
OPEN = "offen"
STATUS = {"offen", "in_arbeit", "behoben", "fehlgeschlagen"}


def _load():
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("items"), list) else {"items": []}
    except (OSError, ValueError):
        return {"items": []}


def _save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    temp = STORE.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(STORE)


def _clean(text, limit):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # Pfade des Nutzers nicht mitschleppen.
    text = re.sub(r"[A-Za-z]:\\[^\s'\"]*", "<pfad>", text)
    return text[:limit]


def record(kind, path, line, error_type, message, prompt=""):
    """Einen Fehler eintragen. Gleiche Fehler (Datei, Zeile, Art) werden hochgezählt."""
    path = str(path).replace("\\", "/")
    key = f"{path}:{line or 0}:{error_type}"
    now = time.time()
    with _LOCK:
        data = _load()
        item = next((entry for entry in data["items"] if entry.get("key") == key), None)
        if item is None:
            item = {"id": uuid.uuid4().hex[:10], "key": key, "art": kind, "datei": path, "zeile": int(line or 0),
                    "typ": str(error_type)[:60], "meldung": _clean(message, 400), "anzahl": 0, "saetze": [],
                    "status": OPEN, "erstmals": now}
            data["items"].insert(0, item)
        elif item.get("status") == "behoben":
            # Taucht ein behobener Fehler wieder auf, ist er wieder offen.
            item["status"] = OPEN
            item["anzahl"] = 0
            item["saetze"] = []
            item.pop("hinweis", None)
        item["anzahl"] = int(item.get("anzahl", 0)) + 1
        item["zuletzt"] = now
        item["meldung"] = _clean(message, 400) or item.get("meldung", "")
        prompt = _clean(prompt, 200)
        if prompt and prompt not in item["saetze"]:
            item["saetze"] = [*item["saetze"][-2:], prompt]
        # Alte erledigte Einträge zuerst verwerfen.
        while len(data["items"]) > MAX_ITEMS:
            done = [entry for entry in data["items"] if entry.get("status") == "behoben"]
            data["items"].remove(done[-1] if done else data["items"][-1])
        _save(data)
        return dict(item)


def open_items(include_failed=False):
    wanted = {OPEN, "fehlgeschlagen"} if include_failed else {OPEN}
    return [dict(item) for item in _load()["items"] if item.get("status") in wanted]


def open_count():
    """Anzahl offener Fehlerfälle (jedes Auftreten zählt)."""
    return sum(int(item.get("anzahl", 1)) for item in open_items())


def set_status(ids, status, hinweis=None):
    if status not in STATUS:
        return
    ids = set(ids)
    with _LOCK:
        data = _load()
        for item in data["items"]:
            if item.get("id") in ids:
                item["status"] = status
                if hinweis is not None:
                    item["hinweis"] = _clean(hinweis, 300)
                elif status in (OPEN, "in_arbeit"):
                    item.pop("hinweis", None)
                if status == "behoben":
                    item["behoben"] = time.time()
        _save(data)


def remove(ident):
    with _LOCK:
        data = _load()
        data["items"] = [item for item in data["items"] if item.get("id") != ident]
        _save(data)


def clear_done():
    with _LOCK:
        data = _load()
        data["items"] = [item for item in data["items"] if item.get("status") != "behoben"]
        _save(data)


def state(settings=None):
    settings = settings or {}
    items = _load()["items"]
    return {"items": items[:40], "offen": open_count(),
            "schwelle": int(settings.get("fehler_schwelle", 10)), "auto": bool(settings.get("fehler_auto", True))}


def groups(items):
    """Offene Fehler nach Datei bündeln – eigene Befehle zuerst, Programmdateien danach."""
    bundles = {}
    for item in items:
        bundles.setdefault(item["datei"], []).append(item)
    return sorted(bundles.items(), key=lambda pair: (not pair[0].startswith("backend/skills/befehle/"), -sum(i["anzahl"] for i in pair[1])))


def describe(path, items):
    """Reparaturauftrag für den Baumeister."""
    lines = [f"Repair errors in {path} of the JARVIS app. Keep every existing feature, the German texts and the design. "
             "Change only what is needed to fix these errors; if a cause is uncertain, make the code robust "
             "(clear German error message instead of crashing). Errors observed while JARVIS was running:"]
    for item in items[:6]:
        where = f" line {item['zeile']}" if item.get("zeile") else ""
        said = "; ".join(f"„{text}“" for text in item.get("saetze", [])) or "-"
        lines.append(f"- {item['typ']}{where} ({item['anzahl']}x): {item['meldung']} | user said: {said}")
    return "\n".join(lines)


def tests(items):
    return [text for item in items for text in item.get("saetze", [])][:5]
