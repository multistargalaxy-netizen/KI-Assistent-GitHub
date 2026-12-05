# KI-Assistent

Ein lokaler KI-Assistent für Windows im HUD-Stil – mit Sprachsteuerung, Gedächtnis, Lernbuch,
3D-Viewer, Web-Recherche und der Fähigkeit, sich selbst neue Fähigkeiten zu bauen und Fehler zu reparieren.
Beim ersten Start geben Sie Ihrem Assistenten einen eigenen Namen, ein Logo, eine Farbe und einen Hintergrund.
Er versteht und spricht rund 40 Sprachen – Sie wählen selbst, welche benutzt werden; passende Stimmen lädt er nach.

## Installation

1. Oben rechts auf **Code → Download ZIP** klicken (oder mit Git klonen) und an einen Ort mit
   mindestens **30 GB** freiem Platz entpacken – am besten auf eine SSD, Pfad ohne Sonderzeichen.
2. **`Installieren.bat`** doppelklicken. Der Installer lädt alles Nötige in diesen Ordner:
   Python 3.12 mit allen Paketen, PyTorch (mit NVIDIA-Grafikkarte oder ohne), Node, Git, einen Browser
   für die Web-Recherche, Ollama mit einem passenden Denkmodell sowie Spracherkennung und Stimmen.
   Das dauert je nach Internet 15 bis 60 Minuten.
3. **`KI-Assistent.exe`** starten und Name, Logo, Farbe und Hintergrund wählen.
4. Die Sprach-Einrichtung durchgehen: Name, Anrede, **Sprachen** (Hauptsprache und bis zu 5 weitere –
   nur diese werden erkannt und gesprochen), Stimme, Mikrofon.

Bricht die Installation ab, einfach `Installieren.bat` erneut starten – fertige Schritte werden übersprungen.
Erscheint kein Installer-Fenster oder klappt es dort nicht, **`Installieren (Textfenster).bat`** starten –
das ist derselbe Installer im normalen Textfenster.
Optionen: `Installieren.bat -NurCPU` (ohne Grafikkarte), `Installieren.bat -OhneDenkmodell`.

## Voraussetzungen

- Windows 10 oder 11, 64 Bit, Internet für die Installation
- Empfohlen: NVIDIA-Grafikkarte mit mindestens 8 GB Speicher; ab 24 GB lädt der Installer das große Denkmodell

## Datenschutz

Alles läuft lokal. Gespräche, Gedächtnis, Stimm-Signaturen und Anmeldungen bleiben auf Ihrem PC
(Unterordner `.runtime` bzw. Ihr Windows-Benutzerprofil) und werden nie hochgeladen.

## Notfall

Startet der Assistent nach einem Selbst-Upgrade nicht mehr: `KI-Assistent Notfall-Rueckgaengig.bat`.

## Team

Entwickelt von **Team Roland und Kati**.

## Lizenzen

Basiert auf PyGPT (MIT-Lizenz, siehe `LICENSE`). Die geladenen Modelle haben eigene Lizenzen,
u. a. Whisper (MIT), Piper-Stimmen, Kokoro (Apache 2.0), Qwen (Qwen-Lizenz) und
XTTS-v2 (Coqui Public Model License – nur nicht-kommerzielle Nutzung).
