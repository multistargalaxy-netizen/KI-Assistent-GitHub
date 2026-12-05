from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Display:
    device: str
    id: str

    @property
    def lg(self):
        return self.id.upper().startswith("MONITOR\\GSM")


def windows_display(monitor):
    import win32api

    device = win32api.GetMonitorInfo(monitor)["Device"]
    return Display(device, win32api.EnumDisplayDevices(device, 0, 0).DeviceID)


def attached_displays():
    import win32api

    return [windows_display(handle) for handle, _, _ in win32api.EnumDisplayMonitors()]


def display_for_window(hwnd):
    import pywintypes
    import win32api
    import win32con

    try:
        if hwnd:
            return windows_display(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))
    except pywintypes.error:
        pass
    return None


def last_display(path):
    try:
        display_id = path.read_text(encoding="utf-8").strip()
        if display_id:
            return next((display for display in attached_displays() if display.id == display_id), None)
    except OSError:
        pass
    return None


def save_display(path, display):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        file.write(display.id + "\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class DesktopDisplay:
    def __init__(self, path, pid, find_window):
        self.path = path
        self.pid = pid
        self.find_window = find_window
        self.last = last_display(path)

    def is_lg(self):
        actual = display_for_window(self.find_window(self.pid))
        if actual is not None and actual != self.last:
            self.last = actual
            try:
                save_display(self.path, actual)
            except OSError:
                pass
        return bool(self.last and self.last.lg)
