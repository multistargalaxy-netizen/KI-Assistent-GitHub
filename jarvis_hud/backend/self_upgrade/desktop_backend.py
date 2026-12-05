import os
import sys
from contextlib import suppress
from threading import Thread

import uvicorn

from runtime_config import HUD_PORT


def detach_standard_input():
    """Point fd 0 / STD_INPUT_HANDLE at NUL while the launcher pipe is watched on a private copy.

    On Windows a pending synchronous ReadFile on the launcher pipe blocks every other call on the
    same file object. Native libraries (scipy, torch, TTS …) query the standard handles while
    loading their C runtime; with fd 0 still on the pipe that froze the whole backend until the
    desktop app exited (observed with the voice sample cleanup and the first XTTS synthesis).
    """
    try:
        null = os.open(os.devnull, os.O_RDONLY)
        os.dup2(null, 0)
        os.close(null)
        sys.stdin = open(os.devnull, encoding="utf-8")
        if os.name == "nt":
            import ctypes
            import msvcrt

            ctypes.windll.kernel32.SetStdHandle(-10, msvcrt.get_osfhandle(0))  # STD_INPUT_HANDLE
    except OSError:
        pass


def run():
    config = uvicorn.Config("main:app", host="127.0.0.1", port=HUD_PORT, ws_max_size=65536)
    # Load native libraries before waiting on the launcher's input pipe.
    config.load()
    server = uvicorn.Server(config)
    launcher_fd = os.dup(sys.stdin.fileno()) if sys.stdin is not None else None
    detach_standard_input()

    def monitor_launcher():
        try:
            if launcher_fd is not None:
                with os.fdopen(launcher_fd, "rb", buffering=0) as pipe:
                    with suppress(OSError):
                        pipe.read(1)
        finally:
            server.should_exit = True

    Thread(target=monitor_launcher, daemon=True).start()
    server.run()


if __name__ == "__main__":
    run()
