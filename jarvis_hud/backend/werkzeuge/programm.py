"""Programm-Funktionen: Profile, Gesprächsordner, Sicherung/Wiederherstellung und Oberflächensprache."""

import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from .speicher import DATA, ROOT, in_papierkorb, lesen, schreiben

RUNTIME = ROOT / ".runtime"
# Nicht sichern: Browser-Zwischenspeicher, Protokolle, Zwischendateien, große Modelle
AUSLASSEN = {"webview", "logs", "cache", "tmp", "temp", "uploads", "__pycache__", "models", "modelle", "sicherung-vorher"}


# ---------------------------------------------------------------- Profile
def profile():
    return lesen("profile.json", [])


def profil_speichern(name, studio, sprachen):
    name = str(name or "").strip()[:40]
    if not name:
        raise ValueError("Bitte einen Namen für das Profil eingeben.")
    eintrag = {"id": uuid.uuid4().hex[:8], "name": name, "modus": studio.mode, "preset": studio.preset,
               "modell": studio.chat_model, "einstellungen": dict(studio.settings), "sprachen": list(sprachen),
               "erstellt": time.time()}
    liste = [item for item in profile() if item["name"].casefold() != name.casefold()] + [eintrag]
    schreiben("profile.json", liste)
    return eintrag


def profil_loeschen(ident):
    for item in profile():
        if item["id"] == ident:
            in_papierkorb("profil", item["name"], item)
    schreiben("profile.json", [item for item in profile() if item["id"] != ident])


def profil_anwenden(ident, studio, sprachen_setzen):
    eintrag = next((item for item in profile() if item["id"] == ident), None)
    if eintrag is None:
        raise ValueError("Dieses Profil gibt es nicht mehr.")
    # Vorher den aktuellen Stand merken – so kann man jederzeit zurück
    if eintrag["name"] != "Vorheriger Stand":
        from voice import sprachen

        profil_speichern("Vorheriger Stand", studio, sprachen.active())
    studio.set_mode(eintrag["modus"])
    studio.set_preset(eintrag["preset"])
    if eintrag.get("modell") is not None:
        studio.set_model(eintrag["modell"])
    studio.set_settings(eintrag.get("einstellungen") or {})
    if eintrag.get("sprachen"):
        sprachen_setzen(eintrag["sprachen"])
    return eintrag


# ---------------------------------------------------------------- Gesprächsordner
def ordner():
    return lesen("ordner.json", {"ordner": [], "zuordnung": {}})


def ordner_anlegen(name):
    name = str(name or "").strip()[:40]
    if not name:
        raise ValueError("Bitte einen Ordnernamen eingeben.")
    daten = ordner()
    if name in daten["ordner"]:
        raise ValueError("Diesen Ordner gibt es schon.")
    daten["ordner"].append(name)
    daten["ordner"].sort(key=str.casefold)
    schreiben("ordner.json", daten)


def ordner_loeschen(name):
    daten = ordner()
    in_papierkorb("ordner", name, {"name": name, "gespraeche": [k for k, v in daten["zuordnung"].items() if v == name]})
    daten["ordner"] = [item for item in daten["ordner"] if item != name]
    daten["zuordnung"] = {k: v for k, v in daten["zuordnung"].items() if v != name}
    schreiben("ordner.json", daten)


def ordner_zuordnen(gespraech, name):
    daten = ordner()
    if name and name not in daten["ordner"]:
        raise ValueError("Diesen Ordner gibt es nicht.")
    if name:
        daten["zuordnung"][str(gespraech)] = name
    else:
        daten["zuordnung"].pop(str(gespraech), None)
    schreiben("ordner.json", daten)


# ---------------------------------------------------------------- Sicherung
def sicherungs_ordner():
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    ziel = (home / "Documents" if (home / "Documents").is_dir() else home) / "Solaris-Sicherungen"
    ziel.mkdir(parents=True, exist_ok=True)
    return ziel


def _dateien(mit_zugaengen):
    for pfad in RUNTIME.rglob("*"):
        teile = {teil.casefold() for teil in pfad.relative_to(RUNTIME).parts}
        if teile & AUSLASSEN or not pfad.is_file() or pfad.suffix in {".log", ".tmp", ".part", ".lock"}:
            continue
        if not mit_zugaengen and pfad.name in {"zugaenge.json"}:
            continue
        if pfad.stat().st_size > 500 * 1024 * 1024:
            continue
        yield pfad


def sichern(mit_zugaengen=False, vorsilbe="Sicherung"):
    ziel = sicherungs_ordner() / time.strftime(f"{vorsilbe}-%Y-%m-%d-%H%M%S.zip")
    anzahl = 0
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as archiv:
        archiv.writestr("SOLARIS-SICHERUNG.json", json.dumps({"erstellt": time.time(), "zugaenge": mit_zugaengen}))
        for pfad in _dateien(mit_zugaengen):
            try:
                archiv.write(pfad, ".runtime/" + pfad.relative_to(RUNTIME).as_posix())
                anzahl += 1
            except (OSError, PermissionError):
                continue
    return {"pfad": str(ziel), "dateien": anzahl, "groesse": ziel.stat().st_size}


def sicherung_loeschen(pfad):
    """Sicherung in den Windows-Papierkorb verschieben (wiederherstellbar)."""
    from .dateien import papierkorb as windows_papierkorb

    ziel = Path(str(pfad or ""))
    if ziel.parent != sicherungs_ordner() or not ziel.name.startswith("Sicherung"):
        raise ValueError("Nur Sicherungen aus dem Sicherungsordner können hier gelöscht werden.")
    windows_papierkorb(ziel)


def sicherungen():
    return [{"name": pfad.name, "pfad": str(pfad), "groesse": pfad.stat().st_size, "zeit": pfad.stat().st_mtime}
            for pfad in sorted(sicherungs_ordner().glob("Sicherung-*.zip"), reverse=True)][:30]


def wiederherstellen(pfad):
    quelle = Path(str(pfad or "").strip().strip('"'))
    if not quelle.is_file():
        raise ValueError("Diese Sicherung gibt es nicht.")
    with zipfile.ZipFile(quelle) as archiv:
        if "SOLARIS-SICHERUNG.json" not in archiv.namelist():
            raise ValueError("Das ist keine Solaris-Sicherung.")
        # Vorher den aktuellen Stand sichern, damit nichts verloren geht
        vorher = sichern(mit_zugaengen=True, vorsilbe="Sicherung-vor-Wiederherstellung")
        for name in archiv.namelist():
            if not name.startswith(".runtime/") or ".." in Path(name).parts:
                continue
            ziel = ROOT / name
            ziel.parent.mkdir(parents=True, exist_ok=True)
            with archiv.open(name) as eingang, open(ziel, "wb") as ausgang:
                shutil.copyfileobj(eingang, ausgang)
    return vorher["pfad"]


# ---------------------------------------------------------------- Oberflächensprache
def ui_cache(sprache):
    if not re.fullmatch(r"[a-z]{2,3}", str(sprache or "")):
        raise ValueError("Unbekannte Sprache.")
    return lesen(f"ui-{sprache}.json", {})


def ui_cache_ergaenzen(sprache, neu):
    daten = ui_cache(sprache)
    daten.update({str(k)[:300]: str(v)[:400] for k, v in neu.items()})
    schreiben(f"ui-{sprache}.json", daten)
    return daten
