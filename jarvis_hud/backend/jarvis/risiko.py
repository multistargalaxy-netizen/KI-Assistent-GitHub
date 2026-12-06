"""Risikostufen und Sicherheitsprotokoll.

Jede Aktion, die etwas verändert, gehört zu einer Gruppe. Pro Gruppe gilt eine Stufe:
  sicher   – ohne Nachfrage ausführen
  hinweis  – ohne Nachfrage ausführen, aber kurz anzeigen
  fragen   – erst nach Freigabe (Knopf oder „Ja“)
  verboten – nie ausführen

Der Hauptschalter „Freigabe“ (unten in der Befehlsleiste) legt fest, wie die Stufen gelten:
  fragen       – Immer fragen (alles, was nicht verboten ist, braucht eine Freigabe)
  faehigkeiten – Nach Risikostufen (Einstellungen unter System › Sicherheit)
  alles        – Alles automatisch: „fragen“ wird zu „hinweis“ – außer beim Ein-/Ausschalten des PCs

Das Protokoll speichert nur Zeit, Gruppe, Aktion und Ergebnis – keine Inhalte (keine Mailtexte, keine Dateiinhalte).
"""

import json
import uuid
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # jarvis_hud
ORDNER = ROOT / ".runtime" / "sicherheit"
STUFEN_DATEI = ORDNER / "stufen.json"
PROTOKOLL_DATEI = ORDNER / "protokoll.json"
PROTOKOLL_MAX = 300
_LOCK = threading.Lock()

STUFEN = ("sicher", "hinweis", "fragen", "verboten")

# id, Name, Beschreibung, Standard-Stufe, fragt immer auch bei „Alles automatisch“
GRUPPEN = [
    ("pc_ein_aus", "PC ein/aus", "Neu starten, herunterfahren, abmelden, Ruhezustand (Sperren, Bildschirm aus und „Neustart abbrechen“ sind immer erlaubt)", "fragen", True),
    ("programme_beenden", "Programme beenden", "Laufende Programme schließen bzw. beenden", "fragen", False),
    ("dateien", "Dateien ändern", "Dateien löschen, verschieben, anlegen und den Papierkorb leeren", "fragen", False),
    ("code", "Code & Erweiterungen", "Python-Code, SSH-Befehle, eigene Fähigkeiten, MCP-Erweiterungen, serielle Geräte, geplante Aufgaben", "fragen", False),
    ("senden", "Senden & Veröffentlichen", "E-Mails, Slack, X, Facebook, GitHub-Issues, Datei-Übertragung per SFTP, eigene API-Befehle", "fragen", False),
    ("maus_tastatur", "Klicken & Tippen durch die KI", "Die KI bedient Maus und Tastatur, auch bei selbstständigen PC-Aufgaben", "fragen", False),
    ("browser", "Browser-Autopilot", "Die KI klickt und füllt Formulare auf Webseiten aus", "fragen", False),
    ("smart_home", "Smart Home (Home Assistant)", "Geräte über Home Assistant schalten, wenn die KI es vorschlägt", "fragen", False),
    ("programme_oeffnen", "Programme & Webseiten öffnen", "Programme, Ordner und Webseiten starten", "hinweis", False),
    ("fenster_ton", "Fenster, Lautstärke & Musik", "Fenster wechseln/minimieren, Lautstärke, Musik steuern", "sicher", False),
]
_INFO = {gruppe[0]: gruppe for gruppe in GRUPPEN}
# Mindestschutz: Diese Gruppen können nur „fragen“ oder „verboten“ sein.
NUR_FRAGEN_ODER_VERBOTEN = {"pc_ein_aus"}
_GUELTIG = None  # zuletzt gültig gelesene Einstellungen
_DEFEKT = False  # Stufen-Datei beschädigt und keine gültige Fassung bekannt → nichts ohne Nachfrage


def _lesen(datei, standard):
    try:
        return json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return standard


def _schreiben(datei, daten):
    ORDNER.mkdir(parents=True, exist_ok=True)
    temp = datei.with_suffix(".tmp")
    temp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(datei)


def eigene_stufen():
    """Gespeicherte Stufen. Ist die Datei beschädigt, gilt die letzte gültige Fassung – oder überall „fragen“."""
    global _GUELTIG, _DEFEKT
    try:
        daten = json.loads(STUFEN_DATEI.read_text(encoding="utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("kein Objekt")
    except FileNotFoundError:
        daten = {}
    except (OSError, ValueError):
        if _GUELTIG is not None:
            return dict(_GUELTIG)
        _DEFEKT = True
        return {g[0]: ("verboten" if g[3] == "verboten" else "fragen") for g in GRUPPEN}
    _DEFEKT = False
    _GUELTIG = {k: v for k, v in daten.items() if k in _INFO and v in STUFEN}
    return dict(_GUELTIG)


def stufe_setzen(gruppe, stufe):
    if gruppe not in _INFO or stufe not in STUFEN:
        raise ValueError("Unbekannte Gruppe oder Stufe.")
    if gruppe in NUR_FRAGEN_ODER_VERBOTEN and stufe not in ("fragen", "verboten"):
        raise ValueError(f"„{_INFO[gruppe][1]}“ fragt aus Sicherheitsgründen immer nach – möglich sind nur „Fragen“ oder „Verboten“.")
    with _LOCK:
        daten = eigene_stufen()
        if stufe == _INFO[gruppe][3]:
            daten.pop(gruppe, None)  # Standard muss nicht gespeichert werden
        else:
            daten[gruppe] = stufe
        _merken(daten)


def _merken(daten):
    """Speichern und die gültige Fassung sofort übernehmen (auch für den Fall einer später beschädigten Datei)."""
    global _GUELTIG, _DEFEKT
    _schreiben(STUFEN_DATEI, daten)
    _GUELTIG, _DEFEKT = dict(daten), False


def alle_zuruecksetzen():
    with _LOCK:
        _merken({})


def stufe(gruppe):
    """Eingestellte Stufe der Gruppe (ohne Hauptschalter)."""
    if gruppe not in _INFO:
        return "fragen"
    return eigene_stufen().get(gruppe, _INFO[gruppe][3])


def wirksam(gruppe, modus="faehigkeiten", fern=False):
    """Stufe, die jetzt wirklich gilt – mit Hauptschalter und für Fernzugriff (Telegram)."""
    eingestellt = stufe(gruppe)
    if _DEFEKT and eingestellt != "verboten":
        return "fragen"  # Einstellungen unlesbar: auch der Hauptschalter „alles“ darf dann nichts freigeben
    if gruppe in NUR_FRAGEN_ODER_VERBOTEN and eingestellt not in ("fragen", "verboten"):
        eingestellt = "fragen"
    if eingestellt == "verboten":
        return "verboten"
    if modus == "fragen":
        return "fragen"
    if fern:
        return "sicher" if eingestellt == "sicher" else "fragen"  # aus der Ferne lieber nachfragen
    if modus == "alles" and eingestellt == "fragen" and not _INFO.get(gruppe, (0, 0, 0, 0, True))[4]:
        return "hinweis"
    return eingestellt


def uebersicht(modus="faehigkeiten"):
    eigene = eigene_stufen()
    return [{"id": g[0], "name": g[1], "beschreibung": g[2], "standard": g[3], "stufe": eigene.get(g[0], g[3]),
             "wirksam": wirksam(g[0], modus), "immer_fragen": g[4],
             "erlaubt": ["fragen", "verboten"] if g[0] in NUR_FRAGEN_ODER_VERBOTEN else list(STUFEN)} for g in GRUPPEN]


# ---------------------------------------------------------------- Protokoll
ERGEBNISSE = {"ausgefuehrt": "ausgeführt", "hinweis": "erlaubt (Hinweis)", "erteilt": "freigegeben",
              "abgelehnt": "abgelehnt", "blockiert": "blockiert (verboten)"}


def protokollieren(gruppe, aktion, ergebnis, quelle="Solaris"):
    eintrag = {"id": uuid.uuid4().hex[:12], "zeit": time.time(), "gruppe": gruppe, "gruppe_name": _INFO.get(gruppe, (gruppe, gruppe))[1],
               "aktion": str(aktion)[:160], "ergebnis": ergebnis, "quelle": str(quelle)[:30]}
    try:
        with _LOCK:
            liste = _lesen(PROTOKOLL_DATEI, [])
            if not isinstance(liste, list):
                liste = []
            liste.insert(0, eintrag)
            _schreiben(PROTOKOLL_DATEI, liste[:PROTOKOLL_MAX])
    except OSError:
        return None  # Protokoll ist Zusatz – ein Schreibfehler darf die Aktion nicht verhindern
    return eintrag


def protokoll(anzahl=100):
    liste = _lesen(PROTOKOLL_DATEI, [])
    return liste[:anzahl] if isinstance(liste, list) else []


def protokoll_leeren():
    with _LOCK:
        _schreiben(PROTOKOLL_DATEI, [])


# ---------------------------------------------------------------- Zuordnung der Aktionen
SENDEN_PLUGINS = {"google", "x_twitter", "facebook", "sftp", "eigene_api", "video_analyse", "slack_message", "github"}
SMART_PLUGINS = {"smart_home", "tuya"}


def gruppe_plugin(name, braucht_freigabe=False):
    """Gruppe eines Plugins. Lesende Plugins ohne Freigabe (Wikipedia, Karten …) gehören zu keiner Gruppe."""
    if name in SENDEN_PLUGINS:
        return "senden"
    if name in SMART_PLUGINS:
        return "smart_home"
    return "code" if braucht_freigabe else None


def gruppe_werkzeug(args):
    """Gruppe für die eingebauten Werkzeuge der KI (jarvis/tools.py). None = nur lesend, keine Gruppe."""
    name = type(args).__name__
    operation = getattr(args, "operation", None)
    if name == "OpenApp":
        return "programme_oeffnen"
    if name == "Desktop":
        return "maus_tastatur" if operation in ("click", "type") else None
    if name == "Files":
        return "dateien" if operation in ("create", "mkdir", "move", "delete") else None
    if name == "PowerShell":
        if operation == "stop_process":
            return "programme_beenden"
        if operation == "restart":
            return "pc_ein_aus"
        if operation in ("volume_set", "mute", "unmute", "focus_window", "minimize_window"):
            return "fenster_ton"
        return None
    if name == "Media":
        if str(operation or "").lower() in ("status", "volume_get"):
            return None  # nur abfragen ändert nichts
        return "fenster_ton"
    return None


PC_GRUPPEN = {"neustart": "pc_ein_aus", "herunterfahren": "pc_ein_aus", "ruhezustand": "pc_ein_aus", "abmelden": "pc_ein_aus",
              "beenden": "programme_beenden", "papierkorb": "dateien", "fenster_schliessen": "programme_beenden", "oeffnen": "programme_oeffnen",
              "programm": "programme_oeffnen", "webseite": "programme_oeffnen", "laufwerk": "programme_oeffnen",
              "lautstaerke": "fenster_ton", "medien": "fenster_ton", "fenster": "fenster_ton", "desktop": "fenster_ton"}
