BESCHREIBUNG = "Nennt die aktuelle Auslastung von CPU, Arbeitsspeicher und Grafikkarte"
MUSTER = r"\b(?:system)?auslastung\b|\b(?:cpu|prozessor|ram|arbeitsspeicher|gpu|grafikkarte|vram|grafikspeicher)\b"


def _zahl(wert, stellen=0):
    return f"{wert:.{stellen}f}".replace(".", ",")


def ausfuehren(text: str) -> str:
    import re
    # Dieselben Messwerte wie die Telemetrie-Anzeige im HUD (bereits geladenes Backend-Modul).
    from jarvis.telemetry import refresh_gpu, telemetry

    klein = text.lower()
    will_cpu = bool(re.search(r"\b(?:cpu|prozessor)\b", klein))
    will_ram = bool(re.search(r"\b(?:ram|arbeitsspeicher)\b", klein))
    will_gpu = bool(re.search(r"\b(?:gpu|grafikkarte|vram|grafikspeicher)\b", klein))
    if not (will_cpu or will_ram or will_gpu):
        will_cpu = will_ram = will_gpu = True

    try:
        refresh_gpu()
    except Exception:
        pass
    werte = telemetry()
    teile = []
    if will_cpu:
        teile.append(f"Prozessor bei {_zahl(werte['cpu'])} Prozent")
    if will_ram:
        ram = werte["ram"]
        teile.append(f"Arbeitsspeicher bei {_zahl(ram['percent'])} Prozent, "
                     f"{_zahl(ram['used_gib'], 1)} von {_zahl(ram['total_gib'], 1)} Gigabyte belegt")
    if will_gpu:
        gpus = werte.get("gpus") or []
        if not gpus:
            teile.append("für die Grafikkarte liegen gerade keine Messwerte vor")
        for gpu in gpus[:2]:
            satz = "Grafikkarte"
            if gpu.get("percent") is not None:
                satz += f" bei {_zahl(gpu['percent'])} Prozent"
            if gpu.get("used_mib") is not None:
                satz += f", Videospeicher {_zahl(gpu['used_mib'] / 1024, 1)}"
                if gpu.get("total_mib"):
                    satz += f" von {_zahl(gpu['total_mib'] / 1024, 1)}"
                satz += " Gigabyte"
            teile.append(satz)
    return "Sir, " + "; ".join(teile) + "."
