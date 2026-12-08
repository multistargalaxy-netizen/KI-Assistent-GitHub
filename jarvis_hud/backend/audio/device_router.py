import asyncio
import ctypes
import logging
import re
import time
from contextlib import contextmanager, suppress
from _ctypes import COMError
from dataclasses import dataclass
from threading import RLock
from pathlib import Path

LOG = logging.getLogger("uvicorn.error")
ECHO = re.compile(r"\b(?:echo|alexa)\b", re.I)
BLUETOOTH = re.compile(r"\b(?:bluetooth|hands[ -]?free|freisprech\w*)\b", re.I)
BT_TRANSPORT = re.compile(r"BTH(?:ENUM|HFENUM|LEDEVICE|A2DP|HFAUD)\\|bth(?:a2dp|hfenum|leenum)\.inf", re.I)
CONTAINER_ID = "{8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C} 2"
MODES = {"auto", "pc", "bluetooth", "tv"}
MIKROFON_DATEI = Path(__file__).resolve().parents[2] / ".runtime/voice/mikrofon.txt"
LG_TV = re.compile(r"\bLG\s+(?:TV|OLED|QNED|NANO\w*)\b", re.I)
SWITCH_AUDIO = re.compile(
    r"^(?:jarvis[ ,]+)?(?:wechsel(?:e|n)?|schalte?)(?:\s+(?:bitte|den ton|das audio))?"
    r"(?:\s+(?:auf(?: (?:den|das))?\s+)?(fernseher|lg(?: tv)?|tv|pc(?:[ -]audio)?|automatik|auto))?"
    r"(?:\s+um)?[.!?\s]*$", re.I,
)


def mikrofon_gesperrt():
    """True, wenn die Windows-Datenschutzeinstellung Desktop-Apps das Mikrofon verweigert."""
    try:
        import winreg
    except ImportError:
        return False
    pfad = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for wurzel, unter in ((winreg.HKEY_LOCAL_MACHINE, pfad), (winreg.HKEY_CURRENT_USER, pfad),
                          (winreg.HKEY_CURRENT_USER, pfad + "\\NonPackaged")):
        try:
            with winreg.OpenKey(wurzel, unter) as schluessel:
                if str(winreg.QueryValueEx(schluessel, "Value")[0]).lower() == "deny":
                    return True
        except OSError:
            continue
    return False


class RouteChanged(RuntimeError):
    pass


class AudioUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Endpoint:
    id: str
    name: str
    bluetooth: bool = False
    echo: bool = False
    muted: bool = False
    group: str = ""

    @property
    def tv(self):
        return not self.bluetooth and bool(LG_TV.search(self.name))

    def display(self):
        return {"name": self.name, "bluetooth": self.bluetooth, "echo": self.echo, "tv": self.tv}


def scan_windows():
    import comtypes
    from pycaw.constants import DEVICE_STATE, ERole
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        enumerator = AudioUtilities.GetDeviceEnumerator()
        routes = []
        for flow in (1, 0):
            default = None
            with suppress(COMError):
                default = enumerator.GetDefaultAudioEndpoint(flow, ERole.eConsole.value).GetId()
            devices = []
            for device in AudioUtilities.GetAllDevices(flow, DEVICE_STATE.ACTIVE.value):
                name = str(device.FriendlyName or "Windows-Audiogerät")
                echo = bool(ECHO.search(name))
                wireless = echo or bool(BLUETOOTH.search(name)) or any(
                    isinstance(value, str) and BT_TRANSPORT.search(value) for value in device.properties.values()
                )
                muted = False
                if flow == 1:
                    with suppress(COMError):
                        muted = bool(device.EndpointVolume.GetMute())
                group = str(device.properties.get(CONTAINER_ID) or "")
                devices.append(Endpoint(device.id, name, wireless, echo, muted, group))
            routes.append((tuple(sorted(devices, key=lambda row: row.id)), default))
        return tuple(routes)
    finally:
        comtypes.CoUninitialize()


def television(inventory, unavailable):
    available = [row for row in inventory[1][0] if row.tv and row.id not in unavailable]
    return available[0] if len(available) == 1 else None


def select_routes(inventory, mode, last_pc, unavailable, display_tv=False):
    result = []
    pc_choices = []
    bluetooth_choices = []
    for direction, (devices, default) in enumerate(inventory):
        physical = [row for row in devices if not row.bluetooth and (direction == 0 or mode != "pc" or not row.tv)]
        preferred = next((row for row in physical if row.id == default), None)
        if preferred:
            last_pc[direction] = preferred.id
        if not preferred:
            preferred = next((row for row in physical if row.id == last_pc[direction]), None)
        if not preferred:
            preferred = next((row for row in physical if not row.muted), None)
        if preferred and (preferred.muted or preferred.id in unavailable):
            preferred = None
        wireless = sorted(
            (row for row in devices if row.bluetooth and not row.muted and row.id not in unavailable),
            key=lambda row: (not row.echo, row.id != default, row.name.casefold(), row.id),
        )
        pc_choices.append(preferred)
        bluetooth_choices.append(wireless)
        selected = preferred if mode == "pc" else (wireless[0] if wireless else preferred)
        result.append(selected)
    tv = television(inventory, unavailable) if mode == "tv" or (mode == "auto" and display_tv) else None
    if mode == "tv" or tv:
        return pc_choices[0] or result[0], tv or pc_choices[1] or result[1]
    # A2DP-only Echo keeps its speaker when another headset supplies the only usable microphone.
    mic, speaker = result
    if speaker and speaker.echo and mic and mic.bluetooth and not mic.echo and pc_choices[0]:
        result[0] = mic = pc_choices[0]
    if mode != "pc" and mic and speaker and mic.bluetooth and speaker.bluetooth and mic.group:
        same_device = mic.group == speaker.group or (not speaker.group and mic.echo and speaker.echo)
        if same_device:
            hands_free = next((row for row in bluetooth_choices[1] if row.group == mic.group
                               and re.search(r"hands[ -]?free|freisprech", row.name, re.I)), None)
            if hands_free:
                result[1] = hands_free
    return tuple(result)


class DeviceRouter:
    def __init__(self, scan=scan_windows):
        self.scan = scan
        self.display_tv = False
        self.mode = "auto"
        self.inventory = None
        self.last_pc = [None, None]
        self.unavailable = {}
        self.routes = (None, None)
        self.revision = 0
        self.lock = RLock()
        self.mikrofon = None
        self.gesperrt = False
        self.gesperrt_zeit = 0.0
        try:
            self.mikrofon = MIKROFON_DATEI.read_text(encoding="utf-8").strip() or None
        except OSError:
            pass

    def mikrofon_waehlen(self, kennung):
        """Ein bestimmtes Mikrofon fest wählen (None = automatisch wie Windows)."""
        if kennung is not None and not isinstance(kennung, str):
            return False
        with self.lock:
            self.mikrofon = kennung or None
            try:
                MIKROFON_DATEI.parent.mkdir(parents=True, exist_ok=True)
                MIKROFON_DATEI.write_text(self.mikrofon or "", encoding="utf-8")
            except OSError:
                pass
            self.revision += 1
            if self.inventory is not None:
                self.routes = (None, self.routes[1])
                self._update(self.inventory)
        return True

    def choose(self, mode):
        if not isinstance(mode, str) or mode not in MODES:
            return False, None
        with self.lock:
            if self.mode != mode:
                self.mode = mode
                self.revision += 1
                return True, self.update(self.inventory)
        return True, None

    def update(self, inventory, display_tv=None):
        with self.lock:
            if display_tv is not None and display_tv != self.display_tv:
                self.display_tv = display_tv
                self.revision += 1
            return self._update(inventory)

    def spoken_mode(self, text):
        match = SWITCH_AUDIO.fullmatch(text.strip())
        if not match:
            return None
        target = (match[1] or "").lower()
        if not target:
            output = self.routes[1]
            return "pc" if output and output.tv else "tv"
        if target.startswith("pc"):
            return "pc"
        return "auto" if target.startswith("auto") else "tv"

    def confirmation(self, mode):
        output = self.routes[1]
        if mode == "tv" and not (output and output.tv):
            return "Sir, der LG-Fernseher ist derzeit nicht als eindeutige Windows-Tonausgabe verfügbar."
        if output:
            name = "den LG-Fernseher" if output.tv else output.name
            return f"Die Sprachausgabe läuft über {name}, Sir."
        return "Sir, zurzeit ist kein Ausgabegerät verfügbar."

    def _update(self, inventory):
        if inventory is None:
            return
        previous_inventory = self.inventory
        self.inventory = inventory
        now = time.monotonic()
        self.unavailable = {key: deadline for key, deadline in self.unavailable.items() if deadline > now}
        previous = self.routes
        self.routes = select_routes(inventory, self.mode, self.last_pc, self.unavailable, self.display_tv)
        if self.mikrofon:
            gewaehlt = next((row for row in inventory[0][0] if row.id == self.mikrofon and not row.muted
                             and row.id not in self.unavailable), None)
            if gewaehlt:
                self.routes = (gewaehlt, self.routes[1])
        if previous != self.routes or previous_inventory != inventory:
            self.revision += 1
        if previous_inventory is not None and previous != self.routes:
            old_out = previous[1]
            out = self.routes[1]
            if out and old_out != out:
                return ("Sprachausgabe auf den LG-Fernseher umgeschaltet, Sir." if out.tv
                        else "Audio-Verbindung auf Echo umgeschaltet, Sir." if out.echo
                        else "Audio-Verbindung auf Bluetooth umgeschaltet, Sir." if out.bluetooth
                        else "Audio-Verbindung auf PC-Audio umgeschaltet, Sir.")
        return None

    def report_failure(self, endpoint):
        if endpoint is not None:
            with self.lock:
                self.unavailable[endpoint.id] = time.monotonic() + 6

    def state(self):
        with self.lock:
            mic, out = self.routes
            online = any(row.bluetooth for devices, _ in self.inventory or () for row in devices if not row.muted)
            return {"mode": self.mode, "ready": self.inventory is not None, "bluetooth": online,
                    "display_tv": self.display_tv, "tv_available": bool(self.inventory and television(self.inventory, self.unavailable)),
                    "input": mic.display() if mic else None, "output": out.display() if out else None,
                    "mikrofone": [{"id": row.id, "name": row.name, "stumm": row.muted, "bluetooth": row.bluetooth}
                                  for row in (self.inventory[0][0] if self.inventory else ())],
                    "mikrofon_wahl": self.mikrofon,
                    "mikrofon_gesperrt": self.windows_sperre()}

    def windows_sperre(self):
        # Registry nur alle paar Sekunden lesen
        jetzt = time.monotonic()
        if jetzt - self.gesperrt_zeit > 3:
            self.gesperrt_zeit = jetzt
            try:
                self.gesperrt = mikrofon_gesperrt()
            except Exception:
                self.gesperrt = False
        return self.gesperrt

    async def watch(self, announce, display=None):
        failed = False
        while True:
            try:
                inventory = await asyncio.to_thread(self.scan)
                display_tv = await asyncio.to_thread(display) if display else None
                message = self.update(inventory, display_tv)
                failed = False
                if message:
                    announce(message)
            except (OSError, RuntimeError, ImportError, COMError) as error:
                if not failed:
                    LOG.warning("Windows-Audiogeräte können nicht gelesen werden (%s).", type(error).__name__)
                failed = True
            await asyncio.sleep(.8)

    def topology(self):
        return frozenset(row.id for devices, _ in self.inventory or () for row in devices)

    def endpoint(self, kind):
        with self.lock:
            if self.inventory is None:
                return None
            found = self.routes[0 if kind == "input" else 1]
            if found is None:
                if kind == "input":
                    geraete = self.inventory[0][0]
                    if not geraete:
                        raise AudioUnavailable("Windows meldet kein Mikrofon. Ist eins angeschlossen oder im Gerätemanager deaktiviert?")
                    if all(row.muted for row in geraete):
                        raise AudioUnavailable("Das Mikrofon ist in Windows stummgeschaltet (Mikrofon-Taste am Laptop oder Sound-Einstellungen).")
                raise AudioUnavailable("Derzeit ist kein gewähltes Audiogerät verfügbar.")
            return found


# These functions coordinate all PortAudio streams inside the process.
_PORTAUDIO = RLock()
_STREAMS = 0
_TOPOLOGY = None


def endpoint_index(sd, kind, endpoint):
    if endpoint is None:
        return None
    from ctypes import POINTER, byref, c_int, c_void_p, cast
    from pycaw.api.mmdeviceapi import IMMDevice

    api = ctypes.CDLL(sd._libname)
    wasapi = next((row for row in sd.query_hostapis() if "WASAPI" in row["name"]), None)
    if wasapi is None:
        raise AudioUnavailable("Windows WASAPI ist nicht verfügbar.")
    get_device = api.PaWasapi_GetIMMDevice
    get_device.argtypes = [c_int, POINTER(c_void_p)]
    get_device.restype = c_int
    channels = f"max_{kind}_channels"
    for index in wasapi["devices"]:
        if not sd.query_devices(index)[channels]:
            continue
        raw = c_void_p()
        if get_device(index, byref(raw)) == 0 and raw.value:
            # PortAudio returns a borrowed pointer.
            device = cast(raw, POINTER(IMMDevice))
            device.AddRef()
            if device.GetId() == endpoint.id:
                return index
    if kind == "input":
        # Manche Treiber (z. B. unter ARM-Emulation) melden andere Kennungen: dann das Windows-Standardmikrofon nehmen.
        LOG.info("Mikrofon %s nicht zuordenbar – nehme das Windows-Standardmikrofon.", endpoint.name)
        return None
    raise AudioUnavailable("Der Windows-Audioendpunkt ist im PortAudio-Stream noch nicht verfügbar.")


@contextmanager
def stream_slot(kind, router):
    import comtypes
    import sounddevice as sd

    global _STREAMS, _TOPOLOGY
    counted = False
    try:
        with _PORTAUDIO:
            endpoint = router.endpoint(kind) if router else None
            if endpoint:
                topology = router.topology()
                if _TOPOLOGY != topology and not _STREAMS:
                    # PortAudio's ordinary device query is cached. Refresh only with all streams closed.
                    if sd._initialized:
                        sd._terminate()
                    sd._initialize()
                    _TOPOLOGY = topology
            comtypes.CoInitialize()
            try:
                index = endpoint_index(sd, kind, endpoint)
            finally:
                comtypes.CoUninitialize()
            _STREAMS += 1
            counted = True
        yield index, endpoint
    finally:
        if counted:
            with _PORTAUDIO:
                _STREAMS -= 1
