"""Alle deutschen Piper-Stimmen einmalig herunterladen, damit sie ohne Wartezeit wählbar sind."""

from .profiles import GERMAN_VOICES
from .setup_assets import download_voice, present
from .models import VoiceModels


def main():
    root = VoiceModels().root / "tts"
    print(f"Stimmen-Ordner: {root}", flush=True)
    fehler = []
    for key, (label, model, _folder) in GERMAN_VOICES.items():
        name = label.split(" – ")[0]
        if present(root / f"{model}.onnx") and present(root / f"{model}.onnx.json"):
            print(f"  {name}: schon vorhanden", flush=True)
            continue
        print(f"  {name}: wird geladen ...", flush=True)
        try:
            download_voice(key)
            print(f"  {name}: fertig", flush=True)
        except Exception as exc:  # eine fehlende Stimme soll die anderen nicht aufhalten
            fehler.append(name)
            print(f"  {name}: FEHLER ({exc})", flush=True)
    print()
    if fehler:
        print("Nicht geladen: " + ", ".join(fehler) + ". Bitte Internetverbindung pruefen und erneut starten.", flush=True)
        return 1
    print("Alle deutschen Stimmen sind jetzt eingebaut.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
