import asyncio
import math
import time
from collections import deque
from contextlib import ExitStack, suppress
from threading import Event

from audio.device_router import AudioUnavailable, RouteChanged, stream_slot

SAMPLE_RATE = 16000
FRAME_MS = 80
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000


def rms(pcm: bytes) -> float:
    samples = memoryview(pcm).cast("h")
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples)) / 32768


def spectrum(pcm: bytes, rate: int) -> list[float]:
    import numpy as np

    values = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    if values.size < 2:
        return [0.0] * 8
    frequencies = np.fft.rfftfreq(values.size, 1 / rate)
    power = np.abs(np.fft.rfft(values * np.hanning(values.size))) * (12 / values.size)
    edges = [0, 100, 200, 400, 800, 1600, 3200, 6400, 12800]
    return [round(min(1.0, float(power[(frequencies >= low) & (frequencies < high)].sum())), 3)
            for low, high in zip(edges, edges[1:])]


class Utterance:
    def __init__(self, threshold_db: float):
        self.threshold = 10 ** (threshold_db / 20)
        self.frames: list[bytes] = []
        self.pre_roll: deque[bytes] = deque(maxlen=4)
        self.voiced = 0
        self.quiet = 0

    def add(self, frame: bytes) -> bool:
        voiced = rms(frame) >= self.threshold
        if not self.frames:
            self.pre_roll.append(frame)
            self.voiced = self.voiced + 1 if voiced else 0
            if self.voiced >= 2:
                self.frames.extend(self.pre_roll)
            return False
        self.frames.append(frame)
        self.quiet = 0 if voiced else self.quiet + 1
        # Satzende nach 0,65 s Stille (vorher 0,8 s): Antworten kommen spürbar schneller.
        return self.quiet * FRAME_MS >= 650 or len(self.frames) * FRAME_MS >= 20_000

    def audio(self) -> bytes:
        trim = max(0, self.quiet - 2)
        return b"".join(self.frames[:-trim] if trim else self.frames)


def resample(block: bytes, source: int, target: int) -> bytes:
    if source == target:
        return block
    import numpy as np
    from scipy.signal import resample_poly

    factor = math.gcd(source, target)
    data = resample_poly(np.frombuffer(block, dtype="<i2").astype(np.float32), target // factor, source // factor)
    return data.clip(-32768, 32767).astype("<i2").tobytes()


def default_rate(kind: str, device=None) -> int:
    import sounddevice as sd

    return round(sd.query_devices(device, kind=kind)["default_samplerate"])


class Microphone:
    def __init__(self, router=None, native=False):
        # native=True returns mono blocks at the device rate (used for the XTTS reference recording).
        self.native = native
        self.router = router
        self.slot = ExitStack()
        self.endpoint = None
        self.topology = None
        self.channels = 1
        self.queue = asyncio.Queue(maxsize=6)
        self.loop = asyncio.get_running_loop()
        self.stream = None
        self.rate = SAMPLE_RATE
        self.accepting = False

    def open(self):
        import sounddevice as sd

        try:
            self.endpoint = self.router.endpoint("input") if self.router else None
            index, self.endpoint = self.slot.enter_context(stream_slot("input", self.router))
            self.topology = self.router.topology() if self.router else None
            self.rate = default_rate("input", index)
            options = {"device": index, "dtype": "int16", "samplerate": self.rate}
            try:
                sd.check_input_settings(channels=1, **options)
            except sd.PortAudioError:
                self.channels = 2
            self.stream = sd.RawInputStream(
                channels=self.channels, blocksize=round(self.rate * FRAME_MS / 1000),
                callback=self.callback, **options,
            )
            self.accepting = True
            self.stream.start()
        except (sd.PortAudioError, AudioUnavailable) as error:
            if self.router:
                self.router.report_failure(self.endpoint)
            raise AudioUnavailable("Das ausgewählte Mikrofon kann gerade nicht geöffnet werden.") from error

    def callback(self, data, frames, time_info, status):
        if self.accepting:
            self.loop.call_soon_threadsafe(self.enqueue, bytes(data))

    def enqueue(self, block: bytes):
        if not self.accepting:
            return
        if self.queue.full():
            self.queue.get_nowait()
        self.queue.put_nowait(block)

    def pause(self):
        self.accepting = False
        while not self.queue.empty():
            self.queue.get_nowait()

    async def frame(self) -> bytes | None:
        import sounddevice as sd

        if self.router:
            try:
                endpoint = self.router.endpoint("input")
            except AudioUnavailable:
                raise RouteChanged from None
            if endpoint != self.endpoint or self.router.topology() != self.topology:
                raise RouteChanged
        try:
            active = self.stream is None or self.stream.active
        except sd.PortAudioError:
            active = False
        if not active:
            if self.router:
                self.router.report_failure(self.endpoint)
            raise RouteChanged
        try:
            block = await asyncio.wait_for(self.queue.get(), timeout=0.16)
        except TimeoutError:
            return None
        if self.channels == 2:
            block = memoryview(block).cast("h")[::2].tobytes()
        if self.native:
            return block
        if self.rate != SAMPLE_RATE:
            block = await asyncio.to_thread(resample, block, self.rate, SAMPLE_RATE)
        size = FRAME_SAMPLES * 2
        return block[:size].ljust(size, b"\0")

    def close(self):
        import sounddevice as sd

        self.accepting = False
        try:
            if self.stream is not None:
                with suppress(sd.PortAudioError):
                    self.stream.close()
        finally:
            self.slot.close()


def cue() -> tuple[bytes, int]:
    import numpy as np

    time = np.arange(round(SAMPLE_RATE * 0.16)) / SAMPLE_RATE
    # Short rising two-tone chime with a smooth attack and decay.
    tone = np.sin(2 * np.pi * (620 * time + 1800 * time**2)) + 0.32 * np.sin(2 * np.pi * 1320 * time)
    envelope = np.minimum(time / 0.012, 1) * (1 - time / 0.16) ** 2
    return (5000 * tone * envelope).astype("<i2").tobytes(), SAMPLE_RATE


def play(chunks, stop: Event, level, pause: Event | None = None, router=None):
    import sounddevice as sd

    slot = ExitStack()
    stream = endpoint = None
    rate = channels = 0

    def close_output(abort):
        nonlocal stream
        try:
            if stream is not None:
                with suppress(sd.PortAudioError):
                    stream.abort() if abort else stream.stop()
                with suppress(sd.PortAudioError):
                    stream.close()
        finally:
            stream = None
            slot.close()

    try:
        for pcm, source_rate in chunks:
            elapsed = 0.0
            rendered = b""
            rendered_rate = 0
            duration = len(pcm) / (source_rate * 2)
            deadline = None
            if stop.is_set():
                break
            while elapsed < duration and not stop.is_set():
                if pause and pause.is_set():
                    close_output(True)
                    level(0.0)
                    while pause.is_set() and not stop.wait(.025):
                        pass
                if stop.is_set():
                    break
                current = None
                try:
                    current = router.endpoint("output") if router else None
                    if stream is None or current != endpoint:
                        close_output(True)
                        index, endpoint = slot.enter_context(stream_slot("output", router))
                        rate = default_rate("output", index)
                        options = {"device": index, "dtype": "int16", "samplerate": rate}
                        # Use both channels of a stereo endpoint, including HDMI and USB mixers.
                        try:
                            sd.check_output_settings(channels=2, **options)
                            channels = 2
                        except sd.PortAudioError:
                            sd.check_output_settings(channels=1, **options)
                            channels = 1
                        # Prepare the first block before starting the device clock.
                        if rendered_rate != rate:
                            rendered = resample(pcm, source_rate, rate)
                            rendered_rate = rate
                        stream = sd.RawOutputStream(channels=channels, latency=0.12, **options)
                    if rendered_rate != rate:
                        rendered = resample(pcm, source_rate, rate)
                        rendered_rate = rate
                    start = 2 * round(elapsed * rate)
                    block = rendered[start:start + 2 * max(1, round(rate * .02))]
                    if not block:
                        break
                    if channels == 2:
                        import numpy as np

                        output = np.frombuffer(block, dtype="<i2").repeat(2).tobytes()
                    else:
                        output = block
                    if stop.is_set():
                        break
                    if stream.stopped:
                        stream.start()
                    stream.write(output)
                    elapsed += len(block) / (2 * rate)
                    level((min(1.0, rms(block) * 5), spectrum(block, rate)))
                    deadline = None
                except (sd.PortAudioError, AudioUnavailable):
                    close_output(True)
                    if router:
                        router.report_failure(current)
                    deadline = deadline or (time.monotonic() + 2)
                    if time.monotonic() >= deadline:
                        raise AudioUnavailable("Derzeit ist keine Sprachausgabe verfügbar.") from None
                    stop.wait(.12)
    finally:
        close_output(stop.is_set())
        level(0.0)
