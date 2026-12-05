"""Startdateien und Desktop-Verknüpfung tragen den Namen des Assistenten.

Beim Speichern eines Namens (und beim Start) legt der Assistent im Hauptordner an:
  <Name>.exe, <Name> starten.bat, <Name> Notfall-Rueckgaengig.bat
Die bisherigen Dateien (JARVIS oder ein früherer Name) werden danach entfernt. Verknüpfungen auf dem
Desktop, die auf diese Dateien zeigen, werden auf den neuen Namen umgestellt. Der zuletzt verwendete
Name steht in .runtime/startdateien.json.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

from runtime_config import EDITION_ROOT, ROOT

LOG = logging.getLogger("jarvis.startdateien")
STATE = ROOT / ".runtime/startdateien.json"
LEGACY = {"exe": "J.A.R.V.I.S..exe", "start": "JARVIS starten.bat", "notfall": "JARVIS Notfall-Rueckgaengig.bat"}
# So heißen die Dateien im Portable-Paket für andere Nutzer, bevor sie einen Namen gewählt haben.
NEUTRAL = {"exe": "KI-Assistent.exe", "start": "KI-Assistent starten.bat", "notfall": "KI-Assistent Notfall-Rueckgaengig.bat"}


def _file_name(name):
    """Name für Dateinamen: nur Buchstaben, Ziffern, Leerzeichen und Bindestrich."""
    value = re.sub(r"[^\wÄÖÜäöüß \-]", "", str(name)).strip()
    return value or "Assistent"


def _names(name):
    base = _file_name(name)
    return {"exe": f"{base}.exe", "start": f"{base} starten.bat", "notfall": f"{base} Notfall-Rueckgaengig.bat"}


def _load():
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _desktops():
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    places = [home / "Desktop", home / "OneDrive" / "Desktop", Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"]
    return [place for place in places if place.is_dir()]


def _powershell(script):
    # UTF-8 erzwingen: Verknüpfungsnamen mit Sonderzeichen ließen sonst das Auslesen scheitern.
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                          encoding="utf-8", errors="replace", timeout=30,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def _move_shortcuts(old_targets, new_targets, label):
    """Desktop-Verknüpfungen, die auf alte Startdateien zeigen, auf die neuen umstellen."""
    moved = []
    for desktop in _desktops():
        for link in desktop.glob("*.lnk"):
            try:
                result = _powershell(f"(New-Object -ComObject WScript.Shell).CreateShortcut({_quote(link)}).TargetPath")
                output = (result.stdout or "").strip()
                target = Path(output) if result.returncode == 0 and output else None
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
            if target is None:
                continue
            match = next((key for key, old in old_targets if target.resolve() == old.resolve()), None)
            if not match:
                continue
            new_target = new_targets[match]
            new_link = link.with_name((label if match == "exe" else new_target.stem) + ".lnk")
            script = (f"$s=(New-Object -ComObject WScript.Shell); $o=$s.CreateShortcut({_quote(link)}); "
                      f"$n=$s.CreateShortcut({_quote(new_link)}); $n.TargetPath={_quote(new_target)}; "
                      f"$n.WorkingDirectory={_quote(new_target.parent)}; $n.Arguments=$o.Arguments; "
                      f"$n.IconLocation=$o.IconLocation; $n.Description={_quote(label)}; $n.Save()")
            try:
                if _powershell(script).returncode == 0 and new_link.is_file():
                    if new_link != link:
                        link.unlink(missing_ok=True)
                    moved.append(new_link.name)
            except (OSError, subprocess.SubprocessError):
                LOG.warning("Verknüpfung %s konnte nicht umgestellt werden", link, exc_info=True)
    return moved


def sync(name):
    """Startdateien auf den Namen bringen. Gibt einen kurzen deutschen Bericht zurück (oder None ohne Änderung)."""
    root = Path(EDITION_ROOT)
    state = _load()
    old = state.get("files") if isinstance(state.get("files"), dict) else LEGACY
    new = _names(name)
    if old == new and all((root / value).is_file() for value in new.values()):
        return None
    done, kept = [], []
    for key, new_name in new.items():
        source = root / old.get(key, LEGACY[key])
        for fallback in (LEGACY[key], NEUTRAL[key]):
            if not source.is_file():
                source = root / fallback
        target = root / new_name
        if not source.is_file() and not target.is_file():
            continue
        try:
            if source.is_file() and source != target:
                if key == "exe":
                    shutil.copy2(source, target)
                else:
                    text = source.read_text(encoding="utf-8", errors="replace")
                    previous = state.get("name")
                    pattern = r"KI-Assistent|J\.A\.R\.V\.I\.S\.?|JARVIS" + (r"|\b" + re.escape(previous) + r"\b" if previous else "")
                    text = re.sub(pattern, _file_name(name), text)
                    target.write_text(text, encoding="utf-8", newline="\r\n")
                try:
                    source.unlink()
                except OSError:
                    kept.append(source.name)  # z. B. gerade in Benutzung – bleibt vorerst liegen
            done.append(target.name)
        except OSError:
            LOG.warning("Startdatei %s konnte nicht angelegt werden", new_name, exc_info=True)
    shortcuts = _move_shortcuts([(key, root / value) for key, value in [*old.items(), *LEGACY.items(), *NEUTRAL.items()]],
                                {key: root / value for key, value in new.items()}, _file_name(name))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"files": new, "name": _file_name(name)}, ensure_ascii=False), encoding="utf-8")
    if not done and not shortcuts:
        return None
    report = "Startdateien heißen jetzt: " + ", ".join(done) + "."
    if shortcuts:
        report += " Desktop-Verknüpfung angepasst: " + ", ".join(shortcuts) + "."
    if kept:
        report += " Noch in Benutzung und deshalb nicht entfernt: " + ", ".join(kept) + "."
    return report
