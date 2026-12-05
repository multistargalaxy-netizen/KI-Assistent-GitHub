"""Externe Baumeister für das Selbst-Bauen: Claude Code und Codex mit dem eigenen Abo.

Beide Programme werden portabel nach jarvis_hud\\Tools installiert (eigenes Node.js von JARVIS),
die Anmeldung liegt ebenfalls dort. Gebaut wird immer in einer Arbeitskopie; JARVIS übernimmt
danach nur geprüfte Änderungen mit Sicherung und Freigabe.
"""

import asyncio
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from runtime_config import ROOT

TOOLS = ROOT / "Tools"
NODE_DIR = ROOT / "Node"
NODE = NODE_DIR / "node.exe"
NPM = NODE_DIR / "node_modules/npm/bin/npm-cli.js"
WORK = ROOT / ".runtime/baumeister"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
BUILD_TIMEOUT = 20 * 60

BUILDERS = {
    "claude": {"label": "Claude Code", "package": "@anthropic-ai/claude-code", "home_env": "CLAUDE_CONFIG_DIR",
               "home": "claude-home", "auth": ".credentials.json", "login_args": ""},
    "codex": {"label": "Codex", "package": "@openai/codex", "home_env": "CODEX_HOME",
              "home": "codex-home", "auth": "auth.json", "login_args": "login"},
}
SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".css"}


def label(name):
    return BUILDERS.get(name, {}).get("label", "Lokal (qwen)")


def entry(name):
    """Startdatei des installierten Programms aus dessen package.json ermitteln."""
    package = TOOLS / "node_modules" / BUILDERS[name]["package"]
    try:
        data = json.loads((package / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    binary = data.get("bin")
    if isinstance(binary, dict):
        binary = next(iter(binary.values()), None)
    path = package / binary if isinstance(binary, str) else None
    return path if path and path.is_file() else None


def account_root():
    """Anmeldungen gehören dem Windows-Benutzer, nicht dem (weitergebbaren) JARVIS-Ordner."""
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    return Path(base) / "JARVIS" / "Konten" if base else TOOLS / "Konten"


def launcher(name):
    """Startbefehl: eigene .exe direkt starten, JavaScript-Dateien über das mitgelieferte Node.js."""
    program = entry(name)
    if program is None:
        return None
    if program.suffix.lower() in {".exe", ".cmd", ".bat"}:
        return [str(program)]
    return [str(NODE), str(program)]


def home(name):
    folder = account_root() / BUILDERS[name]["home"]
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def environment(name):
    env = dict(os.environ)
    env[BUILDERS[name]["home_env"]] = str(home(name))
    env["PATH"] = str(NODE_DIR) + os.pathsep + env.get("PATH", "")
    env["DISABLE_AUTOUPDATER"] = "1"
    env["CI"] = env.get("CI", "")
    return env


def logged_in(name):
    return (home(name) / BUILDERS[name]["auth"]).is_file()


def status():
    result = {"node": NODE.is_file() and NPM.is_file()}
    for name, info in BUILDERS.items():
        installed = entry(name) is not None
        result[name] = {"label": info["label"], "installed": installed, "logged_in": installed and logged_in(name)}
    return result


def logout(name):
    """Meldet ab: Die gespeicherte Anmeldung dieses Windows-Benutzers wird gelöscht."""
    if name not in BUILDERS:
        raise ValueError("Unbekannter Baumeister.")
    (home(name) / BUILDERS[name]["auth"]).unlink(missing_ok=True)
    return status()


def ready(name):
    return name in BUILDERS and entry(name) is not None and logged_in(name)


def install(name):
    if name not in BUILDERS:
        raise ValueError("Unbekannter Baumeister.")
    if not (NODE.is_file() and NPM.is_file()):
        raise ValueError("Das mitgelieferte Node.js fehlt in jarvis_hud\\Node.")
    TOOLS.mkdir(parents=True, exist_ok=True)
    package_json = TOOLS / "package.json"
    if not package_json.is_file():
        package_json.write_text('{"name": "jarvis-tools", "private": true}\n', encoding="utf-8")
    result = subprocess.run([str(NODE), str(NPM), "install", "--prefix", str(TOOLS), "--no-audit", "--no-fund",
                             BUILDERS[name]["package"] + "@latest"], cwd=TOOLS, env=environment(name), capture_output=True,
                            stdin=subprocess.DEVNULL, timeout=900, creationflags=NO_WINDOW)
    if result.returncode or entry(name) is None:
        tail = (result.stdout + result.stderr).decode("utf-8", errors="replace")[-900:]
        raise ValueError(f"Installation von {label(name)} fehlgeschlagen. {tail}")
    return status()


def login(name):
    """Öffnet ein Konsolenfenster für die Anmeldung mit dem eigenen Abo (Browser-Login)."""
    program = entry(name)
    if program is None:
        raise ValueError(f"{label(name)} ist noch nicht installiert.")
    script = home(name) / f"anmelden-{name}.bat"
    info = BUILDERS[name]
    lines = [
        "@echo off", "chcp 65001 >nul", f"title JARVIS - {info['label']} anmelden",
        f'set "{info["home_env"]}={home(name)}"', f'set "PATH={NODE_DIR};%PATH%"', "echo.",
        f"echo  {info['label']} mit deinem Abo anmelden.",
        "echo  Folge den Schritten, der Browser oeffnet sich zur Anmeldung.",
        "echo  Wenn die Anmeldung fertig ist, dieses Fenster einfach schliessen." if name == "codex"
        else "echo  Nach der Anmeldung mit /exit beenden und das Fenster schliessen.",
        "echo.", (" ".join(f'"{part}"' for part in launcher(name)) + " " + info["login_args"]).rstrip(),
    ]
    script.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    subprocess.Popen(["cmd.exe", "/k", str(script)], cwd=str(TOOLS), env=environment(name), creationflags=NEW_CONSOLE)
    return True


def _copy_workspace(stage):
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", "dist", ".jarvis-stage-*")
    shutil.copytree(ROOT / "backend", stage / "backend", ignore=ignore)
    shutil.copytree(ROOT / "frontend/src", stage / "frontend/src", ignore=ignore)
    for name in ("package.json", "index.html", "vite.config.js"):
        if (ROOT / "frontend" / name).is_file():
            shutil.copy2(ROOT / "frontend" / name, stage / "frontend" / name)
    guide = ROOT / "AGENTS.md"
    if guide.is_file():
        shutil.copy2(guide, stage / "AGENTS.md")
        shutil.copy2(guide, stage / "CLAUDE.md")


def _sources(base):
    found = {}
    for folder in (base / "backend", base / "frontend/src"):
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if path.is_file() and path.suffix in SOURCE_SUFFIXES and "__pycache__" not in path.parts:
                found[path.relative_to(base)] = path
    return found


def prompt(description, contract):
    return (
        "Du arbeitest an JARVIS, einem lokalen Windows-Assistenten (Python-Backend in backend/, React-Oberfläche in "
        "frontend/src/, Hinweise in AGENTS.md).\n\n"
        f"Auftrag des Nutzers: {description}\n\n"
        "Regeln:\n"
        "- Ändere oder erstelle nur Dateien unter backend/ (.py) und frontend/src/ (.js, .jsx, .css).\n"
        "- Keine Pakete installieren, keine Programme ausführen, nichts löschen, keine Zugangsdaten anlegen.\n"
        "- Oberflächentexte auf Deutsch, das JARVIS-Design (dunkel, Cyan und Gold) beibehalten, nichts darf aus dem Fenster ragen.\n"
        "- Bevorzugt: Ein neuer gesprochener oder getippter Befehl wird EINE neue Datei backend/skills/befehle/<kurzer_name>.py "
        f"nach diesem Vertrag (wird automatisch geladen): {contract} Solche Befehle dürfen bei Bedarf urllib aus der "
        "Standardbibliothek für Internetabfragen nutzen.\n"
        "- Halte die Änderung so klein wie möglich und lauffähig.\n"
        "Schreibe am Ende auf Deutsch in ein bis drei Sätzen, was du geändert hast."
    )


async def build(session, name, description, contract, progress):
    """Lässt Claude Code oder Codex in einer Arbeitskopie bauen. Gibt (Änderungen, Zusammenfassung) zurück."""
    program = entry(name)
    if program is None:
        raise ValueError(f"{label(name)} ist noch nicht installiert. Werkstatt › Baumeister › Installieren.")
    if not logged_in(name):
        raise ValueError(f"{label(name)} ist noch nicht angemeldet. Werkstatt › Baumeister › Anmelden.")
    WORK.mkdir(parents=True, exist_ok=True)
    for old in WORK.iterdir():
        if old.is_dir() and time.time() - old.stat().st_mtime > 86400:
            shutil.rmtree(old, ignore_errors=True)
    stage = WORK / uuid4().hex[:12]
    await asyncio.to_thread(_copy_workspace, stage)
    try:
        before = await asyncio.to_thread(lambda: {path: file.read_bytes() for path, file in _sources(stage).items()})
        text = prompt(description, contract)
        base = launcher(name)
        if name == "claude":
            args = [*base, "-p", text, "--permission-mode", "acceptEdits",
                    "--allowedTools", "Read,Edit,MultiEdit,Write,Glob,Grep,LS",
                    "--disallowedTools", "Bash,WebFetch,WebSearch"]
        else:
            args = [*base, "exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "-C", str(stage), text]
        process = await asyncio.create_subprocess_exec(*args, cwd=str(stage), env=environment(name), stdin=asyncio.subprocess.DEVNULL,
                                                       stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                       creationflags=NO_WINDOW)
        started = time.monotonic()
        output = bytearray()

        async def read():
            while chunk := await process.stdout.read(4096):
                output.extend(chunk)
                del output[:-60000]

        reader = asyncio.create_task(read())
        try:
            while True:
                try:
                    await asyncio.wait_for(asyncio.shield(process.wait()), 30)
                    break
                except asyncio.TimeoutError:
                    minutes = int((time.monotonic() - started) // 60)
                    await progress(f"{label(name)} arbeitet … {minutes} Min." if minutes else f"{label(name)} arbeitet …")
                    if time.monotonic() - started > BUILD_TIMEOUT:
                        process.kill()
                        raise ValueError(f"{label(name)} hat nach 20 Minuten nicht fertig gebaut. Auftrag abgebrochen.")
        except asyncio.CancelledError:
            process.kill()
            raise
        finally:
            await asyncio.gather(reader, return_exceptions=True)
        summary = output.decode("utf-8", errors="replace").strip()
        if process.returncode:
            raise ValueError(f"{label(name)} meldet einen Fehler: {summary[-700:]}")
        after = await asyncio.to_thread(_sources, stage)
        patch = {}
        for path, file in after.items():
            data = file.read_bytes()
            if before.get(path) != data:
                patch[path] = data.decode("utf-8")
        return patch, summary[-1200:]
    finally:
        await asyncio.to_thread(shutil.rmtree, stage, True)


ASK_TIMEOUT = 240
ASK_SYSTEM = (
    "Du bist J.A.R.V.I.S., der persönliche Assistent des Nutzers. Antworte auf Deutsch (Englisch nur, wenn der Nutzer Englisch "
    "schreibt), sprich ihn mit Sir an, höflich, präzise und gelegentlich trocken-britisch. Antworte in natürlicher Sprache ohne "
    "Markdown-Überschriften, so dass es sich auch gut vorlesen lässt. Halte dich kurz, außer es wird ausdrücklich mehr verlangt. "
    "Du steuerst hier keinen Computer und führst keine Aktionen aus; du beantwortest nur Fragen."
)


async def ask(name, question, history=(), length=""):
    """Eine einzelne Frage mit dem Abo beantworten lassen (Claude Code oder Codex), ohne Zugriff auf JARVIS-Dateien."""
    base = launcher(name)
    if base is None:
        raise ValueError(f"{label(name)} ist noch nicht installiert. Werkstatt › Baumeister › Einrichten.")
    if not logged_in(name):
        raise ValueError(f"{label(name)} ist noch nicht angemeldet. Werkstatt › Baumeister › Anmelden.")
    folder = WORK / "fragen"
    folder.mkdir(parents=True, exist_ok=True)
    context = "\n".join(f"{'Nutzer' if role == 'user' else 'JARVIS'}: {text}" for role, text in list(history)[-6:])
    text = (f"Bisheriges Gespräch:\n{context}\n\n" if context else "") + f"Frage des Nutzers: {question}"
    if length:
        text += f"\n\n{length}"
    answer_file = folder / f"antwort-{uuid4().hex[:8]}.txt"
    if name == "claude":
        args = [*base, "-p", text, "--append-system-prompt", ASK_SYSTEM, "--output-format", "text",
                "--allowedTools", "WebSearch,WebFetch", "--disallowedTools", "Bash,Edit,MultiEdit,Write,Read,Glob,Grep,LS"]
    else:
        args = [*base, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-C", str(folder),
                "--output-last-message", str(answer_file), ASK_SYSTEM + "\n\n" + text]
    process = await asyncio.create_subprocess_exec(*args, cwd=str(folder), env=environment(name), stdin=asyncio.subprocess.DEVNULL,
                                                   stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=NO_WINDOW)
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), ASK_TIMEOUT)
    except asyncio.TimeoutError:
        process.kill()
        raise ValueError(f"{label(name)} hat nach vier Minuten nicht geantwortet.") from None
    except asyncio.CancelledError:
        process.kill()
        raise
    try:
        answer = answer_file.read_text(encoding="utf-8").strip() if answer_file.is_file() else ""
    finally:
        answer_file.unlink(missing_ok=True)
    answer = answer or stdout.decode("utf-8", errors="replace").strip()
    if process.returncode or not answer:
        problem = (stderr or stdout).decode("utf-8", errors="replace").strip()[-400:]
        raise ValueError(f"{label(name)} konnte nicht antworten. {problem}")
    return answer[:12000]
