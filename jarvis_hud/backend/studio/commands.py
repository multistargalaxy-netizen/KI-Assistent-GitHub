"""Befehle für die JARVIS-Oberfläche: Menüs öffnen, Modus und Preset wählen, Unterhaltungen.

Häufige Sätze werden sofort erkannt (auch mit kleinen Modellen und per Sprache).
Alles andere kann das Modell über das Werkzeug app_control auslösen.
"""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .core import MODES, STUDIO

AVATAR_MENU = ("aussehen", "avatar", "gesicht aendern")

# Menüname (klein, ohne Umlaute) -> (Tab, Abschnitt, Anzeigename)
MENUS = [
    (("konsole", "assistent", "chat fenster", "startseite", "hauptseite", "cockpit"), ("hud", None, "Start")),
    (("kommandozentrale", "kommando zentrale", "zentrale", "einsatzmodus", "pygpt", "py gpt", "pi gpt", "modus", "modi", "modis"), ("studio", "modes", "Gespräch · Modus")),
    (("persoenlichkeiten", "persoenlichkeit", "presets", "preset", "rollen", "rolle", "personas"), ("studio", "presets", "Gespräch · Persönlichkeiten")),
    (("logbuch", "unterhaltungen", "unterhaltung", "gespraeche", "gespraech", "chats", "verlaeufe", "alte chats"),
     ("studio", "chats", "Gespräch · Gespräche")),
    (("datenkapseln", "datenkapsel", "dateianhaenge", "anhaenge", "anhang", "dateien anhaengen", "datei anhaengen"), ("studio", "files", "Gespräch · Dateien")),
    (("optical sensor", "optischer sensor", "sensor", "bildschirm analyse", "vision"), ("vision", None, "Werkzeuge · Bildschirm-Analyse")),
    (("3d viewer", "3d", "viewer", "blueprint", "modellansicht"), ("blueprint", None, "Kreativ · 3D-Ansicht")),
    (("memory", "vault", "gedaechtnis", "erinnerungen", "dokumente", "dokumentenbibliothek", "tresor"),
     ("memory", None, "Wissen · Erinnerungen")),
    (("routinen", "routine", "termine", "timer", "musik", "mediensteuerung", "aufgaben"),
     ("routines", None, "Zuhause & Automatik · Routinen")),
    (("mcp", "mcp extensions", "erweiterungen", "extensions", "server"), ("mcp", None, "Verbindungen · Erweiterungen")),
    (("security", "sicherheit", "voice lock", "stimmprobe", "stimmtraining", "personen", "anrede", "security und voice"),
     ("voice", None, "System · Sicherheit & Stimmerkennung")),
    (("forge", "jarvis forge", "werkstatt", "projekte", "upgrade", "selbst upgrade"), ("forge", None, "System · Selbst-Upgrade")),
    (("arbeitsplatz", "notizbuch", "notizen", "notiz"), ("work", "notes", "Gespräch · Notizbuch")),
    (("prompt vorlagen", "vorlagen", "prompts"), ("work", "templates", "Gespräch · Prompt-Vorlagen")),
    (("chatverlauf", "letzte eingaben", "verlauf"), ("work", "history", "Gespräch · Chatverlauf")),
    (("sprachmatrix", "uebersetzer", "uebersetzen", "uebersetzung", "translator"), ("studio", "translate", "Wissen · Übersetzen")),
    (("holo skizze", "holoskizze", "skizze", "zeichnen", "zeichenbrett", "malen", "malprogramm", "painter", "zeichnung"), ("studio", "draw", "Kreativ · Zeichnen")),
    (("systeme", "plugins", "plugin", "faehigkeiten", "tools"), ("studio", "tools", "Werkzeuge · Werkzeugliste")),
    (("neuralkern", "neural kern", "ki modell", "modell", "modelle", "sprachmodell", "gehirn"), ("studio", "model", "System · Lokale Modelle")),
    (("missionsplaner", "mission", "missionen", "agent planer", "planer"), ("studio", "mission", "Zuhause & Automatik · Missionen")),
    (("wissensarchiv", "wissen", "sammlungen", "sammlung", "indexe", "index", "archiv"), ("studio", "knowledge", "Wissen · Wissensarchiv")),
    (("bildschmiede", "bilder", "bild erzeugen", "bildgenerator", "galerie"), ("studio", "images", "Kreativ · Bilder")),
    (("zeitplaner", "zeitplan", "geplante aufgaben", "cron", "automatisierungen"), ("studio", "schedule", "Zuhause & Automatik · Zeitplan")),
    (("feinabstimmung", "feineinstellungen", "antwortlaenge", "schriftgroesse"), ("studio", "tune", "Gespräch · Feinabstimmung")),
    (("zugaenge", "zugang", "api schluessel", "schluessel", "zugangsdaten", "passwoerter"), ("studio", "access", "Verbindungen · Zugänge")),
    (("kamera auge", "kamera", "webcam", "foto"), ("studio", "camera", "Werkzeuge · Kamera")),
    (("routinen", "routine", "kurzbefehle", "kurzbefehl", "makros", "makro", "befehlsketten"), ("studio", "shortcuts", "Zuhause & Automatik · Routinen")),
    (("verbrauch", "tokens", "kosten"), ("studio", "model", "System · Lokale Modelle (Verbrauch)")),
    (("zuhause", "zuhause und automatik", "haus"), ("studio", "smarthome", "Zuhause & Automatik · Smart Home")),
    (("system", "systembereich"), ("settings", "model", "System · KI-Anbieter")),
    (("gespraech", "gespraeche bereich"), ("studio", "modes", "Gespräch · Modus")),
    (("kreativ", "kreativlabor", "kreativ labor", "labor"), ("studio", "images", "Kreativ · Bilder")),
    (("systemkern", "system kern"), ("studio", "model", "System · Lokale Modelle")),
    (("automatik", "automatisierung", "automation"), ("studio", "smarthome", "Zuhause & Automatik · Smart Home")),
    (("verbindungen", "verbindung"), ("studio", "dienste", "Verbindungen · Online-Dienste")),
    (("werkzeuge", "werkzeugkasten", "dateimanager", "datei manager", "explorer", "dateien", "ordner ansicht"), ("studio", "dateien", "Werkzeuge · Dateien")),
    (("texteditor", "text editor", "editor", "notepad"), ("studio", "editor", "Werkzeuge · Editor")),
    (("terminal", "powershell", "python konsole", "eingabeaufforderung", "sandkasten"), ("studio", "terminal", "Werkzeuge · Terminal")),
    (("browser", "webbrowser", "internet browser", "lesemodus"), ("studio", "browser", "Werkzeuge · Browser")),
    (("canvas", "html canvas", "html"), ("studio", "canvas", "Werkzeuge · HTML-Vorschau")),
    (("mediaplayer", "media player", "player", "videoplayer", "musikplayer"), ("studio", "player", "Werkzeuge · Player")),
    (("transkribierer", "transkription", "transkribieren", "abschreiben"), ("studio", "transkript", "Werkzeuge · Abschrift")),
    (("kalender", "tagesnotizen", "kalendernotizen"), ("studio", "kalender", "Werkzeuge · Kalender")),
    (("smart home", "smarthome", "lampen", "lampe", "licht", "lichter", "beleuchtung", "steckdosen", "szenen", "hue", "home assistant",
      "shelly", "geraete steuern", "haussteuerung"), ("studio", "smarthome", "Zuhause & Automatik · Smart Home")),
    (("agenten", "agenten baukasten", "agentenbaukasten", "agent baukasten", "eigene agenten"), ("studio", "agenten", "Zuhause & Automatik · Agenten")),
    (("api befehle", "apis", "api", "schnittstellen"), ("studio", "apis", "Verbindungen · API-Befehle")),
    (("was ist aktiv", "uebersicht", "status", "statusuebersicht", "was laeuft", "was ist eingerichtet", "ampel"),
     ("studio", "uebersicht", "Verbindungen · Was ist aktiv?")),
    (("online dienste", "onlinedienste", "dienste", "konten", "google", "gmail", "facebook", "bitbucket"), ("studio", "dienste", "Verbindungen · Online-Dienste")),
    (("bedeutungssuche", "bedeutungs suche", "semantische suche"), ("studio", "bedeutung", "Wissen · Bedeutungssuche")),
    (("profile", "profil", "profilwechsel"), ("studio", "profile", "System · Profile")),
    (("gespraechsordner", "ordner", "chat ordner"), ("studio", "ordner", "Gespräch · Ordner")),
    (("sicherung", "backup", "datensicherung", "wiederherstellen"), ("studio", "sicherung", "System · Sicherung")),
    (("papierkorb", "geloeschtes", "geloeschte sachen", "wiederherstellen papierkorb", "muelleimer"), ("studio", "papierkorb", "System · Papierkorb")),
    (("sicherheit", "risikostufen", "risikostufe", "sicherheitsprotokoll", "protokoll", "freigaben"), ("studio", "sicherheit", "System · Sicherheit")),
    (("startdiagnose", "diagnose", "startbericht"), ("studio", "startdiagnose", "System · Startdiagnose")),
    (("diktieren", "diktat", "diktierfunktion", "diktiertaste", "diktat taste"), ("voice", None, "Diktieren per Taste · Stimme & Sicherheit")),
    (("sprachbefehle", "befehle", "befehlsliste", "sprachkommandos", "hilfe"), ("studio", "sprachbefehle", "System · Sprachbefehle")),
    (("oberflaechensprache", "sprache der oberflaeche", "menuesprache", "ui sprache"), ("studio", "sprache", "System · Sprache")),
    (("update", "updates", "nach updates suchen", "such nach updates", "aktualisierung", "aktualisieren", "neue version",
      "version"), ("settings", "update", "System · Update")),
    (("einstellungen", "settings", "ki anbieter", "anbieter"), ("settings", "model", "System · KI-Anbieter")),
    (("stimme und audio", "audio", "stimme", "lautsprecher", "mikrofon", "ton", "sprache"),
     ("settings", "audio", "System · Stimme & Audio")),
    (("oberflaeche", "oberflaeche und module", "groesse", "design", "skin", "gesicht", "auge", "module", *AVATAR_MENU),
     ("settings", "appearance", "System · Aussehen")),
]


def plain(text):
    text = unicodedata.normalize("NFKD", str(text).casefold())
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = text.replace("ae", "ae")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _strip_umlauts(text):
    return (str(text).casefold().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss"))


def find_menu(target):
    wanted = plain(_strip_umlauts(target))
    wanted = re.sub(r"\b(?:das|die|den|dem|der|mein|meine|meinen|menue|menu|bereich|seite|fenster|reiter|tab|"
                    r"panel|bitte|mal|jetzt|von|fuer|zum|zur)\b", " ", wanted)
    wanted = re.sub(r"\s+", " ", wanted).strip()
    if not wanted:
        return None
    best = None
    for names, entry in MENUS:
        for name in names:
            if wanted == name:
                return entry
            if re.search(rf"\b{re.escape(name)}\b", wanted) and (best is None or len(name) > best[0]):
                best = (len(name), entry)
    return best[1] if best else None


def find_mode(target):
    wanted = plain(_strip_umlauts(target))
    aliases = {
        "chat": ("chat", "normal", "standard", "gespraech"),
        "completion": ("vervollstaendigen", "vervollstaendigung", "fortsetzen", "weiterschreiben", "completion"),
        "files": ("dateien", "datei", "mit dateien", "dokumente", "dateien chatten"),
        "research": ("recherche", "internet", "web", "suche", "research"),
        "vision": ("vision", "sehen", "bildschirm"),
        "agent": ("agent", "agenten"),
        "expert": ("experten", "experte", "expert", "team"),
        "computer": ("computer", "computer steuern", "steuern", "pc steuerung"),
        "image": ("bild", "bilder", "bild prompts", "bildprompts", "image"),
    }
    for mode, names in aliases.items():
        if any(re.search(rf"\b{re.escape(name)}\b", wanted) for name in names):
            return mode
    return None


def find_preset(target):
    wanted = plain(_strip_umlauts(target))
    if not wanted:
        return None
    presets = STUDIO.presets()
    for item in presets:
        if plain(_strip_umlauts(item["name"])) == wanted:
            return item
    for item in presets:
        name = plain(_strip_umlauts(item["name"]))
        if wanted in name or name.split(" ")[0] == wanted.split(" ")[0]:
            return item
    return None


LEAD = r"^(?:(?:hey|hallo|ok|okay)\s+)?(?:jarvis|computer)?[\s,]*(?:bitte\s+|kannst\s+du\s+(?:mir\s+)?|mach\s+mal\s+)?"
OPEN = re.compile(LEAD + r"(?:oeffne|oeffnen|zeig(?:e)?(?:\s+mir)?|geh(?:e)?\s+(?:zu|in|auf|ins)|(?:wechsle|wechsel|wechseln)\s+(?:zu|in|ins|auf)|"
                  r"spring(?:e)?\s+(?:zu|in|ins)|mach(?:e)?)\s+(?P<target>.+?)(?:\s+(?:auf|an))?(?:\s+bitte)?[\s.!?]*$")
OPEN_AVATAR = re.compile(LEAD + r"(?P<target>" + "|".join(AVATAR_MENU) + r")[\s.!?]*$")
MODE = re.compile(LEAD + r"(?:(?:wechsle|wechsel|wechseln|schalte?|geh(?:e)?|stell(?:e)?)\s+(?:in|auf|zu|um\s+auf)\s+(?:den\s+)?"
                  r"(?P<a>.+?)[\s-]*modus|(?:aktiviere|starte|nimm|verwende)\s+(?:den\s+)?(?P<b>.+?)[\s-]*modus|"
                  r"modus\s+(?P<c>.+?))(?:\s+(?:um|an|ein))?(?:\s+bitte)?[\s.!?]*$")
PRESET = re.compile(LEAD + r"(?:nimm|verwende|benutze|aktiviere|waehle|(?:wechsle|wechsel)\s+(?:zu|zum|auf|aufs))\s+(?:das\s+)?preset\s+"
                    r"(?P<name>.+?)(?:\s+bitte)?[\s.!?]*$|" + LEAD[1:] +
                    r"(?:sei|spiel|werde)\s+(?:jetzt\s+)?(?:mein(?:en)?|ein(?:en)?|der|die)\s+(?P<role>.+?)[\s.!?]*$")
NEW_CHAT = re.compile(LEAD + r"(?:starte?\s+|beginne?\s+|mach(?:e)?\s+|oeffne\s+)?(?:eine?n?\s+)?neue[nrs]?\s+"
                      r"(?:unterhaltung|gespraech|chat)(?:\s+(?:an|auf))?(?:\s+bitte)?[\s.!?]*$")
NEW_PRESET = re.compile(LEAD + r"(?:erstelle|lege|leg|mach(?:e)?)\s+(?:ein\s+)?(?:neues\s+)?preset\s*(?:an\s*)?"
                        r"(?:namens|mit\s+dem\s+namen|fuer|fur)?\s*(?P<name>.*?)(?:\s+an)?[\s.!?]*$")
MISSION = re.compile(LEAD + r"(?:mission|starte?\s+(?:eine\s+)?mission|plane\s+und\s+(?:erledige|fuehre\s+aus|mach)|"
                     r"erledige\s+(?:das\s+)?als\s+mission)\s*[:,]?\s+(?P<goal>.{4,})$")
RESET = re.compile(LEAD + r"(?:(?:modus|modi|preset)\s+(?:aus|beenden|zuruecksetzen|weg)|(?:beende|verlasse|stopp?e?)\s+(?:den\s+)?"
                   r"(?:modus|preset)|(?:zurueck\s+(?:zum|in\s+den)\s+)?(?:normalen?|standard)[\s-]?modus|"
                   r"normal(?:er)?\s+(?:modus|dialog)|raus\s+aus\s+dem\s+modus|alles\s+zuruecksetzen|"
                   r"(?:schalte?|mach)\s+(?:den\s+)?modus\s+aus)(?:\s+bitte)?[\s.!?]*$")
SEARCH = re.compile(LEAD + r"(?:such(?:e)?|finde?)\s+(?:in\s+)?(?:meinen\s+|den\s+)?(?:unterhaltungen|gespraechen|chats)\s+"
                    r"(?:nach\s+)?(?P<query>.+?)[\s.!?]*$")

# 3D-Viewer: zerlegen, zusammenbauen, Animation, Ausstellungsmodus, Aufbau-Scan
_OBJ = r"(?:(?:das|dein|mein|dieses?)\s+)?(?:modell|objekt|hologramm|teil|3d\s+modell|blueprint)"
VIEWER = [
    ("explode", re.compile(LEAD + r"(?:" + _OBJ + r"\s+(?:zerlegen|auseinander\s*nehmen|explodieren)|(?:zerleg(?:e)?|explodier(?:e)?)\s+"
                           + _OBJ + r"|explosionsansicht(?:\s+(?:an|ein|zeigen))?|nimm\s+" + _OBJ + r"\s+auseinander)(?:\s+bitte)?[\s.!?]*$")),
    ("assemble", re.compile(LEAD + r"(?:" + _OBJ + r"\s+(?:zusammen\s*bauen|zusammen\s*setzen)|(?:bau|setz)(?:e)?\s+" + _OBJ
                            + r"\s+(?:wieder\s+)?zusammen|zusammen\s*bauen|explosionsansicht\s+aus)(?:\s+bitte)?[\s.!?]*$")),
    ("play", re.compile(LEAD + r"(?:(?:spiel(?:e)?|starte?)\s+(?:die\s+)?animation(?:\s+ab)?|animation\s+(?:abspielen|starten|an|ein|ab))"
                        r"(?:\s+bitte)?[\s.!?]*$")),
    ("pause", re.compile(LEAD + r"(?:(?:stopp?e?|pausiere|halte?)\s+(?:die\s+)?animation(?:\s+an)?|animation\s+(?:stopp?e?n?|pausieren|"
                         r"pause|anhalten|aus))(?:\s+bitte)?[\s.!?]*$")),
    ("still", re.compile(LEAD + r"(?:(?:hoer|hor)\s+auf\s+(?:es\s+|das\s+modell\s+)?zu\s+drehen|drehen\s+(?:aus|stoppen|beenden)|"
                         r"(?:stopp?e?|beende)\s+(?:die\s+)?(?:drehung|ausstellung(?:smodus)?)|ausstellungsmodus\s+aus|"
                         + _OBJ + r"\s+(?:anhalten|stillhalten))(?:\s+bitte)?[\s.!?]*$")),
    ("rotate", re.compile(LEAD + r"(?:dreh(?:e)?\s+" + _OBJ + r"|" + _OBJ + r"\s+drehen|ausstellungsmodus(?:\s+(?:an|ein|starten))?|"
                          r"(?:starte?|aktiviere)\s+(?:den\s+)?ausstellungsmodus|lass\s+" + _OBJ + r"\s+(?:sich\s+)?drehen)"
                          r"(?:\s+bitte)?[\s.!?]*$")),
    ("scan", re.compile(LEAD + r"(?:" + _OBJ + r"\s+(?:scannen|aufbauen|neu\s+aufbauen)|(?:scanne?|bau(?:e)?)\s+" + _OBJ
                        + r"(?:\s+(?:neu\s+)?auf)?|aufbau(?:\s*-?\s*(?:scan|animation))?(?:\s+(?:abspielen|zeigen|starten))?|"
                        r"scan\s+(?:abspielen|starten))(?:\s+bitte)?[\s.!?]*$")),
]
VIEWER += [
    ("calm", re.compile(LEAD + r"(?:effekte?\s+(?:aus|weg|beenden|stoppen)|kein(?:e|en)?\s+effekte?|(?:schalte?|mach)\s+(?:den\s+|die\s+)?effekte?\s+aus|"
                        r"(?:hoer|hor)\s+auf\s+zu\s+(?:schweben|pulsieren|flackern|glitchen))(?:\s+bitte)?[\s.!?]*$")),
    ("float", re.compile(LEAD + r"(?:(?:lass|lasse)\s+" + _OBJ + r"\s+schweben|" + _OBJ + r"\s+schweben(?:\s+lassen)?|schweben(?:\s+lassen)?|"
                         r"schwebe(?:effekt|modus)(?:\s+an)?)(?:\s+bitte)?[\s.!?]*$")),
    ("pulse", re.compile(LEAD + r"(?:(?:lass|lasse)\s+" + _OBJ + r"\s+pulsieren|" + _OBJ + r"\s+pulsieren(?:\s+lassen)?|pulsieren(?:\s+lassen)?|"
                         r"puls(?:effekt|ieren)?\s+an)(?:\s+bitte)?[\s.!?]*$")),
    ("glitch", re.compile(LEAD + r"(?:glitch(?:\s*-?\s*effekt)?(?:\s+an)?|signalst(?:oe|ö)rung|(?:lass|lasse)\s+" + _OBJ + r"\s+(?:glitchen|flackern|stoeren)|"
                          r"st(?:oe|ö)rung(?:seffekt)?\s+an|" + _OBJ + r"\s+(?:glitchen|flackern)(?:\s+lassen)?)(?:\s+bitte)?[\s.!?]*$")),
]
_SCREEN = r"(?:haupt)?(?:bildschirm\w*|monitor\w*|fernseh\w*|tv|display\w*|screen)"
DISPLAY_MOVE = re.compile(LEAD + r"(?:(?:wechsel\w*|geh\w*|zieh\w*|beweg\w*|verschieb\w*|schieb\w*|spring\w*|komm\w*|zeig(?:e)?\s+dich|"
                          r"mach\s+dich|leg\s+dich)\s+(?:dich\s+|das\s+fenster\s+|mal\s+)*(?:bitte\s+)?(?:auf|zu|in|an|ins|r(?:ü|ue)ber\s+auf)\s+"
                          r"(?P<a>.{0,40}?" + _SCREEN + r".{0,30}?)|(?P<b>.{0,40}?" + _SCREEN + r".{0,30}?)\s+wechseln)(?:\s+bitte)?[\s.!?]*$")
DISPLAY_WHERE = re.compile(LEAD + r"(?:auf\s+welche[mn]\s+" + _SCREEN + r"\s+(?:bist|l(?:ä|ae)ufst)\s+du|wo\s+(?:bist|l(?:ä|ae)ufst)\s+du\s+gerade|"
                           r"welche\s+" + _SCREEN + r"\s+gibt\s+es|welche\s+(?:bildschirme|monitore)\s+(?:habe|hab)\s+ich)[\s.!?]*$")
VIEWER_ACTIONS = {"explode", "assemble", "play", "pause", "still", "rotate", "scan", "float", "pulse", "glitch", "calm"}


def route(prompt):
    """Erkennt Bedienbefehle. Gibt {"action":..., "target":...} oder None zurück."""
    text = _strip_umlauts(prompt).strip()
    if len(text) > 160:
        return None
    if DISPLAY_WHERE.match(text):
        return {"action": "display", "target": "?"}
    if match := DISPLAY_MOVE.match(text):
        return {"action": "display", "target": (match.group("a") or match.group("b") or "").strip()}
    for action, pattern in VIEWER:
        if pattern.match(text):
            return {"action": "viewer", "target": action}
    if match := MISSION.match(text):
        return {"action": "mission", "target": match.group("goal").strip()}
    if RESET.match(text):
        return {"action": "reset", "target": ""}
    if match := NEW_CHAT.match(text):
        return {"action": "new_conversation", "target": ""}
    if match := NEW_PRESET.match(text):
        return {"action": "create_preset", "target": match.group("name").strip()}
    if match := SEARCH.match(text):
        return {"action": "search_conversations", "target": match.group("query").strip()}
    if match := MODE.match(text):
        target = match.group("a") or match.group("b") or match.group("c") or ""
        if find_mode(target):
            return {"action": "set_mode", "target": target}
    if match := PRESET.match(text):
        target = (match.group("name") or match.group("role") or "").strip()
        if match.group("name") or find_preset(target):
            return {"action": "set_preset", "target": target}
    if match := OPEN.match(text) or OPEN_AVATAR.match(text):
        target = match.group("target")
        # "mach das Licht an" o. ä. ist kein Menü: nur bekannte Menüs zählen.
        if find_menu(target):
            return {"action": "open_menu", "target": target}
    return None


class AppControl(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["open_menu", "set_mode", "reset", "mission", "set_preset", "new_conversation", "create_preset",
                    "search_conversations", "viewer", "display"]
    target: str = Field(default="", max_length=120,
                        description="Menüname, Modusname, Preset-Name, Name für ein neues Preset, Suchbegriff oder beim "
                                    "3D-Viewer: explode, assemble, play, pause, rotate, still, scan, float, pulse, glitch, calm; "
                                    "beim Bildschirmwechsel (display) der gewünschte Bildschirm, z. B. Fernseher, links, 2")


def menu_names():
    return ", ".join(entry[2] for _, entry in MENUS)


def mode_names():
    return ", ".join(item["label"] for item in MODES.values())
