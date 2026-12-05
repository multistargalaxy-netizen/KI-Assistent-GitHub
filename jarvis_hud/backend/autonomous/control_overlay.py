import ctypes
import math
import time
from ctypes import wintypes
from threading import Event, Thread

import win32api
import win32con
import win32gui

from vision.screen import physical_coordinates

from . import glow

CLASS = "JarvisActiveControl"
PILL = "pill"
RING = "ring"
BORDER = "border"
MASK = win32api.RGB(255, 0, 255)
OBSIDIAN = win32api.RGB(5, 7, 10)
CYAN = win32api.RGB(0, 240, 255)
GOLD = win32api.RGB(229, 169, 60)
VISIBLE_HOTKEY = 107
HANDLERS = {}
GLOW_KIND = "glow"


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def push_pixels(hwnd, x, y, image):
    """Show a premultiplied BGRA numpy image on a per-pixel-alpha layered window."""
    height, width = image.shape[:2]
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    gdi32.CreateDIBSection.restype = ctypes.c_void_p
    gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
    gdi32.SelectObject.restype = ctypes.c_void_p
    gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
    user32.GetDC.restype = ctypes.c_void_p
    user32.ReleaseDC.argtypes = [wintypes.HWND, ctypes.c_void_p]
    header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(ctypes.c_void_p(screen))
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(ctypes.c_void_p(memory), ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
    try:
        if not bitmap or not bits.value:
            return
        data = image.tobytes()
        ctypes.memmove(bits, data, len(data))
        previous = gdi32.SelectObject(memory, bitmap)
        blend = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, per-pixel AC_SRC_ALPHA
        user32.UpdateLayeredWindow(wintypes.HWND(hwnd), ctypes.c_void_p(screen), ctypes.byref(wintypes.POINT(x, y)),
                                   ctypes.byref(wintypes.SIZE(width, height)), ctypes.c_void_p(memory),
                                   ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(blend), 2)  # ULW_ALPHA
        gdi32.SelectObject(memory, previous)
    finally:
        if bitmap:
            gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


def dispatch(hwnd, message, wparam, lparam):
    handler = HANDLERS.get(hwnd)
    if handler:
        return handler(hwnd, message, wparam, lparam)
    return win32gui.DefWindowProc(hwnd, message, wparam, lparam)


def glow_mode():
    """JARVIS_CONTROL_GLOW=screen (default, light on the monitor edge) or window (around the target)."""
    try:
        from runtime_config import configure

        return (configure().get("JARVIS_CONTROL_GLOW") or "screen").strip().lower()
    except Exception:
        return "screen"


def frame(hwnd):
    if not win32gui.IsWindow(hwnd) or win32gui.IsIconic(hwnd) or not win32gui.IsWindowVisible(hwnd):
        return None
    rect = wintypes.RECT()
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
        return rect.left, rect.top, rect.right, rect.bottom
    return win32gui.GetWindowRect(hwnd)


class ControlOverlay:
    def __init__(self, stop, loop):
        self.stop_callback = stop
        self.loop = loop
        self.target = None
        self.mark = None
        self.visible = True
        self.closed = Event()
        self.thread = None

    def track(self, hwnd, title):
        self.target = (hwnd, title)
        if self.thread is None:
            self.thread = Thread(target=self.run, name="jarvis-control-overlay", daemon=True)
            self.thread.start()

    def click(self, point):
        if point is not None:
            self.mark = (*point, time.monotonic())

    def close(self):
        self.closed.set()

    def run(self):
        instance = win32api.GetModuleHandle(None)
        registration = win32gui.WNDCLASS()
        registration.hInstance = instance
        registration.lpszClassName = CLASS
        registration.lpfnWndProc = dispatch
        try:
            win32gui.RegisterClass(registration)
        except win32gui.error as error:
            if error.winerror != 1410:
                return
        windows = {}
        registered = False
        title = ""
        pulse = 0.0
        ring_radius = 8
        pill_width = 0
        screen_mode = glow_mode() != "window"

        def request_stop():
            self.closed.set()
            self.loop.call_soon_threadsafe(self.stop_callback)

        def paint(hwnd, kind):
            dc, state = win32gui.BeginPaint(hwnd)
            x, y, width, height = win32gui.GetClientRect(hwnd)
            background = OBSIDIAN if kind == PILL else MASK if kind == RING else (CYAN if pulse >= .43 else GOLD)
            brush = win32gui.CreateSolidBrush(background)
            try:
                win32gui.FillRect(dc, (x, y, width, height), brush)
            finally:
                win32gui.DeleteObject(brush)
            if kind == PILL:
                win32gui.SetBkMode(dc, win32con.TRANSPARENT)
                win32gui.SetTextColor(dc, CYAN)
                dot = win32gui.CreateSolidBrush(CYAN if pulse >= .5 else GOLD)
                old_dot = win32gui.SelectObject(dc, dot)
                win32gui.Ellipse(dc, 14, height // 2 - 5, 24, height // 2 + 5)
                win32gui.SelectObject(dc, old_dot)
                win32gui.DeleteObject(dot)
                win32gui.SetTextColor(dc, win32api.RGB(225, 240, 255))
                win32gui.DrawText(dc, "J.A.R.V.I.S. steuert: " + title, -1, (32, 0, width - 118, height),
                                  win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_END_ELLIPSIS | win32con.DT_NOPREFIX)
                button = win32gui.CreatePen(win32con.PS_SOLID, 1, GOLD)
                old_pen = win32gui.SelectObject(dc, button)
                old_brush = win32gui.SelectObject(dc, win32gui.GetStockObject(win32con.NULL_BRUSH))
                win32gui.RoundRect(dc, width - 108, 6, width - 8, height - 6, 22, 22)
                win32gui.SelectObject(dc, old_brush)
                win32gui.SelectObject(dc, old_pen)
                win32gui.DeleteObject(button)
                win32gui.SetTextColor(dc, GOLD)
                win32gui.DrawText(dc, "Stopp (ESC)", -1, (width - 108, 0, width - 8, height),
                                  win32con.DT_SINGLELINE | win32con.DT_CENTER | win32con.DT_VCENTER)
            elif kind == RING:
                pen = win32gui.CreatePen(win32con.PS_SOLID, 2, GOLD if pulse < .5 else CYAN)
                old_pen = win32gui.SelectObject(dc, pen)
                old_brush = win32gui.SelectObject(dc, win32gui.GetStockObject(win32con.NULL_BRUSH))
                middle = width // 2
                win32gui.Ellipse(dc, middle - ring_radius, middle - ring_radius, middle + ring_radius, middle + ring_radius)
                win32gui.SelectObject(dc, old_brush)
                win32gui.SelectObject(dc, old_pen)
                win32gui.DeleteObject(pen)
            win32gui.EndPaint(hwnd, state)

        def procedure(hwnd, message, wparam, lparam):
            kind = windows.get(hwnd)
            if message == win32con.WM_PAINT and kind and kind != GLOW_KIND:
                paint(hwnd, kind)
                return 0
            if message == win32con.WM_NCHITTEST:
                if kind != PILL:
                    return win32con.HTTRANSPARENT
                client = win32gui.ScreenToClient(hwnd, (ctypes.c_short(lparam & 65535).value, ctypes.c_short(lparam >> 16 & 65535).value))
                return win32con.HTCLIENT if client[0] >= win32gui.GetClientRect(hwnd)[2] - 110 else win32con.HTTRANSPARENT
            if message == win32con.WM_LBUTTONUP and kind == PILL:
                request_stop()
                return 0
            if message == win32con.WM_HOTKEY and wparam == VISIBLE_HOTKEY:
                request_stop()
                return 0
            if message == win32con.WM_MOUSEACTIVATE:
                return win32con.MA_NOACTIVATE
            return win32gui.DefWindowProc(hwnd, message, wparam, lparam)

        def new(kind):
            style = win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_TOPMOST | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_LAYERED
            if kind != PILL:
                style |= win32con.WS_EX_TRANSPARENT
            hwnd = win32gui.CreateWindowEx(style, CLASS, "", win32con.WS_POPUP, 0, 0, 1, 1, 0, 0, instance, None)
            windows[hwnd] = kind
            HANDLERS[hwnd] = procedure
            if kind != GLOW_KIND:  # glow strips use per-pixel alpha via UpdateLayeredWindow instead
                win32gui.SetLayeredWindowAttributes(hwnd, MASK, 255, win32con.LWA_COLORKEY | win32con.LWA_ALPHA)
            if kind == PILL:
                region = win32gui.CreateRoundRectRgn(0, 0, 421, 31, 14, 14)
                win32gui.SetWindowRgn(hwnd, region, False)
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
            return hwnd

        def place(hwnd, x, y, width, height, opacity=255):
            opacity = max(0, min(255, int(opacity)))
            win32gui.SetLayeredWindowAttributes(hwnd, MASK, opacity, win32con.LWA_COLORKEY | win32con.LWA_ALPHA)
            win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, x, y, width, height,
                                   win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW)
            win32gui.InvalidateRect(hwnd, None, False)

        try:
            with physical_coordinates():
                edges = [new(GLOW_KIND) for _ in range(4)]
                marker, pill = new(RING), new(PILL)
                while not self.closed.wait(.045):
                    if win32gui.PumpWaitingMessages():
                        break
                    hwnd, title = self.target
                    bounds = frame(hwnd) if self.visible else None
                    if not bounds:
                        if registered:
                            ctypes.windll.user32.UnregisterHotKey(pill, VISIBLE_HOTKEY)
                            registered = False
                        for window in windows:
                            win32gui.ShowWindow(window, win32con.SW_HIDE)
                        continue
                    if not registered:
                        registered = bool(ctypes.windll.user32.RegisterHotKey(pill, VISIBLE_HOTKEY, 0x4000, win32con.VK_ESCAPE))
                    now = time.monotonic()
                    pulse = .5 + .5 * math.sin(now * 2.6)
                    opacity = int(145 + pulse * 105)
                    left, top, right, bottom = bounds
                    width, height = right - left, bottom - top
                    if width < 30 or height < 30:
                        continue
                    if screen_mode:
                        # Claude-style: light along the edges of the monitor that shows the target window.
                        monitor = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, 2))["Monitor"]
                        frame_rect, parts, inward = tuple(monitor), glow.screen_strips(*monitor), True
                    else:
                        frame_rect, parts, inward = bounds, glow.strips(left, top, right, bottom), False
                    for window, rectangle in zip(edges, parts):
                        sx, sy, sw, sh = rectangle
                        push_pixels(window, sx, sy, glow.render(rectangle, frame_rect, now, pulse, inward=inward))
                        win32gui.SetWindowPos(window, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                                              win32con.SWP_NOACTIVATE | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
                    span_left, span_top, span_right = (frame_rect[0], frame_rect[1] + 12, frame_rect[2]) if screen_mode \
                        else (left, top - 18, right)
                    caption = max(260, min(span_right - span_left - 40, 460))
                    if caption != pill_width:
                        pill_width = caption
                        win32gui.SetWindowRgn(pill, win32gui.CreateRoundRectRgn(0, 0, caption + 1, 37, 36, 36), True)
                    place(pill, span_left + (span_right - span_left - caption) // 2, max(span_top, frame_rect[1]), caption, 36)
                    mark = self.mark
                    if mark is not None and now - mark[2] < .65:
                        x, y, start = mark
                        elapsed = min(1.0, max(0.0, (now - start) / .65))  # click may be newer than `now`
                        ring_radius = 8 + int(elapsed * 20)
                        place(marker, x - 30, y - 30, 60, 60, int(255 * (1 - elapsed)))
                    else:
                        win32gui.ShowWindow(marker, win32con.SW_HIDE)
        finally:
            if registered:
                ctypes.windll.user32.UnregisterHotKey(pill, VISIBLE_HOTKEY)
            for hwnd in windows:
                win32gui.DestroyWindow(hwnd)
                HANDLERS.pop(hwnd, None)
