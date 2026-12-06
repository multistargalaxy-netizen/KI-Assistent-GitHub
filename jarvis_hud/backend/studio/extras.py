"""Weitere PyGPT-Funktionen im JARVIS-Design.

Feinabstimmung, Zugänge (API-Schlüssel), Wissensarchiv (mehrere Dokument-Indexe mit Volltextsuche),
Zeitplaner (geplante Aufgaben) und Bildschmiede (Bilderzeugung). Alles liegt lokal unter .runtime/studio.
"""

import base64
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from .core import DATA, MAX_UPLOAD, extract_text, TEXT_SUFFIXES

LOGGER = logging.getLogger(__name__)

# ---------------------------------------------------------------- Feinabstimmung
SETTINGS_DEFAULT = {"length": "normal", "depth": 3, "font": 1.0, "creativity": None,
                    "style": "adaptiv", "humor": True, "rough": False, "flirt": False, "freigabe": "faehigkeiten",
                    "baumeister": "lokal", "baumeister_hinweis": "offen",
                    "antwort_abo": None, "lernbuch": True, "vorbauen": False, "vorbauen_limit": 2,
                    "fehler_auto": True, "fehler_schwelle": 10, "diktat_taste": "rstrg", "oberflaeche": "zentrale", "kern_ansicht": "auge"}
# Freigabe-Modus für Selbst-Bauen: immer fragen, kleine Fähigkeiten automatisch, alles automatisch.
FREIGABE = ("fragen", "faehigkeiten", "alles")
# Taste fürs Diktieren (siehe voice/diktat.py)
DIKTAT_TASTEN = ("rstrg", "pause", "rollen", "f9", "f10", "strg_win", "aus")
LENGTHS = {
    "kurz": ("Antworte sehr knapp in höchstens zwei bis drei Sätzen.", 400),
    "normal": ("", None),
    "ausfuehrlich": ("Antworte ausführlich, gründlich und gut gegliedert.", None),
}


def clean_settings(data):
    result = dict(SETTINGS_DEFAULT)
    if isinstance(data, dict):
        if data.get("length") in LENGTHS:
            result["length"] = data["length"]
        try:
            result["depth"] = min(10, max(1, int(data.get("depth", 3))))
        except (TypeError, ValueError):
            pass
        try:
            result["font"] = min(1.5, max(0.8, float(data.get("font", 1.0))))
        except (TypeError, ValueError):
            pass
        if data.get("style") in {"adaptiv", "hoeflich", "film", "bissig"}:
            result["style"] = data["style"]
        if data.get("freigabe") in FREIGABE:
            result["freigabe"] = data["freigabe"]
        if data.get("kern_ansicht") in ("auge", "kern"):
            result["kern_ansicht"] = data["kern_ansicht"]
        if data.get("oberflaeche") in ("zentrale", "klassisch"):
            result["oberflaeche"] = data["oberflaeche"]
        if data.get("diktat_taste") in DIKTAT_TASTEN:
            result["diktat_taste"] = data["diktat_taste"]
        if data.get("baumeister") in ("lokal", "claude", "codex"):
            result["baumeister"] = data["baumeister"]
        if data.get("baumeister_hinweis") in ("offen", "nie"):
            result["baumeister_hinweis"] = data["baumeister_hinweis"]
        if data.get("antwort_abo") in (None, "claude", "codex"):
            result["antwort_abo"] = data.get("antwort_abo")
        for key in ("lernbuch", "vorbauen", "fehler_auto"):
            if isinstance(data.get(key), bool):
                result[key] = data[key]
        try:
            result["vorbauen_limit"] = min(5, max(1, int(data.get("vorbauen_limit", 2))))
        except (TypeError, ValueError):
            pass
        try:
            result["fehler_schwelle"] = min(50, max(1, int(data.get("fehler_schwelle", 10))))
        except (TypeError, ValueError):
            pass
        for key in ("humor", "rough", "flirt"):
            if isinstance(data.get(key), bool):
                result[key] = data[key]
        value = data.get("creativity")
        if value is not None:
            try:
                result["creativity"] = min(1.5, max(0.0, float(value)))
            except (TypeError, ValueError):
                result["creativity"] = None
    return result


# ---------------------------------------------------------------- Zugänge
SECRETS = {
    "OPENAI_API_KEY": "OpenAI (Bilder mit DALL·E)",
    "GEMINI_API_KEY": "Google Gemini (kostenlose Stufe)",
    "GROQ_API_KEY": "Groq (kostenlose Stufe)",
    "OPENROUTER_API_KEY": "OpenRouter (kostenlose Modelle)",
    "GITHUB_TOKEN": "GitHub (Repos und Issues)",
    "SLACK_WEBHOOK_URL": "Slack (Nachrichten per Webhook)",
    "TELEGRAM_BOT_TOKEN": "Telegram-Bot",
    "SD_WEBUI_URL": "Stable Diffusion WebUI (lokal, z. B. http://127.0.0.1:7860)",
    "OPENAI_CHAT_MODEL": "OpenAI als Gehirn – Modellname, z. B. gpt-4.1-mini (kostenpflichtig, braucht OpenAI-Schlüssel)",
    "ANTHROPIC_API_KEY": "Claude (Anthropic) als Gehirn – Schlüssel (kostenpflichtig)",
    "ANTHROPIC_CHAT_MODEL": "Claude-Modellname, z. B. claude-sonnet-4-5",
    "WOLFRAM_APP_ID": "Wolfram Alpha – App-ID",
    "CALENDAR_ICS_URLS": "Online-Kalender – private iCal-Adressen (z. B. Google-Kalender), mit Leerzeichen getrennt",
    "GOOGLE_MAPS_EMBED_KEY": "Google Street View in der Welt-Karte – eigener Schlüssel für die Maps Embed API (kostenlos)",
}
CONFIRMS = {"GEMINI_API_KEY": "GEMINI_FREE_TIER_CONFIRMED", "GROQ_API_KEY": "GROQ_FREE_TIER_CONFIRMED"}


class Secrets:
    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {key: str(value) for key, value in data.items() if key in SECRETS and value}
        except (OSError, ValueError):
            return {}

    def save(self, key, value):
        if key not in SECRETS:
            raise ValueError("Unbekannter Zugang.")
        data = self.load()
        value = str(value or "").strip()
        if value:
            if len(value) > 2000:
                raise ValueError("Der Schlüssel ist zu lang.")
            data[key] = value
        else:
            data.pop(key, None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def env(self):
        data = self.load()
        result = dict(data)
        for key, confirm in CONFIRMS.items():
            if data.get(key):
                result[confirm] = "true"
        return result

    def status(self):
        data = self.load()
        plain = {"SD_WEBUI_URL", "OPENAI_CHAT_MODEL", "ANTHROPIC_CHAT_MODEL"}
        return [{"key": key, "label": label, "set": bool(data.get(key)), "plain": key in plain,
                 "hint": data.get(key, "") if key in plain else
                 ((data[key][:4] + "…" + data[key][-3:]) if len(data.get(key, "")) > 10 else ("gesetzt" if data.get(key) else ""))}
                for key, label in SECRETS.items()]


# ---------------------------------------------------------------- Wissensarchiv
class Knowledge:
    CHUNK = 1200

    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS collections (id TEXT PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, collection TEXT NOT NULL, name TEXT NOT NULL,
                source TEXT, chars INTEGER NOT NULL, added REAL NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(text, document UNINDEXED, collection UNINDEXED,
                tokenize='unicode61 remove_diacritics 2');
        """)
        self.db.commit()

    def collections(self):
        with self.lock:
            rows = self.db.execute(
                "SELECT c.id, c.name, COUNT(d.id), COALESCE(SUM(d.chars), 0) FROM collections c "
                "LEFT JOIN documents d ON d.collection = c.id GROUP BY c.id ORDER BY c.name").fetchall()
        return [{"id": row[0], "name": row[1], "documents": row[2], "chars": row[3]} for row in rows]

    def documents(self, collection):
        with self.lock:
            rows = self.db.execute("SELECT id, name, source, chars FROM documents WHERE collection = ? ORDER BY added DESC",
                                   (collection,)).fetchall()
        return [{"id": row[0], "name": row[1], "source": row[2] or "", "chars": row[3]} for row in rows]

    def create(self, name):
        name = str(name or "").strip()[:80]
        if not name:
            raise ValueError("Bitte einen Namen für die Sammlung eingeben.")
        ident = uuid.uuid4().hex[:10]
        with self.lock:
            self.db.execute("INSERT INTO collections VALUES (?, ?, ?)", (ident, name, time.time()))
            self.db.commit()
        return ident

    def delete(self, collection):
        with self.lock:
            self.db.execute("DELETE FROM chunks WHERE collection = ?", (collection,))
            self.db.execute("DELETE FROM documents WHERE collection = ?", (collection,))
            self.db.execute("DELETE FROM collections WHERE id = ?", (collection,))
            self.db.commit()

    def remove_document(self, document):
        with self.lock:
            self.db.execute("DELETE FROM chunks WHERE document = ?", (document,))
            self.db.execute("DELETE FROM documents WHERE id = ?", (document,))
            self.db.commit()

    def _exists(self, collection):
        with self.lock:
            return self.db.execute("SELECT 1 FROM collections WHERE id = ?", (collection,)).fetchone() is not None

    def add_text(self, collection, name, text, source=""):
        if not self._exists(collection):
            raise ValueError("Diese Sammlung gibt es nicht.")
        text = re.sub(r"\s+\n", "\n", text.replace("\r\n", "\n")).strip()
        if not text:
            raise ValueError(f"„{name}“ enthält keinen lesbaren Text.")
        ident = uuid.uuid4().hex[:12]
        parts = []
        paragraphs = re.split(r"\n{2,}", text)
        current = ""
        for paragraph in paragraphs:
            if len(current) + len(paragraph) > self.CHUNK and current:
                parts.append(current)
                current = ""
            while len(paragraph) > self.CHUNK:
                parts.append(paragraph[:self.CHUNK])
                paragraph = paragraph[self.CHUNK:]
            current = (current + "\n\n" + paragraph).strip()
        if current:
            parts.append(current)
        with self.lock:
            self.db.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)",
                            (ident, collection, name[:160], source[:400], len(text), time.time()))
            self.db.executemany("INSERT INTO chunks (text, document, collection) VALUES (?, ?, ?)",
                                [(part, ident, collection) for part in parts])
            self.db.commit()
        return len(parts)

    def add_upload(self, collection, name, encoded):
        data = base64.b64decode(encoded, validate=True)
        if len(data) > MAX_UPLOAD * 3:
            raise ValueError("Die Datei ist größer als 24 MB.")
        return self.add_text(collection, Path(name).name, extract_text(name, data), "Upload")

    def add_folder(self, collection, folder):
        root = Path(str(folder or "").strip().strip('"'))
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("Bitte einen vorhandenen Ordner mit vollständigem Pfad angeben, z. B. C:\\Users\\Name\\Dokumente.")
        added = 0
        skipped = 0
        for path in sorted(root.rglob("*")):
            if added >= 400:
                break
            if not path.is_file() or path.suffix.casefold() not in TEXT_SUFFIXES | {".pdf", ".docx", ".html", ".htm"}:
                continue
            try:
                if path.stat().st_size > MAX_UPLOAD * 3:
                    skipped += 1
                    continue
                self.add_text(collection, path.name, extract_text(path.name, path.read_bytes()), str(path))
                added += 1
            except Exception:
                skipped += 1
        return added, skipped

    def search(self, query, collection=None, limit=5):
        words = re.findall(r"\w{3,}", str(query).casefold())[:12]
        if not words:
            return []
        expression = " OR ".join(f'"{word}"' for word in words)
        sql = ("SELECT chunks.text, documents.name, bm25(chunks) AS score FROM chunks "
               "JOIN documents ON documents.id = chunks.document WHERE chunks MATCH ?")
        args = [expression]
        if collection:
            sql += " AND chunks.collection = ?"
            args.append(collection)
        sql += " ORDER BY score LIMIT ?"
        args.append(limit)
        with self.lock:
            try:
                rows = self.db.execute(sql, args).fetchall()
            except sqlite3.OperationalError:
                return []
        return [{"text": row[0], "document": row[1]} for row in rows]


# ---------------------------------------------------------------- Zeitplaner
class Scheduler:
    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()

    def load(self):
        try:
            items = json.loads(self.path.read_text(encoding="utf-8"))
            return [item for item in items if isinstance(item, dict) and item.get("id")]
        except (OSError, ValueError):
            return []

    def _write(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def create(self, prompt, at=None, interval=None, title=None):
        prompt = str(prompt or "").strip()[:2000]
        if not prompt:
            raise ValueError("Bitte angeben, was JARVIS tun soll.")
        interval = int(interval) if interval not in (None, "", 0, "0") else None
        if interval is not None and not 5 <= interval <= 60 * 24 * 31:
            raise ValueError("Wiederholung zwischen 5 Minuten und 31 Tagen wählen.")
        if at:
            try:
                due = datetime.fromisoformat(str(at)).astimezone()
            except ValueError:
                raise ValueError("Zeitpunkt bitte als Datum und Uhrzeit angeben.") from None
        elif interval:
            due = datetime.now().astimezone() + timedelta(minutes=interval)
        else:
            raise ValueError("Bitte einen Zeitpunkt oder eine Wiederholung angeben.")
        item = {"id": uuid.uuid4().hex[:10], "title": (title or prompt)[:80], "prompt": prompt,
                "due": due.isoformat(timespec="minutes"), "interval": interval, "enabled": True, "last": None}
        with self.lock:
            self._write(self.load() + [item])
        return item

    def delete(self, ident):
        with self.lock:
            self._write([item for item in self.load() if item["id"] != ident])

    def toggle(self, ident, enabled):
        with self.lock:
            items = self.load()
            for item in items:
                if item["id"] == ident:
                    item["enabled"] = bool(enabled)
            self._write(items)

    def due(self):
        """Fällige Aufgaben zurückgeben und ihren nächsten Termin setzen."""
        now = datetime.now().astimezone()
        fired = []
        with self.lock:
            items = self.load()
            keep = []
            for item in items:
                try:
                    when = datetime.fromisoformat(item["due"])
                except (KeyError, ValueError):
                    continue
                if item.get("enabled", True) and when <= now:
                    fired.append(dict(item))
                    item["last"] = now.isoformat(timespec="minutes")
                    if item.get("interval"):
                        step = timedelta(minutes=int(item["interval"]))
                        while when <= now:
                            when += step
                        item["due"] = when.isoformat(timespec="minutes")
                    else:
                        continue  # einmalige Aufgabe ist erledigt
                keep.append(item)
            if fired:
                self._write(keep)
        return fired


# ---------------------------------------------------------------- Bildschmiede
class Images:
    def __init__(self, folder):
        self.folder = folder

    def gallery(self, limit=24):
        if not self.folder.is_dir():
            return []
        files = sorted(self.folder.glob("*.png"), key=lambda path: path.stat().st_mtime, reverse=True)[:limit]
        return [{"name": path.name, "prompt": path.with_suffix(".txt").read_text(encoding="utf-8")[:300]
                 if path.with_suffix(".txt").is_file() else ""} for path in files]

    def path(self, name):
        path = (self.folder / Path(str(name)).name)
        if path.suffix != ".png" or not path.is_file():
            raise ValueError("Bild nicht gefunden.")
        return path

    def save(self, data, prompt):
        self.folder.mkdir(parents=True, exist_ok=True)
        name = time.strftime("bild-%Y%m%d-%H%M%S.png")
        path = self.folder / name
        path.write_bytes(data)
        path.with_suffix(".txt").write_text(prompt, encoding="utf-8")
        return path

    async def generate(self, http, secrets, prompt, size="1024x1024"):
        prompt = str(prompt or "").strip()[:1500]
        if not prompt:
            raise ValueError("Bitte beschreiben, was auf dem Bild sein soll.")
        keys = secrets.load()
        webui = keys.get("SD_WEBUI_URL", "").rstrip("/") or "http://127.0.0.1:7860"
        width, height = (int(value) for value in size.split("x"))
        # 1) Lokales Stable Diffusion (Automatic1111/Forge-WebUI mit --api), falls es läuft.
        try:
            response = await http.post(f"{webui}/sdapi/v1/txt2img", json={
                "prompt": prompt, "steps": 28, "width": min(width, 1024), "height": min(height, 1024)}, timeout=300)
            if response.status_code == 200 and response.json().get("images"):
                return self.save(base64.b64decode(response.json()["images"][0]), prompt), "Stable Diffusion (lokal)"
        except Exception:
            pass
        # 2) OpenAI-Bilder, wenn ein Schlüssel hinterlegt ist.
        if keys.get("OPENAI_API_KEY"):
            response = await http.post("https://api.openai.com/v1/images/generations", timeout=180, headers={
                "Authorization": f"Bearer {keys['OPENAI_API_KEY']}"}, json={
                "model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1})
            if response.status_code != 200:
                raise ValueError(f"OpenAI meldet {response.status_code}: {response.text[:200]}")
            return self.save(base64.b64decode(response.json()["data"][0]["b64_json"]), prompt), "OpenAI"
        raise ValueError("Kein Bildgenerator verfügbar. Starte eine lokale Stable-Diffusion-WebUI mit --api "
                         "(Adresse unter Zugänge) oder hinterlege einen OpenAI-Schlüssel unter Zugänge.")


SECRETS_STORE = Secrets(DATA / "zugaenge.json")
KNOWLEDGE = Knowledge(DATA / "wissen.sqlite3")
SCHEDULER = Scheduler(DATA / "zeitplan.json")
IMAGES = Images(DATA / "bilder")
