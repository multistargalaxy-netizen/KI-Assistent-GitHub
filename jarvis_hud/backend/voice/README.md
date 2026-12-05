
# JARVIS Voice

## Bedienung

- **Always-Listening** schaltet die lokale Erkennung von „Hey Jarvis“, „Jarvis“ und „Computer“ ein. Nach dem kurzen Ton sprechen. Die Aufnahme endet nach etwa 0,8 Sekunden Stille oder spätestens nach 20 Sekunden.
- **Push-to-Talk** funktioniert durch Gedrückthalten des Buttons oder der Leertaste im HUD. Loslassen oder Stille beendet die Aufnahme. Im Texteingabefeld dient die Leertaste der Texteingabe.
- **Stop / Mute** stoppt die aktuelle Sprachausgabe und schaltet weitere Antworten und den Bestätigungston stumm. Mit **Ton an** wird die Wiedergabe wieder aktiviert.
- JARVIS verwendet das Windows-Standardmikrofon und die Standardausgabe. Always-Listening startet ausgeschaltet und endet beim Trennen der HUD-Verbindung. Der Reactor zeigt Wake-Word, Aufnahme und die Lautstärke der laufenden Sprachwiedergabe an.
- **Active Conversation** öffnet nach einer gesprochenen Anfrage und der Antwort ein Zwölf-Sekunden-Fenster für Folgefragen. Ende mit „Danke“, „Stopp“ oder zwölf Sekunden Stille. Der Schalter im Tab **Security & Voice** steuert die Funktion.

Sprachbefehle durchlaufen dieselben Ollama-Tools und HUD-Freigaben wie Texteingaben. Das HUD zeigt ihr Transkript und speichert es im lokalen Befehlsverlauf. Audio verbleibt im Arbeitsspeicher. Whisper nutzt CUDA mit `int8_float16`. Wake-Word, Piper, Kokoro-ONNX und ECAPA laufen auf der CPU.

## Stimmprofil und Voice-Lock

| Profil | Sprache und Modell |
| --- | --- |
| **Film-Original (UK)** | Kokoro `bm_george`, britisches Englisch im Jarvis-Stil. |
| **Deutsch (Standard)** | Piper `de_DE-kerstin-medium` (Kerstin). |
| **Custom Voice Clone (XTTS-v2)** | Deutsch oder Englisch per CUDA. XTTS verwendet automatisch `C:\JARVIS\voice_sample\jarvis.wav` als Referenz. |

Die beiden festsprachigen Profile verwenden bei Bedarf den lokalen Ollama-Agenten für die Übersetzung der Sprachausgabe. Die Antwort im Chat bleibt in der Sprache der Anfrage. XTTS nähert die Stimme der Referenzprobe an.

Schalte zum Einlernen Always-Listening aus. Öffne **Security & Voice**, nimm die drei angezeigten Sätze nacheinander auf und aktiviere **Voice-Lock**. Die Datei `.runtime/voice/owner_voiceprint.npy` enthält den ECAPA-Vektor. Die Aufnahmen werden im Arbeitsspeicher verarbeitet. Voice-Lock gilt für sämtliche Sprachbefehle einschließlich Telegram-Sprachnachrichten. Die Prüfung misst Stimmähnlichkeit. Sie prüft keine Lebendigkeit und ersetzt die HUD-Freigabe nicht.

## Offline-Einrichtung

Installiere die erweiterten Python-Abhängigkeiten in die bestehende Projektumgebung. Für die Offline-Installation kopiere vorher eine für Windows x64 und Python 3.12 vorbereitete Sammlung von Wheels, einschließlich transitiver Abhängigkeiten, auf den Rechner.

```powershell
.\.venv\Scripts\python.exe -m pip install --no-index --no-compile --find-links E:\JARVIS-Wheels -r backend\requirements.txt
```

Wenn die Pakete direkt bezogen werden sollen, installiert `.\start_jarvis.bat -Setup` sie und lädt die Basis-Sprachmodelle. Mit `-VoiceExtras` kommen CUDA-PyTorch, ECAPA und XTTS-v2 hinzu. Verwende `-SkipVoiceAssets`, wenn die Voice-Dateien bereits vorbereitet sind. Für den laufenden Betrieb gibt es keinen automatischen Download.

Stelle die Sprachmodelle in `backend/voice/models` bereit oder setze `JARVIS_VOICE_MODELS` in `.env` auf einen absoluten Modellordner, beispielsweise `E:\JARVIS-Models`. Zusätzlich zu den etwa 1,62 GB für Whisper benötigen die gewählten Stimmen Speicherplatz.

| Unterordner | Dateien |
| --- | --- |
| `wake` | `hey_jarvis_v0.1.onnx`, `melspectrogram.onnx`, `embedding_model.onnx`. PocketSphinx ergänzt die Erkennung und bringt sein Akustikmodell mit. [openWakeWord-Release](https://github.com/dscripka/openWakeWord/releases/tag/v0.5.1) |
| `large-v3-turbo` | `model.bin`, `config.json`, `tokenizer.json`, `preprocessor_config.json`, `vocabulary.json`. [CTranslate2-Modell](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo/tree/main) |
| `tts` | `de_DE-kerstin-medium.onnx` und `de_DE-kerstin-medium.onnx.json`. [Kerstin](https://huggingface.co/rhasspy/piper-voices/tree/main/de/de_DE/kerstin/medium) |
| `kokoro` | `kokoro-v1.0.onnx` und `voices-v1.0.bin`. [Kokoro-ONNX-Modelle](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) |
| `ecapa` | `hyperparams.yaml`, `embedding_model.ckpt`, `mean_var_norm_emb.ckpt`, `classifier.ckpt` und `label_encoder.txt`. [SpeechBrain ECAPA-TDNN](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb/tree/main) |
| `xtts` | `config.json`, `model.pth` und `vocab.json`. Lege die separate WAV-Referenz unter `C:\JARVIS\voice_sample\jarvis.wav` ab. [XTTS-v2](https://huggingface.co/coqui/XTTS-v2/tree/main) |

Für Voice-Lock und XTTS installiere zusätzlich `backend/voice/requirements-models.txt`. Installiere vor XTTS einen zueinander passenden CUDA-Build von PyTorch und TorchAudio (Version 2.6 bis 2.8) für deine Windows-GPU. Der reguläre Start lädt keine dieser Modelldateien herunter. [PyTorch-Installationsvarianten](https://pytorch.org/get-started/previous-versions/)

Für CUDA müssen die NVIDIA-Laufzeitbibliotheken für CUDA 12 (einschließlich cuBLAS) und gegebenenfalls cuDNN 9 verfügbar sein. Füge die DLL-Ordner zum Windows-`PATH` hinzu oder setze `JARVIS_CUDA_DLL_DIR`, wenn die Bibliotheken in einem gemeinsamen Ordner liegen. [Faster-Whisper-GPU-Anforderungen](https://github.com/SYSTRAN/faster-whisper#gpu) · [CTranslate2-Änderungen](https://github.com/OpenNMT/CTranslate2/blob/master/CHANGELOG.md)

Starte danach `.\start_jarvis.bat`. Bei einem leisen Mikrofon kann `JARVIS_VAD_DB` von standardmäßig `-42` beispielsweise auf `-48` gesenkt werden. Bei anhaltenden Hintergrundgeräuschen kann ein höherer Wert helfen.
