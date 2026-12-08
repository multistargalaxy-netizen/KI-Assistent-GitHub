"""Install voice model files explicitly during Windows setup."""

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from .models import VoiceModels

HF = "https://huggingface.co/"
WAKE = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"


def huggingface(repo, prefix=""):
    return HF + repo + "/resolve/main/" + prefix


GROUPS = {
    "Wake-Words": ("wake", WAKE, ("hey_jarvis_v0.1.onnx", "melspectrogram.onnx", "embedding_model.onnx")),
    "Whisper": ("large-v3-turbo", huggingface("dropbox-dash/faster-whisper-large-v3-turbo"),
                ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json", "vocabulary.json")),
    "Piper": ("tts", huggingface("rhasspy/piper-voices", "de/de_DE/kerstin/medium/"),
              ("de_DE-kerstin-medium.onnx", "de_DE-kerstin-medium.onnx.json")),
    "Piper (männlich)": ("tts", huggingface("rhasspy/piper-voices", "de/de_DE/thorsten/high/"),
                         ("de_DE-thorsten-high.onnx", "de_DE-thorsten-high.onnx.json")),
    "Kokoro": ("kokoro", KOKORO, ("kokoro-v1.0.onnx", "voices-v1.0.bin")),
    "ECAPA": ("ecapa", huggingface("speechbrain/spkrec-ecapa-voxceleb"),
              ("hyperparams.yaml", "embedding_model.ckpt", "mean_var_norm_emb.ckpt", "classifier.ckpt", "label_encoder.txt")),
    "XTTS-v2": ("xtts", huggingface("coqui/XTTS-v2"), ("config.json", "model.pth", "vocab.json")),
    "Whisper (klein)": ("small", huggingface("Systran/faster-whisper-small"),
                        ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")),
    "Gedächtnis-Suche": ("e5-small", huggingface("Xenova/multilingual-e5-small"), ("onnx/model_quantized.onnx", "tokenizer.json")),
}
EXTRAS = {"ECAPA", "XTTS-v2"}
NUR_CLOUD = {"Gedächtnis-Suche"}  # nur im Cloud-Modus nötig (lokal sucht Ollama mit nomic-embed-text)


def present(path):
    return path.is_file() and path.stat().st_size > 0


def download(client, url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            total = int(response.headers.get("content-length") or 0)
            loaded, reported = 0, -10
            with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as file:
                temporary = Path(file.name)
                for block in response.iter_bytes(1024 * 1024):
                    file.write(block)
                    loaded += len(block)
                    # Fortschritt für den Installer (nur bei größeren Dateien, alle 10 %)
                    if total > 20 * 1024 * 1024:
                        percent = loaded * 100 // total
                        if percent >= reported + 10:
                            reported = percent
                            print(f"       Lade {target.name} ... {percent} % ({loaded >> 20} von {total >> 20} MB)", flush=True)
        if not present(temporary):
            raise ValueError(f"Leere Modelldatei: {target.name}")
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def download_voice(key):
    """Eine deutsche Piper-Stimme nachladen (beim Auswählen in den Einstellungen)."""
    from .profiles import GERMAN_VOICES

    _label, model, folder = GERMAN_VOICES[key]
    root = VoiceModels().root
    with httpx.Client(timeout=httpx.Timeout(60, connect=10), follow_redirects=True) as client:
        for name in (f"{model}.onnx", f"{model}.onnx.json"):
            target = root / "tts" / name
            if not present(target):
                download(client, huggingface("rhasspy/piper-voices", folder) + name, target)


def download_piper(key):
    """Beliebige Piper-Stimme aus dem Verzeichnis nachladen (für weitere Sprachen)."""
    from .sprachen import catalog

    entry = catalog().get(key)
    if not entry:
        raise ValueError(f"Stimme {key} ist im Verzeichnis nicht bekannt.")
    root = VoiceModels().root
    with httpx.Client(timeout=httpx.Timeout(60, connect=10), follow_redirects=True) as client:
        for path in entry.get("files", {}):
            if path.endswith((".onnx", ".onnx.json")):
                target = root / "tts" / path.rsplit("/", 1)[-1]
                if not present(target):
                    download(client, huggingface("rhasspy/piper-voices") + path, target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extras", action="store_true")
    parser.add_argument("--ohne-xtts", action="store_true", help="Stimmenklonen-Modell (1,8 GB) auslassen")
    parser.add_argument("--gedaechtnis", action="store_true", help="kleine Gedächtnis-Suche für den Cloud-Modus laden")
    parser.add_argument("--klein", action="store_true", help="Sparmodus: kleine statt große Spracherkennung laden")
    parser.add_argument("--check-asr", choices=("auto", "cpu"))
    args = parser.parse_args()
    models = VoiceModels()
    if args.check_asr:
        device = models.probe_transcription(cpu_only=args.check_asr == "cpu")
        print(f"ASR_DEVICE={device}", flush=True)
        return
    root = models.root
    with httpx.Client(timeout=httpx.Timeout(45, connect=10), follow_redirects=True) as client:
        for label, (folder, source, paths) in GROUPS.items():
            if (label in EXTRAS and not args.extras or label == "XTTS-v2" and args.ohne_xtts
                    or label in NUR_CLOUD and not args.gedaechtnis
                    or label == "Whisper" and args.klein or label == "Whisper (klein)" and not args.klein):
                continue
            for name in paths:
                target = root / folder / name
                if not present(target):
                    print(f"Lade {label}: {name}", flush=True)
                    download(client, source + name, target)
            print(f"{label}: bereit", flush=True)


if __name__ == "__main__":
    main()
