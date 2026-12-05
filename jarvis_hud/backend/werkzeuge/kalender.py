"""Kalender mit Tagesnotizen – zeigt auch geplante Aufgaben aus dem Zeitplaner."""

import re

from .speicher import in_papierkorb, lesen, schreiben


def monat(jahr_monat, geplante):
    if not re.fullmatch(r"\d{4}-\d{2}", str(jahr_monat or "")):
        raise ValueError("Ungültiger Monat.")
    notizen = {tag: text for tag, text in lesen("kalender.json", {}).items() if tag.startswith(jahr_monat)}
    termine = {}
    for item in geplante:
        tag = str(item.get("due") or "")[:10]
        if tag.startswith(jahr_monat):
            termine.setdefault(tag, []).append({"titel": item.get("title"), "zeit": str(item.get("due"))[11:16],
                                                "aktiv": item.get("enabled", True)})
    return {"monat": jahr_monat, "notizen": notizen, "termine": termine}


def notiz(tag, text):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(tag or "")):
        raise ValueError("Ungültiges Datum.")
    daten = lesen("kalender.json", {})
    text = str(text or "").strip()[:5000]
    if text:
        daten[tag] = text
    elif tag in daten:
        in_papierkorb("kalender", f"Notiz {tag}", {"tag": tag, "text": daten.pop(tag)})
    schreiben("kalender.json", daten)


def notizen_text(tage=14):
    from datetime import date, timedelta

    daten = lesen("kalender.json", {})
    heute = date.today()
    zeilen = [f"{(heute + timedelta(days=n)).isoformat()}: {daten[(heute + timedelta(days=n)).isoformat()]}"
              for n in range(-1, tage) if (heute + timedelta(days=n)).isoformat() in daten]
    return "\n".join(zeilen)
