"""Bedeutungs-Suche im Wissensarchiv: findet passende Stellen auch ohne gleiche Wörter (lokale Embeddings über Ollama)."""

import logging
import sqlite3
import threading

import httpx
import numpy as np

from .speicher import DATA, einstellungen

LOGGER = logging.getLogger(__name__)
MODELL = "paraphrase-multilingual"  # mehrsprachig, ca. 560 MB, läuft lokal
_LOCK = threading.Lock()
_CACHE = {"anzahl": -1, "ids": None, "matrix": None}


def _ollama():
    from runtime_config import OLLAMA_ORIGIN

    return OLLAMA_ORIGIN


def _db():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / "bedeutung.sqlite3", check_same_thread=False)
    db.execute("CREATE TABLE IF NOT EXISTS vektoren (id INTEGER PRIMARY KEY, daten BLOB NOT NULL)")
    return db


def modell_da():
    try:
        antwort = httpx.get(_ollama() + "/api/tags", timeout=5)
        return any(item.get("name", "").split(":")[0] == MODELL for item in antwort.json().get("models", []))
    except Exception:
        return False


def modell_laden(fortschritt=None):
    with httpx.stream("POST", _ollama() + "/api/pull", json={"name": MODELL, "stream": True}, timeout=None) as antwort:
        import json

        for zeile in antwort.iter_lines():
            if not zeile.strip():
                continue
            info = json.loads(zeile)
            if info.get("error"):
                raise ValueError("Ollama: " + info["error"])
            if fortschritt and info.get("total"):
                fortschritt(int(100 * (info.get("completed") or 0) / info["total"]))


def vektoren(texte, zeit=300):
    antwort = httpx.post(_ollama() + "/api/embed", json={"model": MODELL, "input": texte}, timeout=zeit)
    antwort.raise_for_status()
    daten = np.asarray(antwort.json()["embeddings"], dtype=np.float32)
    norm = np.linalg.norm(daten, axis=1, keepdims=True)
    return daten / np.maximum(norm, 1e-9)


def einlesen(wissen, fortschritt=None):
    """Alle Abschnitte des Wissensarchivs ohne Vektor nachberechnen."""
    with wissen.lock:
        zeilen = wissen.db.execute("SELECT rowid, text FROM chunks").fetchall()
    with _LOCK:
        db = _db()
        vorhanden = {row[0] for row in db.execute("SELECT id FROM vektoren")}
        fehlend = [row for row in zeilen if row[0] not in vorhanden]
        for start in range(0, len(fehlend), 32):
            stueck = fehlend[start:start + 32]
            werte = vektoren([text[:2000] for _, text in stueck])
            db.executemany("INSERT OR REPLACE INTO vektoren VALUES (?, ?)",
                           [(ident, werte[n].tobytes()) for n, (ident, _) in enumerate(stueck)])
            db.commit()
            if fortschritt:
                fortschritt(min(100, int(100 * (start + len(stueck)) / max(1, len(fehlend)))))
        db.close()
        _CACHE["anzahl"] = -1
    return len(fehlend)


def _matrix():
    with _LOCK:
        db = _db()
        anzahl = db.execute("SELECT COUNT(*) FROM vektoren").fetchone()[0]
        if anzahl != _CACHE["anzahl"]:
            zeilen = db.execute("SELECT id, daten FROM vektoren").fetchall()
            _CACHE["ids"] = np.asarray([row[0] for row in zeilen], dtype=np.int64)
            _CACHE["matrix"] = (np.vstack([np.frombuffer(row[1], dtype=np.float32) for row in zeilen])
                                if zeilen else np.zeros((0, 1), dtype=np.float32))
            _CACHE["anzahl"] = anzahl
        db.close()
        return _CACHE["ids"], _CACHE["matrix"]


def suchen(wissen, frage, sammlung=None, grenze=5):
    ids, matrix = _matrix()
    if not len(ids):
        return []
    werte = matrix @ vektoren([str(frage)[:2000]], zeit=8)[0]  # im Gespräch nie lange warten
    reihenfolge = np.argsort(-werte)[:grenze * 6]
    treffer = []
    with wissen.lock:
        for index in reihenfolge:
            if werte[index] < 0.35:
                break
            zeile = wissen.db.execute(
                "SELECT chunks.text, documents.name, chunks.collection FROM chunks JOIN documents ON documents.id = chunks.document "
                "WHERE chunks.rowid = ?", (int(ids[index]),)).fetchone()
            if zeile and (not sammlung or zeile[2] == sammlung):
                treffer.append({"text": zeile[0], "document": zeile[1], "passt": round(float(werte[index]), 2)})
            if len(treffer) >= grenze:
                break
    return treffer


def einbinden(wissen):
    """Die normale Wissenssuche um die Bedeutungs-Suche erweitern (wenn eingeschaltet)."""
    original = wissen.search
    if getattr(original, "_bedeutung", False):
        return

    def search(query, collection=None, limit=5):
        treffer = original(query, collection, limit)
        if not einstellungen().get("bedeutung"):
            return treffer
        try:
            neu = suchen(wissen, query, collection, limit)
        except Exception as fehler:
            LOGGER.warning("Bedeutungs-Suche nicht möglich: %s", fehler)
            return treffer
        gesehen = {item["text"] for item in neu}
        return (neu + [item for item in treffer if item["text"] not in gesehen])[:max(limit, len(neu))]

    search._bedeutung = True
    wissen.search = search
