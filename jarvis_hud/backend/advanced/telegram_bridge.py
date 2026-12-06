import asyncio
import io
import logging
import re
import stat
from contextlib import suppress
from pathlib import Path

from vision import screen
from voice.security import DENIED

LOGGER = logging.getLogger("uvicorn.error")
VOICE_BYTES = 5 * 1024**2
FILE_BYTES = 45 * 1024**2
VOICE_SECONDS = 120


def decode_voice(data):
    import av

    chunks = bytearray()
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    with av.open(io.BytesIO(data), format="ogg") as container:
        for frame in container.decode(audio=0):
            for output in resampler.resample(frame):
                chunks.extend(bytes(output.planes[0])[:output.samples * 2])
            if len(chunks) > VOICE_SECONDS * 32000:
                raise ValueError("Die Sprachnachricht ist zu lang.")
        for output in resampler.resample(None):
            chunks.extend(bytes(output.planes[0])[:output.samples * 2])
    if not chunks or len(chunks) > VOICE_SECONDS * 32000:
        raise ValueError("Leere oder zu lange Sprachnachricht.")
    return bytes(chunks)


def screenshot_bytes():
    with screen.capture(None) as image, io.BytesIO() as data:
        image.thumbnail((2560, 2560))
        image.save(data, format="JPEG", quality=85)
        return data.getvalue()


def read_attachment(path: Path):
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Eine normale Datei ist erforderlich.")
    with path.open("rb") as file:
        content = file.read(FILE_BYTES + 1)
    if len(content) > FILE_BYTES:
        raise ValueError("Die Datei überschreitet das Limit von 45 MiB.")
    return content


class TelegramBridge:
    def __init__(self, token, user_id, chat, approve, transcribe, local_path, *, verify, file_root="", remote_screenshot=False):
        self.token = token
        self.user_id = int(user_id)
        self.chat = chat
        self.approve = approve
        self.transcribe = transcribe
        self.verify = verify
        self.local_path = local_path
        self.file_root = file_root
        self.remote_screenshot = remote_screenshot
        self.polling = None
        self.active = None
        self.bot = None  # gesetzt, solange die Verbindung steht (für Nachrichten aus dem Studio)

    @property
    def bereit(self):
        return self.bot is not None

    async def senden(self, text):
        """Nachricht an den eigenen, freigegebenen Telegram-Nutzer senden (nur an ihn, an niemanden sonst)."""
        if self.bot is None:
            raise RuntimeError("Telegram ist gerade nicht verbunden.")
        text = str(text or "").strip()[:4000]
        if text:
            await self.bot.send_message(chat_id=self.user_id, text=text)

    @classmethod
    def from_env(cls, env, **kwargs):
        token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        user_id = env.get("ALLOWED_USER_ID", "").strip()
        if not token and not user_id:
            return None
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"[1-9][0-9]{0,15}", user_id):
            LOGGER.warning("Telegram bleibt deaktiviert. Prüfe TELEGRAM_BOT_TOKEN und ALLOWED_USER_ID.")
            return None
        return cls(token, user_id, **kwargs, file_root=env.get("TELEGRAM_FILE_ROOT", "").strip(),
                   remote_screenshot=env.get("TELEGRAM_ALLOW_REMOTE_SCREENSHOT", "").strip().lower() == "true")

    def start(self):
        self.polling = asyncio.create_task(self.run())

    async def close(self):
        if self.active is not None:
            self.active.cancel()
        if self.polling is not None:
            self.polling.cancel()
            with suppress(asyncio.CancelledError):
                await self.polling

    async def run(self):
        try:
            from telegram.ext import Application, MessageHandler, filters
        except ImportError:
            LOGGER.warning("Telegram bleibt deaktiviert. Installiere python-telegram-bot aus requirements.txt.")
            return

        http_logger = logging.getLogger("httpx")

        def hide_token(record):
            return self.token not in record.getMessage()

        http_logger.addFilter(hide_token)
        try:
            while True:
                try:
                    app = Application.builder().token(self.token).build()
                    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & (filters.TEXT | filters.VOICE), self.handle))
                    async with app:
                        try:
                            await app.start()
                            await app.updater.start_polling(allowed_updates=["message"], drop_pending_updates=True,
                                                            bootstrap_retries=0, error_callback=self.poll_error)
                            self.bot = app.bot
                            await asyncio.Future()
                        finally:
                            self.bot = None
                            if app.updater.running:
                                await app.updater.stop()
                            if app.running:
                                await app.stop()
                except Exception:
                    LOGGER.warning("Telegram-Verbindung fehlgeschlagen. Neuer Versuch in 30 Sekunden.")
                    await asyncio.sleep(30)
        finally:
            http_logger.removeFilter(hide_token)

    @staticmethod
    def poll_error(_error):
        LOGGER.warning("Telegram konnte keine neuen Nachrichten abrufen.")

    async def handle(self, update, _context):
        message = update.message
        if (message is None or update.effective_user is None or update.effective_user.id != self.user_id
                or message.chat.type != "private" or message.chat.id != self.user_id):
            return
        self.active = asyncio.create_task(self.respond(message))
        try:
            await self.active
        except asyncio.CancelledError:
            pass
        except Exception:
            LOGGER.warning("Telegram-Auftrag konnte nicht abgeschlossen werden.")
            with suppress(Exception):
                await message.reply_text("Sir, der Auftrag konnte nicht abgeschlossen werden.")
        finally:
            self.active = None

    async def respond(self, message):
        prompt = message.text
        language = None
        if message.voice:
            voice = message.voice
            duration = voice.duration
            seconds = duration.total_seconds() if hasattr(duration, "total_seconds") else duration
            if (not voice.file_size or not 0 < voice.file_size <= VOICE_BYTES
                    or not 0 < seconds <= VOICE_SECONDS):
                await message.reply_text("Sir, Sprachnachrichten sind auf zwei Minuten und 5 MiB begrenzt.")
                return
            remote_file = await voice.get_file()
            data = await remote_file.download_as_bytearray()
            if len(data) > VOICE_BYTES:
                await message.reply_text("Sir, diese Sprachnachricht ist zu groß.")
                return
            try:
                pcm = await asyncio.to_thread(decode_voice, data)
                if not await asyncio.to_thread(self.verify, pcm):
                    await message.reply_text(DENIED)
                    return
                prompt, language = await asyncio.to_thread(self.transcribe, pcm)
            except Exception:
                await message.reply_text("Sir, die Nachricht konnte lokal nicht transkribiert werden. Prüfen Sie Whisper und CUDA.")
                return
        prompt = (prompt or "").strip()
        if not prompt:
            await message.reply_text("Sir, ich habe keinen Befehl erkannt.")
            return
        command, _, target = prompt.partition(" ")
        command = command.casefold()
        if command in {"/start", "/help", "/hilfe"}:
            await message.reply_text("Sir, senden Sie Text oder eine Sprachnachricht. /screenshot und /datei C:\\Pfad\\Datei "
                                     "versenden je nach Konfiguration direkt oder nach lokaler HUD-Freigabe.")
        elif command in {"/screenshot", "/datei", "/file"} and message.voice is None:
            await self.attachment(message, command, target.strip().removeprefix('"').removesuffix('"'))
        else:
            answer = await self.chat(prompt[:4000], language)
            for offset in range(0, len(answer), 1800):
                await message.reply_text(answer[offset:offset + 1800])

    async def attachment(self, message, command, target):
        path = None
        if command != "/screenshot":
            path = await asyncio.to_thread(lambda: self.local_path(target).resolve(strict=True))
        allow_direct = self.remote_screenshot if path is None else await asyncio.to_thread(self.in_export_folder, path)
        details = {"Telegram-ID": str(self.user_id), "Inhalt": str(path) if path else "Screenshot aller Bildschirme"}
        if not allow_direct and not await self.approve("Telegram · Versand", details):
            await message.reply_text("Sir, für den Versand ist eine Freigabe im geöffneten HUD erforderlich.")
            return
        if path is None:
            content = await asyncio.to_thread(screenshot_bytes)
            await message.reply_document(content, filename="JARVIS-Screenshot.jpg")
        else:
            def approved_file():
                if self.local_path(target).resolve(strict=True) != path:
                    raise ValueError("Der Dateipfad hat sich seit der Freigabe geändert.")
                if allow_direct and not self.in_export_folder(path):
                    raise ValueError("Die Datei liegt außerhalb des Freigabeordners.")
                return read_attachment(path)

            content = await asyncio.to_thread(approved_file)
            await message.reply_document(content, filename=path.name)

    def in_export_folder(self, path):
        if not self.file_root:
            return False
        try:
            root = self.local_path(self.file_root).resolve(strict=True)
            return root.is_dir() and path.is_relative_to(root)
        except (OSError, ValueError):
            return False
