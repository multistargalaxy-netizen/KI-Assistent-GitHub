"""Neue Solaris-Bereiche nach dem Vorbild von PyGPT – alles läuft in Solaris selbst.

A Werkzeuge (Dateien, Editor, Terminal, Browser, Canvas, Player, Transkription, Kalender)
B Agenten-Baukasten · C Erweiterungen (API-Befehle, SFTP, Sandkasten, Bedeutungs-Suche)
D Online-Dienste · E Programm (Profile, Ordner, Sicherung, Oberflächensprache)
"""

import asyncio
from contextlib import suppress
import base64
import logging
import re
import secrets
import sys
import time
from pathlib import Path

from . import ablaeufe, agenten, apis, bedeutung, welt, browser, dateien, dienste, editor, kalender, programm, smarthome, terminal
from .speicher import aus_papierkorb, einstellung_setzen, einstellungen, papierkorb, papierkorb_leeren

LOGGER = logging.getLogger(__name__)
_FREIGEGEBEN = {}  # Zugangsschlüssel -> Datei (für Bilder, Audio und Video im Player)
_TERMINAL = {}     # Sitzung -> aktueller Ordner


_CANVAS = {}       # Zugangsschlüssel -> HTML des Canvas
CANVAS_POLICY = ("default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' https:; style-src 'unsafe-inline' https:; "
                 "img-src data: blob: https:; font-src https: data:; media-src data: blob: https:; connect-src https:; "
                 "base-uri 'none'; form-action 'none'; frame-ancestors 'self'; sandbox allow-scripts allow-modals allow-forms")


def canvas_fuer(schluessel):
    return _CANVAS.get(str(schluessel))


def datei_fuer(schluessel):
    eintrag = _FREIGEGEBEN.get(str(schluessel))
    return eintrag[0] if eintrag and eintrag[1] > time.time() else None


def freigeben(pfad):
    pfad = dateien.pruefen(pfad)
    if not pfad.is_file():
        raise ValueError("Diese Datei gibt es nicht.")
    schluessel = secrets.token_urlsafe(18)
    _FREIGEGEBEN[schluessel] = (str(pfad), time.time() + 6 * 3600)
    return f"/wz/datei/{schluessel}/{re.sub(r'[^A-Za-z0-9._-]', '_', pfad.name)}"


def _modell(session):
    from studio.core import STUDIO

    return STUDIO.chat_model or getattr(sys.modules.get(type(session).__module__), "MODEL", None)


async def ki(session, system, nutzer, temperatur=0.2):
    ergebnis = await session.brain.complete(
        session.brain_mode, model=_modell(session), external_text=None, report=session.brain_report,
        temperature=temperatur, messages=[{"role": "system", "content": system}, {"role": "user", "content": nutzer}])
    return (ergebnis.choices[0].message.content or "").strip()


def _ohne_zaun(text):
    treffer = re.search(r"```(?:html|HTML)?\s*\n(.*?)```", text, re.S)
    return (treffer.group(1) if treffer else text).strip()


async def senden(session, bereich, **daten):
    await session.send("wz", bereich=bereich, **daten)


HOECHSTDAUER = 600  # Sekunden – danach wird ein Werkzeug-Auftrag sicher abgebrochen
_LAUFEND = set()


def im_hintergrund(session, message):
    """Jeden Auftrag als eigene Aufgabe starten – Solaris bleibt dabei bedienbar."""
    if len(_LAUFEND) > 40:  # Schutz gegen versehentliches Dauerklicken
        return
    aufgabe = asyncio.create_task(handle(session, message))
    _LAUFEND.add(aufgabe)
    aufgabe.add_done_callback(_LAUFEND.discard)


async def _wiederherstellen(session, eintrag, daten):
    """Einen Papierkorb-Eintrag zurückholen (eigene Funktion, damit bei Fehlern nichts verloren geht)."""
    from studio.core import STUDIO
    from studio.extras import KNOWLEDGE

    if eintrag["art"] == "agent":
        agenten.zurueck(daten)
    elif eintrag["art"] == "ablauf":
        ablaeufe.zurueck(daten)
        with suppress(Exception):
            await _ablaeufe_senden(session)
    elif eintrag["art"] == "api":
        apis.zurueck(daten)
    elif eintrag["art"] == "profil":
        from .speicher import lesen, schreiben

        schreiben("profile.json", [item for item in lesen("profile.json", []) if item["id"] != daten["id"]] + [daten])
    elif eintrag["art"] == "ordner":
        liste = programm.ordner()
        if daten["name"] not in liste["ordner"]:
            programm.ordner_anlegen(daten["name"])
        for gespraech in daten.get("gespraeche", []):
            programm.ordner_zuordnen(gespraech, daten["name"])
    elif eintrag["art"] == "gespraech":
        await asyncio.to_thread(STUDIO.conversations.restore, daten)
        with suppress(Exception):  # Anzeige aktualisieren – ein Sendefehler darf das Wiederherstellen nicht rückgängig machen
            await session.send("studio_state", **await asyncio.to_thread(STUDIO.state))
    elif eintrag["art"] == "wissen":
        vorhanden = {item["name"]: item["id"] for item in KNOWLEDGE.collections()}
        sammlung = vorhanden.get(daten["sammlung"]) or KNOWLEDGE.create(daten["sammlung"])
        for dokument in daten.get("dokumente", []):
            await asyncio.to_thread(KNOWLEDGE.add_text, sammlung, dokument["name"], dokument["text"], dokument["quelle"])
        with suppress(Exception):  # Anzeige aktualisieren – ein Sendefehler darf das Wiederherstellen nicht rückgängig machen
            await session.send("studio_state", **await asyncio.to_thread(STUDIO.state))
    elif eintrag["art"] == "szene":
        k = smarthome.konfig()
        k["szenen"] = [s for s in k["szenen"] if s["id"] != daten["id"]] + [daten]
        smarthome.konfig_speichern(k)
        with suppress(Exception):
            await _smarthome_senden(session)
    elif eintrag["art"] == "routine":
        from studio.media import SHORTCUTS

        SHORTCUTS.restore(daten)
        with suppress(Exception):  # Anzeige aktualisieren – ein Sendefehler darf das Wiederherstellen nicht rückgängig machen
            await session.send("studio_state", **await asyncio.to_thread(STUDIO.state))
    elif eintrag["art"] == "kalender":
        from .speicher import lesen, schreiben

        notizen = lesen("kalender.json", {})
        notizen[daten["tag"]] = (notizen.get(daten["tag"], "") + "\n" + daten["text"]).strip()
        schreiben("kalender.json", notizen)


async def _ablaeufe_senden(session, *, gespeichert=None, protokoll=False):
    daten = {"liste": await asyncio.to_thread(ablaeufe.alle), "vorlagen": ablaeufe.vorlagen(),
             "laeuft": ablaeufe.laeuft()}
    if ablaeufe.LAUF is not None:
        daten["lauf"] = ablaeufe.LAUF.zustand()
    if protokoll:
        daten["protokoll"] = await asyncio.to_thread(ablaeufe.protokoll)
    if gespeichert:
        daten["gespeichert"] = gespeichert
    await senden(session, "ablauf", **daten)


def alle_abbrechen():
    """Für den Not-Halt: laufende Werkzeug-Aufträge abbrechen. Rückgabe: Anzahl."""
    jetzt = asyncio.current_task()
    offen = [aufgabe for aufgabe in tuple(_LAUFEND) if not aufgabe.done() and aufgabe is not jetzt]
    for aufgabe in offen:
        aufgabe.cancel()
    return len(offen)


async def handle(session, message):
    art = str(message.get("type") or "")[3:]
    try:
        await asyncio.wait_for(_handle(session, art, message), HOECHSTDAUER)
    except asyncio.TimeoutError:
        await session.send("studio_notice", text="Das hat zu lange gedauert und wurde abgebrochen. Solaris läuft normal weiter.", error=True)
    except asyncio.CancelledError:
        raise
    except ValueError as fehler:
        await session.send("studio_notice", text=str(fehler), error=True)
    except Exception as fehler:
        LOGGER.exception("Werkzeug %s fehlgeschlagen", art)
        await session.send("studio_notice", text=f"Das hat nicht geklappt: {fehler}", error=True)


# ---------------- Street View: eigener Google-Schlüssel (Maps Embed API) in den Zugängen des Windows-Benutzers
_STREETVIEW = "GOOGLE_MAPS_EMBED_KEY"


def _zugaenge():
    from studio.extras import SECRETS_STORE

    return SECRETS_STORE


def _streetview_gesetzt():
    try:
        return bool(_zugaenge().load().get(_STREETVIEW))
    except Exception:
        return False


def _streetview_speichern(schluessel):
    schluessel = str(schluessel or "").strip()
    if schluessel and not re.fullmatch(r"AIza[0-9A-Za-z_\-]{35}", schluessel):
        raise ValueError("Das sieht nicht wie ein Google-Schlüssel aus. Er beginnt mit „AIza“ und hat 39 Zeichen.")
    _zugaenge().save(_STREETVIEW, schluessel)


async def _handle(session, art, m):
    from studio.core import STUDIO, TEXT_SUFFIXES, extract_text
    from studio.extras import KNOWLEDGE, SCHEDULER

    import aktualisierung

    melden = lambda text: session.send("studio_notice", text=text)

    # ---------------- A · Dateimanager
    def dateiliste(pfad):
        liste = dateien.liste(pfad)
        for item in liste["eintraege"]:
            suffix = Path(item["name"]).suffix.casefold()
            item["textLesbar"] = (not item["ordner"] and item["groesse"] <= 24 * 1024 * 1024
                                  and (not suffix or suffix in TEXT_SUFFIXES or suffix in {".pdf", ".docx", ".html", ".htm"}))
        return liste

    if art == "dateien_wurzeln":
        await senden(session, "dateien", wurzeln=await asyncio.to_thread(dateien.wurzeln))
    elif art == "dateien_liste":
        await senden(session, "dateien", liste=await asyncio.to_thread(dateiliste, m.get("pfad")))
    elif art in {"dateien_ordner", "dateien_umbenennen", "dateien_loeschen"}:
        if art == "dateien_ordner":
            await asyncio.to_thread(dateien.neuer_ordner, m.get("pfad"), m.get("name"))
        elif art == "dateien_umbenennen":
            await asyncio.to_thread(dateien.umbenennen, m.get("pfad"), m.get("name"))
        else:
            await asyncio.to_thread(dateien.papierkorb, m.get("pfad"))
            await melden("In den Papierkorb verschoben – zurückholen unter Dateimanager › Papierkorb.")
        await senden(session, "dateien", liste=await asyncio.to_thread(dateiliste, m.get("ordner")))
    elif art == "dateien_papierkorb":
        await senden(session, "dateien", papierkorb=await asyncio.to_thread(dateien.windows_papierkorb))
    elif art == "dateien_zurueck":
        name = await asyncio.to_thread(dateien.windows_wiederherstellen, str(m.get("pfad")))
        await melden(f"„{name}“ wiederhergestellt.")
        await senden(session, "dateien", papierkorb=await asyncio.to_thread(dateien.windows_papierkorb))
    elif art == "dateien_windows":
        await asyncio.to_thread(dateien.mit_windows_oeffnen, m.get("pfad"))
    elif art == "dateien_freigeben":
        await senden(session, "datei", url=freigeben(m.get("pfad")), name=Path(str(m.get("pfad"))).name,
                     art=dateien.art(m.get("pfad")), ziel=m.get("ziel"))
    elif art in {"dateien_anhaengen", "dateien_wissen"}:
        pfad = dateien.pruefen(m.get("pfad"))
        if pfad.stat().st_size > 24 * 1024 * 1024:
            raise ValueError("Die Datei ist größer als 24 MB.")
        text = await asyncio.to_thread(extract_text, pfad.name, pfad.read_bytes())
        if art == "dateien_anhaengen":
            item = STUDIO.attach_text(pfad.name, text, "Dateimanager")
            await melden(f"„{item['name']}“ als Datenkapsel angehängt.")
        else:
            if not STUDIO.collection:
                raise ValueError("Bitte zuerst im Wissensarchiv eine Sammlung wählen.")
            teile = await asyncio.to_thread(KNOWLEDGE.add_text, STUDIO.collection, pfad.name, text, str(pfad))
            await melden(f"„{pfad.name}“ ins Wissensarchiv aufgenommen ({teile} Abschnitte).")
        await session.send("studio_state", **await asyncio.to_thread(STUDIO.state))

    # ---------------- A · Texteditor
    elif art == "editor_oeffnen":
        await senden(session, "editor", datei=await asyncio.to_thread(editor.oeffnen, m.get("pfad")))
    elif art == "editor_speichern":
        datei = await asyncio.to_thread(editor.speichern, m.get("pfad"), m.get("text") or "", m.get("kodierung") or "utf-8")
        await senden(session, "editor", gespeichert=datei)
        await melden(f"Gespeichert: {datei['pfad']}")
    elif art == "editor_version":
        text = await asyncio.to_thread(editor.version_laden, m.get("pfad"), m.get("id"))
        await senden(session, "editor", version={"id": m.get("id"), "text": text})
    elif art == "editor_ki":
        text = str(m.get("text") or "")[:20000]
        auftrag = str(m.get("auftrag") or "Verbessere den Text.")[:500]
        await senden(session, "editor", ki={"phase": "arbeitet"})
        ergebnis = await ki(session, "Du hilfst im Texteditor. Führe den Auftrag am Text aus. Gib nur das Ergebnis aus, "
                                     "ohne Einleitung und ohne Markdown-Zaun.", f"Auftrag: {auftrag}\n\nText:\n{text}")
        await senden(session, "editor", ki={"phase": "fertig", "text": _ohne_zaun(ergebnis)})

    # ---------------- A · Terminal
    elif art == "terminal":
        eingabe = str(m.get("eingabe") or "")[:20000]
        if not eingabe.strip():
            return
        if m.get("art") == "python":
            ergebnis = await asyncio.to_thread(terminal.python, eingabe)
            ergebnis["ordner"] = _TERMINAL.get(id(session))
        else:
            ergebnis = await asyncio.to_thread(terminal.powershell, eingabe, _TERMINAL.get(id(session)))
            _TERMINAL[id(session)] = ergebnis["ordner"]
        await senden(session, "terminal", ordner=ergebnis.get("ordner"), eintrag={
            "art": "python" if m.get("art") == "python" else "powershell", "eingabe": eingabe, "ausgabe": ergebnis["ausgabe"],
            "code": ergebnis["code"], "ordner": ergebnis.get("ordner"), "modus": ergebnis.get("art", "")})
    elif art == "sandkasten":
        einstellung_setzen("sandkasten", bool(m.get("an")))
        docker = await asyncio.to_thread(terminal.docker_bereit)
        await senden(session, "terminal", sandkasten=bool(m.get("an")), docker=docker)
    elif art == "terminal_status":
        await senden(session, "terminal", sandkasten=einstellungen()["sandkasten"],
                     docker=await asyncio.to_thread(terminal.docker_bereit), ordner=_TERMINAL.get(id(session)))

    # ---------------- A · Browser
    elif art == "browser_laden":
        await senden(session, "browser", laedt=True)
        try:
            seite = await browser.laden(m.get("url"))
        except Exception as fehler:
            await senden(session, "browser", laedt=False, fehler=f"Seite nicht erreichbar: {fehler}")
            return
        await senden(session, "browser", laedt=False, seite=seite)
    elif art == "browser_zusammenfassen":
        seite = await browser.laden(m.get("url"))
        await senden(session, "browser", zusammenfassung={"phase": "arbeitet"})
        text = await ki(session, "Fasse die Webseite auf Deutsch in 5 bis 8 klaren Stichpunkten zusammen.", browser.als_text(seite))
        await senden(session, "browser", zusammenfassung={"phase": "fertig", "text": text, "url": seite["url"]})

    # ---------------- A · HTML-Canvas
    elif art == "canvas_erzeugen":
        wunsch = str(m.get("wunsch") or "").strip()[:2000]
        if not wunsch:
            raise ValueError("Bitte beschreiben, was im Canvas entstehen soll.")
        await senden(session, "canvas", phase="arbeitet")
        bisher = str(m.get("code") or "")[:30000]
        code = await ki(session, "Du erstellst eigenständige Webseiten. Antworte nur mit einer vollständigen HTML-Datei "
                                 "(HTML, CSS und JavaScript in einer Datei, keine externen Dateien außer CDN-Bibliotheken). "
                                 "Kein Text außerhalb des Codes.",
                        (f"Vorhandener Code:\n{bisher}\n\nÄnderungswunsch: {wunsch}" if bisher.strip() else wunsch), 0.4)
        await senden(session, "canvas", phase="fertig", code=_ohne_zaun(code))
    elif art == "canvas_vorschau":
        schluessel = secrets.token_urlsafe(12)
        if len(_CANVAS) > 20:
            _CANVAS.pop(next(iter(_CANVAS)))
        _CANVAS[schluessel] = str(m.get("code") or "")[:500000]
        await senden(session, "canvas", vorschau=f"/wz/canvas/{schluessel}")
    elif art == "canvas_speichern":
        name = re.sub(r"[^\w\- ]", "", str(m.get("name") or "canvas")).strip()[:60] or "canvas"
        ordner = programm.sicherungs_ordner().parent / "Solaris-Canvas"
        ordner.mkdir(parents=True, exist_ok=True)
        ziel = ordner / f"{name}.html"
        ziel.write_text(str(m.get("code") or ""), encoding="utf-8")
        await melden(f"Gespeichert: {ziel}")

    # ---------------- A · Kalender
    elif art == "kalender":
        await senden(session, "kalender", **kalender.monat(m.get("monat"), SCHEDULER.load()))
    # ---------------- Sicherheit: Risikostufen und Protokoll
    elif art in ("sicherheit", "sicherheit_setzen", "sicherheit_zuruecksetzen", "sicherheit_protokoll_leeren"):
        from jarvis import risiko
        from studio.core import STUDIO

        if art == "sicherheit_setzen":
            risiko.stufe_setzen(str(m.get("gruppe")), str(m.get("stufe")))
        elif art == "sicherheit_zuruecksetzen":
            risiko.alle_zuruecksetzen()
        elif art == "sicherheit_protokoll_leeren":
            risiko.protokoll_leeren()
        modus = (STUDIO.settings or {}).get("freigabe", "faehigkeiten")
        await senden(session, "sicherheit", modus=modus, gruppen=risiko.uebersicht(modus), protokoll=risiko.protokoll(150))
    elif art == "papierkorb":
        await senden(session, "papierkorb", liste=papierkorb())
    elif art == "papierkorb_zurueck":
        eintrag = aus_papierkorb(str(m.get("id")))
        daten = eintrag["daten"]
        try:
            await _wiederherstellen(session, eintrag, daten)
        except BaseException:
            # Wiederherstellen fehlgeschlagen: Eintrag zurück in den Papierkorb, damit nichts verloren geht.
            from .speicher import in_papierkorb

            in_papierkorb(eintrag["art"], eintrag["name"], daten)
            raise
        await melden(f"„{eintrag['name']}“ wiederhergestellt.")
        await senden(session, "papierkorb", liste=papierkorb())
    elif art == "papierkorb_entfernen":
        papierkorb_leeren(str(m.get("id")) if m.get("id") else None)
        await senden(session, "papierkorb", liste=papierkorb())
    elif art == "kalender_notiz":
        kalender.notiz(m.get("tag"), m.get("text"))
        await senden(session, "kalender", **kalender.monat(str(m.get("tag"))[:7], SCHEDULER.load()))

    # ---------------- B · Agenten
    elif art == "agenten":
        await senden(session, "agenten", liste=agenten.alle(), werkzeuge=[name for name, _ in STUDIO.tool_catalog])
    elif art == "agent_speichern":
        agenten.speichern(m.get("agent") or {})
        await melden("Agent gespeichert.")
        await senden(session, "agenten", liste=agenten.alle())
    elif art == "agent_loeschen":
        agenten.loeschen(str(m.get("id")))
        await melden("Agent gelöscht – zurückholen unter System › Papierkorb.")
        await senden(session, "agenten", liste=agenten.alle())
    elif art == "agent_starten":
        agent = agenten.finden(str(m.get("id")))
        if agent is None:
            raise ValueError("Diesen Agenten gibt es nicht mehr.")
        await agenten.starten(session, agent, str(m.get("auftrag") or ""))
    elif art == "agent_zeitplan":
        agent = agenten.finden(str(m.get("id")))
        if agent is None:
            raise ValueError("Diesen Agenten gibt es nicht mehr.")
        item = SCHEDULER.create(f"Starte den Agenten „{agent['name']}“.", m.get("at") or None,
                                int(m.get("intervall")) if m.get("intervall") else None, f"Agent: {agent['name']}")
        await melden(f"Geplant: Agent „{agent['name']}“ am {item['due']}.")

    # ---------------- B · Studio (Abläufe)
    elif art == "ablaeufe":
        await _ablaeufe_senden(session, protokoll=True)
    elif art == "ablauf_speichern":
        ablauf = await asyncio.to_thread(ablaeufe.speichern, m.get("ablauf") or {})
        await _ablaeufe_senden(session, gespeichert=ablauf["id"])
        if m.get("starten"):
            ablaeufe.starten(session, ablauf, "manuell")
        elif not m.get("still"):
            await melden(f"Ablauf „{ablauf['name']}“ gespeichert.")
    elif art == "ablauf_loeschen":
        await asyncio.to_thread(ablaeufe.loeschen, str(m.get("id")))
        await melden("Ablauf gelöscht – zurückholen unter System › Papierkorb.")
        await _ablaeufe_senden(session)
    elif art == "ablauf_kopieren":
        ablauf = await asyncio.to_thread(ablaeufe.kopieren, str(m.get("id")))
        await _ablaeufe_senden(session, gespeichert=ablauf["id"])
    elif art == "ablauf_vorlage":
        ablauf = await asyncio.to_thread(ablaeufe.aus_vorlage, str(m.get("name")))
        await melden(f"Vorlage „{ablauf['name']}“ angelegt – passe sie an und speichere.")
        await _ablaeufe_senden(session, gespeichert=ablauf["id"])
    elif art == "ablauf_export":
        await senden(session, "ablauf", export=await asyncio.to_thread(ablaeufe.exportieren, str(m.get("id"))))
    elif art == "ablauf_import":
        ablauf = await asyncio.to_thread(ablaeufe.importieren, m.get("daten"))
        await melden(f"Ablauf „{ablauf['name']}“ importiert (ausgeschaltet, bis du ihn einschaltest).")
        await _ablaeufe_senden(session, gespeichert=ablauf["id"])
    elif art == "ablauf_starten":
        ablauf = ablaeufe.finden(str(m.get("id")))
        if ablauf is None or ablauf.get("id") != m.get("id"):
            raise ValueError("Bitte den Ablauf zuerst speichern.")
        ablaeufe.starten(session, ablauf, "manuell")
    elif art == "ablauf_stoppen":
        if not await ablaeufe.stoppen():
            await melden("Es läuft gerade kein Ablauf.")
        await _ablaeufe_senden(session, protokoll=True)

    # ---------------- Welt (Karte, Navi, Live-Ebenen, Nachrichten)
    elif art == "welt_orte":
        await senden(session, "welt", orte=await welt.orte(m.get("text")), feld=str(m.get("feld") or "")[:10])
    elif art == "welt_route":
        try:
            strecke = await welt.route(m.get("start"), m.get("ziel"), str(m.get("art") or "auto"))
        except ValueError as fehler:
            await senden(session, "welt", fehler=str(fehler), fehlerzeit=time.time())
            raise
        await senden(session, "welt", route=strecke)
    elif art == "welt_ebene":
        ebene = str(m.get("ebene") or "")
        if ebene == "erdbeben":
            daten = await welt.erdbeben()
        elif ebene == "ereignisse":
            daten = await welt.ereignisse()
        elif ebene == "flugzeuge":
            daten = await welt.flugzeuge(m.get("lat") or 50.1, m.get("lon") or 8.7, m.get("km") or 150)
        else:
            raise ValueError("Unbekannte Ebene.")
        await senden(session, "welt", ebene={"name": ebene, "zeit": time.time(), **daten})
    elif art == "welt_einstellungen":
        e = await asyncio.to_thread(welt.einstellungen_speichern, m.get("daten")) if m.get("daten") else await asyncio.to_thread(welt.einstellungen)
        await senden(session, "welt", einstellungen={**e, "streetview": _streetview_gesetzt()})
    elif art == "welt_streetview":
        await asyncio.to_thread(_streetview_speichern, m.get("schluessel"))
        e = await asyncio.to_thread(welt.einstellungen)
        await senden(session, "welt", einstellungen={**e, "streetview": _streetview_gesetzt()})
    elif art == "welt_kosten":
        e = welt.einstellungen_pruefen({**await asyncio.to_thread(welt.einstellungen), **(m.get("daten") or {})})
        try:
            sprit = await welt.spritpreise()
        except ValueError as fehler:
            sprit = {"preise": {}, "stand": "", "quelle": "", "fehler": str(fehler)}
        zugpreis = m.get("zugpreis") if isinstance(m.get("zugpreis"), (int, float)) else None
        kosten = welt.reisekosten(max(0.0, float(m.get("meter") or 0)), e, sprit["preise"], zugpreis)
        await senden(session, "welt", kosten={**kosten, "sprit": sprit, "meter": m.get("meter")})
    elif art == "welt_zug":
        try:
            await senden(session, "welt", zug=await welt.zug(m.get("start"), m.get("ziel")))
        except ValueError as fehler:
            await senden(session, "welt", zug={"fehler": str(fehler), "link": welt.bahn_link(m.get("start") or "", m.get("ziel") or "")})
    elif art == "welt_unterkuenfte":
        e = await asyncio.to_thread(welt.einstellungen)
        try:
            liste = await welt.unterkuenfte(m.get("lat"), m.get("lon"))
            await senden(session, "welt", unterkuenfte={"liste": liste, "booking": welt.booking_link(m.get("name") or "", None, e["naechte"] or 1, e["personen"])})
        except ValueError as fehler:
            await senden(session, "welt", unterkuenfte={"liste": [], "fehler": str(fehler),
                                                         "booking": welt.booking_link(m.get("name") or "", None, e["naechte"] or 1, e["personen"])})
    elif art == "welt_news":
        await senden(session, "welt", news=await welt.nachrichten(m.get("thema")))

    # ---------------- C · API-Befehle
    elif art == "apis":
        await senden(session, "apis", liste=[{**item, "platzhalter": apis.platzhalter(item)} for item in apis.alle()])
    elif art == "api_speichern":
        apis.speichern(m.get("api") or {})
        await melden("API-Befehl gespeichert. Solaris kann ihn jetzt im Gespräch benutzen.")
        await senden(session, "apis", liste=[{**item, "platzhalter": apis.platzhalter(item)} for item in apis.alle()])
    elif art == "api_loeschen":
        apis.loeschen(str(m.get("id")))
        await melden("API-Befehl gelöscht – zurückholen unter System › Papierkorb.")
        await senden(session, "apis", liste=[{**item, "platzhalter": apis.platzhalter(item)} for item in apis.alle()])
    elif art == "api_testen":
        eintrag = next((item for item in apis.alle() if item["id"] == m.get("id")), None)
        if eintrag is None:
            raise ValueError("Diesen API-Befehl gibt es nicht mehr.")
        werte = m.get("werte") if isinstance(m.get("werte"), dict) else {}
        await senden(session, "apis", test={"id": eintrag["id"], "ergebnis": await apis.ausfuehren(eintrag, werte)})

    # ---------------- C · Bedeutungs-Suche
    elif art == "bedeutung":
        await senden(session, "bedeutung", **await asyncio.to_thread(_bedeutung_status, KNOWLEDGE))
    elif art == "bedeutung_schalten":
        an = bool(m.get("an"))
        einstellung_setzen("bedeutung", an)
        bedeutung.einbinden(KNOWLEDGE)
        if an:
            asyncio.create_task(_bedeutung_vorbereiten(session, KNOWLEDGE))
        await senden(session, "bedeutung", **await asyncio.to_thread(_bedeutung_status, KNOWLEDGE))
    elif art == "bedeutung_einlesen":
        asyncio.create_task(_bedeutung_vorbereiten(session, KNOWLEDGE))
    elif art == "bedeutung_suchen":
        treffer = await asyncio.to_thread(KNOWLEDGE.search, str(m.get("frage") or "")[:500], STUDIO.collection, 6)
        await senden(session, "bedeutung", treffer=treffer)

    # ---------------- D · Online-Dienste
    elif art == "dienste":
        await senden(session, "dienste", liste=dienste.status())
    elif art == "dienst_zugang":
        from studio.extras import SECRETS_STORE

        await asyncio.to_thread(SECRETS_STORE.save, str(m.get("key")), m.get("value"))
        await senden(session, "dienste", liste=dienste.status())
        await melden("Zugang gespeichert.")
    elif art == "google_anmelden":
        schleife = asyncio.get_running_loop()

        def fertig(text, fehler):
            asyncio.run_coroutine_threadsafe(session.send("studio_notice", text=text, error=fehler), schleife)
            asyncio.run_coroutine_threadsafe(senden(session, "dienste", liste=dienste.status()), schleife)

        await senden(session, "dienste", anmelden=dienste.google_anmeldung_starten(fertig))
    elif art == "dienst_testen":
        await senden(session, "dienste", test={"id": m.get("id"), "ergebnis": await _dienst_test(session, str(m.get("id")))})

    # ---------------- E · Profile
    elif art == "profile":
        await senden(session, "profile", liste=programm.profile())
    elif art == "profil_speichern":
        from voice import sprachen

        programm.profil_speichern(m.get("name"), STUDIO, sprachen.active())
        await senden(session, "profile", liste=programm.profile())
        await melden("Profil gespeichert.")
    elif art == "profil_anwenden":
        from voice import sprachen

        eintrag = programm.profil_anwenden(str(m.get("id")), STUDIO, sprachen.set_active)
        await session.send("studio_state", **await asyncio.to_thread(STUDIO.state))
        await senden(session, "profile", liste=programm.profile())
        await melden(f"Profil „{eintrag['name']}“ aktiv. Zurück geht es mit dem Profil „Vorheriger Stand“.")
    elif art == "profil_loeschen":
        programm.profil_loeschen(str(m.get("id")))
        await melden("Profil gelöscht – zurückholen unter System › Papierkorb.")
        await senden(session, "profile", liste=programm.profile())

    # ---------------- E · Gesprächsordner
    elif art in {"ordner", "ordner_anlegen", "ordner_loeschen", "ordner_zuordnen"}:
        if art == "ordner_anlegen":
            programm.ordner_anlegen(m.get("name"))
        elif art == "ordner_loeschen":
            programm.ordner_loeschen(str(m.get("name")))
        elif art == "ordner_zuordnen":
            programm.ordner_zuordnen(str(m.get("gespraech")), m.get("ordner") or None)
        await senden(session, "ordner", **programm.ordner(),
                     gespraeche=await asyncio.to_thread(STUDIO.conversations.listing, ""))

    # ---------------- E · Sicherung
    elif art == "sicherungen":
        await senden(session, "sicherung", liste=await asyncio.to_thread(programm.sicherungen))
    elif art == "sicherung_loeschen":
        await asyncio.to_thread(programm.sicherung_loeschen, m.get("pfad"))
        await melden("Sicherung in den Papierkorb verschoben – zurückholen unter Dateimanager › Papierkorb.")
        await senden(session, "sicherung", liste=await asyncio.to_thread(programm.sicherungen))
    elif art == "sichern":
        await senden(session, "sicherung", laeuft=True)
        ergebnis = await asyncio.to_thread(programm.sichern, bool(m.get("zugaenge")))
        await senden(session, "sicherung", laeuft=False, liste=await asyncio.to_thread(programm.sicherungen))
        await melden(f"Sicherung erstellt: {ergebnis['pfad']} ({ergebnis['dateien']} Dateien).")
    elif art == "wiederherstellen":
        vorher = await asyncio.to_thread(programm.wiederherstellen, m.get("pfad"))
        await melden(f"Sicherung eingespielt. Bitte Solaris neu starten. (Vorheriger Stand gesichert: {vorher})")

    # ---------------- E · Oberflächensprache
    elif art == "ui_sprache":
        sprache = str(m.get("sprache") or "de")
        programm.ui_cache(sprache)  # prüft das Kürzel
        einstellung_setzen("ui_sprache", sprache)
        await senden(session, "ui", sprache=sprache, texte=programm.ui_cache(sprache) if sprache != "de" else {})
    elif art == "ui_uebersetzen":
        await _ui_uebersetzen(session, str(m.get("sprache") or ""), m.get("texte"))
    # ---------------- Smart Home
    elif art == "smarthome":
        await _smarthome_senden(session, neu=bool(m.get("neu")))
    elif art == "smarthome_setzen":
        await smarthome.setzen(str(m.get("id")), m.get("werte") or {})
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_alle":
        liste = await smarthome.alle_geraete()
        ziele = [g for g in liste if g["erreichbar"] and (not m.get("raum") or g["raum"] == m.get("raum"))]
        await asyncio.gather(*(smarthome.setzen(g["id"], {"an": bool(m.get("an"))}) for g in ziele), return_exceptions=True)
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_anpassen":
        smarthome.geraet_anpassen(str(m.get("id")), m.get("name"), m.get("raum"), m.get("versteckt"))
        await _smarthome_senden(session)
    elif art == "smarthome_einblenden":
        k = smarthome.konfig()
        for eintrag in k["geraete"].values():
            eintrag.pop("versteckt", None)
        smarthome.konfig_speichern(k)
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_szene_speichern":
        anzahl = await smarthome.szene_speichern(m.get("name"), m.get("raum") or None)
        await melden(f"Szene gespeichert ({anzahl} Geräte).")
        await _smarthome_senden(session)
    elif art == "smarthome_szene":
        name, ok, fehler = await smarthome.szene_aktivieren(str(m.get("id")))
        await melden(f"Szene „{name}“ aktiviert" + (f" – {fehler} Gerät(e) nicht erreichbar." if fehler else "."))
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_szene_loeschen":
        smarthome.szene_loeschen(str(m.get("id")))
        await melden("Szene in den Papierkorb gelegt.")
        await _smarthome_senden(session)
    elif art == "smarthome_suchen":
        schleife = asyncio.get_running_loop()
        await senden(session, "smarthome", suche=0)

        def fortschritt(prozent):
            asyncio.run_coroutine_threadsafe(senden(session, "smarthome", suche=prozent), schleife)

        anzahl, neu, netz = await asyncio.wait_for(smarthome.suchen(fortschritt), 90)
        await senden(session, "smarthome", suche=None)
        await melden(f"Netz {netz}.x durchsucht – {neu} neue Geräte gefunden.")
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_ip":
        if m.get("entfernen"):
            smarthome.ip_entfernen(str(m.get("anbieter")), str(m.get("ip")))
        else:
            smarthome.ip_hinzufuegen(str(m.get("anbieter")), str(m.get("ip")))
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_zugang":
        from studio.extras import SECRETS_STORE

        if str(m.get("key")) not in {k for felder in smarthome.FELDER.values() for k in felder}:
            raise ValueError("Unbekanntes Feld.")
        await asyncio.to_thread(SECRETS_STORE.save, str(m.get("key")), str(m.get("value") or "").strip())
        await melden("Gespeichert.")
        await _smarthome_senden(session, neu=True)
    elif art == "smarthome_koppeln":
        from studio.plugins import _client

        anbieter = str(m.get("anbieter"))
        if anbieter == "hue":
            text = await smarthome.hue_koppeln(_client(), str(m.get("ip") or "").strip())
        elif anbieter == "ikea" and m.get("schritt") == "ende":
            text = await smarthome.dirigera_koppeln_ende()
        elif anbieter == "ikea":
            text = await smarthome.dirigera_koppeln_start(_client(), str(m.get("ip") or "").strip())
        else:
            raise ValueError("Für dieses System ist kein Koppeln nötig.")
        await melden(text)
        await _smarthome_senden(session, neu=True)
    # ---------------- Übersicht: Was ist aktiv?
    elif art == "uebersicht":
        await senden(session, "uebersicht", **await _uebersicht(session))
    elif art == "uebersicht_testen":
        await senden(session, "uebersicht", testet=True, tests={})
        bereit = [d["id"] for d in dienste.status() if d["bereit"] and d["id"] != "sftp"]

        async def einer(ident):
            try:
                text = await asyncio.wait_for(_dienst_test(session, ident), 20)
            except asyncio.TimeoutError:
                text = "Fehler: keine Antwort innerhalb von 20 Sekunden"
            return ident, {"ok": not str(text).startswith("Fehler"), "text": str(text)[:200]}

        tests = dict(await asyncio.gather(*(einer(i) for i in bereit)))
        with suppress(Exception):
            await asyncio.wait_for(smarthome.alle_geraete(neu=True), 25)
        with suppress(Exception):
            _UPDATE["info"] = await asyncio.wait_for(aktualisierung.pruefen(), 15)
        await senden(session, "uebersicht", testet=False, tests=tests, getestet=time.time(), **await _uebersicht(session))
    # ---------------- Update von GitHub
    elif art == "update_status":
        await senden(session, "update", **await asyncio.to_thread(aktualisierung.status))
    elif art == "update_pruefen":
        await senden(session, "update", pruefung=True, fehler=None)
        try:
            info = await asyncio.wait_for(aktualisierung.pruefen(), 20)
        except Exception as problem:
            await senden(session, "update", pruefung=False, fehler=str(problem) or "GitHub ist gerade nicht erreichbar.")
            return
        _UPDATE["info"] = info
        await senden(session, "update", pruefung=False, **info, **await asyncio.to_thread(aktualisierung.status))
        if not info["verfuegbar"]:
            await melden(f"Solaris ist aktuell (Version {info['aktuell']}).")
    elif art == "update_ueberspringen":
        _UPDATE["uebersprungen"] = (_UPDATE["info"] or {}).get("neu")
        await senden(session, "update", fenster=False)
    elif art == "update_ausfuehren":
        async def fortschritt(prozent, schritt):
            await senden(session, "update", laeuft=prozent, schritt=schritt, fehler=None)

        await senden(session, "update", fenster=True, laeuft=0, schritt="Starte …", fertig=None, fehler=None)
        try:
            ergebnis = await aktualisierung.ausfuehren(str(m.get("version") or ""), fortschritt)
        except Exception as problem:
            LOGGER.warning("Update fehlgeschlagen", exc_info=True)
            await senden(session, "update", laeuft=None, fehler=f"Update fehlgeschlagen: {problem}. Es wurde nichts verändert "
                                                                  "oder alles zurückgesetzt.")
            return
        if not ergebnis["dateien"]:
            await senden(session, "update", laeuft=None, fertig={"ohne": True, **ergebnis}, verfuegbar=False)
            return
        _UPDATE["info"] = None
        await senden(session, "update", laeuft=None, fertig=ergebnis, verfuegbar=False,
                     **await asyncio.to_thread(aktualisierung.status))
        with suppress(Exception):
            session.voice.announce(session, f"Das Update auf Version {ergebnis['version']} ist installiert. Bitte starte mich neu, "
                                            "damit die Änderungen wirksam werden.", "de")
    elif art == "update_rueckgaengig":
        plan = await aktualisierung.rueckgaengig()
        await senden(session, "update", fertig={"zurueck": True, "version": plan.get("von")}, fenster=True, laeuft=None,
                     **await asyncio.to_thread(aktualisierung.status))
    elif art == "update_zugang":
        from studio.extras import SECRETS_STORE

        await asyncio.to_thread(SECRETS_STORE.save, "GITHUB_TOKEN", str(m.get("value") or "").strip())
        await senden(session, "update", **await asyncio.to_thread(aktualisierung.status))
        await melden("GitHub-Zugang gespeichert." if m.get("value") else "GitHub-Zugang entfernt.")
    elif art == "update_neustart":
        await session.send("desktop_restart_ready")
    elif art == "status":
        await senden(session, "ui", sprache=einstellungen()["ui_sprache"],
                     texte=programm.ui_cache(einstellungen()["ui_sprache"]) if einstellungen()["ui_sprache"] != "de" else {})


_UPDATE = {"info": None, "angesagt": False, "uebersprungen": None, "gemeldet": False}


async def update_beim_start(session):
    """Nach dem Systemcheck: frisch eingespieltes Update melden, sonst einmal pro Start auf GitHub nachsehen."""
    import aktualisierung

    if not _UPDATE["gemeldet"]:
        _UPDATE["gemeldet"] = True
        if frisch := await asyncio.to_thread(aktualisierung.frisch_aktualisiert):
            await senden(session, "update", fenster=True, aktuell=frisch["nach"], verfuegbar=False, laeuft=None,
                         fertig={"angekommen": True, "version": frisch["nach"], "von": frisch.get("von")})
            with suppress(Exception):
                session.voice.announce(session, f"Das Update ist abgeschlossen. Ich bin jetzt auf dem neuesten Stand, "
                                                f"Version {frisch['nach']}.", "de")
            return
    try:
        if _UPDATE["info"] is None:
            _UPDATE["info"] = await asyncio.wait_for(aktualisierung.pruefen(), 15)
    except Exception:
        LOGGER.info("Update-Prüfung beim Start übersprungen", exc_info=True)
        return
    info = _UPDATE["info"]
    zeigen = info["verfuegbar"] and _UPDATE["uebersprungen"] != info["neu"]
    await senden(session, "update", **info, fenster=zeigen, beim_start=True)
    if zeigen and not _UPDATE["angesagt"]:
        _UPDATE["angesagt"] = True
        with suppress(Exception):
            session.voice.announce(session, f"Hinweis: Es gibt ein Update auf Version {info['neu']}. Du kannst es jetzt "
                                            "ausführen oder überspringen.", "de")


async def _smarthome_senden(session, neu=False):
    liste = await smarthome.alle_geraete(neu)
    await senden(session, "smarthome", geraete=liste, szenen=[{"id": s["id"], "name": s["name"], "anzahl": len(s["zustaende"])}
                                                            for s in smarthome.konfig()["szenen"]],
                 anbieter=smarthome.anbieter_status())


def _bedeutung_status(wissen):
    import sqlite3

    from .speicher import DATA

    anzahl = 0
    try:
        db = sqlite3.connect(DATA / "bedeutung.sqlite3")
        anzahl = db.execute("SELECT COUNT(*) FROM vektoren").fetchone()[0]
        db.close()
    except sqlite3.Error:
        pass
    with wissen.lock:
        gesamt = wissen.db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    return {"an": einstellungen()["bedeutung"], "modell": bedeutung.modell_da(), "vektoren": anzahl, "abschnitte": gesamt}


async def _bedeutung_vorbereiten(session, wissen):
    schleife = asyncio.get_running_loop()

    def fortschritt(art):
        return lambda prozent: asyncio.run_coroutine_threadsafe(senden(session, "bedeutung", arbeit={"art": art, "prozent": prozent}), schleife)

    try:
        if not await asyncio.to_thread(bedeutung.modell_da):
            await senden(session, "bedeutung", arbeit={"art": "Modell wird geladen", "prozent": 0})
            await asyncio.to_thread(bedeutung.modell_laden, fortschritt("Modell wird geladen"))
        neu = await asyncio.to_thread(bedeutung.einlesen, wissen, fortschritt("Wissensarchiv wird eingelesen"))
        await session.send("studio_notice", text=f"Bedeutungs-Suche bereit ({neu} neue Abschnitte eingelesen).")
    except Exception as fehler:
        LOGGER.exception("Bedeutungs-Suche vorbereiten fehlgeschlagen")
        await session.send("studio_notice", text=f"Bedeutungs-Suche: {fehler}", error=True)
    await senden(session, "bedeutung", arbeit=None, **await asyncio.to_thread(_bedeutung_status, wissen))


async def _uebersicht(session):
    """Alles an einem Ort: was eingerichtet ist, was läuft, wo es hakt."""
    import json

    import aktualisierung
    from runtime_config import ROOT
    from studio.extras import SCHEDULER, SECRETS_STORE

    try:
        diagnose = json.loads((ROOT / ".runtime/startup-diagnostics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        diagnose = {}
    aktiv, modell = getattr(session, "brain_active", (None, None)) or (None, None)
    try:
        mcp = [{"id": s.get("id"), "status": s.get("status"), "fehler": s.get("error")}
               for s in (session.mcp.status().get("servers") or [])]
    except Exception:
        mcp = []
    sicher = await asyncio.to_thread(programm.sicherungen)
    return {
        "diagnose": {"checks": diagnose.get("checks", []), "notes": diagnose.get("notes", [])[:6]},
        "gehirn": {"modus": getattr(session, "brain_mode", None), "aktiv": aktiv, "modell": modell,
                   "grund": getattr(session, "brain_reason", None),
                   "verfuegbar": list(getattr(getattr(session, "brain", None), "providers", []) or [])},
        "zugaenge": [{"key": z["key"], "label": z["label"], "set": z["set"]} for z in await asyncio.to_thread(SECRETS_STORE.status)],
        "dienste": [{"id": d["id"], "name": d["name"], "bereit": d["bereit"]} for d in dienste.status()],
        "smarthome": {"anbieter": [{"id": a["id"], "name": a["name"], "bereit": a["bereit"], "fehler": a["fehler"]}
                                   for a in smarthome.anbieter_status()],
                      "geraete": len(smarthome._LETZTE["liste"]), "erreichbar": sum(g["erreichbar"] for g in smarthome._LETZTE["liste"])},
        "apis": len(apis.alle()), "agenten": len(agenten.alle()), "zeitplan": len(SCHEDULER.load()), "mcp": mcp,
        "update": {**aktualisierung.status(), **({"neu": _UPDATE["info"]["neu"], "verfuegbar": _UPDATE["info"]["verfuegbar"]}
                                                  if _UPDATE["info"] else {})},
        "sicherung": sicher[0]["zeit"] if sicher else None,
    }


async def _dienst_test(session, ident):
    from studio.plugins import _client

    from .modell_werkzeuge import Bitbucket, Facebook, Google, Tuya, TwelveLabs, XTwitter

    http = _client()
    try:
        if ident == "google":
            return (await dienste.google(http, Google(operation="drive_search", query="")))[:600]
        if ident == "x":
            return (await dienste.x(http, XTwitter(operation="search", text="Solaris")))[:600]
        if ident == "facebook":
            return (await dienste.facebook(http, Facebook(operation="posts")))[:600]
        if ident == "bitbucket":
            return (await dienste.bitbucket(http, Bitbucket(operation="repos")))[:600]
        if ident == "tuya":
            return (await dienste.tuya(http, Tuya(operation="devices")))[:600]
        if ident == "twelvelabs":
            return (await dienste.twelvelabs(http, TwelveLabs(operation="indexes")))[:600]
        return "Für diesen Dienst gibt es keinen Test – einfach im Gespräch benutzen."
    except Exception as fehler:
        return f"Fehler: {fehler}"


async def _ui_uebersetzen(session, sprache, texte):
    if sprache == "de" or not isinstance(texte, list):
        return
    vorhanden = programm.ui_cache(sprache)
    offen = [str(t)[:300] for t in texte if isinstance(t, str) and t.strip() and t not in vorhanden][:120]
    if offen:
        import json

        from voice import sprachen

        antwort = await ki(session, f"Übersetze Bedienelemente einer Software von Deutsch nach {sprachen.name(sprache)}. "
                                    "Antworte nur mit einem JSON-Objekt {\"Original\": \"Übersetzung\"}. Kurz und passend "
                                    "für Knöpfe und Menüs. Eigennamen, Zahlen und Symbole unverändert lassen.",
                           json.dumps(offen, ensure_ascii=False), 0.1)
        treffer = re.search(r"\{.*\}", antwort, re.S)
        try:
            neu = json.loads(treffer.group(0)) if treffer else {}
        except ValueError:
            neu = {}
        vorhanden = programm.ui_cache_ergaenzen(sprache, {k: v for k, v in neu.items() if k in offen and isinstance(v, str)})
    await senden(session, "ui", sprache=sprache, texte=vorhanden)


def einrichten():
    """Beim Start: Bedeutungs-Suche in die Wissenssuche einhängen."""
    from studio.extras import KNOWLEDGE

    bedeutung.einbinden(KNOWLEDGE)
