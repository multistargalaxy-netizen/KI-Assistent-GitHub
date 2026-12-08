# Solaris II

Solaris II ist ein KI-Assistent für Windows. Der Assistent heißt standardmäßig Talos.
Er hört auf Ihre Stimme, antwortet mit eigener Stimme und lernt dazu.
Er läuft auf fast jedem PC: Das „Denken“ übernimmt ein kostenloser Online-Anbieter (Groq oder Google Gemini),
Stimme, Gedächtnis und PC-Steuerung bleiben auf Ihrem Rechner. Wer möchte, lädt stattdessen ein lokales Denkmodell
und arbeitet komplett offline.

Entwickelt von **Team Roland und Kati**.

---

## Was er kann

- **Eigener Name und eigenes Design:** Beim ersten Start geben Sie ihm einen Namen und wählen Logo, Farbe und Hintergrund.
- **Sprachsteuerung:** Er hört auf seinen Namen, versteht gesprochene Befehle und antwortet mit Stimme.
- **Viele Sprachen:** Sie wählen eine Hauptsprache und bis zu 5 weitere (rund 40 stehen zur Auswahl).
  Nur diese werden erkannt und gesprochen. Passende Stimmen lädt er selbst nach.
- **Eigene Stimme:** Auf Wunsch spricht er nach einer kurzen Sprachprobe mit Ihrer eigenen Stimme.
- **Mehrere Personen:** Alle nutzen dasselbe Wissen, private Dinge bleiben pro Person getrennt.
- **Gedächtnis und Lernbuch:** Er merkt sich, was Sie ihm sagen, und lernt Neues dazu. Alles bleibt lokal gespeichert.
- **Zwei KI-Modi:** Schnellstart mit kostenlosem API-Schlüssel (Standard) oder lokales Denkmodell (Offline-Modus).
  Wechsel jederzeit unter Einstellungen → KI-Modell & API.
- **Vorschläge:** Unter Einstellungen → Entwicklung & Vorschläge gelangen Sie zu GitHub Issues. Dort können Sie Ideen einreichen oder Fehler melden.
- **Updates:** Neue Versionen lassen sich unter Einstellungen → Update installieren.
- **Schlafmodus:** Komplett stumm, Aufgaben laufen im Hintergrund weiter.
- **Web-Recherche, 3D-Viewer, Erinnerungen, Timer** und mehr.

## Voraussetzungen

| | Schnellstart (Cloud, Standard) | Lokales Modell (Offline-Modus) |
|---|---|---|
| System | Windows 10 oder 11, 64 Bit | Windows 10 oder 11, 64 Bit |
| Arbeitsspeicher | 4 GB (8 GB empfohlen) | 16 GB |
| Freier Speicher | 8 GB | 30 GB, besser SSD mit 50 GB |
| Grafikkarte | nicht nötig | NVIDIA mit 8 GB oder mehr empfohlen |
| Internet | dauerhaft (für die KI-Antworten) | nur für die Installation |
| Kosten | 0 € – kostenloser Schlüssel von Groq oder Google | 0 € |

Spracherkennung und Stimmen laufen in beiden Modi auf Ihrem PC – Ihre Stimme verlässt den Rechner nicht.
Ab 24 GB Grafikspeicher lädt der Installer im Offline-Modus automatisch das große, klügere Denkmodell.

### Kostenlosen KI-Schlüssel einrichten (2 Minuten)

Beim ersten Start fragt der Assistent danach. Sie brauchen nur einen der beiden:

- **Groq:** 1. Auf console.groq.com ein Konto anlegen. 2. Links „API Keys“ → „Create API Key“. 3. Schlüssel kopieren und einfügen.
- **Google Gemini:** 1. Mit dem Google-Konto bei aistudio.google.com anmelden. 2. „Get API key“ wählen. 3. Schlüssel kopieren und einfügen.

Mit **„Verbindung testen“** prüft Solaris den Schlüssel sofort. Er wird nur auf Ihrem PC gespeichert (Ordner `.runtime`).
Gratistarife haben ein Tageslimit; ist es erreicht, geht es am nächsten Tag weiter.

## Installation

Diese Anleitung gibt es auch als **`Anleitung.txt`** im Ordner.

1. Öffnen Sie die [aktuelle Version auf GitHub](https://github.com/multistargalaxy-netizen/Solaris-II/releases/latest) und laden Sie die ZIP herunter.
2. Die ZIP in einen Ordner mit genug Platz **entpacken**, z. B. `D:\KI-Assistent`
   (am besten ohne Umlaute und Sonderzeichen im Pfad).
3. **`Installieren.bat`** doppelklicken.
   - Zeigt Windows „Der Computer wurde durch Windows geschützt“: **Weitere Informationen → Trotzdem ausführen**.
   - Es öffnet sich das Installer-Fenster. **Schnellstart** (empfohlen) oder **Lokales Denkmodell** wählen
     und **„Installation starten“** klicken.
4. Warten, bis alle 10 Schritte grün sind (Schnellstart ca. 10–25 Minuten, lokales Modell 15–60 Minuten).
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

Optionen (für beide Installer): `-Cloud` (Schnellstart ohne Denkmodell), `-Lokal` (lokales Denkmodell),
`-NurCPU` (ohne Grafikkarte), `-OhneDenkmodell` (Denkmodell später laden).

## Erster Start

1. **Name und Design** wählen – einer der Vorschläge oder ein eigener Name.
   Im Schnellstart folgt danach **„KI einrichten“**: kostenlosen Schlüssel einfügen und „Verbindung testen“.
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
| „Zu wenig Platz“ | Schnellstart braucht 8 GB, das lokale Modell 30 GB freien Platz |
| Er antwortet „kein KI-Zugang eingerichtet“ | Unter Einstellungen → KI-Modell & API einen kostenlosen Schlüssel hinterlegen |
| Er kann im Schnellstart keine PC-Aktionen ausführen | Unter Einstellungen → KI-Modell & API „Gedächtnis & PC-Steuerung über Cloud“ einschalten |
| Assistent startet nach einem Selbst-Upgrade nicht | `KI-Assistent Notfall-Rueckgaengig.bat` starten |
| Er hört nicht | Unter Einstellungen das Mikrofon neu kalibrieren |

## Datenschutz

Gespräche, Gedächtnis, Stimm-Signaturen, Schlüssel und Anmeldungen werden auf Ihrem PC gespeichert
(Unterordner `.runtime` bzw. Ihr Windows-Benutzerprofil) und nie hochgeladen. Ihre Stimme wird lokal erkannt.

Im **Schnellstart** geht der Text Ihrer Fragen an den gewählten Online-Anbieter (Groq oder Google).
Erinnerungen, Dateien und PC-Aktionen bleiben dabei standardmäßig auf dem PC. Erst wenn Sie unter
Einstellungen → KI-Modell & API **„Gedächtnis & PC-Steuerung über Cloud“** einschalten, bekommt der Anbieter
passende Erinnerungen und den Gesprächsverlauf mitgeschickt und darf Aktionen auslösen (ausgeführt wird immer lokal).
Bei Gratistarifen können Anbieter Eingaben auswerten. Wer das nicht möchte, nutzt das lokale Denkmodell (komplett offline).

## Team

Entwickelt von **Team Roland und Kati**.

## Lizenzen

Der Lizenztext für PyGPT liegt in [LICENSE](LICENSE). Die [Lizenzübersicht](jarvis_hud/LIZENZEN.md)
nennt die mitgelieferten Komponenten, Quellen und Lizenzen der einzelnen Modelle und Stimmen.
Das optionale Stimmenklonen mit XTTS-v2 und seine Sprachausgabe sind auf nicht-kommerzielle Nutzung beschränkt.
