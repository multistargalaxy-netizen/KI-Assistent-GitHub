"""Texteditor: Textdateien in Solaris öffnen und speichern – mit automatischen Vorversionen."""

import hashlib
import shutil
import time
from pathlib import Path

from .speicher import DATA

GRENZE = 2 * 1024 * 1024
VERSIONEN = 15


def _versionsordner(datei):
    return DATA / "versionen" / hashlib.sha1(str(datei).casefold().encode()).hexdigest()[:16]


def oeffnen(pfad):
    datei = Path(str(pfad or "").strip().strip('"'))
    if not datei.is_absolute() or not datei.is_file():
        raise ValueError("Diese Datei gibt es nicht.")
    if datei.stat().st_size > GRENZE:
        raise ValueError("Die Datei ist größer als 2 MB – zu groß für den Editor.")
    roh = datei.read_bytes()
    for kodierung in ("utf-8-sig", "utf-16", "cp1252"):
        if kodierung == "utf-16" and roh[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            continue
        try:
            return {"pfad": str(datei), "name": datei.name, "text": roh.decode(kodierung), "kodierung": kodierung,
                    "versionen": versionen(datei)}
        except UnicodeDecodeError:
            continue
    raise ValueError("Die Datei ist keine Textdatei.")


def speichern(pfad, text, kodierung="utf-8"):
    datei = Path(str(pfad or "").strip().strip('"'))
    if not datei.is_absolute():
        raise ValueError("Bitte einen vollständigen Pfad angeben, z. B. C:\\Users\\Name\\Dokumente\\notiz.txt")
    if not datei.parent.is_dir():
        raise ValueError("Den Ordner gibt es nicht.")
    kodierung = kodierung if kodierung in {"utf-8", "utf-8-sig", "cp1252", "utf-16"} else "utf-8"
    if datei.is_file():
        # Vorherigen Stand aufheben, damit man ein falsches Speichern rückgängig machen kann
        ordner = _versionsordner(datei)
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / "pfad.txt").write_text(str(datei), encoding="utf-8")
        shutil.copy2(datei, ordner / time.strftime("%Y-%m-%d_%H-%M-%S.alt"))
        for alt in sorted(ordner.glob("*.alt"))[:-VERSIONEN]:
            alt.unlink(missing_ok=True)
    datei.write_text(str(text), encoding=kodierung, newline="")
    return {"pfad": str(datei), "name": datei.name, "versionen": versionen(datei)}


def versionen(datei):
    ordner = _versionsordner(Path(datei))
    return [{"id": alt.stem, "zeit": alt.stat().st_mtime, "groesse": alt.stat().st_size}
            for alt in sorted(ordner.glob("*.alt"), reverse=True)] if ordner.is_dir() else []


def version_laden(pfad, ident):
    datei = Path(str(pfad))
    alt = _versionsordner(datei) / f"{Path(str(ident)).name}.alt"
    if not alt.is_file():
        raise ValueError("Diese Version gibt es nicht mehr.")
    roh = alt.read_bytes()
    for kodierung in ("utf-8-sig", "cp1252"):
        try:
            return roh.decode(kodierung)
        except UnicodeDecodeError:
            continue
    return roh.decode("utf-8", "replace")
