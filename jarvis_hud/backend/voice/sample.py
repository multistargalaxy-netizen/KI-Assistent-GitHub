"""Local XTTS reference sample: validation, cleanup, conversion and removal.

The sample always lives at ``voice_sample/jarvis.wav`` inside the project folder and is
stored as mono, 22050 Hz, 16-bit PCM. Audio stays on this machine.
"""

import io
import os
import wave
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from .profiles import CLONE_SAMPLE

RATE = 22050
MIN_SECONDS = 3.0
MAX_SECONDS = 30.0
MAX_UPLOAD = 40 * 1024 * 1024
RECORD_SECONDS = 30   # Höchstdauer – die Aufnahme endet von selbst, sobald man fertig gesprochen hat
MIN_RECORD_SECONDS = 6
END_SILENCE_SECONDS = 1.8
READ_ALOUD = ("Guten Tag. Alle Systeme sind bereit. Ich behalte Ihre Termine, Ihre Nachrichten und den Zustand "
              "dieses Rechners im Blick, damit Sie sich auf das Wesentliche konzentrieren können.")


class SampleError(ValueError):
    pass


def status(path: Path = CLONE_SAMPLE) -> dict:
    """Return whether a usable reference sample exists (never raises)."""
    if not path.is_file():
        return {"exists": False, "valid": False, "seconds": 0.0}
    try:
        seconds = inspect(path)
        return {"exists": True, "valid": True, "seconds": round(seconds, 1)}
    except (OSError, EOFError, wave.Error, SampleError):
        return {"exists": True, "valid": False, "seconds": 0.0}


def valid(path: Path = CLONE_SAMPLE) -> bool:
    return status(path)["valid"]


def inspect(path: Path) -> float:
    with wave.open(str(path), "rb") as file:
        if file.getnchannels() != 1 or file.getsampwidth() != 2 or file.getframerate() != RATE:
            raise SampleError("Die Sprachprobe muss Mono, 22050 Hz, 16-Bit PCM sein.")
        frames = file.getnframes()
        data = np.frombuffer(file.readframes(frames), dtype="<i2").astype(np.float32) / 32768
    seconds = frames / RATE
    if seconds < MIN_SECONDS:
        raise SampleError("Die Sprachprobe ist kürzer als drei Sekunden.")
    if not data.size or float(np.sqrt(np.mean(data * data))) < 0.005:
        raise SampleError("Die Sprachprobe ist zu leise oder enthält keine Stimme.")
    return seconds


def resample(samples: np.ndarray, source: int, target: int = RATE) -> np.ndarray:
    if source == target or not samples.size:
        return samples.astype(np.float32)
    from math import gcd

    from scipy.signal import resample_poly

    factor = gcd(source, target)
    return resample_poly(samples, target // factor, source // factor).astype(np.float32)


def denoise(samples: np.ndarray, rate: int = RATE) -> np.ndarray:
    """High-pass, gentle spectral gate from the quietest frames, then trim and normalize."""
    from scipy.signal import butter, istft, sosfiltfilt, stft

    if samples.size < rate:
        return samples
    samples = sosfiltfilt(butter(4, 70, btype="highpass", fs=rate, output="sos"), samples).astype(np.float32)
    _, _, spec = stft(samples, fs=rate, nperseg=1024, noverlap=768)
    magnitude = np.abs(spec)
    energy = magnitude.mean(axis=0)
    quiet = magnitude[:, energy <= np.percentile(energy, 15)]
    if quiet.size:
        noise = quiet.mean(axis=1, keepdims=True)
        gain = np.clip((magnitude - 1.5 * noise) / np.maximum(magnitude, 1e-9), 0.12, 1.0)
        _, samples = istft(spec * gain, fs=rate, nperseg=1024, noverlap=768)
        samples = samples.astype(np.float32)
    # Trim leading/trailing silence (keep 150 ms padding).
    window = int(rate * 0.03)
    if samples.size > window * 4:
        frames = samples[: samples.size // window * window].reshape(-1, window)
        level = np.sqrt((frames * frames).mean(axis=1))
        active = np.flatnonzero(level >= max(0.01, level.max() * 0.05))
        if active.size:
            pad = int(0.15 * rate)
            start = max(0, active[0] * window - pad)
            end = min(samples.size, (active[-1] + 1) * window + pad)
            samples = samples[start:end]
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 1e-4:
        samples = samples * (0.89 / peak)  # about -1 dBFS
    return np.clip(samples, -1, 1).astype(np.float32)


def save(samples: np.ndarray, path: Path = CLONE_SAMPLE) -> dict:
    samples = denoise(np.asarray(samples, dtype=np.float32).reshape(-1))
    samples = samples[: int(MAX_SECONDS * RATE)]
    if samples.size < MIN_SECONDS * RATE:
        raise SampleError("Zu wenig Stimme erkannt. Bitte mindestens drei Sekunden deutlich sprechen.")
    pcm = (samples * 32767).astype("<i2").tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".wav", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with wave.open(str(temporary), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(pcm)
        inspect(temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return status(path)


def from_pcm16(pcm: bytes, rate: int) -> dict:
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    return save(resample(samples, rate))


def decode(data: bytes) -> np.ndarray:
    """Decode WAV/MP3/other audio with PyAV into mono float32 at 22050 Hz."""
    if not data:
        raise SampleError("Die Datei ist leer.")
    if len(data) > MAX_UPLOAD:
        raise SampleError("Die Datei ist größer als 40 MB.")
    try:
        import av
    except ImportError:
        av = None
    if av is None:
        return decode_wav(data)
    parts = []
    try:
        with av.open(io.BytesIO(data), mode="r") as container:
            stream = next((item for item in container.streams if item.type == "audio"), None)
            if stream is None:
                raise SampleError("Die Datei enthält keine Audiospur.")
            resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
            limit = int(5 * 60 * RATE)
            total = 0
            for frame in container.decode(stream):
                for out in resampler.resample(frame):
                    chunk = out.to_ndarray().reshape(-1)
                    parts.append(chunk)
                    total += chunk.size
                if total > limit:
                    break
            for out in resampler.resample(None):
                parts.append(out.to_ndarray().reshape(-1))
    except SampleError:
        raise
    except Exception as error:  # PyAV raises many specific error classes
        raise SampleError("Audioformat nicht lesbar. Bitte eine .wav- oder .mp3-Datei wählen.") from error
    if not parts:
        raise SampleError("Die Datei enthält keine Audiodaten.")
    return np.concatenate(parts).astype(np.float32)


def decode_wav(data: bytes) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data), "rb") as file:
            channels, width, rate = file.getnchannels(), file.getsampwidth(), file.getframerate()
            raw = file.readframes(file.getnframes())
    except (wave.Error, EOFError) as error:
        raise SampleError("Ohne PyAV werden nur unkomprimierte .wav-Dateien unterstützt.") from error
    if width != 2:
        raise SampleError("Nur 16-Bit-WAV wird ohne PyAV unterstützt.")
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    if channels > 1:
        samples = samples[: samples.size // channels * channels].reshape(-1, channels).mean(axis=1)
    return resample(samples, rate)


def from_upload(data: bytes) -> dict:
    return save(decode(data))


async def convert(mode: str, data: bytes, rate: int | None = None, timeout: float = 90) -> dict:
    """Convert recorded PCM ("pcm") or an uploaded file ("upload") in a separate Python process."""
    import asyncio
    import json
    import subprocess
    import sys
    from contextlib import suppress
    from uuid import uuid4

    backend = Path(__file__).resolve().parents[1]
    runtime = backend.parent / ".runtime"
    work = runtime / "temp"
    work.mkdir(parents=True, exist_ok=True)
    source = work / f"voice-sample-{uuid4().hex}.bin"
    source.write_bytes(data)
    arguments = [sys.executable, "-B", "-m", "voice.sample_worker", mode, str(source)]
    if rate is not None:
        arguments.append(str(int(rate)))
    executable = Path(sys.executable)
    if executable.name.lower() == "pythonw.exe" and (executable.parent / "python.exe").is_file():
        arguments[0] = str(executable.parent / "python.exe")
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            *arguments, cwd=backend, stdin=subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            out, err = await asyncio.wait_for(process.communicate(), timeout)
        except TimeoutError:
            raise SampleError("Die Umwandlung hat zu lange gedauert. Bitte erneut versuchen.") from None
        if err:
            with suppress(OSError), (runtime / "voice-sample.log").open("ab") as log:
                log.write(err[-8000:])
        lines = [line for line in out.decode("utf-8", "replace").splitlines() if line.strip().startswith("{")]
        if not lines:
            raise SampleError(f"Umwandlung fehlgeschlagen (Code {process.returncode}). Details: .runtime/voice-sample.log")
        result = json.loads(lines[-1])
        if "error" in result:
            raise SampleError(result["error"])
        return result
    finally:
        if process is not None and process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        source.unlink(missing_ok=True)


def delete(path: Path = CLONE_SAMPLE) -> bool:
    existed = path.is_file()
    path.unlink(missing_ok=True)
    return existed
