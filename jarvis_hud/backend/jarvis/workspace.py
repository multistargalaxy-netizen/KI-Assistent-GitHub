"""Read existing local workspace items for the HUD without initializing the old UI."""

import json
import sqlite3
from contextlib import closing

from runtime_config import EDITION_ROOT


def library():
    root = EDITION_ROOT / "userdata"
    database = root / "db.sqlite"
    notes, templates = [], []
    warning = ""
    if database.is_file():
        try:
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                rows = db.execute(
                    "SELECT id, substr(title, 1, 120), substr(content, 1, 20000) FROM notepad "
                    "WHERE COALESCE(is_deleted, 0) = 0 AND length(trim(COALESCE(content, ''))) > 0 "
                    "ORDER BY updated_ts DESC LIMIT 30"
                )
                notes = [{"id": row[0], "title": row[1] or "Notiz", "text": row[2]} for row in rows]
        except sqlite3.Error:
            warning = "Vorhandene Notizen konnten nicht gelesen werden."
    for path in sorted((root / "presets").glob("*.json"))[:80]:
        if path.name.startswith("current."):
            continue
        try:
            if path.stat().st_size > 256_000 or not path.resolve().is_relative_to(root.resolve()):
                continue
            preset = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(preset, dict):
                continue
            title, prompt = preset.get("name"), preset.get("prompt")
            if isinstance(title, str) and isinstance(prompt, str) and title.strip() and prompt.strip():
                templates.append({"id": path.name, "title": title[:120], "text": prompt[:4000]})
        except (OSError, ValueError):
            continue
    return {"notes": notes, "templates": templates, "warning": warning}
