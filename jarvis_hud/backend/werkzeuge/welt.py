"""Welt: Karte, Navi (Route mit Kilometern und Fahrzeit), Live-Ebenen und Nachrichten.

Alle Abfragen laufen über Solaris (nicht direkt aus dem Fenster): so bleibt die Oberfläche streng abgeschottet,
und die Ergebnisse werden kurz zwischengespeichert. Genutzte freie Dienste:
  Orte suchen:     OpenStreetMap Nominatim (höchstens 1 Anfrage pro Sekunde)
  Route:           OSRM auf routing.openstreetmap.de (Auto, Fahrrad, zu Fuß)
  Kartenkacheln:   OpenStreetMap (dunkel eingefärbt in der Oberfläche); Satellit und Beschriftung: Esri World Imagery
                   (alles auf der Platte zwischengespeichert)
  Erdbeben:        USGS (letzte 24 Stunden, ab Stärke 2,5)
  Naturereignisse: NASA EONET (Brände, Vulkane, Stürme)
  Flugverkehr:     adsb.fi (Umkreis der Kartenmitte)
  Nachrichten:     tagesschau.de bzw. Google-News-Suche (RSS)
Die Dienste erfahren dabei deine IP-Adresse und was abgefragt wird – mehr nicht.
"""

import asyncio
import html
import math
import re
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode

from .speicher import lesen as _lesen, schreiben as _schreiben

KOPF = {"User-Agent": "Solaris-Assistent/2 (lokaler PC-Assistent; Welt-Seite)", "Accept-Language": "de"}
ARTEN = {"auto": "routed-car", "rad": "routed-bike", "fuss": "routed-foot"}
ART_NAME = {"auto": "Auto", "rad": "Fahrrad", "fuss": "zu Fuß"}
_SPEICHER = {}
_NOMINATIM_SPERRE = asyncio.Lock()
_NOMINATIM_LETZTE = 0.0
MAX_ANTWORT = 6_000_000


class WeltFehler(ValueError):
    pass


# ---------------------------------------------------------------- Netz
async def _holen_echt(url, *, art="json", zeit=15):
    import httpx

    async with httpx.AsyncClient(timeout=zeit, headers=KOPF, follow_redirects=True) as client:
        antwort = await client.get(url)
        if antwort.status_code == 429:
            raise WeltFehler("Der Dienst ist gerade überlastet. Bitte gleich noch einmal versuchen.")
        if antwort.status_code >= 400:
            raise WeltFehler(f"Der Dienst antwortet nicht richtig (Fehler {antwort.status_code}).")
        if len(antwort.content) > MAX_ANTWORT:
            raise WeltFehler("Die Antwort des Dienstes ist zu groß.")
        if art == "bytes":
            return antwort.content
        return antwort.json() if art == "json" else antwort.text


holen = _holen_echt  # Tests ersetzen das


async def _gemerkt(schluessel, sekunden, erzeugen):
    jetzt = time.monotonic()
    eintrag = _SPEICHER.get(schluessel)
    if eintrag and jetzt - eintrag[0] < sekunden:
        return eintrag[1]
    wert = await erzeugen()
    _SPEICHER[schluessel] = (jetzt, wert)
    if len(_SPEICHER) > 300:
        for alt in sorted(_SPEICHER, key=lambda k: _SPEICHER[k][0])[:100]:
            _SPEICHER.pop(alt, None)
    return wert


async def _netzfehler(arbeit):
    try:
        return await arbeit
    except WeltFehler:
        raise
    except Exception as fehler:
        name = type(fehler).__name__
        if "Timeout" in name:
            raise WeltFehler("Der Dienst hat zu lange gebraucht. Ist der PC online?") from None
        if "Connect" in name or "Network" in name or isinstance(fehler, OSError):
            raise WeltFehler("Keine Verbindung zum Dienst. Ist der PC online?") from None
        raise WeltFehler(f"Abfrage fehlgeschlagen ({name}).") from None


# ---------------------------------------------------------------- Hilfen
def km_zwischen(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def strecke_text(meter):
    meter = float(meter or 0)
    if meter < 1000:
        return f"{int(round(meter / 10) * 10)} m"
    km = meter / 1000
    return (f"{km:.1f}" if km < 100 else f"{km:.0f}").replace(".", ",") + " km"


def dauer_text(sekunden):
    minuten = int(round(float(sekunden or 0) / 60))
    if minuten < 1:
        return "unter 1 Min."
    stunden, minuten = divmod(minuten, 60)
    if stunden and minuten:
        return f"{stunden} Std. {minuten} Min."
    return f"{stunden} Std." if stunden else f"{minuten} Min."


_KOORD = re.compile(r"^\s*(-?\d{1,2}(?:[.,]\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:[.,]\d+)?)\s*$")


def als_koordinaten(text):
    treffer = _KOORD.match(str(text or ""))
    if not treffer:
        return None
    lat, lon = (float(teil.replace(",", ".")) for teil in treffer.groups())
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return {"name": f"{lat:.5f}, {lon:.5f}", "lat": lat, "lon": lon}
    return None


# ---------------------------------------------------------------- Orte suchen
async def orte(text, anzahl=5):
    text = str(text or "").strip()[:200]
    if len(text) < 2:
        raise WeltFehler("Bitte einen Ort oder eine Adresse eingeben.")
    if punkt := als_koordinaten(text):
        return [punkt]

    async def suchen():
        global _NOMINATIM_LETZTE
        async with _NOMINATIM_SPERRE:  # Regel des Dienstes: höchstens eine Anfrage pro Sekunde
            warten = 1.05 - (time.monotonic() - _NOMINATIM_LETZTE)
            if warten > 0:
                await asyncio.sleep(warten)
            try:
                daten = await _netzfehler(holen("https://nominatim.openstreetmap.org/search?" + urlencode(
                    {"q": text, "format": "jsonv2", "limit": max(1, min(8, anzahl)), "accept-language": "de"})))
            finally:
                _NOMINATIM_LETZTE = time.monotonic()
        ergebnis = []
        for item in daten if isinstance(daten, list) else []:
            try:
                ergebnis.append({"name": str(item.get("display_name") or text)[:160], "lat": float(item["lat"]), "lon": float(item["lon"])})
            except (KeyError, TypeError, ValueError):
                continue
        return ergebnis

    gefunden = await _gemerkt(("ort", text.casefold()), 24 * 3600, suchen)
    if not gefunden:
        raise WeltFehler(f"„{text}“ habe ich auf der Karte nicht gefunden.")
    return gefunden


async def ort(text):
    if isinstance(text, dict) and "lat" in text and "lon" in text:
        lat, lon = float(text["lat"]), float(text["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise WeltFehler("Ungültige Koordinaten.")
        return {"name": str(text.get("name") or f"{lat:.5f}, {lon:.5f}")[:160], "lat": lat, "lon": lon}
    return (await orte(text, 1))[0]


# ---------------------------------------------------------------- Route
_RICHTUNG = {"left": "links", "right": "rechts", "slight left": "leicht links", "slight right": "leicht rechts",
             "sharp left": "scharf links", "sharp right": "scharf rechts", "straight": "geradeaus", "uturn": "wenden"}


def anweisung(schritt):
    """OSRM-Schritt → deutsche Fahranweisung."""
    m = schritt.get("maneuver") or {}
    typ, mod = m.get("type", ""), m.get("modifier", "")
    name = schritt.get("name") or schritt.get("ref") or ""
    auf = f" auf {name}" if name else ""
    richtung = _RICHTUNG.get(mod, "")
    if typ == "depart":
        return f"Losfahren{auf}" if name else "Losfahren"
    if typ == "arrive":
        return "Ziel erreicht" + (" (links)" if mod == "left" else " (rechts)" if mod == "right" else "")
    if typ in ("roundabout", "rotary", "roundabout turn"):
        ausfahrt = m.get("exit")
        return (f"Im Kreisverkehr die {ausfahrt}. Ausfahrt nehmen" if ausfahrt else "In den Kreisverkehr fahren") + auf
    if typ in ("exit roundabout", "exit rotary"):
        return f"Kreisverkehr verlassen{auf}"
    if mod == "uturn":
        return f"Wenden{auf}"
    if typ == "turn":
        return f"{richtung.capitalize() or 'Abbiegen'} abbiegen{auf}" if richtung != "geradeaus" else f"Geradeaus weiter{auf}"
    if typ == "new name":
        return f"Weiter{auf}"
    if typ == "continue":
        return f"{'Geradeaus' if richtung in ('', 'geradeaus') else richtung.capitalize() + ' halten und'} weiter{auf}"
    if typ == "merge":
        return f"Einfädeln{auf}"
    if typ == "on ramp":
        return f"Auffahrt {richtung} nehmen{auf}".replace("  ", " ")
    if typ == "off ramp":
        return f"Ausfahrt {richtung} nehmen{auf}".replace("  ", " ")
    if typ == "fork":
        return f"An der Gabelung {richtung or 'weiter'} halten{auf}"
    if typ == "end of road":
        return f"Am Ende der Straße {richtung or 'abbiegen'}{' abbiegen' if richtung and richtung != 'geradeaus' else ''}{auf}"
    return f"{richtung.capitalize() or 'Weiter'}{auf}"


async def route(start, ziel, art="auto"):
    if art not in ARTEN:
        art = "auto"
    a, b = await ort(start), await ort(ziel)
    if km_zwischen(a["lat"], a["lon"], b["lat"], b["lon"]) < 0.01:
        raise WeltFehler("Start und Ziel sind derselbe Ort.")
    url = (f"https://routing.openstreetmap.de/{ARTEN[art]}/route/v1/driving/"
           f"{a['lon']:.6f},{a['lat']:.6f};{b['lon']:.6f},{b['lat']:.6f}?overview=full&geometries=geojson&steps=true")

    async def berechnen():
        return await _netzfehler(holen(url, zeit=25))

    daten = await _gemerkt(("route", url), 600, berechnen)
    if not isinstance(daten, dict) or daten.get("code") != "Ok" or not daten.get("routes"):
        raise WeltFehler("Zwischen diesen Orten habe ich keine Route gefunden.")
    r = daten["routes"][0]
    linie = [[round(p[1], 6), round(p[0], 6)] for p in (r.get("geometry") or {}).get("coordinates", [])]
    if len(linie) > 6000:  # sehr lange Strecken ausdünnen – die Karte bleibt flüssig
        schritt = math.ceil(len(linie) / 6000)
        linie = linie[::schritt] + [linie[-1]]
    schritte = []
    for leg in r.get("legs", []):
        for s in leg.get("steps", []):
            punkt = (s.get("maneuver") or {}).get("location") or [None, None]
            schritte.append({"text": anweisung(s), "strecke": strecke_text(s.get("distance", 0)), "meter": round(s.get("distance", 0)),
                             "lat": punkt[1], "lon": punkt[0]})
    meter, sekunden = float(r.get("distance") or 0), float(r.get("duration") or 0)
    return {"zeit": time.time(), "start": a, "ziel": b, "art": art, "art_name": ART_NAME[art], "meter": round(meter), "sekunden": round(sekunden),
            "strecke": strecke_text(meter), "dauer": dauer_text(sekunden),
            "ankunft": time.strftime("%H:%M", time.localtime(time.time() + sekunden)),
            "luftlinie": strecke_text(km_zwischen(a["lat"], a["lon"], b["lat"], b["lon"]) * 1000),
            "linie": linie, "schritte": schritte[:400]}


def routen_satz(r):
    return (f"Von {r['start']['name'].split(',')[0]} nach {r['ziel']['name'].split(',')[0]} sind es {r['strecke']} "
            f"({r['art_name']}), etwa {r['dauer']}. Ankunft gegen {r['ankunft']} Uhr.")


_ROUTE_BEFEHL = re.compile(
    r"^(?:(?:hey|hallo|ok)\s+)?(?:[a-zäöüß][\w.\-]{1,23}[,\s]+)?(?:bitte\s+)?"
    r"(?:(?:zeig(?:e)?|berechne|such(?:e)?|plane?)\s+(?:mir\s+)?(?:die\s+|den\s+|eine\s+|einen\s+)?(?:route|strecke|weg|navi(?:gation)?)|"
    r"route|navi(?:gation)?|wie\s+weit\s+ist\s+es|wie\s+lange\s+(?:fahre|brauche)\s+ich)\s+"
    r"von\s+(?P<start>.+?)\s+(?:nach|zu|zum|zur|bis)\s+(?P<ziel>.+?)"
    r"(?P<art>\s+(?:mit\s+dem\s+(?:auto|fahrrad|rad)|zu\s+fu(?:ß|ss)|per\s+rad))?\s*[?.!]*$", re.I)


def routen_befehl(text):
    """„Route von Berlin nach Hamburg“ → (start, ziel, art) oder None."""
    treffer = _ROUTE_BEFEHL.match(str(text or "").strip())
    if not treffer:
        return None
    art_text = (treffer.group("art") or "").lower()
    art = "rad" if "rad" in art_text else "fuss" if "fu" in art_text else "auto"
    return treffer.group("start").strip(" ,"), treffer.group("ziel").strip(" ,"), art


# ---------------------------------------------------------------- Live-Ebenen
async def erdbeben():
    async def laden():
        daten = await _netzfehler(holen("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"))
        punkte = []
        for f in (daten or {}).get("features", [])[:600]:
            try:
                lon, lat = f["geometry"]["coordinates"][:2]
                p = f.get("properties") or {}
                punkte.append({"lat": lat, "lon": lon, "staerke": round(float(p.get("mag") or 0), 1), "ort": str(p.get("place") or "")[:120],
                               "zeit": int((p.get("time") or 0) / 1000)})
            except (KeyError, TypeError, ValueError):
                continue
        punkte.sort(key=lambda p: -p["staerke"])
        stark = [p for p in punkte if p["staerke"] >= 5]
        satz = f"In den letzten 24 Stunden gab es {len(punkte)} Erdbeben ab Stärke 2,5"
        satz += f", davon {len(stark)} ab Stärke 5." if stark else "."
        if punkte:
            satz += f" Das stärkste: {str(punkte[0]['staerke']).replace('.', ',')} – {punkte[0]['ort']}."
        return {"punkte": punkte, "satz": satz + " Quelle: USGS."}
    return await _gemerkt("erdbeben", 300, laden)


_EONET_ART = {"wildfires": "Brand", "volcanoes": "Vulkan", "severeStorms": "Sturm"}


async def ereignisse():
    async def laden():
        daten = await _netzfehler(holen("https://eonet.gsfc.nasa.gov/api/v3/events?status=open&days=20&limit=300"
                                        "&category=wildfires,volcanoes,severeStorms", zeit=20))
        punkte = []
        for e in (daten or {}).get("events", []):
            kategorie = ((e.get("categories") or [{}])[0]).get("id", "")
            geo = (e.get("geometry") or [])[-1:] or []
            for g in geo:
                koord = g.get("coordinates")
                if g.get("type") != "Point" or not isinstance(koord, list) or len(koord) < 2:
                    continue
                punkte.append({"lat": koord[1], "lon": koord[0], "art": _EONET_ART.get(kategorie, "Ereignis"),
                               "titel": str(e.get("title") or "")[:120], "zeit": str(g.get("date") or "")[:10]})
        zaehlen = {name: sum(p["art"] == name for p in punkte) for name in ("Brand", "Vulkan", "Sturm")}
        satz = "Aktuell offen: " + ", ".join(f"{anzahl} × {name}" for name, anzahl in zaehlen.items() if anzahl) + ". Quelle: NASA EONET."
        return {"punkte": punkte, "satz": satz if punkte else "Gerade keine gemeldeten Ereignisse. Quelle: NASA EONET."}
    return await _gemerkt("ereignisse", 1800, laden)


async def flugzeuge(lat, lon, umkreis_km=150):
    lat, lon = max(-85.0, min(85.0, float(lat))), ((float(lon) + 180) % 360) - 180
    seemeilen = max(10, min(250, int(float(umkreis_km) / 1.852)))

    async def laden():
        daten = await _netzfehler(holen(f"https://opendata.adsb.fi/api/v2/lat/{lat:.3f}/lon/{lon:.3f}/dist/{seemeilen}"))
        punkte = []
        for a in ((daten or {}).get("aircraft") or (daten or {}).get("ac") or [])[:500]:
            try:
                if a.get("lat") is None or a.get("lon") is None:
                    continue
                hoehe = a.get("alt_baro")
                punkte.append({"lat": float(a["lat"]), "lon": float(a["lon"]), "kennung": str(a.get("flight") or a.get("r") or a.get("hex") or "").strip()[:12],
                               "hoehe": int(hoehe * 0.3048) if isinstance(hoehe, (int, float)) else None,
                               "kurs": float(a.get("track") or 0), "typ": str(a.get("t") or "")[:8]})
            except (TypeError, ValueError):
                continue
        satz = f"{len(punkte)} Flugzeuge im Umkreis von {int(seemeilen * 1.852)} km um die Kartenmitte. Quelle: adsb.fi."
        return {"punkte": punkte, "satz": satz}
    return await _gemerkt(("flug", round(lat, 1), round(lon, 1), seemeilen), 20, laden)


# ---------------------------------------------------------------- Nachrichten
def _ohne_html(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))).strip()


def feed_lesen(roh, quelle):
    try:
        wurzel = ET.fromstring(roh.encode("utf-8") if isinstance(roh, str) else roh)
    except ET.ParseError:
        return []
    eintraege = []
    for item in wurzel.iter():
        tag = item.tag.rsplit("}", 1)[-1]
        if tag not in ("item", "entry"):
            continue
        werte = {}
        for kind in item:
            name = kind.tag.rsplit("}", 1)[-1]
            if name == "link" and kind.get("href"):
                werte.setdefault("link", kind.get("href"))
            elif kind.text:
                werte.setdefault(name, kind.text)
        titel = _ohne_html(werte.get("title"))
        link = str(werte.get("link") or "").strip()
        if not titel or not link.startswith(("https://", "http://")):
            continue
        zeit = None
        for feld in ("pubDate", "published", "updated"):
            if werte.get(feld):
                try:
                    zeit = int(parsedate_to_datetime(werte[feld]).timestamp())
                except (TypeError, ValueError):
                    try:
                        from datetime import datetime
                        zeit = int(datetime.fromisoformat(werte[feld].replace("Z", "+00:00")).timestamp())
                    except ValueError:
                        zeit = None
                break
        eigene_quelle = _ohne_html(werte.get("source")) or quelle
        if quelle == "Google News" and " - " in titel:  # „Titel - Zeitung“
            titel, eigene_quelle = titel.rsplit(" - ", 1)
        eintraege.append({"titel": titel[:220], "link": link[:600], "quelle": eigene_quelle[:60], "zeit": zeit,
                          "text": _ohne_html(werte.get("description") or werte.get("summary"))[:300]})
    return eintraege


async def nachrichten(thema="", anzahl=15):
    thema = str(thema or "").strip()[:100]
    if thema:
        url = "https://news.google.com/rss/search?" + urlencode({"q": thema, "hl": "de", "gl": "DE", "ceid": "DE:de"})
        quelle = "Google News"
    else:
        url, quelle = "https://www.tagesschau.de/index~rss2.xml", "Tagesschau"

    async def laden():
        return feed_lesen(await _netzfehler(holen(url, art="text")), quelle)[:max(1, min(30, anzahl))]
    return {"thema": thema, "eintraege": await _gemerkt(("news", url), 600, laden)}


# ---------------------------------------------------------------- Kartenkacheln (über Solaris, mit Plattenspeicher)
KACHEL_QUELLEN = {
    "karte": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "satellit": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "beschriftung": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
}


def kachel_pfad(ordner, z, x, y, art="karte"):
    z, x, y = int(z), int(x), int(y)
    if art not in KACHEL_QUELLEN or not (0 <= z <= 19 and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise WeltFehler("Ungültige Kachel.")
    unterordner = Path(ordner) if art == "karte" else Path(ordner).parent / f"welt_kacheln_{art}"
    return unterordner / str(z) / str(x) / f"{y}.bild"


def bildart(daten):
    if daten.startswith(b"\x89PNG"):
        return "image/png"
    if daten.startswith(b"\xff\xd8"):
        return "image/jpeg"
    return None


_ALT_GELOESCHT = False
_NEUE_KACHELN = 0


async def kachel(ordner, z, x, y, art="karte"):
    """Kachel holen (Platte, sonst Dienst). Rückgabe: (Bytes, Bildtyp)."""
    global _ALT_GELOESCHT, _NEUE_KACHELN
    ordner = Path(ordner)
    if not _ALT_GELOESCHT:  # früherer Zwischenspeicher (anderer Kartendienst) – nur Solaris-eigene Kacheln
        _ALT_GELOESCHT = True
        alt = ordner.parent / "welt_kacheln"
        if alt != ordner and alt.is_dir():
            import shutil
            await asyncio.to_thread(shutil.rmtree, alt, True)
    pfad = kachel_pfad(ordner, z, x, y, art)
    if pfad.is_file() and time.time() - pfad.stat().st_mtime < 30 * 86400:
        daten = await asyncio.to_thread(pfad.read_bytes)
        if bildart(daten):
            return daten, bildart(daten)
    url = KACHEL_QUELLEN[art].format(z=int(z), x=int(x), y=int(y))
    daten = await _netzfehler(holen(url, art="bytes", zeit=12))
    if not bildart(daten):
        raise WeltFehler("Kachel ist kein Bild.")

    def speichern():
        pfad.parent.mkdir(parents=True, exist_ok=True)
        zwischen = pfad.with_suffix(".tmp")
        zwischen.write_bytes(daten)
        zwischen.replace(pfad)
    try:
        await asyncio.to_thread(speichern)
    except OSError:
        pass
    _NEUE_KACHELN += 1
    if _NEUE_KACHELN % 500 == 0:  # Plattenplatz begrenzen
        await asyncio.to_thread(kacheln_aufraeumen, pfad.parents[2])
    return daten, bildart(daten)


def kacheln_aufraeumen(ordner, grenze_mb=300):
    """Plattenspeicher der Kacheln begrenzen (älteste zuerst löschen)."""
    ordner = Path(ordner)
    if not ordner.is_dir():
        return 0
    dateien = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in ordner.rglob("*.bild")), key=lambda t: t[0])
    gesamt, entfernt = sum(t[1] for t in dateien), 0
    for _, groesse, pfad in dateien:
        if gesamt <= grenze_mb * 1024 * 1024:
            break
        try:
            pfad.unlink()
            gesamt -= groesse
            entfernt += 1
        except OSError:
            pass
    return entfernt


# ---------------------------------------------------------------- Reisekosten: Sprit, Zug, Unterkunft
# Sprit: bundesweite Durchschnittspreise (benzinpreis-aktuell.de, ohne Schlüssel, Daten der MTS-K).
# Zug: Verbindungen über db.transport.rest (ohne Schlüssel); Preise nur, wenn die Bahn sie mitliefert.
# Unterkünfte: Hotels/Pensionen aus OpenStreetMap (Overpass) – ohne Preise, die gibt es nirgends frei.

KRAFTSTOFFE = {"super": "Super E5", "e10": "Super E10", "diesel": "Diesel", "strom": "Strom"}
EINSTELLUNGEN = {"zuhause": None, "kraftstoff": "super", "verbrauch": 7.0, "strompreis": 0.40, "personen": 1,
                 "rueckfahrt": True, "naechte": 0, "preis_nacht": 90.0, "zug_preis_km": 0.20}


def _zahl_in(wert, standard, unten, oben, ganz=False):
    try:
        zahl = float(str(wert).replace(",", "."))
    except (TypeError, ValueError):
        return standard
    if math.isnan(zahl):
        return standard
    zahl = max(unten, min(oben, zahl))
    return int(round(zahl)) if ganz else round(zahl, 3)


def einstellungen_pruefen(daten):
    daten = daten if isinstance(daten, dict) else {}
    e = dict(EINSTELLUNGEN)
    zuhause = daten.get("zuhause")
    if isinstance(zuhause, dict) and "lat" in zuhause and "lon" in zuhause:
        try:
            e["zuhause"] = {"name": str(zuhause.get("name") or "Zuhause")[:160], "lat": float(zuhause["lat"]), "lon": float(zuhause["lon"])}
        except (TypeError, ValueError):
            pass
    elif isinstance(zuhause, str) and zuhause.strip():
        e["zuhause"] = zuhause.strip()[:160]
    e["kraftstoff"] = daten.get("kraftstoff") if daten.get("kraftstoff") in KRAFTSTOFFE else "super"
    e["verbrauch"] = _zahl_in(daten.get("verbrauch"), 7.0, 1, 60)
    e["strompreis"] = _zahl_in(daten.get("strompreis"), 0.40, 0.05, 2)
    e["personen"] = _zahl_in(daten.get("personen"), 1, 1, 9, ganz=True)
    e["rueckfahrt"] = bool(daten.get("rueckfahrt", True))
    e["naechte"] = _zahl_in(daten.get("naechte"), 0, 0, 30, ganz=True)
    e["preis_nacht"] = _zahl_in(daten.get("preis_nacht"), 90.0, 0, 2000)
    e["zug_preis_km"] = _zahl_in(daten.get("zug_preis_km"), 0.20, 0.02, 1)
    return e


def einstellungen():
    return einstellungen_pruefen(_lesen("welt.json", {}))


def einstellungen_speichern(daten):
    e = einstellungen_pruefen({**einstellungen(), **(daten if isinstance(daten, dict) else {})})
    _schreiben("welt.json", e)
    return e


async def spritpreise():
    async def laden():
        d = await _netzfehler(holen("https://www.benzinpreis-aktuell.de/api.v2.php?data=nationwide"))
        preise = {}
        for feld in ("super", "e10", "diesel"):
            try:
                wert = float(str((d or {}).get(feld)).replace(",", "."))
            except (TypeError, ValueError):
                continue
            if 0.5 < wert < 5:
                preise[feld] = round(wert, 3)
        if not preise:
            raise WeltFehler("Die Spritpreise konnten gerade nicht gelesen werden.")
        return {"preise": preise, "stand": str((d or {}).get("date") or "")[:19], "quelle": "Bundesdurchschnitt, benzinpreis-aktuell.de (Daten der MTS-K)"}
    return await _gemerkt("sprit", 600, laden)


def euro(betrag):
    return f"{betrag:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def autokosten(meter, e, preise):
    """Spritkosten für die Strecke (einfach oder hin und zurück)."""
    km = meter / 1000 * (2 if e["rueckfahrt"] else 1)
    menge = km * e["verbrauch"] / 100
    if e["kraftstoff"] == "strom":
        preis, einheit = e["strompreis"], "kWh"
    else:
        preis, einheit = (preise or {}).get(e["kraftstoff"]), "l"
        if preis is None:
            return None
    return {"km": round(km, 1), "menge": round(menge, 1), "einheit": einheit, "preis": preis, "kosten": round(menge * preis, 2),
            "kraftstoff": KRAFTSTOFFE[e["kraftstoff"]]}


def reisekosten(meter, e, preise, zugpreis=None):
    """Alles zusammen: Auto (Sprit, egal wie viele mitfahren) oder Zug (pro Person), plus Unterkunft."""
    auto = autokosten(meter, e, preise)
    p = e["personen"]
    unterkunft = round(e["naechte"] * e["preis_nacht"], 2)
    if zugpreis is not None:
        zug_einzeln, zug_art = float(zugpreis), "Preis der Bahn (ca.)"
    else:
        zug_einzeln, zug_art = round(meter / 1000 * e["zug_preis_km"], 2), f"geschätzt mit {euro(e['zug_preis_km'])}/km"
    zug = round(zug_einzeln * p * (2 if e["rueckfahrt"] else 1), 2)
    ergebnis = {"personen": p, "rueckfahrt": e["rueckfahrt"], "naechte": e["naechte"], "unterkunft": unterkunft,
                "zug": {"kosten": zug, "einzeln": zug_einzeln, "art": zug_art, "gesamt": round(zug + unterkunft, 2),
                        "pro_person": round((zug + unterkunft) / p, 2)}}
    if auto:
        gesamt = round(auto["kosten"] + unterkunft, 2)
        ergebnis["auto"] = {**auto, "gesamt": gesamt, "pro_person": round(gesamt / p, 2)}
    return ergebnis


async def zug(start, ziel):
    """Zugverbindungen (nächste Abfahrten) mit Preis, wenn die Bahn ihn mitliefert."""
    a, b = await ort(start), await ort(ziel)

    async def bahnhof(punkt):
        d = await _netzfehler(holen("https://v6.db.transport.rest/locations/nearby?" + urlencode(
            {"latitude": f"{punkt['lat']:.5f}", "longitude": f"{punkt['lon']:.5f}", "results": 1, "distance": 15000}), zeit=20))
        if not isinstance(d, list) or not d:
            raise WeltFehler(f"In der Nähe von {kurz_ort(punkt)} habe ich keinen Bahnhof gefunden.")
        return d[0]

    async def laden():
        try:
            von, nach = await bahnhof(a), await bahnhof(b)
            d = await _netzfehler(holen("https://v6.db.transport.rest/journeys?" + urlencode(
                {"from": von["id"], "to": nach["id"], "results": 4, "stopovers": "false", "remarks": "false"}), zeit=30))
        except WeltFehler as fehler:
            if "keinen Bahnhof" in str(fehler):
                raise
            raise WeltFehler("Die freie Bahn-Auskunft (db.transport.rest) ist gerade nicht erreichbar. "
                             "Der Zugpreis bleibt geschätzt – Verbindungen und echte Preise gibt es direkt auf bahn.de.") from None
        fahrten = []
        for j in (d or {}).get("journeys", [])[:4]:
            beine = [leg for leg in j.get("legs", []) if not leg.get("walking")]
            if not beine:
                continue
            preis = (j.get("price") or {}).get("amount")
            fahrten.append({
                "ab": beine[0].get("departure") or beine[0].get("plannedDeparture"),
                "an": beine[-1].get("arrival") or beine[-1].get("plannedArrival"),
                "umstiege": len(beine) - 1,
                "zuege": [((leg.get("line") or {}).get("name") or "Zug")[:20] for leg in beine][:6],
                "preis": round(float(preis), 2) if isinstance(preis, (int, float)) else None})
        return {"von": von.get("name"), "nach": nach.get("name"), "fahrten": fahrten,
                "link": bahn_link(von.get("name") or "", nach.get("name") or "")}
    return await _gemerkt(("zug", round(a["lat"], 3), round(a["lon"], 3), round(b["lat"], 3), round(b["lon"], 3)), 300, laden)


def bahn_link(von, nach):
    return "https://www.bahn.de/buchung/fahrplan/suche#" + urlencode({"sts": "true", "so": kurz_ort(von), "zo": kurz_ort(nach)})


def kurz_ort(punkt):
    return str(punkt.get("name") if isinstance(punkt, dict) else punkt).split(",")[0]


OVERPASS_SERVER = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
)


async def unterkuenfte(lat, lon, umkreis=3000):
    lat, lon = float(lat), float(lon)
    abfrage = (f'[out:json][timeout:20];nwr(around:{int(umkreis)},{lat:.5f},{lon:.5f})'
               f'["tourism"~"^(hotel|guest_house|hostel|motel|apartment|chalet)$"]["name"];out center 60;')

    async def laden():
        d, letzter = None, None
        for server in OVERPASS_SERVER:  # Der Hauptserver ist oft überlastet – dann den nächsten freien Spiegel nehmen
            try:
                d = await _netzfehler(holen(server + "?" + urlencode({"data": abfrage}), zeit=25))
                if isinstance(d, dict) and "elements" in d:
                    break
                d = None
            except WeltFehler as fehler:
                letzter = fehler
        if d is None:
            raise WeltFehler("Die OpenStreetMap-Server für Unterkünfte sind gerade überlastet. Bitte gleich noch einmal versuchen "
                             "oder direkt auf Booking.com schauen.") from letzter
        art_name = {"hotel": "Hotel", "guest_house": "Pension", "hostel": "Hostel", "motel": "Motel", "apartment": "Ferienwohnung", "chalet": "Ferienhaus"}
        liste = []
        for el in (d or {}).get("elements", []):
            t = el.get("tags") or {}
            p_lat = el.get("lat") or (el.get("center") or {}).get("lat")
            p_lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if p_lat is None or p_lon is None:
                continue
            webseite = str(t.get("website") or t.get("contact:website") or "")
            liste.append({"name": str(t.get("name"))[:80], "art": art_name.get(t.get("tourism"), "Unterkunft"), "sterne": str(t.get("stars") or "")[:3],
                          "lat": p_lat, "lon": p_lon, "webseite": webseite[:300] if webseite.startswith(("http://", "https://")) else "",
                          "km": round(km_zwischen(lat, lon, p_lat, p_lon), 1)})
        liste.sort(key=lambda u: u["km"])
        return liste[:40]
    return await _gemerkt(("unterkunft", round(lat, 3), round(lon, 3)), 3600, laden)


def booking_link(ziel_name, anreise=None, naechte=1, personen=1):
    from datetime import date, timedelta

    an = anreise or date.today() + timedelta(days=1)
    ab = an + timedelta(days=max(1, naechte))
    return "https://www.booking.com/searchresults.de.html?" + urlencode(
        {"ss": kurz_ort(ziel_name), "checkin": an.isoformat(), "checkout": ab.isoformat(), "group_adults": personen, "no_rooms": 1})


_KOSTEN_BEFEHL = re.compile(
    r"^(?:(?:hey|hallo|ok)\s+)?(?:[a-zäöüß][\w.\-]{1,23}[,\s]+)?(?:bitte\s+)?"
    r"(?:was\s+kostet|wie\s+teuer\s+ist|was\s+würde\s+.*?\s+kosten:?|berechne\s+(?:mir\s+)?die\s+kosten\s+für)\s+"
    r"(?:die|eine|meine)?\s*(?:fahrt|reise|tour|strecke)\s+"
    r"(?:von\s+(?P<start>.+?)\s+)?(?:nach|zu|zum|zur|bis)\s+(?P<ziel>.+?)"
    r"(?P<art>\s+(?:mit\s+dem\s+(?:auto|zug)|mit\s+der\s+bahn|per\s+bahn))?(?:\s+kosten)?\s*[?.!]*$", re.I)


def kosten_befehl(text):
    """„Was kostet die Fahrt nach Hamburg?“ → (start oder None, ziel, „auto“/„zug“/None)."""
    t = _KOSTEN_BEFEHL.match(str(text or "").strip())
    if not t:
        return None
    art = (t.group("art") or "").lower()
    return (t.group("start") or "").strip(" ,") or None, t.group("ziel").strip(" ,"), "zug" if ("zug" in art or "bahn" in art) else "auto" if "auto" in art else None


async def kosten_fuer(start, ziel, wunsch=None):
    """Für Sprache/Chat: Route + Kosten mit den gespeicherten Einstellungen. Rückgabe (route, kosten, satz)."""
    e = einstellungen()
    start = start or e["zuhause"]
    if not start:
        raise WeltFehler("Von wo aus? Sag z. B. „Was kostet die Fahrt von Köln nach Hamburg“ oder lege auf der Welt-Seite dein Zuhause fest.")
    strecke = await route(start, ziel, "auto")
    try:
        preise = (await spritpreise())["preise"]
    except WeltFehler:
        preise = {}
    zugpreis = None
    if wunsch == "zug":
        try:
            preise_bahn = [f["preis"] for f in (await asyncio.wait_for(zug(strecke["start"], strecke["ziel"]), 35))["fahrten"] if f["preis"]]
            zugpreis = min(preise_bahn) if preise_bahn else None
        except (WeltFehler, asyncio.TimeoutError):
            zugpreis = None
    k = reisekosten(strecke["meter"], e, preise, zugpreis)
    teile = []
    if k.get("auto") and wunsch != "zug":
        a = k["auto"]
        teile.append(f"Mit dem Auto ({'hin und zurück ' if e['rueckfahrt'] else ''}{strecke_text(a['km'] * 1000)}) kostet der Sprit "
                     f"ca. {euro(a['kosten'])} bei {str(e['verbrauch']).replace('.', ',')} {a['einheit']}/100 km und {euro(a['preis'])} pro {a['einheit']}")
    if wunsch == "zug" or not k.get("auto"):
        z = k["zug"]
        teile.append(f"Mit dem Zug ca. {euro(z['kosten'])} ({z['art']})")
    if k["naechte"]:
        teile.append(f"dazu {k['naechte']} {'Nacht' if k['naechte'] == 1 else 'Nächte'} Unterkunft für ca. {euro(k['unterkunft'])}")
    satz = (f"Nach {kurz_ort(strecke['ziel'])}: " + "; ".join(teile) + "." +
            (f" Pro Person ca. {euro((k['auto'] if k.get('auto') and wunsch != 'zug' else k['zug'])['pro_person'])}." if k["personen"] > 1 else ""))
    return strecke, k, satz
