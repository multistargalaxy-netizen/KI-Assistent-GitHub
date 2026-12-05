import asyncio
import json
import math
import sys
import time

from audio.device_router import DeviceRouter

from . import audio


async def run():
    router = DeviceRouter()
    router.choose(sys.argv[1] if len(sys.argv) > 1 else "auto")
    router.update(await asyncio.to_thread(router.scan))
    microphone = audio.Microphone(router)
    try:
        await asyncio.to_thread(microphone.open)
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            frame = await microphone.frame()
            if frame:
                print(json.dumps({"rms": audio.rms(frame), "seconds": max(0, math.ceil(deadline - time.monotonic()))}), flush=True)
    finally:
        microphone.pause()
        await asyncio.to_thread(microphone.close)


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({"error": str(error)[:240]}), flush=True)
        raise SystemExit(1)
