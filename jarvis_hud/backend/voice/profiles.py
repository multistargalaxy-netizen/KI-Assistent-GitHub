import logging
import re
import textwrap
from pathlib import Path

import numpy as np
from runtime_config import whisper_cpu_only

LOG = logging.getLogger("uvicorn.error")
ROOT = Path(__file__).resolve().parents[2]
PROJECT_SAMPLE = ROOT.parent / "voice_sample/jarvis.wav"
CLONE_SAMPLE = PROJECT_SAMPLE
VOICES = {"en": "bm_george", "de": "de_DE-kerstin-medium"}
CHOICE_FILE = ROOT / ".runtime/voice/stimmen.json"
# Deutsche Piper-Stimmen: Schlüssel → (Anzeige, Modellname, Ordner bei rhasspy/piper-voices)
GERMAN_VOICES = {
    "kerstin": ("Kerstin – weiblich", "de_DE-kerstin-medium", "de/de_DE/kerstin/medium/"),
    "thorsten": ("Thorsten – männlich", "de_DE-thorsten-high", "de/de_DE/thorsten/high/"),
    "thorsten_schnell": ("Thorsten – männlich, schneller", "de_DE-thorsten-medium", "de/de_DE/thorsten/medium/"),
    "thorsten_lebhaft": ("Thorsten – männlich, lebhaft", "de_DE-thorsten_emotional-medium", "de/de_DE/thorsten_emotional/medium/"),
    "ramona": ("Ramona – weiblich, einfach", "de_DE-ramona-low", "de/de_DE/ramona/low/"),
    "karlsson": ("Karlsson – männlich, einfach", "de_DE-karlsson-low", "de/de_DE/karlsson/low/"),
    "pavoque": ("Pavoque – männlich, einfach", "de_DE-pavoque-low", "de/de_DE/pavoque/low/"),
    "eva": ("Eva – weiblich, einfach", "de_DE-eva_k-x_low", "de/de_DE/eva_k/x_low/"),
}
# Englische Kokoro-Stimmen (alle in voices-v1.0.bin enthalten)
ENGLISH_VOICES = {
    "bm_george": "George – britisch, männlich", "bm_lewis": "Lewis – britisch, männlich",
    "bm_daniel": "Daniel – britisch, männlich", "bf_emma": "Emma – britisch, weiblich",
    "bf_isabella": "Isabella – britisch, weiblich", "am_michael": "Michael – amerikanisch, männlich",
    "am_adam": "Adam – amerikanisch, männlich", "af_heart": "Heart – amerikanisch, weiblich",
    "af_bella": "Bella – amerikanisch, weiblich",
}
_CHOICE = {"mtime": None, "value": {"de": "kerstin", "en": "bm_george"}}
_DEFAULT_CHOICE = {"de": "kerstin", "en": "bm_george"}


def voice_choice():
    """Gewählte deutsche und englische Stimme (aus .runtime/voice/stimmen.json)."""
    import json

    try:
        mtime = CHOICE_FILE.stat().st_mtime
    except OSError:
        return dict(_DEFAULT_CHOICE)
    if mtime != _CHOICE["mtime"]:
        try:
            data = json.loads(CHOICE_FILE.read_text(encoding="utf-8"))
            value = {key: item for key, item in data.items() if isinstance(key, str) and isinstance(item, str)}
            value["de"] = value.get("de") if value.get("de") in GERMAN_VOICES else "kerstin"
            value["en"] = value.get("en") if value.get("en") in ENGLISH_VOICES else "bm_george"
            _CHOICE["value"] = value  # weitere Sprachen: Piper-Schlüssel, z. B. "fr": "fr_FR-siwis-medium"
        except (OSError, ValueError, AttributeError):
            _CHOICE["value"] = dict(_DEFAULT_CHOICE)
        _CHOICE["mtime"] = mtime
    return dict(_CHOICE["value"])


def save_choice(language, key):
    import json

    choice = voice_choice()
    choice[language] = key
    CHOICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHOICE_FILE.write_text(json.dumps(choice), encoding="utf-8")
    return choice
XTTS_OPTIONS = {"temperature": 0.65, "repetition_penalty": 2.5, "speed": 1.0}


def compatible_transformers(torch):
    """coqui-tts 0.27 imports isin_mps_friendly, which transformers 5 removed; provide the torch.isin equivalent."""
    import transformers.pytorch_utils as utils

    if not hasattr(utils, "isin_mps_friendly"):
        def isin_mps_friendly(elements, test_elements):
            if not torch.is_tensor(test_elements):
                test_elements = torch.tensor(test_elements, device=elements.device)
            return torch.isin(elements, test_elements)

        utils.isin_mps_friendly = isin_mps_friendly


def free_gpu_for_voice():
    """Kleine Grafikkarte: Ollama-Modelle kurz aus dem Grafikspeicher nehmen, damit die eigene Stimme flüssig läuft.

    Ollama lädt das Modell bei der nächsten Frage selbst wieder (dauert dann 2–3 Sekunden länger).
    Ein Modell, das gerade noch rechnet, gibt Ollama erst nach dieser Anfrage frei.
    """
    import json
    import os
    import urllib.request

    host = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434").replace("0.0.0.0", "127.0.0.1")
    if not host.startswith("http"):
        host = "http://" + host
    loaded = []
    try:
        with urllib.request.urlopen(host + "/api/ps", timeout=1.5) as response:
            loaded = [item.get("name") for item in json.load(response).get("models", []) if item.get("size_vram")]
        for name in filter(None, loaded):
            request = urllib.request.Request(host + "/api/generate", data=json.dumps({"model": name, "keep_alive": 0}).encode(),
                                             headers={"Content-Type": "application/json"})
            urllib.request.urlopen(request, timeout=5).read()
    except Exception as error:  # nie die Sprachausgabe blockieren
        LOG.debug("Grafikspeicher für die Stimme nicht freigegeben: %s", error)
    return host, [name for name in loaded if name and "embed" not in name]


def reload_after_voice(host, names):
    """Nach dem Sprechen das Denkmodell im Hintergrund wieder laden – die nächste Antwort kommt dann ohne Wartezeit."""
    import json
    import threading
    import urllib.request

    def run():
        for name in names[:1]:
            try:
                request = urllib.request.Request(host + "/api/generate", data=json.dumps({"model": name}).encode(),
                                                 headers={"Content-Type": "application/json"})
                urllib.request.urlopen(request, timeout=60).read()
            except Exception as error:
                LOG.debug("Denkmodell nicht vorgeladen: %s", error)

    if names:
        threading.Thread(target=run, name="DenkmodellVorladen", daemon=True).start()


def pcm(samples):
    return (np.clip(np.nan_to_num(samples), -1, 1) * 32767).astype("<i2").tobytes()


class VoiceProfiles:
    def __init__(self, file):
        self.file = file
        self.piper = {}
        self.kokoro = None
        self.xtts = None
        self.clone = None
        self.last_error = None

    def synthesize(self, text, language, stop, profile):
        text = re.sub(r"!?\[([^\]]+)\]\([^\n)]*\)", r"\1", text)
        text = re.sub(r"(^|\s)[#>*_]+(?=\s|\w)", r"\1", text).replace(chr(96), "")[:4000]
        if not text.strip() or stop.is_set():
            return
        if profile == "uk":
            yield from self.british(text, stop)
        elif profile == "clone":
            started = False
            try:
                for chunk in self.cloned(text, language, stop):
                    started = True
                    yield chunk
            except (ImportError, RuntimeError, OSError, AttributeError, TypeError) as error:
                if started:
                    raise
                # XTTS could not start: speak with the clear default voice instead of failing silently.
                LOG.warning("XTTS-v2 nicht verfügbar (%s: %s). Standardstimme wird verwendet.", type(error).__name__, error)
                self.last_error = f"XTTS-v2 nicht verfügbar: {error}"
                yield from self.standard(text, language, stop)
        else:
            yield from self.standard(text, language, stop)

    def release_clone(self):
        """Drop the cached XTTS speaker latents and model and free GPU memory."""
        self.clone = None
        model, self.xtts = self.xtts, None
        del model
        import sys

        torch = sys.modules.get("torch")
        if torch is not None:
            try:
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass

    def standard(self, text, language, stop):
        if language == "en":
            yield from self.british(text, stop)
            return
        if language not in (None, "de"):
            # Weitere Sprachen: die gewählte Piper-Stimme dieser Sprache
            key = voice_choice().get(language)
            if key and (self.file_exists(f"tts/{key}.onnx") and self.file_exists(f"tts/{key}.onnx.json")):
                yield from self.piper_speak(key, text, stop, 1.0)
                return
            LOG.warning("Keine Stimme für %s geladen – spreche mit der deutschen Stimme.", language)
        voice = GERMAN_VOICES[voice_choice()["de"]][1]
        try:
            self.file(f"tts/{voice}.onnx")
            self.file(f"tts/{voice}.onnx.json")
        except Exception:
            voice = VOICES["de"]  # gewählte Stimme noch nicht geladen: Kerstin
        # Etwas ruhigeres Tempo für Deutsch, gleichmäßige Lautstärke.
        text = re.sub(r"\bJ\.A\.R\.V\.I\.S\.?(?!\w)", "Dschaarwis", text, flags=re.IGNORECASE)
        yield from self.piper_speak(voice, text, stop, 1.08, prepared=True)

    def file_exists(self, relative):
        try:
            self.file(relative)
            return True
        except Exception:
            return False

    def piper_speak(self, voice, text, stop, length_scale, prepared=False):  # noqa: ARG002
        if voice not in self.piper:
            from piper import PiperVoice

            model = f"tts/{voice}.onnx"
            self.piper[voice] = PiperVoice.load(self.file(model), config_path=self.file(model + ".json"))
            self.piper[voice].use_tashkeel = False
        from piper.config import SynthesisConfig

        config = SynthesisConfig(length_scale=length_scale, volume=0.72)
        text = re.sub(r"\bJarvis\b", "Dschaarwis", text, flags=re.IGNORECASE)
        chunks = iter(self.piper[voice].synthesize(text, syn_config=config))
        while not stop.is_set():
            chunk = next(chunks, None)
            if chunk is None:
                return
            yield chunk.audio_int16_bytes, chunk.sample_rate

    def british(self, text, stop):
        if self.kokoro is None:
            from kokoro_onnx import Kokoro

            self.kokoro = Kokoro(str(self.file("kokoro/kokoro-v1.0.onnx")),
                                  str(self.file("kokoro/voices-v1.0.bin")))
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            for part in textwrap.wrap(sentence, width=290, break_long_words=False, break_on_hyphens=False):
                if stop.is_set():
                    return
                english = voice_choice()["en"]
                samples, rate = self.kokoro.create(part, voice=english, lang="en-gb" if english.startswith("b") else "en-us", speed=1.0)
                yield pcm(samples), rate

    def cloned(self, text, language, stop):
        from . import sample

        if not sample.valid(CLONE_SAMPLE):
            # Never start XTTS without a valid reference: that produces distorted speech.
            raise FileNotFoundError(f"Keine gültige XTTS-Sprachprobe: {CLONE_SAMPLE}")
        from .models import small_gpu

        unloaded = free_gpu_for_voice() if small_gpu() else None
        try:
            yield from self._cloned(text, language, stop)
        finally:
            if unloaded:
                reload_after_voice(*unloaded)

    def _cloned(self, text, language, stop):
        if self.xtts is None:
            import torch

            compatible_transformers(torch)
            from TTS.tts.configs.xtts_config import XttsConfig
            from TTS.tts.models.xtts import Xtts

            device = "cuda" if torch.cuda.is_available() and not whisper_cpu_only() else "cpu"
            path = self.file("xtts/config.json")
            for name in ("model.pth", "vocab.json"):
                self.file(f"xtts/{name}")
            config = XttsConfig()
            config.load_json(str(path))
            model = Xtts.init_from_config(config)
            model.load_checkpoint(config, checkpoint_dir=str(path.parent), eval=True, use_deepspeed=False)
            self.xtts = model.to(device)
        import torch

        model = self.xtts
        stamp = CLONE_SAMPLE.stat()
        key = (stamp.st_size, stamp.st_mtime_ns)
        with torch.inference_mode():
            if self.clone is None or self.clone[0] != key:
                latents = model.get_conditioning_latents(audio_path=[str(CLONE_SAMPLE)])
                self.clone = (key, *latents)
            _, gpt, speaker = self.clone
            from .models import small_gpu

            sparse = small_gpu()
            rate = model.config.audio.output_sample_rate
            # Größere Stücke und ein kurzer Vorlauf: die Stimme startet minimal später, ruckelt dafür nicht.
            chunks = iter(model.inference_stream(text, language, gpt, speaker, enable_text_splitting=True,
                                                 stream_chunk_size=40 if sparse else 24, **XTTS_OPTIONS))
            waiting, waited = [], 0
            lead = int(rate * (1.1 if sparse else 0.45))
            while not stop.is_set():
                chunk = next(chunks, None)
                if chunk is None:
                    if waiting:
                        yield pcm(np.concatenate(waiting)), rate
                    return
                samples = chunk.detach().cpu().numpy().reshape(-1)
                if lead:
                    waiting.append(samples)
                    waited += len(samples)
                    if waited >= lead:
                        yield pcm(np.concatenate(waiting)), rate
                        waiting, lead = [], 0
                    continue
                yield pcm(samples), rate
