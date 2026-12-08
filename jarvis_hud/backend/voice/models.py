import logging
import os
import re
from pathlib import Path
from threading import Lock
from runtime_config import configure, whisper_cpu_only

from .audio import rms
from .profiles import VoiceProfiles

# Laute ohne Inhalt (Husten, Räuspern, Lachen …), die Whisper gern als Wort ausgibt.
LOG = logging.getLogger(__name__)

NOISE_WORDS = {
    "cough", "coughs", "coughing", "hust", "husten", "hustet", "huste", "räusper", "räuspern", "hm", "hmm", "hmmm", "mhm",
    "äh", "ähm", "öhm", "uh", "uhm", "um", "umm", "ah", "oh", "ooh", "eh", "laugh", "laughs", "laughing", "lachen", "lacht",
    "haha", "hahaha", "music", "applause", "applaus", "sigh", "seufz", "seufzt", "sneeze", "niesen", "niest",
    "hatschi", "breathing", "atmen", "atmet", "clears", "throat", "silence", "stille", "noise", "geräusch", "geräusche",
}


def hotwords() -> str:
    """Name des Assistenten plus eigene Begriffe und Namen aus dem Lernbuch, damit Whisper sie richtig hört."""
    words = ["Jarvis"]
    try:
        import identitaet

        if identitaet.custom():
            words = [identitaet.name()]
    except Exception:
        pass
    try:
        from studio.lernen import vocabulary

        return " ".join([*words, *vocabulary(30)])
    except Exception:
        return " ".join(words)


_GPU_MB = None


def gpu_memory_mb() -> int:
    """Grafikspeicher der NVIDIA-Karte in MB (0 ohne NVIDIA-Karte). Einmal ermittelt, dann gemerkt."""
    global _GPU_MB
    if _GPU_MB is None:
        _GPU_MB = 0
        try:
            import subprocess

            result = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                                    capture_output=True, text=True, timeout=10,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode == 0 and result.stdout.strip():
                _GPU_MB = int(float(result.stdout.strip().splitlines()[0]))
        except Exception:
            _GPU_MB = 0
    return _GPU_MB


def small_gpu() -> bool:
    """Sparmodus: Grafikkarten bis 10 GB teilen sich Denkmodell, Spracherkennung und eigene Stimme."""
    return 0 < gpu_memory_mb() <= 10240


def whisper_device(*, use_saved=True) -> tuple[str, str]:
    """Spracherkennung auf der Grafikkarte – bei kleinen Karten oder ohne NVIDIA auf dem Prozessor."""
    forced = os.environ.get("JARVIS_WHISPER_DEVICE", "").strip().lower()
    if forced == "cpu" or (use_saved and whisper_cpu_only()):
        return ("cpu", "int8")
    if forced == "cuda":
        return ("cuda", "int8_float16")
    # Kleine Grafikkarten haben zu wenig Platz für den Erkenner neben dem Denkmodell.
    if gpu_memory_mb() < 4096:
        return ("cpu", "int8")
    return ("cuda", "int8_float16")


def whisper_gpu_error(error):
    message = str(error).casefold()
    return any(indicator in message for indicator in (
        "cuda", "cublas", "cudnn", "int8_float16", "target device", "out of memory", "winerror 126",
    ))


_G2P_MULTI = [("sch", "SH"), ("tsch", "CH"), ("ch", "HH"), ("ck", "K"), ("ph", "F"), ("qu", "K V"), ("ng", "NG"),
              ("tz", "T S"), ("ei", "AY"), ("ai", "AY"), ("ey", "AY"), ("eu", "OY"), ("äu", "OY"), ("au", "AW"),
              ("ie", "IY"), ("th", "T")]
_G2P_SINGLE = {"a": "AA", "e": "EH", "i": "IH", "o": "OW", "u": "UW", "ä": "EH", "ö": "ER", "ü": "UW", "y": "IY",
               "b": "B", "c": "K", "d": "D", "f": "F", "g": "G", "h": "HH", "j": "Y", "k": "K", "l": "L", "m": "M",
               "n": "N", "p": "P", "r": "R", "s": "S", "ß": "S", "t": "T", "v": "V", "w": "V", "x": "K S", "z": "T S"}


def german_phones(word: str) -> str:
    """Grobe deutsche Aussprache in Lautschrift für den Schlüsselwort-Erkenner."""
    word = re.sub(r"[^a-zäöüß]", "", word.casefold())
    word = re.sub(r"(.)\1+", r"\1", word)  # Doppelkonsonanten
    phones, index = [], 0
    if word.startswith(("sp", "st")):
        phones.append("SH")
        index = 1
    while index < len(word):
        for chunk, sound in sorted(_G2P_MULTI, key=lambda pair: -len(pair[0])):
            if word.startswith(chunk, index):
                phones.append(sound)
                index += len(chunk)
                break
        else:
            char = word[index]
            following = word[index + 1:index + 2]
            if char == "h" and following not in "aeiouäöüy":
                pass  # Dehnungs-h
            elif char == "e" and index == len(word) - 1 and index:
                phones.append("AH")
            else:
                phones.append(_G2P_SINGLE.get(char, ""))
            index += 1
    return " ".join(part for part in phones if part)


def assistant_word() -> str | None:
    """Eigener Name als Aufweckwort (ein Wort, kleingeschrieben) – None bei „Jarvis“."""
    try:
        import identitaet

        if identitaet.custom():
            word = re.sub(r"[^a-zäöüß]", "", identitaet.name().split()[0].casefold())
            return word if len(word) >= 3 else None
    except Exception:
        pass
    return None


def is_noise(text: str) -> bool:
    words = re.findall(r"[a-zäöüß]+", text.casefold())
    return not words or all(word in NOISE_WORDS for word in words)

ROOT = Path(__file__).resolve().parents[2]


WHISPER_DATEIEN = {
    "large-v3-turbo": ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json", "vocabulary.json"),
    "small": ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"),  # Sparmodus: ca. 0,5 GB, deutlich schneller
}


class VoiceModels:
    def __init__(self, env=None):
        default = Path(__file__).resolve().parent / "models"
        self.env = configure() if env is None else env
        self.root = Path(self.env.get("JARVIS_VOICE_MODELS") or default).expanduser().resolve()
        self.wake = None
        self.keyword_spotter = None
        self.short_peak = 0.0
        self.short_frames = self.short_silence = 0
        self.whisper = None
        self.whisper_config = None
        self.whisper_lock = Lock()
        self.profiles = VoiceProfiles(self.file)
        # Keep the optional Windows DLL directory registered for this process.
        self.cuda_dll_dirs = []

    def file(self, relative: str) -> Path:
        path = self.root / relative
        if not path.is_file():
            raise FileNotFoundError(f"Lokale Modelldatei fehlt: {path}")
        return path

    def check_whisper_files(self) -> Path:
        # Sparmodus (schwacher PC): kleines Modell bevorzugen; sonst das große. Fehlt eins, wird das andere genommen.
        try:
            from leistung import sparmodus

            spar = sparmodus()
        except Exception:
            spar = False
        reihenfolge = ("small", "large-v3-turbo") if spar else ("large-v3-turbo", "small")
        for model in reihenfolge:
            if all((self.root / model / name).is_file() for name in WHISPER_DATEIEN[model]):
                return self.root / model
        for filename in WHISPER_DATEIEN[reihenfolge[0]]:
            self.file(f"{reihenfolge[0]}/{filename}")
        return self.root / reihenfolge[0]

    def wake_model(self):
        custom = assistant_word()
        if self.keyword_spotter is not None and getattr(self, "keyword_name", None) != custom:
            # Name wurde geändert: Erkenner mit der neuen Wortliste neu aufbauen.
            try:
                self.keyword_spotter.end_utt()
            except Exception:
                pass
            self.keyword_spotter = None
        if self.keyword_spotter is None:
            from pocketsphinx import Decoder

            self.keyword_spotter = Decoder(lm=None, loglevel="ERROR")
            if self.keyword_spotter.lookup_word("jarvis") is None:
                self.keyword_spotter.add_word("jarvis", "JH AA R V IH S", False)
            self.keyword_spotter.add_word("jarvisih", "JH AA R V IH S", False)
            keywords = Path(__file__).with_name("keywords.list")
            if custom:
                if self.keyword_spotter.lookup_word(custom) is None:
                    self.keyword_spotter.add_word(custom, german_phones(custom), False)
                extra = ROOT / ".runtime/voice/keywords-name.list"
                extra.parent.mkdir(parents=True, exist_ok=True)
                # Eigener Name ersetzt „Jarvis“ ganz; „Computer“ bleibt als Rückfall.
                extra.write_text(f"hey {custom} /1e-45/\n{custom} /1e-40/\ncomputer /1e-46/\n", encoding="utf-8")
                keywords = extra
            self.keyword_spotter.add_kws("jarvis-wake", str(keywords))
            self.keyword_spotter.activate_search("jarvis-wake")
            self.keyword_name = custom
        else:
            self.keyword_spotter.end_utt()
        self.keyword_spotter.start_utt()
        self.short_peak = 0.0
        self.short_frames = self.short_silence = 0
        if custom:
            self.wake = None  # das trainierte Modell kennt nur „Hey Jarvis“
        elif self.wake is None:
            from openwakeword.model import Model

            self.wake = Model(
                wakeword_models=[str(self.file("wake/hey_jarvis_v0.1.onnx"))],
                inference_framework="onnx",
                melspec_model_path=str(self.file("wake/melspectrogram.onnx")),
                embedding_model_path=str(self.file("wake/embedding_model.onnx")),
            )
        if self.wake is not None:
            self.wake.reset()

    def detect(self, frame: bytes) -> str | None:
        import numpy as np

        self.keyword_spotter.process_raw(frame, False, False)
        if self.wake is not None:
            scores = self.wake.predict(np.frombuffer(frame, dtype="<i2"))
            score = max(scores.values(), default=0.0)
            if score >= 0.55:
                return "Hey Jarvis"
            if rms(frame) >= 0.008:
                self.short_silence = 0
                self.short_frames += 1
            elif self.short_frames:
                self.short_silence += 1
            if self.short_frames:
                self.short_peak = max(self.short_peak, score)
            # The full-phrase model also responds to a short, isolated “Jarvis”.
            short = self.short_silence >= 3 and 3 <= self.short_frames <= 11 and self.short_peak >= 0.065
            if short or self.short_silence >= 8:
                self.short_frames = self.short_silence = 0
                self.short_peak = 0.0
                if short:
                    return "Jarvis"
        result = self.keyword_spotter.hyp()
        if result is not None:
            words = result.hypstr.replace("jarvisih", "jarvis").strip()
            custom = getattr(self, "keyword_name", None)
            if custom and custom in words.split():
                return "Hey " + custom.title() if f"hey {custom}" in words else custom.title()
            if "hey jarvis" in words:
                return "Hey Jarvis"
            if "jarvis" in words.split():
                return "Jarvis"
            if "computer" in words.split():
                return "Computer"
        return None

    def probe_transcription(self, cpu_only: bool) -> str:
        # Der Installer verwendet ein erzeugtes Testsignal ohne Mikrofon und ohne Sprachprofil.
        from array import array
        from math import pi, sin

        pcm = array("h", (int(3500 * sin(2 * pi * 280 * sample / 16000)) for sample in range(8000))).tobytes()
        self.whisper_config = ("cpu", "int8") if cpu_only else whisper_device(use_saved=False)
        self.transcribe(pcm, languages=("de",), vad_filter=False)
        return self.whisper_config[0]

    def transcribe(self, pcm: bytes, *, languages=None, vad_filter=True) -> tuple[str, str]:
        with self.whisper_lock:
            if self.whisper_config is None:
                self.whisper_config = whisper_device()
            try:
                return self._transcribe(pcm, languages, vad_filter)
            except (OSError, RuntimeError, ValueError) as error:
                if self.whisper_config[0] != "cuda" or not whisper_gpu_error(error):
                    raise
                LOG.warning("Grafikkartenfehler bei der Spracherkennung. Wechsle auf CPU (%s).", error)
                self.whisper = None
                self.whisper_config = ("cpu", "int8")
            return self._transcribe(pcm, languages, vad_filter)

    def _transcribe(self, pcm: bytes, languages, vad_filter) -> tuple[str, str]:
        import numpy as np

        device, compute = self.whisper_config
        if self.whisper is None:
            folder = self.check_whisper_files()
            dll_dir = self.env.get("JARVIS_CUDA_DLL_DIR")
            if device == "cuda" and not self.cuda_dll_dirs and os.name == "nt":
                nvidia = ROOT / "Python/Lib/site-packages/nvidia"
                directories = [str(Path(dll_dir).resolve())] if dll_dir else [
                    str(directory) for directory in (
                        nvidia / "cublas/bin", nvidia / "cudnn/bin", nvidia / "cuda_nvrtc/bin",
                        ROOT / "Ollama/program/lib/ollama/cuda_v12",
                    ) if directory.is_dir()
                ]
                self.cuda_dll_dirs = [os.add_dll_directory(directory) for directory in directories]
                if directories:
                    os.environ["PATH"] = os.pathsep.join([*directories, os.environ.get("PATH", "")])
            from faster_whisper import WhisperModel

            extra = {"cpu_threads": max(4, (os.cpu_count() or 8) // 2)} if device == "cpu" else {}
            self.whisper = WhisperModel(str(folder), device=device, compute_type=compute, local_files_only=True, **extra)
        waveform = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768

        def run(language):
            options = dict(language=language, beam_size=2 if device == "cpu" else 5,
                           condition_on_previous_text=False,
                           vad_filter=vad_filter, vad_parameters={"min_silence_duration_ms": 400}, temperature=0.0)
            try:
                segments, info = self.whisper.transcribe(waveform, hotwords=hotwords(), **options)
                return list(segments), info
            except (OSError, RuntimeError, ValueError) as error:
                if not vad_filter or (device == "cuda" and whisper_gpu_error(error)):
                    raise
                options.pop("vad_parameters", None)
                options["vad_filter"] = False
                segments, info = self.whisper.transcribe(waveform, **options)
                return list(segments), info

        # Nur die in der Einrichtung gewählten Sprachen erkennen; die erste ist die Hauptsprache.
        if languages is None:
            from .sprachen import active

            languages = active()
        allowed = languages
        main_language = allowed[0]
        if len(allowed) == 1:
            segments, info = run(main_language)
            language = main_language
        else:
            segments, info = run(None)
            language = info.language
            # Andere Sprachen nur, wenn Whisper sich sicher ist und sie gewählt sind – sonst Hauptsprache.
            if language != main_language and not (language in allowed and (info.language_probability or 0) >= 0.75):
                segments, info = run(main_language)
                language = main_language
        if language != main_language and len(" ".join(seg.text for seg in segments).split()) < 3:
            # Ein, zwei Wörter in einer anderen Sprache sind meist Husten oder Geräusche: in der Hauptsprache neu erkennen.
            segments, info = run(main_language)
            language = main_language
        parts = []
        for segment in segments:
            words = segment.text.strip()
            # Rauschen, Echo und Whisper-Halluzinationen verwerfen statt sie als Befehl auszuführen.
            if not words or (segment.no_speech_prob > 0.6 and segment.avg_logprob < -0.8):
                continue
            if segment.avg_logprob < -1.2 or segment.compression_ratio > 2.4:
                continue
            parts.append(words)
        text = " ".join(parts)
        heard = text.strip()
        text = re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*", " ", text).strip()
        if heard and is_noise(text):
            return "", "noise"
        if text.casefold().strip(" .!?") in {"untertitel der amara.org-community", "untertitelung des zdf, 2020",
                                              "vielen dank fürs zuschauen", "untertitel im auftrag des zdf"}:
            text = ""
        return text[:4000], language

    def speech(self, text: str, language: str, stop, profile="de"):
        yield from self.profiles.synthesize(text, language, stop, profile)
