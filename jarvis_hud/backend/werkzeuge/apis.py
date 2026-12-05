"""Eigene API-Befehle: beliebige Web-Schnittstellen als Werkzeug für Solaris (wie „API calls“ in PyGPT)."""

import json
import re
import uuid
from urllib.parse import quote

import httpx

from .speicher import in_papierkorb, lesen, schreiben

METHODEN = {"GET", "POST", "PUT", "PATCH", "DELETE"}


def alle():
    return lesen("apis.json", [])


def speichern(daten):
    name = re.sub(r"[^\w-]", "_", str(daten.get("name") or "").strip())[:40]
    if not name:
        raise ValueError("Bitte einen Namen ohne Leerzeichen eingeben, z. B. wetter_heute.")
    url = str(daten.get("url") or "").strip()
    if not re.match(r"https?://", url):
        raise ValueError("Die Adresse muss mit http:// oder https:// beginnen.")
    methode = str(daten.get("methode") or "GET").upper()
    if methode not in METHODEN:
        raise ValueError("Unbekannte Methode.")
    kopf = str(daten.get("kopf") or "").strip()
    if kopf:
        try:
            if not isinstance(json.loads(kopf), dict):
                raise ValueError
        except ValueError:
            raise ValueError('Kopfzeilen bitte als JSON angeben, z. B. {"Authorization": "Bearer …"}.')
    eintrag = {"id": str(daten.get("id") or uuid.uuid4().hex[:10]), "name": name, "methode": methode, "url": url,
               "beschreibung": str(daten.get("beschreibung") or "").strip()[:500], "kopf": kopf,
               "inhalt": str(daten.get("inhalt") or "")[:5000]}
    liste = [item for item in alle() if item["id"] != eintrag["id"] and item["name"] != name]
    liste.append(eintrag)
    liste.sort(key=lambda item: item["name"])
    schreiben("apis.json", liste)
    return eintrag


def loeschen(ident):
    for item in alle():
        if item["id"] == ident:
            in_papierkorb("api", item["name"], item)
    schreiben("apis.json", [item for item in alle() if item["id"] != ident])


def zurueck(daten):
    liste = [item for item in alle() if item["name"] != daten["name"]] + [daten]
    liste.sort(key=lambda item: item["name"])
    schreiben("apis.json", liste)


def platzhalter(eintrag):
    text = eintrag["url"] + eintrag["inhalt"] + eintrag["kopf"]
    return sorted(set(re.findall(r"\{(\w+)\}", text)))


def _fuellen(text, werte, url=False):
    def ersetzen(treffer):
        wert = str(werte.get(treffer.group(1), ""))
        return quote(wert, safe="") if url else wert
    return re.sub(r"\{(\w+)\}", ersetzen, text)


async def ausfuehren(eintrag, werte):
    werte = {str(k): str(v)[:2000] for k, v in (werte or {}).items()}
    fehlend = [name for name in platzhalter(eintrag) if name not in werte]
    if fehlend:
        return f"Es fehlen Werte für: {', '.join(fehlend)}."
    kopf = json.loads(_fuellen(eintrag["kopf"], werte)) if eintrag["kopf"] else {}
    inhalt = _fuellen(eintrag["inhalt"], werte) if eintrag["inhalt"] else None
    if inhalt and "content-type" not in {k.casefold() for k in kopf}:
        kopf["Content-Type"] = "application/json" if inhalt.lstrip().startswith(("{", "[")) else "text/plain"
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        antwort = await client.request(eintrag["methode"], _fuellen(eintrag["url"], werte, url=True), headers=kopf,
                                       content=inhalt.encode("utf-8") if inhalt else None)
    return f"Status {antwort.status_code}\n{antwort.text[:12000]}"


def beschreibung_aller():
    return "; ".join(f"{item['name']} ({item['methode']}{', Werte: ' + ', '.join(platzhalter(item)) if platzhalter(item) else ''})"
                     + (f": {item['beschreibung']}" if item["beschreibung"] else "") for item in alle())
