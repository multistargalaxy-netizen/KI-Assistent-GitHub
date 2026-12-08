import asyncio
import json
import subprocess
import sys
import logging
import math
import os
import re
import time
from collections import deque
from contextlib import suppress
from importlib.util import find_spec
from pathlib import Path
from statistics import median
from threading import Event

from audio.device_router import AudioUnavailable, DeviceRouter, RouteChanged

from . import audio
from . import sample as voice_sample
from .models import VoiceModels
from .people import OWNER
from .profiles import CLONE_SAMPLE, ENGLISH_VOICES, GERMAN_VOICES, VOICES, save_choice, voice_choice
from . import sprachen
from .security import DENIED, PROFILES, READOUT, SENTENCES, THRESHOLD, VoiceSecurity

LOG = logging.getLogger("uvicorn.error")
FOLLOW_SECONDS = 12
END_PHRASES = {"danke", "danke jarvis", "stopp", "stop", "jarvis stopp", "jarvis stop", "thank you", "hör auf", "sei still", "ruhe", "genug"}
INTERRUPT_PHRASE = re.compile(
    r"^(?:(?:hey\s+)?jarvis[,\s]+)?(?:bitte\s+)?(?:stopp?|warte|wait|halt|ruhe|genug|abbrechen|"
    r"h(?:ö|oe)r\s+(?:bitte\s+)?auf(?:\s+zu\s+reden)?|aufh(?:ö|oe)ren|sei\s+(?:still|ruhig|leise)|schweig\w*|"
    r"(?:es\s+)?reicht|shut\s+up|be\s+quiet|enough)(?:\s+bitte)?[.!?\s]*$", re.I)
# Barge-in: Diese Wörter unterbrechen JARVIS, während er spricht.
STOP_WORDS = re.compile(
    r"\b(?:stopp?|halt|ruhe|genug|abbrechen|aufh(?:ö|oe)ren|h(?:ö|oe)r\s+(?:\w+\s+)?auf|sei\s+(?:mal\s+)?(?:still|ruhig|leise)|"
    r"schweig\w*|reicht|jarvis|shut\s+up|be\s+quiet|enough)\b", re.I)


def _plain_words(text):
    return " ".join(re.sub(r"[^\w\s]", " ", str(text).casefold()).split())
SHUTDOWN_PHRASE = re.compile(r"^(?:(?:hey\s+)?jarvis[,\s]+)?(?:bitte\s+)?(?:schalte? dich ab|beende? dich|shut down)[.!?\s]*$", re.I)
VOICE_DATA = Path(__file__).resolve().parents[2] / ".runtime/voice"
SLEEP_FILE = VOICE_DATA / "schlafmodus.txt"


class BackgroundVoice:
    voice_muted = False
    chat_busy = False

    async def send(self, *_args, **_kwargs):
        pass


class VoiceService:
    """Owns the Windows audio devices for one local HUD session at a time."""

    def __init__(self, translate=None, *, env=None):
        self.models = VoiceModels(env)
        self.router = DeviceRouter()
        self.security = VoiceSecurity(self.models, VOICE_DATA)
        # Schlafmodus: JARVIS spricht nichts, arbeitet aber im Hintergrund weiter. Bleibt auch nach einem Neustart an.
        try:
            self.sleeping = SLEEP_FILE.read_text(encoding="utf-8").strip() == "1"
        except OSError:
            self.sleeping = False
        self.sleep_grace = 0.0
        self.night_log = []
        self.translate = translate
        self.follow_until = 0.0
        self.follow_after_announcement = False
        self.enroll_owner = None
        self.enroll_person = OWNER
        self.enroll_task = None
        self.calibration = None
        self.voice_download = None  # deutsche Stimme, die gerade nachgeladen wird
        self.calibration_owner = None
        self.control_owner = None
        self.enrollment = []
        self.sample_task = None
        self.sample_owner = None
        self.owner = None
        self.task = None
        self.always = False
        self.greeted = False
        self.ptt = False
        self.diktat = False  # Diktieren per Taste läuft: Wake-Word nicht auswerten
        self.closing = False
        self.phase = "idle"
        self.stop_audio = Event()
        self.pause_audio = Event()
        self.announcements = deque(maxlen=12)
        self.background = BackgroundVoice()
        if self.security.profile == "clone" and not self.clone_ready():
            # XTTS never starts without a valid reference sample; fall back to the clear default voice.
            with suppress(OSError, ValueError):
                self.security.change(profile="de")

    def greet(self, session):
        """Kurze Begrüßung beim App-Start statt einer Fehlermeldung."""
        if self.greeted or not self.security.setup_completed or self.security.readout == "silent":
            return
        self.greeted = True
        name = self.security.people.profiles.get(OWNER, {}).get("name")
        self.announce(session, f"Willkommen zurück, {name}." if name else "Willkommen zurück.", "de", profile="de")

    def voice_catalog(self):
        """Stimmen je aktiver Sprache: Deutsch und Englisch fest, alle weiteren aus dem Piper-Verzeichnis."""
        tts = self.models.root / "tts"
        result = {"de": [{"id": key, "label": label, "installed": (tts / f"{model}.onnx").is_file()}
                         for key, (label, model, _folder) in GERMAN_VOICES.items()],
                  "en": [{"id": key, "label": label, "installed": True} for key, label in ENGLISH_VOICES.items()]}
        for code in sprachen.active():
            if code not in result:
                result[code] = [{"id": key, "label": label, "installed": (tts / f"{key}.onnx").is_file()}
                                for key, label, _files in sprachen.piper_voices(code)]
        return result

    def preview_voice(self, session, language):
        if self.owner is session and self.phase == "speaking":
            self.announcements.clear()
            self.stop_audio.set()
        text = sprachen.GREETINGS.get(language, sprachen.GREETINGS["de"] if language == "de" else "Hallo.")
        self.announce(session, text, language, profile="uk" if language == "en" else "de")

    async def fetch_voice(self, session, language, key, preview=True):
        """Gewählte Stimme herunterladen, dann aktivieren und vorspielen."""
        from .setup_assets import download_piper, download_voice

        error = None
        try:
            await self.settings(session)
            if language == "de":
                await asyncio.to_thread(download_voice, key)
            else:
                await asyncio.to_thread(download_piper, key)
            await asyncio.to_thread(save_choice, language, key)
        except Exception as exc:
            LOG.warning("Stimme %s konnte nicht geladen werden: %s", key, exc)
            error = "Die Stimme konnte nicht geladen werden. Bitte Internetverbindung prüfen und erneut wählen."
        finally:
            self.voice_download = None
        if session.connected:
            await self.settings(session, error)
            if error is None and preview:
                self.preview_voice(session, language)

    async def ensure_catalog(self, session):
        """Piper-Verzeichnis einmal laden, damit alle Sprachen zur Auswahl stehen."""
        if sprachen.catalog() or getattr(self, "catalog_loading", False):
            return
        self.catalog_loading = True
        try:
            await asyncio.to_thread(sprachen.fetch_catalog)
            if session.connected:
                await self.settings(session)
        except Exception as exc:
            LOG.warning("Stimmen-Verzeichnis nicht geladen: %s", exc)
        finally:
            self.catalog_loading = False

    async def pause_for_training(self, session):
        """Für Stimmprobe und Stimmtraining das Zuhören kurz pausieren, statt eine Fehlermeldung zu zeigen."""
        if self.owner is not session or self.sample_task is not None or self.enroll_task is not None:
            return
        if self.phase not in {"idle", "listening", "conversation"}:
            return  # spricht oder denkt gerade: dann greift die normale Meldung
        self.training_paused = self.always
        if self.ptt:
            await self.command(session, "voice_ptt", False)
        if self.always:
            await self.command(session, "voice_always", False)
        for _ in range(40):
            if self.owner is None:
                break
            await asyncio.sleep(0.1)

    async def resume_after_training(self, session):
        if getattr(self, "training_paused", False) and session.connected:
            self.training_paused = False
            with suppress(Exception):
                await self.command(session, "voice_always", True)

    async def auto_start(self, session):
        if (not self.security.setup_completed or not self.security.startup_listening
                or self.owner is not None or self.closing or self.enroll_task is not None
                or self.calibration is not None or self.control_owner is not None or self.sample_task is not None):
            return
        await self.command(session, "voice_always", True)

    def clone_ready(self):
        return (voice_sample.valid(CLONE_SAMPLE) and find_spec("TTS") is not None and find_spec("torch") is not None
                and all((self.models.root / "xtts" / name).is_file() for name in ("config.json", "model.pth", "vocab.json")))

    def clone_missing(self):
        if not voice_sample.valid(CLONE_SAMPLE):
            return "Für XTTS-v2 fehlt eine gültige Sprachprobe. Nimm zuerst deine Stimme auf oder lade eine Datei hoch."
        if find_spec("torch") is None or find_spec("TTS") is None:
            return "XTTS-v2-Laufzeit fehlt (PyTorch/Coqui-TTS). Einmalig setup_windows.ps1 -VoiceExtras ausführen."
        return "XTTS-v2-Modelldateien fehlen in backend/voice/models/xtts."

    def audio_changed(self, text, session=None):
        if text and self.security.setup_completed and self.security.readout != "silent":
            self.announce(session, text)

    def set_sleep(self, active):
        """Schlafmodus schalten. Beim Aufwachen kommt zurück, was er in der Nacht sagen wollte."""
        self.sleeping = bool(active)
        try:
            SLEEP_FILE.parent.mkdir(parents=True, exist_ok=True)
            SLEEP_FILE.write_text("1" if self.sleeping else "0", encoding="utf-8")
        except OSError:
            pass
        if self.sleeping:
            self.sleep_grace = time.monotonic() + 12  # „Gute Nacht“ darf noch gesagt werden
            self.announcements.clear()
            return []
        log, self.night_log = self.night_log, []
        return log

    def announce(self, session, text, language="de", *, profile=None, follow=False):
        if getattr(self, "sleeping", False):
            if text and text not in self.night_log:
                self.night_log = [*self.night_log[-19:], str(text)[:300]]
            return
        owner = self.owner or session or self.background
        if self.closing or self.enroll_task is not None or self.calibration is not None or self.control_owner is not None or owner.voice_muted or (session is not None and session.voice_muted):
            return
        self.announcements.append((text[:4000], language, profile, follow))
        if self.owner is None:
            self.owner = owner
            self.task = asyncio.create_task(self.run(owner))

    async def status(self, session):
        owns_voice = self.owner is session
        await session.send(
            "voice_state", phase=self.phase if owns_voice else "idle",
            always=owns_voice and self.always, muted=session.voice_muted,
            ptt=owns_voice and self.ptt, paused=owns_voice and self.pause_audio.is_set(),
            conversation=owns_voice and self.following,
            conversation_seconds=math.ceil(max(0, self.follow_until - time.monotonic())) if owns_voice else 0,
        )

    @property
    def following(self):
        return time.monotonic() < self.follow_until

    def next_follow(self):
        self.follow_until = time.monotonic() + FOLLOW_SECONDS if self.always and self.security.follow else 0.0

    async def settings(self, session, error=None):
        enrolling = self.enroll_owner is session
        await session.send(
            "voice_settings", profile=self.security.profile, locked=self.security.locked, follow=self.security.follow,
            people=[{"id": person, **profile, "enrolled": self.security.voiceprint_path(person).is_file()}
                    for person, profile in self.security.people.profiles.items()],
            enroll_person=self.enroll_person if enrolling else None,
            enrolled=self.security.owner_path.is_file(), clone_sample=voice_sample.valid(CLONE_SAMPLE), threshold=THRESHOLD,
            clone_sample_exists=CLONE_SAMPLE.is_file(), clone_hint=None if self.clone_ready() else self.clone_missing(),
            sample_recording=self.sample_task is not None, sample_seconds=voice_sample.RECORD_SECONDS,
            sample_text=voice_sample.READ_ALOUD,
            sentences=SENTENCES, progress=len(self.enrollment) if enrolling else 0,
            enrolling=enrolling, recording=enrolling and self.enroll_task is not None, error=error,
            readout=self.security.readout, setup_completed=self.security.setup_completed,
            startup_listening=self.security.startup_listening,
            calibrated=self.security.vad_db is not None, calibrating=self.calibration is not None,
            clone_ready=self.clone_ready(),
            voices=self.voice_catalog(), voice_choice=voice_choice(), voice_download=self.voice_download,
            languages=sprachen.active(), language_options=sprachen.available_languages(),
            language_names={code: sprachen.name(code) for code in sprachen.NAMES},
            lock_ready=find_spec("speechbrain") is not None and (self.models.root / "ecapa/embedding_model.ckpt").is_file(),
        )

    async def change_settings(self, session, kind, message):
        error = None
        try:
            if kind in {"voice_profile", "voice_preview"}:
                profile = message.get("profile")
                if not isinstance(profile, str) or profile not in PROFILES:
                    raise ValueError("Unbekanntes Stimmprofil.")
                if profile == "clone" and not self.clone_ready():
                    raise ValueError(self.clone_missing())
                await asyncio.to_thread(self.security.change, profile=profile)
                if kind == "voice_preview":
                    if self.owner is session and self.phase == "speaking":
                        self.announcements.clear()
                        self.stop_audio.set()
                    words = "At your service. This is your English voice." if profile == "uk" else "Zu Ihren Diensten. So klingt Ihre gewählte Stimme."
                    self.announce(session, words, "en" if profile == "uk" else "de", profile=profile)
            elif kind == "voice_select":
                language, key = message.get("language"), message.get("voice")
                options = {item["id"]: item for item in self.voice_catalog().get(language, [])}
                if key not in options:
                    raise ValueError("Unbekannte Stimme.")
                if not options[key]["installed"]:
                    if self.voice_download:
                        raise ValueError("Es wird gerade schon eine Stimme geladen.")
                    self.voice_download = key
                    asyncio.create_task(self.fetch_voice(session, language, key))
                else:
                    await asyncio.to_thread(save_choice, language, key)
                    self.preview_voice(session, language)
            elif kind == "voice_languages":
                codes = message.get("languages")
                if not isinstance(codes, list):
                    raise ValueError("Bitte mindestens eine Sprache wählen.")
                codes = await asyncio.to_thread(sprachen.set_active, codes)
                # Für neue Sprachen ohne Stimme die beste Stimme automatisch laden.
                for code in codes:
                    if code in ("de", "en") or self.voice_download:
                        continue
                    options = self.voice_catalog().get(code, [])
                    chosen = voice_choice().get(code)
                    if options and not any(item["id"] == chosen and item["installed"] for item in options):
                        installed = [item for item in options if item["installed"]]
                        if installed:
                            await asyncio.to_thread(save_choice, code, installed[0]["id"])
                        else:
                            self.voice_download = options[0]["id"]
                            asyncio.create_task(self.fetch_voice(session, code, options[0]["id"], preview=False))
            elif kind == "voice_person":
                person = message.get("person")
                action = message.get("action")
                if action not in ("save", "remove") or (person is not None and not isinstance(person, str)):
                    raise ValueError("Ungültiges Personenprofil.")
                if self.enroll_owner is not None:
                    raise ValueError("Beende zuerst das laufende Einlernen.")
                anrede = message.get("anrede")
                await asyncio.to_thread(self.security.change_person, person, remove=action == "remove",
                                        name=message.get("name", ""), origin=message.get("origin", ""),
                                        anrede=anrede if isinstance(anrede, str) else None)
                if message.get("greet") is True and self.security.readout != "silent":
                    name = self.security.people.profiles[OWNER]["name"]
                    if person == OWNER and name:
                        self.announce(session, "Schön, Sie kennenzulernen, Sir. Wählen Sie jetzt meine Stimme.", "de")
            elif kind == "voice_onboard_finish":
                self.cancel_calibration(session)
                if self.enroll_owner is session:
                    self.enroll_owner = None
                    self.enrollment.clear()
                await asyncio.to_thread(self.security.change, setup_completed=True)
                await session.send("voice_setup_finished")
                if getattr(session, "desktop", False):
                    await self.auto_start(session)
            elif kind == "voice_startup_listening":
                active = message.get("active")
                if type(active) is not bool:
                    raise ValueError("Unbekannte Mikrofon-Einstellung für den Start.")
                await asyncio.to_thread(self.security.change, startup_listening=active)
            elif kind == "voice_readout":
                mode = message.get("mode")
                if mode not in READOUT:
                    raise ValueError("Unbekannte Vorleseeinstellung.")
                await asyncio.to_thread(self.security.change, readout=mode)
                if mode == "silent" and self.owner is session:
                    self.stop_audio.set()
                    self.announcements.clear()
            elif kind == "voice_calibrate":
                if self.calibration is not None or self.owner is not None or self.enroll_task is not None or self.control_owner is not None:
                    raise ValueError("Warten Sie, bis die laufende Sprachaktion beendet ist.")
                self.calibration_owner = session
                self.calibration = asyncio.create_task(self.calibrate(session))
            elif kind == "voice_sample_finish":
                if self.sample_task is not None and self.sample_owner is session:
                    self.sample_finish = True
            elif kind == "voice_sample_record":
                await self.pause_for_training(session)
                if (self.sample_task is not None or self.calibration is not None or self.enroll_task is not None
                        or self.control_owner is not None or (self.owner is not None and self.owner is not session)):
                    raise ValueError("Warten Sie, bis die laufende Sprachaktion beendet ist.")
                if self.owner is session and (self.always or self.ptt or self.phase != "idle"):
                    raise ValueError("Schalte Always-Listening/Push-to-Talk vor der Aufnahme aus.")
                self.sample_owner = session
                self.sample_task = asyncio.create_task(self.record_sample(session))
            elif kind == "voice_sample_cancel":
                if self.sample_task is not None and self.sample_owner is session:
                    self.sample_task.cancel()
            elif kind == "voice_sample_delete":
                await self.delete_sample()
            elif kind == "voice_calibrate_cancel":
                self.cancel_calibration(session)
            elif kind in {"voice_lock", "voice_follow"}:
                active = message.get("active")
                if type(active) is not bool:
                    return
                if kind == "voice_lock":
                    if self.enroll_owner is not None:
                        raise ValueError("Beende zuerst das laufende Einlernen.")
                    await asyncio.to_thread(self.security.change, locked=active)
                else:
                    await asyncio.to_thread(self.security.change, follow=active)
                    if not active:
                        self.follow_until = 0.0
                        self.follow_after_announcement = False
            elif kind == "voice_enroll_cancel" and self.enroll_owner is session:
                self.enroll_owner = None
                self.enrollment.clear()
                await self.resume_after_training(session)
            elif kind == "voice_enroll":
                await self.pause_for_training(session)
                if self.security.locked:
                    raise ValueError("Deaktiviere Voice-Lock vor dem Einlernen.")
                if (self.owner is not None or self.enroll_task is not None
                        or (self.enroll_owner is not None and self.enroll_owner is not session)):
                    raise ValueError("Beende die aktuelle Sprachsitzung, bevor du einen Satz aufnimmst.")
                person = message.get("person", OWNER)
                if not isinstance(person, str) or person not in self.security.people.profiles:
                    raise ValueError("Wähle zuerst ein vorhandenes Personenprofil.")
                if self.enroll_owner is session and self.enroll_person != person:
                    raise ValueError("Schließe das angefangene Stimmprofil ab oder brich es ab.")
                self.enroll_owner = session
                self.enroll_person = person
                self.enroll_task = asyncio.create_task(self.capture_enrollment(session, person))
        except (ValueError, OSError) as exc:
            error = str(exc)
        await self.settings(session, error)
        if not sprachen.catalog():
            asyncio.create_task(self.ensure_catalog(session))

    async def sample_saved(self):
        """Activate XTTS-v2 right after a valid reference sample was stored."""
        self.models.profiles.clone = None
        if self.clone_ready():
            await asyncio.to_thread(self.security.change, profile="clone")
            return None
        return self.clone_missing()

    async def delete_sample(self):
        """Delete voice_sample/jarvis.wav, drop the XTTS cache and return to the default voice."""
        if self.sample_task is not None:
            self.sample_task.cancel()
            await asyncio.gather(self.sample_task, return_exceptions=True)
        if self.phase == "speaking" and self.security.profile == "clone":
            self.announcements.clear()
            self.stop_audio.set()
        await asyncio.to_thread(voice_sample.delete, CLONE_SAMPLE)
        await asyncio.to_thread(self.models.profiles.release_clone)
        if self.security.profile == "clone":
            await asyncio.to_thread(self.security.change, profile="de")

    async def record_sample(self, session):
        """Bis zu 30 s aufnehmen; endet von selbst nach einer Sprechpause oder per „Fertig“."""
        error = None
        finished = False
        self.sample_finish = False
        mic = audio.Microphone(self.router, native=True)
        opened = False
        frames = []
        try:
            await asyncio.to_thread(mic.open)
            opened = True
            total = voice_sample.RECORD_SECONDS
            deadline = time.monotonic() + total
            await session.send("voice_sample", phase="recording", level=0, seconds=total)
            started = time.monotonic()
            spoken = 0.0       # Sekunden mit Stimme
            quiet_since = None
            while session.connected and (left := deadline - time.monotonic()) > 0 and not self.sample_finish:
                frame = await mic.frame()
                if frame is None:
                    continue
                frames.append(frame)
                level = min(1.0, audio.rms(frame) * 7)
                now = time.monotonic()
                if level >= 0.12:
                    spoken += len(frame) / 2 / max(1, mic.rate)
                    quiet_since = None
                elif quiet_since is None:
                    quiet_since = now
                await session.send("voice_sample", phase="recording", level=round(level, 3), seconds=math.ceil(left))
                # Fertig gesprochen: genug Stimme aufgenommen und danach eine deutliche Pause.
                if (now - started >= voice_sample.MIN_RECORD_SECONDS and spoken >= 3.5 and quiet_since is not None
                        and now - quiet_since >= voice_sample.END_SILENCE_SECONDS):
                    break
            rate = mic.rate
            mic.pause()
            opened = False
            await asyncio.to_thread(mic.close)
            if not session.connected:
                return
            await session.send("voice_sample", phase="processing", level=0, seconds=0)
            pcm = b"".join(frames)
            frames.clear()
            await voice_sample.convert("pcm", pcm, rate)
            error = await self.sample_saved()
            finished = True
        except asyncio.CancelledError:
            pass
        except (RouteChanged, AudioUnavailable):
            error = "Das Mikrofon wurde während der Aufnahme gewechselt oder ist nicht verfügbar. Bitte erneut aufnehmen."
        except Exception as exc:
            LOG.warning("Stimmprobe: %s: %s", type(exc).__name__, exc)
            error = f"Stimmprobe fehlgeschlagen: {str(exc)[:280]}"
        finally:
            if opened:
                mic.pause()
                with suppress(Exception):
                    await asyncio.to_thread(mic.close)
            frames.clear()
            self.sample_task = self.sample_owner = None
            if session.connected:
                with suppress(Exception):
                    await session.send("voice_sample", phase="saved" if finished else "idle", level=0, seconds=0, error=error)
                    await self.settings(session, error)
                await self.resume_after_training(session)

    def cancel_calibration(self, session):
        if self.calibration is not None and self.calibration_owner is session:
            self.calibration.cancel()

    async def calibrate(self, session):
        worker = None
        levels = []
        error = None
        try:
            async with asyncio.timeout(14):
                worker = await asyncio.create_subprocess_exec(
                    sys.executable, "-B", "-u", "-m", "voice.calibration_worker", self.router.mode,
                    cwd=Path(__file__).resolve().parents[1], stdin=subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                while session.connected and (line := await worker.stdout.readline()):
                    sample = json.loads(line)
                    if "error" in sample:
                        raise ValueError(f"Windows-Mikrofon: {sample['error']}")
                    value = sample["rms"]
                    levels.append(value)
                    await session.send("voice_calibration", level=round(min(1, value * 7), 3), seconds=sample["seconds"])
                if await worker.wait() or not levels:
                    raise ValueError("Das Windows-Standardmikrofon hat keine Pegeldaten geliefert.")
            if session.connected:
                floor = 20 * math.log10(max(.0002, median(levels)))
                await asyncio.to_thread(self.security.change, vad_db=round(max(-64, min(-24, floor + 12)), 1))
        except TimeoutError:
            error = "Die Messung hat zu lange gedauert. Du kannst sie wiederholen oder die Einrichtung fortsetzen."
        except (OSError, RuntimeError, ValueError) as exc:
            error = str(exc)[:280]
        finally:
            if worker is not None and worker.returncode is None:
                with suppress(ProcessLookupError):
                    worker.terminate()
                with suppress(TimeoutError):
                    await asyncio.wait_for(worker.wait(), 2)
            self.calibration = self.calibration_owner = None
            if session.connected:
                await self.settings(session, error)

    async def capture_enrollment(self, session, person):
        error = None
        mic = audio.Microphone(self.router)
        try:
            utterance = audio.Utterance(self.threshold())
            try:
                await asyncio.to_thread(mic.open)
                deadline = time.monotonic() + 10
                while self.enroll_owner is session and time.monotonic() < deadline:
                    frame = await mic.frame()
                    if frame is not None and utterance.add(frame):
                        break
            finally:
                mic.pause()
                await asyncio.to_thread(mic.close)
            if self.enroll_owner is not session:
                return
            pcm = utterance.audio()
            if utterance.voiced < 2 or len(pcm) < audio.SAMPLE_RATE * 2:
                raise ValueError("Sprich den vollständigen Satz deutlich und versuche es erneut.")
            sample = await asyncio.to_thread(self.security.embed, pcm)
            if self.enroll_owner is not session:
                return
            self.enrollment.append(sample)
            if len(self.enrollment) == len(SENTENCES):
                samples, self.enrollment = self.enrollment, []
                await asyncio.to_thread(self.security.enroll, samples, person)
                self.enroll_owner = None
        except Exception as exc:
            LOG.warning("Stimme einlernen: %s", exc)
            error = f"Einlernen fehlgeschlagen: {str(exc)[:280]}"
        finally:
            self.enroll_task = None
            if session.connected:
                with suppress(Exception):
                    await self.settings(session, error)
            if self.enroll_owner is None:  # alle Sätze fertig (oder Fehler): Zuhören wieder einschalten
                await self.resume_after_training(session)

    async def set_phase(self, phase):
        self.phase = phase
        owner = self.owner
        if not self.closing and owner is not None:
            await self.status(owner)

    async def interrupt(self, session):
        if self.owner is not session or self.control_owner is not None or self.phase != "speaking":
            return False
        self.stop_audio.set()
        self.pause_audio.clear()
        self.announcements.clear()
        self.follow_after_announcement = False
        await self.status(session)
        return True

    async def feedback(self, session, text, language="de"):
        await session.send("voice_error", text=text)
        if not session.voice_muted and self.security.readout != "silent":
            await self.speak(text, language, person=None)
        self.next_follow()

    async def command(self, session, kind, active):
        if kind == "voice_pause":
            if self.owner is session and self.phase == "speaking" and not self.stop_audio.is_set():
                if active:
                    self.pause_audio.set()
                else:
                    self.pause_audio.clear()
                await self.status(session)
            return
        if kind == "voice_mute":
            session.voice_muted = active
            if active and (self.owner is session or self.owner is self.background):
                self.announcements.clear()
                self.stop_audio.set()
            await self.status(session)
            return
        if not active and self.owner is not session:
            await self.status(session)
            return
        if self.enroll_task is not None or self.calibration is not None or self.control_owner is not None or self.sample_task is not None:
            await session.send("voice_error", text="Das Mikrofon wird gerade zum Einlernen verwendet.")
            return
        if self.owner is not None and (self.owner is not session or self.closing):
            await session.send("voice_error", text="Das Mikrofon ist in einer anderen HUD-Sitzung belegt.")
            await self.status(session)
            return
        if kind == "voice_ptt":
            if active and (session.chat_busy or self.phase not in {"idle", "listening", "loading", "conversation", "speaking"}):
                await self.status(session)
                return
            self.ptt = active
            if active and self.phase == "speaking":
                await self.interrupt(session)
        else:
            self.always = active
            if not active:
                self.follow_until = 0.0
                self.follow_after_announcement = False
        if self.owner is None:
            self.owner = session
            self.task = asyncio.create_task(self.run(session))
        await self.status(session)

    def detach(self, session):
        self.cancel_calibration(session)
        if self.sample_task is not None and self.sample_owner is session:
            self.sample_task.cancel()
        if self.enroll_owner is session:
            self.enroll_owner = None
            self.enrollment.clear()
        if self.owner is session:
            self.closing = True
            self.always = self.ptt = False
            self.follow_until = 0.0
            self.stop_audio.set()

    async def shutdown(self):
        if self.calibration is not None:
            self.calibration.cancel()
            await asyncio.gather(self.calibration, return_exceptions=True)
        if self.sample_task is not None:
            self.sample_task.cancel()
            await asyncio.gather(self.sample_task, return_exceptions=True)
        self.enroll_owner = None
        if self.enroll_task is not None:
            await self.enroll_task
        if self.owner is not None:
            self.detach(self.owner)
        if self.task is not None:
            with suppress(asyncio.CancelledError):
                await self.task

    async def notice(self, error):
        owner = self.owner
        if not self.closing and owner is not None:
            await owner.send("voice_error", text=str(error)[:450])

    def threshold(self):
        if self.security.vad_db is not None:
            return self.security.vad_db
        db = float(self.models.env.get("JARVIS_VAD_DB") or "-42")
        if not math.isfinite(db) or not -75 <= db <= -15:
            raise ValueError("JARVIS_VAD_DB muss zwischen -75 und -15 liegen.")
        return db

    async def run(self, session):
        try:
            threshold = None
            mic_error_reported = False
            while not self.closing and (self.always or self.ptt or self.following or self.announcements):
                if self.announcements and not self.ptt:
                    text, language, profile, follow = self.announcements.popleft()
                    if not session.voice_muted:
                        await self.speak(text, language, profile=profile)
                        await asyncio.sleep(0.18)
                    if not self.stop_audio.is_set() and (self.follow_after_announcement or (follow and self.security.vad_db is not None)):
                        self.follow_after_announcement = False
                        self.next_follow()
                    continue
                if session.chat_busy:
                    await asyncio.sleep(0.1)
                    continue
                if threshold is None:
                    threshold = self.threshold()
                    self.models.check_whisper_files()
                try:
                    pcm = await self.listen(threshold)
                except RouteChanged:
                    continue
                except AudioUnavailable as error:
                    if not mic_error_reported:
                        await self.notice(error)
                        mic_error_reported = True
                    await asyncio.sleep(.8)
                    continue
                except (OSError, RuntimeError) as error:
                    LOG.warning("Zuhören fehlgeschlagen (%s).", type(error).__name__)
                    await self.notice(error)
                    break
                mic_error_reported = False
                if self.closing or not pcm:
                    continue
                self.follow_until = 0.0
                await self.set_phase("verifying")
                allowed, person = await asyncio.to_thread(self.security.identify, pcm)
                if not allowed:
                    await session.send("voice_speaker", name=None)
                    await self.notice(DENIED)
                    if not session.voice_muted and not self.closing:
                        await self.speak(DENIED, "de", profile="de")
                        await asyncio.sleep(0.18)
                    continue
                profile = self.security.people.profiles.get(person, {})
                await session.send("voice_speaker", name=profile.get("name") or None)
                await self.set_phase("transcribing")
                try:
                    text, language = await asyncio.to_thread(self.models.transcribe, pcm)
                finally:
                    del pcm
                if self.closing:
                    break
                if language == "noise":
                    # Husten, Räuspern & Co.: still ignorieren, nicht nachfragen.
                    continue
                if not text:
                    await self.feedback(session, "Sir, das habe ich akustisch nicht verstanden. Bitte wiederholen.")
                    continue
                if language not in sprachen.active():
                    # Nur gewählte Sprachen: alles andere gilt als Hauptsprache.
                    language = sprachen.primary()
                try:
                    import identitaet as IDENTITAET
                    text = IDENTITAET.canonical(text)
                except Exception:
                    pass
                phrase = " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())
                if getattr(session, "desktop", False) and SHUTDOWN_PHRASE.fullmatch(phrase):
                    await session.request_shutdown()
                    return
                if phrase in {"jarvis zeig dich", "zeig dich", "jarvis zeige dich"}:
                    await session.send("desktop_show")
                    if not session.voice_muted and self.security.readout != "silent":
                        await self.speak("Bin da, Sir.", "de", person=person)
                    self.next_follow()
                    continue
                if phrase in END_PHRASES or INTERRUPT_PHRASE.fullmatch(text.strip()):
                    await session.send("voice_conversation_ended")
                    if not session.voice_muted and self.security.readout != "silent":
                        await self.speak("Understood, Sir." if language == "en" else "Verstanden, Sir.", language, person=person)
                    continue
                await self.set_phase("thinking")
                session.speaker_person = person
                answer = await session.voice_chat(text, language)
                if answer and not self.closing:
                    if not session.voice_muted and self.security.readout != "silent":
                        await self.speak(answer, language, person=person)
                        await asyncio.sleep(0.18)
                    if not self.ptt and not self.stop_audio.is_set():
                        self.next_follow()
                elif not self.closing and self.announcements:
                    self.follow_after_announcement = True
        except (OSError, ImportError, RuntimeError, ValueError) as error:
            if not self.closing:
                LOG.warning("Voice-Modul: %s", error)
                if self.phase == "transcribing":
                    detail = ("Sprachmodell fehlt. Öffne System → Startdiagnose und wähle „Installation prüfen“."
                              if isinstance(error, FileNotFoundError) else
                              "Spracherkennung konnte nicht starten. Starte Talos erneut. Bis dahin kannst du schreiben.")
                    await self.notice(detail)
                    if getattr(session, "desktop", False) and not getattr(session, "remote", False):
                        await session.send("installation_issue", component="speech")
                else:
                    await self.notice(error)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            if not self.closing:
                LOG.exception("Voice-Modul fehlgeschlagen")
                await self.notice(error)
                repair = getattr(session, "offer_repair", None)
                if repair is not None:
                    with suppress(Exception):
                        repair(error)
        finally:
            closing = self.closing
            self.owner = self.task = None
            self.always = self.ptt = self.closing = False
            self.follow_until = 0.0
            self.follow_after_announcement = False
            self.announcements.clear()
            self.phase = "idle"
            if not closing:
                with suppress(Exception):
                    await self.status(session)

    async def listen(self, threshold):
        self.stop_audio = Event()
        mic = audio.Microphone(self.router)
        await self.set_phase("loading")
        follow = self.following and not self.ptt
        if not self.ptt and not follow:
            await asyncio.to_thread(self.models.wake_model)
        try:
            if self.closing or not (self.always or self.ptt or self.following):
                return b""
            await asyncio.to_thread(mic.open)
            if self.closing or not (self.always or self.ptt or self.following):
                return b""
            if follow and not self.ptt:
                return await self.record(mic, threshold, push=False, follow=True)
            first_frame = None
            if not self.ptt:
                await self.set_phase("listening")
                last_frame = asyncio.get_running_loop().time()
                while not self.closing and self.always and not self.ptt and not self.announcements:
                    frame = await mic.frame()
                    if self.ptt:
                        first_frame = frame
                        break
                    now = asyncio.get_running_loop().time()
                    if frame is None:
                        if now - last_frame > 3:
                            self.router.report_failure(mic.endpoint)
                            raise AudioUnavailable("Das ausgewählte Windows-Mikrofon liefert gerade kein Audio.")
                        continue
                    last_frame = now
                    if self.owner.chat_busy:
                        # Keep the detector's time window continuous after a typed turn.
                        await asyncio.to_thread(self.models.wake_model)
                        while self.owner.chat_busy and self.always and not self.closing and not self.announcements:
                            await mic.frame()
                        continue
                    if self.diktat:
                        continue
                    level = min(1.0, audio.rms(frame) * 7)
                    await self.owner.send("voice_level", mic_level=round(level, 3),
                                          bands=audio.spectrum(frame, audio.SAMPLE_RATE))
                    if keyword := await asyncio.to_thread(self.models.detect, frame):
                        if self.diktat or self.closing or not self.always or self.ptt or self.owner.chat_busy:
                            continue
                        await self.owner.send("wake_word_detected", keyword=keyword)
                        await self.set_phase("cue")
                        if not self.owner.voice_muted:
                            mic.pause()
                            try:
                                await asyncio.to_thread(audio.play, [audio.cue()], self.stop_audio, lambda _: None, router=self.router)
                            except Exception as error:
                                await self.notice(f"Bestätigungston nicht verfügbar. {error}")
                            await asyncio.sleep(0.10)
                            mic.accepting = not self.closing
                        return await self.record(mic, threshold, push=False)
                if not self.ptt:
                    return b""
            return await self.record(mic, threshold, push=True, first_frame=first_frame)
        finally:
            mic.pause()
            await asyncio.to_thread(mic.close)

    async def record(self, mic, threshold, *, push, follow=False, first_frame=None):
        await self.set_phase("conversation" if follow else "recording")
        utterance = audio.Utterance(threshold)
        clock = asyncio.get_running_loop()
        start = clock.time()
        try:
            while not self.closing and (self.ptt if push else (self.follow_until > 0 if follow else self.always)):
                if follow and (self.announcements or self.owner.chat_busy
                               or ((self.ptt or not self.following) and not utterance.frames)):
                    return b""
                frame = first_frame if first_frame is not None else await mic.frame()
                first_frame = None
                if self.closing or not (self.always or push or (follow and self.follow_until > 0)):
                    return b""
                if frame is not None:
                    level = min(1.0, audio.rms(frame) * 7)
                    await self.owner.send("voice_level", mic_level=round(level, 3),
                                          bands=audio.spectrum(frame, audio.SAMPLE_RATE))
                    started = bool(utterance.frames)
                    if utterance.add(frame):
                        break
                    if follow and not started and utterance.frames:
                        await self.set_phase("recording")
                elapsed = clock.time() - start
                if elapsed >= (32 if follow else 20) or (not follow and elapsed >= 5 and not utterance.frames):
                    break
            if self.closing or (not push and not self.always and not (follow and self.follow_until > 0)):
                return b""
            return utterance.audio()
        finally:
            if push:
                self.ptt = False

    async def stop_listener(self, owner, spoken):
        """Hört während der Sprachausgabe mit und bricht bei „Stopp“, „Hör auf“ usw. sofort ab."""
        stop = self.stop_audio
        mic = audio.Microphone(self.router)
        try:
            await asyncio.to_thread(mic.open)
        except Exception as error:
            LOG.info("Barge-in nicht verfügbar: %s", error)
            return
        own = _plain_words(spoken)
        try:
            # Etwas strenger als normal, damit das Echo der eigenen Stimme seltener zählt.
            threshold = self.threshold() + 4
            utterance = audio.Utterance(threshold)
            while not stop.is_set() and not self.closing:
                frame = await mic.frame()
                if frame is None:
                    continue
                done = utterance.add(frame)
                if not done and not (utterance.frames and len(utterance.frames) * audio.FRAME_MS >= 2400):
                    continue
                pcm = utterance.audio()
                utterance = audio.Utterance(threshold)
                if len(pcm) < audio.SAMPLE_RATE * 2 * 0.25:
                    continue
                try:
                    text, _ = await asyncio.to_thread(self.models.transcribe, pcm)
                except Exception:
                    continue
                words = _plain_words(text)
                if not words or len(words.split()) > 6 or not STOP_WORDS.search(words):
                    continue
                if words in own:
                    continue  # eigenes Echo, kein Befehl
                LOG.info("Sprachausgabe per Zuruf unterbrochen: %s", words)
                stop.set()
                self.pause_audio.clear()
                self.announcements.clear()
                self.follow_after_announcement = False
                with suppress(Exception):
                    await owner.send("voice_interrupted", text=text)
                break
        except (RouteChanged, AudioUnavailable, OSError, RuntimeError):
            return
        finally:
            mic.pause()
            await asyncio.to_thread(mic.close)

    async def speak(self, answer, language, profile=None, force=False, person=OWNER):
        owner = self.owner
        if owner is None:
            return
        if getattr(self, "sleeping", False) and time.monotonic() > self.sleep_grace:
            return
        self.stop_audio = Event()
        self.pause_audio.clear()
        loop = asyncio.get_running_loop()
        levels = asyncio.Queue(maxsize=1)

        def publish(value):
            if levels.full():
                levels.get_nowait()
            levels.put_nowait(value)

        async def send_levels():
            while True:
                sample = await levels.get()
                value, bands = sample if isinstance(sample, tuple) else (sample, [])
                if not self.closing and not self.stop_audio.is_set():
                    await owner.send("voice_level", level=round(value, 3), bands=bands)

        await self.set_phase("speaking")
        if (owner.voice_muted and not force) or self.closing:
            return
        relay = asyncio.create_task(send_levels())
        try:
            profile = profile or self.security.profile
            # Antworten bleiben in der Sprache, in der gesprochen wurde (Standard Deutsch).
            # Keine langsame Übersetzung mehr: die Stimme passt sich der Sprache an.
            if profile in {"uk", "de"} and {"uk": "en", "de": "de"}[profile] != language:
                profile = "uk" if language == "en" else "de"
            if self.stop_audio.is_set():
                return
            if profile == "clone" and not self.clone_ready():
                profile = "de"
            address = getattr(owner, "personalize", None)
            if address is not None:
                answer = address(answer, person)
            chunks = self.models.speech(answer, language, self.stop_audio, profile)
            listener = None
            if self.always and os.environ.get("JARVIS_BARGE_IN", "1") != "0":
                listener = asyncio.create_task(self.stop_listener(owner, answer))
            try:
                await asyncio.to_thread(
                    audio.play, chunks, self.stop_audio,
                    lambda value: loop.call_soon_threadsafe(publish, value), self.pause_audio, self.router,
                )
            finally:
                if listener is not None:
                    listener.cancel()
                    await asyncio.gather(listener, return_exceptions=True)
            fallback, self.models.profiles.last_error = self.models.profiles.last_error, None
            if fallback:
                await self.notice(fallback + " – Standardstimme Kerstin wurde verwendet.")
        except Exception as error:
            await self.notice(f"Sprachausgabe nicht verfügbar. {error}")
        finally:
            self.pause_audio.clear()
            relay.cancel()
            await asyncio.gather(relay, return_exceptions=True)
            if not self.closing:
                with suppress(Exception):
                    await owner.send("voice_level", level=0)
