"""Feste PC-Befehle ohne Umweg über das Sprachmodell.

Erkennt eindeutige Sätze wie „Öffne den Explorer“, „Starte Steam“, „Lauter“, „Nächstes Lied“,
„Wechsle zu Chrome“, „Öffne YouTube“, „Mach einen Screenshot“ oder „Starte den PC neu“
und führt sie direkt aus. Riskante Aktionen (Neustart, Herunterfahren, Abmelden, Ruhezustand,
Programme beenden, Papierkorb leeren) laufen immer über die Freigabe im HUD.

erkennen() ist reine Texterkennung (plattformunabhängig testbar), die Ausführung braucht Windows.
"""
import ctypes
import difflib
import json
import os
import re
import subprocess
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

_ANREDE = re.compile(r"^\s*(?:hey\s+|hallo\s+|ok\s+|okay\s+)?(?:jarvis|computer)\s*[,!.:]?\s*", re.I)
_FRAGE = re.compile(r"^\s*(?:wie|warum|weshalb|wieso|wann|was|wo|kann\s+man|soll\s+ich|muss\s+ich|darf\s+ich|"
                    r"weißt\s+du|weisst\s+du|erklär|erklaer)\b", re.I)
_FUELL = r"(?:bitte|mal|jetzt|sofort|gleich|einmal|kurz|doch)"
_GERAET = r"(?:pc|computer|rechner|windows|system|laptop)"
_ART = r"(?:den|die|das|dem|der|meinen|meine|mein|meinem)"

# ---------------------------------------------------------------- System
NEUSTART = re.compile(
    rf"(?:{_GERAET}[,.!]?\s+(?:{_FUELL}\s+)*neu\s*(?:starten|booten)"
    rf"|starte?\s+(?:{_FUELL}\s+)*(?:den\s+|meinen\s+|das\s+)?{_GERAET}\s+(?:{_FUELL}\s+)*neu"
    rf"|neustart\s+(?:des\s+|vom\s+|von\s+)?(?:pc|computers?|rechners?|windows|systems?)"
    rf"|{_GERAET}\s+neustarten|restart\s+(?:the\s+)?(?:pc|computer))", re.I)
HERUNTERFAHREN = re.compile(
    rf"(?:{_GERAET}[,.!]?\s+(?:{_FUELL}\s+)*(?:herunter|runter)\s*fahren"
    rf"|fahr(?:e)?\s+(?:{_FUELL}\s+)*(?:den\s+|meinen\s+|das\s+)?{_GERAET}\s+(?:{_FUELL}\s+)*(?:herunter|runter)"
    rf"|(?:schalte?|mach)\s+(?:{_FUELL}\s+)*(?:den\s+|meinen\s+|das\s+)?{_GERAET}\s+(?:{_FUELL}\s+)*aus"
    rf"|{_GERAET}\s+(?:{_FUELL}\s+)*ausschalten|shut\s*down\s+(?:the\s+)?(?:pc|computer))", re.I)
RUHEZUSTAND = re.compile(
    rf"(?:{_GERAET}\s+(?:{_FUELL}\s+)*(?:in\s+(?:den\s+)?)?(?:ruhezustand|energiesparmodus|standby|stand-by)"
    rf"|{_GERAET}\s+(?:{_FUELL}\s+)*schlafen\s+legen|leg(?:e)?\s+(?:{_FUELL}\s+)*(?:den\s+|meinen\s+)?{_GERAET}\s+schlafen"
    rf"|(?:schick(?:e)?|versetz(?:e)?)\s+(?:den\s+|meinen\s+)?{_GERAET}\s+in\s+den\s+(?:ruhezustand|energiesparmodus|standby))", re.I)
ABMELDEN = re.compile(
    rf"(?:melde\s+mich\s+(?:{_FUELL}\s+)*(?:vom\s+{_GERAET}\s+|von\s+windows\s+)?ab\b|{_GERAET}\s+abmelden|windows\s+abmelden)", re.I)
SPERREN = re.compile(
    rf"(?:(?:{_GERAET}|bildschirm)\s+(?:{_FUELL}\s+)*sperren"
    rf"|sperr(?:e)?\s+(?:{_FUELL}\s+)*(?:den\s+|meinen\s+|das\s+)?(?:{_GERAET}|bildschirm))", re.I)
ABBRECHEN = re.compile(
    r"(?:(?:neustart|herunterfahren|ausschalten)\s+(?:bitte\s+)?(?:abbrechen|stoppen)"
    r"|brich\s+(?:den\s+|das\s+)?(?:neustart|herunterfahren)\s+ab"
    r"|(?:doch\s+)?nicht\s+(?:neu\s*starten|herunterfahren|ausschalten))", re.I)
BILDSCHIRM_AUS = re.compile(r"^(?:(?:bildschirm|bildschirme|monitor|monitore|display)\s+(?:bitte\s+)?aus(?:schalten)?"
                            r"|schalte?\s+(?:den\s+|die\s+)?(?:bildschirm|bildschirme|monitor|monitore)\s+aus)$", re.I)
SCREENSHOT = re.compile(r"^(?:(?:mach|erstell|nimm|schieß|schiess)(?:e)?\s+(?:mir\s+)?(?:ein(?:en)?\s+)?"
                        r"(?:screenshot|bildschirmfoto|bildschirmaufnahme)(?:\s+(?:vom|von\s+dem)\s+bildschirm)?"
                        r"|screenshot(?:\s+machen)?|bildschirmfoto(?:\s+machen)?)$", re.I)
PAPIERKORB = re.compile(r"^(?:(?:leer(?:e)?|lösch(?:e)?|loesch(?:e)?)\s+(?:den\s+)?papierkorb|papierkorb\s+(?:leeren|löschen|loeschen))$", re.I)
SPEICHER = re.compile(r"(?:wie\s+viel\s+(?:speicher(?:platz)?|platz)\s+(?:ist\s+)?(?:noch\s+)?(?:frei|übrig|uebrig)"
                      r"|^(?:freier\s+)?speicherplatz$|(?:festplatten?|laufwerke?)\s+(?:status|frei|voll|belegung)"
                      r"|wie\s+voll\s+(?:ist|sind)\s+(?:die\s+|meine\s+)?(?:festplatten?|laufwerke?|platten?))", re.I)

HILFE = re.compile(r"^(?:was\s+kann\s+ich\s+(?:alles\s+)?(?:zu\s+dir\s+)?sagen|was\s+kann\s+man\s+(?:alles\s+)?sagen"
                   r"|welche\s+(?:sprach)?(?:befehle|kommandos)\s+(?:gibt\s+es|kennst\s+du|verstehst\s+du)"
                   r"|was\s+kannst\s+du(?:\s+alles)?(?:\s+am\s+pc|\s+auf\s+dem\s+pc)?(?:\s+(?:steuern|machen|tun|bedienen))?"
                   r"|zeig(?:e)?\s+(?:mir\s+)?(?:die\s+|alle\s+)?(?:sprach)?befehle|(?:sprach)?befehlsliste|liste\s+der\s+befehle"
                   r"|welche\s+befehle\s+(?:kann\s+ich\s+)?(?:benutzen|nutzen|sagen))$", re.I)

# ---------------------------------------------------------------- Lautstärke & Medien
_LAUT = r"lautst(?:ä|ae)rke"
_MENGE = r"(?P<menge>etwas\s+|ein\s+bisschen\s+|viel\s+|deutlich\s+|ein\s+stück\s+)?"
LAUT_SETZEN = re.compile(rf"(?:{_LAUT}|volume|ton)\s+(?:{_FUELL}\s+)*(?:auf|zu|bei)\s+(?P<wert>\d{{1,3}})\s*(?:%|prozent)?", re.I)
LAUTER = re.compile(rf"^(?:(?:mach|stell|dreh)(?:e)?\s+(?:{_FUELL}\s+)*(?:es\s+|den\s+ton\s+|die\s+musik\s+|die\s+{_LAUT}\s+|das\s+)?)?"
                    rf"(?:noch\s+)?{_MENGE}lauter(?:\s+(?:machen|stellen|drehen))?$"
                    rf"|^{_LAUT}\s+(?:erhöhen|erhoehen|hoch|rauf|höher|hoeher)$", re.I)
LEISER = re.compile(rf"^(?:(?:mach|stell|dreh)(?:e)?\s+(?:{_FUELL}\s+)*(?:es\s+|den\s+ton\s+|die\s+musik\s+|die\s+{_LAUT}\s+|das\s+)?)?"
                    rf"(?:noch\s+)?{_MENGE}leiser(?:\s+(?:machen|stellen|drehen))?$"
                    rf"|^{_LAUT}\s+(?:verringern|senken|runter|niedriger)$", re.I)
TON_AUS = re.compile(r"^(?:(?:ton|sound|lautsprecher|pc|computer|system)\s+(?:aus|stumm)(?:\s*schalten)?"
                     r"|schalte?\s+(?:den\s+)?(?:ton|sound|lautsprecher)\s+(?:aus|stumm))$", re.I)
TON_AN = re.compile(r"^(?:(?:ton|sound|lautsprecher)\s+(?:wieder\s+)?(?:an|ein)(?:\s*schalten)?|stummschaltung\s+(?:aufheben|aus|beenden)"
                    r"|schalte?\s+(?:den\s+)?(?:ton|sound|lautsprecher)\s+(?:wieder\s+)?(?:an|ein))$", re.I)
_MEDIUM = r"(?:musik|lied|song|titel|video|film|wiedergabe|spotify|youtube|podcast)"
PAUSE = re.compile(rf"^(?:{_MEDIUM}\s+(?:pausieren|anhalten|stoppen|pause|aus)"
                   rf"|(?:pausiere|stoppe|stopp|halte?)\s+(?:die\s+|das\s+|den\s+)?{_MEDIUM}(?:\s+an)?)$", re.I)
PLAY = re.compile(rf"^(?:{_MEDIUM}\s+(?:weiter|fortsetzen|abspielen|starten|an|weiterspielen)"
                  rf"|spiel(?:e)?\s+(?:die\s+|das\s+|den\s+)?{_MEDIUM}\s*(?:weiter|ab)?|setze?\s+(?:die\s+)?{_MEDIUM}\s+fort)$", re.I)
NAECHSTES = re.compile(r"^(?:(?:das\s+|den\s+)?(?:nächste[sn]?|naechste[sn]?)\s+(?:lied|song|titel|track|video|folge)"
                       r"|(?:lied|song|titel|track)\s+(?:weiter|überspringen|ueberspringen)"
                       r"|(?:überspring|ueberspring)(?:e)?\s+(?:das\s+|den\s+)?(?:lied|song|titel))$", re.I)
VORHERIGES = re.compile(r"^(?:(?:das\s+|den\s+)?(?:vorherige[sn]?|letzte[sn]?)\s+(?:lied|song|titel|track|video)"
                        r"|(?:lied|song|titel)\s+zurück|zurück\s+zum\s+(?:letzten|vorherigen)\s+(?:lied|song|titel))$", re.I)

# ---------------------------------------------------------------- Fenster
DESKTOP_ZEIGEN = re.compile(r"^(?:zeig(?:e)?\s+(?:mir\s+)?(?:den\s+)?desktop|(?:minimiere|minimier)\s+alle(?:s|\s+fenster)?"
                            r"|alle\s+fenster\s+minimieren|alles\s+minimieren)$", re.I)
DESKTOP_ZURUECK = re.compile(r"^(?:(?:alle\s+)?fenster\s+wiederherstellen|alles\s+wiederherstellen"
                             r"|stelle?\s+(?:alle\s+)?fenster\s+wieder\s+her)$", re.I)
_FENSTER = rf"(?:{_ART}\s+)?(?:fenster\s+(?:von\s+)?)?"
FOKUS = re.compile(rf"^(?:(?:wechsel(?:e)?|wechsle|geh(?:e)?|spring(?:e)?)\s+(?:{_FUELL}\s+)*(?:zu|zum|zur|auf|in|ins)\s+{_FENSTER}(?P<name>.+)"
                   rf"|(?:hol(?:e)?|zeig(?:e)?)\s+(?:mir\s+)?{_FENSTER}(?P<name2>.+?)\s+(?:nach\s+vorne|in\s+den\s+vordergrund))$", re.I)
SCHLIESSEN = re.compile(rf"^(?:(?:schließ|schliess)(?:e)?\s+(?:{_FUELL}\s+)*{_FENSTER}(?P<name>.+)"
                        rf"|mach\s+(?:{_FUELL}\s+)*{_FENSTER}(?P<name2>.+?)\s+zu)$", re.I)
MINIMIEREN = re.compile(rf"^(?:minimiere|minimier)\s+{_FENSTER}(?P<name>.+)$|^(?P<name2>.+?)\s+minimieren$", re.I)
MAXIMIEREN = re.compile(rf"^(?:maximiere|maximier|vergrößere|vergroessere)\s+{_FENSTER}(?P<name>.+)$|^(?P<name2>.+?)\s+maximieren$", re.I)
BEENDEN = re.compile(rf"^(?:beende|kille|töte|toete|schieß|schiess)\s+(?:{_FUELL}\s+)*(?:{_ART}\s+)?(?:prozess\s+|programm\s+|app\s+)?"
                     rf"(?P<name>.+?)(?:\s+ab)?$", re.I)

# ---------------------------------------------------------------- Öffnen, Webseiten, Suche
OEFFNEN = re.compile(
    rf"^\s*(?:{_FUELL}\s+)*(?P<verb>öffne|oeffne|starte|start|mach)\s+(?:mir\s+)?(?:{_FUELL}\s+)*"
    rf"(?:{_ART}\s+|eine?n?\s+)?(?:programm\s+|app\s+|anwendung\s+|spiel\s+|seite\s+|webseite\s+|website\s+)?"
    r"(?P<app>.+?)\s*$", re.I)
QUALIFIER = re.compile(rf"\s+(?:auf|vom|von|am|im|in)\s+(?:dem\s+|meinem\s+|meinen\s+)?{_GERAET}\b|\s+(?:unter|in)\s+windows\b", re.I)
LAUFWERK = re.compile(r"^(?:öffne|oeffne|zeig(?:e)?)\s+(?:mir\s+)?(?:das\s+)?(?:laufwerk\s+(?P<a>[a-z])\b|(?P<b>[a-z])\s*:)\s*$", re.I)
SUCHE = re.compile(
    r"^(?:(?:google|googel|googl)\s+(?:mal\s+)?(?:nach\s+)?(?P<q1>.+)"
    r"|such(?:e)?\s+(?:mal\s+|bitte\s+)?(?:bei|auf|in|mit)\s+(?P<s2>google|youtube|amazon|wikipedia|ebay)\s+nach\s+(?P<q2>.+)"
    r"|such(?:e)?\s+(?:mal\s+|bitte\s+)?nach\s+(?P<q3>.+?)\s+(?:bei|auf|in)\s+(?P<s3>google|youtube|amazon|wikipedia|ebay))$", re.I)
SUCHSEITEN = {
    "google": "https://www.google.com/search?q=", "youtube": "https://www.youtube.com/results?search_query=",
    "amazon": "https://www.amazon.de/s?k=", "wikipedia": "https://de.wikipedia.org/w/index.php?search=",
    "ebay": "https://www.ebay.de/sch/i.html?_nkw=",
}
WEBSEITEN = {
    "youtube": ("https://www.youtube.com", "YouTube"), "google": ("https://www.google.com", "Google"),
    "netflix": ("https://www.netflix.com", "Netflix"), "amazon": ("https://www.amazon.de", "Amazon"),
    "prime video": ("https://www.amazon.de/gp/video/storefront", "Prime Video"), "disney plus": ("https://www.disneyplus.com", "Disney+"),
    "wikipedia": ("https://de.wikipedia.org", "Wikipedia"), "gmail": ("https://mail.google.com", "Gmail"),
    "google mail": ("https://mail.google.com", "Gmail"), "outlook": ("https://outlook.live.com", "Outlook"),
    "google maps": ("https://maps.google.com", "Google Maps"), "maps": ("https://maps.google.com", "Google Maps"),
    "twitch": ("https://www.twitch.tv", "Twitch"), "chatgpt": ("https://chatgpt.com", "ChatGPT"),
    "claude": ("https://claude.ai", "Claude"), "github": ("https://github.com", "GitHub"),
    "facebook": ("https://www.facebook.com", "Facebook"), "instagram": ("https://www.instagram.com", "Instagram"),
    "tiktok": ("https://www.tiktok.com", "TikTok"), "twitter": ("https://x.com", "X"),
    "reddit": ("https://www.reddit.com", "Reddit"), "ebay": ("https://www.ebay.de", "eBay"),
    "whatsapp web": ("https://web.whatsapp.com", "WhatsApp Web"), "linkedin": ("https://www.linkedin.com", "LinkedIn"),
    "pinterest": ("https://www.pinterest.de", "Pinterest"), "google drive": ("https://drive.google.com", "Google Drive"),
    "wetter": ("https://www.wetter.com", "die Wetterseite"),
}
DOMAIN = re.compile(r"^(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:de|com|org|net|eu|io|at|ch|tv|info|app|ai|dev|co|uk|fr|it|es|nl)"
                    r"(?:/\S*)?$", re.I)

# Programm-Namen → (Ziel für Windows, wie es in der Antwort heißt, nur mit „vom PC“ eindeutig?)
_APPS = [
    (("explorer", "datei explorer", "dateiexplorer", "windows explorer", "file explorer", "dateimanager", "datei manager"),
     "explorer.exe", "der Explorer", False),
    (("dieser pc", "arbeitsplatz", "mein computer", "computer ordner"), "shell:MyComputerFolder", "„Dieser PC“", False),
    (("downloads", "download ordner", "downloadordner"), "shell:Downloads", "der Download-Ordner", False),
    (("dokumente", "dokumente ordner", "eigene dateien"), "shell:Personal", "der Ordner Dokumente", False),
    (("bilder", "bilder ordner"), "shell:My Pictures", "der Ordner Bilder", False),
    (("musik ordner",), "shell:My Music", "der Ordner Musik", False),
    (("videos", "video ordner"), "shell:My Video", "der Ordner Videos", False),
    (("desktop ordner", "desktop"), "shell:Desktop", "der Desktop-Ordner", False),
    (("papierkorb",), "shell:RecycleBinFolder", "der Papierkorb", False),
    (("taschenrechner", "rechner app", "calculator"), "calc.exe", "der Rechner", False),
    (("rechner",), "calc.exe", "der Rechner", False),
    (("notepad", "notizblock", "texteditor", "windows editor"), "notepad.exe", "der Editor", False),
    (("editor",), "notepad.exe", "der Windows-Editor", True),
    (("task manager", "taskmanager", "taskmgr", "aufgabenverwaltung"), "taskmgr.exe", "der Task-Manager", False),
    (("paint",), "mspaint.exe", "Paint", False),
    (("snipping tool", "ausschneide tool", "snipping"), "snippingtool.exe", "das Snipping Tool", False),
    (("eingabeaufforderung", "cmd", "kommandozeile"), "cmd.exe", "die Eingabeaufforderung", False),
    (("konsole", "terminal"), "cmd.exe", "die Eingabeaufforderung", True),
    (("windows terminal",), "wt.exe", "das Windows-Terminal", False),
    (("powershell", "power shell"), "powershell.exe", "PowerShell", False),
    (("systemsteuerung",), "control.exe", "die Systemsteuerung", False),
    (("geräte manager", "geraete manager", "gerätemanager", "geraetemanager"), "devmgmt.msc", "der Geräte-Manager", False),
    (("datenträgerverwaltung", "datentraegerverwaltung"), "diskmgmt.msc", "die Datenträgerverwaltung", False),
    (("registry", "registrierungs editor", "regedit"), "regedit.exe", "der Registrierungs-Editor", False),
    (("windows einstellungen", "pc einstellungen", "systemeinstellungen"), "ms-settings:", "die Windows-Einstellungen", False),
    (("einstellungen",), "ms-settings:", "die Windows-Einstellungen", True),
    (("bluetooth", "bluetooth einstellungen"), "ms-settings:bluetooth", "die Bluetooth-Einstellungen", False),
    (("wlan", "wlan einstellungen", "netzwerk einstellungen", "netzwerkeinstellungen"), "ms-settings:network", "die Netzwerk-Einstellungen", False),
    (("sound einstellungen", "soundeinstellungen", "audio einstellungen", "audioeinstellungen"), "ms-settings:sound", "die Sound-Einstellungen", False),
    (("anzeige einstellungen", "anzeigeeinstellungen", "bildschirm einstellungen"), "ms-settings:display", "die Anzeige-Einstellungen", False),
    (("windows update", "updates"), "ms-settings:windowsupdate", "Windows Update", False),
    (("apps und features", "programme deinstallieren", "installierte apps"), "ms-settings:appsfeatures", "die installierten Apps", False),
    (("microsoft store", "store"), "ms-windows-store:", "der Microsoft Store", False),
    (("edge", "microsoft edge"), "microsoft-edge:", "Edge", False),
    (("browser", "internet"), "microsoft-edge:", "der Browser", True),
    (("chrome", "google chrome"), "chrome.exe", "Chrome", False),
    (("firefox",), "firefox.exe", "Firefox", False),
    (("spotify",), "spotify:", "Spotify", False),
    (("discord",), "discord:", "Discord", False),
    (("steam",), "steam:", "Steam", False),
    (("word", "microsoft word"), "winword.exe", "Word", False),
    (("excel", "microsoft excel"), "excel.exe", "Excel", False),
    (("powerpoint", "microsoft powerpoint"), "powerpnt.exe", "PowerPoint", False),
]
APPS = {name: (ziel, anzeige, nur_mit_pc) for namen, ziel, anzeige, nur_mit_pc in _APPS for name in namen}
# Diese Namen sind keine Programme (Smart Home, Gespräch, Solaris selbst) – nie als Programm/Fenster behandeln.
KEIN_PROGRAMM = re.compile(r"^(?:das\s+|die\s+|den\s+)?(?:licht|lampe|lampen|tür|tuer|türe|tore?|fenster|rollladen|rollläden|rolllaeden|"
                           r"jalousien?|garage|heizung|szene|gespräch|gespraech|chat|unterhaltung|menü|menue|solaris|jarvis|talos|"
                           r"mission|auftrag|aufgabe|neues\s+gespräch|einen?\s+neuen?\b.*|etwas|was|nichts|alles|es|das|dich|mich|"
                           r"timer|wecker|erinnerung|countdown|stoppuhr|pause|musik|spiel)$", re.I)
EIGENE = ("solaris", "jarvis", "talos")


def _eigene():
    """Feste Namen plus den Namen, den der Nutzer seinem Assistenten gegeben hat."""
    try:
        import identitaet
        return EIGENE + (identitaet.name().casefold(),)
    except Exception:
        return EIGENE


def _normal(text):
    text = text.casefold().replace("-", " ").replace("_", " ")
    text = re.sub(r"\b(?:bitte|mal|mir|für\s+mich|jetzt|wieder|öffnen|oeffnen|starten|auf|an)\b", " ", text)
    return re.sub(r"\s+", " ", text).strip(" .,!?\"'„“")


def _satz(text):
    satz = _ANREDE.sub("", text).strip()
    satz = re.sub(r"\s*\b(?:bitte|danke)\b\s*[.!?]*\s*$", "", satz, flags=re.I)
    return satz.strip(" .!?")


def _name(match):
    return next((value for key, value in match.groupdict().items() if key.startswith("name") and value), "").strip()


def _ziel(match):
    name = _normal(QUALIFIER.sub("", " " + _name(match)))
    if not name or len(name) < 2 or KEIN_PROGRAMM.match(name) or name in _eigene():
        return None
    return name


def erkennen(text):
    """Liefert (art, ...) für einen festen PC-Befehl oder None. Reine Texterkennung."""
    if not isinstance(text, str) or not 1 <= len(text) <= 200:
        return None
    satz = _satz(text)
    if satz and HILFE.match(satz):
        return ("hilfe",)
    if satz and SPEICHER.search(satz):
        return ("speicher",)
    if not satz or _FRAGE.match(satz):
        return None
    ganz = text.strip()  # „Computer, neu starten“: Weckwort kann zugleich das Gerät sein
    for muster, art in ((ABBRECHEN, "abbrechen"), (NEUSTART, "neustart"), (HERUNTERFAHREN, "herunterfahren"),
                        (RUHEZUSTAND, "ruhezustand"), (ABMELDEN, "abmelden"), (SPERREN, "sperren")):
        if muster.search(ganz):
            return (art,)
    for muster, art in ((BILDSCHIRM_AUS, "bildschirm_aus"), (SCREENSHOT, "screenshot"), (PAPIERKORB, "papierkorb")):
        if muster.match(satz):
            return (art,)
    if match := LAUT_SETZEN.search(satz):
        return ("lautstaerke", "setzen", max(0, min(100, int(match.group("wert")))))
    for muster, richtung in ((LAUTER, "hoch"), (LEISER, "runter")):
        if match := muster.match(satz):
            menge = (match.group("menge") or "").strip().casefold()
            schritt = 20 if menge in ("viel", "deutlich") else 5 if menge in ("etwas", "ein bisschen", "ein stück") else 10
            return ("lautstaerke", richtung, schritt)
    if TON_AUS.match(satz):
        return ("lautstaerke", "aus", None)
    if TON_AN.match(satz):
        return ("lautstaerke", "an", None)
    for muster, art in ((PAUSE, "pause"), (PLAY, "play"), (NAECHSTES, "next"), (VORHERIGES, "previous")):
        if muster.match(satz):
            return ("medien", art)
    if DESKTOP_ZEIGEN.match(satz):
        return ("desktop", "zeigen")
    if DESKTOP_ZURUECK.match(satz):
        return ("desktop", "zurueck")
    if match := SUCHE.match(satz):
        suche = (match.group("q1") or match.group("q2") or match.group("q3") or "").strip()
        seite = (match.group("s2") or match.group("s3") or "google").casefold()
        if suche:
            name = {"youtube": "YouTube", "ebay": "eBay"}.get(seite, seite.capitalize())
            return ("webseite", SUCHSEITEN[seite] + quote_plus(suche), f"die {name}-Suche nach „{suche}“")
    if match := LAUFWERK.match(satz):
        return ("laufwerk", (match.group("a") or match.group("b")).upper() + ":\\")
    for muster, art in ((FOKUS, "fokus"), (MINIMIEREN, "minimieren"), (MAXIMIEREN, "maximieren"), (SCHLIESSEN, "schliessen")):
        if (match := muster.match(satz)) and (name := _ziel(match)):
            return ("fenster", art, name)
    if (match := BEENDEN.match(satz)) and (name := _ziel(match)):
        return ("beenden", name)
    treffer = OEFFNEN.match(satz)
    if not treffer:
        return None
    if treffer.group("verb").casefold() == "mach" and not re.search(r"\s(?:auf|an)$", satz, re.I):
        return None  # „mach weiter“, „mach das Licht an“ – kein Programmstart
    roh = treffer.group("app")
    mit_pc = bool(QUALIFIER.search(" " + roh))
    app = _normal(QUALIFIER.sub("", " " + roh))
    if not app or KEIN_PROGRAMM.match(app) or app in _eigene():
        return None
    if (eintrag := APPS.get(app)) is not None:
        ziel, anzeige, nur_mit_pc = eintrag
        if nur_mit_pc and not mit_pc:
            return None  # gleichnamiger Bereich in Solaris – dort öffnen lassen
        return ("oeffnen", ziel, anzeige)
    if app in WEBSEITEN:
        url, anzeige = WEBSEITEN[app]
        return ("webseite", url, anzeige)
    adresse = re.sub(r"\s+punkt\s+", ".", app).replace(" ", "")
    if DOMAIN.match(adresse):
        return ("webseite", adresse if adresse.startswith("http") else "https://" + adresse, adresse)
    if len(app) <= 60 and not re.search(r"\b(?:neu|aus|zu|ab)$", app):
        return ("programm", app, mit_pc)
    return None


# ================================================================ Ausführung (nur Windows)
def oeffnen(ziel):
    os.startfile(ziel)


def ausschalten(neustart):
    befehl = ["shutdown", "/r" if neustart else "/s", "/t", "10", "/c",
              "Solaris " + ("startet den PC neu." if neustart else "fährt den PC herunter.")]
    subprocess.run(befehl, check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def abbrechen():
    ergebnis = subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return ergebnis.returncode == 0


def abmelden():
    subprocess.run(["shutdown", "/l"], check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def ruhezustand():
    # Energiesparmodus (nicht auf Platte), Weckereignisse erlaubt
    if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
        raise OSError("Windows hat den Energiesparmodus abgelehnt.")


def sperren():
    if not ctypes.windll.user32.LockWorkStation():
        raise OSError("Windows hat das Sperren abgelehnt.")


def bildschirm_aus():
    # HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2 = aus. PostMessage blockiert nicht.
    ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)


def screenshot():
    from PIL import ImageGrab

    ordner = Path(os.path.expanduser("~")) / "Pictures" / "Screenshots"
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f"Solaris-{datetime.now():%Y-%m-%d_%H-%M-%S}.png"
    ImageGrab.grab(all_screens=True).save(ziel)
    return ziel


def papierkorb_leeren():
    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND; ein schon leerer Papierkorb liefert nur einen Fehlercode
    ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x7)


def speicher():
    import psutil

    teile = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            nutzung = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        laufwerk = part.mountpoint.rstrip("\\")
        teile.append(f"{laufwerk} {nutzung.free / 1024 ** 3:.0f} GB frei von {nutzung.total / 1024 ** 3:.0f} GB")
    return teile


def desktop(art):
    import win32com.client

    shell = win32com.client.Dispatch("Shell.Application")
    (shell.MinimizeAll if art == "zeigen" else shell.UndoMinimizeALL)()


def _fenster():
    """Sichtbare Hauptfenster mit Titel und Programmname (ohne Solaris selbst)."""
    import psutil
    from pywinauto import Desktop as WindowsDesktop

    eigene = os.getpid()
    liste = []
    for win in WindowsDesktop(backend="win32").windows():
        try:
            titel = win.window_text()
            if not titel or not win.is_visible():
                continue
            pid = win.process_id()
            if pid == eigene:
                continue
            programm = Path(psutil.Process(pid).name()).stem.casefold()
        except Exception:
            continue
        if programm in ("pythonw", "python") or (programm == "msedgewebview2" and any(n in titel.casefold() for n in _eigene())):
            continue
        liste.append((win, titel, programm))
    return liste


def _treffer(name, liste):
    name = name.casefold()
    bester, wert = None, 0
    for eintrag in liste:
        _win, titel, programm = eintrag
        t = titel.casefold()
        if programm in (name, name.replace(" ", "")):
            punkte = 100
        elif len(name) >= 3 and name.replace(" ", "") in programm:
            punkte = 85
        elif re.search(r"\b" + re.escape(name) + r"\b", t):
            punkte = 80
        elif len(name) >= 3 and name in t:
            punkte = 70
        else:
            continue
        if punkte > wert:
            bester, wert = eintrag, punkte
    return bester


def fenster(art, name):
    """Fenster holen, schließen, minimieren oder maximieren. Gibt den Fenstertitel zurück oder None."""
    eintrag = _treffer(name, _fenster())
    if eintrag is None:
        return None
    win, titel, _programm = eintrag
    if art == "fokus":
        if win.is_minimized():
            win.restore()
        win.set_focus()
    elif art == "schliessen":
        win.close()
    elif art == "minimieren":
        win.minimize()
    elif art == "maximieren":
        win.maximize()
    return titel


GESCHUETZT = {"explorer", "csrss", "winlogon", "services", "lsass", "svchost", "system", "smss", "wininit", "dwm",
              "pythonw", "python", "ollama", "msedgewebview2", "conhost", "fontdrvhost", "sihost", "taskhostw",
              "runtimebroker", "searchhost", "startmenuexperiencehost", "ctfmon", "registry", "memory compression"}


def prozesse_finden(name):
    """Laufende Prozesse, deren Programmname zum Namen passt (ohne Solaris und Windows-Kern)."""
    import psutil

    name = name.casefold().replace(" ", "")
    gefunden = []
    for proc in psutil.process_iter(["pid", "name"]):
        stamm = Path(proc.info["name"] or "").stem.casefold()
        if not stamm or stamm in GESCHUETZT or proc.info["pid"] in (0, 4, os.getpid()):
            continue
        if stamm == name or (len(name) >= 3 and name in stamm):
            gefunden.append(proc)
    return gefunden


def prozesse_beenden(prozesse):
    import psutil

    for proc in prozesse:
        with suppress(psutil.Error):
            proc.terminate()
    _weg, uebrig = psutil.wait_procs(prozesse, timeout=4)
    for proc in uebrig:
        with suppress(psutil.Error):
            proc.kill()
    return len(prozesse)


_STARTMENUE = {"zeit": 0.0, "apps": []}


def _startmenue():
    if time.monotonic() - _STARTMENUE["zeit"] > 600 or not _STARTMENUE["apps"]:
        powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        skript = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                  "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
        ergebnis = subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", skript],
                                  capture_output=True, encoding="utf-8", errors="replace", timeout=20,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        daten = json.loads(ergebnis.stdout.strip() or "[]")
        _STARTMENUE["apps"] = [daten] if isinstance(daten, dict) else list(daten)
        _STARTMENUE["zeit"] = time.monotonic()
    return _STARTMENUE["apps"]


def _sauber(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", text.casefold())).strip()


def programm_waehlen(name, apps):
    """Bestes Startmenü-Programm zum Namen aus einer Liste [{Name, AppID}]: (Name, AppID) oder None."""
    ziel = _sauber(name)
    if not ziel:
        return None
    bester, wert = None, 0.0
    for app in apps:
        titel = _sauber(str(app.get("Name") or ""))
        if not titel or not app.get("AppID"):
            continue
        if re.search(r"\b(?:uninstall|deinstall|entfernen|readme|hilfe|help|handbuch|website|support)\b", titel):
            continue
        if titel == ziel:
            punkte = 100.0
        elif titel.startswith(ziel):
            punkte = 90.0 - len(titel) / 100
        elif re.search(r"\b" + re.escape(ziel) + r"\b", titel):
            punkte = 80.0 - len(titel) / 100
        elif len(ziel.split()) > 1 and all(wort in titel for wort in ziel.split()):
            punkte = 70.0 - len(titel) / 100
        else:
            punkte = difflib.SequenceMatcher(None, ziel, titel).ratio() * 70
            if punkte < 56:
                continue
        if punkte > wert:
            bester, wert = app, punkte
    if bester is None:
        return None
    return str(bester["Name"]), str(bester["AppID"])


def programm_suchen(name):
    return programm_waehlen(name, _startmenue())


def programm_starten(app_id):
    os.startfile("shell:AppsFolder\\" + app_id)
