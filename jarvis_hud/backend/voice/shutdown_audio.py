import json
import sys
import time
from threading import Event

from audio.device_router import DeviceRouter

from . import audio
from .models import VoiceModels


def main():
    router = DeviceRouter()
    router.choose(sys.argv[2] if len(sys.argv) > 2 else "auto")
    router.update(router.scan(), len(sys.argv) > 3 and sys.argv[3] == "tv")
    stop = Event()
    zuletzt = [0.0]

    def pegel(wert):
        # Lautstärke an Solaris melden, damit sich das Auge beim Sprechen bewegt
        jetzt = time.monotonic()
        if jetzt - zuletzt[0] < 0.035 and wert:
            return
        zuletzt[0] = jetzt
        stufe, baender = wert if isinstance(wert, tuple) else (wert, [])
        try:
            sys.stdout.write(json.dumps({"l": round(float(stufe), 3), "b": [round(float(x), 3) for x in list(baender)[:64]]}) + "\n")
            sys.stdout.flush()
        except (OSError, ValueError, TypeError):
            pass

    audio.play(VoiceModels().speech(sys.argv[1], "de", stop, "de"), stop, pegel, router=router)


if __name__ == "__main__":
    main()
