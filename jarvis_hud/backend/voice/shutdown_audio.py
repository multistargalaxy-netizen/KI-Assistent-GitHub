import sys
from threading import Event

from audio.device_router import DeviceRouter

from . import audio
from .models import VoiceModels


def main():
    router = DeviceRouter()
    router.choose(sys.argv[2] if len(sys.argv) > 2 else "auto")
    router.update(router.scan(), len(sys.argv) > 3 and sys.argv[3] == "tv")
    stop = Event()
    audio.play(VoiceModels().speech(sys.argv[1], "de", stop, "de"), stop, lambda _: None, router=router)


if __name__ == "__main__":
    main()
