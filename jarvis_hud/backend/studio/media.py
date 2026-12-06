"""Bilder und Audio/Video als Datenkapseln, Export des Logbuchs, Kurzbefehle und Verbrauchsanzeige."""

import base64
import html
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path

from .core import DATA

LOGGER = logging.getLogger(__name__)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
MEDIA_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma", ".opus", ".mp4", ".mkv", ".webm", ".mov", ".avi"}
MAX_CHUNKED = 250 * 1024 * 1024


# ---------------------------------------------------------------- Hochladen in Stücken
class Uploads:
    """Nimmt große Dateien in Stücken über die WebSocket-Verbindung entgegen."""

    def __init__(self, folder):
        self.folder = folder
        self.active = {}

    def begin(self, name, size):
        size = int(size)
        if not 0 < size <= MAX_CHUNKED:
            raise ValueError("Die Datei ist größer als 250 MB.")
        self.folder.mkdir(parents=True, exist_ok=True)
        ident = uuid.uuid4().hex
        path = self.folder / f"{ident}{Path(str(name)).suffix.casefold()[:8]}"
        path.write_bytes(b"")
        self.active[ident] = {"name": Path(str(name)).name[:160], "size": size, "path": path, "received": 0}
        return ident

    def chunk(self, ident, data):
        entry = self.active.get(ident)
        if entry is None:
            raise ValueError("Unbekannter Upload.")
        block = base64.b64decode(data, validate=True)
        entry["received"] += len(block)
        if entry["received"] > entry["size"]:
            self.discard(ident)
            raise ValueError("Upload ist größer als angekündigt.")
        with entry["path"].open("ab") as handle:
            handle.write(block)
        return entry["received"]

    def finish(self, ident):
        entry = self.active.pop(ident, None)
        if entry is None or entry["received"] != entry["size"]:
            if entry is not None:
                entry["path"].unlink(missing_ok=True)
            raise ValueError("Upload unvollständig.")
        return entry["name"], entry["path"]

    def discard(self, ident):
        entry = self.active.pop(ident, None)
        if entry is not None:
            entry["path"].unlink(missing_ok=True)


# ---------------------------------------------------------------- Bilder
def image_for_vision(path):
    from PIL import Image

    with Image.open(path) as picture:
        picture = picture.convert("RGB")
        picture.thumbnail((1600, 1600))
        buffer = io.BytesIO()
        picture.save(buffer, "JPEG", quality=88)
    return base64.b64encode(buffer.getvalue()).decode()


async def describe_image(vision, path):
    encoded = await __import__("asyncio").to_thread(image_for_vision, path)
    return await vision.infer(
        "Beschreibe dieses Bild ausführlich auf Deutsch. Gib alle sichtbaren Texte wörtlich wieder, "
        "nenne Personen, Gegenstände, Farben, Diagramme und Zahlen. Gliedere in Stichpunkte.", encoded)


# ---------------------------------------------------------------- Audio / Video
def decode_audio(path):
    import av
    import numpy as np

    samples = []
    with av.open(str(path)) as container:
        stream = next((item for item in container.streams if item.type == "audio"), None)
        if stream is None:
            raise ValueError("Die Datei enthält keine Tonspur.")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(stream):
            for converted in resampler.resample(frame):
                samples.append(converted.to_ndarray().reshape(-1))
        for converted in resampler.resample(None):
            samples.append(converted.to_ndarray().reshape(-1))
    if not samples:
        raise ValueError("Die Tonspur ist leer.")
    audio = np.concatenate(samples).astype(np.float32) / 32768
    if len(audio) > 16000 * 60 * 180:
        raise ValueError("Aufnahmen über drei Stunden werden nicht unterstützt.")
    return audio


def transcribe_media(models, path):
    """Ganze Aufnahme mit Zeitmarken abschreiben (lokal mit Whisper)."""
    audio = decode_audio(path)
    with models.whisper_lock:
        if models.whisper is None:
            models._transcribe(b"\x00\x00" * 1600)  # lädt das Modell einmalig
        segments, info = models.whisper.transcribe(audio, language=None, beam_size=5, vad_filter=True,
                                                   condition_on_previous_text=True)
        lines = []
        for segment in segments:
            text = segment.text.strip()
            if text:
                minutes, seconds = divmod(int(segment.start), 60)
                hours, minutes = divmod(minutes, 60)
                stamp = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"
                lines.append(f"[{stamp}] {text}")
    duration = len(audio) / 16000
    return "\n".join(lines), info.language, duration


# ---------------------------------------------------------------- Export des Logbuchs
def export_folder():
    base = Path(os.environ.get("USERPROFILE") or Path.home()) / "Documents" / "JARVIS-Export"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _safe(name):
    return re.sub(r"[^\w\- ]+", "", name).strip()[:60] or "Unterhaltung"


def export_conversation(conversations, ident, kind):
    with conversations.lock:
        row = conversations.db.execute("SELECT title FROM conversations WHERE id = ?", (ident,)).fetchone()
    if row is None:
        raise ValueError("Diese Unterhaltung gibt es nicht mehr.")
    title = row[0]
    items = conversations.messages(ident, 10000)
    stem = f"{time.strftime('%Y-%m-%d')} {_safe(title)}"
    folder = export_folder()
    if kind == "md":
        path = folder / f"{stem}.md"
        path.write_text(conversations.export(ident), encoding="utf-8")
        return path
    if kind == "docx":
        import docx
        from docx.shared import Pt, RGBColor

        document = docx.Document()
        document.add_heading(title, level=1)
        for item in items:
            label = document.add_paragraph()
            run = label.add_run("Sir" if item["role"] == "user" else "J.A.R.V.I.S.")
            run.bold = True
            run.font.color.rgb = RGBColor(0xB0, 0x7A, 0x1E) if item["role"] == "user" else RGBColor(0x1F, 0x6E, 0x9C)
            for paragraph in item["text"].split("\n"):
                document.add_paragraph(paragraph).paragraph_format.space_after = Pt(2)
        path = folder / f"{stem}.docx"
        document.save(path)
        return path
    body = "".join(
        f"<section class='{'sir' if item['role'] == 'user' else 'jarvis'}'><h3>"
        f"{'Sir' if item['role'] == 'user' else 'J.A.R.V.I.S.'}</h3><p>{html.escape(item['text']).replace(chr(10), '<br>')}</p></section>"
        for item in items)
    page = (f"<!doctype html><html lang='de'><meta charset='utf-8'><title>{html.escape(title)}</title><style>"
            "body{font:15px/1.5 'Segoe UI',sans-serif;max-width:820px;margin:2rem auto;color:#10202c}"
            "h1{color:#0b3a57}section{margin:0 0 1rem;padding:.6rem .9rem;border-left:4px solid #3a8fc4;background:#f3f8fb}"
            "section.sir{border-color:#d49a2a;background:#fbf6ec}h3{margin:0 0 .3rem;font-size:.8rem;letter-spacing:.08em;"
            f"text-transform:uppercase}}</style><h1>{html.escape(title)}</h1>{body}</html>")
    html_path = folder / f"{stem}.html"
    html_path.write_text(page, encoding="utf-8")
    if kind == "html":
        return html_path
    edge = next((path for path in (
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
    ) if path.is_file()), None) or shutil.which("msedge")
    if not edge:
        raise ValueError("Für PDF wird Microsoft Edge benötigt. Die HTML-Datei wurde gespeichert.")
    pdf_path = folder / f"{stem}.pdf"
    with tempfile.TemporaryDirectory(prefix="jarvis-pdf-") as profile:
        subprocess.run([str(edge), "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf_path}", html_path.as_uri()], timeout=90, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    html_path.unlink(missing_ok=True)
    if not pdf_path.is_file():
        raise ValueError("PDF konnte nicht erstellt werden.")
    return pdf_path


def open_folder(path):
    try:
        os.startfile(str(path.parent if path.is_file() else path))  # noqa: S606 – lokaler Explorer
    except (OSError, AttributeError):
        pass


# ---------------------------------------------------------------- Kurzbefehle
class Shortcuts:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            items = json.loads(self.path.read_text(encoding="utf-8"))
            return [item for item in items if isinstance(item, dict) and item.get("phrase") and item.get("steps")]
        except (OSError, ValueError):
            return []

    def save(self, phrase, steps, ident=None):
        phrase = re.sub(r"\s+", " ", str(phrase or "")).strip(" .!?")[:80]
        steps = [str(step).strip()[:1000] for step in (steps or []) if str(step).strip()][:12]
        if not phrase or not steps:
            raise ValueError("Bitte ein Stichwort und mindestens einen Schritt eingeben.")
        items = [item for item in self.load() if item["id"] != ident]
        try:
            from jarvis.routinen import kern
        except ImportError:
            kern = str.casefold
        if any(item["phrase"].casefold() == phrase.casefold() or kern(item["phrase"]) == kern(phrase) for item in items):
            raise ValueError("Eine Routine mit diesem Stichwort gibt es schon (auch „X“ und „X-Modus“ gelten als gleich).")
        items.append({"id": ident or uuid.uuid4().hex[:10], "phrase": phrase, "steps": steps})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def delete(self, ident):
        items = self.load()
        weg = next((item for item in items if item["id"] == ident), None)
        if weg is not None:
            # Gelöschte Routinen landen im Papierkorb von Solaris (System › Papierkorb) und lassen sich zurückholen.
            # Erst sichern, dann löschen – klappt das Sichern nicht, bleibt die Routine erhalten.
            from werkzeuge.speicher import in_papierkorb

            in_papierkorb("routine", weg["phrase"], weg)
        self.path.write_text(json.dumps([item for item in items if item["id"] != ident], ensure_ascii=False,
                                        indent=2), encoding="utf-8")

    def restore(self, item):
        items = [entry for entry in self.load() if entry["id"] != item.get("id")]
        phrase = str(item.get("phrase", ""))
        try:
            from jarvis.routinen import kern
        except ImportError:
            kern = str.casefold
        if any(entry["phrase"].casefold() == phrase.casefold() or kern(entry["phrase"]) == kern(phrase) for entry in items):
            item = {**item, "phrase": phrase + " (wiederhergestellt)"}
        items.append(item)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def match(self, prompt):
        text = re.sub(r"^(?:(?:hey|hallo|ok)\s+)?(?:jarvis|computer)?[\s,]*", "", str(prompt).casefold()).strip(" .!?")
        return next((item for item in self.load() if item["phrase"].casefold() == text), None)


# ---------------------------------------------------------------- Verbrauch
class Usage:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def load(self):
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"total": {}, "days": {}}

    def add(self, provider, prompt_tokens, answer_tokens):
        with self.lock:
            data = self.load()
            today = date.today().isoformat()
            for bucket in (data.setdefault("total", {}), data.setdefault("days", {}).setdefault(today, {})):
                entry = bucket.setdefault(provider, {"anfragen": 0, "eingabe": 0, "ausgabe": 0})
                entry["anfragen"] += 1
                entry["eingabe"] += int(prompt_tokens)
                entry["ausgabe"] += int(answer_tokens)
            data["days"] = dict(sorted(data["days"].items())[-31:])
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def summary(self):
        data = self.load()
        return {"heute": data.get("days", {}).get(date.today().isoformat(), {}), "gesamt": data.get("total", {})}

    def reset(self):
        with self.lock:
            self.path.write_text(json.dumps({"total": {}, "days": {}}), encoding="utf-8")


def estimate_tokens(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return max(1, len(text) // 4)


UPLOADS = Uploads(DATA / "uploads")
SHORTCUTS = Shortcuts(DATA / "kurzbefehle.json")
USAGE = Usage(DATA / "verbrauch.json")
