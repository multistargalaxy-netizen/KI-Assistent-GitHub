"""Dateimanager: Ordner durchsehen, Dateien in Solaris öffnen, umbenennen, löschen (Papierkorb)."""

import os
import string
import time
from pathlib import Path

TEXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".toml", ".log",
        ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".scss", ".html", ".htm", ".java", ".c", ".h", ".cpp", ".hpp",
        ".cs", ".go", ".rs", ".php", ".rb", ".sh", ".bat", ".cmd", ".ps1", ".sql", ".kt", ".swift", ".lua", ".r",
        ".tex", ".srt", ".vtt", ".env", ".gitignore"}
BILD = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
MEDIEN = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus", ".mp4", ".webm", ".mkv", ".mov"}


def art(path):
    endung = Path(path).suffix.casefold()
    if endung in TEXT or Path(path).name.casefold() in TEXT:
        return "text"
    if endung in BILD:
        return "bild"
    if endung in MEDIEN:
        return "medien"
    if endung in {".pdf", ".docx"}:
        return "dokument"
    return "datei"


def wurzeln():
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    orte = []
    for name, ordner in (("Desktop", "Desktop"), ("Dokumente", "Documents"), ("Downloads", "Downloads"),
                         ("Bilder", "Pictures"), ("Musik", "Music"), ("Videos", "Videos")):
        pfad = home / ordner
        if pfad.is_dir():
            orte.append({"name": name, "pfad": str(pfad)})
    for buchstabe in string.ascii_uppercase:
        laufwerk = f"{buchstabe}:\\"
        if os.path.exists(laufwerk):
            orte.append({"name": f"Laufwerk {buchstabe}:", "pfad": laufwerk})
    return orte


def pruefen(pfad):
    pfad = Path(str(pfad or "").strip().strip('"'))
    if not pfad.is_absolute():
        raise ValueError("Bitte einen vollständigen Pfad angeben.")
    return pfad


def liste(pfad):
    ordner = pruefen(pfad)
    if not ordner.is_dir():
        raise ValueError("Diesen Ordner gibt es nicht.")
    eintraege = []
    try:
        kinder = list(os.scandir(ordner))
    except PermissionError:
        raise ValueError("Auf diesen Ordner gibt es keinen Zugriff.")
    for eintrag in kinder[:2000]:
        try:
            ist_ordner = eintrag.is_dir()
            info = eintrag.stat()
        except OSError:
            continue
        if eintrag.name.startswith("$") or eintrag.name in {"System Volume Information"}:
            continue
        eintraege.append({"name": eintrag.name, "pfad": eintrag.path, "ordner": ist_ordner,
                          "groesse": 0 if ist_ordner else info.st_size, "geaendert": info.st_mtime,
                          "art": "ordner" if ist_ordner else art(eintrag.name)})
    eintraege.sort(key=lambda item: (not item["ordner"], item["name"].casefold()))
    oben = str(ordner.parent) if ordner.parent != ordner else None
    return {"pfad": str(ordner), "oben": oben, "eintraege": eintraege, "zeit": time.time()}


def neuer_ordner(pfad, name):
    name = str(name or "").strip()
    if not name or any(zeichen in name for zeichen in '<>:"/\\|?*'):
        raise ValueError("Bitte einen gültigen Ordnernamen eingeben.")
    ziel = pruefen(pfad) / name
    ziel.mkdir(parents=False, exist_ok=False)
    return str(ziel)


def umbenennen(pfad, name):
    name = str(name or "").strip()
    if not name or any(zeichen in name for zeichen in '<>:"/\\|?*'):
        raise ValueError("Bitte einen gültigen Namen eingeben.")
    quelle = pruefen(pfad)
    ziel = quelle.with_name(name)
    if ziel.exists() and os.path.normcase(str(quelle)) != os.path.normcase(str(ziel)):
        raise ValueError("Es gibt schon eine Datei mit diesem Namen.")
    quelle.rename(ziel)
    return str(ziel)


def papierkorb(pfad):
    """In den Windows-Papierkorb verschieben (wiederherstellbar)."""
    quelle = pruefen(pfad)
    if not quelle.exists():
        raise ValueError("Diese Datei gibt es nicht mehr.")
    if len(quelle.parts) <= 1:
        raise ValueError("Ganze Laufwerke werden nicht gelöscht.")
    from win32com.shell import shell, shellcon

    flags = shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI
    ergebnis, abgebrochen = shell.SHFileOperation((0, shellcon.FO_DELETE, str(quelle), None, flags, None, None))
    if ergebnis != 0 or abgebrochen:
        raise ValueError("Löschen hat nicht geklappt (Datei in Benutzung?).")


def mit_windows_oeffnen(pfad):
    quelle = pruefen(pfad)
    os.startfile(str(quelle))  # nur auf ausdrücklichen Wunsch („Mit Windows öffnen“)


# ---------------------------------------------------------------- Windows-Papierkorb in Solaris
def _shell():
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    return win32com.client.Dispatch("Shell.Application")


def windows_papierkorb(grenze=60):
    """Die zuletzt gelöschten Dateien aus dem Windows-Papierkorb."""
    eintraege = []
    for item in _shell().NameSpace(10).Items():
        try:
            von = str(item.ExtendedProperty("System.Recycle.DeletedFrom") or "")
            wann = str(item.ExtendedProperty("System.Recycle.DateDeleted") or "")
        except Exception:
            von, wann = "", ""
        eintraege.append({"name": item.Name, "von": von, "wann": wann[:19], "pfad": item.Path,
                          "ordner": bool(item.IsFolder), "groesse": int(item.Size or 0)})
    eintraege.sort(key=lambda item: item["wann"], reverse=True)
    return eintraege[:grenze]


def windows_wiederherstellen(pfad):
    for item in _shell().NameSpace(10).Items():
        if item.Path != pfad:
            continue
        for verb in item.Verbs():
            name = str(verb.Name).replace("&", "").casefold()
            if "wiederherstellen" in name or "restore" in name or "undelete" in name:
                verb.DoIt()
                return item.Name
        raise ValueError("Windows bietet für diese Datei kein Wiederherstellen an.")
    raise ValueError("Die Datei ist nicht mehr im Papierkorb.")
