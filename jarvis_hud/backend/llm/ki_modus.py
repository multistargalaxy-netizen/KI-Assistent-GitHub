"""KI-Modus dieser Installation: Cloud (kostenloser API-Schlüssel) oder lokales Modell.

Die Einstellung liegt in jarvis_hud/.runtime/ki-modus.json und bleibt bei Updates erhalten.
- modus "cloud": Es läuft kein lokales Denkmodell (kein Ollama, keine 30 GB Modelle).
- modus "lokal": Ollama mit lokalem Modell wie bisher (Standard für ältere Installationen).
- cloud_voll: Nur wenn der Nutzer es ausdrücklich einschaltet, bekommt der Cloud-Anbieter Gedächtnis-Kontext
  und darf PC-Werkzeuge aufrufen (ausgeführt wird immer lokal). Sonst bleibt die Cloud ein reiner Textassistent.
"""
import json
from pathlib import Path

import httpx

from runtime_config import ROOT

DATEI = ROOT / ".runtime" / "ki-modus.json"
STANDARD = {"modus": "lokal", "cloud_voll": False, "sparmodus": "auto"}

# Anbieter für Einrichtung und Verbindungstest (OpenAI-kompatible Schnittstellen der Gratisstufen)
TEST = {
    "groq": ("https://api.groq.com/openai/v1/models", "GROQ_API_KEY"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/models", "GEMINI_API_KEY"),
}


def lesen(pfad: Path = DATEI):
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return dict(STANDARD)
    if not isinstance(daten, dict):
        return dict(STANDARD)
    return {"modus": "cloud" if daten.get("modus") == "cloud" else "lokal",
            "cloud_voll": daten.get("cloud_voll") is True,
            "sparmodus": daten.get("sparmodus") if daten.get("sparmodus") in ("an", "aus") else "auto"}


def schreiben(pfad: Path = DATEI, **aenderung):
    daten = {**lesen(pfad), **{k: v for k, v in aenderung.items() if k in STANDARD}}
    daten["modus"] = "cloud" if daten["modus"] == "cloud" else "lokal"
    daten["cloud_voll"] = daten["cloud_voll"] is True
    daten["sparmodus"] = daten["sparmodus"] if daten["sparmodus"] in ("an", "aus") else "auto"
    pfad.parent.mkdir(parents=True, exist_ok=True)
    zwischen = pfad.with_suffix(".tmp")
    zwischen.write_text(json.dumps(daten, indent=2), encoding="utf-8")
    zwischen.replace(pfad)
    return daten


def nur_cloud(pfad: Path = DATEI):
    return lesen(pfad)["modus"] == "cloud"


async def verbindung_testen(anbieter, schluessel, *, transport=None):
    """Prüft einen Schlüssel mit einer kostenlosen Modell-Liste (verbraucht kein Kontingent)."""
    if anbieter not in TEST:
        return False, "Unbekannter Anbieter."
    schluessel = str(schluessel or "").strip()
    if not schluessel:
        return False, "Bitte zuerst einen Schlüssel eingeben."
    url = TEST[anbieter][0]
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(15, connect=5), transport=transport) as http:
            antwort = await http.get(url, headers={"Authorization": f"Bearer {schluessel}"})
    except httpx.HTTPError:
        return False, "Keine Verbindung zum Anbieter. Bitte Internetverbindung prüfen."
    if antwort.status_code == 200:
        return True, "Verbindung erfolgreich – der Schlüssel funktioniert."
    if antwort.status_code in (400, 401, 403):
        return False, "Der Schlüssel wurde abgelehnt. Bitte prüfen, ob er vollständig kopiert wurde."
    if antwort.status_code == 429:
        return True, "Schlüssel gültig – das Tageslimit ist gerade erreicht, später geht es weiter."
    return False, f"Der Anbieter meldet einen Fehler ({antwort.status_code}). Bitte später erneut versuchen."
