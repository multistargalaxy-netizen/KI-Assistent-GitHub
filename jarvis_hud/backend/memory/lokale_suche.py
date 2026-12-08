"""Kleine lokale Bedeutungssuche fürs Gedächtnis – für den Cloud-Modus ohne Ollama.

Nutzt ein mehrsprachiges Mini-Modell (multilingual-e5-small, quantisiert, ca. 120 MB) mit onnxruntime und
tokenizers, die Solaris ohnehin mitbringt. Alles läuft auf dem PC, nichts geht ins Internet.
Fehlt das Modell oder klappt etwas nicht, sucht das Gedächtnis wie bisher über Stichworte.
"""
from pathlib import Path

from runtime_config import configure

ORDNER = "e5-small"
DATEIEN = ("onnx/model_quantized.onnx", "tokenizer.json")
FRAGE, TEXT = "query: ", "passage: "


def modell_ordner():
    standard = Path(__file__).resolve().parents[1] / "voice" / "models"
    return Path(configure().get("JARVIS_VOICE_MODELS") or standard).expanduser().resolve() / ORDNER


class LokaleSuche:
    def __init__(self, ordner=None):
        self.ordner = Path(ordner) if ordner else modell_ordner()
        self.sitzung = None
        self.tokenizer = None

    def verfuegbar(self):
        return all((self.ordner / name).is_file() and (self.ordner / name).stat().st_size > 0 for name in DATEIEN)

    def _laden(self):
        if self.sitzung is not None:
            return
        import onnxruntime
        from tokenizers import Tokenizer

        optionen = onnxruntime.SessionOptions()
        optionen.intra_op_num_threads = 2  # schont schwache PCs
        self.sitzung = onnxruntime.InferenceSession(str(self.ordner / DATEIEN[0]), optionen,
                                                    providers=["CPUExecutionProvider"])
        tokenizer = Tokenizer.from_file(str(self.ordner / DATEIEN[1]))
        tokenizer.enable_truncation(max_length=512)
        pad = next((name for name in ("<pad>", "[PAD]") if tokenizer.token_to_id(name) is not None), None)
        tokenizer.enable_padding(pad_id=tokenizer.token_to_id(pad) if pad else 0, pad_token=pad or "<pad>")
        self.tokenizer = tokenizer

    def vektoren(self, texte):
        """Gibt eine Liste normierter Vektoren zurück (eine pro Text)."""
        import numpy as np

        self._laden()
        kodiert = self.tokenizer.encode_batch(list(texte))
        ids = np.asarray([k.ids for k in kodiert], dtype=np.int64)
        maske = np.asarray([k.attention_mask for k in kodiert], dtype=np.int64)
        eingaben = {}
        for eingang in self.sitzung.get_inputs():
            if eingang.name == "input_ids":
                eingaben[eingang.name] = ids
            elif eingang.name == "attention_mask":
                eingaben[eingang.name] = maske
            elif eingang.name == "token_type_ids":
                eingaben[eingang.name] = np.zeros_like(ids)
        zustand = self.sitzung.run(None, eingaben)[0]  # [Texte, Tokens, Dimension]
        gewicht = maske[..., None].astype(np.float32)
        mittel = (zustand * gewicht).sum(axis=1) / np.clip(gewicht.sum(axis=1), 1e-9, None)
        return mittel.tolist()
