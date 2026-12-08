"""Kurzer Mikrofon-Test für die Einstellungen: misst ein paar Sekunden den Pegel."""
import time
from contextlib import ExitStack

from audio.device_router import stream_slot


def messen(router, melden, sekunden=4.0):
    """Öffnet das gewählte Mikrofon, ruft melden(pegel 0..1) etwa zehnmal pro Sekunde auf.

    Gibt (höchster Pegel, Name des Mikrofons) zurück. Fehler werden als Ausnahme weitergereicht.
    """
    import numpy as np
    import sounddevice as sd

    with ExitStack() as stapel:
        index, endpoint = stapel.enter_context(stream_slot("input", router))
        rate = round(sd.query_devices(index, kind="input")["default_samplerate"])
        kanaele = 1
        try:
            sd.check_input_settings(device=index, channels=1, samplerate=rate, dtype="float32")
        except sd.PortAudioError:
            kanaele = 2
        block = max(1, int(rate * 0.1))
        hoechst = 0.0
        with sd.InputStream(device=index, channels=kanaele, samplerate=rate, dtype="float32", blocksize=block) as strom:
            ende = time.monotonic() + sekunden
            while time.monotonic() < ende:
                daten, _ = strom.read(block)
                rms = float(np.sqrt(np.mean(np.square(daten)))) if len(daten) else 0.0
                pegel = min(1.0, (rms * 10) ** 0.5)
                hoechst = max(hoechst, pegel)
                melden(pegel)
        name = endpoint.name if endpoint else "Windows-Standardmikrofon"
        return hoechst, name
