"""Updates von GitHub: prüfen, sicher einspielen, rückgängig machen.

- Die eigene Version steht in jarvis_hud/version.json (der GitHub-Export zählt sie automatisch hoch).
- Geprüft wird die version.json im GitHub-Repository. Ist das Repository privat, braucht es einen
  GitHub-Token (Einstellungen › Update) – der bleibt wie alle Zugänge nur beim Windows-Benutzer.
- Vor dem Einspielen wird jede überschriebene Datei gesichert; „Rückgängig“ stellt den alten Stand her.
- Persönliche Daten (.runtime), Laufzeiten (Python, Node …) und eigene Befehle werden nie angefasst.
"""

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import time
import zipfile
from pathlib import Path, PurePosixPath

import httpx

from runtime_config import ROOT, developer_mode

LOGGER = logging.getLogger(__name__)
EDITION = ROOT.parent
VERSION_DATEI = ROOT / "version.json"
ORDNER = ROOT / ".runtime" / "updates"
INSTALLIERT = ORDNER / "installiert.json"
STANDARD = {"version": "1.0.0", "repo": "", "branch": "main"}
NEU_BAUEN = '<link rel="modulepreload" crossorigin href="/assets/neu-bauen-anfordern.js">'
LOCK = asyncio.Lock()

# Niemals überschreiben: Laufzeiten, persönliche Daten, eigene Befehle, Git-Verwaltung.
TABU_TEILE = {".runtime", "Python", "Node", "Git", "WebView2", "Browsers", "Tools", "node_modules", "dist", ".git",
              ".github", "__pycache__", "userdata", "Modelle", "Ollama", "OllamaModels"}
TABU_PFADE = ("jarvis_hud/backend/skills/",)
# Nur anlegen, wenn sie fehlen – sonst gehören sie dem Nutzer.
NUR_WENN_FEHLT = {"jarvis_hud/mcp_servers.json", "jarvis_hud/ollama_models.json", "jarvis_hud/.env.example"}
# Im Hauptordner nur diese Dateien – Startdateien heißen bei jedem anders.
HAUPTORDNER = {"README.md", "Anleitung.txt", "Installieren.bat", "Installieren (Textfenster).bat", "run_jarvis.py", "LICENSE"}


def lokal():
    try:
        daten = json.loads(VERSION_DATEI.read_text(encoding="utf-8"))
        return {**STANDARD, **(daten if isinstance(daten, dict) else {})}
    except (OSError, ValueError):
        return dict(STANDARD)


def stufen(version):
    return tuple(int(teil) for teil in re.findall(r"\d+", str(version))[:3]) or (0,)


def _token():
    try:
        from studio.extras import SECRETS_STORE

        return SECRETS_STORE.load().get("GITHUB_TOKEN", "")
    except Exception:
        return ""


def _kopf(roh=False):
    kopf = {"User-Agent": "Solaris-Update", "X-GitHub-Api-Version": "2022-11-28",
            "Accept": "application/vnd.github.raw+json" if roh else "application/vnd.github+json"}
    if token := _token():
        kopf["Authorization"] = "Bearer " + token
    return kopf


def _repo(info):
    repo = str(info.get("repo") or "").strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("In version.json ist kein GitHub-Repository eingetragen.")
    return repo, re.sub(r"[^\w./-]", "", str(info.get("branch") or "main")) or "main"


def sicherungen():
    if not ORDNER.is_dir():
        return []
    return sorted((p for p in ORDNER.glob("vor-update-*.zip")), key=lambda p: p.stat().st_mtime, reverse=True)


def status():
    info = lokal()
    letzte = sicherungen()
    zurueck = None
    if letzte:
        try:
            with zipfile.ZipFile(letzte[0]) as archiv:
                plan = json.loads(archiv.read("_update.json"))
            zurueck = {"von": plan.get("von"), "nach": plan.get("nach"), "datum": plan.get("datum")}
        except (OSError, KeyError, ValueError, zipfile.BadZipFile):
            pass
    return {"aktuell": info["version"], "datum": info.get("datum"), "repo": info.get("repo"),
            "token": bool(_token()), "zurueck": zurueck}


def frisch_aktualisiert():
    """Nach dem Neustart einmal melden, dass das Update angekommen ist."""
    try:
        daten = json.loads(INSTALLIERT.read_text(encoding="utf-8"))
        INSTALLIERT.unlink()
    except (OSError, ValueError):
        return None
    return daten if lokal()["version"] == daten.get("nach") else None


def _nur_nutzerinstallation():
    if developer_mode():
        raise ValueError("GitHub-Updates sind nur für Nutzerinstallationen. Dieser Entwicklerordner wird nicht überschrieben.")


async def pruefen():
    _nur_nutzerinstallation()
    info = lokal()
    repo, branch = _repo(info)
    async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=5), follow_redirects=True) as http:
        antwort = await http.get(f"https://api.github.com/repos/{repo}/contents/jarvis_hud/version.json",
                                 params={"ref": branch}, headers=_kopf(roh=True))
    if antwort.status_code in (401, 403, 404):
        if antwort.status_code == 403 and "rate limit" in antwort.text.lower():
            raise ValueError("GitHub hat zu viele Anfragen gezählt. Bitte in einer Stunde erneut prüfen.")
        raise PermissionError("Kein Zugriff auf das GitHub-Repository. Ist es privat, bitte unter Einstellungen › Update "
                              "einen GitHub-Token eintragen." if not _token() else
                              "GitHub lehnt den Token ab oder das Repository gibt es nicht mehr.")
    antwort.raise_for_status()
    try:
        fern = json.loads(antwort.text)
    except ValueError:
        fern = {}
    if not isinstance(fern, dict) or not fern.get("version"):
        raise ValueError("Auf GitHub liegt noch keine Versionsangabe.")
    return {"aktuell": info["version"], "neu": str(fern["version"]), "datum": fern.get("datum"),
            "hinweise": [str(x)[:200] for x in fern.get("neu", [])][:12] if isinstance(fern.get("neu"), list) else [],
            "verfuegbar": stufen(fern["version"]) > stufen(info["version"]), "geprueft": time.time()}


def _ziel(relativ):
    """Repo-Pfad → Datei auf dieser Festplatte, oder None wenn tabu."""
    teile = PurePosixPath(relativ).parts
    if not teile or any(t in {"..", ""} for t in teile) or relativ.startswith(TABU_PFADE):
        return None
    if TABU_TEILE & set(teile):
        return None
    if len(teile) == 1:
        return EDITION / teile[0] if teile[0] in HAUPTORDNER else None
    if teile[0] not in {"jarvis_hud", "installer"}:
        return None
    ziel = (EDITION / Path(*teile)).resolve()
    return ziel if ziel.is_relative_to(EDITION.resolve()) else None


def _hash(daten):
    return hashlib.sha256(daten).hexdigest()


def _schreiben(ziel, daten):
    ziel.parent.mkdir(parents=True, exist_ok=True)
    zwischen = ziel.with_name(ziel.name + ".update-tmp")
    zwischen.write_bytes(daten)
    os.replace(zwischen, ziel)


def _neu_bauen_anfordern():
    index = ROOT / "frontend/dist/index.html"
    try:
        text = index.read_text(encoding="utf-8")
    except OSError:
        return  # ohne fertige Oberfläche baut der Start sie ohnehin neu
    if NEU_BAUEN not in text:
        index.write_text(text.replace("</head>", f"    {NEU_BAUEN}\n  </head>", 1), encoding="utf-8")


def _befehl(befehl, ordner, zeit):
    ergebnis = subprocess.run(befehl, cwd=ordner, capture_output=True, text=True, timeout=zeit,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if ergebnis.returncode:
        raise RuntimeError((ergebnis.stderr or ergebnis.stdout)[-400:])


def _einspielen(archiv_bytes, erwartet, melde):
    with zipfile.ZipFile(io.BytesIO(archiv_bytes)) as archiv:
        namen = [n for n in archiv.namelist() if not n.endswith("/")]
        if not namen:
            raise ValueError("Das Update-Paket ist leer.")
        vorsilbe = namen[0].split("/", 1)[0] + "/"
        dateien = {n[len(vorsilbe):]: n for n in namen if n.startswith(vorsilbe)}
        try:
            fern = json.loads(archiv.read(dateien["jarvis_hud/version.json"]))
        except (KeyError, ValueError):
            raise ValueError("Im Update-Paket fehlt die Versionsangabe.")
        if erwartet and str(fern.get("version")) != erwartet:
            raise ValueError("Auf GitHub ist inzwischen eine andere Version. Bitte erneut prüfen.")
        melde(55, "Vergleiche Dateien …")
        plan = []
        for relativ, name in dateien.items():
            ziel = _ziel(relativ)
            if ziel is None or (relativ in NUR_WENN_FEHLT and ziel.exists()):
                continue
            inhalt = archiv.read(name)
            if ziel.is_file() and _hash(ziel.read_bytes()) == _hash(inhalt):
                continue
            plan.append((relativ, ziel, inhalt))
    if not plan:
        return [], fern

    melde(65, f"Sichere {len(plan)} Dateien für „Rückgängig“ …")
    alt = lokal()["version"]
    ORDNER.mkdir(parents=True, exist_ok=True)
    sicherung = ORDNER / f"vor-update-{alt}-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    neu_angelegt = []
    with zipfile.ZipFile(sicherung, "w", zipfile.ZIP_DEFLATED) as zipdatei:
        for relativ, ziel, _ in plan:
            if ziel.is_file():
                zipdatei.write(ziel, "dateien/" + relativ)
            else:
                neu_angelegt.append(relativ)
        zipdatei.writestr("_update.json", json.dumps({"von": alt, "nach": fern.get("version"), "neu_angelegt": neu_angelegt,
                                                       "datum": time.strftime("%d.%m.%Y %H:%M")}, ensure_ascii=False))
    for alte in sicherungen()[5:]:  # die letzten fünf Sicherungen reichen
        alte.unlink(missing_ok=True)

    melde(75, f"Spiele {len(plan)} Dateien ein …")
    geschrieben = []
    try:
        for relativ, ziel, inhalt in plan:
            _schreiben(ziel, inhalt)
            geschrieben.append(relativ)
    except OSError:
        _zuruecksetzen(sicherung)  # halbes Update nie stehen lassen
        raise
    return geschrieben, fern


def _nacharbeiten(geaendert, melde):
    hinweise = []
    if any(p.startswith("jarvis_hud/frontend/") for p in geaendert):
        _neu_bauen_anfordern()
    if {"jarvis_hud/frontend/package.json", "jarvis_hud/frontend/package-lock.json"} & set(geaendert):
        melde(85, "Aktualisiere Bausteine der Oberfläche …")
        node, npm = ROOT / "Node/node.exe", ROOT / "Node/node_modules/npm/bin/npm-cli.js"
        try:
            _befehl([str(node), str(npm), "ci", "--no-audit", "--no-fund"], ROOT / "frontend", 420)
        except Exception as fehler:
            LOGGER.warning("npm ci nach Update fehlgeschlagen: %s", fehler)
            hinweise.append("Bausteine der Oberfläche konnten nicht aktualisiert werden – bitte Installieren.bat erneut ausführen.")
    if "jarvis_hud/requirements-lock.txt" in geaendert:
        melde(90, "Aktualisiere Python-Pakete …")
        try:
            _befehl([str(ROOT / "Python/python.exe"), "-m", "pip", "install", "--disable-pip-version-check",
                     "-r", str(ROOT / "requirements-lock.txt")], ROOT, 480)
        except Exception as fehler:
            LOGGER.warning("pip nach Update fehlgeschlagen: %s", fehler)
            hinweise.append("Einige Python-Pakete konnten nicht aktualisiert werden – bitte Installieren.bat erneut ausführen.")
    return hinweise


async def ausfuehren(erwartet, fortschritt):
    _nur_nutzerinstallation()
    if LOCK.locked():
        raise ValueError("Ein Update läuft bereits.")
    async with LOCK:
        info = lokal()
        repo, branch = _repo(info)
        await fortschritt(5, "Lade Update von GitHub …")
        teile, geladen = [], 0
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=10), follow_redirects=True) as http:
            async with http.stream("GET", f"https://api.github.com/repos/{repo}/zipball/{branch}", headers=_kopf()) as antwort:
                if antwort.status_code in (401, 403, 404):
                    raise PermissionError("Kein Zugriff auf das GitHub-Repository – Token unter Einstellungen › Update prüfen.")
                antwort.raise_for_status()
                gesamt = int(antwort.headers.get("content-length") or 0)
                async for stueck in antwort.aiter_bytes():
                    teile.append(stueck)
                    geladen += len(stueck)
                    if geladen > 300 * 1024 * 1024:
                        raise ValueError("Das Update-Paket ist ungewöhnlich groß und wurde abgebrochen.")
                    if gesamt:
                        await fortschritt(5 + round(geladen / gesamt * 45), f"Lade Update … {geladen // 1_000_000} MB")
        await fortschritt(50, "Prüfe das Paket …")
        schleife = asyncio.get_running_loop()

        def melde(prozent, text):
            asyncio.run_coroutine_threadsafe(fortschritt(prozent, text), schleife)

        geaendert, fern = await asyncio.to_thread(_einspielen, b"".join(teile), erwartet, melde)
        hinweise = await asyncio.to_thread(_nacharbeiten, geaendert, melde) if geaendert else []
        if geaendert:
            ORDNER.mkdir(parents=True, exist_ok=True)
            INSTALLIERT.write_text(json.dumps({"von": info["version"], "nach": fern.get("version"), "dateien": len(geaendert)}),
                                   encoding="utf-8")
        await fortschritt(100, "Fertig")
        return {"dateien": len(geaendert), "version": fern.get("version"), "hinweise": hinweise}


def _zuruecksetzen(sicherung):
    with zipfile.ZipFile(sicherung) as archiv:
        plan = json.loads(archiv.read("_update.json"))
        for name in archiv.namelist():
            if name.startswith("dateien/"):
                ziel = _ziel(name[len("dateien/"):])
                if ziel is not None:
                    _schreiben(ziel, archiv.read(name))
    for relativ in plan.get("neu_angelegt", []):
        ziel = _ziel(relativ)
        if ziel is not None and ziel.is_file():
            ziel.unlink()
    _neu_bauen_anfordern()
    return plan


async def rueckgaengig():
    _nur_nutzerinstallation()
    if LOCK.locked():
        raise ValueError("Gerade läuft ein Update.")
    async with LOCK:
        letzte = sicherungen()
        if not letzte:
            raise ValueError("Es gibt kein Update, das rückgängig gemacht werden kann.")
        plan = await asyncio.to_thread(_zuruecksetzen, letzte[0])
        # Die Sicherung bleibt erhalten, wird aber umbenannt, damit sie nicht zweimal angewendet wird.
        await asyncio.to_thread(shutil.move, letzte[0], letzte[0].with_name("erledigt-" + letzte[0].name))
        INSTALLIERT.unlink(missing_ok=True)
        return plan
