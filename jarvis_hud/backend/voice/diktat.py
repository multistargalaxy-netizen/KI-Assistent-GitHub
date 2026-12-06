"""Diktieren per Taste: Taste gedrückt halten, sprechen, loslassen – der Text erscheint im gerade aktiven Programm.

Alles läuft lokal: Aufnahme über das gewählte Windows-Mikrofon, Erkennung mit Whisper, Schreiben per Tastatureingabe.
Die Taste wird nur abgefragt, nicht abgefangen – andere Programme sehen sie weiterhin. Damit Tastenkürzel wie
„rechte Strg + C“ nicht versehentlich ein Diktat auslösen, startet die Aufnahme erst nach kurzem Halten und bricht ab,
sobald dabei eine andere Taste gedrückt wird.

Das Diktat ist eine Handlung des Nutzers selbst (er hält die Taste), keine Automatik: Es läuft deshalb auch während
eines Not-Halts und braucht keine Freigabe. Ins Sicherheitsprotokoll kommt nur die Länge, nie der Text.
"""

import asyncio
import ctypes
import logging
import os
import re
import time
from contextlib import suppress
from threading import Event

from audio.device_router import AudioUnavailable, RouteChanged

from . import audio

LOG = logging.getLogger(__name__)

# Einstellung → (Anzeige, virtuelle Tastencodes, die gleichzeitig gehalten werden)
TASTEN = {
    "rstrg": ("Rechte Strg-Taste", (0xA3,)),
    "pause": ("Pause-Taste", (0x13,)),
    "rollen": ("Rollen-Taste", (0x91,)),
    "f9": ("F9", (0x78,)),
    "f10": ("F10", (0x79,)),
    "strg_win": ("Strg + Windows-Taste", (0x11, 0x5B)),
    "aus": ("Aus", ()),
}
STANDARD = "rstrg"
MINDEST_HALTEN = 0.3   # so lange muss die Taste gehalten werden, bevor die Aufnahme beginnt
MAX_SEKUNDEN = 120     # längstes Diktat am Stück
MIN_AUDIO = 0.4        # kürzere Aufnahmen sind meist nur ein versehentlicher Tastendruck

# Generische und seitenbezogene Codes derselben Taste gelten nicht als „andere Taste“.
_GLEICH = {0x11: {0xA2, 0xA3}, 0xA2: {0x11}, 0xA3: {0x11}, 0x10: {0xA0, 0xA1}, 0x12: {0xA4, 0xA5}, 0x5B: set()}
_MAUS = {0x01, 0x02, 0x04, 0x05, 0x06}
_UMSCHALTER = (0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5)


_BEFEHLE = {"neue zeile": "\n", "neuer absatz": "\n\n"}
# Ein Befehl zählt nur am Anfang, nach Satzzeichen oder nach einem Komma – „Eine neue Zeile ist leer“ bleibt Text.
# Danach geschluckte Satzzeichen; ein Komma nur, wenn nicht gleich der nächste Befehl folgt.
_BEFEHL = re.compile(
    r"(?:^|(?<=[.!?;:])\s*|\s*,\s*)\b(neue\s+zeile|neuer\s+absatz)\b(?:[\s.;:!?]|,(?!\s*neue))*", re.I)


def nachbearbeiten(text):
    """Gesprochene Befehle umsetzen: „neue Zeile“, „neuer Absatz“. Sonst bleibt Whispers Text, wie er ist."""
    text = " ".join(str(text).split())
    text = _BEFEHL.sub(lambda treffer: _BEFEHLE[" ".join(treffer[1].casefold().split())], text)
    text = re.sub(r"[ \t]+\n", "\n", text).strip(" ")
    if text and not text.endswith("\n"):
        text += " "  # damit das nächste Diktat nicht am letzten Wort klebt
    return text


# ---------------------------------------------------------------- Windows: Tastatur und Zwischenablage
if os.name == "nt":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _ULONG_PTR = ctypes.c_size_t

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", _ULONG_PTR)]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", _ULONG_PTR)]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _EINGABE_U(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _EINGABE_U)]

    _user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
    _user32.SendInput.restype = wintypes.UINT
    _kernel32.GlobalAlloc.restype = ctypes.c_void_p
    _kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalLock.argtypes = (ctypes.c_void_p,)
    _kernel32.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    _kernel32.GlobalFree.argtypes = (ctypes.c_void_p,)
    _user32.SetClipboardData.restype = ctypes.c_void_p
    _user32.SetClipboardData.argtypes = (wintypes.UINT, ctypes.c_void_p)
    _user32.OpenClipboard.argtypes = (wintypes.HWND,)
    _user32.CreateWindowExW.restype = wintypes.HWND
    _user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
    _user32.DestroyWindow.argtypes = (wintypes.HWND,)


def gedrueckt(code):
    return bool(_user32.GetAsyncKeyState(code) & 0x8000)


def alle_gedrueckt(codes):
    return bool(codes) and all(gedrueckt(code) for code in codes)


def andere_taste(codes):
    """True, wenn außer der Diktier-Taste noch eine andere Taste gehalten wird (dann ist es ein Tastenkürzel)."""
    erlaubt = set(codes) | _MAUS
    for code in codes:
        erlaubt |= _GLEICH.get(code, set())
    return any(gedrueckt(code) for code in range(0x08, 0xFF) if code not in erlaubt)


def umschalter_gedrueckt():
    return any(gedrueckt(code) for code in _UMSCHALTER)


def vordergrund():
    return _user32.GetForegroundWindow()


def _taste(vk=0, zeichen=0, los=False, unicode=False):
    flags = (0x0004 if unicode else 0) | (0x0002 if los else 0)  # KEYEVENTF_UNICODE, KEYEVENTF_KEYUP
    eingabe = _INPUT(type=1)  # INPUT_KEYBOARD
    eingabe.u.ki = _KEYBDINPUT(wVk=vk, wScan=zeichen, dwFlags=flags, time=0, dwExtraInfo=0)
    return eingabe


def _gruppen(text):
    """Eingaben je Zeichen gebündelt – ein Block endet nie mitten in einem Zeichen (Umschalt bliebe sonst gedrückt)."""
    gruppen = []
    for teil in re.split(r"(\n)", text):
        if teil == "\n":  # Umschalt+Enter: neue Zeile, ohne in Chat-Programmen gleich abzuschicken
            gruppen.append([_taste(0x10), _taste(0x0D), _taste(0x0D, los=True), _taste(0x10, los=True)])
            continue
        daten = teil.encode("utf-16-le")
        for i in range(0, len(daten), 2):
            einheit = int.from_bytes(daten[i:i + 2], "little")
            gruppen.append([_taste(zeichen=einheit, unicode=True), _taste(zeichen=einheit, unicode=True, los=True)])
    return gruppen


def _eingaben(text):
    return [eingabe for gruppe in _gruppen(text) for eingabe in gruppe]


def tippen(text, ziel, abbrechen=lambda: False):
    """Text als Tastatureingabe ins Fenster `ziel` schreiben.

    Vor jedem Block wird geprüft, ob das Fenster noch vorne ist, keine Strg/Alt/Umschalt/Win-Taste gehalten wird und
    Solaris nicht gerade beendet. Rückgabe: (geschrieben, grund) – grund ist None, wenn alles geschrieben wurde.
    """
    gruppen, geschrieben = _gruppen(text), 0
    while geschrieben < len(gruppen):
        if abbrechen():
            return geschrieben, "beendet"
        if vordergrund() != ziel:
            return geschrieben, "fenster"
        if umschalter_gedrueckt():
            return geschrieben, "taste"
        block, anzahl = [], 0
        for gruppe in gruppen[geschrieben:]:
            if block and len(block) + len(gruppe) > 120:
                break
            block += gruppe
            anzahl += 1
        feld = (_INPUT * len(block))(*block)
        if _user32.SendInput(len(block), feld, ctypes.sizeof(_INPUT)) != len(block):
            return geschrieben, "gesperrt"
        geschrieben += anzahl
        time.sleep(0.01)
    return geschrieben, None


def zwischenablage(text):
    """Text in die Windows-Zwischenablage legen. Ein eigenes, unsichtbares Fenster ist Pflicht: mit OpenClipboard(NULL)
    würde EmptyClipboard den Besitzer löschen und SetClipboardData scheitern. Der Speicher wird vor dem Leeren
    vorbereitet, damit der alte Inhalt nur verloren geht, wenn der neue sicher gesetzt werden kann."""
    daten = (text + "\0").encode("utf-16-le")
    speicher = _kernel32.GlobalAlloc(0x0002, len(daten))  # GMEM_MOVEABLE
    if not speicher:
        return False
    ziel = _kernel32.GlobalLock(speicher)
    if not ziel:
        _kernel32.GlobalFree(speicher)
        return False
    ctypes.memmove(ziel, daten, len(daten))
    _kernel32.GlobalUnlock(speicher)
    fenster = _user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    if not fenster:
        _kernel32.GlobalFree(speicher)
        return False
    uebergeben = False
    try:
        for _ in range(10):
            if _user32.OpenClipboard(fenster):
                break
            time.sleep(0.05)
        else:
            return False
        try:
            if not _user32.EmptyClipboard():
                return False
            uebergeben = bool(_user32.SetClipboardData(13, speicher))  # CF_UNICODETEXT; ab jetzt gehört er Windows
            return uebergeben
        finally:
            _user32.CloseClipboard()
    finally:
        if not uebergeben:
            _kernel32.GlobalFree(speicher)
        _user32.DestroyWindow(fenster)


# ---------------------------------------------------------------- Ablauf
class Diktat:
    def __init__(self, voice, einstellung, sitzungen):
        self.voice = voice
        self.einstellung = einstellung  # () -> Schlüssel aus TASTEN
        self.sitzungen = sitzungen      # () -> offene Desktop-Sitzungen (für Anzeige und Hinweise)
        self.laeuft = False
        self.beendet = Event()          # gesetzt beim Beenden von Solaris: keine neuen Eingaben mehr
        self.ton = None

    def tasten(self):
        wahl = self.einstellung() or STANDARD
        return TASTEN.get(wahl, TASTEN[STANDARD])[1]

    async def melden(self, phase, text="", fehler=False):
        for sitzung in list(self.sitzungen()):
            with suppress(Exception):
                await sitzung.send("diktat", phase=phase, text=text, error=fehler)

    async def run(self):
        if os.name != "nt":
            return
        try:
            while True:
                try:
                    codes = self.tasten()
                    if not codes:
                        await asyncio.sleep(1)
                        continue
                    await asyncio.sleep(0.03)
                    if not alle_gedrueckt(codes):
                        continue
                    beginn = time.monotonic()
                    kuerzel = False
                    while alle_gedrueckt(codes) and time.monotonic() - beginn < MINDEST_HALTEN:
                        if andere_taste(codes):
                            kuerzel = True
                            break
                        await asyncio.sleep(0.02)
                    if not kuerzel and alle_gedrueckt(codes):
                        await self.diktieren(codes)
                    # Erst nach dem Loslassen wieder lauschen – oder sobald eine andere Taste eingestellt wurde.
                    while any(gedrueckt(code) for code in codes) and self.tasten() == codes:
                        await asyncio.sleep(0.03)
                except asyncio.CancelledError:
                    raise
                except Exception as fehler:
                    LOG.error("Diktat: Ablauf fehlgeschlagen (%s)", type(fehler).__name__)
                    await asyncio.sleep(1)
        finally:
            self.beendet.set()
            if self.ton is not None:
                self.ton.cancel()

    async def diktieren(self, codes):
        """Ein Diktat – egal was passiert: danach sind die Merker zurückgesetzt und die Anzeige hat ein Ende."""
        fertig = False
        try:
            await self._diktieren(codes)
            fertig = True
        except asyncio.CancelledError:
            raise
        except Exception as fehler:
            LOG.error("Diktat fehlgeschlagen (%s)", type(fehler).__name__)
            await self.melden("fehler", "Das Diktat ist fehlgeschlagen.", True)
            fertig = True
        finally:
            self.voice.diktat = False
            self.laeuft = False
            if not fertig:
                with suppress(Exception):
                    await asyncio.shield(self.melden("leer", "Diktat abgebrochen."))

    async def _diktieren(self, codes):
        ziel = vordergrund()
        self.laeuft = True
        self.voice.diktat = True  # Wake-Word währenddessen nicht auswerten („… Jarvis …“ im Diktat)
        bilder, abgebrochen = [], False
        mic = audio.Microphone(self.voice.router)
        try:
            try:
                await asyncio.to_thread(mic.open)
            except (AudioUnavailable, OSError, RuntimeError):
                await self.melden("fehler", "Das Mikrofon ist gerade nicht verfügbar.", True)
                return
            await self.melden("aufnahme")
            self.ton = asyncio.create_task(self._ton())
            beginn = time.monotonic()
            while alle_gedrueckt(codes) and time.monotonic() - beginn < MAX_SEKUNDEN:
                if andere_taste(codes):
                    abgebrochen = True
                    break
                try:
                    bild = await mic.frame()
                except (RouteChanged, AudioUnavailable):
                    await self.melden("fehler", "Das Mikrofon wurde gewechselt – bitte noch einmal diktieren.", True)
                    return
                if bild:
                    bilder.append(bild)
        finally:
            with suppress(Exception):
                mic.pause()
            # Schließen läuft auch bei einem Abbruch zu Ende, damit sich Öffnen und Schließen nicht überschneiden.
            with suppress(Exception):
                await asyncio.shield(asyncio.to_thread(mic.close))
            self.voice.diktat = False
        if abgebrochen:
            await self.melden("leer", "Diktat abgebrochen (andere Taste gedrückt).")
            return
        pcm = b"".join(bilder)
        del bilder
        if len(pcm) < audio.SAMPLE_RATE * 2 * MIN_AUDIO:
            await self.melden("leer")
            return
        await self.melden("erkennen")
        try:
            await asyncio.to_thread(self.voice.models.check_whisper_files)
            text, sprache = await asyncio.to_thread(self.voice.models.transcribe, pcm)
        except Exception as fehler:
            LOG.warning("Diktat: Erkennung fehlgeschlagen (%s)", type(fehler).__name__)
            await self.melden("fehler", "Die Spracherkennung ist fehlgeschlagen.", True)
            return
        finally:
            del pcm
        text = nachbearbeiten(text) if sprache != "noise" else ""
        if not text.strip():
            await self.melden("leer", "Nichts verstanden.")
            return
        await self._schreiben(text, ziel)

    async def _ton(self):
        with suppress(Exception):
            await asyncio.to_thread(audio.play, [audio.cue()], Event(), lambda _: None, router=self.voice.router)

    async def _ablage(self, text, hinweis):
        kopiert = await asyncio.to_thread(zwischenablage, text.strip())
        await self.melden("fertig", hinweis + (" Der Text liegt in der Zwischenablage (Strg+V)." if kopiert
                                               else " Er konnte auch nicht in die Zwischenablage gelegt werden."), True)

    async def _schreiben(self, text, ziel):
        if self.beendet.is_set():
            return
        # Strg, Alt, Umschalt und Win müssen los sein, sonst würde aus „a“ z. B. Strg+A.
        frist = time.monotonic() + 1.5
        while umschalter_gedrueckt() and time.monotonic() < frist:
            await asyncio.sleep(0.03)
        if umschalter_gedrueckt():
            await self._ablage(text, "Nicht geschrieben, weil noch Strg, Alt, Umschalt oder Win gehalten wird.")
            return
        if vordergrund() != ziel:
            await self._ablage(text, "Fenster gewechselt – nicht geschrieben.")
            return
        geschrieben, grund = await asyncio.to_thread(tippen, text, ziel, self.beendet.is_set)
        if grund == "beendet":
            return
        if grund is not None:
            teil = " (nur teilweise geschrieben)" if geschrieben else ""
            ursache = {"fenster": "Das Fenster hat beim Schreiben gewechselt",
                       "taste": "Beim Schreiben wurde Strg, Alt, Umschalt oder Win gedrückt",
                       "gesperrt": "Das Programm nimmt keine Eingaben an (evtl. als Administrator gestartet)"}[grund]
            await self._ablage(text, ursache + teil + ".")
            return
        with suppress(Exception):
            from jarvis import risiko

            await asyncio.to_thread(risiko.protokollieren, "maus_tastatur", f"Diktat geschrieben ({len(text.strip())} Zeichen)",
                                    "ausgefuehrt", "Diktat")
        await self.melden("fertig", text.strip())
