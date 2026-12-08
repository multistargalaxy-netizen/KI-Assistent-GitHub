import ast
import asyncio
import ctypes
import hashlib
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import traceback
from contextlib import closing
from html.parser import HTMLParser
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from runtime_config import OLLAMA_ORIGIN, ROOT, developer_mode, model_directory, ollama_cpu_only
from self_upgrade import evolution
from self_upgrade.skills import CreateSkill, SkillRegistry, validate

LOG = logging.getLogger("jarvis.diagnostics")
INDEX = Path("frontend/dist/index.html")
REPORT = ROOT / ".runtime/startup-diagnostics.json"
REPAIRS = ROOT / ".runtime/startup-repairs.json"
BASELINE = ROOT / ".runtime/evolution/healthy-backend.json"


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.files = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        for key in ("src", "href"):
            value = attributes.get(key, "")
            if value.startswith("/assets/") or value.startswith("./assets/"):
                self.files.append(value.lstrip("./"))


def hud_ok(root=ROOT):
    try:
        index = Assets()
        index.feed((root / INDEX).read_text(encoding="utf-8"))
        dist = (root / INDEX).parent
        return bool(index.files) and all((dist / name).resolve().is_relative_to(dist.resolve()) and
                                         (dist / name).is_file() for name in index.files)
    except (OSError, UnicodeError):
        return False


def source_files():
    for path in (ROOT / "backend").rglob("*.py"):
        parts = path.relative_to(ROOT).parts
        if not {"models", "__pycache__", "custom"} & set(parts) and path.resolve().is_relative_to(ROOT.resolve()):
            yield path.relative_to(ROOT)


def syntax_failures():
    broken = []
    for path in source_files():
        try:
            compile((ROOT / path).read_bytes(), str(path), "exec")
        except (OSError, SyntaxError):
            broken.append(path)
    return broken


def snapshot_healthy():
    paths = list(source_files())
    current = {path.as_posix(): evolution.digest(ROOT / path) for path in paths}
    previous = json.loads(BASELINE.read_bytes()) if BASELINE.is_file() else {}
    if previous.get("files") != current:
        commit = evolution.checkpoint(paths)
        evolution.write(BASELINE, json.dumps({"commit": commit, "files": current}).encode())


def restore_backend():
    broken = syntax_failures()
    if not broken or not BASELINE.is_file():
        return []
    snapshot = json.loads(BASELINE.read_bytes())
    commit = snapshot["commit"]
    if not re.fullmatch(r"[a-f0-9]{40,64}", commit):
        return []
    patch = {}
    for path in broken:
        if path.as_posix() not in snapshot["files"]:
            continue
        try:
            path = evolution.file_path(path.as_posix())
        except ValueError:
            continue
        source = evolution.git("show", f"{commit}:{path.as_posix()}")
        if hashlib.sha256(source).hexdigest() != snapshot["files"][path.as_posix()]:
            continue
        compile(source, str(path), "exec")
        patch[path] = source
    if not patch:
        return []
    commit = evolution.apply_upgrade(patch, {path: evolution.digest(ROOT / path) for path in patch})
    return [{"text": "Letzten geprüften Backend-Stand wiederhergestellt.", "checkpoint": commit[:8]}]


def custom_skills():
    folder = ROOT / "backend/skills/custom"
    found = {path.stem: path for path in folder.glob("*.py") if path.name != "__init__.py"}
    if folder.is_symlink() or folder.is_junction():
        return {}, ["Der Custom-Skill-Ordner ist eine Verknüpfung."]
    notes = []
    patch = {}
    database = ROOT / ".runtime/skills.sqlite3"
    if database.is_file():
        with closing(sqlite3.connect(database)) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='approved'").fetchone():
                for name, digest, metadata in db.execute("SELECT name,digest,metadata FROM approved"):
                    try:
                        spec = CreateSkill.model_validate_json(metadata)
                        validate(spec)
                        source = SkillRegistry.encode(spec)
                        if hashlib.sha256(source).hexdigest() != digest or f"custom_{spec.name}" != name:
                            raise ValueError("Skill-Freigabe widerspricht den gespeicherten Prüfdaten")
                        relative = evolution.file_path(f"backend/skills/custom/{name}.py")
                        found.pop(name, None)
                        path = ROOT / relative
                        if path.is_symlink():
                            raise ValueError("Verlinkte Skill-Datei")
                        if not path.is_file() or path.read_bytes() != source:
                            patch[relative] = source
                    except (OSError, ValueError):
                        notes.append(f"Skill-Freigabe für {name!s:.45} konnte nicht geprüft werden.")
    for name, path in found.items():
        try:
            ast.parse(path.read_bytes(), filename=path.name)
        except (OSError, SyntaxError):
            notes.append(f"{name} enthält einen Syntaxfehler und ist nicht geladen.")
        else:
            notes.append(f"{name} ist nicht als geprüft und freigegeben registriert.")
    return patch, notes


def native_prepare():
    if not developer_mode():
        if not hud_ok():
            try:
                with TemporaryDirectory(prefix=".jarvis-preflight-", dir=ROOT / "frontend") as directory:
                    staged = evolution.stage_frontend(Path(directory), {})
                    for asset in (staged / "assets").rglob("*"):
                        if asset.is_file():
                            evolution.write(ROOT / "frontend/dist" / asset.relative_to(staged), asset.read_bytes())
                    evolution.write(ROOT / INDEX, (staged / "index.html").read_bytes())
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                LOG.exception("Oberfläche konnte nicht neu gebaut werden")
        return
    repairs = []
    pending = ROOT / ".runtime/evolution/runtime-repair.json"
    try:
        if pending.is_file():
            repairs.append(json.loads(pending.read_bytes()))
            pending.unlink()
        repairs.extend(restore_backend())
        if not hud_ok():
            with TemporaryDirectory(prefix=".jarvis-preflight-", dir=ROOT / "frontend") as directory:
                staged = evolution.stage_frontend(Path(directory), {})
                patch, _ = custom_skills()
                original = {path: evolution.digest(ROOT / path) for path in (*patch, INDEX)}
                commit = evolution.apply_upgrade(patch, original, staged)
            repairs.append({"text": "HUD-Build aus den lokalen Quellen wiederhergestellt.", "checkpoint": commit[:8]})
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, sqlite3.Error):
        LOG.exception("Lokale Vorreparatur fehlgeschlagen")
    evolution.write(REPAIRS, json.dumps(repairs).encode())


def prepare_skills():
    if not developer_mode():
        return [], []
    repairs = json.loads(REPAIRS.read_bytes()) if REPAIRS.is_file() else []
    patch, notes = custom_skills()
    if patch:
        commit = evolution.apply_upgrade(patch, {path: evolution.digest(ROOT / path) for path in patch})
        repairs.append({"text": f"{len(patch)} freigegebene Custom-Skills wiederhergestellt.", "checkpoint": commit[:8]})
    return repairs, notes


class WaveFormat(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("format_tag", ctypes.c_uint16), ("channels", ctypes.c_uint16),
        ("sample_rate", ctypes.c_uint32), ("bytes_per_second", ctypes.c_uint32),
        ("block_align", ctypes.c_uint16), ("bits_per_sample", ctypes.c_uint16),
        ("extra_size", ctypes.c_uint16),
    ]


def audio_check():
    winmm = ctypes.WinDLL("winmm")
    found = {}
    for kind, query in (("input", winmm.waveInOpen), ("output", winmm.waveOutOpen)):
        query.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(WaveFormat),
                          ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32]
        query.restype = ctypes.c_uint
        for rate in (48000, 44100, 22050, 16000):
            pcm = WaveFormat(1, 1, rate, rate * 2, 2, 16, 0)
            # WAVE_FORMAT_QUERY asks the Windows device mapper without opening a stream.
            if query(None, 0xffffffff, ctypes.byref(pcm), 0, 0, 1) == 0:
                found[kind] = rate
                break
    return found


def backend_check():
    from jarvis.preflight import IMPORTS

    failures = [f"Syntaxfehler: {path.name}" for path in syntax_failures()]
    for name in IMPORTS:
        package = name.split(".", 1)[0]
        if name not in sys.modules and find_spec(package) is None:
            failures.append(f"Import {name}: Paket fehlt")
    return failures


def studio_check():
    """Kommandozentrale, Kreativlabor und Systemkern: Datenbanken, Zeitplan und Werkzeuge prüfen."""
    problems = []
    try:
        from studio import STUDIO
        from studio.extras import KNOWLEDGE, SCHEDULER, SECRETS_STORE
        from studio.media import SHORTCUTS, USAGE
        from studio.plugins import PLUGINS

        STUDIO.conversations.listing()
        KNOWLEDGE.collections()
        SCHEDULER.load()
        SECRETS_STORE.status()
        SHORTCUTS.load()
        USAGE.summary()
        for name, (model, _) in PLUGINS.items():
            model.model_json_schema()
    except Exception as error:
        problems.append(f"Kommandozentrale: {type(error).__name__}: {error}")
    return problems


def speech_installation_check():
    from voice.models import VoiceModels, gpu_memory_mb

    try:
        VoiceModels().check_whisper_files()
        speech_ok = True
    except FileNotFoundError:
        speech_ok = False
    return speech_ok, gpu_memory_mb()


class _CloudModus(Exception):
    pass


async def inspect(local_http, repairs, notes):
    backend = await asyncio.to_thread(backend_check)
    backend_ok = not backend
    if backend_ok and developer_mode():
        try:
            await asyncio.to_thread(snapshot_healthy)
        except (OSError, ValueError, subprocess.SubprocessError):
            notes.append("Grundstand für die automatische Git-Wiederherstellung konnte nicht gespeichert werden.")
    from llm import ki_modus
    cloud = ki_modus.nur_cloud()
    try:
        if cloud:
            raise _CloudModus  # Cloud-Modus: keine lokalen Denkmodelle nötig
        output = await local_http.get(f"{OLLAMA_ORIGIN}/api/tags", timeout=4)
        output.raise_for_status()
        installed = {item["name"].removesuffix(":latest") for item in output.json()["models"]}
        config = json.loads((ROOT / "ollama_models.json").read_bytes())
        required = {item["name"].removesuffix(":latest") for item in config.values()}
        models = sorted(required - installed)
    except _CloudModus:
        models = []
    except Exception:
        models = ["Ollama antwortet nicht"]
    installation = ["Ollama antwortet nicht."] if models == ["Ollama antwortet nicht"] else (
        ["Folgende Modelle fehlen: " + ", ".join(models) + "."] if models else []
    )
    try:
        speech_ok, gpu_mb = await asyncio.to_thread(speech_installation_check)
    except (OSError, ImportError, RuntimeError, ValueError):
        speech_ok, gpu_mb = False, 0
    if not speech_ok:
        installation.append("Das Modell für die Spracherkennung fehlt oder lässt sich nicht prüfen.")
    if 0 < gpu_mb < 4096 and not ollama_cpu_only() and not cloud:
        installation.append("Für deine Grafikkarte empfiehlt Solaris das kleinere Modell im Prozessorbetrieb.")
    try:
        audio = await asyncio.wait_for(asyncio.to_thread(audio_check), timeout=5)
    except (OSError, TimeoutError):
        audio = {}
    audio_ok = bool(audio.get("input") and audio.get("output"))
    audio_notes = []
    if not audio_ok:
        audio_notes.append("Windows-Standardmikrofon oder Audioausgabe antwortete nicht auf den Formatcheck.")
    build = await asyncio.to_thread(hud_ok)
    studio_problems = await asyncio.to_thread(studio_check)
    checks = [
        {"text": "Backend-Module", "ok": backend_ok},
        ({"text": "KI über Cloud-Zugang (kein lokales Modell)", "ok": True} if cloud else
         {"text": f"Ollama · {model_directory()}", "ok": not models}),
        {"text": "Sprachmodell", "ok": speech_ok},
        {"text": "Mikrofon und Audioausgabe", "ok": audio_ok},
        {"text": "Custom-Skills", "ok": not notes},
        {"text": "HUD-Build", "ok": build},
        {"text": "Kommandozentrale, Kreativlabor, Systemkern", "ok": not studio_problems},
    ]
    state = {"phase": "ready" if not installation and all(item["ok"] for item in checks) else "attention",
             "installation": installation,
             "checks": checks, "repairs": repairs, "notes": [*backend, *models, *audio_notes, *notes, *studio_problems], "undo": bool(repairs and evolution.LAST.is_file())}
    await asyncio.to_thread(evolution.write, REPORT, json.dumps(state, ensure_ascii=False).encode())
    return state


def incident(error):
    for frame in reversed(traceback.extract_tb(error.__traceback__)):
        path = Path(frame.filename).resolve()
        if path.is_relative_to(ROOT.resolve()):
            relative = path.relative_to(ROOT)
            try:
                relative = evolution.file_path(relative.as_posix())
            except ValueError:
                continue
            if len(relative.parts) > 2 and relative.parts[1] not in {"core", "self_upgrade"}:
                return relative, frame.lineno, type(error).__name__
    return None
