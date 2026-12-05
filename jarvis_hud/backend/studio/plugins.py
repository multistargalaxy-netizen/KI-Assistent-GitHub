"""Zusätzliche Werkzeuge (wie die PyGPT-Plugins) für das Modell."""

import asyncio
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .extras import IMAGES, KNOWLEDGE, SCHEDULER, SECRETS_STORE


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PythonCode(Args):
    code: str = Field(min_length=1, max_length=20000, description="Vollständiger Python-Code. Ergebnisse mit print() ausgeben.")


class Wikipedia(Args):
    query: str = Field(min_length=1, max_length=200, description="Suchbegriff oder Artikelname")
    language: Literal["de", "en"] = "de"


class YouTubeTranscript(Args):
    url: str = Field(min_length=5, max_length=300, description="YouTube-Link oder Video-ID")


class GitHub(Args):
    operation: Literal["repos", "issues", "create_issue"]
    repo: str = Field(default="", max_length=140, description="besitzer/repo, für issues und create_issue")
    title: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=4000)


class Slack(Args):
    text: str = Field(min_length=1, max_length=3000)


class Schedule(Args):
    operation: Literal["create", "list", "delete"]
    prompt: str = Field(default="", max_length=2000, description="Was JARVIS zum Zeitpunkt tun oder sagen soll")
    at: str = Field(default="", max_length=40, description="Zeitpunkt als ISO-8601, z. B. 2026-12-04T08:00")
    interval_minutes: int = Field(default=0, ge=0, le=44640, description="Wiederholung in Minuten, 0 = einmalig")
    id: str = Field(default="", max_length=20)


class KnowledgeSearch(Args):
    query: str = Field(min_length=1, max_length=300)
    collection: str = Field(default="", max_length=80, description="Name der Sammlung, leer = alle")


class ImageGenerate(Args):
    prompt: str = Field(min_length=1, max_length=1500, description="Ausführliche Bildbeschreibung, am besten auf Englisch")
    size: Literal["1024x1024", "1024x1536", "1536x1024"] = "1024x1024"


class SerialPort(Args):
    operation: Literal["list", "send"]
    port: str = Field(default="", max_length=20, description="z. B. COM3")
    baud: int = Field(default=9600, ge=300, le=2000000)
    text: str = Field(default="", max_length=1000, description="Zu sendender Text (eine Zeile)")


class Maps(Args):
    operation: Literal["search", "route"]
    place: str = Field(default="", max_length=200, description="Ort oder Adresse für search, Startpunkt für route")
    destination: str = Field(default="", max_length=200, description="Ziel für route")


class Wolfram(Args):
    question: str = Field(min_length=1, max_length=300, description="Frage auf Englisch, z. B. 'distance earth moon'")


class OnlineCalendar(Args):
    days: int = Field(default=7, ge=1, le=60)


class SshCommand(Args):
    host: str = Field(min_length=1, max_length=120, description="Host aus der SSH-Konfiguration oder benutzer@server")
    command: str = Field(min_length=1, max_length=2000)


class ConversationSearch(Args):
    query: str = Field(min_length=2, max_length=200, description="Wonach in früheren Gesprächen gesucht werden soll")


PLUGINS = {
    "python_code": (PythonCode, "Python-Code lokal ausführen (Rechnen, Datenanalyse, Dateien umwandeln). Nur nach Freigabe. Ausgabe mit print()."),
    "wikipedia": (Wikipedia, "Wikipedia-Artikel suchen und Zusammenfassung lesen."),
    "youtube_transcript": (YouTubeTranscript, "Untertitel/Transkript eines YouTube-Videos holen, um es zusammenzufassen."),
    "github": (GitHub, "GitHub: eigene Repositories auflisten, Issues lesen oder nach Freigabe ein Issue anlegen. Braucht GitHub-Zugang."),
    "slack_message": (Slack, "Nachricht nach Freigabe an den hinterlegten Slack-Kanal (Webhook) senden."),
    "scheduled_task": (Schedule, "Geplante Aufgaben: zu einem Zeitpunkt oder regelmäßig etwas tun lassen (create), anzeigen (list), löschen (delete)."),
    "knowledge_search": (KnowledgeSearch, "Im Wissensarchiv (eigene Dokumentsammlungen) nach Textstellen suchen."),
    "serial_port": (SerialPort, "Serielle Geräte (Arduino usw.): COM-Ports auflisten (list) oder nach Freigabe eine Zeile senden und die Antwort lesen (send)."),
    "maps": (Maps, "OpenStreetMap: Ort/Adresse suchen (search) oder Fahrstrecke und Fahrzeit zwischen zwei Orten berechnen (route)."),
    "wolfram_alpha": (Wolfram, "Wolfram Alpha für exakte Fakten, Mathe, Physik und Einheiten. Braucht Wolfram-Zugang."),
    "online_calendar": (OnlineCalendar, "Termine aus dem Online-Kalender (z. B. Google-Kalender per privater iCal-Adresse) der nächsten Tage lesen."),
    "ssh_command": (SshCommand, "Einen Befehl nach Freigabe per SSH auf einem eigenen Server ausführen (Windows-OpenSSH, Schlüssel-Login)."),
    "conversation_search": (ConversationSearch, "In früheren Gesprächen (Logbuch) nachschlagen, z. B. was der Nutzer letzte Woche über ein Thema gesagt hat."),
    "generate_image": (ImageGenerate, "Ein Bild erzeugen (lokales Stable Diffusion oder OpenAI, je nach Zugängen) und in der Bildschmiede anzeigen."),
}
APPROVAL = {"serial_port:send", "ssh_command", "python_code", "github:create_issue", "slack_message", "scheduled_task:create", "scheduled_task:delete"}


def needs_approval(name, args):
    if name in _WZ:
        return _wz_freigabe(name, args)
    operation = getattr(args, "operation", None)
    return name in APPROVAL or f"{name}:{operation}" in APPROVAL


def _run_python(code):
    with tempfile.TemporaryDirectory(prefix="jarvis-code-") as folder:
        script = os.path.join(folder, "skript.py")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(code)
        executable = sys.executable.replace("pythonw.exe", "python.exe")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            done = subprocess.run([executable, "-I", script], cwd=folder, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60, creationflags=flags,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return "Abgebrochen: Der Code lief länger als 60 Sekunden."
        output = (done.stdout or "")[-6000:]
        errors = (done.stderr or "")[-3000:]
        return json.dumps({"exit_code": done.returncode, "ausgabe": output, "fehler": errors}, ensure_ascii=False)


async def _wikipedia(http, args):
    base = f"https://{args.language}.wikipedia.org"
    search = await http.get(f"{base}/w/api.php", params={"action": "opensearch", "search": args.query, "limit": 3,
                                                         "namespace": 0, "format": "json"}, timeout=20,
                            headers={"User-Agent": "JARVIS-Desktop/1.0"})
    titles = search.json()[1] if search.status_code == 200 else []
    if not titles:
        return "Kein passender Wikipedia-Artikel gefunden."
    title = titles[0]
    summary = await http.get(f"{base}/api/rest_v1/page/summary/{title.replace(' ', '_')}", timeout=20,
                             headers={"User-Agent": "JARVIS-Desktop/1.0"})
    data = summary.json() if summary.status_code == 200 else {}
    return json.dumps({"titel": title, "zusammenfassung": data.get("extract", "")[:4000],
                       "link": data.get("content_urls", {}).get("desktop", {}).get("page", f"{base}/wiki/{title}"),
                       "weitere": titles[1:]}, ensure_ascii=False)


async def _youtube(http, args):
    match = re.search(r"(?:v=|youtu\.be/|shorts/|^)([\w-]{11})", args.url.strip())
    if not match:
        return "Keine gültige YouTube-Adresse."
    video = match.group(1)
    page = await http.get(f"https://www.youtube.com/watch?v={video}", timeout=30,
                          headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "de,en;q=0.8"})
    tracks = re.search(r'"captionTracks":(\[.*?\])', page.text)
    if not tracks:
        return "Für dieses Video sind keine Untertitel verfügbar."
    entries = json.loads(tracks.group(1).replace("\\u0026", "&"))
    entry = next((item for item in entries if item.get("languageCode", "").startswith("de")), None) or entries[0]
    xml = await http.get(entry["baseUrl"], timeout=30)
    lines = [html.unescape(re.sub(r"<[^>]+>", "", part)) for part in re.findall(r"<text[^>]*>(.*?)</text>", xml.text, re.S)]
    text = " ".join(line.strip() for line in lines if line.strip())
    title = re.search(r"<title>(.*?)</title>", page.text)
    return json.dumps({"video": video, "titel": html.unescape(title.group(1)) if title else "",
                       "sprache": entry.get("languageCode"), "transkript": text[:12000]}, ensure_ascii=False)


async def _github(http, args):
    token = SECRETS_STORE.load().get("GITHUB_TOKEN")
    if not token:
        return "Kein GitHub-Zugang hinterlegt. Unter Kommandozentrale → Zugänge eintragen."
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "JARVIS"}
    if args.operation == "repos":
        response = await http.get("https://api.github.com/user/repos", params={"per_page": 30, "sort": "updated"},
                                  headers=headers, timeout=20)
        return json.dumps([{"name": item["full_name"], "beschreibung": item.get("description"),
                            "privat": item["private"]} for item in response.json()], ensure_ascii=False)[:6000]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        return "Bitte das Repository als besitzer/name angeben."
    if args.operation == "issues":
        response = await http.get(f"https://api.github.com/repos/{args.repo}/issues", params={"per_page": 20},
                                  headers=headers, timeout=20)
        return json.dumps([{"nummer": item["number"], "titel": item["title"], "status": item["state"]}
                           for item in response.json()], ensure_ascii=False)[:6000]
    response = await http.post(f"https://api.github.com/repos/{args.repo}/issues", headers=headers, timeout=20,
                               json={"title": args.title or "Neues Issue", "body": args.body})
    return f"Issue angelegt: {response.json().get('html_url', response.status_code)}"


def _powershell(script, env):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=30, creationflags=flags,
                          env={**os.environ, **env}, stdin=subprocess.DEVNULL)
    return (done.stdout or done.stderr or "").strip()[:4000]


def _serial(args):
    if args.operation == "list":
        ports = _powershell("[System.IO.Ports.SerialPort]::GetPortNames() -join ', '", {})
        return f"Verfügbare Ports: {ports}" if ports else "Keine seriellen Ports gefunden."
    if not re.fullmatch(r"COM\d{1,3}", args.port.upper()):
        return "Bitte einen Port wie COM3 angeben."
    script = ("$p = New-Object System.IO.Ports.SerialPort $env:J_PORT, ([int]$env:J_BAUD); $p.ReadTimeout = 2500; "
              "$p.Open(); $p.WriteLine($env:J_TEXT); Start-Sleep -Milliseconds 400; "
              "try { $p.ReadExisting() } finally { $p.Close() }")
    answer = _powershell(script, {"J_PORT": args.port.upper(), "J_BAUD": str(args.baud), "J_TEXT": args.text})
    return f"Gesendet an {args.port.upper()}. Antwort: {answer or '(keine)'}"


def _ssh(args):
    if not re.fullmatch(r"[\w.@-]+", args.host):
        return "Ungültiger Hostname."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", args.host, args.command],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                              creationflags=flags, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return "Windows-OpenSSH (ssh.exe) ist nicht installiert."
    except subprocess.TimeoutExpired:
        return "SSH-Befehl nach 60 Sekunden abgebrochen."
    return json.dumps({"exit_code": done.returncode, "ausgabe": done.stdout[-5000:], "fehler": done.stderr[-2000:]},
                      ensure_ascii=False)


def _ics_events(text, days):
    from datetime import datetime, timedelta, timezone

    events = []
    now = datetime.now(timezone.utc)
    until = now + timedelta(days=days)
    unfolded = re.sub(r"\r?\n[ \t]", "", text)
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", unfolded, re.S):
        fields = {}
        for line in block.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key.split(";")[0]] = (value, key)
        start = fields.get("DTSTART")
        if not start:
            continue
        value, key = start
        try:
            if "T" in value:
                moment = datetime.strptime(value.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
                moment = moment.replace(tzinfo=timezone.utc) if value.endswith("Z") else moment.astimezone()
            else:
                moment = datetime.strptime(value[:8], "%Y%m%d").astimezone()
        except ValueError:
            continue
        if now - timedelta(hours=2) <= moment <= until or "RRULE" in fields:
            events.append({"start": moment.astimezone().isoformat(timespec="minutes"),
                           "titel": fields.get("SUMMARY", ("", ""))[0].replace("\\,", ","),
                           "ort": fields.get("LOCATION", ("", ""))[0].replace("\\,", ","),
                           "wiederkehrend": "RRULE" in fields})
    events.sort(key=lambda item: item["start"])
    return events[:40]


_HTTP = None


def _client():
    global _HTTP
    if _HTTP is None or _HTTP.is_closed:
        import httpx

        _HTTP = httpx.AsyncClient(follow_redirects=True, timeout=httpx.Timeout(60, connect=10))
    return _HTTP


async def run_plugin(session, name, args):
    http = _client()
    try:
        if name in _WZ:
            return await _wz_ausfuehren(session, name, args, http)
        if name == "python_code":
            # Python läuft – wenn eingeschaltet – im Sandkasten (Werkzeuge › Terminal)
            from werkzeuge.terminal import python_als_werkzeug

            return await asyncio.to_thread(python_als_werkzeug, args.code)
        if name == "wikipedia":
            return await _wikipedia(http, args)
        if name == "youtube_transcript":
            return await _youtube(http, args)
        if name == "github":
            return await _github(http, args)
        if name == "slack_message":
            hook = SECRETS_STORE.load().get("SLACK_WEBHOOK_URL")
            if not hook:
                return "Kein Slack-Webhook hinterlegt. Unter Kommandozentrale → Zugänge eintragen."
            response = await http.post(hook, json={"text": args.text}, timeout=20)
            return "Nachricht gesendet." if response.status_code < 300 else f"Slack meldet {response.status_code}."
        if name == "scheduled_task":
            if args.operation == "list":
                return json.dumps(SCHEDULER.load(), ensure_ascii=False)[:6000]
            if args.operation == "delete":
                SCHEDULER.delete(args.id)
                await session.send("studio_refresh_hint")
                return "Geplante Aufgabe gelöscht."
            item = SCHEDULER.create(args.prompt, args.at or None, args.interval_minutes or None)
            await session.send("studio_refresh_hint")
            return f"Geplant: „{item['title']}“ am {item['due']}" + (f", alle {item['interval']} Minuten" if item["interval"] else "")
        if name == "knowledge_search":
            collection = None
            if args.collection:
                found = [item for item in KNOWLEDGE.collections() if item["name"].casefold() == args.collection.casefold()]
                collection = found[0]["id"] if found else None
            hits = await asyncio.to_thread(KNOWLEDGE.search, args.query, collection, 6)
            return json.dumps(hits, ensure_ascii=False)[:8000] if hits else "Keine passenden Textstellen im Wissensarchiv."
        if name == "serial_port":
            return await asyncio.to_thread(_serial, args)
        if name == "ssh_command":
            return await asyncio.to_thread(_ssh, args)
        if name == "maps":
            headers = {"User-Agent": "JARVIS-Desktop/1.0 (lokaler Assistent)"}

            async def locate(query):
                found = await http.get("https://nominatim.openstreetmap.org/search", headers=headers, timeout=20,
                                       params={"q": query, "format": "json", "limit": 1, "addressdetails": 0})
                items = found.json() if found.status_code == 200 else []
                return items[0] if items else None

            start = await locate(args.place)
            if start is None:
                return f"„{args.place}“ wurde nicht gefunden."
            if args.operation == "search":
                return json.dumps({"ort": start["display_name"], "lat": start["lat"], "lon": start["lon"],
                                   "karte": f"https://www.openstreetmap.org/?mlat={start['lat']}&mlon={start['lon']}#map=15/{start['lat']}/{start['lon']}"},
                                  ensure_ascii=False)
            goal = await locate(args.destination)
            if goal is None:
                return f"„{args.destination}“ wurde nicht gefunden."
            route = await http.get(f"https://router.project-osrm.org/route/v1/driving/{start['lon']},{start['lat']};"
                                   f"{goal['lon']},{goal['lat']}", params={"overview": "false"}, timeout=20)
            data = route.json().get("routes", [{}])[0] if route.status_code == 200 else {}
            if not data:
                return "Keine Route gefunden."
            return json.dumps({"von": start["display_name"], "nach": goal["display_name"],
                               "strecke_km": round(data["distance"] / 1000, 1),
                               "fahrzeit_min": round(data["duration"] / 60)}, ensure_ascii=False)
        if name == "wolfram_alpha":
            key = SECRETS_STORE.load().get("WOLFRAM_APP_ID")
            if not key:
                return "Kein Wolfram-Alpha-Zugang hinterlegt. Unter Kommandozentrale → Zugänge eintragen."
            response = await http.get("https://api.wolframalpha.com/v1/result", params={"appid": key, "i": args.question,
                                      "units": "metric"}, timeout=20)
            return response.text[:2000] if response.status_code == 200 else f"Wolfram Alpha: {response.text[:200]}"
        if name == "online_calendar":
            feeds = [url.strip() for url in SECRETS_STORE.load().get("CALENDAR_ICS_URLS", "").split() if url.strip()]
            if not feeds:
                return "Keine Online-Kalender hinterlegt. Unter Zugänge die private iCal-Adresse eintragen."
            events = []
            for url in feeds[:5]:
                response = await http.get(url, timeout=30)
                if response.status_code == 200:
                    events += _ics_events(response.text, args.days)
            events.sort(key=lambda item: item["start"])
            return json.dumps(events[:40], ensure_ascii=False) if events else "Keine Termine im gewählten Zeitraum."
        if name == "conversation_search":
            from .core import STUDIO

            hits = await asyncio.to_thread(STUDIO.conversations.search_messages, args.query)
            return json.dumps(hits, ensure_ascii=False)[:8000] if hits else "In früheren Gesprächen nichts dazu gefunden."
        if name == "generate_image":
            path, engine = await IMAGES.generate(http, SECRETS_STORE, args.prompt, args.size)
            await session.send("studio_image", name=path.name, prompt=args.prompt, engine=engine)
            await session.send("ui_navigate", tab="studio", section="images")
            return f"Bild erzeugt mit {engine}: {path.name}"
        return "Unbekanntes Werkzeug."
    except ValueError as error:
        return f"Fehler: {error}"
    except Exception as error:
        return f"Das Werkzeug ist fehlgeschlagen: {type(error).__name__}: {str(error)[:300]}"


# Neue Werkzeuge (Agenten, eigene APIs, Online-Dienste, SFTP, Kalender) – siehe backend/werkzeuge
from werkzeuge.modell_werkzeuge import NAMEN as _WZ_NAMEN, WERKZEUGE as _WZ, ausfuehren as _wz_ausfuehren  # noqa: E402
from werkzeuge.modell_werkzeuge import braucht_freigabe as _wz_freigabe  # noqa: E402

PLUGINS.update(_WZ)
from .core import TOOL_LABELS as _LABELS  # noqa: E402

_LABELS.update(_WZ_NAMEN)
