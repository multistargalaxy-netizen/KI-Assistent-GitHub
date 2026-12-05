"""Spoken HUD approvals: JARVIS reads the pending action aloud and accepts "Ja" / "Nein" by voice.

The on-screen buttons keep working in parallel; whichever answer comes first decides. The
recording goes through the same Voice-Lock check as every other command before transcription.
"""

import asyncio
import logging
import os
import re
from contextlib import suppress

from . import audio
from .shutdown_dialog import say

LOGGER = logging.getLogger("jarvis.approval")

YES_WORDS = {"ja", "jawohl", "jep", "jo", "klar", "okay", "ok", "yes", "yeah", "yep", "sure", "genehmigt"}
YES_PHRASES = {"mach das", "mach es", "mach weiter", "führ es aus", "führe es aus", "ausführen", "freigeben",
               "erlauben", "erteilen", "bestätigt", "bestätigen", "do it", "go ahead", "approve", "approved"}
NO_WORDS = {"nein", "nö", "no", "nope", "stopp", "stop", "abbrechen", "ablehnen", "nicht", "cancel", "deny"}
NO_PHRASES = {"lieber nicht", "auf keinen fall", "bitte nicht", "nicht ausführen", "lass es", "lass das"}


def decide(text):
    """Map a transcript to True (approve), False (deny) or None (unclear)."""
    phrase = " ".join(re.findall(r"\w+", (text or "").casefold()))
    phrase = re.sub(r"^(?:hey\s+)?(?:jarvis|computer)\s+", "", phrase)
    if not phrase:
        return None
    words = phrase.split()
    if any(no in phrase for no in NO_PHRASES) or words[0] in NO_WORDS or {"nicht", "not", "don't", "dont"} & set(words):
        return False
    if words[0] in YES_WORDS or any(phrase.startswith(yes) for yes in YES_PHRASES) or phrase in YES_PHRASES:
        return True
    return None


def question(label):
    label = re.sub(r"\s+", " ", str(label or "eine Aktion")).strip()[:140]
    return f"Sir, ich brauche Ihre Freigabe: {label}. Soll ich das ausführen? Sagen Sie Ja oder Nein."


def eligible(session):
    if os.environ.get("JARVIS_SPOKEN_APPROVALS", "1") == "0":
        return False
    voice = getattr(session, "voice", None)
    if voice is None or getattr(session, "remote", False) or getattr(session, "voice_muted", False):
        return False
    readout = voice.security.readout
    if readout == "silent" or (readout == "voice" and not getattr(session, "chat_language", None)):
        return False
    busy = voice.control_owner is not None or voice.calibration is not None or voice.enroll_task is not None \
        or getattr(voice, "sample_task", None) is not None
    return not busy and (voice.owner is None or voice.owner is session)


async def hear(voice, seconds=10):
    mic = audio.Microphone(voice.router)
    utterance = audio.Utterance(voice.threshold())
    try:
        await asyncio.to_thread(mic.open)
        deadline = asyncio.get_running_loop().time() + seconds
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
    return decide(text)


async def ask(session, label, decision):
    """Speak the approval request and resolve `decision` from a spoken Ja/Nein (if any)."""
    voice = session.voice
    if not eligible(session):
        return
    voice.control_owner = session
    speaking = None
    try:
        if voice.phase == "speaking":
            voice.announcements.clear()
            voice.stop_audio.set()
        await session.send("approval_voice", phase="speaking")
        speaking = asyncio.create_task(say(question(label), voice.router))
        await asyncio.wait({speaking, decision}, timeout=14, return_when=asyncio.FIRST_COMPLETED)
        if decision.done():
            return
        await asyncio.gather(speaking, return_exceptions=True)
        for attempt in range(2):
            if decision.done():
                return
            await session.send("approval_voice", phase="listening")
            listener = asyncio.create_task(hear(voice))
            await asyncio.wait({listener, decision}, return_when=asyncio.FIRST_COMPLETED)
            if decision.done():
                listener.cancel()
                await asyncio.gather(listener, return_exceptions=True)
                return
            try:
                choice = listener.result()
            except (OSError, RuntimeError, ValueError, ImportError) as error:
                LOGGER.warning("Sprachfreigabe nicht verfügbar: %s", type(error).__name__)
                return
            if choice is not None:
                if not decision.done():
                    decision.set_result(choice)
                await say("Wird ausgeführt, Sir." if choice else "Abgebrochen, Sir.", voice.router)
                return
            if attempt == 0 and not decision.done():
                await say("Bitte sagen Sie Ja oder Nein, Sir.", voice.router)
    except asyncio.CancelledError:
        raise
    except Exception:
        LOGGER.exception("Sprachfreigabe fehlgeschlagen")
    finally:
        if speaking is not None and not speaking.done():
            speaking.cancel()
            await asyncio.gather(speaking, return_exceptions=True)
        voice.control_owner = None
        with suppress(Exception):
            if session.connected:
                await session.send("approval_voice", phase="idle")
