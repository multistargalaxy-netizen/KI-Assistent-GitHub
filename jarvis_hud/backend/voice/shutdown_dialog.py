import asyncio
import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from contextlib import suppress

from . import audio

LOGGER = logging.getLogger("jarvis.shutdown")

QUESTION = "Möchten Sie mich wirklich abschalten, Sir?"
GOODBYE = "Fahre alle Systeme herunter. Auf Wiedersehen, Sir."
YES = {"ja", "ja abschalten", "ja bitte", "yes", "yes shut down"}
NO = {"nein", "nein danke", "abbrechen", "no", "cancel"}


async def say(text, router, session=None, voice=None):
    if session is not None and hasattr(session, "personalize"):
        with suppress(Exception):
            text = session.personalize(text)  # eigene Anrede statt „Sir“
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-B", "-m", "voice.shutdown_audio", text, router.mode, "tv" if router.display_tv else "pc",
        cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    vorher = getattr(voice, "phase", None)
    sprechend = voice is not None and session is not None and voice.owner is session
    if sprechend:
        with suppress(Exception):
            await voice.set_phase("speaking")  # das Auge zeigt „spricht“

    async def pegel_weitergeben():
        # Lautstärke aus dem Sprachprozess an die Oberfläche: das Auge bewegt sich mit der Stimme
        while True:
            zeile = await process.stdout.readline()
            if not zeile:
                break
            if session is None:
                continue
            with suppress(ValueError, KeyError, TypeError):
                daten = json.loads(zeile)
                await session.send("voice_level", level=float(daten["l"]), bands=daten.get("b") or [])

    leser = asyncio.create_task(pegel_weitergeben())
    try:
        if await process.wait():
            LOGGER.warning("Die isolierte Abschalt-Sprachausgabe wurde nicht abgeschlossen.")
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.terminate()
            await process.wait()
        leser.cancel()
        await asyncio.gather(leser, return_exceptions=True)
        if session is not None:
            with suppress(Exception):
                await session.send("voice_level", level=0, bands=[])
        if sprechend and vorher is not None:
            with suppress(Exception):
                await voice.set_phase(vorher)


async def listen(voice):
    mic = audio.Microphone(voice.router)
    utterance = audio.Utterance(voice.threshold())
    try:
        await asyncio.to_thread(mic.open)
        deadline = asyncio.get_running_loop().time() + 10
        while asyncio.get_running_loop().time() < deadline:
            frame = await mic.frame()
            if frame and utterance.add(frame):
                break
    finally:
        mic.pause()
        await asyncio.to_thread(mic.close)
    pcm = utterance.audio()
    if not pcm or not await asyncio.to_thread(voice.security.accepts, pcm):
        return None
    text, _ = await asyncio.to_thread(voice.models.transcribe, pcm)
    phrase = " ".join(re.findall(r"\w+", text.casefold()))
    return True if phrase in YES else False if phrase in NO else None


async def run_dialog(session, decision, resume):
    voice = session.voice
    voice.control_owner = session
    listener = None
    prompt = None
    approved = False
    try:
        await session.send("shutdown_state", phase="prompt", seconds=10)
        if voice.owner is session and voice.task is not None:
            voice.detach(session)
            with suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(voice.task), 2)
        owns_audio = voice.owner is None and voice.calibration is None and voice.enroll_task is None
        if owns_audio:
            voice.owner = session
            voice.closing = False
            prompt = asyncio.create_task(say(QUESTION, voice.router, session, voice))
            await asyncio.wait({prompt, decision}, timeout=8, return_when=asyncio.FIRST_COMPLETED)
            if not prompt.done():
                voice.stop_audio.set()
                prompt.cancel()
            await asyncio.gather(prompt, return_exceptions=True)
        if not decision.done():
            await session.send("shutdown_state", phase="listening" if owns_audio else "buttons", seconds=10)
            if owns_audio:
                listener = asyncio.create_task(listen(voice))
        if listener is not None:
            done, _ = await asyncio.wait({decision, listener}, timeout=18, return_when=asyncio.FIRST_COMPLETED)
            if decision in done:
                approved = decision.result()
            elif listener in done:
                try:
                    choice = listener.result()
                except (OSError, RuntimeError, ValueError, ImportError):
                    choice = None
                if choice is None:
                    await session.send("shutdown_state", phase="buttons", seconds=8)
                    with suppress(TimeoutError):
                        approved = await asyncio.wait_for(asyncio.shield(decision), 8)
                else:
                    approved = choice
        else:
            with suppress(TimeoutError):
                approved = await asyncio.wait_for(asyncio.shield(decision), 10)
        if listener is not None and not listener.done():
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)
        if approved:
            await session.send("shutdown_state", phase="closing", seconds=0)
            if owns_audio:
                farewell = asyncio.create_task(say(GOODBYE, voice.router, session, voice))
                done, _ = await asyncio.wait({farewell}, timeout=7)
                if farewell not in done:
                    voice.stop_audio.set()
                    farewell.cancel()
                else:
                    try:
                        farewell.result()
                    except Exception:
                        LOGGER.exception("Abschiedsausgabe fehlgeschlagen")
            await session.send("desktop_shutdown_ready")
        else:
            await session.send("shutdown_state", phase="closed", seconds=0)
    finally:
        if prompt is not None and not prompt.done():
            voice.stop_audio.set()
            prompt.cancel()
            await asyncio.gather(prompt, return_exceptions=True)
        if listener is not None and not listener.done():
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)
        voice.stop_audio.set()
        voice.control_owner = None
        if voice.owner is session and voice.task is None:
            voice.owner = None
            voice.closing = False
            voice.phase = "idle"
        if resume and not approved and session.connected and voice.owner is None:
            await voice.command(session, "voice_always", True)
