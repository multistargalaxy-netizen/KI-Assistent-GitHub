"""Notfall: letztes Selbst-Upgrade von JARVIS rückgängig machen – auch wenn JARVIS nicht mehr startet."""

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))


def main():
    print()
    print("  J.A.R.V.I.S. - Notfall-Rueckgaengig")
    print("  ===================================")
    print()
    try:
        from runtime_config import developer_mode
        if not developer_mode():
            print("  Das Git-Notfallwerkzeug gehört zur Entwickler-Version.")
            print("  Offizielle Updates lassen sich unter Einstellungen > Update zurücknehmen.")
            return 0
        from self_upgrade.evolution import LAST, undo
    except Exception as error:  # Sogar das Laden ist kaputt: klare Meldung statt Absturz
        print(f"  Die Upgrade-Werkzeuge konnten nicht geladen werden: {error}")
        return 1
    if not LAST.is_file():
        print("  Es gibt kein Upgrade, das rueckgaengig gemacht werden kann.")
        print("  (Entweder wurde noch nichts gebaut oder das letzte Upgrade ist schon zurueckgenommen.)")
        return 0
    try:
        state = json.loads(LAST.read_text(encoding="utf-8"))
        files = [name for name in state.get("files", {}) if not name.startswith("frontend/dist/assets/")]
    except Exception:
        files = []
    print("  Das letzte Upgrade hat diese Dateien geaendert:")
    for name in files[:30]:
        print(f"    - {name}")
    print()
    print("  Bitte JARVIS vorher schliessen.")
    answer = input("  Jetzt den Stand VOR diesem Upgrade wiederherstellen? (j/n): ").strip().lower()
    if answer not in {"j", "ja", "y", "yes"}:
        print("  Abgebrochen, nichts wurde geaendert.")
        return 0
    try:
        undo()
    except Exception as error:
        print()
        print(f"  Rueckgaengig machen nicht moeglich: {error}")
        print("  Es wurde nichts veraendert.")
        return 1
    print()
    print("  Erledigt. Der Stand vor dem letzten Upgrade ist wiederhergestellt.")
    print("  JARVIS kann jetzt wieder normal mit J.A.R.V.I.S..exe gestartet werden.")
    print("  Hinweis: Jeder Aufruf nimmt genau ein Upgrade zurueck - das zuletzt installierte.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
