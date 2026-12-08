import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "ollama_models.json"
MODEL_SPECS = json.loads(CATALOG.read_text(encoding="utf-8"))
MODELS = {role: entry["name"] for role, entry in MODEL_SPECS.items()}
# The 32B chat model does not fit into an 8 GB GPU and answers take minutes. Prefer a fast model once installed.
FAST_CHAT = ("qwen2.5:7b", "qwen2.5:14b")


def _installed(name):
    from runtime_config import model_directory
    model, _, tag = name.partition(":")
    return (model_directory() / "manifests/registry.ollama.ai/library" / model / (tag or "latest")).is_file()


def _fast_chat():
    import os
    wanted = os.environ.get("JARVIS_CHAT_MODEL", "").strip()
    if wanted:
        return wanted
    if MODEL_SPECS["chat"].get("cpu_only") or MODELS["chat"] == "qwen2.5:1.5b":
        return None
    for name in FAST_CHAT:
        try:
            if _installed(name):
                return name
        except Exception:
            return None
    return None


MODELS["chat"] = _fast_chat() or MODELS["chat"]


def model_states(names, *, offline=False):
    return {
        role: {"name": name, "status": "offline" if offline else "ready" if (
            name in names or (":" not in name and f"{name}:latest" in names)
        ) else "missing"}
        for role, name in MODELS.items()
    }
