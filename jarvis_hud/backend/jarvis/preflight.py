import sys
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

from runtime_config import ROOT, configure
from voice.setup_assets import GROUPS, present

IMPORTS = (
    "main", "llm.brain_router", "jarvis.tools", "jarvis.mcp_bridge.client", "autonomous.autonomous_executor",
    "advanced.telegram_bridge", "advanced.home_assistant", "advanced.deep_task", "assistant.service",
    "memory.documents", "memory.store", "self_upgrade.desktop_backend", "self_upgrade.skills",
    "vision.service", "voice.service", "voice.shutdown_dialog", "web.browser", "web.research",
    "forge", "core.startup_diagnostics", "autonomous.control_overlay", "self_upgrade.evolution", "pystray",
    "httpx", "openai", "websockets", "psutil", "win32gui", "pythoncom", "comtypes",
    "pywinauto", "pyautogui", "pycaw", "PIL", "piper", "sounddevice", "openwakeword",
    "pocketsphinx", "faster_whisper", "kokoro_onnx", "faiss", "pypdf", "docx", "ddgs",
    "mcp", "jsonschema", "referencing", "telegram", "playwright.async_api", "apscheduler",
    "winrt.windows.media.control", "webview",
)

def main():
    healthy = sys.version_info[:2] == (3, 12)
    if not healthy:
        print("Python 3.12 ist erforderlich.")
    for name in IMPORTS:
        try:
            import_module(name)
        except Exception as error:
            print(f"Import fehlgeschlagen: {name} ({type(error).__name__})")
            healthy = False
    print(f"Kernimporte: {'bereit' if healthy else 'fehlerhaft'}")
    try:
        from jarvis.mcp_bridge.config import read_config
        from jarvis.tools import REGISTRY, SCHEMAS
        from llm.brain_router import configured
        from voice.profiles import CLONE_SAMPLE

        schema_names = [schema["function"]["name"] for schema in SCHEMAS]
        assert sorted(schema_names) == sorted(REGISTRY), "Tool-Registry und Schemas stimmen nicht ueberein."
        print(f"Tool-Registry: {len(schema_names)} eingebaute Werkzeuge")
        config = read_config(ROOT / "mcp_servers.json")
        env = configure()
        print(f"MCP: {sum(item.enabled for item in config.mcpServers.values())} aktive Konfigurationen")
        print(f"Telegram: {'konfiguriert' if env.get('TELEGRAM_BOT_TOKEN') and env.get('ALLOWED_USER_ID') else 'aus'}")
        print(f"Home Assistant: {'konfiguriert' if env.get('HA_URL') and env.get('HA_TOKEN') else 'aus'}")
        print("Hybrid: " + (", ".join(configured(env)) or "Ollama lokal"))
        root = Path(env.get("JARVIS_VOICE_MODELS") or ROOT / "backend/voice/models").expanduser()
        for label, (folder, _, files) in GROUPS.items():
            print(f"{label}: {'Dateien vorhanden' if all(present(root / folder / file) for file in files) else 'Modelldateien fehlen'}")
        optional = tuple(name for name in ("torch", "torchaudio", "speechbrain", "TTS") if find_spec(name) is None)
        print("Voice-Erweiterungen: " + ("fehlt " + ", ".join(optional) if optional else "Pakete vorhanden"))
        print(f"XTTS Referenz: {'vorhanden' if CLONE_SAMPLE.is_file() else 'fehlt'}")
    except Exception as error:
        print(f"Projektkonfiguration konnte nicht geprueft werden ({type(error).__name__}).")
        healthy = False
    return 0 if healthy else 1


if __name__ == "__main__":
    raise SystemExit(main())
