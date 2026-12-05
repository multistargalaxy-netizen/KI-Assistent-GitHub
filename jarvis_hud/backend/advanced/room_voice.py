import asyncio
import json
import logging
import re
from collections import deque
from urllib.parse import urlsplit, urlunsplit

from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from assistant.service import quick_timer

LOG = logging.getLogger("uvicorn.error")
REQUEST = "jarvis_room_command"
RESPONSE = "jarvis_room_answer"
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,80}")


async def room_answer(everyday, text):
    try:
        if timer := quick_timer(text):
            seconds, title, kind = timer
            await everyday.add_timer(seconds, title, kind)
            if kind == "reminder":
                return f"Sir, die Erinnerung ist in {seconds} Sekunden fällig."
            if seconds % 60 == 0:
                minutes = seconds // 60
                return f"Sir, der Timer läuft für {minutes} {'Minute' if minutes == 1 else 'Minuten'}."
            return f"Sir, der Timer läuft für {seconds} {'Sekunde' if seconds == 1 else 'Sekunden'}."
    except ValueError as error:
        return f"Sir, {error}"
    return "Sir, über dieses Raummikrofon kann ich Timer und Erinnerungen starten."


async def subscribe(socket, token):
    async with asyncio.timeout(8):
        if json.loads(await socket.recv()).get("type") != "auth_required":
            raise ValueError("Unerwartete Home-Assistant-Antwort")
        await socket.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await socket.recv()).get("type") != "auth_ok":
            raise ValueError("Home-Assistant-Anmeldung fehlgeschlagen")
        await socket.send(json.dumps({"id": 1, "type": "subscribe_events", "event_type": REQUEST}))
        result = json.loads(await socket.recv())
        if result.get("id") != 1 or not result.get("success"):
            raise ValueError("Home-Assistant-Ereignisse konnten nicht abonniert werden")


async def room_voice(home, everyday):
    parsed = urlsplit(home.url)
    url = urlunsplit(("wss" if parsed.scheme == "https" else "ws", parsed.netloc,
                      parsed.path + "/api/websocket", "", ""))
    recent = deque(maxlen=128)
    while True:
        try:
            async with connect(url, open_timeout=8, close_timeout=2, max_size=65536, proxy=None) as socket:
                await subscribe(socket, home.token)
                async for raw in socket:
                    message = json.loads(raw)
                    if message.get("type") != "event" or message.get("id") != 1:
                        continue
                    event = message.get("event") or {}
                    if event.get("event_type") != REQUEST or event.get("origin") != "LOCAL":
                        continue
                    data = event.get("data") or {}
                    correlation, text = data.get("id"), data.get("text")
                    if not isinstance(correlation, str) or not IDENTIFIER.fullmatch(correlation) or correlation in recent:
                        continue
                    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 240:
                        continue
                    reply = await room_answer(everyday, text.strip())
                    recent.append(correlation)
                    await home.request("POST", f"events/{RESPONSE}", json={"id": correlation, "text": reply})
        except (OSError, ValueError, TimeoutError, WebSocketException, AttributeError) as error:
            LOG.warning("Home Assistant Raumstimme getrennt (%s).", type(error).__name__)
        await asyncio.sleep(15)
