"""Render local Piper speech and the matching HUD animation data."""

import argparse
import json
import shutil
import wave
from pathlib import Path
from threading import Event

from . import audio
from .models import VoiceModels

ROOT = Path(__file__).resolve().parents[2]
def onboarding_texts(name=None):
    """Ansagen der Einrichtung – mit dem gewählten Namen des Assistenten, sonst neutral."""
    if name:
        return {
            "welcome": f"Willkommen. Ich bin {name}. Wie heißt du? Wenn du möchtest, kannst du mir auch sagen, woher du kommst. "
                       "Danach richten wir meine Stimme und dein Mikrofon ein.",
            "preview-de": f"Hallo. Ich bin {name}. So klingt meine deutsche Stimme.",
            "mic-ready": "Dein Mikrofon ist jetzt eingerichtet.",
        }
    return {
        "welcome": "Willkommen. Wie heißt du? Wenn du möchtest, kannst du mir auch sagen, woher du kommst. "
                   "Danach richten wir meine Stimme und dein Mikrofon ein.",
        "preview-de": "Hallo. Ich bin Kerstin, eine der deutschen Stimmen deines Assistenten. So klingt meine Sprachausgabe.",
        "mic-ready": "Dein Mikrofon ist jetzt eingerichtet.",
    }


ONBOARDING = onboarding_texts()


def render(models, text, target):
    stop = Event()
    chunks = iter(models.speech(text, "de", stop, "de"))
    first, rate = next(chunks)
    temporary = target.with_suffix(".part")
    try:
        with wave.open(str(temporary), "wb") as writer:
            writer.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            writer.writeframes(first)
            for block, sample_rate in chunks:
                writer.writeframes(audio.resample(block, sample_rate, rate))
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Einrichtungsansage: {target.stem}", flush=True)


def levels(track):
    with wave.open(str(track), "rb") as reader:
        rate = reader.getframerate()
        for index in range((reader.getnframes() * 14 + rate - 1) // rate):
            size = round((index + 1) * rate / 14) - round(index * rate / 14)
            frame = reader.readframes(size)
            if frame:
                yield [round(min(1.0, audio.rms(frame) * 5), 3), audio.spectrum(frame, rate)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--onboarding", action="store_true")
    parser.add_argument("--name", default="", help="Name des Assistenten für die Begrüßung")
    args = parser.parse_args()
    models = VoiceModels()
    if args.onboarding:
        directory = ROOT / "frontend/public/assets/onboarding"
        directory.mkdir(parents=True, exist_ok=True)
        for key, text in onboarding_texts(args.name.strip() or None).items():
            render(models, text, directory / f"{key}.wav")
        visual = {clip.stem: list(levels(clip)) for clip in sorted(directory.glob("*.wav"))}
        (directory / "levels.json").write_text(json.dumps(visual, separators=(",", ":")) + "\n", encoding="utf-8")
        # Auch in die fertig gebaute Oberfläche legen, damit kein Neubau nötig ist.
        built = ROOT / "frontend/dist/assets/onboarding"
        if built.is_dir():
            for file in directory.iterdir():
                if file.suffix in (".wav", ".json"):
                    shutil.copy2(file, built / file.name)
    else:
        desktop = ROOT / "desktop"
        data = json.loads((desktop / "setup_narration.json").read_text(encoding="utf-8"))
        directory = desktop / "narration"
        directory.mkdir(exist_ok=True)
        for key, prompt in data.items():
            render(models, prompt["de"], directory / f"{key}.wav")


if __name__ == "__main__":
    main()

