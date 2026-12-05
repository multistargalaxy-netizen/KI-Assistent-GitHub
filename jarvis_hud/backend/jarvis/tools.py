import base64
import ctypes
import io
import os
import re
import subprocess
import threading
from itertools import islice
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from advanced.deep_task import DeepTaskArgs
from advanced.home_assistant import HomeAssistantArgs
from autonomous.schemas import AutonomousTask, InspectApp
from assistant.schemas import Agenda, Briefing, Mail, Media, Timer
from self_upgrade.skills import CreateSkill
from vision.service import AnalyzeScreen, FindAndClick, WatchWindow
from web.schemas import BrowserAutopilot, WebResearch

from .telemetry import telemetry


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


PathText = Annotated[str, Field(min_length=1, max_length=1024)]
ShellOperation = Literal[
    "volume_get", "volume_set", "mute", "unmute", "list_windows", "focus_window",
    "minimize_window", "list_processes", "stop_process", "list_files", "restart",
]


class OpenApp(Args):
    target: PathText = Field(description="Lokaler EXE-/LNK-Pfad, EXE im PATH oder Name im Windows-Startmenü")


class PowerShell(Args):
    operation: ShellOperation
    value: Annotated[int, Field(ge=0, le=100)] | None = None
    hwnd: Annotated[int, Field(gt=0)] | None = None
    pid: Annotated[int, Field(gt=4)] | None = None
    path: PathText | None = None


class Desktop(Args):
    operation: Literal["screenshot", "inspect", "click", "type"]
    hwnd: Annotated[int, Field(gt=0)] | None = Field(default=None, description="Handle des Zielfensters für Klick und Texteingabe")
    x: Annotated[int, Field(ge=0)] | None = None
    y: Annotated[int, Field(ge=0)] | None = None
    text: Annotated[str, Field(min_length=1, max_length=1000)] | None = None


class Files(Args):
    operation: Literal["list", "read", "create", "mkdir", "search", "move", "delete"]
    path: PathText
    destination: PathText | None = None
    text: Annotated[str, Field(max_length=100_000)] | None = None
    query: Annotated[str, Field(min_length=1, max_length=128)] | None = None


POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
WINDOWS = threading.Lock()


def local_path(value: str | None) -> Path:
    if not value:
        raise ValueError("Ein absoluter lokaler Pfad ist erforderlich.")
    path = Path(value)
    if not re.fullmatch(r"[a-zA-Z]:", path.drive) or not path.is_absolute():
        raise ValueError("Ein absoluter Laufwerkspfad ist erforderlich, etwa C:\\Dateien.")
    if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6):
        raise ValueError("Das Laufwerk muss lokal sein.")
    resolved = path.resolve()
    if not re.fullmatch(r"[a-zA-Z]:", resolved.drive) or ctypes.windll.kernel32.GetDriveTypeW(resolved.anchor) not in (2, 3, 5, 6):
        raise ValueError("Der aufgelöste Pfad muss lokal sein.")
    return path


def ps(script: str, **parameters: str | int) -> str:
    # Scripts are constants. Inputs arrive as environment values, never as code.
    prefix = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
    encoded = base64.b64encode((prefix + script).encode("utf-16-le")).decode("ascii")
    env = {**os.environ, **{f"JARVIS_ARG_{key.upper()}": str(value) for key, value in parameters.items()}}
    result = subprocess.run(
        [str(POWERSHELL), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError("PowerShell meldet einen Fehler: " + result.stderr.strip()[:600])
    return result.stdout.strip()[:7500]


def open_app(args: OpenApp, before_start=None) -> str:
    target = args.target.strip()
    if Path(target).is_absolute():
        app = local_path(target)
        if app.suffix.lower() not in {".exe", ".lnk"} or not app.is_file():
            raise ValueError("Der Pfad muss auf eine vorhandene EXE oder LNK zeigen.")
        if before_start is not None:
            before_start()
        os.startfile(str(app))
        return f"Start angefordert: {app}"
    if re.fullmatch(r"[\w.-]+\.exe", target, re.IGNORECASE):
        executable = ps(
            "(Get-Command -Name $env:JARVIS_ARG_TARGET -CommandType Application).Source",
            target=target,
        ).splitlines()[0]
        return open_app(OpenApp(target=executable), before_start)
    app_id = ps(
        "$matches = @(Get-StartApps | Where-Object Name -eq $env:JARVIS_ARG_TARGET); "
        "if ($matches.Count -ne 1) { throw 'Startmenüname nicht eindeutig gefunden.' }; $matches[0].AppID",
        target=target,
    )
    if not app_id or "\n" in app_id:
        raise ValueError("App-ID konnte nicht ermittelt werden.")
    if before_start is not None:
        before_start()
    os.startfile("shell:AppsFolder\\" + app_id)
    return f"Start angefordert: {target}"


def window_list() -> list[dict]:
    from pywinauto import Desktop as WindowsDesktop

    return [
        {"hwnd": win.handle, "title": title[:180]}
        for win in islice(WindowsDesktop(backend="win32").windows(), 150)
        if (title := win.window_text())
    ][:40]


def powershell(args: PowerShell) -> object:
    op = args.operation
    if op in {"volume_get", "volume_set", "mute", "unmute"}:
        # Windows Core Audio supplies the endpoint controls.
        from pycaw.pycaw import AudioUtilities

        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        if op == "volume_set":
            if args.value is None:
                raise ValueError("Lautstärke von 0 bis 100 erforderlich.")
            endpoint.SetMasterVolumeLevelScalar(args.value / 100, None)
        if op in {"mute", "unmute"}:
            endpoint.SetMute(int(op == "mute"), None)
        return {"volume": round(endpoint.GetMasterVolumeLevelScalar() * 100), "muted": bool(endpoint.GetMute())}
    if op == "list_windows":
        return window_list()
    if op in {"focus_window", "minimize_window"}:
        from pywinauto import Desktop as WindowsDesktop

        if args.hwnd is None:
            raise ValueError("Fenster-Handle erforderlich. Zuerst Fenster auflisten.")
        window = WindowsDesktop(backend="win32").window(handle=args.hwnd).wrapper_object()
        (window.set_focus if op == "focus_window" else window.minimize)()
        return "Fensteraktion ausgeführt."
    if op == "list_processes":
        return ps("Get-Process | Sort-Object CPU -Descending | Select-Object -First 40 Id,ProcessName | ConvertTo-Json -Compress")
    if op == "stop_process":
        if args.pid is None or args.pid == os.getpid():
            raise ValueError("Gültige PID eines anderen Prozesses erforderlich.")
        ps("Stop-Process -Id ([int]$env:JARVIS_ARG_PID)", pid=args.pid)
        return f"Prozess {args.pid} beendet."
    if op == "list_files":
        return ps(
            "Get-ChildItem -LiteralPath $env:JARVIS_ARG_PATH | Select-Object -First 40 Name,Length,PSIsContainer | ConvertTo-Json -Compress",
            path=str(local_path(args.path)),
        ) or "Ordner leer."
    ps("Restart-Computer")
    return "Windows-Neustart angefordert."


def desktop(args: Desktop) -> tuple[object, str | None]:
    from ctypes.wintypes import HWND, POINT

    import pyautogui
    from pywinauto import Desktop as WindowsDesktop

    op = args.operation
    if op == "inspect":
        return {"foreground": ctypes.windll.user32.GetForegroundWindow(), "windows": window_list()}, None
    if op == "screenshot":
        capture = pyautogui.screenshot()
        width, height = capture.size
        capture.thumbnail((1440, 900))
        with io.BytesIO() as buffer:
            capture.convert("RGB").save(buffer, "JPEG", quality=78)
            preview = base64.b64encode(buffer.getvalue()).decode("ascii")
        return {"width": width, "height": height, "preview": "Im HUD sichtbar."}, preview
    if args.hwnd is None:
        raise ValueError("Zielfenster erforderlich. Zuerst Fenster auflisten.")
    if op == "click" and (args.x is None or args.y is None or not pyautogui.onScreen(args.x, args.y)):
        raise ValueError("Koordinaten müssen auf dem Hauptbildschirm liegen.")
    if op == "type" and (not args.text or not args.text.isprintable()):
        raise ValueError("Druckbarer Text ohne Steuerzeichen erforderlich.")

    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = HWND
    user32.WindowFromPoint.argtypes = [POINT]
    user32.WindowFromPoint.restype = HWND
    user32.GetAncestor.argtypes = [HWND, ctypes.c_uint]
    user32.GetAncestor.restype = HWND
    window = WindowsDesktop(backend="win32").window(handle=args.hwnd).wrapper_object()
    window.set_focus()
    if user32.GetForegroundWindow() != args.hwnd:
        raise RuntimeError("Zielfenster konnte nicht aktiviert werden.")
    if op == "click":
        hit = user32.WindowFromPoint(POINT(args.x, args.y))
        if not hit or user32.GetAncestor(hit, 2) != args.hwnd:
            raise RuntimeError("Der Klickpunkt liegt nicht im Zielfenster.")
        pyautogui.click(x=args.x, y=args.y)
        return "Mausklick ausgeführt.", None

    # ValuePattern accepts literal Unicode across keyboard layouts.
    from pywinauto.uia_defines import IUIA
    from pywinauto.controls.uiawrapper import UIAWrapper
    from pywinauto.uia_element_info import UIAElementInfo

    focused = UIAWrapper(UIAElementInfo(IUIA().iuia.GetFocusedElement()))
    if focused.element_info.process_id != window.process_id():
        raise RuntimeError("Der Eingabefokus liegt außerhalb des Zielprozesses.")
    focused.iface_value.SetValue(args.text)
    return "Text in das fokussierte Eingabefeld geschrieben.", None


def files(args: Files) -> object:
    path = local_path(args.path)
    op = args.operation
    if op == "list":
        return [{"name": p.name, "directory": p.is_dir()} for p in islice(path.iterdir(), 50)]
    if op == "read":
        with path.open("rb") as file:
            data = file.read(16001)
        return {"text": data[:16000].decode("utf-8-sig", errors="replace"), "truncated": len(data) > 16000}
    if op == "create":
        with path.open("x", encoding="utf-8") as file:
            file.write(args.text or "")
    if op == "mkdir":
        path.mkdir()
    if op == "search":
        if not args.query:
            raise ValueError("Suchbegriff erforderlich.")
        matches = []
        scanned = 0
        for directory, folders, names in os.walk(path, followlinks=False):
            folders[:] = [name for name in folders if not Path(directory, name).is_junction() and not Path(directory, name).is_symlink()]
            for name in folders + names:
                scanned += 1
                if args.query.casefold() in name.casefold():
                    matches.append(str(Path(directory, name)))
                if len(matches) >= 50 or scanned >= 20000:
                    return {"matches": matches, "truncated": True}
        return {"matches": matches, "truncated": False}
    if op == "move":
        # On Windows rename fails atomically if destination exists.
        destination = local_path(args.destination)
        path.rename(destination)
        return {"moved": str(path), "destination": str(destination)}
    if op == "delete":
        if path.is_symlink() or path.is_file():
            path.unlink()
        else:
            path.rmdir()
    return {"operation": op, "path": str(path)}


from forge import BuildProject
from self_upgrade.evolution import EvolveSystem
from studio.commands import AppControl

REGISTRY = {
    "app_control": (AppControl, "JARVIS-Oberfläche selbst bedienen: Menü öffnen (open_menu, target=Menüname wie Presets, Unterhaltungen, Notizbuch, Routinen, Einstellungen, Stimme und Audio), PyGPT-Modus wechseln (set_mode, target z. B. Recherche, Agent, Mit Dateien), Preset wählen (set_preset), neue Unterhaltung starten (new_conversation), neues Preset anlegen (create_preset, target=Name), Unterhaltungen durchsuchen (search_conversations)."),
    "open_windows_app": (OpenApp, "Ein Windows-Programm oder Spiel lokal starten."),
    "run_powershell": (PowerShell, "Windows-Systemsteuerung. stop_process braucht pid, Fensteraktionen hwnd, volume_set value, list_files path."),
    "desktop_control": (Desktop, "Desktop prüfen, Screenshot im HUD anzeigen, an x/y klicken oder den Wert des fokussierten Eingabefelds ersetzen. Klick und Text brauchen hwnd."),
    "file_manager": (Files, "Lokale Dateien und Ordner auflisten, lesen, erstellen, rekursiv nach Namen suchen, umbenennen oder löschen. Absolute Pfade."),
    "system_telemetry": (Args, "Aktuelle CPU-, GPU-, VRAM- und RAM-Werte abrufen."),
    "analyze_screen": (AnalyzeScreen, "Auf Anfrage den Bildschirm (screen), das aktive Fenster (active), ein HWND (window) oder den angehefteten Kontext (context) visuell analysieren."),
    "find_and_click": (FindAndClick, "Ein sichtbares Element per Beschreibung finden und nach HUD-Freigabe anklicken oder in ein Windows-Eingabefeld schreiben."),
    "watch_window": (WatchWindow, "Ein Fenster als Arbeitskontext anheften (start), lösen (stop), prüfen (status) oder genau einmal auf Anfrage analysieren (inspect)."),
    "web_research": (WebResearch, "Öffentliche Webrecherche über DuckDuckGo, bei Bedarf Google, mit Webseiten-Extraktion. Für aktuelle Preise, Wetter, Nachrichten, Sport und technische Quellen."),
    "browser_autopilot": (BrowserAutopilot, "Eigenen Edge-Browser steuern. open öffnet eine öffentliche URL, inspect liest die Seite und liefert Ziel-IDs. fill, activate, submit und download verwenden eine aktuelle Ziel-ID und brauchen Freigabe. scroll bewegt um pixels. play_youtube spielt eine Video-URL ab."),
    "morning_briefing": (Briefing, "Briefing mit aktueller Uhrzeit, Wetter, Terminen, Systemstatus und wichtigsten Aufgaben abrufen."),
    "local_agenda": (Agenda, "Lokale Termine und Aufgaben auflisten, anlegen, erledigen oder absagen. Fälligkeit als ISO-8601 mit Datum und Uhrzeit."),
    "local_timer": (Timer, "Lokale Timer und Erinnerungen starten (start/remind mit Dauer in Sekunden), anzeigen oder abbrechen."),
    "mail_assistant": (Mail, "Mail-Konten (accounts), IMAP-Posteingang (inbox), Mail anhand UID lesen (read, speak=true zum Vorlesen), lokale Entwürfe schreiben und auflisten (draft/drafts), Entwurf anhand ID nach HUD-Freigabe versenden (send)."),
    "media_control": (Media, "Lokale Windows-Mediensitzungen steuern: play, pause, next, previous, status oder Systemlautstärke. Für Browser/YouTube ggf. target=active verwenden."),
    "create_new_skill": (CreateSkill, "Fehlendes nebenwirkungsfreies lokales Rechen-/Textwerkzeug als Python-Skill vorschlagen. Syntaxprüfung und einmalige HUD-Freigabe vor Live-Aktivierung."),
    "deep_task": (DeepTaskArgs, "Auf Wunsch ein komplexes lokales Projekt durch Architekt, Executor und Reviewer bearbeiten. Übergib den konkreten Nutzerauftrag einschließlich seiner Einschränkungen."),
    "home_assistant": (HomeAssistantArgs, "Home Assistant: Entity-IDs und Namen mit discover suchen, mit state Status und Sensorwert lesen, Geräte mit turn_on oder turn_off schalten und Szenen mit activate_scene aktivieren. Verwende für Änderungen eine eindeutige Entity-ID."),
    "inspect_app": (InspectApp, "Ein offenes Windows-Programm über UI Automation und die lokale Bildanalyse untersuchen. Ohne app oder hwnd das aktive Arbeitsfenster prüfen."),
    "autonomous_task": (AutonomousTask, "Nur auf ausdrücklichen Autonomie-Auftrag eine Aufgabe in genau einem lokalen Windows-Programm ausführen. App-Name oder Pfad und konkretes Ziel übergeben. Wenn angegeben, das vom Nutzer gewählte HWND verwenden."),
    "build_custom_project": (BuildProject, "Erstelle auf ausdrücklichen Auftrag ein lokales Website- oder Python-Projekt in JARVIS FORGE. Übergib Anforderungen und Projektart."),
    "self_evolve_system": (EvolveSystem, "Nur bei ausdrücklichem Auftrag, JARVIS selbst zu ändern. Erstelle einen geprüften Patch mit lokaler Git-Sicherung und HUD-Freigabe."),
}
SCHEMAS = [
    {"type": "function", "function": {"name": name, "description": description, "parameters": model.model_json_schema()}}
    for name, (model, description) in REGISTRY.items()
]


def needs_approval(args: Args) -> bool:
    if isinstance(args, OpenApp):
        return True
    if isinstance(args, Desktop):
        return args.operation in {"click", "type"}
    if isinstance(args, Files):
        return args.operation in {"delete", "move", "create", "mkdir"}
    return isinstance(args, PowerShell) and args.operation in {"stop_process", "restart", "focus_window", "minimize_window"}


def execute_windows(action, *args):
    import pythoncom

    with WINDOWS:
        pythoncom.CoInitialize()
        try:
            return action(*args)
        finally:
            pythoncom.CoUninitialize()


def execute(args: Args) -> tuple[object, str | None]:
    if type(args) is Args:
        return telemetry(), None
    if isinstance(args, OpenApp):
        return execute_windows(open_app, args), None
    if isinstance(args, PowerShell):
        return execute_windows(powershell, args), None
    if isinstance(args, Desktop):
        return execute_windows(desktop, args)
    return execute_windows(files, args), None
