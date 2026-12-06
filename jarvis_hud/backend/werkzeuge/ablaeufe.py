"""Studio: Abläufe aus Bausteinen – zusammenklicken, speichern, starten und planen.

Ein Ablauf besteht aus Knoten (Bausteinen) und Kanten (Verbindungen). Er beginnt immer beim Start-Knoten und
folgt den Verbindungen. Jeder Schritt läuft durch Solaris selbst (wie eine Routine): Risikostufen, Freigaben und
der Not-Halt gelten genauso wie im Gespräch. Das Studio kann nichts, was Solaris sonst nicht darf.

Bausteine:
  start      – Auslöser: von Hand, täglich zu einer Uhrzeit, alle N Minuten oder per Sprachwort
  auftrag    – Solaris bekommt eine Aufgabe („Fasse {vorher} zusammen“)
  werkzeug   – ein Befehl an Solaris (Smart Home, Programme, Dateien, Lautstärke …)
  agent      – einen eigenen Agenten mit Auftrag laufen lassen
  sagen      – Solaris spricht einen Text
  telegram   – Nachricht an das eigene Telegram (Gruppe „Senden“ der Risikostufen)
  warten     – Pause in Sekunden
  bedingung  – Ja/Nein je nach Ergebnis des vorigen Schritts
  frage      – Rückfrage an dich: Ja geht weiter, Nein nimmt den anderen Weg
  ende       – Ablauf beenden

Platzhalter in Texten: {vorher} (Ergebnis des vorigen Schritts), {datum}, {uhrzeit}.
"""

import asyncio
import copy
import logging
import re
import time
import uuid
from contextlib import suppress
from datetime import datetime, timedelta

from .speicher import in_papierkorb, lesen, schreiben

LOGGER = logging.getLogger(__name__)
DATEI = "ablaeufe.json"
PROTOKOLL = "ablauf_protokoll.json"
ZUSTAND = "ablauf_zustand.json"

MAX_ABLAEUFE = 100
MAX_KNOTEN = 40
MAX_KANTEN = 80
MAX_SCHRITTE = 60         # Schutz gegen Endlosschleifen
MAX_TEXT = 2000
PROTOKOLL_MAX = 50
VERPASST_MINUTEN = 15     # wie bei geplanten Aufgaben: ältere Termine werden nicht nachgeholt
MIN_INTERVALL = 5

TYPEN = ("start", "auftrag", "werkzeug", "agent", "sagen", "telegram", "warten", "bedingung", "frage", "ende")
TITEL = {"start": "Start", "auftrag": "Solaris-Auftrag", "werkzeug": "Werkzeug", "agent": "Agent", "sagen": "Sprechen",
         "telegram": "Telegram", "warten": "Warten", "bedingung": "Bedingung", "frage": "Rückfrage", "ende": "Ende"}
AUSLOESER = ("manuell", "zeit", "intervall", "sprache")
PRUEFUNGEN = ("enthaelt", "enthaelt_nicht", "leer", "nicht_leer")
KATEGORIEN = ("smarthome", "programm", "dateien", "ton", "web", "pc", "sonstiges")


def ausgaenge(typ):
    if typ in ("bedingung", "frage"):
        return ("ja", "nein")
    if typ == "ende":
        return ()
    return ("aus",)


# ---------------------------------------------------------------- prüfen und speichern
def _text(wert, laenge=MAX_TEXT):
    return str(wert or "").replace("\r\n", "\n").strip()[:laenge]


def _zahl(wert, standard, unten, oben):
    try:
        zahl = int(float(wert))
    except (TypeError, ValueError):
        zahl = standard
    return max(unten, min(oben, zahl))


def _uhrzeit(wert):
    treffer = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(wert or ""))
    if not treffer or int(treffer.group(1)) > 23 or int(treffer.group(2)) > 59:
        return "07:00"
    return f"{int(treffer.group(1)):02d}:{treffer.group(2)}"


def _knoten(roh):
    if not isinstance(roh, dict):
        raise ValueError("Ein Baustein ist beschädigt.")
    typ = str(roh.get("typ") or "")
    if typ not in TYPEN:
        raise ValueError(f"Unbekannter Baustein „{typ[:20]}“.")
    ident = str(roh.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", ident):
        ident = uuid.uuid4().hex[:8]
    k = {"id": ident, "typ": typ, "x": _zahl(roh.get("x"), 0, -5000, 5000), "y": _zahl(roh.get("y"), 0, -5000, 5000),
         "aus": bool(roh.get("aus")) and typ != "start", "titel": _text(roh.get("titel"), 60)}
    if typ == "start":
        k["ausloeser"] = roh.get("ausloeser") if roh.get("ausloeser") in AUSLOESER else "manuell"
        k["uhrzeit"] = _uhrzeit(roh.get("uhrzeit"))
        tage = roh.get("tage") if isinstance(roh.get("tage"), list) else list(range(7))
        k["tage"] = sorted({t for t in tage if isinstance(t, int) and not isinstance(t, bool) and 0 <= t <= 6})
        k["minuten"] = _zahl(roh.get("minuten"), 60, MIN_INTERVALL, 24 * 60)
        k["wort"] = _text(roh.get("wort"), 60)
        if k["ausloeser"] == "zeit" and not k["tage"]:
            raise ValueError("Beim Start „Täglich“ bitte mindestens einen Wochentag wählen.")
        if k["ausloeser"] == "sprache" and len(k["wort"]) < 3:
            raise ValueError("Beim Start „Sprachwort“ bitte ein Stichwort mit mindestens 3 Zeichen eintragen.")
    elif typ in ("auftrag", "werkzeug", "sagen", "telegram", "frage"):
        k["text"] = _text(roh.get("text"))
        if typ == "werkzeug":
            k["kategorie"] = roh.get("kategorie") if roh.get("kategorie") in KATEGORIEN else "sonstiges"
    elif typ == "agent":
        k["agent"] = _text(roh.get("agent"), 40)
        k["text"] = _text(roh.get("text"))
    elif typ == "warten":
        k["sekunden"] = _zahl(roh.get("sekunden"), 10, 1, 3600)
    elif typ == "bedingung":
        k["pruefung"] = roh.get("pruefung") if roh.get("pruefung") in PRUEFUNGEN else "enthaelt"
        k["wert"] = _text(roh.get("wert"), 200)
    return k


def normalisieren(daten):
    """Ablauf prüfen und in eine saubere Form bringen. Fehler → ValueError mit verständlichem Text."""
    if not isinstance(daten, dict):
        raise ValueError("Der Ablauf ist beschädigt.")
    name = _text(daten.get("name"), 60)
    if not name:
        raise ValueError("Bitte dem Ablauf einen Namen geben.")
    roh_knoten = daten.get("knoten") if isinstance(daten.get("knoten"), list) else []
    roh_kanten = daten.get("kanten") if isinstance(daten.get("kanten"), list) else []
    if len(roh_knoten) > MAX_KNOTEN:
        raise ValueError(f"Höchstens {MAX_KNOTEN} Bausteine pro Ablauf.")
    if len(roh_kanten) > MAX_KANTEN:
        raise ValueError(f"Höchstens {MAX_KANTEN} Verbindungen pro Ablauf.")
    knoten, gesehen = [], set()
    for roh in roh_knoten:
        k = _knoten(roh)
        while k["id"] in gesehen:
            k["id"] = uuid.uuid4().hex[:8]
        gesehen.add(k["id"])
        knoten.append(k)
    starts = [k for k in knoten if k["typ"] == "start"]
    if len(starts) != 1:
        raise ValueError("Ein Ablauf braucht genau einen Start-Baustein.")
    typ_von = {k["id"]: k["typ"] for k in knoten}
    kanten, belegt = [], set()
    for roh in roh_kanten:
        if not isinstance(roh, dict):
            continue
        von, nach = str(roh.get("von") or ""), str(roh.get("nach") or "")
        ausgang = str(roh.get("ausgang") or "aus")
        if von not in typ_von or nach not in typ_von or von == nach or typ_von[nach] == "start":
            continue  # Verbindung zu einem gelöschten Baustein oder zurück zum Start: still verwerfen
        if ausgang not in ausgaenge(typ_von[von]) or (von, ausgang) in belegt:
            continue  # jeder Ausgang führt zu genau einem nächsten Schritt
        belegt.add((von, ausgang))
        kanten.append({"von": von, "nach": nach, "ausgang": ausgang})
    ident = str(daten.get("id") or "")
    if not re.fullmatch(r"[a-f0-9]{10}", ident):
        ident = uuid.uuid4().hex[:10]
    return {"id": ident, "name": name, "aktiv": bool(daten.get("aktiv", True)), "knoten": knoten, "kanten": kanten,
            "geaendert": time.time()}


def alle():
    daten = lesen(DATEI, [])
    return daten if isinstance(daten, list) else []


def finden(name_oder_id):
    suche = str(name_oder_id or "").strip().casefold()
    liste = alle()
    for item in liste:
        if item.get("id") == name_oder_id or str(item.get("name", "")).casefold() == suche:
            return item
    return next((item for item in liste if suche and suche in str(item.get("name", "")).casefold()), None)


def speichern(daten):
    ablauf = normalisieren(daten)
    liste = [item for item in alle() if item.get("id") != ablauf["id"]]
    if any(str(item.get("name", "")).casefold() == ablauf["name"].casefold() for item in liste):
        raise ValueError("Es gibt schon einen Ablauf mit diesem Namen.")
    if len(liste) >= MAX_ABLAEUFE:
        raise ValueError(f"Höchstens {MAX_ABLAEUFE} Abläufe.")
    liste.append(ablauf)
    liste.sort(key=lambda item: str(item.get("name", "")).casefold())
    schreiben(DATEI, liste)
    return ablauf


def _freier_name(name):
    namen = {str(item.get("name", "")).casefold() for item in alle()}
    if name.casefold() not in namen:
        return name
    for nummer in range(2, 200):
        kandidat = f"{name[:52]} ({nummer})"
        if kandidat.casefold() not in namen:
            return kandidat
    raise ValueError("Bitte einen anderen Namen wählen.")


def loeschen(ident):
    liste = alle()
    for item in liste:
        if item.get("id") == ident:
            in_papierkorb("ablauf", item.get("name", "Ablauf"), item)
    schreiben(DATEI, [item for item in liste if item.get("id") != ident])
    zustand = lesen(ZUSTAND, {})
    if isinstance(zustand, dict) and zustand.pop(ident, None) is not None:
        schreiben(ZUSTAND, zustand)


def zurueck(daten):
    daten = {**daten, "id": uuid.uuid4().hex[:10]}
    daten["name"] = _freier_name(str(daten.get("name") or "Ablauf"))
    return speichern(daten)


def kopieren(ident):
    quelle = finden(ident)
    if quelle is None:
        raise ValueError("Diesen Ablauf gibt es nicht mehr.")
    kopie = copy.deepcopy(quelle)
    kopie["id"] = ""
    kopie["name"] = _freier_name(f"{quelle['name'][:50]} Kopie")
    kopie["aktiv"] = False  # eine Kopie startet nicht von selbst doppelt
    return speichern(kopie)


def exportieren(ident):
    """Ablauf als Vorlage zum Weitergeben – ohne Kennung, Zeitstempel oder Laufdaten."""
    ablauf = finden(ident)
    if ablauf is None:
        raise ValueError("Diesen Ablauf gibt es nicht mehr.")
    return {"solaris_ablauf": 1, "name": ablauf["name"], "knoten": ablauf["knoten"], "kanten": ablauf["kanten"]}


def importieren(daten):
    if not isinstance(daten, dict) or daten.get("solaris_ablauf") != 1:
        raise ValueError("Das ist keine Solaris-Ablaufvorlage.")
    neu = {"name": _freier_name(_text(daten.get("name"), 60) or "Importierter Ablauf"), "aktiv": False,
           "knoten": daten.get("knoten"), "kanten": daten.get("kanten")}
    return speichern(neu)


# ---------------------------------------------------------------- Vorlagen
def _k(ident, typ, x, y, **felder):
    return {"id": ident, "typ": typ, "x": x, "y": y, **felder}


def _v(von, nach, ausgang="aus"):
    return {"von": von, "nach": nach, "ausgang": ausgang}


VORLAGEN = {
    "Morgen-Briefing": {
        "beschreibung": "Jeden Morgen um 7 Uhr: Wetter, Termine und Nachrichten – vorgelesen und per Telegram.",
        "knoten": [
            _k("s", "start", 60, 160, ausloeser="zeit", uhrzeit="07:00", tage=[0, 1, 2, 3, 4]),
            _k("a", "auftrag", 300, 160, text="Gib mir ein kurzes Morgen-Briefing für {datum}: Wetter, meine Termine heute "
                                             "und die drei wichtigsten Nachrichten. Höchstens 8 Sätze."),
            _k("b", "sagen", 560, 100, text="{vorher}"),
            _k("c", "telegram", 800, 100, text="Morgen-Briefing {datum}:\n{vorher}"),
            _k("e", "ende", 1040, 100)],
        "kanten": [_v("s", "a"), _v("a", "b"), _v("b", "c"), _v("c", "e")]},
    "Webseite beobachten": {
        "beschreibung": "Jede Stunde eine Seite prüfen und nur melden, wenn etwas Bestimmtes dasteht.",
        "knoten": [
            _k("s", "start", 60, 160, ausloeser="intervall", minuten=60),
            _k("a", "auftrag", 300, 160, text="Lies die Webseite https://example.com und nenne nur den aktuellen Preis "
                                             "bzw. die wichtigste Neuigkeit in einem Satz."),
            _k("b", "bedingung", 560, 160, pruefung="enthaelt", wert="verfügbar"),
            _k("c", "telegram", 800, 80, text="Treffer auf der beobachteten Seite: {vorher}"),
            _k("e", "ende", 800, 260)],
        "kanten": [_v("s", "a"), _v("a", "b"), _v("b", "c", "ja"), _v("b", "e", "nein")]},
    "Feierabend": {
        "beschreibung": "Auf das Wort „Feierabend“: Notiz sichern, Licht aus, Musik leiser, gute Wünsche.",
        "knoten": [
            _k("s", "start", 60, 160, ausloeser="sprache", wort="Feierabend"),
            _k("a", "werkzeug", 300, 160, kategorie="smarthome", text="Schalte das Licht im Arbeitszimmer aus"),
            _k("b", "werkzeug", 540, 160, kategorie="ton", text="Lautstärke auf 20 Prozent"),
            _k("c", "sagen", 780, 160, text="Schönen Feierabend! Ich halte hier die Stellung."),
            _k("e", "ende", 1020, 160)],
        "kanten": [_v("s", "a"), _v("a", "b"), _v("b", "c"), _v("c", "e")]},
    "Agenten-Team": {
        "beschreibung": "Recherche, Text, Prüfung – erst nach deinem Ja bekommst du das Ergebnis vorgelesen.",
        "knoten": [
            _k("s", "start", 60, 160),
            _k("a", "auftrag", 300, 160, titel="Recherche", text="Recherchiere im Web die wichtigsten Fakten zu: Solarstrom auf dem Balkon. Stichpunkte."),
            _k("b", "auftrag", 540, 160, titel="Schreiben", text="Schreibe aus diesen Stichpunkten einen verständlichen Text mit 6 Sätzen:\n{vorher}"),
            _k("c", "auftrag", 780, 160, titel="Prüfen", text="Prüfe diesen Text auf Fehler und verbessere ihn. Gib nur den fertigen Text aus:\n{vorher}"),
            _k("d", "frage", 1020, 160, text="Der Text ist fertig. Soll ich ihn vorlesen?"),
            _k("f", "sagen", 1260, 80, text="{vorher}"),
            _k("e", "ende", 1260, 260)],
        "kanten": [_v("s", "a"), _v("a", "b"), _v("b", "c"), _v("c", "d"), _v("d", "f", "ja"), _v("d", "e", "nein"), _v("f", "e")]},
    "Downloads aufräumen": {
        "beschreibung": "Fragt erst nach und sortiert dann den Downloads-Ordner nach Dateiart.",
        "knoten": [
            _k("s", "start", 60, 160),
            _k("d", "frage", 300, 160, text="Soll ich den Ordner Downloads jetzt nach Dateiart sortieren?"),
            _k("a", "werkzeug", 540, 80, kategorie="dateien", text="Sortiere die Dateien im Ordner Downloads nach Dateiart in Unterordner "
                                                                  "(Bilder, Dokumente, Archive, Programme, Sonstiges)."),
            _k("b", "sagen", 780, 80, text="Downloads sind aufgeräumt."),
            _k("e", "ende", 780, 260)],
        "kanten": [_v("s", "d"), _v("d", "a", "ja"), _v("d", "e", "nein"), _v("a", "b"), _v("b", "e")]},
}


def vorlagen():
    return [{"name": name, "beschreibung": item["beschreibung"]} for name, item in VORLAGEN.items()]


def aus_vorlage(name):
    vorlage = VORLAGEN.get(str(name))
    if vorlage is None:
        raise ValueError("Diese Vorlage gibt es nicht.")
    return speichern({"name": _freier_name(str(name)), "aktiv": False,
                      "knoten": copy.deepcopy(vorlage["knoten"]), "kanten": copy.deepcopy(vorlage["kanten"])})


# ---------------------------------------------------------------- Hilfen für den Lauf
def einsetzen(text, vorher, jetzt=None):
    jetzt = jetzt or datetime.now()
    tage = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
    werte = {"vorher": str(vorher or "").strip(), "datum": f"{tage[jetzt.weekday()]}, {jetzt:%d.%m.%Y}",
             "uhrzeit": f"{jetzt:%H:%M}"}
    return re.sub(r"\{(vorher|datum|uhrzeit)\}", lambda treffer: werte[treffer.group(1)], str(text or ""))


def pruefen(knoten, vorher):
    """Bedingung → True (Ja) oder False (Nein)."""
    text = str(vorher or "").casefold()
    wert = str(knoten.get("wert") or "").casefold().strip()
    art = knoten.get("pruefung")
    if art == "leer":
        return not text.strip()
    if art == "nicht_leer":
        return bool(text.strip())
    if art == "enthaelt_nicht":
        return wert not in text if wert else True
    return wert in text if wert else bool(text.strip())


def startknoten(ablauf):
    return next((k for k in ablauf.get("knoten", []) if k.get("typ") == "start"), None)


def faellig(ablauf, zuletzt, jetzt):
    """Zeitplan prüfen. Rückgabe (Entscheidung, neuer „zuletzt“-Wert).
    Entscheidung: "los" (jetzt starten), "verpasst" (zu spät, nur merken) oder None (nichts tun)."""
    start = startknoten(ablauf)
    if not ablauf.get("aktiv") or start is None:
        return None, zuletzt
    if start.get("ausloeser") == "zeit":
        if jetzt.weekday() not in start.get("tage", []):
            return None, zuletzt
        stunde, minute = (int(teil) for teil in start.get("uhrzeit", "07:00").split(":"))
        geplant = jetzt.replace(hour=stunde, minute=minute, second=0, microsecond=0)
        if jetzt < geplant or zuletzt == geplant.isoformat(timespec="minutes"):
            return None, zuletzt
        neu = geplant.isoformat(timespec="minutes")
        if jetzt - geplant > timedelta(minutes=VERPASST_MINUTEN):
            return "verpasst", neu
        return "los", neu
    if start.get("ausloeser") == "intervall":
        try:
            letzte = datetime.fromisoformat(zuletzt) if zuletzt else None
        except ValueError:
            letzte = None
        if letzte is None or letzte > jetzt:
            return None, jetzt.isoformat(timespec="seconds")  # ab jetzt zählen
        if jetzt - letzte >= timedelta(minutes=int(start.get("minuten", 60))):
            return "los", jetzt.isoformat(timespec="seconds")
    return None, zuletzt


_BEFEHL = re.compile(r"^(?:(?:hey|hallo|ok)\s+)?(?:[a-zäöüß][\w.\-]{1,23}[,\s]+)?(?:bitte\s+)?"
                     r"(?:starte|start|führe|fuehre)\s+(?:den\s+|das\s+)?(?:ablauf|workflow|studio-ablauf)\s+[„\"']?(.+?)[“\"']?"
                     r"(?:\s+aus)?[.!\s]*$", re.I)


def per_sprache(prompt):
    """Ablauf zum Gesagten: „Starte Ablauf Morgen-Briefing“ oder das Sprachwort eines aktiven Ablaufs."""
    from jarvis import routinen

    text = str(prompt or "").strip()
    if not text or len(text) > 200:
        return None
    if treffer := _BEFEHL.match(text):
        gefunden = finden(treffer.group(1).strip())
        if gefunden is not None:
            return gefunden
    kandidaten = []
    for ablauf in alle():
        start = startknoten(ablauf)
        if ablauf.get("aktiv") and start and start.get("ausloeser") == "sprache" and start.get("wort"):
            kandidaten.append({"phrase": start["wort"], "ablauf": ablauf})
    if not kandidaten:
        return None
    treffer = routinen.finden(text, kandidaten)
    return treffer["ablauf"] if treffer else None


# ---------------------------------------------------------------- Ausführen
class Lauf:
    def __init__(self, ablauf, ausloeser):
        self.id = uuid.uuid4().hex[:10]
        self.ablauf = ablauf
        self.ausloeser = ausloeser
        self.status = {}
        self.ergebnisse = {}
        self.protokoll = []
        self.phase = "laeuft"
        self.meldung = ""
        self.aktuell = None
        self.beginn = time.time()
        self.ende = None

    def zustand(self):
        return {"id": self.id, "ablauf": self.ablauf["id"], "name": self.ablauf["name"], "ausloeser": self.ausloeser,
                "status": dict(self.status), "ergebnisse": dict(self.ergebnisse), "protokoll": list(self.protokoll[-40:]),
                "phase": self.phase, "meldung": self.meldung, "aktuell": self.aktuell, "beginn": self.beginn, "ende": self.ende}


LAUF = None        # letzter bzw. laufender Lauf (für die Live-Anzeige)
_AUFGABE = None    # laufende Aufgabe (zum Stoppen)


def laeuft():
    return _AUFGABE is not None and not _AUFGABE.done()


def _sitzungen(session):
    app = getattr(getattr(session, "socket", None), "app", None)
    everyday = getattr(getattr(app, "state", None), "everyday", None)
    sitzungen = [item for item in tuple(getattr(everyday, "sessions", ()) or ()) if not getattr(item, "remote", False)]
    return sitzungen or [session]


async def _melden(session, lauf):
    for sitzung in _sitzungen(session):
        with suppress(Exception):
            await sitzung.send("wz", bereich="ablauf", lauf=lauf.zustand())


def _protokoll_speichern(lauf):
    eintrag = {"id": lauf.id, "ablauf": lauf.ablauf["id"], "name": lauf.ablauf["name"], "ausloeser": lauf.ausloeser,
               "phase": lauf.phase, "meldung": lauf.meldung[:300], "beginn": lauf.beginn, "ende": lauf.ende,
               "schritte": [{"titel": s["titel"], "ok": s["ok"], "ergebnis": s["ergebnis"][:200]} for s in lauf.protokoll[-20:]]}
    liste = lesen(PROTOKOLL, [])
    liste = liste if isinstance(liste, list) else []
    liste.insert(0, eintrag)
    schreiben(PROTOKOLL, liste[:PROTOKOLL_MAX])


def protokoll():
    daten = lesen(PROTOKOLL, [])
    return daten if isinstance(daten, list) else []


def _titel(k):
    return k.get("titel") or TITEL.get(k["typ"], k["typ"])


async def _schritt(session, ablauf, k, vorher):
    """Einen Baustein ausführen. Rückgabe: (Ausgang, Ergebnis, ok, Meldung)."""
    typ = k["typ"]
    if k.get("aus"):
        return ("ja" if typ in ("bedingung", "frage") else "aus"), vorher, True, "ausgeschaltet – übersprungen"
    if typ == "start":
        return "aus", vorher, True, ""
    if typ == "ende":
        return None, vorher, True, ""
    if typ in ("auftrag", "werkzeug"):
        text = einsetzen(k.get("text"), vorher).strip()
        if not text:
            return "aus", vorher, False, "Kein Text eingetragen."
        vorher_verweigert = getattr(session, "verweigert", 0)
        antwort = await session.chat(text)
        if getattr(session, "verweigert", 0) != vorher_verweigert:
            return "aus", vorher, False, "Abgelehnt oder unter Sicherheit verboten."
        if not antwort:
            return "aus", vorher, False, "Keine Antwort erhalten."
        return "aus", str(antwort).strip()[:6000], True, ""
    if typ == "agent":
        from . import _modell, agenten

        agent = agenten.finden(k.get("agent"))
        if agent is None:
            return "aus", vorher, False, "Diesen Agenten gibt es nicht mehr."
        mission = agenten.AgentMission(session, agent, einsetzen(k.get("text"), vorher))
        session.mission = mission
        ergebnis = await mission.run(_modell(session))
        if mission.phase != "done":
            return "aus", vorher, False, ergebnis or "Der Agent ist nicht fertig geworden."
        return "aus", str(ergebnis or "").strip()[:6000], True, ""
    if typ == "sagen":
        text = einsetzen(k.get("text"), vorher).strip()
        if not text:
            return "aus", vorher, False, "Kein Text eingetragen."
        if getattr(session, "desktop", False) and getattr(session, "voice", None) is not None:
            session.voice.announce(session, text[:1500], "de")
        await session.send("answer", text=text[:4000])
        return "aus", vorher, True, ""
    if typ == "telegram":
        text = einsetzen(k.get("text"), vorher).strip()
        if not text:
            return "aus", vorher, False, "Kein Text eingetragen."
        bot = getattr(getattr(getattr(session, "socket", None), "app", None), "state", None)
        bot = getattr(bot, "telegram", None)
        if bot is None or not getattr(bot, "bereit", False):
            return "aus", vorher, False, "Telegram ist nicht eingerichtet oder gerade nicht verbunden."
        erlaubt = await session.freigeben("senden", uuid.uuid4().hex, "Telegram-Nachricht an dich senden",
                                          {"Ablauf": ablauf["name"], "Text": text[:300]}, mark_denied=False)
        if not erlaubt:
            return "aus", vorher, False, "Senden wurde nicht freigegeben."
        await bot.senden(text[:4000])
        return "aus", vorher, True, ""
    if typ == "warten":
        from jarvis.routinen import nothalt_aktiv

        ende = time.monotonic() + int(k.get("sekunden", 10))
        while (rest := ende - time.monotonic()) > 0:
            if nothalt_aktiv():
                return "aus", vorher, False, "Not-Halt."
            await asyncio.sleep(min(1, rest))
        return "aus", vorher, True, ""
    if typ == "bedingung":
        ja = pruefen(k, vorher)
        return ("ja" if ja else "nein"), vorher, True, "Ja" if ja else "Nein"
    if typ == "frage":
        text = einsetzen(k.get("text"), vorher).strip() or "Soll der Ablauf weitergehen?"
        ja = await session.approve(uuid.uuid4().hex, f"Ablauf „{ablauf['name']}“ fragt", {"Frage": text[:500]}, mark_denied=False)
        return ("ja" if ja else "nein"), vorher, True, "Ja" if ja else "Nein"
    return "aus", vorher, False, "Unbekannter Baustein."


async def ausfuehren(session, ablauf, ausloeser="manuell"):
    """Einen Ablauf Schritt für Schritt ausführen. Rückgabe: kurzer Bericht."""
    global LAUF, _AUFGABE
    from jarvis.routinen import NOTHALT_HINWEIS, nothalt_aktiv

    if not laeuft():  # auch per Sprache gestartete Abläufe lassen sich über „Stopp“ im Studio beenden
        _AUFGABE = asyncio.current_task()
    if nothalt_aktiv():
        return f"Den Ablauf „{ablauf['name']}“ starte ich nicht. " + NOTHALT_HINWEIS
    ablauf = normalisieren(ablauf)  # nie mit beschädigten Daten laufen
    knoten = {k["id"]: k for k in ablauf["knoten"]}
    weiter = {(kante["von"], kante["ausgang"]): kante["nach"] for kante in ablauf["kanten"]}
    lauf = Lauf(ablauf, ausloeser)
    LAUF = lauf
    aktuell, vorher, schritte = startknoten(ablauf)["id"], "", 0
    alt_shortcut = getattr(session, "in_shortcut", False)
    session.in_shortcut = True  # Schritte starten keine Routinen und lernen nichts Neues
    await _melden(session, lauf)
    with suppress(Exception):
        await session.send("studio_notice", text=f"Ablauf „{ablauf['name']}“ läuft.")
    try:
        while aktuell is not None:
            if nothalt_aktiv():
                lauf.phase, lauf.meldung = "angehalten", "Not-Halt – Ablauf angehalten."
                break
            schritte += 1
            if schritte > MAX_SCHRITTE:
                lauf.phase, lauf.meldung = "fehler", f"Nach {MAX_SCHRITTE} Schritten angehalten – vermutlich eine Schleife."
                break
            k = knoten[aktuell]
            lauf.aktuell = aktuell
            lauf.status[aktuell] = "laeuft"
            await _melden(session, lauf)
            ausgang, ergebnis, ok, meldung = await _schritt(session, ablauf, k, vorher)
            lauf.status[aktuell] = ("aus" if k.get("aus") else "fertig") if ok else "fehler"
            if ok and k["typ"] in ("bedingung", "frage") and not k.get("aus"):
                lauf.status[aktuell] = ausgang
            anzeige = meldung or (str(ergebnis) if ergebnis != vorher else "")
            lauf.ergebnisse[aktuell] = anzeige[:1500]
            lauf.protokoll.append({"knoten": aktuell, "titel": _titel(k), "ok": ok, "ergebnis": anzeige[:600],
                                   "zeit": time.time()})
            if not ok:
                lauf.phase, lauf.meldung = "fehler", f"„{_titel(k)}“ hat nicht geklappt: {meldung}"
                break
            vorher = ergebnis
            if ausgang is None:
                break
            aktuell = weiter.get((aktuell, ausgang))
        if lauf.phase == "laeuft":
            lauf.phase, lauf.meldung = "fertig", f"Ablauf „{ablauf['name']}“ ist fertig."
    except asyncio.CancelledError:
        lauf.phase, lauf.meldung = "abgebrochen", f"Ablauf „{ablauf['name']}“ abgebrochen."
        if lauf.aktuell and lauf.status.get(lauf.aktuell) == "laeuft":
            lauf.status[lauf.aktuell] = "fehler"
        raise
    except Exception as fehler:
        LOGGER.exception("Ablauf fehlgeschlagen")
        lauf.phase, lauf.meldung = "fehler", f"Ablauf „{ablauf['name']}“ fehlgeschlagen: {fehler}"
        if lauf.aktuell:
            lauf.status[lauf.aktuell] = "fehler"
    finally:
        session.in_shortcut = alt_shortcut
        lauf.ende, lauf.aktuell = time.time(), None
        with suppress(Exception):
            await asyncio.to_thread(_protokoll_speichern, lauf)
        with suppress(Exception):
            await asyncio.shield(_melden(session, lauf))
        with suppress(Exception):
            await asyncio.shield(session.send("studio_notice", text=lauf.meldung, error=lauf.phase != "fertig"))
    return lauf.meldung


def starten(session, ablauf, ausloeser="manuell"):
    """Ablauf im Hintergrund starten (als laufender Auftrag der Sitzung: „Stopp“ und Not-Halt brechen ihn ab)."""
    global _AUFGABE
    from jarvis.routinen import NOTHALT_HINWEIS, nothalt_aktiv

    if nothalt_aktiv():
        raise ValueError(f"Ablauf „{ablauf['name']}“ nicht gestartet. " + NOTHALT_HINWEIS)
    if laeuft():
        raise ValueError("Es läuft schon ein Ablauf. Bitte warten oder „Stopp“ drücken.")
    if getattr(session, "chat_busy", False):
        raise ValueError("Solaris arbeitet gerade an einem anderen Auftrag. Bitte kurz warten.")

    async def lauf():
        try:
            return await ausfuehren(session, ablauf, ausloeser)
        finally:
            with suppress(Exception):
                await asyncio.shield(session.send("busy", active=False))

    aufgabe = asyncio.create_task(lauf())
    _AUFGABE = aufgabe
    session.chat_job = aufgabe
    return aufgabe


async def stoppen():
    aufgabe = _AUFGABE
    if aufgabe is None or aufgabe.done():
        return False
    aufgabe.cancel()
    await asyncio.gather(aufgabe, return_exceptions=True)
    return True


async def zeitplan_schleife(app, intervall=20):
    """Geplante Abläufe starten (täglich zu einer Uhrzeit oder alle N Minuten)."""
    from jarvis.routinen import nothalt_aktiv

    while True:
        await asyncio.sleep(intervall)
        try:
            if nothalt_aktiv():
                continue
            sitzungen = [s for s in tuple(app.state.everyday.sessions) if getattr(s, "desktop", False)]
            if not sitzungen:
                continue  # keine Oberfläche offen: nichts verbrauchen
            jetzt = datetime.now()
            zustand = lesen(ZUSTAND, {})
            zustand = zustand if isinstance(zustand, dict) else {}
            geaendert = False
            for ablauf in alle():
                entscheidung, neu = faellig(ablauf, zustand.get(ablauf["id"]), jetzt)
                if neu != zustand.get(ablauf["id"]) and entscheidung != "los":
                    zustand[ablauf["id"]], geaendert = neu, True
                if entscheidung == "verpasst":
                    for s in sitzungen:
                        with suppress(Exception):
                            await s.send("studio_notice", text=f"Ablauf „{ablauf['name']}“ wurde verpasst und nicht nachgeholt.")
                if entscheidung != "los":
                    continue
                sitzung = sitzungen[-1]
                for _ in range(30):
                    if not sitzung.chat_busy and not laeuft():
                        break
                    await asyncio.sleep(2)
                if sitzung.chat_busy or laeuft() or nothalt_aktiv():
                    continue  # beim nächsten Durchgang neu versuchen (danach gilt er als verpasst)
                zustand[ablauf["id"]], geaendert = neu, True
                with suppress(Exception):
                    await asyncio.to_thread(schreiben, ZUSTAND, zustand)
                    geaendert = False
                try:
                    starten(sitzung, ablauf, "zeitplan")
                except ValueError as fehler:
                    with suppress(Exception):
                        await sitzung.send("studio_notice", text=str(fehler), error=True)
            if geaendert:
                await asyncio.to_thread(schreiben, ZUSTAND, zustand)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Zeitplan der Abläufe fehlgeschlagen")
