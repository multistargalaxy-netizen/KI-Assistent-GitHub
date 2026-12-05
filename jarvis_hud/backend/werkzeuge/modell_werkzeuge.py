"""Neue Werkzeuge für das Modell: Agenten, eigene APIs, Online-Dienste, SFTP und Kalender."""

import asyncio
from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field

from . import agenten, apis, dienste, kalender


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class AgentStarten(Args):
    name: str = Field(min_length=1, max_length=80, description="Name des Agenten")
    auftrag: str = Field(default="", max_length=1500, description="Optionaler Auftrag; leer = Standardziel des Agenten")


class EigeneApi(Args):
    name: str = Field(min_length=1, max_length=40, description="Name des API-Befehls")
    werte: dict[str, str] = Field(default_factory=dict, description="Werte für die Platzhalter, z. B. {\"ort\": \"Berlin\"}")


class Google(Args):
    operation: Literal["gmail_search", "gmail_read", "gmail_send", "drive_search", "drive_read", "docs_read",
                       "youtube_search", "contacts_search"]
    query: str = Field(default="", max_length=300, description="Suchbegriff (Gmail-Suchsyntax, Dateiname, Video, Kontakt)")
    id: str = Field(default="", max_length=200, description="ID der E-Mail oder Datei (aus der Suche)")
    to: str = Field(default="", max_length=300, description="Empfänger (nur gmail_send)")
    subject: str = Field(default="", max_length=300)
    text: str = Field(default="", max_length=20000, description="Text der E-Mail (nur gmail_send)")


class XTwitter(Args):
    operation: Literal["search", "post"]
    text: str = Field(min_length=1, max_length=500, description="Suchanfrage oder Text des Beitrags")


class Facebook(Args):
    operation: Literal["posts", "post"]
    text: str = Field(default="", max_length=5000, description="Text des Beitrags (nur post)")


class Bitbucket(Args):
    operation: Literal["repos", "issues", "pullrequests"]
    repo: str = Field(default="", max_length=200, description="arbeitsbereich/repository")


class Tuya(Args):
    operation: Literal["devices", "status", "command"]
    device: str = Field(default="", max_length=80)
    code: str = Field(default="switch_1", max_length=60, description="Funktion, z. B. switch_1, bright_value, temp_value")
    value: Optional[Union[bool, int, float, str]] = Field(default=None, description="Neuer Wert, z. B. true/false oder 50")


class TwelveLabs(Args):
    operation: Literal["indexes", "create_index", "upload_url", "search", "summarize", "analyze"]
    index: str = Field(default="", max_length=80)
    video: str = Field(default="", max_length=80)
    text: str = Field(default="", max_length=2000, description="Suchanfrage, Frage, Video-URL oder Indexname")


class Sftp(Args):
    operation: Literal["list", "download", "upload"]
    host: str = Field(min_length=1, max_length=120, description="Server aus ~/.ssh/config oder benutzer@server")
    remote: str = Field(default="", max_length=500, description="Pfad auf dem Server")
    local: str = Field(default="", max_length=500, description="Lokaler Pfad (für download/upload)")


class Kalender(Args):
    operation: Literal["read", "write"]
    date: str = Field(default="", max_length=10, description="Datum JJJJ-MM-TT (nur write)")
    text: str = Field(default="", max_length=5000, description="Notiz für diesen Tag (nur write; leer = löschen)")


class SmartHome(Args):
    operation: Literal["list", "set", "scene", "all_off"] = "list"
    target: str = Field(default="", max_length=120, description="Gerätename, Raum oder 'alle' (bei scene: Szenenname)")
    on: bool | None = Field(default=None, description="true = einschalten, false = ausschalten")
    brightness: int | None = Field(default=None, ge=0, le=100, description="Helligkeit in Prozent")
    color: str = Field(default="", max_length=30, description="Farbe als deutsches Wort (rot, blau, warmweiß, kaltweiß …) oder #rrggbb")
    kelvin: int | None = Field(default=None, ge=1500, le=9000, description="Farbtemperatur in Kelvin")


WERKZEUGE = {
    "smart_home": (SmartHome, "Lampen, Steckdosen und Schalter im Haus steuern (Home Assistant, Hue, IKEA, Shelly, Tasmota, WiZ, "
                              "Kasa, Tapo, FRITZ!DECT, Govee, Tuya): auflisten, ein/aus, Helligkeit, Farbe, Farbtemperatur, "
                              "ganze Räume, Szenen aktivieren, alles aus."),
    "agent_starten": (AgentStarten, "Einen eigenen Agenten aus dem Agenten-Baukasten starten (läuft im Hintergrund)."),
    "eigene_api": (EigeneApi, "Eigene API-Befehle aufrufen, die unter Verbindungen › API-Befehle angelegt sind."),
    "google": (Google, "Google-Konto des Nutzers: Gmail suchen/lesen/senden, Drive/Docs suchen und lesen, YouTube suchen, Kontakte suchen."),
    "x_twitter": (XTwitter, "X (Twitter): aktuelle Beiträge suchen oder einen Beitrag veröffentlichen."),
    "facebook": (Facebook, "Facebook-Seite: letzte Beiträge lesen oder einen Beitrag veröffentlichen."),
    "bitbucket": (Bitbucket, "Bitbucket: Repositories, Issues und Pull-Requests auflisten."),
    "tuya": (Tuya, "Tuya/Smart-Life-Geräte: Geräte auflisten, Status abfragen, schalten."),
    "video_analyse": (TwelveLabs, "TwelveLabs: Videos indexieren, durchsuchen, zusammenfassen und Fragen dazu beantworten."),
    "sftp": (Sftp, "Dateien auf eigenen Servern per SFTP auflisten, herunter- oder hochladen."),
    "kalender_notizen": (Kalender, "Kalender-Notizen von Solaris lesen (nächste zwei Wochen) oder für einen Tag schreiben."),
}
FREIGABE = {"google:gmail_send", "x_twitter:post", "facebook:post", "sftp:upload", "sftp:download", "eigene_api",
            "video_analyse:upload_url"}
NAMEN = {"smart_home": "Smart Home", "agent_starten": "Agenten starten", "eigene_api": "Eigene API-Befehle", "google": "Google-Dienste",
         "x_twitter": "X (Twitter)", "facebook": "Facebook", "bitbucket": "Bitbucket", "tuya": "Tuya Smart Home",
         "video_analyse": "Video-Analyse", "sftp": "SFTP-Server", "kalender_notizen": "Kalender-Notizen"}


def braucht_freigabe(name, args):
    if name == "eigene_api":
        eintrag = next((item for item in apis.alle() if item["name"] == args.name), None)
        return eintrag is None or eintrag["methode"] != "GET"
    return name in FREIGABE or f"{name}:{getattr(args, 'operation', '')}" in FREIGABE


async def ausfuehren(session, name, args, http):
    if name == "agent_starten":
        agent = agenten.finden(args.name)
        if agent is None:
            namen = ", ".join(item["name"] for item in agenten.alle()) or "keine"
            return f"Diesen Agenten gibt es nicht. Vorhandene Agenten: {namen}."
        await agenten.starten(session, agent, args.auftrag)
        return f"Agent „{agent['name']}“ läuft im Hintergrund."
    if name == "eigene_api":
        eintrag = next((item for item in apis.alle() if item["name"] == args.name), None)
        if eintrag is None:
            return "Diesen API-Befehl gibt es nicht. Vorhanden: " + (apis.beschreibung_aller() or "keine")
        return await apis.ausfuehren(eintrag, args.werte)
    if name == "google":
        return await dienste.google(http, args)
    if name == "x_twitter":
        return await dienste.x(http, args)
    if name == "facebook":
        return await dienste.facebook(http, args)
    if name == "bitbucket":
        return await dienste.bitbucket(http, args)
    if name == "tuya":
        return await dienste.tuya(http, args)
    if name == "video_analyse":
        return await dienste.twelvelabs(http, args)
    if name == "sftp":
        return await asyncio.to_thread(dienste.sftp, args)
    if name == "smart_home":
        return await _smart_home(session, args)
    if name == "kalender_notizen":
        if args.operation == "write":
            kalender.notiz(args.date, args.text)
            await session.send("studio_refresh_hint")
            return "Notiz gespeichert." if args.text else "Notiz gelöscht."
        return kalender.notizen_text() or "Keine Kalender-Notizen in den nächsten zwei Wochen."
    return "Unbekanntes Werkzeug."


async def _smart_home(session, args):
    from . import smarthome

    if args.operation == "scene":
        name, ok, fehler = await smarthome.szene_aktivieren(args.target)
        return f"Szene „{name}“ aktiviert ({ok} Geräte" + (f", {fehler} nicht erreichbar)." if fehler else ").")
    liste = await smarthome.alle_geraete(neu=True)
    if not liste:
        return "Es ist noch kein Smart-Home-Gerät eingerichtet. Der Nutzer kann das unter Automatik › Smart Home tun."
    if args.operation == "list":
        zeilen = [f"- {g['name']} ({g['raum']}, {smarthome.NAMEN[g['anbieter']]}): "
                  + ("nicht erreichbar" if not g["erreichbar"] else ("an" if g["an"] else "aus" if g["an"] is False else "?"))
                  + (f", {g['helligkeit']} %" if g["an"] and g["helligkeit"] is not None else "") for g in liste]
        szenen = ", ".join(s["name"] for s in smarthome.konfig()["szenen"]) or "keine"
        return "Geräte:\n" + "\n".join(zeilen) + f"\nSzenen: {szenen}"
    if args.operation == "all_off":
        ziele = [g for g in liste if g["erreichbar"]]
        werte = {"an": False}
    else:
        ziele = smarthome.ziel_finden(args.target, liste)
        werte = smarthome.aenderung_aus_text(args.on, args.brightness, args.color, args.kelvin)
        if args.color and not ({"farbe", "farbtemp"} & werte.keys()):
            return f"Die Farbe „{args.color}“ kenne ich nicht."
        if not werte:
            werte = {"an": True}
    if not ziele:
        return f"Kein Gerät passt zu „{args.target}“. Vorhanden: " + ", ".join(f"{g['name']} ({g['raum']})" for g in liste[:30])
    ergebnisse = await asyncio.gather(*(smarthome.setzen(g["id"], werte) for g in ziele), return_exceptions=True)
    fehler = [g["name"] for g, e in zip(ziele, ergebnisse) if isinstance(e, Exception)]
    await session.send("wz", bereich="smarthome", geraete=await smarthome.alle_geraete(neu=True))
    erledigt = ", ".join(g["name"] for g, e in zip(ziele, ergebnisse) if not isinstance(e, Exception))
    return (f"Erledigt: {erledigt}." if erledigt else "") + (f" Nicht erreichbar: {', '.join(fehler)}." if fehler else "")
