"""Agenten-Baukasten: eigene Agenten mit Rolle, Ziel und festen Schritten – laufen wie Missionen in Solaris."""

import asyncio
from contextlib import suppress
import logging
import sys
import uuid

from studio.planner import Mission, make_plan

from .speicher import in_papierkorb, lesen, schreiben

LOGGER = logging.getLogger(__name__)
MAX_SCHRITTE = 12


def alle():
    return lesen("agenten.json", [])


def speichern(daten):
    name = str(daten.get("name") or "").strip()[:60]
    if not name:
        raise ValueError("Bitte dem Agenten einen Namen geben.")
    schritte = [str(item).strip()[:400] for item in (daten.get("schritte") or []) if str(item).strip()][:MAX_SCHRITTE]
    agent = {"id": str(daten.get("id") or uuid.uuid4().hex[:10]), "name": name,
             "rolle": str(daten.get("rolle") or "").strip()[:2000], "ziel": str(daten.get("ziel") or "").strip()[:1500],
             "schritte": schritte, "werkzeuge": [str(item) for item in (daten.get("werkzeuge") or [])][:40]}
    liste = [item for item in alle() if item["id"] != agent["id"]]
    if any(item["name"].casefold() == name.casefold() for item in liste):
        raise ValueError("Es gibt schon einen Agenten mit diesem Namen.")
    liste.append(agent)
    liste.sort(key=lambda item: item["name"].casefold())
    schreiben("agenten.json", liste)
    return agent


def loeschen(ident):
    for item in alle():
        if item["id"] == ident:
            in_papierkorb("agent", item["name"], item)
    schreiben("agenten.json", [item for item in alle() if item["id"] != ident])


def zurueck(daten):
    liste = alle()
    if any(item["name"].casefold() == daten["name"].casefold() for item in liste):
        daten = {**daten, "name": daten["name"] + " (wiederhergestellt)"}
    liste.append(daten)
    liste.sort(key=lambda item: item["name"].casefold())
    schreiben("agenten.json", liste)


def finden(name_oder_id):
    suche = str(name_oder_id or "").strip().casefold()
    for item in alle():
        if item["id"] == name_oder_id or item["name"].casefold() == suche:
            return item
    return next((item for item in alle() if suche and suche in item["name"].casefold()), None)


class AgentMission(Mission):
    """Wie der Missionsplaner, aber mit Rolle und – falls festgelegt – den eigenen Schritten des Agenten."""

    def __init__(self, session, agent, auftrag):
        self.agent = agent
        self.auftrag = (auftrag or agent["ziel"] or agent["name"]).strip()
        super().__init__(session, f"Agent „{agent['name']}“: {self.auftrag}")

    def vorgabe(self):
        teile = []
        if self.agent["rolle"]:
            teile.append(f"Deine Rolle als Agent „{self.agent['name']}“: {self.agent['rolle']}")
        if self.agent["werkzeuge"]:
            teile.append("Nutze bevorzugt diese Werkzeuge: " + ", ".join(self.agent["werkzeuge"]))
        return "\n".join(teile)

    async def run(self, model):
        session = self.session
        await self.publish()
        try:
            plan = self.agent["schritte"] or await make_plan(session, f"{self.vorgabe()}\nAuftrag: {self.auftrag}", model)
            self.steps = [{"text": text, "status": "waiting", "result": ""} for text in plan]
            self.phase = "running"
            await self.publish()
            fertig = []
            for nummer, schritt in enumerate(self.steps):
                if self.cancelled:
                    schritt["status"] = "skipped"
                    continue
                schritt["status"] = "running"
                await self.publish()
                bisher = "\n".join(f"- Schritt {n + 1}: {item['text']} → {item['result'][:400]}" for n, item in enumerate(fertig))
                antwort = await session.chat(
                    (self.vorgabe() + "\n" if self.vorgabe() else "") + f"Auftrag: {self.auftrag}\n"
                    + (f"Bisherige Ergebnisse:\n{bisher}\n" if bisher else "")
                    + f"Erledige jetzt nur Schritt {nummer + 1} von {len(self.steps)}: {schritt['text']}\n"
                    "Nutze die passenden Werkzeuge und berichte danach kurz das Ergebnis.")
                schritt["result"] = (antwort or "").strip()[:1500]
                schritt["status"] = "done" if antwort else "failed"
                fertig.append(schritt)
                await self.publish()
            if self.cancelled:
                self.phase, self.summary = "cancelled", "Agent abgebrochen."
            else:
                self.phase = "summarizing"
                await self.publish()
                liste = "\n".join(f"{n + 1}. {item['text']}: {item['result'][:500]}" for n, item in enumerate(fertig))
                self.summary = await session.chat(
                    f"Der Agent „{self.agent['name']}“ hat den Auftrag „{self.auftrag}“ erledigt. Ergebnisse:\n{liste}\n"
                    "Fasse das Gesamtergebnis kurz und klar zusammen. Nutze keine Werkzeuge.")
                self.phase = "done"
        except asyncio.CancelledError:
            self.cancelled = True
            self.phase, self.summary = "cancelled", "Agent abgebrochen."
            with suppress(Exception):
                await self.publish()
            raise
        except Exception as fehler:
            LOGGER.exception("Agent fehlgeschlagen")
            self.phase, self.summary = "failed", f"Der Agent ist fehlgeschlagen: {fehler}"
        await self.publish()
        return self.summary


async def starten(session, agent, auftrag=""):
    from jarvis.routinen import NOTHALT_HINWEIS, nothalt_aktiv

    if nothalt_aktiv():
        raise ValueError("Agent nicht gestartet. " + NOTHALT_HINWEIS)
    laufend = getattr(session, "mission", None)
    if laufend is not None and laufend.phase in {"planning", "running", "summarizing"}:
        raise ValueError("Es läuft schon eine Mission oder ein Agent. Bitte warten oder abbrechen.")
    mission = AgentMission(session, agent, auftrag)
    session.mission = mission
    modul = sys.modules.get(type(session).__module__)
    from studio.core import STUDIO

    modell = STUDIO.chat_model or getattr(modul, "MODEL", None)

    async def ablauf():
        while session.chat_job is not None and not session.chat_job.done() and session.chat_job is not asyncio.current_task():
            if mission.cancelled or nothalt_aktiv():
                break
            await asyncio.sleep(0.3)
        if mission.cancelled or nothalt_aktiv():  # Not-Halt kam während des Wartens: gar nicht erst anfangen
            mission.cancelled = True
            mission.phase, mission.summary = "cancelled", "Agent abgebrochen."
            await mission.publish()
            return
        session.chat_job = asyncio.current_task()
        zusammenfassung = await mission.run(modell)
        if zusammenfassung and getattr(session, "desktop", False) and session.voice.security.readout != "silent":
            session.voice.announce(session, zusammenfassung, "de")

    asyncio.create_task(ablauf())
    await session.send("studio_notice", text=f"Agent „{agent['name']}“ läuft im Hintergrund. Fortschritt: Automatik › Missionsplaner.")
