# Lizenzen und Quellen von Solaris II

## Projekt und mitgelieferte Komponenten

- **PyGPT** von Marcin Szczygliński. [Mitgelieferter MIT-Lizenztext](../LICENSE) · [PyGPT](https://github.com/szczyglis-dev/py-gpt)
- **Teamlogo, Hintergrundbilder und Talos-Grafiken** sind eigene Arbeiten von Team Roland und Kati.
- **Leaflet 1.9.4**, Kartenbibliothek, BSD 2-Clause. [Mitgelieferter Lizenztext](frontend/src/vendor/leaflet/LICENSE.txt)
- **React und React DOM 19.2.3**, MIT. [React-Lizenztext](licenses/React-MIT.txt) · [React-DOM-Lizenztext](licenses/React-DOM-MIT.txt)
- **Three.js r180**, MIT. [Lizenztext](licenses/Three-MIT.txt)
- **MediaPipe Vision Tasks 0.10.21 und MediaPipe Hand Landmarker (Full, FP16)** von Google, Apache 2.0. Das Handmodell gehört zum Download. [MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) · [Modellkarte](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) · [Apache 2.0](licenses/Apache-2.0.txt)

## Vom Installer oder bei Bedarf nachgeladene Komponenten

| Bestandteil | Lizenz und Quelle |
| --- | --- |
| Ollama | [MIT](https://github.com/ollama/ollama/blob/main/LICENSE) |
| Qwen2.5 1.5B / 7B / 32B für Chat | Apache 2.0. [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) · [7B](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) · [32B](https://huggingface.co/Qwen/Qwen2.5-32B-Instruct) |
| Qwen2.5-Coder 1.5B / 7B / 32B | Apache 2.0. [1.5B](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct) · [7B](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) · [32B](https://huggingface.co/Qwen/Qwen2.5-Coder-32B-Instruct) |
| Qwen2.5-VL 7B und Qwen3-VL 2B für Bildanalyse | Apache 2.0. [7B](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct) · [2B](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) |
| Nomic Embed Text v1.5 | [Apache 2.0](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5) |
| Faster-Whisper Large v3 Turbo | [MIT](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo) |
| Piper-Stimmen | Angaben je Stimme in ihrer Modellkarte. [Stimmenverzeichnis](https://huggingface.co/rhasspy/piper-voices/tree/main) · [Kerstin Medium](https://huggingface.co/rhasspy/piper-voices/tree/main/de/de_DE/kerstin/medium) · [Thorsten High](https://huggingface.co/rhasspy/piper-voices/blob/main/de/de_DE/thorsten/high/MODEL_CARD) |
| Kokoro v1.0 | [Apache 2.0](https://huggingface.co/hexgrad/Kokoro-82M). [ONNX-Dateien](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) |
| SpeechBrain ECAPA für optionale Sprechererkennung | [Apache 2.0](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb) |
| Coqui XTTS-v2 für optionales Stimmenklonen | [Coqui Public Model License 1.0.0](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt). Nur nicht-kommerzielle Nutzung des Modells und der erzeugten Sprachausgabe. Bei Weitergabe gelten zusätzlich die Hinweispflichten dieser Lizenz. |

Wenn in einer bestehenden Installation noch qwen2.5vl:3b verwendet wird, beachte die [Qwen Research License des Modellherstellers](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/blob/main/LICENSE). Das Programmupdate lässt die persönliche Modellkonfiguration stehen. Beende Talos und starte Installieren.bat aus demselben Ordner erneut, um die aktuelle Standardauswahl einzurichten.

Weitere installierte Bibliotheken und Werkzeuge behalten ihre jeweiligen Lizenztexte und Hinweise, darunter [Python](https://docs.python.org/3/license.html), [Node.js](https://github.com/nodejs/node/blob/main/LICENSE), [Git für Windows](https://github.com/git-for-windows/git/blob/main/COPYING), [Playwright](https://github.com/microsoft/playwright/blob/main/LICENSE) und [Microsoft WebView2](https://developer.microsoft.com/microsoft-edge/webview2/).

## Online-Daten und Kartendienste

Die Karte verwendet Daten von [OpenStreetMap und seinen Mitwirkenden (ODbL)](https://www.openstreetmap.org/copyright). Satellitenbilder stammen von Esri und den in Talos angezeigten Anbietern. Die Nutzungsbedingungen der Kartendienste gelten zusätzlich. [Esri World Imagery](https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9)
