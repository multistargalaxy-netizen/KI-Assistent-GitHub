import asyncio
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from runtime_config import configure

from .mail import MailClient, address
from .schemas import Agenda, Timer
from .store import Store

ROOT = Path(__file__).resolve().parents[2]
LOGGER = logging.getLogger("uvicorn.error")
BRIEFING = re.compile(r"^(?:(?:bitte|jarvis)[, ]+\s*)?(?:morgen[\s-]*briefing|morning briefing|guten morgen|good morning)\s*[.!?]?$", re.I)
SPOKEN_NUMBERS = {
    "ein": 1, "eine": 1, "einen": 1, "eins": 1, "zwei": 2, "drei": 3, "vier": 4,
    "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10, "elf": 11,
    "zwölf": 12, "fünfzehn": 15, "zwanzig": 20, "fünfundzwanzig": 25, "dreißig": 30, "sechzig": 60,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30,
}
DURATION = r"(\d{1,6}|" + "|".join(SPOKEN_NUMBERS) + r")\s*(sekunden?|minutes?|minuten?|stunden?|seconds?|hours?)"
REMINDER = re.compile(r"^(?:bitte\s+)?erinnere mich in\s+" + DURATION + r"\s+(?:an\s+)?(.+)$", re.I)
TIMER = re.compile(r"^(?:bitte\s+)?(?:starte|stell[e]?)\s+(?:einen?\s+)?timer\s+(?:auf|für|über)\s+" + DURATION + r"(?:\s+(?:für|namens)\s+(.+))?$", re.I)
ENGLISH_TIMER = re.compile(r"^(?:please\s+)?(?:set|start)\s+(?:a\s+)?timer\s+for\s+" + DURATION + r"(?:\s+(?:for|called)\s+(.+))?$", re.I)
CORRECTION = re.compile(
    r"(?:(?:warte|stopp|stop|wait|actually|nein)\b[\s,.!—-]*)?"
    r"(?:(?:mach[e]?|änder[e]?|stell[e]?|make|change)\s+(?:ihn\s+|es\s+|das\s+|"
    r"den timer\s+|it\s+)?(?:auf\s+|to\s+)?|(?:auf|to)\s+)?"
    + DURATION + r"(?:\s+(?:draus|daraus|stattdessen|instead|bitte))?", re.I,
)
REVISION = re.compile(r"[.!?,—]\s*(?=(?:warte|stopp|wait|actually|nein)\b)", re.I)
ROUTINE = re.compile(r"^(?:jarvis[,. ]+)?(gute nacht|good night|fokusmodus|focus mode)[.!]?$", re.I)


def duration(count, unit):
    count = int(count) if count.isdecimal() else SPOKEN_NUMBERS[count.casefold()]
    scale = 3600 if unit.casefold().startswith(("stund", "hour")) else 60 if unit.casefold().startswith("minut") else 1
    seconds = count * scale
    if not 1 <= seconds <= 604800:
        raise ValueError("Ein Timer muss zwischen einer Sekunde und sieben Tagen liegen.")
    return seconds


def timer_correction(prompt):
    phrase = re.sub(r"^(?:hey\s+)?jarvis\b[, ]*", "", prompt.strip(), flags=re.I)
    phrase = phrase.rstrip(".!? ")
    match = CORRECTION.fullmatch(phrase)
    if not match or match[1].casefold() == phrase.split()[0].casefold() and not re.search(
        r"\b(?:draus|daraus|stattdessen|instead)\b", phrase, re.I
    ):
        return None
    return duration(*match.groups())


def quick_timer(prompt):
    start, *revision = REVISION.split(prompt.strip(), maxsplit=1)
    start = re.sub(r"^(?:hey\s+)?jarvis\b[, ]*", "", start.strip(), flags=re.I).rstrip(".!? ")
    reminder = REMINDER.fullmatch(start)
    match = reminder or TIMER.fullmatch(start) or ENGLISH_TIMER.fullmatch(start)
    if not match:
        return None
    count, unit, label = match.groups()
    seconds = timer_correction(revision[0]) if revision else duration(count, unit)
    if seconds is None:
        return None
    return seconds, (label or "Timer").strip()[:180], "reminder" if reminder else "timer"


def weather_label(code):
    if code == 0:
        return "klar"
    if code in {1, 2, 3}:
        return "wolkig"
    if code in {45, 48}:
        return "Nebel"
    if code in {71, 73, 75, 77, 85, 86}:
        return "Schnee"
    if code >= 95:
        return "Gewitter"
    return "Niederschlag"


class AssistantService:
    def __init__(self, http, voice, telemetry, config=None, path=None):
        self.http = http
        self.voice = voice
        self.telemetry = telemetry
        self.config = configure() if config is None else config
        try:
            self.zone = ZoneInfo(self.config.get("JARVIS_TIMEZONE", "Europe/Berlin"))
        except (ValueError, ZoneInfoNotFoundError):
            LOGGER.warning("Ungültige JARVIS_TIMEZONE, verwende Europe/Berlin.")
            self.zone = ZoneInfo("Europe/Berlin")
        db = self.config.get("JARVIS_ASSISTANT_DB")
        self.store = Store(path or (Path(db).expanduser().resolve() if db else ROOT / ".runtime/assistant.sqlite3"))
        self.mail = MailClient(self.config)
        self.accounts = {"default": self.mail}
        for alias in self.config.get("JARVIS_MAIL_ACCOUNTS", "").casefold().split(","):
            alias = alias.strip()
            if alias == "default" or not re.fullmatch(r"[a-z0-9_]{1,24}", alias):
                continue
            prefix = f"JARVIS_MAIL_{alias.upper()}_"
            settings = {}
            for key, value in self.config.items():
                if key.startswith(prefix):
                    suffix = key.removeprefix(prefix)
                    settings["JARVIS_" + ("MAIL_" if suffix in {"USER", "PASSWORD", "FROM"} else "") + suffix] = value
            self.accounts[alias] = MailClient(settings)
        self.default_account = ("default" if self.config.get("JARVIS_IMAP_HOST") or self.config.get("JARVIS_SMTP_HOST")
                                else next((alias for alias in self.accounts if alias != "default"), "default"))
        self.sessions = {}
        self.scheduler = None
        self.active_jobs = set()

    def start(self):
        self.scheduler = AsyncIOScheduler(timezone=self.zone, job_defaults={"coalesce": True, "max_instances": 1})
        self.scheduler.add_job(self.run_job, "interval", args=[self.tick], seconds=1, id="notices",
                               next_run_time=datetime.now(self.zone))
        value = self.config.get("JARVIS_BRIEFING_TIME", "07:30")
        if value.casefold() != "off":
            try:
                if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                    raise ValueError(value)
                hour, minute = map(int, value.split(":"))
                self.scheduler.add_job(self.run_job, "cron", args=[self.scheduled_briefing], hour=hour, minute=minute,
                                       id="morning_briefing", misfire_grace_time=2700)
            except ValueError:
                LOGGER.warning("Ungültige JARVIS_BRIEFING_TIME. Verwende HH:MM oder off.")
        self.scheduler.start()

    async def close(self):
        if self.scheduler and self.scheduler.running:
            self.scheduler.pause()
            # Let any jobs already queued by the scheduler register themselves.
            await asyncio.sleep(0)
            if self.active_jobs:
                await asyncio.wait(self.active_jobs, timeout=9)
            self.scheduler.shutdown(wait=False)
            await asyncio.sleep(0)

    async def run_job(self, job):
        task = asyncio.current_task()
        self.active_jobs.add(task)
        try:
            await job()
        finally:
            self.active_jobs.discard(task)

    async def send_state(self, session, state=None):
        values = state if state is not None else await asyncio.to_thread(self.store.snapshot)
        await session.send("assistant_state", **values, timezone=self.zone.key)

    async def publish(self):
        state = await asyncio.to_thread(self.store.snapshot)
        await asyncio.gather(*(asyncio.wait_for(self.send_state(session, state), timeout=3) for session in tuple(self.sessions)),
                             return_exceptions=True)

    def announce(self, text):
        if self.config.get("JARVIS_ROUTINE_SPEECH", "on").casefold() == "off":
            return
        owner = self.voice.owner
        session = owner if owner in self.sessions else next(reversed(self.sessions), None)
        self.voice.announce(session, text, "de")

    async def emit_notices(self):
        fresh = await asyncio.to_thread(self.store.unspoken)
        if fresh:
            self.announce("\n".join(f"{item['title']}. {item['text']}" for item in fresh[-8:]))
            await self.publish()

    async def tick(self):
        await asyncio.to_thread(self.store.due, int(time.time()))
        await self.emit_notices()

    async def scheduled_briefing(self):
        # Not-Halt: geplantes Briefing auslassen. Timer und Erinnerungen, die der Nutzer selbst gestellt hat, bleiben hörbar.
        try:
            from jarvis.routinen import nothalt_aktiv

            if nothalt_aktiv():
                return
        except ImportError:
            pass
        now = datetime.now(self.zone)
        text = await self.briefing()
        try:  # Not-Halt kann während des Zusammenstellens ausgelöst worden sein
            from jarvis.routinen import nothalt_aktiv

            if nothalt_aktiv():
                return
        except ImportError:
            pass
        if await asyncio.to_thread(self.store.brief, int(now.timestamp()), now.date().isoformat(), text):
            await self.emit_notices()

    async def forecast(self):
        try:
            lat = float(self.config["JARVIS_WEATHER_LAT"])
            lon = float(self.config["JARVIS_WEATHER_LON"])
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError()
        except (KeyError, ValueError):
            return "Wetter: Standort noch nicht konfiguriert."
        try:
            response = await self.http.get("https://api.open-meteo.com/v1/forecast", timeout=5, params={
                "latitude": lat, "longitude": lon, "current": "temperature_2m,weather_code", "timezone": self.zone.key,
            })
            response.raise_for_status()
            current = response.json()["current"]
            here = self.config.get("JARVIS_WEATHER_LABEL", "am konfigurierten Standort")
            return f"Wetter {here}: {float(current['temperature_2m']):g} Grad, {weather_label(int(current['weather_code']))}."
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return "Wetter: aktuell nicht abrufbar."

    async def briefing(self):
        now = datetime.now(self.zone)
        items = await asyncio.to_thread(self.store.items)
        upcoming = [item for item in items if item["kind"] == "event" and item["due"] >= int(now.timestamp())][:4]
        tasks = sorted((item for item in items if item["kind"] == "task"),
                       key=lambda item: (-item["priority"], item["due"] or 2**63, item["id"]))[:4]
        metrics = self.telemetry()
        gpu = next(iter(metrics.get("gpus", [])), None)
        status = f"System: CPU {metrics['cpu']:.0f} Prozent, RAM {metrics['ram']['percent']:.0f} Prozent."
        if gpu and gpu.get("percent") is not None:
            status += f" GPU {gpu['percent']:.0f} Prozent."
        appointments = "\n".join(f"{datetime.fromtimestamp(item['due'], self.zone):%d.%m. %H:%M}: {item['title']}" for item in upcoming)
        return "\n".join([f"Guten Morgen, Sir. Es ist {now:%H:%M} Uhr.", await self.forecast(),
                           "Anstehende Termine:\n" + appointments if appointments else "Keine anstehenden Termine.",
                           status, "Wichtigste Aufgaben:\n" + "\n".join(item["title"] for item in tasks) if tasks else "Keine offenen Aufgaben."])

    def due_time(self, raw):
        if not raw:
            return None
        if not re.search(r"[T ]\d{2}:\d{2}", raw):
            raise ValueError("Bitte Datum und Uhrzeit im ISO-Format angeben.")
        value = datetime.fromisoformat(raw)
        if value.tzinfo is None:
            local = value.replace(tzinfo=self.zone)
            if value.replace(tzinfo=self.zone, fold=1).utcoffset() != local.utcoffset():
                raise ValueError("Diese Uhrzeit ist beim Zeitwechsel mehrdeutig oder ungültig. Bitte einen UTC-Offset angeben.")
            value = local
        return int(value.timestamp())

    async def add_timer(self, seconds, title, kind="timer"):
        item = await asyncio.to_thread(self.store.insert, kind, title, int(time.time()) + seconds)
        await self.publish()
        return item

    async def reschedule_timer(self, item, seconds):
        now = int(time.time())
        title = await asyncio.to_thread(self.store.reschedule_timer, item, now, now + seconds)
        await self.publish()
        return title

    async def manage(self, args):
        if isinstance(args, Agenda):
            if args.operation == "add":
                due = self.due_time(args.due)
                if not args.kind or not args.title or not args.title.strip() or (args.kind == "event" and due is None):
                    raise ValueError("Titel und Typ sind erforderlich. Termine brauchen eine Uhrzeit.")
                result = await asyncio.to_thread(self.store.insert, args.kind, args.title.strip(), due, args.priority)
            elif args.operation in {"finish", "cancel"}:
                kinds = {"task"} if args.operation == "finish" else {"task", "event"}
                await asyncio.to_thread(self.store.change, args.id, kinds, "done" if args.operation == "finish" else "cancelled")
                result = args.id
            else:
                items = await asyncio.to_thread(self.store.items)
                selected = [item for item in items if item["kind"] in {"task", "event"} and (not args.kind or item["kind"] == args.kind)]
                return [{**item, "local_due": datetime.fromtimestamp(item["due"], self.zone).isoformat(timespec="minutes") if item["due"] else None}
                        for item in selected[:40]]
        elif isinstance(args, Timer):
            if args.operation == "list":
                now = int(time.time())
                active = [item for item in await asyncio.to_thread(self.store.items) if item["kind"] in {"timer", "reminder"}]
                return [{**item, "remaining_seconds": max(0, item["due"] - now)} for item in active[:40]]
            if args.operation in {"start", "remind"}:
                if args.seconds is None:
                    raise ValueError("Timerdauer in Sekunden erforderlich.")
                return {"id": await self.add_timer(args.seconds, (args.title or "").strip() or "Timer",
                                                   "reminder" if args.operation == "remind" else "timer")}
            await asyncio.to_thread(self.store.change, args.id, {"timer", "reminder"}, "cancelled")
            result = args.id
        await self.publish()
        return {"id": result, "status": "Gespeichert."}

    def create_draft(self, args):
        if not args.recipients or not args.subject or not args.subject.strip() or "\n" in args.subject or "\r" in args.subject or not args.body:
            raise ValueError("Empfänger, einzeiliger Betreff und Nachrichtentext sind erforderlich.")
        recipients = list(dict.fromkeys(address(value) for value in args.recipients))
        account, _ = self.account(args.account)
        return {"id": self.store.draft(recipients, args.subject.strip(), args.body, account), "status": "Lokal als Entwurf gespeichert."}

    def account(self, alias=None):
        selected = alias.casefold() if alias else self.default_account
        if selected not in self.accounts:
            raise ValueError("Unbekanntes E-Mail-Konto. Die verfügbaren Konten mit accounts anzeigen.")
        return selected, self.accounts[selected]

    def prepare_mail(self, identifier):
        drafts = self.store.drafts(identifier) if identifier else []
        if not drafts or drafts[0]["state"] != "draft":
            raise ValueError("Ein versandbereiter Entwurf mit gültiger ID ist erforderlich.")
        draft = drafts[0]
        _, mail = self.account(draft["account"])
        mail.credentials("SMTP")
        return draft, mail.identity()

    def deliver_mail(self, draft):
        self.store.claim(draft)
        try:
            _, mail = self.account(draft["account"])
            rejected = mail.send(draft)
        except Exception as error:
            self.store.mail_state(draft["id"], "uncertain")
            raise RuntimeError("SMTP-Versand nicht bestätigt. Prüfe das Postfach vor einem weiteren Versuch.") from error
        self.store.mail_state(draft["id"], "partial" if rejected else "sent")
        if rejected:
            return {"status": "Teilweise angenommen. Abgewiesen:", "recipients": rejected}
        return {"status": "Vom SMTP-Server angenommen.", "id": draft["id"]}
