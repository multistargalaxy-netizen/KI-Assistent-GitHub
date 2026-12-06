"""Missionsplaner: zerlegt einen Auftrag in Schritte und arbeitet sie nacheinander mit allen Werkzeugen ab."""

import asyncio
import json
from contextlib import suppress
import logging
import re

LOGGER = logging.getLogger(__name__)
MAX_STEPS = 6


async def make_plan(session, goal, model):
    result = await session.brain.complete(
        session.brain_mode, model=model, external_text=None, report=session.brain_report, temperature=0.2,
        messages=[
            {"role": "system", "content": (
                "Du bist der Missionsplaner von J.A.R.V.I.S. Zerlege den Auftrag in 2 bis 6 konkrete, nacheinander "
                "ausführbare Schritte auf Deutsch. Jeder Schritt ist ein kurzer Befehl, den JARVIS mit seinen "
                "Werkzeugen (Internetsuche, Dateien, Programme, Python-Code, Termine, Wikipedia usw.) erledigen kann. "
                "Antworte ausschließlich mit einer JSON-Liste von Strings, ohne weiteren Text.")},
            {"role": "user", "content": goal},
        ])
    text = result.choices[0].message.content or ""
    match = re.search(r"\[.*\]", text, re.S)
    steps = []
    if match:
        try:
            steps = [str(item).strip() for item in json.loads(match.group(0)) if str(item).strip()]
        except ValueError:
            steps = []
    if not steps:
        steps = [line.strip(" -*0123456789.)\t") for line in text.splitlines() if len(line.strip()) > 3]
    return [step[:300] for step in steps[:MAX_STEPS]] or [goal[:300]]


class Mission:
    def __init__(self, session, goal):
        self.session = session
        self.goal = goal.strip()[:1500]
        self.steps = []
        self.phase = "planning"
        self.cancelled = False
        self.summary = ""

    def state(self):
        return {"goal": self.goal, "phase": self.phase, "steps": self.steps, "summary": self.summary}

    async def publish(self):
        await self.session.send("studio_mission", **self.state())

    async def run(self, model):
        session = self.session
        await self.publish()
        try:
            plan = await make_plan(session, self.goal, model)
            self.steps = [{"text": text, "status": "waiting", "result": ""} for text in plan]
            self.phase = "running"
            await self.publish()
            done = []
            for index, step in enumerate(self.steps):
                if self.cancelled:
                    step["status"] = "skipped"
                    continue
                step["status"] = "running"
                await self.publish()
                context = "\n".join(f"- Schritt {number + 1}: {item['text']} → {item['result'][:400]}"
                                    for number, item in enumerate(done))
                prompt = (f"Mission: {self.goal}\n"
                          + (f"Bisherige Ergebnisse:\n{context}\n" if context else "")
                          + f"Erledige jetzt nur Schritt {index + 1} von {len(self.steps)}: {step['text']}\n"
                            "Nutze dafür die passenden Werkzeuge und berichte danach kurz das Ergebnis.")
                answer = await session.chat(prompt)
                step["result"] = (answer or "").strip()[:1500]
                step["status"] = "done" if answer and not answer.startswith("Sir, bei der Verarbeitung") else "failed"
                done.append(step)
                await self.publish()
            if self.cancelled:
                self.phase = "cancelled"
                self.summary = "Mission abgebrochen."
            else:
                self.phase = "summarizing"
                await self.publish()
                summary = "\n".join(f"{number + 1}. {item['text']}: {item['result'][:500]}" for number, item in enumerate(done))
                self.summary = await session.chat(
                    f"Die Mission „{self.goal}“ ist abgeschlossen. Hier sind die Ergebnisse der Schritte:\n{summary}\n"
                    "Fasse das Gesamtergebnis für den Nutzer kurz und klar zusammen. Nutze keine Werkzeuge.")
                self.phase = "done"
        except asyncio.CancelledError:
            # Hart abgebrochen (z. B. Not-Halt): Status trotzdem auf „abgebrochen“ setzen, sonst blockiert er den nächsten Start.
            self.cancelled = True
            self.phase = "cancelled"
            self.summary = "Mission abgebrochen."
            with suppress(Exception):
                await asyncio.shield(self.publish())
            raise
        except Exception as error:
            LOGGER.exception("Mission fehlgeschlagen")
            self.phase = "failed"
            self.summary = f"Die Mission ist fehlgeschlagen: {error}"
        await self.publish()
        return self.summary
