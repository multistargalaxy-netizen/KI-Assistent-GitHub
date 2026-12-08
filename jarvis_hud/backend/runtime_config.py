import json
import os
from hashlib import sha256
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
INSTALLATION = sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()[:16]
EDITION_ROOT = ROOT.parent
HUD_PORT = int(os.environ.get("JARVIS_EDITION_HUD_PORT", "8766"))
OLLAMA_PORT = int(os.environ.get("JARVIS_OLLAMA_PORT", "11434"))
OLLAMA_ORIGIN = f"http://127.0.0.1:{OLLAMA_PORT}"


def developer_mode():
    try:
        version = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(version, dict) and version.get("distribution") == "developer"


def require_developer():
    if not developer_mode():
        raise ValueError("Diese Funktion gehört zur Entwickler-Version. Unter Einstellungen › Entwicklung & Vorschläge kannst du dem Team einen Vorschlag schicken.")


def configure():
    return {**{key: value for key, value in dotenv_values(ROOT / ".env").items() if value is not None}, **os.environ}


def ollama_cpu_only():
    return _installed_cpu_mode("cpu_only")


def whisper_cpu_only():
    return ollama_cpu_only() or _installed_cpu_mode("asr_cpu_only")


def _installed_cpu_mode(option):
    try:
        models = json.loads((ROOT / "ollama_models.json").read_text(encoding="utf-8-sig"))
        return models["chat"].get(option) is True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def model_directory():
    return EDITION_ROOT / "OllamaModels"


def portable_environment():
    runtime = ROOT / ".runtime"
    paths = [location for location in (ROOT / "Node", ROOT / "Git/cmd") if location.is_dir()]
    if paths:
        os.environ["PATH"] = os.pathsep.join([*(str(location) for location in paths), os.environ.get("PATH", "")])
    options = {
        "TEMP": "temp",
        "TMP": "temp",
        "npm_config_cache": "npm-cache",
        "HF_HOME": "model-cache",
        "TORCH_HOME": "torch-cache",
    }
    for key, name in options.items():
        location = runtime / name
        location.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(location)
