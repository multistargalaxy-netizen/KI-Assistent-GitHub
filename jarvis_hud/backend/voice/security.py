import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

import numpy as np

from .people import OWNER, People

PROFILES = {"de", "uk", "clone"}
READOUT = {"always", "voice", "silent"}
THRESHOLD = 0.75
DENIED = "Zugriff verweigert. Stimme nicht autorisiert."
SENTENCES = (
    "Guten Morgen, Jarvis. Bitte starte den Systemcheck.",
    "Die blauen Lichter im Arbeitszimmer leuchten heute besonders hell.",
    "Morgen um sieben möchte ich einen kurzen Überblick über meine Termine.",
)


def unit(value):
    value = np.asarray(value, dtype=np.float32).reshape(-1)
    if value.shape != (192,) or not np.isfinite(value).all():
        raise ValueError("Ungültige Stimm-Signatur.")
    length = float(np.linalg.norm(value))
    if length <= 0 or not np.isfinite(length):
        raise ValueError("Leere Stimm-Signatur.")
    return value / length


def save_atomic(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            write(file)
            file.flush()
            os.fsync(file.fileno())
        except Exception:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class VoiceSecurity:
    def __init__(self, models, directory):
        self.models = models
        self.root = directory
        self.owner_path = directory / "owner_voiceprint.npy"
        self.people = People(directory / "people.json", save_atomic)
        self.preferences = directory / "preferences.json"
        self.mutex = RLock()
        self.encoder = None
        self.profile, self.locked, self.follow = "de", False, True
        self.readout, self.setup_completed, self.vad_db = "always", False, None
        self.startup_listening = False
        try:
            state = json.loads(self.preferences.read_text(encoding="utf-8"))
            self.profile = state["profile"]
            self.locked = state["locked"]
            self.follow = state["follow"]
            self.readout = state.get("readout", "always")
            self.setup_completed = state.get("setup_completed", False)
            self.vad_db = state.get("vad_db")
            if self.profile not in PROFILES or type(self.locked) is not bool or type(self.follow) is not bool:
                raise ValueError("Ungültige Voice-Einstellungen.")
            if self.readout not in READOUT or type(self.setup_completed) is not bool:
                raise ValueError("Ungültige Voice-Einstellungen.")
            if self.vad_db is not None and not -75 <= float(self.vad_db) <= -15:
                raise ValueError("Ungültiger Mikrofonpegel.")
            self.startup_listening = state.get("startup_listening") is True
        except FileNotFoundError:
            self.locked = self.owner_path.is_file()
        except (OSError, ValueError, TypeError, KeyError):
            self.profile, self.locked, self.follow = "de", True, False
            self.readout, self.setup_completed, self.vad_db = "silent", False, None

    def change(self, *, profile=None, locked=None, follow=None, readout=None, setup_completed=None,
               vad_db=None, startup_listening=None):
        with self.mutex:
            if locked is True:
                self.signature()
            profile = self.profile if profile is None else profile
            locked = self.locked if locked is None else locked
            follow = self.follow if follow is None else follow
            readout = self.readout if readout is None else readout
            setup_completed = self.setup_completed if setup_completed is None else setup_completed
            vad_db = self.vad_db if vad_db is None else vad_db
            startup_listening = self.startup_listening if startup_listening is None else startup_listening
            data = json.dumps({"profile": profile, "locked": locked, "follow": follow, "readout": readout,
                               "setup_completed": setup_completed, "vad_db": vad_db,
                               "startup_listening": startup_listening}).encode()
            save_atomic(self.preferences, lambda file: file.write(data))
            self.profile, self.locked, self.follow = profile, locked, follow
            self.readout, self.setup_completed, self.vad_db = readout, setup_completed, vad_db
            self.startup_listening = startup_listening

    def voiceprint_path(self, person):
        if person not in self.people.profiles:
            raise ValueError("Unbekanntes Personenprofil.")
        return self.owner_path if person == OWNER else self.root / "speakers" / (person + ".npy")

    def change_person(self, person, *, remove=False, name="", origin="", anrede=None):
        with self.mutex:
            path = self.voiceprint_path(person) if remove else None
            self.people.change(person, remove=remove, name=name, origin=origin, anrede=anrede)
            if path:
                path.unlink(missing_ok=True)

    def signature(self, person=OWNER):
        path = self.voiceprint_path(person)
        if not path.is_file():
            raise ValueError("Lerne zuerst drei Sätze deiner Stimme ein.")
        try:
            if path.stat().st_size > 8192:
                raise ValueError("Ungültige Dateigröße.")
            return unit(np.load(path, allow_pickle=False))
        except (OSError, ValueError, TypeError) as error:
            raise ValueError("Die gespeicherte Stimm-Signatur ist ungültig.") from error

    def embed(self, pcm):
        import torch
        from speechbrain.inference.speaker import EncoderClassifier
        from speechbrain.utils.fetching import FetchConfig, LocalStrategy

        with self.mutex:
            if self.encoder is None:
                names = ("hyperparams.yaml", "embedding_model.ckpt", "mean_var_norm_emb.ckpt", "classifier.ckpt", "label_encoder.txt")
                folder = self.models.file("ecapa/" + names[0]).parent
                for name in names[1:]:
                    self.models.file("ecapa/" + name)
                self.encoder = EncoderClassifier.from_hparams(
                    source=str(folder), overrides={"pretrained_path": str(folder)},
                    local_strategy=LocalStrategy.NO_LINK, fetch_config=FetchConfig(allow_network=False),
                    run_opts={"device": "cpu"},
                )
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            if len(samples) < 4000:
                raise ValueError("Sprich den Satz etwas länger und deutlicher.")
            with torch.inference_mode():
                embedding = self.encoder.encode_batch(torch.from_numpy(samples).unsqueeze(0))
            return unit(embedding.detach().cpu().numpy())

    def enroll(self, samples, person=OWNER):
        if len(samples) != len(SENTENCES):
            raise ValueError("Drei Sprachproben sind erforderlich.")
        signature = unit(np.mean(samples, axis=0))
        if any(float(signature @ sample) < THRESHOLD for sample in samples):
            raise ValueError("Die Sprachproben unterscheiden sich zu stark. Bitte neu einlernen.")
        with self.mutex:
            if self.locked:
                raise ValueError("Deaktiviere Voice-Lock vor einem erneuten Einlernen.")
            if not self.preferences.is_file():
                self.change()
            save_atomic(self.voiceprint_path(person), lambda file: np.save(file, signature, allow_pickle=False))

    def identify(self, pcm):
        with self.mutex:
            candidates = [OWNER] if self.locked else self.people.profiles
            signatures = []
            for person in candidates:
                try:
                    signatures.append((person, self.signature(person)))
                except ValueError:
                    continue
            if not signatures:
                return not self.locked, None
            try:
                vector = self.embed(pcm)
            except Exception:
                return not self.locked, None
            ranked = sorted(((float(signature @ vector), person) for person, signature in signatures), reverse=True)
            score, person = ranked[0]
            identified = score >= THRESHOLD and (len(ranked) == 1 or score - ranked[1][0] >= 0.06)
            return (identified or not self.locked), person if identified else None

    def accepts(self, pcm):
        with self.mutex:
            if not self.locked:
                return True
            return self.identify(pcm)[0]
