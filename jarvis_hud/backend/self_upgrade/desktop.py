import argparse
import ctypes
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import suppress
from ctypes import wintypes
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock, Thread
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from audio.display import display_for_window, last_display
from runtime_config import EDITION_ROOT, HUD_PORT, portable_environment, INSTALLATION, model_directory, ollama_cpu_only

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / ".runtime"
HUD_URL = f"http://127.0.0.1:{HUD_PORT}"
OLLAMA_URL = "http://127.0.0.1:11434"
TITLE_PREFIX = "Solaris II · "


def assistant_name():
    """Gewählter Name des Assistenten (siehe backend/identitaet.py), sonst „Talos“."""
    try:
        value = json.loads((ROOT / ".runtime/identitaet.json").read_text(encoding="utf-8")).get("name") or ""
        if value and value.casefold().replace(".", "").replace(" ", "") != "jarvis":
            return value
    except (OSError, ValueError, AttributeError):
        pass
    return "Talos"


TITLE = TITLE_PREFIX + assistant_name()
LOG = logging.getLogger("jarvis.desktop")
HTTP = build_opener(ProxyHandler({}))
ICON = ROOT / "desktop/JARVIS.ico"
PORTABLE_OLLAMA = EDITION_ROOT / "Ollama/program/ollama.exe"

def bundled_ollama_port():
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 11434))
        except OSError:
            listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def read_json(address):
    try:
        with HTTP.open(address, timeout=1) as response:
            return json.loads(response.read(65536))
    except (OSError, ValueError, URLError):
        return None


def message(text):
    ctypes.windll.user32.MessageBoxW(None, text, "Solaris II", 0x30)


class InstallationFehlt(RuntimeError):
    """Solaris kann nicht starten, weil ein Programmteil fehlt oder nicht antwortet – der Installer kann es reparieren."""


def ollama_path():
    configured = RUNTIME / "ollama-exe.txt"
    installed = configured.read_text(encoding="utf-8-sig").strip() if configured.is_file() else None
    portable = str(PORTABLE_OLLAMA)
    for value in (portable, os.environ.get("JARVIS_OLLAMA"), installed, shutil.which("ollama.exe"),
                  str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"),
                  str(Path(os.environ.get("ProgramFiles", "")) / "Ollama/ollama.exe")):
        if value and Path(value).is_file():
            return value
    return None


def jarvis_window(pid=None):
    import win32gui
    import win32process

    matches = []

    def collect(hwnd, _):
        if win32gui.GetWindowText(hwnd).startswith(TITLE_PREFIX) and win32gui.GetClassName(hwnd).startswith("WindowsForms"):
            if pid is None or win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
                matches.append(hwnd)
        return True

    win32gui.EnumWindows(collect, None)
    return matches[0] if matches else None


class Services:
    def __init__(self):
        self.backend = None
        self.ollama = None

    def start(self):
        from core.startup_diagnostics import native_prepare

        native_prepare()
        if not (ROOT / "frontend/dist/index.html").is_file():
            raise InstallationFehlt("Die Oberfläche fehlt.")
        existing = read_json(HUD_URL + "/health") or {}
        if existing.get("service") == "jarvis" and existing.get("installation") != INSTALLATION:
            raise RuntimeError("Eine andere JARVIS-Kopie läuft. Bitte schließen Sie diese, um diesen Ordner zu verwenden.")
        if existing.get("installation") == INSTALLATION:
            return
        portable = (ROOT / "Python/python.exe").is_file() or PORTABLE_OLLAMA.is_file()
        from llm import ki_modus
        cloud = ki_modus.nur_cloud()  # Cloud-Modus: kein lokales Denkmodell, Ollama wird nicht gebraucht
        if portable and not cloud and not PORTABLE_OLLAMA.is_file():
            raise InstallationFehlt("Das mitgelieferte Ollama (Denkmodell-Dienst) fehlt.")
        port = bundled_ollama_port() if portable else 11434
        if cloud:
            exe = None
            LOG.info("Cloud-Modus: lokales Denkmodell wird nicht gestartet.")
        elif portable or read_json(OLLAMA_URL + "/api/tags") is None:
            exe = str(PORTABLE_OLLAMA) if portable else ollama_path()
        else:
            exe = None
        if exe:
            env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{port}", "OLLAMA_NO_CLOUD": "1", "OLLAMA_NOHISTORY": "1"}
            model_dir = RUNTIME / "models-dir.txt"
            if portable:
                env["OLLAMA_MODELS"] = str(model_directory())
                env["OLLAMA_NUM_PARALLEL"] = "1"
                if ollama_cpu_only():
                    env.update(CUDA_VISIBLE_DEVICES="-1", HIP_VISIBLE_DEVICES="-1",
                               ROCR_VISIBLE_DEVICES="-1", GGML_VK_VISIBLE_DEVICES="-1")
            elif model_dir.is_file():
                env["OLLAMA_MODELS"] = model_dir.read_text(encoding="utf-8-sig").strip()
            try:
                with (RUNTIME / "ollama.log").open("ab") as log:
                    self.ollama = subprocess.Popen([exe, "serve"], env=env, stdout=log, stderr=subprocess.STDOUT,
                                                   creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
            except OSError:
                if portable:
                    raise InstallationFehlt("Das mitgelieferte Ollama (Denkmodell-Dienst) konnte nicht gestartet werden.") from None
                LOG.warning("Ollama konnte nicht gestartet werden. Das HUD meldet den lokalen Dienststatus.")
            if portable:
                deadline = time.monotonic() + 24
                while self.ollama.poll() is None and time.monotonic() < deadline:
                    if read_json(f"http://127.0.0.1:{port}/api/tags") is not None:
                        break
                    time.sleep(.2)
                else:
                    raise InstallationFehlt("Das mitgelieferte Ollama (Denkmodell-Dienst) meldete sich nicht bereit.")
            if self.ollama is not None:
                LOG.info("Ollama gestartet (PID %s, Port %s, portable=%s).", self.ollama.pid, port, portable)
        python = Path(sys.executable).with_name("python.exe")
        with (RUNTIME / "backend.log").open("ab") as log:
            self.backend = subprocess.Popen(
                [str(python), "-B", "-m", "self_upgrade.desktop_backend"], cwd=ROOT / "backend",
                env={**os.environ, "JARVIS_OLLAMA_PORT": str(port), "JARVIS_PREFLIGHT": "1",
                     "JARVIS_DESKTOP_PID": str(os.getpid()),
                     # Unbuffered output keeps .runtime/backend.log current for diagnosis.
                     "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"},
                stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        deadline = time.monotonic() + 60
        while self.backend.poll() is None and time.monotonic() < deadline:
            if (read_json(HUD_URL + "/health") or {}).get("installation") == INSTALLATION:
                return
            time.sleep(0.20)
        code = self.backend.poll()
        if code is not None:
            raise RuntimeError(f"Das Backend wurde mit Exitcode {code} beendet.")
        raise RuntimeError("Das Backend meldete sich innerhalb von 60 Sekunden nicht bereit.")

    def close(self):
        if self.backend is not None and self.backend.poll() is None:
            self.backend.stdin.close()
            try:
                self.backend.wait(timeout=12)
            except subprocess.TimeoutExpired:
                self.backend.kill()
                self.backend.wait(timeout=5)
        if self.ollama is not None and self.ollama.poll() is None:
            import psutil

            try:
                children = psutil.Process(self.ollama.pid).children(recursive=True)
            except psutil.NoSuchProcess:
                children = []
            self.ollama.terminate()
            self.ollama.wait(timeout=5)
            for child in children:
                try:
                    child.terminate()
                except psutil.NoSuchProcess:
                    pass


class Hotkeys:
    def __init__(self, window):
        self.window = window
        self.thread = Thread(target=self.listen, daemon=True, name="JarvisHotkeys")
        self.thread_id = None
        self.created = Event()

    def start(self):
        self.thread.start()

    def close(self):
        if self.created.wait(1) and self.thread_id:
            ctypes.windll.user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)
            self.thread.join(timeout=2)

    def toggle(self):
        import win32gui

        hwnd = jarvis_window(os.getpid())
        if hwnd and win32gui.IsWindowVisible(hwnd):
            self.window.hide()
        else:
            self.window.show()
            try:
                if hwnd:
                    win32gui.SetForegroundWindow(hwnd)
            except win32gui.error:
                pass

    def listen(self):
        user32 = ctypes.windll.user32
        self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        callbacks = {1: self.toggle, 2: self.window.toggle_fullscreen}
        registered = set()
        for identifier, key in ((1, "J"), (2, "F")):
            if user32.RegisterHotKey(None, identifier, 0x4003, ord(key)):
                registered.add(identifier)
        self.created.set()
        try:
            if 1 not in registered:
                self.window.show()
                message("Strg+Alt+J ist bereits vergeben. JARVIS bleibt sichtbar.")
            if 2 not in registered:
                LOG.warning("Strg+Alt+F konnte nicht registriert werden.")
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam in registered:
                    try:
                        callbacks[msg.wParam]()
                    except Exception:
                        LOG.exception("Desktop-Hotkey fehlgeschlagen")
        finally:
            for identifier in registered:
                user32.UnregisterHotKey(None, identifier)


def open_existing():
    import win32con
    import win32gui

    hwnd = jarvis_window()
    if hwnd:
        win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except win32gui.error:
            pass


AUTOZOOM_FILE = RUNTIME / "ui-autozoom.txt"
# Bezugsbreite in CSS-Pixeln: ein 2560er-Bildschirm bei 125 % – dort bleibt die Größe unverändert.
REFERENCE_WIDTH = 2048


def autozoom_enabled():
    try:
        return AUTOZOOM_FILE.read_text(encoding="utf-8").strip() != "0"
    except OSError:
        return True


def device_factor():
    try:
        system = ctypes.windll.user32.GetDpiForSystem() / 96
    except (AttributeError, OSError):
        system = 1.0
    return max(0.5, system) * ui_scale()


class WindowControls:
    def __init__(self):
        self._window = None
        self._zoom = 1.0
        self._zoom_monitor = None
        self._exit = False
        self._close_requested = 0.0
        self._restart = False
        self._check_installation = None
        self._onboard_stop = Event()
        self._onboard_lock = Lock()

    def _show(self):
        open_existing()
        self._window.show()

    def request_shutdown(self):
        self._show()
        self._window.evaluate_js("window.dispatchEvent(new Event('jarvis:shutdown'))")

    def closing(self):
        if self._exit:
            return True
        # A second close request within 8 s (e.g. Alt+F4 twice) always exits, even if the HUD
        # cannot show the shutdown dialog because its page or the backend does not respond.
        now = time.monotonic()
        if now - self._close_requested < 8:
            LOG.warning("Zweite Beenden-Anforderung ohne HUD-Dialog: App wird direkt beendet.")
            self._exit = True
            return True
        self._close_requested = now
        Thread(target=self.request_shutdown, daemon=True).start()
        return False

    def onboarding_sound(self, clip, mode="auto"):
        import wave

        from audio.device_router import DeviceRouter
        from voice import audio

        if clip == "stop":
            self._onboard_stop.set()
            with self._onboard_lock:
                return True
        if clip not in ("welcome", "preview-de", "preview-uk", "mic-ready"):
            return False
        path = ROOT / "frontend/dist/assets/onboarding" / (clip + ".wav")
        if not path.is_file():
            return False
        router = DeviceRouter()
        try:
            display = display_for_window(jarvis_window(os.getpid()))
            router.choose(mode)
            router.update(router.scan(), bool(display and display.lg))
            router.endpoint("output")
            with wave.open(str(path), "rb") as track:
                chunk = (track.readframes(track.getnframes()), track.getframerate())
        except Exception:
            LOG.exception("Willkommenston konnte nicht vorbereitet werden")
            return False
        self._onboard_stop.set()
        stop = self._onboard_stop = Event()

        def run():
            with self._onboard_lock:
                try:
                    audio.play([chunk], stop, lambda _: None, router=router)
                except (OSError, RuntimeError):
                    LOG.exception("Willkommenston konnte nicht ausgegeben werden")

        Thread(target=run, daemon=True, name="JarvisOnboardingAudio").start()
        return True

    def _monitor(self):
        import win32api
        import win32con

        hwnd = jarvis_window(os.getpid())
        if not hwnd:
            return None, None
        handle = win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST)
        return int(handle), win32api.GetMonitorInfo(handle)["Monitor"]

    def _set_zoom(self, factor):
        from System import Func, Type

        form = getattr(self._window, "native", None)
        view = getattr(getattr(form, "browser", None), "webview", None)
        if form is None or view is None:
            return False

        def apply():
            view.ZoomFactor = float(factor)

        form.Invoke(Func[Type](apply))
        self._zoom = factor
        return True

    def apply_auto_zoom(self, force=False):
        """HUD passend zoomen: maximiert nach Bildschirmbreite (z. B. 4K-Fernseher größer),
        im verkleinerten Fenster proportional mitschrumpfen – wie ein verkleinertes Bild des Vollbilds."""
        try:
            import win32api
            import win32gui

            hwnd = jarvis_window(os.getpid())
            if not hwnd or ctypes.windll.user32.IsIconic(hwnd):
                return self._zoom  # minimiert in die Taskleiste: nichts ändern
            handle = win32api.MonitorFromWindow(hwnd, 2)
            info = win32api.GetMonitorInfo(handle)
            rect, work = info["Monitor"], info["Work"]
            width = rect[2] - rect[0]
            base = min(2.5, max(1.0, width / device_factor() / REFERENCE_WIDTH)) if autozoom_enabled() else 1.0
            factor = base
            if autozoom_enabled() and not ctypes.windll.user32.IsZoomed(hwnd):
                left, top, right, bottom = win32gui.GetClientRect(hwnd)
                anteil = min((right - left) / max(1, work[2] - work[0]), (bottom - top) / max(1, work[3] - work[1]))
                factor = base * min(1.0, max(0.35, anteil))
            factor = round(factor, 2)
            self._zoom_monitor = int(handle)
            if abs(factor - self._zoom) > 0.01 or force:
                self._set_zoom(factor)
                LOG.info("Bildschirmbreite %s px: HUD-Zoom %.0f %%.", width, factor * 100)
        except Exception:
            LOG.exception("Automatische Größenanpassung fehlgeschlagen")
        return self._zoom

    def watch_monitor(self):
        title = TITLE
        while not self._exit:
            time.sleep(0.4)  # kurz, damit der Inhalt beim Größerziehen zügig mitskaliert
            self.apply_auto_zoom()
            # Neuer Name des Assistenten: Fenstertitel (Taskleiste) sofort mitziehen.
            wanted = TITLE_PREFIX + assistant_name()
            if wanted != title:
                try:
                    self.window.set_title(wanted)
                    title = wanted
                except Exception:
                    LOG.debug("Fenstertitel konnte nicht geändert werden", exc_info=True)

    def autozoom(self, enabled=None):
        """Automatische Größenanpassung abfragen oder ein-/ausschalten."""
        if enabled is not None:
            AUTOZOOM_FILE.write_text("1" if enabled else "0", encoding="utf-8")
            self.apply_auto_zoom(force=True)
        return {"enabled": autozoom_enabled(), "zoom": self._zoom}

    def displays(self):
        """Bildschirme für die HUD-Auswahl (Name, Nummer, aktueller Bildschirm)."""
        from monitors import describe

        try:
            return [{key: item[key] for key in ("id", "label", "name", "number", "primary", "current", "tv")}
                    for item in describe(jarvis_window(os.getpid()))]
        except Exception:
            LOG.exception("Bildschirme konnten nicht gelesen werden")
            return []

    def move_display(self, ident):
        """JARVIS-Fenster auf einen anderen Bildschirm verschieben und die Wahl für den nächsten Start merken."""
        from audio.display import Display, save_display
        from monitors import move

        try:
            hwnd = jarvis_window(os.getpid())
            if not hwnd:
                return {"ok": False, "error": "Das Solaris-Fenster wurde nicht gefunden."}
            target = move(hwnd, str(ident))
            try:
                save_display(RUNTIME / "desktop-display.txt", Display(target["device"], target["id"]))
            except OSError:
                pass
            time.sleep(0.4)
            self.apply_auto_zoom(force=True)
            return {"ok": True, "label": target["label"], "zoom": self._zoom}
        except Exception as error:
            LOG.exception("Bildschirmwechsel fehlgeschlagen")
            return {"ok": False, "error": str(error)[:300]}

    def open_settings(self):
        self._show()
        self._window.evaluate_js("window.dispatchEvent(new Event('jarvis:settings'))")

    def open_browser(self, url, title="Browser"):
        """Eingebauter Browser: ein weiteres Solaris-Fenster (WebView2) – kein externes Programm."""
        url = str(url or "").strip()
        if not url.startswith(("http://", "https://")):
            return {"ok": False, "error": "Nur http- und https-Adressen."}
        try:
            import webview

            webview.create_window(f"{assistant_name()} – {str(title)[:60]}", url, width=1280, height=880,
                                  min_size=(500, 400), background_color="#05070a", text_select=True)
            return {"ok": True}
        except Exception as error:
            LOG.exception("Browserfenster konnte nicht geöffnet werden")
            return {"ok": False, "error": str(error)[:300]}

    # Natives Ziehen/Größe ändern für das rahmenlose Fenster (wie bei normalen Windows-Fenstern,
    # inkl. Andocken an Bildschirmränder). Ersetzt das ungenaue Verschieben per JavaScript.
    _KANTEN = {"caption": 2, "left": 10, "right": 11, "top": 12, "topleft": 13, "topright": 14,
               "bottom": 15, "bottomleft": 16, "bottomright": 17}

    def start_drag(self, edge="caption"):
        import ctypes
        from ctypes import wintypes

        code = self._KANTEN.get(str(edge))
        form = getattr(self._window, "native", None)
        if code is None or form is None:
            return False
        user32 = ctypes.windll.user32
        taste = 0x02 if user32.GetSystemMetrics(23) else 0x01  # vertauschte Maustasten beachten
        if not user32.GetAsyncKeyState(taste) & 0x8000:
            return False  # Maustaste schon losgelassen: nichts starten (sonst hängt das Fenster an der Maus)

        def apply():
            hwnd = int(form.Handle.ToInt64())
            if code != 2 and user32.IsZoomed(hwnd):
                return  # maximiertes Fenster nicht an den Rändern ziehen
            punkt = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(punkt))
            user32.ReleaseCapture()
            user32.PostMessageW(hwnd, 0x00A1, code, (punkt.y & 0xFFFF) << 16 | (punkt.x & 0xFFFF))

        from System import Func, Type

        form.Invoke(Func[Type](apply))
        return True

    def check_installation(self, modus=None):
        if self._exit or self._window is None:
            return {"ok": False, "error": "Solaris II wird gerade beendet."}
        command = installation_check_command()
        if command is not None and modus in ("lokal", "cloud"):
            # Aus den Einstellungen: lokales Modell nachladen bzw. auf schlanken Cloud-Modus umstellen
            command = [*command, "-Lokal" if modus == "lokal" else "-Cloud"]
        if command is None:
            return {"ok": False, "error": "Die Einrichtung fehlt in diesem Ordner. Öffne Installieren.bat aus dem Solaris-Download."}
        self._check_installation = command
        try:
            self.window_action("exit")
        except Exception:
            self._exit = False
            self._check_installation = None
            LOG.exception("Solaris II konnte für die Installationsprüfung nicht geschlossen werden")
            return {"ok": False, "error": "Die Installationsprüfung konnte nicht geöffnet werden."}
        return {"ok": True}

    def window_action(self, action):
        if action == "settings":
            self.open_settings()
        elif action == "minimize":
            self._window.minimize()
        elif action == "hide":
            self._window.hide()
        elif action == "show":
            self._show()
        elif action == "maximize":
            import win32con
            import win32gui

            hwnd = jarvis_window(os.getpid())
            if hwnd and win32gui.GetWindowPlacement(hwnd)[1] == win32con.SW_SHOWMAXIMIZED:
                self._window.restore()
            else:
                self._window.maximize()
        elif action == "close":
            self.request_shutdown()
        elif action in {"exit", "restart"}:
            self._exit = True
            self._restart = action == "restart"
            self._window.destroy()


def installation_check_command():
    setup = EDITION_ROOT / "installer/start.ps1"
    powershell = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32/WindowsPowerShell/v1.0/powershell.exe"
    installer_files = (setup, setup.with_name("oberflaeche.ps1"), setup.with_name("installieren.ps1"))
    root = EDITION_ROOT.resolve()
    if not powershell.is_file() or not all(
        path.is_file() and path.resolve().is_relative_to(root) for path in installer_files
    ):
        return None
    return [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(setup), "-DirektPruefen"]


def tray_icon(controls):
    import pystray
    from PIL import Image

    with Image.open(ICON) as file:
        icon = file.convert("RGBA")
    name = assistant_name()
    return pystray.Icon("jarvis", icon, name, pystray.Menu(
        pystray.MenuItem(f"{name} öffnen", lambda: controls.window_action("show"), default=True),
        pystray.MenuItem("HUD ausblenden", lambda: controls.window_action("hide")),
        pystray.MenuItem("Einstellungen", controls.open_settings),
        pystray.MenuItem("Abschalten …", controls.request_shutdown),
    ))


def ui_scale():
    """User interface size (1.0 = 100 %). From JARVIS_UI_SCALE or the HUD setting, default 125 %."""
    raw = os.environ.get("JARVIS_UI_SCALE", "")
    try:
        if not raw and (RUNTIME / "ui-scale.txt").is_file():
            raw = (RUNTIME / "ui-scale.txt").read_text(encoding="utf-8").strip()
        value = float(raw or 1.25)
    except (OSError, ValueError):
        value = 1.25
    return min(2.0, max(0.8, value))


def apply_ui_scale():
    """Scale the whole HUD like browser zoom (layout adapts) via WebView2's device scale factor."""
    try:
        system = ctypes.windll.user32.GetDpiForSystem() / 96
    except (AttributeError, OSError):
        system = 1.0
    factor = round(max(0.5, system) * ui_scale(), 3)
    extra = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    extra = " ".join(part for part in extra.split() if not part.startswith("--force-device-scale-factor"))
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"{extra} --force-device-scale-factor={factor}".strip()
    LOG.info("HUD-Skalierung %.0f %% (Gerätefaktor %s).", ui_scale() * 100, factor)


def main():
    parser = argparse.ArgumentParser(prog="JARVIS")
    parser.add_argument("--fullscreen", action="store_true")
    parser.add_argument("--hidden", action="store_true")
    options = parser.parse_args()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JARVIS.Edition.Desktop")
    RUNTIME.mkdir(exist_ok=True)
    logging.basicConfig(filename=RUNTIME / "desktop.log", level=logging.INFO, encoding="utf-8")
    portable_environment()
    os.environ["JARVIS_VOICE_MODELS"] = str(EDITION_ROOT / "voice_models")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    LOG.info("Desktop-Start (PID %s, ausgeblendet=%s).", os.getpid(), options.hidden)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, rf"Local\JARVIS-Desktop-{INSTALLATION}")
    if not mutex:
        message("Der JARVIS-Desktop konnte nicht initialisiert werden.")
        return
    duplicate = ctypes.get_last_error() == 183
    services = Services()
    hotkeys = None
    tray = None
    controls = None
    failure = None
    try:
        if duplicate:
            LOG.info("Vorhandene Desktop-Sitzung wird verwendet.")
            open_existing()
            return
        import webview

        services.start()
        LOG.info("Lokales Backend bereit.")
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview.settings["ALLOW_FILE_URLS"] = False
        portable_webview = ROOT / "WebView2"
        if (portable_webview / "msedgewebview2.exe").is_file() and (
            portable_webview / "EBWebView/x64/EmbeddedBrowserWebView.dll"
        ).is_file():
            webview.settings["WEBVIEW2_RUNTIME_PATH"] = str(portable_webview)
        else:
            # Ohne portable Laufzeit (z. B. frisch von GitHub installiert): die WebView2-Version von Windows nutzen.
            LOG.warning("Portable WebView2-Laufzeit fehlt oder ist unvollständig - nutze die Windows-Version.")
        apply_ui_scale()
        controls = WindowControls()
        screen = None
        previous = last_display(RUNTIME / "desktop-display.txt")
        if previous is not None:
            from webview.platforms.winforms import WinForms

            screens = dict(zip((item.DeviceName for item in WinForms.Screen.AllScreens), webview.screens))
            screen = screens.get(previous.device)
        index = ROOT / "frontend/dist/index.html"
        revision = sha256(index.read_bytes()).hexdigest()[:16]
        window = webview.create_window(
            TITLE, f"{HUD_URL}/?desktop=1&build={revision}", width=1340, height=900, min_size=(600, 450),
            frameless=True, easy_drag=False, fullscreen=options.fullscreen, js_api=controls,
            hidden=options.hidden, screen=screen, background_color="#05070a",
        )
        controls._window = window
        window.events.closing += controls.closing
        hotkeys = Hotkeys(window)
        tray = tray_icon(controls)
        def ready():
            hotkeys.start()
            tray.run_detached()
            if not (options.hidden or options.fullscreen):
                window.maximize()
            Thread(target=controls.watch_monitor, daemon=True, name="JarvisMonitorZoom").start()
        webview.start(ready, gui="edgechromium", debug=False, private_mode=False,
                      storage_path=str(RUNTIME / "webview"), icon=str(ICON) if ICON.is_file() else None)
        LOG.info("WebView2 wurde geschlossen.")
    except Exception as error:
        LOG.exception("Solaris-II-Desktop fehlgeschlagen")
        failure = error
    finally:
        try:
            if tray:
                tray.stop()
            if hotkeys:
                hotkeys.close()
            if not duplicate:
                services.close()
        finally:
            kernel.CloseHandle(mutex)
    if isinstance(failure, InstallationFehlt):
        # Statt eines Windows-Hinweises das Solaris-Reparaturfenster öffnen (Installer im selben Ordner).
        command = installation_check_command()
        try:
            if command is None:
                raise OSError("Installer fehlt")
            subprocess.Popen([*command[:-1], "-Reparatur", str(failure)], cwd=EDITION_ROOT,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            LOG.exception("Reparaturfenster konnte nicht geöffnet werden")
            message(f"{failure}\nStarte Installieren.bat im Solaris-Ordner, um es zu reparieren.\n"
                    "Protokolle: .runtime/desktop.log und .runtime/ollama.log")
    elif failure is not None:
        message(f"{failure}\nProtokolle: .runtime/desktop.log und .runtime/backend.log")
    elif controls is not None and controls._check_installation:
        try:
            # Erst nach dem Ende von Backend und Ollama darf der Installer Programmdateien erneuern.
            subprocess.Popen(controls._check_installation, cwd=EDITION_ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError:
            LOG.exception("Installationsprüfung konnte nicht geöffnet werden")
            message("Die Installationsprüfung konnte nicht geöffnet werden. Starte Installieren.bat im Solaris-Ordner.")
    elif controls is not None and controls._restart:
        subprocess.Popen([sys.executable, "-B", str(ROOT / "desktop/JARVIS.pyw")],
                         cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
