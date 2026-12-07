# Solaris II

Solaris II ist ein lokaler KI-Assistent für Windows. Der Assistent heißt standardmäßig Talos.
Er hört auf Ihre Stimme, antwortet mit eigener Stimme und lernt dazu.

Entwickelt von **Team Roland und Kati**.

---

## Was er kann

- **Eigener Name und eigenes Design:** Beim ersten Start geben Sie ihm einen Namen und wählen Logo, Farbe und Hintergrund.
- **Sprachsteuerung:** Er hört auf seinen Namen, versteht gesprochene Befehle und antwortet mit Stimme.
- **Viele Sprachen:** Sie wählen eine Hauptsprache und bis zu 5 weitere (rund 40 stehen zur Auswahl).
  Nur diese werden erkannt und gesprochen. Passende Stimmen lädt er selbst nach.
- **Eigene Stimme:** Auf Wunsch spricht er nach einer kurzen Sprachprobe mit Ihrer eigenen Stimme.
- **Mehrere Personen:** Alle nutzen dasselbe Wissen, private Dinge bleiben pro Person getrennt.
- **Gedächtnis und Lernbuch:** Er merkt sich, was Sie ihm sagen, und lernt Neues dazu.
- **Vorschläge:** Unter Einstellungen → Entwicklung & Vorschläge gelangen Sie zu GitHub Issues. Dort können Sie Ideen einreichen oder Fehler melden.
- **Updates:** Neue Versionen lassen sich unter Einstellungen → Update installieren.
- **Schlafmodus:** Komplett stumm, Aufgaben laufen im Hintergrund weiter.
- **Web-Recherche, 3D-Viewer, Erinnerungen, Timer** und mehr.

## Voraussetzungen

| | Mindestens | Empfohlen |
|---|---|---|
| System | Windows 10 oder 11, 64 Bit | Windows 11 |
| Freier Speicher | 30 GB | SSD mit 50 GB |
| Grafikkarte | – (läuft auch ohne, dann langsamer) | NVIDIA mit 8 GB oder mehr |
| Internet | nur für die Installation | |

Ab 24 GB Grafikspeicher lädt der Installer automatisch das große, klügere Denkmodell.

## Installation

Diese Anleitung gibt es auch als **`Anleitung.txt`** im Ordner.

1. Öffnen Sie die [aktuelle Version auf GitHub](https://github.com/multistargalaxy-netizen/Solaris-II/releases/latest) und laden Sie die ZIP herunter.
2. Die ZIP in einen Ordner mit genug Platz **entpacken**, z. B. `D:\KI-Assistent`
   (am besten ohne Umlaute und Sonderzeichen im Pfad).
3. **`Installieren.bat`** doppelklicken.
   - Zeigt Windows „Der Computer wurde durch Windows geschützt“: **Weitere Informationen → Trotzdem ausführen**.
   - Es öffnet sich das Installer-Fenster: **„Installation starten“** klicken.
4. Warten, bis alle 10 Schritte grün sind (15–60 Minuten, je nach Internet).
   Bei großen Downloads sehen Sie den Fortschritt in Prozent.
5. **„Assistent jetzt starten“** klicken – oder später **`KI-Assistent.exe`** doppelklicken.

### Die zwei Installer – was ist der Unterschied?

Beide installieren **genau dasselbe** in denselben Ordner. Sie unterscheiden sich nur in der Anzeige:

| | `Installieren.bat` (empfohlen) | `Installieren (Textfenster).bat` (Sicherheit) |
|---|---|---|
| Aussehen | Eigenes Fenster mit Logo | Normales schwarzes Textfenster |
| Fortschritt | Balken, Häkchen pro Schritt, Prozent bei Downloads | Textzeilen, z. B. „[3/10] …“ und „45 %“ |
| Start | Knopf „Installation starten“ | Startet sofort |
| Am Ende | Knopf „Assistent jetzt starten“ | Hinweis, `KI-Assistent.exe` zu starten |
| Bei einem Fehler | „Erneut versuchen“ oder „Im Textfenster ausführen“ | Fehlermeldung im Fenster, einfach erneut starten |
| Wann nehmen? | Normalfall | Wenn kein Installer-Fenster erscheint oder es dort hängt |

Man kann jederzeit wechseln: Was einer schon fertig hat, überspringt der andere.
Das Protokoll beider Installer steht in `installieren.log`.

### Wenn das Installer-Fenster nicht erscheint oder hängt

Starten Sie **`Installieren (Textfenster).bat`**. Das ist derselbe Installer im normalen Textfenster.
Bricht die Installation ab, einfach erneut starten – fertige Schritte werden übersprungen.

Optionen (für beide Installer): `-NurCPU` (ohne Grafikkarte), `-OhneDenkmodell` (Denkmodell später laden).

## Erster Start

1. **Name und Design** wählen – einer der Vorschläge oder ein eigener Name.
2. **Einrichtung** durchgehen: Ihr Name und Ihre Anrede, **Sprachen**, Stimme, Mikrofon kalibrieren.
3. Optional **Stimme einlernen**, damit er nur auf Sie hört, und eine **Sprachprobe** für die eigene Stimme aufnehmen.

Alles lässt sich später unter **Einstellungen** ändern.

## Aktualisieren

Die Desktop-App prüft beim Start automatisch auf Updates. Sie können auch unter **Einstellungen → Update** danach suchen.
Ihre Daten (Gespräche, Gedächtnis, Stimme) liegen im Unterordner `.runtime` und bleiben erhalten.

## Entfernen

Den Assistenten schließen und den ganzen Ordner löschen. Es wird nichts systemweit installiert
(außer ggf. der Microsoft-Anzeige-Laufzeit WebView2, die Windows meist schon mitbringt).

## Probleme?

| Problem | Lösung |
|---|---|
| Beim Doppelklick passiert nichts | `Installieren (Textfenster).bat` starten |
| Installation bricht ab | Einfach erneut starten; Details stehen in `installieren.log` |
| „Zu wenig Platz“ | Auf ein Laufwerk mit mindestens 30 GB freiem Platz entpacken |
| Assistent startet nach einem Selbst-Upgrade nicht | `KI-Assistent Notfall-Rueckgaengig.bat` starten |
| Er hört nicht | Unter Einstellungen das Mikrofon neu kalibrieren |

## Datenschutz

Alles läuft lokal. Gespräche, Gedächtnis, Stimm-Signaturen und Anmeldungen bleiben auf Ihrem PC
(Unterordner `.runtime` bzw. Ihr Windows-Benutzerprofil) und werden nie hochgeladen.

## Team

Entwickelt von **Team Roland und Kati**.

## Lizenzen

Der Lizenztext für PyGPT liegt in [LICENSE](LICENSE). Die [Lizenzübersicht](jarvis_hud/LIZENZEN.md)
nennt die mitgelieferten Komponenten, Quellen und Lizenzen der einzelnen Modelle und Stimmen.
Das optionale Stimmenklonen mit XTTS-v2 und seine Sprachausgabe sind auf nicht-kommerzielle Nutzung beschränkt.
