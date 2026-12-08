"""Sparmodus: Solaris erkennt schwache PCs selbst und schont sie (kleinere Spracherkennung, ruhigere Animationen).

Einstellung in .runtime/ki-modus.json ("sparmodus": "auto" | "an" | "aus"), Standard "auto".
Die Schwelle gilt gleich im Installer (installieren.ps1) und in der App.
"""
import os

RAM_GRENZE_GB = 7      # 8-GB-Rechner melden ca. 7,8 GB → gelten noch als normal
KERNE_GRENZE = 4       # bis 4 logische Kerne (z. B. 2 Kerne mit Hyper-Threading) gilt als schwach


def messen():
    try:
        import psutil

        ram = psutil.virtual_memory().total / 2 ** 30
    except Exception:
        ram = 8.0
    return round(ram, 1), os.cpu_count() or 2


def arm_pc():
    """Windows auf ARM (z. B. Snapdragon): Solaris läuft dort per x64-Emulation – also sparsam arbeiten."""
    try:
        import ctypes
        from ctypes import wintypes

        prozess, nativ = wintypes.USHORT(), wintypes.USHORT()
        kernel = ctypes.windll.kernel32
        if kernel.IsWow64Process2(kernel.GetCurrentProcess(), ctypes.byref(prozess), ctypes.byref(nativ)):
            return nativ.value == 0xAA64  # IMAGE_FILE_MACHINE_ARM64
    except (AttributeError, OSError):
        pass
    return "ARM" in os.environ.get("PROCESSOR_IDENTIFIER", "").upper()


def schwach(ram=None, kerne=None):
    if ram is None or kerne is None:
        ram, kerne = messen()
    return ram < RAM_GRENZE_GB or kerne <= KERNE_GRENZE or arm_pc()


def sparmodus():
    from llm import ki_modus

    wert = ki_modus.lesen().get("sparmodus", "auto")
    if wert == "an":
        return True
    if wert == "aus":
        return False
    return schwach()


def zustand():
    from llm import ki_modus

    ram, kerne = messen()
    return {"einstellung": ki_modus.lesen().get("sparmodus", "auto"), "aktiv": sparmodus(),
            "schwach": schwach(ram, kerne), "ram": ram, "kerne": kerne, "arm": arm_pc()}
