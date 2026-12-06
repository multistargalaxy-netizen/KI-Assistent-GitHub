"""Not-Halt und Routinen (Modi) per Sprache.

Not-Halt: „Alles stopp“ / „Not-Halt“ hält alles Automatische an (Aufträge, Missionen, Agenten,
PC-Steuerung durch die KI, geplante Aufgaben, Routinen). Der Zustand bleibt auch über einen Neustart
erhalten, bis man „Not-Halt aufheben“ sagt. Direkte Befehle des Nutzers funktionieren weiter.

Routinen: Ein Stichwort startet mehrere Befehle nacheinander („Feierabend-Modus“). Sie liegen als
Kurzbefehle in studio/media.py (SHORTCUTS); hier stehen Erkennung, Vorlagen und das Anlegen per Sprache.
"""

import json
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # jarvis_hud
NOTHALT_DATEI = ROOT / ".runtime" / "nothalt.json"

# Anrede nur mit bekanntem Namen („Jarvis“ – der eigene Name wird vorher dazu umgewandelt) oder mit Komma („Talos, …“),
# damit Fragen wie „Wie Not-Halt aufheben?“ nicht als Befehl gelten.
_ANREDE = r"^(?:(?:hey|hallo|ok)\s+)?(?:(?:jarvis|computer|solaris)[,\s]+|[a-zäöüß][\w.\-]{1,23},\s*)?(?:bitte\s+)?"
_ENDE = r"(?:\s+bitte)?[.!?\s]*$"
_ENDE_BEFEHL = r"(?:\s+bitte)?[.!\s]*$"  # ohne „?“: „Not-Halt aufheben?“ ist eine Frage, kein Befehl

NOTHALT = re.compile(
    _ANREDE + r"(?:not[\s\-]?(?:halt|stopp?|aus)|alles\s+(?:stopp?|anhalten|abbrechen)|stopp?\s+alles|"
    r"halte?\s+alles\s+an|alle\s+aufgaben\s+(?:stoppen|anhalten|abbrechen))(?:\s+(?:sofort|jetzt))?" + _ENDE, re.I)
AUFHEBEN = re.compile(
    _ANREDE + r"(?:not[\s\-]?(?:halt|stopp?|aus)\s+(?:aufheben|beenden|lösen|loesen|zurücknehmen|zuruecknehmen|ende)|"
    r"hebe?\s+(?:den\s+)?not[\s\-]?(?:halt|stopp?|aus)\s+auf|alles\s+wieder\s+(?:freigeben|erlauben)|"
    r"automatik\s+wieder\s+(?:an|einschalten|freigeben))" + _ENDE_BEFEHL, re.I)

# Geplante Aufgaben, die länger als so viele Minuten überfällig sind (Solaris war aus oder Not-Halt aktiv),
# werden nicht nachgeholt, sondern nur gemeldet.
VERPASST_MINUTEN = 15


_AKTIV = None  # Zustand im Speicher – maßgeblich; die Datei sorgt nur dafür, dass er einen Neustart überdauert


def nothalt_aktiv():
    global _AKTIV
    if _AKTIV is None:
        try:
            daten = json.loads(NOTHALT_DATEI.read_text(encoding="utf-8"))
            if not isinstance(daten, dict) or not isinstance(daten.get("aktiv"), bool):
                raise ValueError("Not-Halt-Datei ohne gültigen Zustand")
            _AKTIV = daten["aktiv"]
        except FileNotFoundError:
            _AKTIV = False
        except (OSError, ValueError, AttributeError):
            _AKTIV = True  # Datei beschädigt oder nicht lesbar: lieber angehalten bleiben
    return _AKTIV


def nothalt_setzen(aktiv):
    """Zuerst im Speicher setzen (wirkt sofort), dann sicher speichern. Rückgabe: ob das Speichern geklappt hat."""
    global _AKTIV
    _AKTIV = bool(aktiv)
    try:
        NOTHALT_DATEI.parent.mkdir(parents=True, exist_ok=True)
        temp = NOTHALT_DATEI.with_suffix(".tmp")
        temp.write_text(json.dumps({"aktiv": _AKTIV, "zeit": time.time()}), encoding="utf-8")
        temp.replace(NOTHALT_DATEI)
        return True
    except OSError:
        return False


NOTHALT_HINWEIS = "Der Not-Halt ist aktiv. Sag „Not-Halt aufheben“, dann geht es weiter."


# ---------------------------------------------------------------- Routinen erkennen
_START = re.compile(
    r"^(?:(?:starte|start|aktiviere|aktivier|schalte|schalt|mach|mache|wechsle|wechsel|geh|gehe|führe|fuehre)\s+)?"
    r"(?:(?:mal\s+)?(?:in\s+)?(?:den|die|das|meinen|meine|mein)\s+)?(?:(?:routine|modus|kurzbefehl)\s+)?", re.I)
_SCHLUSS = re.compile(r"(?:[\s\-]*(?:modus|routine))?(?:\s+(?:an|ein|starten|aktivieren|einschalten|ausführen|ausfuehren))?$", re.I)
_KEIN_START = re.compile(r"(?:\?\s*$|\b(?:aus|ausschalten|abschalten|beenden|stoppen|stopp|löschen|loeschen|ändern|aendern)[.!\s]*$)", re.I)


def kern(text):
    """„Starte den Feierabend-Modus“ → „feierabend“ (zum Vergleich mit dem Stichwort)."""
    text = re.sub(r"^(?:(?:hey|hallo|ok)\s+)?(?:jarvis|computer)?[\s,]*", "", str(text).casefold())
    text = re.sub(r"\s+", " ", text).strip(" .!?")
    text = _START.sub("", text, count=1)
    text = _SCHLUSS.sub("", text, count=1)
    return text.strip(" -")


def finden(prompt, routinen):
    """Routine zum gesagten Text finden: erst wörtlich, dann über den Kern (ohne „starte“, „-Modus“, „an“)."""
    roh = str(prompt).strip()
    text = re.sub(r"^(?:(?:hey|hallo|ok)\s+)?(?:jarvis|computer)?[\s,]*", "", roh.casefold()).strip(" .!")
    for item in routinen:  # wörtlich gespeichertes Stichwort („WLAN aus“) gilt immer – nur nicht als Frage
        if item["phrase"].casefold().strip(" .!?") == text:
            return item
    if _KEIN_START.search(roh):
        return None  # Fragen („Feierabend?“) und „… aus/beenden“ starten keine Routine
    gesagt = kern(prompt)
    if len(gesagt) < 3:
        return None
    for item in routinen:
        if kern(item["phrase"]) == gesagt:
            return item
    return None


WARTEN = re.compile(r"^(?:warte|warten|pause)\s+(\d{1,3})\s*(sekunden?|sek|s|minuten?|min)?[.!\s]*$", re.I)


def wartezeit(schritt):
    """„Warte 10 Sekunden“ als eigener Schritt → Sekunden (höchstens 10 Minuten), sonst None."""
    treffer = WARTEN.match(str(schritt).strip())
    if not treffer:
        return None
    zahl = int(treffer.group(1))
    if (treffer.group(2) or "").lower().startswith("m"):
        zahl *= 60
    return max(1, min(zahl, 600))


# ---------------------------------------------------------------- Routine per Sprache anlegen
ANLEGEN = re.compile(
    r"^(?:(?:hey|hallo|ok)\s+)?(?:[a-zäöüß][\w.\-]{1,23}[,\s]+)?(?:bitte\s+)?"
    r"(?:lege?|erstelle?|mach|mache|speichere?|neue[rn]?)\s+(?:mir\s+)?(?:eine?n?\s+)?(?:neue[nr]?\s+)?"
    r"(?:routine|modus|kurzbefehl)\s+[„\"']?(?P<name>[^:„“\"']{2,60}?)[“\"']?\s*(?:an|mit|mit\s+folgenden\s+schritten)?\s*:\s*"
    r"(?P<schritte>.+)$", re.I | re.S)
_TRENNER = re.compile(r"\s*(?:;|\n|,\s*(?:und\s+)?(?:dann|danach)\s+|\s+und\s+dann\s+|\s+danach\s+|,)\s*", re.I)


def anlegen_erkennen(text):
    """„Lege Routine Feierabend an: Licht aus, Lautstärke auf 30 Prozent und dann öffne Spotify“ → (Name, Schritte)."""
    treffer = ANLEGEN.match(str(text).strip())
    if not treffer:
        return None
    name = re.sub(r"[\s\-]*(?:modus|routine)$", "", treffer.group("name").strip(), flags=re.I).strip()
    schritte = [s.strip(" .") for s in _TRENNER.split(treffer.group("schritte")) if s and s.strip(" .")]
    if not name or not schritte:
        return None
    return name[:60], schritte[:12]

