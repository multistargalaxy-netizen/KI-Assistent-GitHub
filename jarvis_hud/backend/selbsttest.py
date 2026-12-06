"""Selbsttest von Solaris – läuft ohne Fenster, ohne Mikrofon und ohne Sprachmodell.

Start (im Ordner jarvis_hud):   Python\\python.exe -B backend\\selbsttest.py
Prüft: Python-Dateien übersetzbar, Sprachbefehle-Erkennung, Not-Halt, Routinen, Risikostufen.
Fasst nichts Echtes an: keine PC-Befehle, eigene Daten bleiben unberührt (Tests nutzen einen Temp-Ordner).
Ergebnis: Bildschirm und .runtime/selbsttest.txt. Rückgabewert 0 = alles bestanden.
"""

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))
sys.dont_write_bytecode = True

ERGEBNISSE = []  # (bereich, name, ok, info)


def pruefe(bereich, name, ok, info=""):
    ERGEBNISSE.append((bereich, name, bool(ok), str(info)))


def bereich(name):
    def deko(funktion):
        def lauf():
            try:
                funktion()
            except Exception:  # ein kaputter Bereich soll die anderen nicht verhindern
                pruefe(name, "Bereich lief ohne Absturz", False, traceback.format_exc(limit=3))
        lauf.titel = name
        return lauf
    return deko


@bereich("Python-Dateien")
def test_python():
    fehler = []
    dateien = [p for p in BACKEND.rglob("*.py") if "__pycache__" not in p.parts and "_papierkorb" not in p.parts]
    for datei in dateien:
        try:
            compile(datei.read_text(encoding="utf-8"), str(datei), "exec")
        except (SyntaxError, UnicodeDecodeError) as error:
            fehler.append(f"{datei.relative_to(ROOT)}: {error}")
    pruefe("Python-Dateien", f"{len(dateien)} Dateien übersetzbar", not fehler, "; ".join(fehler[:5]))


@bereich("Sprachbefehle")
def test_sprachbefehle():
    from jarvis import pc_befehle as PC

    faelle = {
        "Öffne den Explorer": "oeffnen", "PC neu starten": "neustart", "Computer, neu starten": "neustart",
        "Fahr den PC herunter": "herunterfahren", "Neustart abbrechen": "abbrechen", "Lauter": "lautstaerke",
        "Lautstärke auf 30": "lautstaerke", "Musik pausieren": "medien", "Nächstes Lied": "medien",
        "Zeig den Desktop": "desktop", "Mach einen Screenshot": "screenshot", "Wie viel Speicher ist frei?": "speicher",
        "Öffne YouTube": "webseite", "Google nach Wetter Berlin": "webseite", "Was kann ich sagen?": "hilfe",
        "Starte Photoshop": "programm", "Leere den Papierkorb": "papierkorb", "Sperre den PC": "sperren",
    }
    for satz, erwartet in faelle.items():
        treffer = PC.erkennen(satz)
        pruefe("Sprachbefehle", f"„{satz}“ → {erwartet}", treffer is not None and treffer[0] == erwartet, treffer)
    for satz in ("Wie wird das Wetter morgen?", "Erzähl mir einen Witz", "mach weiter", "starte einen Timer"):
        treffer = PC.erkennen(satz)
        pruefe("Sprachbefehle", f"„{satz}“ ist KEIN PC-Befehl", treffer is None, treffer)


@bereich("Not-Halt")
def test_nothalt():
    from jarvis import routinen as R

    alt = R.NOTHALT_DATEI
    R.NOTHALT_DATEI = Path(tempfile.mkdtemp()) / "nothalt.json"
    try:
        for satz in ("Not-Halt", "Alles stopp!", "Notaus", "Stopp alles bitte", "Halt alles an", "Talos, alles stopp jetzt"):
            pruefe("Not-Halt", f"„{satz}“ löst aus", R.NOTHALT.match(satz))
        for satz in ("Stopp", "Halt", "Hör auf", "Wie halte ich alles an?", "Wie Not-Halt aufheben?"):
            pruefe("Not-Halt", f"„{satz}“ löst NICHT aus", not R.NOTHALT.match(satz))
        for satz in ("Not-Halt aufheben", "Hebe den Nothalt auf", "Alles wieder freigeben", "Talos, Not-Halt aufheben"):
            pruefe("Not-Halt", f"„{satz}“ hebt auf", R.AUFHEBEN.match(satz))
        pruefe("Not-Halt", "„Wie Not-Halt aufheben?“ ist KEIN Befehl", not R.AUFHEBEN.match("Wie Not-Halt aufheben?"))
        pruefe("Not-Halt", "anfangs aus", not R.nothalt_aktiv())
        R.nothalt_setzen(True)
        pruefe("Not-Halt", "setzen und gespeichert", R.nothalt_aktiv())
        R.nothalt_setzen(False)
        pruefe("Not-Halt", "aufheben", not R.nothalt_aktiv())
        R.NOTHALT_DATEI.write_text("kaputt{", encoding="utf-8")
        R._AKTIV = None
        pruefe("Not-Halt", "beschädigte Datei → sicherheitshalber angehalten", R.nothalt_aktiv())
    finally:
        R.NOTHALT_DATEI = alt
        R._AKTIV = None


@bereich("Routinen")
def test_routinen():
    from jarvis import routinen as R

    liste = [{"phrase": "Feierabend", "steps": ["a"]}, {"phrase": "Gaming Modus", "steps": ["b"]}]
    faelle = {"Feierabend": "Feierabend", "Starte den Feierabend-Modus": "Feierabend", "Feierabendmodus an": "Feierabend",
              "Mach den Gaming Modus an": "Gaming Modus", "Gaming-Modus starten": "Gaming Modus", "Wie ist das Wetter?": None,
              "Feierabend?": None, "Schalte den Gaming-Modus aus": None}
    for satz, erwartet in faelle.items():
        treffer = R.finden(satz, liste)
        pruefe("Routinen", f"„{satz}“ → {erwartet}", (treffer or {}).get("phrase") == erwartet, treffer)
    neu = R.anlegen_erkennen("Lege Routine Kino an: Lautstärke auf 60 Prozent, öffne Netflix und dann zeig den Desktop")
    pruefe("Routinen", "per Sprache anlegen", neu == ("Kino", ["Lautstärke auf 60 Prozent", "öffne Netflix", "zeig den Desktop"]), neu)
    pruefe("Routinen", "Frage ist kein Anlegen", R.anlegen_erkennen("Wie lege ich eine Routine an?") is None)
    pruefe("Routinen", "Wartezeit 10 Sekunden", R.wartezeit("Warte 10 Sekunden") == 10)
    pruefe("Routinen", "Wartezeit 2 Minuten", R.wartezeit("warte 2 min") == 120)
    pruefe("Routinen", "normaler Schritt ist keine Pause", R.wartezeit("Öffne Steam") is None)


@bereich("Routinen speichern")
def test_routinen_speichern():
    import werkzeuge.speicher as speicher
    from studio.media import Shortcuts

    temp = Path(tempfile.mkdtemp())
    alt = speicher.DATA
    speicher.DATA = temp / "werkzeuge"
    try:
        kurz = Shortcuts(temp / "kurzbefehle.json")
        kurz.save("Feierabend", ["Pausiere die Musik", "Lautstärke auf 30 Prozent"])
        eintrag = kurz.load()[0]
        pruefe("Routinen speichern", "speichern", eintrag["phrase"] == "Feierabend" and len(eintrag["steps"]) == 2)
        kurz.save("Feierabend", ["Nur ein Schritt"], eintrag["id"])
        pruefe("Routinen speichern", "bearbeiten behält die Routine", len(kurz.load()) == 1 and kurz.load()[0]["steps"] == ["Nur ein Schritt"])
        try:
            kurz.save("Feierabend-Modus", ["x"])
            doppelt = False
        except ValueError:
            doppelt = True
        pruefe("Routinen speichern", "„Feierabend-Modus“ neben „Feierabend“ wird abgelehnt", doppelt)
        kurz.delete(eintrag["id"])
        korb = speicher.papierkorb()
        pruefe("Routinen speichern", "löschen legt in den Papierkorb", not kurz.load() and korb and korb[0]["art"] == "routine")
        kurz.restore(korb[0]["daten"])
        pruefe("Routinen speichern", "wiederherstellen", kurz.load() and kurz.load()[0]["phrase"] == "Feierabend")
    finally:
        speicher.DATA = alt


@bereich("Risikostufen")
def test_risiko():
    from jarvis import risiko as R

    temp = Path(tempfile.mkdtemp())
    alt = (R.ORDNER, R.STUFEN_DATEI, R.PROTOKOLL_DATEI)
    R.ORDNER, R.STUFEN_DATEI, R.PROTOKOLL_DATEI = temp, temp / "stufen.json", temp / "protokoll.json"
    try:
        pruefe("Risikostufen", "PC ein/aus fragt", R.wirksam("pc_ein_aus") == "fragen")
        pruefe("Risikostufen", "Lautstärke ist sicher", R.wirksam("fenster_ton") == "sicher")
        pruefe("Risikostufen", "„Immer fragen“ fragt auch bei Lautstärke", R.wirksam("fenster_ton", "fragen") == "fragen")
        pruefe("Risikostufen", "„Alles automatisch“: Dateien nur Hinweis", R.wirksam("dateien", "alles") == "hinweis")
        pruefe("Risikostufen", "„Alles automatisch“: PC ein/aus fragt weiter", R.wirksam("pc_ein_aus", "alles") == "fragen")
        pruefe("Risikostufen", "Telegram fragt bei „Hinweis“", R.wirksam("programme_oeffnen", fern=True) == "fragen")
        R.stufe_setzen("dateien", "verboten")
        pruefe("Risikostufen", "verboten bleibt verboten (auch „Alles automatisch“)", R.wirksam("dateien", "alles") == "verboten")
        R.alle_zuruecksetzen()
        pruefe("Risikostufen", "auf Standard zurück", R.wirksam("dateien") == "fragen")
        try:
            R.stufe_setzen("pc_ein_aus", "sicher")
            erlaubt = True
        except ValueError:
            erlaubt = False
        pruefe("Risikostufen", "PC ein/aus kann nicht auf „Sicher“ gestellt werden", not erlaubt)
        R.STUFEN_DATEI.write_text("kaputt{", encoding="utf-8")
        R._GUELTIG = None
        pruefe("Risikostufen", "beschädigte Einstellungen → sicherheitshalber fragen", R.wirksam("fenster_ton") == "fragen")
        R.alle_zuruecksetzen()

        class Media: operation = "pause"
        class Files: operation = "read"
        pruefe("Risikostufen", "KI-Musiksteuerung gehört zu Fenster/Ton", R.gruppe_werkzeug(Media()) == "fenster_ton")
        pruefe("Risikostufen", "Datei lesen hat keine Gruppe", R.gruppe_werkzeug(Files()) is None)
        pruefe("Risikostufen", "Wikipedia-Plugin hat keine Gruppe", R.gruppe_plugin("wikipedia") is None)
        R.protokollieren("dateien", "Testeintrag", "abgelehnt")
        pruefe("Risikostufen", "Protokoll schreibt", R.protokoll()[0]["aktion"] == "Testeintrag")
        R.protokoll_leeren()
        pruefe("Risikostufen", "Protokoll leeren", R.protokoll() == [])
    finally:
        R.ORDNER, R.STUFEN_DATEI, R.PROTOKOLL_DATEI = alt
        R._GUELTIG = None


@bereich("Diktieren")
def test_diktat():
    from voice import diktat as D
    import studio  # noqa: F401 – Paket zuerst laden (sonst Kreis-Import core ↔ extras)
    import studio.core  # noqa: F401 – zuerst laden wie in der App (sonst Kreis-Import core ↔ extras)
    from studio.extras import DIKTAT_TASTEN, clean_settings

    n = D.nachbearbeiten
    pruefe("Diktieren", "Text bekommt Leerzeichen am Ende", n("Hallo Welt.") == "Hallo Welt. ")
    pruefe("Diktieren", "„neue Zeile“ wird umgesetzt", n("Liebe Grüße, neue Zeile. Max") == "Liebe Grüße\nMax ")
    pruefe("Diktieren", "„neuer Absatz“ behält den Punkt davor", n("Ende. Neuer Absatz. Weiter.") == "Ende.\n\nWeiter. ")
    pruefe("Diktieren", "Zwei Befehle hintereinander", n("Neue Zeile, neuer Absatz.") == "\n\n\n")
    pruefe("Diktieren", "„neue Zeile“ mitten im Satz bleibt Text", n("Eine neue Zeile ist leer.") == "Eine neue Zeile ist leer. ")
    pruefe("Diktieren", "Fragezeichen nach dem Befehl fällt weg", n("Neue Zeile?") == "\n")
    pruefe("Diktieren", "Alle Tasten sind einstellbar", set(D.TASTEN) == set(DIKTAT_TASTEN))
    pruefe("Diktieren", "Standard ist rechte Strg-Taste", clean_settings({})["diktat_taste"] == "rstrg")
    pruefe("Diktieren", "Unbekannte Taste wird verworfen", clean_settings({"diktat_taste": "x"})["diktat_taste"] == "rstrg")
    pruefe("Diktieren", "„Aus“ hat keine Taste", D.TASTEN["aus"][1] == ())
    if os.name == "nt":
        import ctypes
        pruefe("Diktieren", "Windows-Eingabestruktur hat die richtige Größe",
               ctypes.sizeof(D._INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28))
        eingaben = D._eingaben("a\nb")
        folge = [(e.u.ki.wVk, e.u.ki.wScan, e.u.ki.dwFlags) for e in eingaben]
        pruefe("Diktieren", "Zeilenumbruch wird Umschalt+Enter", folge == [
            (0, ord("a"), 4), (0, ord("a"), 6), (0x10, 0, 0), (0x0D, 0, 0), (0x0D, 0, 2), (0x10, 0, 2),
            (0, ord("b"), 4), (0, ord("b"), 6)], str(folge))
        pruefe("Diktieren", "Ein Block endet nie mitten in einem Zeichen", all(len(g) in (2, 4) for g in D._gruppen("x\ny😀")))
        pruefe("Diktieren", "Tastenabfrage funktioniert", isinstance(D.andere_taste(D.TASTEN["rstrg"][1]), bool))


@bereich("Studio-Abläufe")
def test_ablaeufe():
    import asyncio
    from datetime import datetime
    import werkzeuge.speicher as speicher
    from werkzeuge import ablaeufe as A
    from jarvis import routinen as R

    temp = Path(tempfile.mkdtemp())
    alt, alt_nothalt = speicher.DATA, R._AKTIV
    speicher.DATA = temp / "werkzeuge"
    R._AKTIV = False
    B = "Studio-Abläufe"
    try:
        for name in A.VORLAGEN:
            A.aus_vorlage(name)
        pruefe(B, "alle Vorlagen lassen sich anlegen", len(A.alle()) == len(A.VORLAGEN))
        try:
            A.speichern({"name": "x", "knoten": [{"id": "a", "typ": "auftrag"}]})
            ohne_start = False
        except ValueError:
            ohne_start = True
        pruefe(B, "ohne Start-Baustein wird abgelehnt", ohne_start)
        sauber = A.normalisieren({"name": "T", "knoten": [{"id": "s", "typ": "start"}, {"id": "b", "typ": "bedingung"},
                                                          {"id": "e", "typ": "ende"}],
                                  "kanten": [{"von": "s", "nach": "b"}, {"von": "b", "nach": "e", "ausgang": "ja"},
                                             {"von": "b", "nach": "e", "ausgang": "ja"}, {"von": "b", "nach": "s", "ausgang": "nein"},
                                             {"von": "e", "nach": "b"}, {"von": "x", "nach": "e"}]})
        pruefe(B, "ungültige und doppelte Verbindungen werden verworfen", len(sauber["kanten"]) == 2, sauber["kanten"])
        pruefe(B, "Platzhalter {vorher}", A.einsetzen("Fasse {vorher} zusammen", "ABC") == "Fasse ABC zusammen")
        pruefe(B, "Bedingung enthält", A.pruefen({"pruefung": "enthaelt", "wert": "Preis"}, "der preis ist 5") is True)
        pruefe(B, "Bedingung enthält nicht", A.pruefen({"pruefung": "enthaelt_nicht", "wert": "x"}, "abc") is True)
        pruefe(B, "Bedingung leer", A.pruefen({"pruefung": "leer"}, "  ") is True)
        # Zeitplan
        zeit = {"aktiv": True, "knoten": [{"typ": "start", "ausloeser": "zeit", "uhrzeit": "07:00", "tage": [0]}]}
        montag = datetime(2026, 12, 7, 7, 5)
        e1, z1 = A.faellig(zeit, None, montag)
        e2, _ = A.faellig(zeit, z1, datetime(2026, 12, 7, 7, 6))
        e3, _ = A.faellig(zeit, None, datetime(2026, 12, 7, 9, 0))
        e4, _ = A.faellig(zeit, None, datetime(2026, 12, 8, 7, 5))
        pruefe(B, "Zeitplan: pünktlich los, nicht doppelt, spät verpasst, falscher Tag nichts",
               (e1, e2, e3, e4) == ("los", None, "verpasst", None), (e1, e2, e3, e4))
        takt = {"aktiv": True, "knoten": [{"typ": "start", "ausloeser": "intervall", "minuten": 30}]}
        e1, z1 = A.faellig(takt, None, montag)
        e2, _ = A.faellig(takt, z1, datetime(2026, 12, 7, 7, 20))
        e3, _ = A.faellig(takt, z1, datetime(2026, 12, 7, 7, 40))
        pruefe(B, "Intervall: zählt ab Einschalten, startet nach Ablauf", (e1, e2, e3) == (None, None, "los"), (e1, e2, e3))
        pruefe(B, "ausgeschalteter Ablauf startet nie", A.faellig({**zeit, "aktiv": False}, None, montag)[0] is None)
        # Sprache
        feierabend = next(a for a in A.alle() if a["name"] == "Feierabend")
        A.speichern({**feierabend, "aktiv": True})
        pruefe(B, "Sprachwort startet den Ablauf", (A.per_sprache("Feierabend") or {}).get("name") == "Feierabend")
        pruefe(B, "„Starte Ablauf Agenten-Team“", (A.per_sprache("Starte Ablauf Agenten-Team") or {}).get("name") == "Agenten-Team")
        pruefe(B, "Frage startet keinen Ablauf", A.per_sprache("Feierabend?") is None)

        # Ausführen mit einer Schein-Sitzung (fasst nichts Echtes an)
        class Schein:
            remote, desktop, voice, verweigert, in_shortcut = False, False, None, 0, False
            def __init__(self, antworten, freigabe=True):
                self.antworten, self.freigabe, self.gesendet, self.auftraege = list(antworten), freigabe, [], []
            async def chat(self, text, language=None):
                self.auftraege.append(text)
                return self.antworten.pop(0) if self.antworten else "ok"
            async def send(self, art, **daten):
                self.gesendet.append((art, daten))
            async def approve(self, *a, **k):
                return self.freigabe
            async def freigeben(self, *a, **k):
                return self.freigabe

        def ablauf(knoten, kanten):
            return A.normalisieren({"name": "Test", "knoten": knoten, "kanten": kanten})

        kette = ablauf([{"id": "s", "typ": "start"}, {"id": "a", "typ": "auftrag", "text": "Eins"},
                        {"id": "b", "typ": "auftrag", "text": "Zwei: {vorher}"},
                        {"id": "c", "typ": "bedingung", "pruefung": "enthaelt", "wert": "gut"},
                        {"id": "j", "typ": "auftrag", "text": "Ja-Weg"}, {"id": "n", "typ": "auftrag", "text": "Nein-Weg"}],
                       [{"von": "s", "nach": "a"}, {"von": "a", "nach": "b"}, {"von": "b", "nach": "c"},
                        {"von": "c", "nach": "j", "ausgang": "ja"}, {"von": "c", "nach": "n", "ausgang": "nein"}])
        s = Schein(["erstes", "alles gut", "fertig"])
        text = asyncio.run(A.ausfuehren(s, kette))
        pruefe(B, "Kette mit {vorher} und Bedingung läuft richtig",
               s.auftraege == ["Eins", "Zwei: erstes", "Ja-Weg"] and A.LAUF.phase == "fertig", (s.auftraege, text))
        pruefe(B, "Schritte starten keine Routinen (in_shortcut zurückgesetzt)", s.in_shortcut is False)
        s = Schein(["erstes", "schlecht"])
        asyncio.run(A.ausfuehren(s, kette))
        pruefe(B, "Nein-Weg der Bedingung", s.auftraege[-1] == "Nein-Weg", s.auftraege)

        frage = ablauf([{"id": "s", "typ": "start"}, {"id": "f", "typ": "frage", "text": "Weiter?"},
                        {"id": "a", "typ": "auftrag", "text": "Nach Ja"}],
                       [{"von": "s", "nach": "f"}, {"von": "f", "nach": "a", "ausgang": "ja"}])
        s = Schein([], freigabe=False)
        asyncio.run(A.ausfuehren(s, frage))
        pruefe(B, "Rückfrage mit Nein führt den Auftrag nicht aus", s.auftraege == [] and A.LAUF.phase == "fertig")

        class Verweigert(Schein):
            async def chat(self, text, language=None):
                self.verweigert += 1
                return "nicht erlaubt"
        s = Verweigert([])
        zwei = ablauf([{"id": "s", "typ": "start"}, {"id": "a", "typ": "auftrag", "text": "Lösche alles"},
                       {"id": "b", "typ": "auftrag", "text": "Danach"}], [{"von": "s", "nach": "a"}, {"von": "a", "nach": "b"}])
        asyncio.run(A.ausfuehren(s, zwei))
        pruefe(B, "abgelehnter Schritt hält den Ablauf an", A.LAUF.phase == "fehler" and A.LAUF.status.get("b") is None)

        aus = ablauf([{"id": "s", "typ": "start"}, {"id": "a", "typ": "auftrag", "text": "X", "aus": True},
                      {"id": "b", "typ": "auftrag", "text": "Y"}], [{"von": "s", "nach": "a"}, {"von": "a", "nach": "b"}])
        s = Schein([])
        asyncio.run(A.ausfuehren(s, aus))
        pruefe(B, "ausgeschalteter Baustein wird übersprungen", s.auftraege == ["Y"], s.auftraege)

        schleife = ablauf([{"id": "s", "typ": "start"}, {"id": "a", "typ": "auftrag", "text": "A"},
                           {"id": "b", "typ": "auftrag", "text": "B"}],
                          [{"von": "s", "nach": "a"}, {"von": "a", "nach": "b"}, {"von": "b", "nach": "a"}])
        s = Schein([])
        asyncio.run(A.ausfuehren(s, schleife))
        pruefe(B, "Endlosschleife wird angehalten", A.LAUF.phase == "fehler" and len(s.auftraege) < A.MAX_SCHRITTE + 1)

        class NotHalt(Schein):
            async def chat(self, text, language=None):
                R._AKTIV = True
                return "ok"
        s = NotHalt([])
        asyncio.run(A.ausfuehren(s, zwei))
        pruefe(B, "Not-Halt mitten im Ablauf hält an", A.LAUF.phase == "angehalten" and len(s.gesendet) > 0)
        text = asyncio.run(A.ausfuehren(Schein([]), zwei))
        pruefe(B, "bei aktivem Not-Halt startet kein Ablauf", "Not-Halt" in text)
        R._AKTIV = False

        async def abbrechen():
            class Langsam(Schein):
                async def chat(self, text, language=None):
                    await asyncio.sleep(30)
            s = Langsam([])
            aufgabe = A.starten(s, zwei)
            await asyncio.sleep(0.05)
            gestoppt = await A.stoppen()
            return gestoppt, aufgabe.cancelled(), A.LAUF.phase
        pruefe(B, "Stopp bricht einen laufenden Ablauf ab", asyncio.run(abbrechen()) == (True, True, "abgebrochen"))
        pruefe(B, "Protokoll wird geführt", len(A.protokoll()) >= 5)

        export = A.exportieren(feierabend["id"])
        neu = A.importieren(export)
        pruefe(B, "Export/Import (ohne Kennung, importiert ausgeschaltet)", "id" not in export and neu["aktiv"] is False
               and neu["name"] != "Feierabend")
        kopie = A.kopieren(feierabend["id"])
        A.loeschen(kopie["id"])
        korb = speicher.papierkorb()
        pruefe(B, "Löschen legt in den Papierkorb", korb and korb[0]["art"] == "ablauf")
        wieder = A.zurueck(korb[0]["daten"])
        pruefe(B, "Wiederherstellen", A.finden(wieder["id"]) is not None)
    finally:
        speicher.DATA = alt
        R._AKTIV = alt_nothalt


@bereich("Welt & Navi")
def test_welt():
    import asyncio
    from werkzeuge import welt as W

    B = "Welt & Navi"
    pruefe(B, "„Route von Berlin nach Hamburg“", W.routen_befehl("Route von Berlin nach Hamburg") == ("Berlin", "Hamburg", "auto"))
    pruefe(B, "„Zeig mir den Weg von Köln nach Bonn mit dem Fahrrad“",
           W.routen_befehl("Zeig mir den Weg von Köln nach Bonn mit dem Fahrrad") == ("Köln", "Bonn", "rad"))
    pruefe(B, "„Wie weit ist es von München nach Augsburg?“", W.routen_befehl("Wie weit ist es von München nach Augsburg?") == ("München", "Augsburg", "auto"))
    pruefe(B, "normale Frage ist kein Navi-Befehl", W.routen_befehl("Was ist eine Route?") is None)
    pruefe(B, "Strecke 12,3 km / 450 m", (W.strecke_text(12345), W.strecke_text(449)) == ("12,3 km", "450 m"))
    pruefe(B, "Dauer 1 Std. 25 Min.", W.dauer_text(5100) == "1 Std. 25 Min.")
    pruefe(B, "Kreisverkehr-Anweisung", W.anweisung({"maneuver": {"type": "roundabout", "exit": 2}, "name": "B1"})
           == "Im Kreisverkehr die 2. Ausfahrt nehmen auf B1")
    pruefe(B, "Abbiegen-Anweisung", W.anweisung({"maneuver": {"type": "turn", "modifier": "left"}, "name": "Hauptstraße"})
           == "Links abbiegen auf Hauptstraße")
    pruefe(B, "Koordinaten als Eingabe", (W.als_koordinaten("52.52, 13.40") or {}).get("lat") == 52.52)
    try:
        W.kachel_pfad("x", 3, 9, 0)
        kachel_ok = False
    except ValueError:
        kachel_ok = True
    pruefe(B, "ungültige Kachel wird abgelehnt", kachel_ok)

    alt = W.holen
    async def schein(url, art="json", zeit=15):
        if "nominatim" in url:
            return [{"display_name": "Berlin, Deutschland", "lat": "52.52", "lon": "13.40"}] if "Berlin" in url else \
                   [{"display_name": "Hamburg, Deutschland", "lat": "53.55", "lon": "9.99"}]
        if "routing" in url:
            return {"code": "Ok", "routes": [{"distance": 289000, "duration": 10500, "geometry": {"coordinates": [[13.4, 52.52], [9.99, 53.55]]},
                    "legs": [{"steps": [{"maneuver": {"type": "depart", "location": [13.4, 52.52]}, "name": "A24", "distance": 288000},
                                        {"maneuver": {"type": "arrive", "location": [9.99, 53.55]}, "name": "", "distance": 0}]}]}]}
        if "usgs" in url:
            return {"features": [{"geometry": {"coordinates": [10, 20, 5]}, "properties": {"mag": 5.4, "place": "Testort", "time": 0}}]}
        if "tagesschau" in url:
            return "<rss><channel><item><title>Meldung &amp; mehr</title><link>https://www.tagesschau.de/a</link>" \
                   "<pubDate>Sun, 06 Dec 2026 10:00:00 +0100</pubDate></item></channel></rss>"
        raise AssertionError(url)
    W.holen, W._NOMINATIM_LETZTE = schein, 0.0
    W._SPEICHER.clear()
    try:
        r = asyncio.run(W.route("Berlin", "Hamburg"))
        pruefe(B, "Route berechnen (Schein-Dienst)", r["strecke"] == "289 km" and r["dauer"] == "2 Std. 55 Min." and len(r["linie"]) == 2
               and r["schritte"][0]["text"] == "Losfahren auf A24", r.get("strecke"))
        pruefe(B, "Satz für Talos", W.routen_satz(r).startswith("Von Berlin nach Hamburg sind es 289 km"))
        e = asyncio.run(W.erdbeben())
        pruefe(B, "Erdbeben lesen", e["punkte"][0]["staerke"] == 5.4 and "davon 1 ab Stärke 5" in e["satz"])
        n = asyncio.run(W.nachrichten(""))
        pruefe(B, "Nachrichten lesen", n["eintraege"][0]["titel"] == "Meldung & mehr" and n["eintraege"][0]["zeit"])
        # Reisekosten
        pruefe(B, "„Was kostet die Fahrt nach Hamburg?“", W.kosten_befehl("Was kostet die Fahrt nach Hamburg?") == (None, "Hamburg", None))
        pruefe(B, "„Was kostet eine Reise von Köln nach Berlin mit dem Zug“",
               W.kosten_befehl("Was kostet eine Reise von Köln nach Berlin mit dem Zug") == ("Köln", "Berlin", "zug"))
        e = W.einstellungen_pruefen({"kraftstoff": "diesel", "verbrauch": "6,0", "personen": 2, "rueckfahrt": True, "naechte": 2, "preis_nacht": 80})
        k = W.reisekosten(100000, e, {"diesel": 2.0})
        pruefe(B, "Spritkosten 200 km × 6 l × 2 € = 24 €", k["auto"]["kosten"] == 24.0 and k["auto"]["menge"] == 12.0, k.get("auto"))
        pruefe(B, "Gesamt mit 2 Nächten und pro Person", k["auto"]["gesamt"] == 184.0 and k["auto"]["pro_person"] == 92.0)
        pruefe(B, "Zug geschätzt pro Person × hin/zurück", k["zug"]["kosten"] == 80.0, k["zug"])
        pruefe(B, "Zugpreis der Bahn wird genutzt", W.reisekosten(100000, e, {}, 29.9)["zug"]["kosten"] == 119.6)
        pruefe(B, "ohne Spritpreis kein Phantasiewert", "auto" not in W.reisekosten(100000, e, {}))
        pruefe(B, "Strom rechnet mit eigenem kWh-Preis", W.reisekosten(100000, W.einstellungen_pruefen(
            {"kraftstoff": "strom", "verbrauch": 18, "strompreis": 0.5, "rueckfahrt": False}), {})["auto"]["kosten"] == 9.0)
        pruefe(B, "unsinnige Eingaben werden begrenzt", W.einstellungen_pruefen({"verbrauch": "abc", "personen": 99})["personen"] == 9)
        pruefe(B, "Euro-Format", W.euro(1234.5) == "1.234,50 €")
    finally:
        W.holen = alt
        W._SPEICHER.clear()


def main():
    start = time.time()
    for test in (test_python, test_sprachbefehle, test_nothalt, test_routinen, test_routinen_speichern, test_risiko, test_diktat, test_ablaeufe, test_welt):
        test()
    zeilen, fehler = [], 0
    aktuell = None
    for bereich_name, name, ok, info in ERGEBNISSE:
        if bereich_name != aktuell:
            zeilen.append(f"\n== {bereich_name}")
            aktuell = bereich_name
        zeilen.append(f"  {'OK    ' if ok else 'FEHLER'} {name}" + ("" if ok or not info else f"   [{info}]"))
        fehler += not ok
    gesamt = len(ERGEBNISSE)
    zeilen.append(f"\nErgebnis: {gesamt - fehler} von {gesamt} bestanden, {fehler} Fehler ({time.time() - start:.1f} s)")
    text = "Solaris-Selbsttest " + time.strftime("%d.%m.%Y %H:%M") + "\n" + "\n".join(zeilen) + "\n"
    print(text)
    with __import__("contextlib").suppress(OSError):
        (ROOT / ".runtime").mkdir(exist_ok=True)
        (ROOT / ".runtime" / "selbsttest.txt").write_text(text, encoding="utf-8")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
