"""Separate process for converting an XTTS reference sample.

Usage: python -m voice.sample_worker pcm <raw-file> <rate>
       python -m voice.sample_worker upload <file>
Prints one JSON line: the sample status or {"error": "..."}.
Running in its own process keeps scipy/PyAV work away from the backend's event loop and thread pool.
"""

import json
import sys
import traceback
from pathlib import Path


def main(argv):
    from voice import sample

    try:
        mode, source = argv[0], Path(argv[1])
        data = source.read_bytes()
        if mode == "pcm":
            result = sample.from_pcm16(data, int(argv[2]))
        elif mode == "upload":
            result = sample.from_upload(data)
        else:
            raise sample.SampleError("Unbekannter Modus.")
        print(json.dumps(result), flush=True)
        return 0
    except sample.SampleError as error:
        print(json.dumps({"error": str(error)[:280]}), flush=True)
        return 2
    except Exception as error:  # report everything; the caller shows it in the HUD
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"error": f"{type(error).__name__}: {str(error)[:240]}"}), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
