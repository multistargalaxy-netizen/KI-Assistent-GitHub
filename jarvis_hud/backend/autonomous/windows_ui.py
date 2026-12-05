import hashlib
import os
import re
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path

import psutil
from vision import screen

MAX_ELEMENTS = 75
BLOCKED_PROCESSES = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "regedit.exe",
                     "consent.exe", "credentialuibroker.exe", "logonui.exe"}
KEYS = {"Tab": "{TAB}", "Shift+Tab": "+{TAB}", "Enter": "{ENTER}", "Escape": "{ESC}",
        "Ctrl+A": "^a", "Ctrl+S": "^s", "Backspace": "{BACKSPACE}", "Delete": "{DELETE}",
        "Up": "{UP}", "Down": "{DOWN}", "Left": "{LEFT}", "Right": "{RIGHT}"}


def _process(target):
    entry = psutil.Process(target.pid)
    if target.pid == os.getpid() or entry.name().casefold() in BLOCKED_PROCESSES:
        raise ValueError("Für dieses Windows-Fenster ist autonome Eingabe nicht verfügbar.")
    return entry


def candidates(app):
    name = Path(app).stem.casefold() if Path(app).suffix.lower() in {".exe", ".lnk"} else app.casefold()
    absolute_exe = Path(app).is_absolute() and Path(app).suffix.casefold() == ".exe"
    found = []
    for item in screen.available_windows():
        try:
            target = screen.window(item["hwnd"])
            process = _process(target)
            if absolute_exe:
                match = Path(process.exe()).resolve() == Path(app).resolve()
            else:
                titles = re.split(r"\s+[-–—·|]\s+", target.title.casefold())
                match = name in titles or name == Path(process.name()).stem.casefold()
            if match:
                found.append(target)
        except (ValueError, RuntimeError, OSError, psutil.Error):
            continue
    return found


def current(target):
    import win32gui

    target.check()
    def owned(hwnd):
        seen = set()
        owner = hwnd
        while owner and owner not in seen:
            seen.add(owner)
            owner = win32gui.GetWindow(owner, 4)  # GW_OWNER
            if owner == target.hwnd:
                try:
                    modal = screen.window(hwnd)
                except (ValueError, OSError):
                    return None
                return modal if (modal.pid, modal.started) == (target.pid, target.started) else None
        return None

    active = win32gui.GetForegroundWindow()
    if active and active != target.hwnd and (modal := owned(active)):
        return modal
    if not win32gui.IsWindowEnabled(target.hwnd):
        modals = []

        def find_modal(hwnd, _):
            if candidate := owned(hwnd):
                modals.append(candidate)
            return True

        win32gui.EnumWindows(find_modal, None)
        if len(modals) == 1:
            return modals[0]
        if len(modals) > 1:
            raise ValueError("Mehrere modale Fenster gehören zum Zielprogramm.")
    return screen.window(target.hwnd)


@dataclass(frozen=True)
class Element:
    id: str
    kind: str
    label: str
    automation_id: str
    visible: bool
    enabled: bool
    password: bool
    state: str | None = None

    def data(self):
        return asdict(self)


def elements(target):
    from comtypes import COMError
    from pywinauto import Desktop
    from pywinauto.uia_defines import NoPatternInterfaceError

    target.check()
    _process(target)
    wrapper = Desktop(backend="uia").window(handle=target.hwnd).wrapper_object()
    pending = deque([(wrapper, 0)])
    result = {}
    visited = 0
    while pending and visited < 180 and len(result) < MAX_ELEMENTS:
        node, depth = pending.popleft()
        visited += 1
        try:
            info = node.element_info
            if info.process_id != target.pid:
                continue
            native = info.element
            runtime = info.runtime_id
            kind = info.control_type or "Control"
            password = bool(native.CurrentIsPassword)
            name, automation_id = ("Geschütztes Eingabefeld", "") if password else ((info.name or "")[:180], (info.automation_id or "")[:120])
            if runtime and depth and (name or kind in {"Edit", "Button", "MenuItem", "CheckBox", "ComboBox"}):
                identity = (target.hwnd, target.pid, target.started, tuple(runtime), kind, name, automation_id)
                item_id = hashlib.sha256(repr(identity).encode()).hexdigest()[:16]
                state = None
                if not password:
                    try:
                        if kind == "Edit":
                            state = str(node.iface_value.CurrentValue)[:280]
                        elif kind == "CheckBox":
                            state = {0: "aus", 1: "an", 2: "gemischt"}.get(node.iface_toggle.CurrentToggleState)
                    except (NoPatternInterfaceError, COMError, OSError):
                        pass
                item = Element(item_id, kind, name, automation_id, not native.CurrentIsOffscreen,
                               bool(native.CurrentIsEnabled), password, state)
                result[item.id] = (item, node)
            if depth < 8:
                pending.extend((child, depth + 1) for child in node.children()[:140])
        except (COMError, RuntimeError, AttributeError, OSError):
            continue
    return result


def read_elements(target):
    return [entry.data() for entry, _ in elements(target).values()]


def guard(target, stopped):
    if stopped.is_set():
        raise ValueError("Aktion vor der Ausführung angehalten.")
    target.check()
    _process(target)


def element_action(target, approved, text, stopped, on_click=None):
    guard(target, stopped)
    found = elements(target).get(approved.id)
    if found is None or found[0] != approved or not approved.visible or not approved.enabled or approved.password:
        raise ValueError("Das freigegebene UIA-Element ist nicht mehr verfügbar oder hat sich geändert.")
    _, node = found
    point = None
    if on_click and text is None:
        with screen.physical_coordinates():
            rect = node.rectangle()
            point = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    if text is not None:
        if approved.kind != "Edit" or not text.isprintable():
            raise ValueError("Text kann nur in ein sichtbares, ungeschütztes Eingabefeld geschrieben werden.")
        value = node.iface_value
        if value.CurrentIsReadOnly:
            raise ValueError("Das Eingabefeld ist schreibgeschützt.")
        guard(target, stopped)
        value.SetValue(text)
        return "Text per UI Automation gesetzt."
    if approved.kind == "CheckBox":
        toggle = node.iface_toggle
        guard(target, stopped)
        toggle.Toggle()
        if point is not None:
            on_click(point)
        return "Kontrollkästchen umgeschaltet."
    invoke = node.iface_invoke
    guard(target, stopped)
    invoke.Invoke()
    if point is not None:
        on_click(point)
    return "UI Automation Invoke ausgeführt."


def key_action(target, key, stopped):
    import win32gui
    from pywinauto import Desktop
    from pywinauto.keyboard import send_keys
    from pywinauto.uia_defines import IUIA

    guard(target, stopped)
    Desktop(backend="win32").window(handle=target.hwnd).wrapper_object().set_focus()
    guard(target, stopped)
    focus = IUIA().iuia.GetFocusedElement()
    if (win32gui.GetForegroundWindow() != target.hwnd or focus.CurrentProcessId != target.pid
            or focus.CurrentIsPassword):
        raise ValueError("Der Tastaturfokus liegt außerhalb des freigegebenen Fensters oder in einem Passwortfeld.")
    guard(target, stopped)
    send_keys(KEYS[key], pause=0.02)
    return "Tastendruck ausgeführt."


def scroll_action(target, direction, lines, stopped):
    import pyautogui
    import win32gui
    from pywinauto import Desktop

    with screen.physical_coordinates():
        guard(target, stopped)
        Desktop(backend="win32").window(handle=target.hwnd).wrapper_object().set_focus()
        left, top, right, bottom = screen.client_rect(target.hwnd)
        point = ((left + right) // 2, (top + bottom) // 2)
        hit = win32gui.WindowFromPoint(point)
        if win32gui.GetForegroundWindow() != target.hwnd or not hit or win32gui.GetAncestor(hit, 2) != target.hwnd:
            raise ValueError("Das freigegebene Fenster ist verdeckt.")
        guard(target, stopped)
        pyautogui.scroll(lines if direction == "up" else -lines, *point, _pause=False)
        return "Im kontrollierten Fenster gescrollt."
