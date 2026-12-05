import base64
import ctypes
import io
import math
from contextlib import contextmanager
from dataclasses import dataclass

import psutil
from PIL import Image, ImageChops, ImageGrab, ImageStat

Rect = tuple[int, int, int, int]
HUD_TITLE = "JARVIS · Lokales Kontrollsystem"


@contextmanager
def physical_coordinates():
    # Keep screen pixels and Win32 coordinates consistent on mixed-DPI displays.
    setter = ctypes.windll.user32.SetThreadDpiAwarenessContext
    setter.argtypes = [ctypes.c_void_p]
    setter.restype = ctypes.c_void_p
    previous = setter(ctypes.c_void_p(-4))
    try:
        if not previous:
            raise OSError("Windows konnte physische Bildschirmkoordinaten nicht aktivieren.")
        yield
    finally:
        if previous:
            setter(previous)


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    started: float
    title: str

    def check(self, *, allow_hud=False) -> None:
        current = window(self.hwnd, allow_hud=allow_hud)
        if (self.pid, self.started) != (current.pid, current.started):
            raise ValueError("Das Zielfenster hat sich geändert. Bitte erneut scannen.")


def window(hwnd: int | None = None, *, allow_hud: bool = False) -> Window:
    import win32gui
    import win32process

    hwnd = hwnd if hwnd is not None else win32gui.GetForegroundWindow()
    if not hwnd or not win32gui.IsWindow(hwnd) or win32gui.GetAncestor(hwnd, 2) != hwnd:
        raise ValueError("Das Windows-Fenster ist nicht mehr verfügbar.")
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        raise ValueError("Das Zielfenster ist minimiert oder ausgeblendet.")
    title = win32gui.GetWindowText(hwnd)[:200]
    if not allow_hud and HUD_TITLE in title:
        raise ValueError("Das HUD ist im Vordergrund. Wähle im Optical Sensor ein Arbeitsfenster.")
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    try:
        started = psutil.Process(pid).create_time()
    except psutil.Error as error:
        raise ValueError("Der Fensterprozess konnte nicht identifiziert werden.") from error
    return Window(hwnd, pid, started, title or f"Fenster {hwnd}")


def available_windows() -> list[dict]:
    import win32gui

    items = []

    def collect(hwnd, _):
        if len(items) >= 60 or not win32gui.GetWindowText(hwnd):
            return True
        try:
            item = window(hwnd)
        except (win32gui.error, OSError, ValueError):
            return True
        items.append({"hwnd": item.hwnd, "title": item.title})
        return True

    win32gui.EnumWindows(collect, None)
    return items


def client_rect(hwnd: int) -> Rect:
    import win32gui

    left, top, right, bottom = win32gui.GetClientRect(hwnd)
    origin = win32gui.ClientToScreen(hwnd, (left, top))
    end = win32gui.ClientToScreen(hwnd, (right, bottom))
    return (*origin, *end)


def capture(target: Window | None) -> Image.Image:
    with physical_coordinates():
        if target is None:
            image = ImageGrab.grab(all_screens=True, include_layered_windows=True)
        else:
            target.check(allow_hud=HUD_TITLE in target.title)
            image = ImageGrab.grab(window=target.hwnd)
    image = image.convert("RGB")
    if image.width < 28 or image.height < 28 or all(low == high for low, high in image.getextrema()):
        raise ValueError("Der gewählte Bereich liefert kein verwertbares Bild. Fenster sichtbar öffnen und erneut versuchen.")
    return image


def encode(image: Image.Image) -> str:
    with io.BytesIO() as data:
        image.save(data, format="JPEG", quality=88, subsampling=0)
        return base64.b64encode(data.getvalue()).decode("ascii")


def fit_for_model(image: Image.Image) -> Image.Image:
    # Qwen2.5-VL grounds in resized image pixels. Align both sides to its 28 px grid.
    ratio = min(1.0, 1120 / max(image.size))
    size = tuple(max(28, round(side * ratio / 28) * 28) for side in image.size)
    return image.resize(size, Image.Resampling.LANCZOS)


def map_box(box: Rect, source: tuple[int, int], destination: tuple[int, int]) -> Rect:
    x1, y1, x2, y2 = box
    sx, sy = (b / a for a, b in zip(source, destination, strict=True))
    return math.floor(x1 * sx), math.floor(y1 * sy), math.ceil(x2 * sx), math.ceil(y2 * sy)


@dataclass(frozen=True)
class InputPlan:
    window: Window
    label: str
    frame_size: tuple[int, int]
    physical_size: tuple[int, int]
    box: Rect
    reference: Image.Image
    text: str | None


def prepare_input(target: Window, label: str, original: Image.Image, model_size, box: Rect, text) -> InputPlan:
    with physical_coordinates():
        target.check()
        left, top, right, bottom = client_rect(target.hwnd)
    original_box = map_box(box, model_size, original.size)
    return InputPlan(target, label, original.size, (right - left, bottom - top),
                     original_box, original.crop(original_box), text)


def verify_point(plan: InputPlan, position: tuple[int, int]) -> None:
    import win32gui

    hit = win32gui.WindowFromPoint(position)
    if win32gui.GetForegroundWindow() != plan.window.hwnd or not hit or win32gui.GetAncestor(hit, 2) != plan.window.hwnd:
        raise ValueError("Das freigegebene Ziel ist verdeckt oder nicht aktiv. Bitte erneut scannen.")


def apply_input(plan: InputPlan, cancelled, on_click=None) -> str:
    import pyautogui
    import win32gui
    from pywinauto import Desktop

    target = plan.window
    with physical_coordinates():
        if cancelled.is_set():
            return "Eingabe abgebrochen."
        target.check()
        Desktop(backend="win32").window(handle=target.hwnd).wrapper_object().set_focus()
        left, top, right, bottom = client_rect(target.hwnd)
        size = (right - left, bottom - top)
        if size != plan.physical_size:
            raise ValueError("Die Fenstergröße hat sich geändert. Bitte erneut scannen.")
        x1, y1, x2, y2 = map_box(plan.box, plan.frame_size, size)
        point = left + (x1 + x2) // 2, top + (y1 + y2) // 2
        verify_point(plan, point)
        shown = ImageGrab.grab(
            bbox=(left + x1, top + y1, left + x2, top + y2),
            all_screens=True, include_layered_windows=True,
        ).convert("RGB")
        reference = plan.reference.resize(shown.size, Image.Resampling.LANCZOS)
        difference = ImageChops.difference(shown, reference)
        if max(ImageStat.Stat(difference).mean) > 3 or sum(difference.convert("L").histogram()[20:]) > shown.width * shown.height * 0.02:
            raise ValueError("Der markierte Bildbereich hat sich geändert. Bitte erneut scannen.")
        if cancelled.is_set():
            return "Eingabe abgebrochen."
        pyautogui.moveTo(*point, _pause=False)
        verify_point(plan, point)
        if win32gui.GetCursorPos() != point:
            raise ValueError("Der Mauszeiger wurde bewegt. Bitte erneut scannen.")
        if plan.text is None:
            pyautogui.click(*point, _pause=False)
            if on_click is not None:
                on_click(point)
            return "Markiertes Element angeklickt."
        element = Desktop(backend="uia").from_point(*point)
        info = element.element_info
        if info.control_type != "Edit" or info.element.CurrentIsPassword:
            raise ValueError("Das markierte Element ist kein sichtbares, ungeschütztes Windows-Eingabefeld.")
        value = element.iface_value
        if value.CurrentIsReadOnly:
            raise ValueError("Das markierte Feld ist schreibgeschützt.")
        verify_point(plan, point)
        if cancelled.is_set():
            return "Eingabe abgebrochen."
        value.SetValue(plan.text)
        return "Text im markierten Eingabefeld ersetzt."
