"""Zustand des PyGPT-Bereichs: Modus, Preset, Unterhaltungen und Dateianhänge.

Alles bleibt lokal unter .runtime/studio. PyGPT-Presets aus userdata/presets werden
nur gelesen und erscheinen als eigene Einträge.
"""

import base64
import html
import io
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

try:
    from runtime_config import EDITION_ROOT
except ImportError:  # Tests ohne Editionsordner
    EDITION_ROOT = Path(__file__).resolve().parents[3]

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".runtime" / "studio"
MAX_UPLOAD = 8 * 1024 * 1024
MAX_FILE_TEXT = 12000
MAX_PROMPT_TEXT = 14000
MAX_ATTACHMENTS = 6

MODES = {
    "chat": {
        "label": "Chat", "hint": "Normales Gespräch. Werkzeuge nur bei echten Aufträgen.",
        "system": "", "tools": "auto",
    },
    "completion": {
        "label": "Vervollständigen", "hint": "Setzt deinen Text direkt fort, ohne Werkzeuge.",
        "system": "Setze den Text des Nutzers direkt und nahtlos fort. Keine Einleitung, keine Rückfrage, keine Erklärung.",
        "tools": "none",
    },
    "files": {
        "label": "Mit Dateien chatten", "hint": "Antwortet aus angehängten Dateien und deiner Dokumentenbibliothek.",
        "system": "Beantworte die Frage ausschließlich anhand der angehängten Dateien und der Dokumentenbibliothek. "
                  "Steht die Antwort dort nicht, sage das ehrlich.",
        "tools": "none", "documents": True,
    },
    "research": {
        "label": "Recherche", "hint": "Sucht im Internet und nennt die Quellen.",
        "system": "Recherchiere mit web_research im Internet, bevor du antwortest, und nenne die wichtigsten Quellen.",
        "tools": "all",
    },
    "vision": {
        "label": "Vision", "hint": "Schaut sich Bildschirm oder Fenster an.",
        "system": "Sieh dir mit analyze_screen den Bildschirm oder das genannte Fenster an, bevor du antwortest.",
        "tools": "all",
    },
    "agent": {
        "label": "Agent", "hint": "Erledigt Aufgaben in mehreren Schritten mit allen Werkzeugen.",
        "system": "Arbeite als Agent: Zerlege die Aufgabe in Schritte, nutze nacheinander die passenden Werkzeuge, "
                  "bis sie erledigt ist, und berichte am Ende kurz, was du getan hast.",
        "tools": "all",
    },
    "expert": {
        "label": "Experten", "hint": "Architekt, Ausführer und Prüfer arbeiten zusammen.",
        "system": "Übergib größere Aufgaben mit deep_task an das Expertenteam (Architekt, Ausführer, Prüfer). "
                  "Einfache Fragen beantwortest du direkt.",
        "tools": "all",
    },
    "computer": {
        "label": "Computer steuern", "hint": "Bedient Programme selbstständig, jede Aktion mit Freigabe.",
        "system": "Der Nutzer möchte, dass du den Computer bedienst. Nutze autonomous_task, inspect_app, "
                  "find_and_click oder desktop_control.",
        "tools": "all", "autonomy": True,
    },
    "image": {
        "label": "Bild-Prompts", "hint": "Schreibt ausführliche Bildbeschreibungen. Ein lokales Bildmodell ist noch nicht installiert.",
        "system": "Schreibe zu jedem Wunsch einen ausführlichen, gut strukturierten Bild-Prompt auf Englisch "
                  "(Motiv, Stil, Licht, Kamera, Farben) und darunter eine kurze deutsche Erklärung.",
        "tools": "none",
    },
}

BUILTIN_PRESETS = [
    {"id": "jarvis", "name": "J.A.R.V.I.S. (Standard)", "prompt": "", "temperature": 0.2},
    {"id": "translator", "name": "Übersetzer", "temperature": 0.1,
     "prompt": "Du bist ein professioneller Übersetzer. Übersetze den Text des Nutzers. Deutsch wird ins Englische "
               "übersetzt, jede andere Sprache ins Deutsche. Gib nur die Übersetzung aus."},
    {"id": "coder", "name": "Programmierer", "temperature": 0.1,
     "prompt": "Du bist ein erfahrener Softwareentwickler. Antworte präzise, zeige vollständigen, lauffähigen Code "
               "in Markdown-Codeblöcken und erkläre kurz die wichtigen Stellen."},
    {"id": "teacher", "name": "Lehrer", "temperature": 0.4,
     "prompt": "Du bist ein geduldiger Lehrer. Erkläre Schritt für Schritt in einfacher Sprache mit Beispielen und "
               "prüfe am Ende mit einer kurzen Frage, ob es verstanden wurde."},
    {"id": "writer", "name": "Texter & Korrektor", "temperature": 0.6,
     "prompt": "Du bist ein deutscher Texter und Lektor. Verbessere Rechtschreibung, Grammatik und Stil, "
               "oder schreibe auf Wunsch neue Texte. Gib die fertige Fassung zuerst aus."},
    {"id": "summarizer", "name": "Zusammenfasser", "temperature": 0.2,
     "prompt": "Fasse Texte und Dateien in klaren deutschen Stichpunkten zusammen: Kernaussage, wichtigste Fakten, "
               "offene Punkte."},
    {"id": "analyst", "name": "Recherche-Analyst", "temperature": 0.3,
     "prompt": "Du bist ein sorgfältiger Analyst. Trenne Fakten von Vermutungen, nenne Quellen und bewerte "
               "Vor- und Nachteile ausgewogen."},
]

MODEL_HINTS = {
    "qwen2.5:7b": "Schnell, passt komplett in 8 GB Grafikspeicher (empfohlen)",
    "qwen2.5:14b": "Klüger, etwas langsamer",
    "qwen2.5:32b": "Sehr klug, auf 8 GB Grafikkarte aber sehr langsam",
    "qwen2.5-coder:32b": "Spezialist für Programmcode, langsam",
    "qwen2.5vl:latest": "Kann Bilder sehen, für Vision",
}

TOOL_LABELS = {
    "app_control": "Oberfläche bedienen", "open_windows_app": "Programme starten", "run_powershell": "Windows-Steuerung",
    "desktop_control": "Desktop & Screenshot", "file_manager": "Dateien & Ordner", "system_telemetry": "Systemwerte",
    "analyze_screen": "Bildschirm ansehen", "find_and_click": "Element anklicken", "watch_window": "Fenster beobachten",
    "web_research": "Internetsuche", "browser_autopilot": "Browser steuern", "morning_briefing": "Briefing",
    "local_agenda": "Termine & Aufgaben", "local_timer": "Timer & Erinnerungen", "mail_assistant": "E-Mail",
    "media_control": "Musik & Lautstärke", "create_new_skill": "Neue Fähigkeit (Skill)", "deep_task": "Expertenteam",
    "home_assistant": "Smart Home", "inspect_app": "Programm untersuchen", "autonomous_task": "Computer selbst bedienen",
    "build_custom_project": "Projekte bauen (FORGE)", "self_evolve_system": "Sich selbst erweitern",
}

TEXT_SUFFIXES = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".toml", ".log",
    ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".scss", ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs",
    ".php", ".rb", ".sh", ".bat", ".ps1", ".sql", ".kt", ".swift", ".lua", ".r", ".tex", ".rtf", ".srt", ".vtt",
}


def _clean(text, limit):
    text = text.replace("\r\n", "\n").replace("\x00", "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return (text[:limit] + "\n[… gekürzt …]") if len(text) > limit else text


def extract_text(name, data):
    """Text aus einer hochgeladenen Datei holen. Wirft ValueError mit verständlicher Meldung."""
    suffix = Path(name).suffix.casefold()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        pages = []
        for page in reader.pages[:80]:
            pages.append(page.extract_text() or "")
        text = "\n".join(pages)
        if not text.strip():
            raise ValueError("Die PDF enthält keinen lesbaren Text (vermutlich nur gescannte Bilder).")
        return text
    if suffix == ".docx":
        import docx

        document = docx.Document(io.BytesIO(data))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(parts)
    if suffix in {".html", ".htm"}:
        raw = data.decode("utf-8", errors="replace")
        raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
        return html.unescape(re.sub(r"<[^>]+>", " ", raw))
    if suffix in TEXT_SUFFIXES or not suffix:
        for encoding in ("utf-8", "cp1252", "latin-1"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
    raise ValueError(f"Dateityp {suffix or 'ohne Endung'} wird noch nicht unterstützt. "
                     "Möglich sind Text, Code, Markdown, CSV, JSON, HTML, PDF und Word (.docx).")


class Conversations:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, mode TEXT, preset TEXT,
                created REAL NOT NULL, updated REAL NOT NULL, pinned INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, conversation TEXT NOT NULL, role TEXT NOT NULL,
                text TEXT NOT NULL, created REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation, id);
        """)
        self.db.commit()
        self.merge_restore(path.parent / "wiederherstellen.sqlite3")

    def merge_restore(self, source):
        """Gerettete Unterhaltungen einlesen (z. B. nach versehentlichem Löschen) und Datei danach umbenennen."""
        if not source.is_file():
            return
        try:
            backup = sqlite3.connect(f"file:{source.as_posix()}?immutable=1", uri=True)
            conversations = backup.execute("SELECT id, title, mode, preset, created, updated, pinned FROM conversations").fetchall()
            messages = backup.execute("SELECT conversation, role, text, created FROM messages ORDER BY id").fetchall()
            backup.close()
            with self.lock:
                for row in conversations:
                    if self.db.execute("SELECT 1 FROM conversations WHERE id = ?", (row[0],)).fetchone() is None:
                        self.db.execute("INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?, ?)", row)
                        self.db.executemany("INSERT INTO messages (conversation, role, text, created) VALUES (?, ?, ?, ?)",
                                            [item for item in messages if item[0] == row[0]])
                self.db.commit()
            source.replace(source.with_name(f"wiederhergestellt-{int(time.time())}.sqlite3"))
        except (sqlite3.Error, OSError):
            pass

    def create(self, title, mode, preset):
        now = time.time()
        ident = uuid.uuid4().hex[:12]
        with self.lock:
            self.db.execute("INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?, 0)",
                            (ident, title[:120] or "Neue Unterhaltung", mode, preset, now, now))
            self.db.commit()
        return ident

    def exists(self, ident):
        with self.lock:
            return self.db.execute("SELECT 1 FROM conversations WHERE id = ?", (ident,)).fetchone() is not None

    def add(self, ident, role, text):
        now = time.time()
        with self.lock:
            self.db.execute("INSERT INTO messages (conversation, role, text, created) VALUES (?, ?, ?, ?)",
                            (ident, role, text, now))
            self.db.execute("UPDATE conversations SET updated = ? WHERE id = ?", (now, ident))
            self.db.commit()

    def rename(self, ident, title):
        with self.lock:
            self.db.execute("UPDATE conversations SET title = ? WHERE id = ?", (title[:120], ident))
            self.db.commit()

    def pin(self, ident, pinned):
        with self.lock:
            self.db.execute("UPDATE conversations SET pinned = ? WHERE id = ?", (1 if pinned else 0, ident))
            self.db.commit()

    def delete(self, ident, save_to_trash):
        with self.lock, self.db:
            info = self.db.execute("SELECT title, mode, preset, pinned FROM conversations WHERE id = ?", (ident,)).fetchone()
            if info is None:
                raise ValueError("Dieses Gespräch gibt es nicht mehr.")
            rows = self.db.execute(
                "SELECT role, text FROM messages WHERE conversation = ? ORDER BY id", (ident,),
            ).fetchall()
            title, mode, preset, pinned = info
            save_to_trash("gespraech", title, {
                "titel": title, "modus": mode, "preset": preset, "pinned": bool(pinned),
                "nachrichten": [{"role": role, "text": text} for role, text in rows],
            })
            self.db.execute("DELETE FROM messages WHERE conversation = ?", (ident,))
            self.db.execute("DELETE FROM conversations WHERE id = ?", (ident,))

    def listing(self, query=""):
        sql = ("SELECT c.id, c.title, c.mode, c.updated, c.pinned, COUNT(m.id) FROM conversations c "
               "LEFT JOIN messages m ON m.conversation = c.id ")
        args = []
        if query:
            sql += ("WHERE c.title LIKE ? OR c.id IN (SELECT conversation FROM messages WHERE text LIKE ?) ")
            args = [f"%{query}%", f"%{query}%"]
        sql += "GROUP BY c.id ORDER BY c.pinned DESC, c.updated DESC LIMIT 200"
        with self.lock:
            rows = self.db.execute(sql, args).fetchall()
        return [{"id": row[0], "title": row[1], "mode": row[2], "updated": row[3], "pinned": bool(row[4]),
                 "count": row[5]} for row in rows]

    def restore(self, data):
        ident, now = uuid.uuid4().hex[:12], time.time()
        title = data["titel"] + " (wiederhergestellt)"
        with self.lock, self.db:
            self.db.execute("INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?, ?)", (
                ident, title[:120], data.get("modus") or "chat", data.get("preset") or "jarvis",
                now, now, int(bool(data.get("pinned"))),
            ))
            self.db.executemany("INSERT INTO messages (conversation, role, text, created) VALUES (?, ?, ?, ?)", (
                (ident, item["role"], item["text"], now) for item in data.get("nachrichten", [])
            ))
        return ident

    def messages(self, ident, limit=200):
        with self.lock:
            rows = self.db.execute(
                "SELECT id, role, text FROM messages WHERE conversation = ? ORDER BY id DESC LIMIT ?", (ident, limit)
            ).fetchall()
        return [{"id": f"s{row[0]}", "role": row[1], "text": row[2]} for row in reversed(rows)]

    def search_messages(self, query, limit=8):
        words = [word for word in re.findall(r"\w{3,}", str(query).casefold())][:6]
        if not words:
            return []
        sql = ("SELECT c.title, m.role, m.text, m.created FROM messages m JOIN conversations c ON c.id = m.conversation "
               "WHERE " + " OR ".join("LOWER(m.text) LIKE ?" for _ in words) + " ORDER BY m.created DESC LIMIT ?")
        with self.lock:
            rows = self.db.execute(sql, [f"%{word}%" for word in words] + [limit]).fetchall()
        return [{"unterhaltung": row[0], "von": "Nutzer" if row[1] == "user" else "JARVIS",
                 "datum": time.strftime("%d.%m.%Y %H:%M", time.localtime(row[3])), "text": row[2][:600]} for row in rows]

    def export(self, ident):
        with self.lock:
            row = self.db.execute("SELECT title FROM conversations WHERE id = ?", (ident,)).fetchone()
        if row is None:
            return None
        lines = [f"# {row[0]}", ""]
        for item in self.messages(ident, 10000):
            lines += [f"**{'Sir' if item['role'] == 'user' else 'J.A.R.V.I.S.'}:**", item["text"], ""]
        return "\n".join(lines)


class Studio:
    def __init__(self, data=DATA):
        self.data = data
        self.data.mkdir(parents=True, exist_ok=True)
        self.conversations = Conversations(data / "conversations.sqlite3")
        self.state_path = data / "state.json"
        self.presets_path = data / "presets.json"
        state = self._read(self.state_path, {})
        self.mode = state.get("mode") if state.get("mode") in MODES else "chat"
        self.preset = state.get("preset") or "jarvis"
        # Nach jedem Neustart beginnt der Chat leer. Alte Unterhaltungen bleiben unter „Gespräche“ gespeichert.
        self.conversation = None
        self.attachments = []
        # "menu": Modus/Preset gelten nur im PyGPT-Menü. "global": per Zuruf überall aktiv.
        self.scope = state.get("scope") if state.get("scope") in {"menu", "global"} else "menu"
        self.chat_model = state.get("chat_model") or None
        self.disabled_tools = [name for name in state.get("disabled_tools", []) if isinstance(name, str)]
        self.tool_catalog = []  # wird von jarvis.main mit (Name, Beschreibung) gefüllt
        from .extras import clean_settings

        self.settings = clean_settings(state.get("settings"))
        self.collection = state.get("collection") or None

    # ---------- Hilfen ----------
    @staticmethod
    def _read(path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _save_state(self):
        payload = {"mode": self.mode, "preset": self.preset, "conversation": self.conversation,
                   "chat_model": self.chat_model, "scope": self.scope, "settings": self.settings,
                   "collection": self.collection, "disabled_tools": self.disabled_tools}
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.state_path)

    def user_presets(self):
        items = self._read(self.presets_path, [])
        return [item for item in items if isinstance(item, dict) and item.get("id") and item.get("name")]

    def pygpt_presets(self):
        folder = EDITION_ROOT / "userdata" / "presets"
        found = []
        if not folder.is_dir():
            return found
        for path in sorted(folder.glob("*.json")):
            if path.stem.startswith("current."):
                continue
            data = self._read(path, {})
            prompt = str(data.get("prompt") or "").strip()
            name = str(data.get("name") or path.stem).strip()
            if not prompt:
                continue
            found.append({"id": f"pygpt:{path.stem}", "name": f"{name} (PyGPT)", "prompt": prompt[:8000],
                          "temperature": float(data.get("temperature") or 0.3), "source": "pygpt"})
        return found

    def presets(self):
        builtin = [{**item, "source": "builtin"} for item in BUILTIN_PRESETS]
        own = [{**item, "source": "user"} for item in self.user_presets()]
        return builtin + own + self.pygpt_presets()

    def current_preset(self):
        return next((item for item in self.presets() if item["id"] == self.preset), BUILTIN_PRESETS[0])

    # ---------- Zustand für das HUD ----------
    def state(self):
        return {
            "mode": self.mode,
            "scope": self.scope,
            "modes": [{"id": key, "label": value["label"], "hint": value["hint"]} for key, value in MODES.items()],
            "preset": self.current_preset()["id"],
            "presets": self.presets(),
            "conversation": self.conversation,
            "conversations": self.conversations.listing(),
            "chat_model": self.chat_model,
            "models": self.installed_models(),
            "tools": [{"name": name, "description": description, "enabled": name not in self.disabled_tools,
                       "label": TOOL_LABELS.get(name, name.replace("_", " ").capitalize())}
                      for name, description in self.tool_catalog],
            **self.extra_state(),
            "attachments": [{"id": item["id"], "name": item["name"], "chars": len(item["text"]),
                             "cut": item["cut"]} for item in self.attachments],
        }

    # ---------- Weitere Bereiche ----------
    def extra_state(self):
        from .extras import IMAGES, KNOWLEDGE, SCHEDULER, SECRETS_STORE

        collections = KNOWLEDGE.collections()
        if self.collection and not any(item["id"] == self.collection for item in collections):
            self.collection = None
        return {
            "settings": self.settings,
            "secrets": SECRETS_STORE.status(),
            "collections": collections,
            "collection": self.collection,
            "documents": KNOWLEDGE.documents(self.collection) if self.collection else [],
            "schedule": SCHEDULER.load(),
            "images": IMAGES.gallery(),
            **self.media_state(),
        }

    @staticmethod
    def media_state():
        from .media import SHORTCUTS, USAGE

        return {"shortcuts": SHORTCUTS.load(), "usage": USAGE.summary()}

    def set_settings(self, data):
        from .extras import clean_settings

        self.settings = clean_settings({**self.settings, **(data if isinstance(data, dict) else {})})
        self._save_state()

    def set_collection(self, ident):
        self.collection = ident or None
        self._save_state()

    # ---------- Modelle und Werkzeuge ----------
    @staticmethod
    def installed_models():
        try:
            from runtime_config import model_directory

            library = model_directory() / "manifests" / "registry.ollama.ai" / "library"
        except Exception:
            return []
        found = []
        if library.is_dir():
            for folder in sorted(library.iterdir()):
                if not folder.is_dir():
                    continue
                for tag in sorted(folder.iterdir()):
                    name = f"{folder.name}:{tag.name}"
                    if "embed" in folder.name:
                        continue
                    found.append({"name": name, "hint": MODEL_HINTS.get(name, "")})
        return found

    def set_model(self, name):
        if name and not any(item["name"] == name for item in self.installed_models()):
            raise ValueError("Dieses Modell ist nicht installiert.")
        self.chat_model = name or None
        self._save_state()

    def set_tool(self, name, enabled):
        if not any(name == item for item, _ in self.tool_catalog):
            raise ValueError("Unbekanntes Werkzeug.")
        if name == "app_control" and not enabled:
            raise ValueError("Die Bedienung der Oberfläche bleibt immer an.")
        self.disabled_tools = sorted({*self.disabled_tools, name} if not enabled else set(self.disabled_tools) - {name})
        self._save_state()

    def save_drawing(self, encoded):
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            raise ValueError("Die Zeichnung konnte nicht gelesen werden.") from None
        if not data.startswith(b"\x89PNG") or len(data) > MAX_UPLOAD:
            raise ValueError("Ungültige Zeichnung.")
        folder = self.data / "zeichnungen"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / time.strftime("zeichnung-%Y%m%d-%H%M%S.png")
        path.write_bytes(data)
        return path

    # ---------- Chat-Anbindung ----------
    def active(self, tab=None):
        """Gilt der gewählte Modus gerade? Im Dialog außerhalb des Menüs nur, wenn per Zuruf eingeschaltet."""
        return self.scope == "global" or tab == "studio"

    def reset(self):
        self.mode = "chat"
        self.preset = "jarvis"
        self.scope = "menu"
        self.attachments = []
        self._save_state()

    def prompt_config(self, tab=None):
        active = self.active(tab)
        mode = MODES[self.mode if active else "chat"]
        preset = self.current_preset() if active else BUILTIN_PRESETS[0]
        system = ""
        if mode["system"]:
            system += f"\nAktiver Modus „{mode['label']}“: {mode['system']}"
        if preset.get("prompt"):
            system += f"\nAktives Preset „{preset['name']}“: {preset['prompt']}"
        if self.attachments:
            budget = MAX_PROMPT_TEXT
            parts = []
            for item in self.attachments:
                text = item["text"][:max(0, budget)]
                budget -= len(text)
                parts.append(f"### Datei: {item['name']}\n{text}")
                if budget <= 0:
                    break
            system += ("\nDer Nutzer hat folgende Dateien angehängt. Nutze sie für deine Antwort:\n"
                       + "\n\n".join(parts))
        from .extras import LENGTHS

        instruction, max_tokens = LENGTHS.get(self.settings.get("length"), ("", None))
        if instruction:
            system += f"\nAntwortlänge: {instruction}"
        try:
            temperature = float(preset.get("temperature", 0.2))
        except (TypeError, ValueError):
            temperature = 0.2
        if self.settings.get("creativity") is not None and not (active and preset.get("id") != "jarvis"):
            temperature = float(self.settings["creativity"])
        return {"system": system, "tools": mode["tools"], "documents": bool(mode.get("documents")),
                "disabled": set(self.disabled_tools), "model": self.chat_model, "max_tokens": max_tokens,
                "depth": int(self.settings.get("depth", 3)), "collection": self.collection if active else None,
                "autonomy": bool(mode.get("autonomy")), "temperature": min(1.5, max(0.0, temperature)),
                "mode": self.mode if active else "chat"}

    def record(self, prompt, answer):
        """Frage und Antwort in der aktuellen Unterhaltung speichern. Gibt True zurück, wenn eine neue entstand."""
        if not prompt or not answer:
            return False
        created = False
        if not self.conversation or not self.conversations.exists(self.conversation):
            title = re.sub(r"\s+", " ", prompt).strip()
            self.conversation = self.conversations.create(title[:60], self.mode, self.preset)
            self._save_state()
            created = True
        self.conversations.add(self.conversation, "user", prompt)
        self.conversations.add(self.conversation, "jarvis", answer)
        return created

    def turns_for(self, ident):
        """Die letzten Wortwechsel einer Unterhaltung als Modellverlauf."""
        items = self.conversations.messages(ident, 12)
        turns = []
        pending = None
        for item in items:
            if item["role"] == "user":
                pending = {"role": "user", "content": item["text"]}
            elif pending is not None:
                turns.append([pending, {"role": "assistant", "content": item["text"]}])
                pending = None
        return turns[-3:]

    # ---------- Aktionen aus dem HUD ----------
    def set_mode(self, mode, scope="menu"):
        if mode not in MODES:
            raise ValueError("Unbekannter Modus.")
        self.mode = mode
        self.scope = scope if mode != "chat" or self.preset != "jarvis" else "menu"
        self._save_state()

    def set_preset(self, ident, scope="menu"):
        if not any(item["id"] == ident for item in self.presets()):
            raise ValueError("Unbekanntes Preset.")
        self.preset = ident
        self.scope = scope if ident != "jarvis" or self.mode != "chat" else "menu"
        self._save_state()

    def save_preset(self, payload):
        name = str(payload.get("name") or "").strip()[:80]
        prompt = str(payload.get("prompt") or "").strip()[:8000]
        if not name:
            raise ValueError("Bitte einen Namen für das Preset eingeben.")
        try:
            temperature = min(1.5, max(0.0, float(payload.get("temperature", 0.3))))
        except (TypeError, ValueError):
            temperature = 0.3
        items = self.user_presets()
        ident = str(payload.get("id") or "")
        if not ident.startswith("user:"):
            ident = f"user:{uuid.uuid4().hex[:10]}"
        entry = {"id": ident, "name": name, "prompt": prompt, "temperature": temperature}
        items = [item for item in items if item["id"] != ident] + [entry]
        temporary = self.presets_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.presets_path)
        self.preset = ident
        self._save_state()
        return ident

    def delete_preset(self, ident):
        if not str(ident).startswith("user:"):
            raise ValueError("Nur eigene Presets lassen sich löschen.")
        items = [item for item in self.user_presets() if item["id"] != ident]
        self.presets_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        if self.preset == ident:
            self.preset = "jarvis"
            self._save_state()

    def new_conversation(self):
        self.conversation = None
        self._save_state()

    def open_conversation(self, ident):
        if not self.conversations.exists(ident):
            raise ValueError("Diese Unterhaltung gibt es nicht mehr.")
        self.conversation = ident
        self._save_state()
        return self.conversations.messages(ident)

    def delete_conversation(self, ident, save_to_trash):
        self.conversations.delete(ident, save_to_trash)
        if self.conversation == ident:
            self.conversation = None
            self._save_state()

    def attach(self, name, encoded):
        name = Path(str(name or "Datei")).name[:120]
        if len(self.attachments) >= MAX_ATTACHMENTS:
            raise ValueError(f"Höchstens {MAX_ATTACHMENTS} Dateien gleichzeitig anhängen.")
        try:
            data = base64.b64decode(encoded, validate=True)
        except (ValueError, TypeError):
            raise ValueError("Die Datei konnte nicht gelesen werden.") from None
        if not data:
            raise ValueError("Die Datei ist leer.")
        if len(data) > MAX_UPLOAD:
            raise ValueError("Die Datei ist größer als 8 MB.")
        text = extract_text(name, data)
        cleaned = _clean(text, MAX_FILE_TEXT)
        if not cleaned:
            raise ValueError("In der Datei steht kein lesbarer Text.")
        item = {"id": uuid.uuid4().hex[:8], "name": name, "text": cleaned, "cut": len(text.strip()) > MAX_FILE_TEXT}
        self.attachments.append(item)
        return item

    def attach_text(self, name, text, note=""):
        if len(self.attachments) >= MAX_ATTACHMENTS:
            raise ValueError(f"Höchstens {MAX_ATTACHMENTS} Dateien gleichzeitig anhängen.")
        cleaned = _clean(text, MAX_FILE_TEXT * 3)
        if not cleaned:
            raise ValueError("Aus der Datei konnte nichts gelesen werden.")
        item = {"id": uuid.uuid4().hex[:8], "name": Path(str(name)).name[:120] + (f" ({note})" if note else ""),
                "text": cleaned, "cut": len(text.strip()) > MAX_FILE_TEXT * 3}
        self.attachments.append(item)
        return item

    def detach(self, ident=None):
        self.attachments = [] if ident is None else [item for item in self.attachments if item["id"] != ident]


STUDIO = Studio()
