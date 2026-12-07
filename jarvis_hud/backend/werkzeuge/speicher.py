"""Gemeinsame Ablage der Werkzeuge: kleine JSON-Dateien unter .runtime/studio/werkzeuge."""

import json
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1].parent  # jarvis_hud
DATA = ROOT / ".runtime" / "studio" / "werkzeuge"
_LOCK = threading.RLock()


def lesen(name, standard):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return standard


def schreiben(name, daten):
    with _LOCK:
        DATA.mkdir(parents=True, exist_ok=True)
        ziel = DATA / name
        temp = ziel.with_suffix(".tmp")
        temp.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(ziel)


def einstellungen():
    return {"sandkasten": False, "bedeutung": False, "ui_sprache": "de", **lesen("einstellungen.json", {})}


def einstellung_setzen(schluessel, wert):
    daten = lesen("einstellungen.json", {})
    daten[schluessel] = wert
    schreiben("einstellungen.json", daten)


# ---------------------------------------------------------------- Papierkorb von Solaris
# Gelöschte Agenten, API-Befehle, Profile, Ordner und Kalendernotizen landen hier und lassen sich
# wiederherstellen (die letzten 100). Zugangsschlüssel kommen bewusst nicht hinein.
def in_papierkorb(art, name, daten):
    import time
    import uuid

    with _LOCK:
        liste = lesen("papierkorb.json", [])
        liste.insert(0, {"id": uuid.uuid4().hex[:10], "art": art, "name": str(name)[:120], "daten": daten, "zeit": time.time()})
        schreiben("papierkorb.json", liste[:100])


def papierkorb():
    return lesen("papierkorb.json", [])


def aus_papierkorb(ident):
    with _LOCK:
        liste = papierkorb()
        eintrag = next((item for item in liste if item["id"] == ident), None)
        if eintrag is None:
            raise ValueError("Dieser Eintrag ist nicht mehr im Papierkorb.")
        schreiben("papierkorb.json", [item for item in liste if item["id"] != ident])
        return eintrag


def papierkorb_leeren(ident=None):
    with _LOCK:
        schreiben("papierkorb.json", [] if ident is None else [item for item in papierkorb() if item["id"] != ident])


def wissen_merken(wissen, sammlung=None, dokument=None):
    """Vor dem Löschen im Wissensarchiv den Inhalt in den Papierkorb legen (höchstens ca. 3 MB Text)."""
    with wissen.lock:
        name = None
        if sammlung:
            zeile = wissen.db.execute("SELECT name FROM collections WHERE id = ?", (sammlung,)).fetchone()
            name = zeile[0] if zeile else "Sammlung"
            dokumente = wissen.db.execute("SELECT id, name, source FROM documents WHERE collection = ?", (sammlung,)).fetchall()
        else:
            dokumente = wissen.db.execute("SELECT id, name, source, collection FROM documents WHERE id = ?", (dokument,)).fetchall()
            if dokumente:
                zeile = wissen.db.execute("SELECT name FROM collections WHERE id = ?", (dokumente[0][3],)).fetchone()
                name = zeile[0] if zeile else "Sammlung"
        inhalt, groesse = [], 0
        for ident, titel, quelle, *_ in dokumente:
            text = "\n\n".join(row[0] for row in wissen.db.execute("SELECT text FROM chunks WHERE document = ? ORDER BY rowid", (ident,)))
            groesse += len(text)
            if groesse > 3_000_000:
                break
            inhalt.append({"name": titel, "quelle": quelle or "", "text": text})
    if inhalt:
        in_papierkorb("wissen", f"{name}" + (f" · {inhalt[0]['name']}" if dokument else " (ganze Sammlung)"),
                      {"sammlung": name, "dokumente": inhalt})
