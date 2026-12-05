"""Bildschirme erkennen und das JARVIS-Fenster auf einen anderen Bildschirm verschieben (Windows)."""

import logging

LOG = logging.getLogger("jarvis.monitors")
_NAMES = None


def _friendly_names():
    """Echte Monitornamen (z. B. „CQ32G4“, „LG TV SSCR2“) aus WMI, nach Hardware-Kennung gruppiert."""
    global _NAMES
    if _NAMES is not None:
        return _NAMES
    names = {}
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            wmi = win32com.client.GetObject("winmgmts:\\\\.\\root\\wmi")
            for item in wmi.ExecQuery("SELECT InstanceName, UserFriendlyName FROM WmiMonitorID"):
                raw = item.UserFriendlyName or []
                name = "".join(chr(code) for code in raw if code).strip()
                parts = str(item.InstanceName or "").split("\\")
                if name and len(parts) > 1:
                    names.setdefault(parts[1].upper(), []).append(name)
        finally:
            pythoncom.CoUninitialize()
    except Exception as error:  # Ohne WMI gibt es eben nummerierte Namen.
        LOG.info("Monitornamen nicht lesbar: %s", error)
    _NAMES = names
    return names


def describe(hwnd=None):
    """Alle Bildschirme von links nach rechts, mit Name, Nummer und Markierung des aktuellen."""
    import win32api
    import win32con

    current = None
    if hwnd:
        try:
            current = int(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))
        except Exception:
            current = None
    found = []
    for handle, _, _ in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(handle)
        device = info["Device"]
        try:
            entry = win32api.EnumDisplayDevices(device, 0, 0)
            ident, generic = entry.DeviceID, entry.DeviceString
        except Exception:
            ident, generic = device, ""
        parts = ident.split("\\")
        found.append({"handle": int(handle), "id": ident or device, "device": device, "hw": parts[1].upper() if len(parts) > 1 else "",
                      "rect": info["Monitor"], "work": info["Work"], "primary": bool(info["Flags"] & 1), "generic": generic})
    found.sort(key=lambda item: (item["rect"][0], item["rect"][1]))
    names = _friendly_names()
    used = {}
    result = []
    for number, item in enumerate(found, 1):
        pool = names.get(item["hw"], [])
        index = used.get(item["hw"], 0)
        used[item["hw"]] = index + 1
        name = pool[index] if index < len(pool) else (pool[0] if pool else "")
        if not name or name.lower().startswith("generic"):
            name = f"Bildschirm {number}"
        result.append({"id": item["id"], "device": item["device"], "name": name, "number": number,
                       "primary": item["primary"], "current": item["handle"] == current,
                       "tv": item["hw"].startswith("GSM") or " tv" in f" {name.lower()}",
                       "width": item["rect"][2] - item["rect"][0], "height": item["rect"][3] - item["rect"][1],
                       "work": item["work"]})
    counts = {}
    for item in result:
        counts[item["name"]] = counts.get(item["name"], 0) + 1
    positions = {1: "", 2: "links rechts", 3: "links mitte rechts"}
    for item in result:
        if counts[item["name"]] > 1:
            same = [other for other in result if other["name"] == item["name"]]
            words = positions.get(len(same), "").split()
            place = words[same.index(item)] if words else f"Nr. {same.index(item) + 1}"
            item["label"] = f"{item['name']} ({place})"
        else:
            item["label"] = item["name"]
        if item["primary"]:
            item["label"] += " · Hauptbildschirm"
    return result


def move(hwnd, ident):
    """Fenster auf den gewählten Bildschirm verschieben und dort maximieren."""
    import win32con
    import win32gui

    target = next((item for item in describe(hwnd) if ident in (item["id"], item["device"])), None)
    if target is None:
        raise ValueError("Diesen Bildschirm gibt es nicht mehr.")
    left, top, right, bottom = target["work"]
    width, height = min(1340, right - left - 60), min(900, bottom - top - 60)
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    win32gui.SetWindowPos(hwnd, 0, left + (right - left - width) // 2, top + (bottom - top - height) // 2, width, height,
                          win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)
    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    return target


_NUMBERS = {"eins": 1, "ersten": 1, "erste": 1, "zwei": 2, "zweiten": 2, "zweite": 2, "drei": 3, "dritten": 3, "dritte": 3,
            "vier": 4, "vierten": 4, "vierte": 4, "fünf": 5, "fuenf": 5, "fünften": 5}


def pick(screens, text):
    """Gesprochenes Ziel („Fernseher“, „links“, „Monitor 2“, „Hauptbildschirm“, „nächster“) einem Bildschirm zuordnen."""
    import re

    words = str(text or "").casefold()
    if not screens:
        return None
    if re.search(r"fernseh|\btv\b|\blg\b", words):
        return next((item for item in screens if item["tv"]), None)
    if re.search(r"haupt|prim(?:ä|ae)r", words):
        return next((item for item in screens if item["primary"]), None)
    number = re.search(r"\b(\d)\b", words)
    value = int(number.group(1)) if number else next((value for word, value in _NUMBERS.items() if re.search(rf"\b{word}\b", words)), None)
    if value:
        return next((item for item in screens if item["number"] == value), None)
    if "link" in words:
        return screens[0]
    if "recht" in words:
        return screens[-1]
    if "mitt" in words:
        return screens[len(screens) // 2]
    for item in screens:
        first = item["name"].casefold().split(" ")[0]
        if len(first) > 2 and first in words:
            return item
    current = next((index for index, item in enumerate(screens) if item["current"]), -1)
    return screens[(current + 1) % len(screens)]
