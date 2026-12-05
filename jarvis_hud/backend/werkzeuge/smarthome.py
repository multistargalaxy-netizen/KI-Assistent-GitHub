"""Smart Home in Solaris: Lampen, Steckdosen und Schalter aller gängigen Systeme an einem Ort.

Lokal im Heimnetz: Home Assistant, Philips Hue, IKEA Dirigera, Shelly, Tasmota, WiZ, TP-Link Kasa/Tapo, FRITZ!DECT.
Über die Cloud des Herstellers: Govee, Tuya/Smart Life.
Jeder Anbieter hat eine kurze Zeitgrenze – ein nicht erreichbares Gerät bremst Solaris nie aus.
"""

import asyncio
import base64
import colorsys
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import struct
import time
import uuid
import xml.etree.ElementTree as ET

import httpx

from studio.extras import SECRETS, SECRETS_STORE

from .speicher import in_papierkorb, lesen, schreiben

LOGGER = logging.getLogger(__name__)
ZEIT = 6  # Sekunden je Anbieter

SECRETS.update({
    "HA_URL": "Home Assistant – Adresse, z. B. http://homeassistant.local:8123",
    "HA_TOKEN": "Home Assistant – langlebiges Zugriffstoken",
    "HUE_BRIDGE_IP": "Philips Hue – IP der Bridge (wird beim Koppeln gesetzt)",
    "HUE_USERNAME": "Philips Hue – Schlüssel (wird beim Koppeln gesetzt)",
    "DIRIGERA_IP": "IKEA Dirigera – IP des Hubs",
    "DIRIGERA_TOKEN": "IKEA Dirigera – Schlüssel (wird beim Koppeln gesetzt)",
    "FRITZ_URL": "FRITZ!Box – Adresse (Standard http://fritz.box)",
    "FRITZ_USER": "FRITZ!Box – Benutzername",
    "FRITZ_PASSWORD": "FRITZ!Box – Kennwort",
    "GOVEE_API_KEY": "Govee – API-Schlüssel (in der Govee-Home-App anfordern)",
    "TAPO_USER": "TP-Link Tapo – E-Mail des Tapo-Kontos",
    "TAPO_PASSWORD": "TP-Link Tapo – Kennwort des Tapo-Kontos",
})

FARBEN = {"rot": "#ff2020", "grün": "#20ff40", "gruen": "#20ff40", "blau": "#2050ff", "gelb": "#ffd020", "orange": "#ff8010",
          "lila": "#9030ff", "violett": "#9030ff", "pink": "#ff40b0", "rosa": "#ff80c0", "türkis": "#20e0e0", "tuerkis": "#20e0e0",
          "cyan": "#20e0ff", "magenta": "#ff20ff", "weiß": "#ffffff", "weiss": "#ffffff", "red": "#ff2020", "green": "#20ff40",
          "blue": "#2050ff", "yellow": "#ffd020", "purple": "#9030ff", "white": "#ffffff"}
TEMPERATUREN = {"warmweiß": 2700, "warmweiss": 2700, "gemütlich": 2400, "gemuetlich": 2400, "neutral": 4000,
                "neutralweiß": 4000, "kaltweiß": 6000, "kaltweiss": 6000, "tageslicht": 5500, "warm": 2700, "kalt": 6000}


# ---------------------------------------------------------------- Einstellungen
def konfig():
    return {"shelly": [], "tasmota": [], "wiz": [], "kasa": [], "tapo": [], "geraete": {}, "szenen": [],
            **lesen("smarthome.json", {})}


def konfig_speichern(daten):
    schreiben("smarthome.json", daten)


def _z():
    return SECRETS_STORE.load()


# ---------------------------------------------------------------- Farb-Hilfen
def _rgb(hexwert):
    hexwert = hexwert.lstrip("#")
    return tuple(int(hexwert[i:i + 2], 16) for i in (0, 2, 4))


def _hex(r, g, b):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(x))) for x in (r, g, b)))


def _xy(r, g, b):
    def gamma(c):
        c /= 255
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = gamma(r), gamma(g), gamma(b)
    x = r * 0.4124 + g * 0.3576 + b * 0.1805
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = r * 0.0193 + g * 0.1192 + b * 0.9505
    summe = x + y + z
    return [round(x / summe, 4), round(y / summe, 4)] if summe else [0.3227, 0.329]


def _vom_xy(x, y, helligkeit=1.0):
    if not y:
        return "#ffffff"
    z = 1.0 - x - y
    gy = helligkeit
    gx, gz = gy / y * x, gy / y * z
    r = gx * 1.656492 - gy * 0.354851 - gz * 0.255038
    g = -gx * 0.707196 + gy * 1.655397 + gz * 0.036152
    b = gx * 0.051713 - gy * 0.121364 + gz * 1.011530
    groesste = max(r, g, b, 1e-6)
    return _hex(*(max(0.0, c / groesste) * 255 for c in (r, g, b)))


def _hsv(hexwert):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in _rgb(hexwert)))
    return round(h * 360), round(s * 100), round(v * 100)


def _vom_hsv(h, s, v=100):
    return _hex(*(c * 255 for c in colorsys.hsv_to_rgb((h or 0) / 360, (s or 0) / 100, (v or 100) / 100)))


def geraet(anbieter, roh, name, typ, an=None, helligkeit=None, farbe=None, farbtemp=None, kann=(), erreichbar=True, info=""):
    return {"id": f"{anbieter}:{roh}", "anbieter": anbieter, "roh": str(roh), "name": name or str(roh), "typ": typ,
            "an": an, "helligkeit": helligkeit, "farbe": farbe, "farbtemp": farbtemp, "kann": list(kann),
            "erreichbar": erreichbar, "info": info}


# ---------------------------------------------------------------- Home Assistant
async def ha_liste(http):
    z = _z()
    url, token = (z.get("HA_URL") or os.environ.get("HA_URL", "")).rstrip("/"), z.get("HA_TOKEN") or os.environ.get("HA_TOKEN", "")
    if not url or not token:
        return []
    daten = (await http.get(url + "/api/states", headers={"Authorization": "Bearer " + token})).json()
    liste = []
    for eintrag in daten:
        domaene = eintrag["entity_id"].split(".")[0]
        if domaene not in {"light", "switch", "input_boolean", "fan"}:
            continue
        a = eintrag.get("attributes", {})
        modi = set(a.get("supported_color_modes") or [])
        kann = []
        if domaene == "light" and modi - {"onoff"}:
            kann.append("dimmen")
        if modi & {"hs", "rgb", "rgbw", "rgbww", "xy"}:
            kann.append("farbe")
        if "color_temp" in modi:
            kann.append("temp")
        farbe = _hex(*a["rgb_color"]) if a.get("rgb_color") else None
        liste.append(geraet("ha", eintrag["entity_id"], a.get("friendly_name"), "licht" if domaene == "light" else "schalter",
                            eintrag["state"] == "on", round(a["brightness"] / 2.55) if a.get("brightness") else None, farbe,
                            a.get("color_temp_kelvin"), kann, eintrag["state"] != "unavailable", "Home Assistant"))
    return liste


async def ha_setzen(http, roh, ae):
    z = _z()
    url, token = (z.get("HA_URL") or os.environ.get("HA_URL", "")).rstrip("/"), z.get("HA_TOKEN") or os.environ.get("HA_TOKEN", "")
    domaene = roh.split(".")[0]
    daten = {"entity_id": roh}
    aus = ae.get("an") is False
    if domaene == "light" and not aus:
        if ae.get("helligkeit") is not None:
            daten["brightness_pct"] = ae["helligkeit"]
        if ae.get("farbe"):
            daten["rgb_color"] = list(_rgb(ae["farbe"]))
        elif ae.get("farbtemp"):
            daten["color_temp_kelvin"] = ae["farbtemp"]
    dienst = "turn_off" if aus else "turn_on"
    antwort = await http.post(f"{url}/api/services/{domaene}/{dienst}", headers={"Authorization": "Bearer " + token}, json=daten)
    antwort.raise_for_status()


# ---------------------------------------------------------------- Philips Hue (lokale Bridge)
async def hue_koppeln(http, ip=""):
    if not ip:
        try:
            ip = (await http.get("https://discovery.meethue.com", timeout=8)).json()[0]["internalipaddress"]
        except Exception:
            raise ValueError("Keine Hue-Bridge gefunden. Bitte die IP-Adresse der Bridge eingeben.")
    antwort = (await http.post(f"http://{ip}/api", json={"devicetype": "solaris#pc"})).json()
    eintrag = antwort[0] if isinstance(antwort, list) and antwort else {}
    if "success" in eintrag:
        SECRETS_STORE.save("HUE_BRIDGE_IP", ip)
        SECRETS_STORE.save("HUE_USERNAME", eintrag["success"]["username"])
        return f"Hue-Bridge {ip} verbunden."
    if eintrag.get("error", {}).get("type") == 101:
        raise ValueError("Bitte zuerst den runden Knopf auf der Hue-Bridge drücken und dann innerhalb von 30 Sekunden „Koppeln“.")
    raise ValueError("Die Hue-Bridge antwortet nicht wie erwartet.")


async def hue_liste(http):
    z = _z()
    if not z.get("HUE_BRIDGE_IP") or not z.get("HUE_USERNAME"):
        return []
    daten = (await http.get(f"http://{z['HUE_BRIDGE_IP']}/api/{z['HUE_USERNAME']}/lights")).json()
    liste = []
    for roh, licht in (daten.items() if isinstance(daten, dict) else []):
        s = licht.get("state", {})
        art = licht.get("type", "")
        kann = [k for k, ok in (("dimmen", "bri" in s), ("farbe", "xy" in s), ("temp", "ct" in s)) if ok]
        farbe = _vom_xy(*s["xy"]) if s.get("colormode") in {"xy", "hs"} and s.get("xy") else None
        liste.append(geraet("hue", roh, licht.get("name"), "licht" if "light" in art.lower() else "schalter", s.get("on"),
                            round(s["bri"] / 2.54) if "bri" in s else None, farbe,
                            round(1_000_000 / s["ct"]) if s.get("colormode") == "ct" and s.get("ct") else None,
                            kann, s.get("reachable", True), "Philips Hue"))
    return liste


async def hue_setzen(http, roh, ae):
    z = _z()
    zustand = {}
    if ae.get("an") is not None:
        zustand["on"] = ae["an"]
    if ae.get("helligkeit") is not None:
        zustand.update(on=True, bri=max(1, min(254, round(ae["helligkeit"] * 2.54))))
    if ae.get("farbe"):
        zustand.update(on=True, xy=_xy(*_rgb(ae["farbe"])))
    elif ae.get("farbtemp"):
        zustand.update(on=True, ct=max(153, min(500, round(1_000_000 / ae["farbtemp"]))))
    await http.put(f"http://{z['HUE_BRIDGE_IP']}/api/{z['HUE_USERNAME']}/lights/{roh}/state", json=zustand)


# ---------------------------------------------------------------- IKEA Dirigera
_DIRIGERA = {}


async def dirigera_koppeln_start(http, ip):
    if not ip:
        raise ValueError("Bitte die IP-Adresse des Dirigera-Hubs eingeben (steht in der IKEA-App oder im Router).")
    pruefer = secrets.token_urlsafe(96)[:128]
    herausforderung = base64.urlsafe_b64encode(hashlib.sha256(pruefer.encode()).digest()).rstrip(b"=").decode()
    async with httpx.AsyncClient(verify=False, timeout=10) as client:
        antwort = await client.get(f"https://{ip}:8443/v1/oauth/authorize", params={
            "audience": "homesmart.local", "response_type": "code", "code_challenge": herausforderung,
            "code_challenge_method": "S256"})
    _DIRIGERA.update(ip=ip, pruefer=pruefer, code=antwort.json()["code"])
    return "Jetzt den Aktionsknopf auf der Rückseite des Dirigera-Hubs drücken und dann „Koppeln abschließen“."


async def dirigera_koppeln_ende():
    if not _DIRIGERA.get("code"):
        raise ValueError("Bitte zuerst „Koppeln starten“.")
    async with httpx.AsyncClient(verify=False, timeout=10) as client:
        antwort = await client.post(f"https://{_DIRIGERA['ip']}:8443/v1/oauth/token", data={
            "code": _DIRIGERA["code"], "name": socket.gethostname(), "grant_type": "authorization_code",
            "code_verifier": _DIRIGERA["pruefer"]})
    daten = antwort.json()
    if "access_token" not in daten:
        raise ValueError("Der Hub hat noch nicht zugestimmt – Knopf drücken und erneut versuchen.")
    SECRETS_STORE.save("DIRIGERA_IP", _DIRIGERA["ip"])
    SECRETS_STORE.save("DIRIGERA_TOKEN", daten["access_token"])
    return "IKEA Dirigera verbunden."


async def dirigera_liste(_http):
    z = _z()
    if not z.get("DIRIGERA_IP") or not z.get("DIRIGERA_TOKEN"):
        return []
    async with httpx.AsyncClient(verify=False, timeout=ZEIT) as client:
        daten = (await client.get(f"https://{z['DIRIGERA_IP']}:8443/v1/devices",
                                  headers={"Authorization": "Bearer " + z["DIRIGERA_TOKEN"]})).json()
    liste = []
    for d in daten:
        if d.get("deviceType") not in {"light", "outlet"}:
            continue
        a = d.get("attributes", {})
        kann = [k for k, ok in (("dimmen", "lightLevel" in a), ("farbe", "colorHue" in a), ("temp", "colorTemperature" in a)) if ok]
        farbe = _vom_hsv(a.get("colorHue"), (a.get("colorSaturation") or 0) * 100) if a.get("colorMode") == "color" else None
        liste.append(geraet("ikea", d["id"], a.get("customName") or d.get("deviceType"), "licht" if d["deviceType"] == "light" else "schalter",
                            a.get("isOn"), a.get("lightLevel"), farbe, a.get("colorTemperature") if a.get("colorMode") == "temperature" else None,
                            kann, d.get("isReachable", True), "IKEA"))
    return liste


async def dirigera_setzen(_http, roh, ae):
    z = _z()
    attribute = []
    if ae.get("an") is not None:
        attribute.append({"isOn": ae["an"]})
    if ae.get("helligkeit") is not None:
        attribute.append({"lightLevel": max(1, min(100, ae["helligkeit"]))})
    if ae.get("farbe"):
        h, s, _ = _hsv(ae["farbe"])
        attribute.append({"colorHue": h, "colorSaturation": s / 100})
    elif ae.get("farbtemp"):
        attribute.append({"colorTemperature": ae["farbtemp"]})
    async with httpx.AsyncClient(verify=False, timeout=ZEIT) as client:
        for teil in attribute:  # der Hub verlangt eine Eigenschaft pro Aufruf
            await client.patch(f"https://{z['DIRIGERA_IP']}:8443/v1/devices/{roh}",
                               headers={"Authorization": "Bearer " + z["DIRIGERA_TOKEN"]}, json=[{"attributes": teil}])


# ---------------------------------------------------------------- Shelly (lokal)
async def shelly_liste(http):
    liste = []

    async def eines(ip):
        try:
            info = (await http.get(f"http://{ip}/shelly", timeout=3)).json()
            name = info.get("name") or info.get("type") or info.get("model") or "Shelly"
            if info.get("gen", 1) >= 2:
                status = (await http.get(f"http://{ip}/rpc/Shelly.GetStatus", timeout=3)).json()
                for schluessel, wert in status.items():
                    art, _, nummer = schluessel.partition(":")
                    if art in {"switch", "light"} and isinstance(wert, dict):
                        liste.append(geraet("shelly", f"{ip}|2|{art}|{nummer}", f"{name} {int(nummer) + 1}" if nummer != "0" else name,
                                            "licht" if art == "light" else "schalter", wert.get("output"),
                                            wert.get("brightness") if art == "light" else None, None, None,
                                            ["dimmen"] if art == "light" else [], True, f"Shelly · {ip}"))
            else:
                status = (await http.get(f"http://{ip}/status", timeout=3)).json()
                for nummer, relais in enumerate(status.get("relays", [])):
                    liste.append(geraet("shelly", f"{ip}|1|relay|{nummer}", f"{name} {nummer + 1}", "schalter", relais.get("ison"),
                                        info=f"Shelly · {ip}"))
                for nummer, licht in enumerate(status.get("lights", [])):
                    liste.append(geraet("shelly", f"{ip}|1|light|{nummer}", f"{name} Licht {nummer + 1}", "licht", licht.get("ison"),
                                        licht.get("brightness") or licht.get("gain"), None, None, ["dimmen"], True, f"Shelly · {ip}"))
        except Exception:
            liste.append(geraet("shelly", f"{ip}|0|relay|0", f"Shelly {ip}", "schalter", erreichbar=False, info=f"Shelly · {ip}"))

    await asyncio.gather(*(eines(ip) for ip in konfig()["shelly"]))
    return liste


async def shelly_setzen(http, roh, ae):
    ip, gen, art, nummer = roh.split("|")
    if gen == "2":
        if art == "light":
            werte = {"id": nummer, "on": "false" if ae.get("an") is False else "true"}
            if ae.get("helligkeit") is not None and ae.get("an") is not False:
                werte["brightness"] = ae["helligkeit"]
            await http.get(f"http://{ip}/rpc/Light.Set", params=werte)
        else:
            await http.get(f"http://{ip}/rpc/Switch.Set", params={"id": nummer, "on": "false" if ae.get("an") is False else "true"})
    else:
        werte = {"turn": "off" if ae.get("an") is False else "on"}
        if art == "light" and ae.get("helligkeit") is not None and ae.get("an") is not False:
            werte["brightness"] = ae["helligkeit"]
        await http.get(f"http://{ip}/{art}/{nummer}", params=werte)


# ---------------------------------------------------------------- Tasmota (lokal)
async def tasmota_liste(http):
    liste = []

    async def eines(ip):
        try:
            daten = (await http.get(f"http://{ip}/cm", params={"cmnd": "Status 0"}, timeout=3)).json()
            name = (daten.get("Status", {}).get("FriendlyName") or [f"Tasmota {ip}"])[0]
            sts = daten.get("StatusSTS", {})
            dimmbar = "Dimmer" in sts
            farbe = ("#" + sts["Color"][:6]) if isinstance(sts.get("Color"), str) and len(sts["Color"]) >= 6 and "," not in sts["Color"] else None
            liste.append(geraet("tasmota", ip, name, "licht" if dimmbar else "schalter", sts.get("POWER", sts.get("POWER1")) == "ON",
                                sts.get("Dimmer"), farbe, round(1_000_000 / sts["CT"]) if sts.get("CT") else None,
                                [k for k, ok in (("dimmen", dimmbar), ("farbe", farbe is not None), ("temp", "CT" in sts)) if ok],
                                True, f"Tasmota · {ip}"))
        except Exception:
            liste.append(geraet("tasmota", ip, f"Tasmota {ip}", "schalter", erreichbar=False, info=f"Tasmota · {ip}"))

    await asyncio.gather(*(eines(ip) for ip in konfig()["tasmota"]))
    return liste


async def tasmota_setzen(http, roh, ae):
    befehle = []
    if ae.get("an") is not None:
        befehle.append("Power " + ("ON" if ae["an"] else "OFF"))
    if ae.get("helligkeit") is not None:
        befehle.append(f"Dimmer {ae['helligkeit']}")
    if ae.get("farbe"):
        befehle.append("Color " + ae["farbe"].lstrip("#"))
    elif ae.get("farbtemp"):
        befehle.append(f"CT {max(153, min(500, round(1_000_000 / ae['farbtemp'])))}")
    await http.get(f"http://{roh}/cm", params={"cmnd": "Backlog " + "; ".join(befehle)})


# ---------------------------------------------------------------- WiZ (lokal, UDP)
def _udp(ip, nachricht, port, warten=2.0, rundruf=False, antworten=1):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(warten)
    if rundruf:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(nachricht, (ip, port))
        ergebnis = []
        ende = time.monotonic() + warten
        while len(ergebnis) < antworten and time.monotonic() < ende:
            try:
                daten, absender = sock.recvfrom(4096)
                ergebnis.append((daten, absender[0]))
            except socket.timeout:
                break
        return ergebnis
    finally:
        sock.close()


def wiz_suchen():
    antworten = _udp("255.255.255.255", json.dumps({"method": "getPilot", "params": {}}).encode(), 38899, 2.5, True, 64)
    return sorted({ip for _, ip in antworten})


def _wiz(ip, methode, params=None):
    antwort = _udp(ip, json.dumps({"method": methode, "params": params or {}}).encode(), 38899, 2.0)
    return json.loads(antwort[0][0]).get("result", {}) if antwort else None


async def wiz_liste(_http):
    async def eines(ip):
        r = await asyncio.to_thread(_wiz, ip, "getPilot")
        if r is None:
            return geraet("wiz", ip, f"WiZ {ip}", "licht", erreichbar=False, info=f"WiZ · {ip}")
        farbe = _hex(r["r"], r["g"], r["b"]) if {"r", "g", "b"} <= r.keys() and not r.get("temp") else None
        return geraet("wiz", ip, f"WiZ {r.get('mac', ip)[-4:]}", "licht", r.get("state"), r.get("dimming"), farbe, r.get("temp"),
                      ["dimmen", "farbe", "temp"], True, f"WiZ · {ip}")
    return list(await asyncio.gather(*(eines(ip) for ip in konfig()["wiz"])))


async def wiz_setzen(_http, roh, ae):
    params = {}
    if ae.get("an") is not None:
        params["state"] = ae["an"]
    if ae.get("helligkeit") is not None:
        params.update(state=True, dimming=max(10, min(100, ae["helligkeit"])))
    if ae.get("farbe"):
        r, g, b = _rgb(ae["farbe"])
        params.update(state=True, r=r, g=g, b=b)
    elif ae.get("farbtemp"):
        params.update(state=True, temp=max(2200, min(6500, ae["farbtemp"])))
    await asyncio.to_thread(_wiz, roh, "setPilot", params)


# ---------------------------------------------------------------- TP-Link Kasa (lokal, älteres Protokoll)
def _kasa_kodieren(text):
    schluessel, ergebnis = 171, bytearray()
    for zeichen in text.encode():
        schluessel = schluessel ^ zeichen
        ergebnis.append(schluessel)
    return bytes(ergebnis)


def _kasa_dekodieren(daten):
    schluessel, ergebnis = 171, bytearray()
    for zeichen in daten:
        ergebnis.append(schluessel ^ zeichen)
        schluessel = zeichen
    return ergebnis.decode(errors="replace")


def kasa_suchen():
    antworten = _udp("255.255.255.255", _kasa_kodieren(json.dumps({"system": {"get_sysinfo": {}}})), 9999, 2.5, True, 64)
    return sorted({ip for _, ip in antworten})


def _kasa(ip, befehl):
    nachricht = _kasa_kodieren(json.dumps(befehl))
    with socket.create_connection((ip, 9999), timeout=3) as sock:
        sock.sendall(struct.pack(">I", len(nachricht)) + nachricht)
        laenge = struct.unpack(">I", sock.recv(4))[0]
        daten = b""
        while len(daten) < laenge:
            stueck = sock.recv(4096)
            if not stueck:
                break
            daten += stueck
    return json.loads(_kasa_dekodieren(daten))


async def kasa_liste(_http):
    async def eines(ip):
        try:
            info = (await asyncio.to_thread(_kasa, ip, {"system": {"get_sysinfo": {}}}))["system"]["get_sysinfo"]
        except Exception:
            return [geraet("kasa", ip, f"Kasa {ip}", "schalter", erreichbar=False, info=f"Kasa · {ip}")]
        if "light_state" in info:
            l = info["light_state"]
            l = l if l.get("on_off") else {**l, **(l.get("dft_on_state") or {})}
            kann = [k for k, ok in (("dimmen", info.get("is_dimmable")), ("farbe", info.get("is_color")),
                                    ("temp", info.get("is_variable_color_temp"))) if ok]
            farbe = _vom_hsv(l.get("hue"), l.get("saturation")) if info.get("is_color") and l.get("saturation") else None
            return [geraet("kasa", ip, info.get("alias"), "licht", bool(info["light_state"].get("on_off")), l.get("brightness"),
                           farbe, l.get("color_temp") or None, kann, True, f"Kasa · {ip}")]
        if info.get("children"):
            return [geraet("kasa", f"{ip}|{kind['id']}", kind.get("alias"), "schalter", bool(kind.get("state")), info=f"Kasa · {ip}")
                    for kind in info["children"]]
        return [geraet("kasa", ip, info.get("alias"), "schalter", bool(info.get("relay_state")),
                       kann=["dimmen"] if "brightness" in info else [], helligkeit=info.get("brightness"), info=f"Kasa · {ip}")]
    ergebnisse = await asyncio.gather(*(eines(ip) for ip in konfig()["kasa"]))
    return [g for teil in ergebnisse for g in teil]


async def kasa_setzen(_http, roh, ae):
    ip, _, kind = roh.partition("|")
    info = (await asyncio.to_thread(_kasa, ip, {"system": {"get_sysinfo": {}}}))["system"]["get_sysinfo"]
    if "light_state" in info:
        zustand = {"ignore_default": 1, "transition_period": 300}
        if ae.get("an") is not None:
            zustand["on_off"] = 1 if ae["an"] else 0
        if ae.get("helligkeit") is not None:
            zustand.update(on_off=1, brightness=ae["helligkeit"])
        if ae.get("farbe"):
            h, s, _ = _hsv(ae["farbe"])
            zustand.update(on_off=1, hue=h, saturation=s, color_temp=0)
        elif ae.get("farbtemp"):
            zustand.update(on_off=1, color_temp=ae["farbtemp"])
        await asyncio.to_thread(_kasa, ip, {"smartlife.iot.smartbulb.lightingservice": {"transition_light_state": zustand}})
        return
    befehl = {"system": {"set_relay_state": {"state": 0 if ae.get("an") is False else 1}}}
    if kind:
        befehl["context"] = {"child_ids": [kind]}
    await asyncio.to_thread(_kasa, ip, befehl)
    if ae.get("helligkeit") is not None and "brightness" in info:
        await asyncio.to_thread(_kasa, ip, {"smartlife.iot.dimmer": {"set_brightness": {"brightness": ae["helligkeit"]}}})


# ---------------------------------------------------------------- TP-Link Tapo (lokal, KLAP)
class Tapo:
    def __init__(self, ip, benutzer, kennwort):
        self.ip = ip
        self.auth = hashlib.sha256(hashlib.sha1(benutzer.encode()).digest() + hashlib.sha1(kennwort.encode()).digest()).digest()
        self.sitzung = None

    async def _anmelden(self, http):
        lokal = os.urandom(16)
        r1 = await http.post(f"http://{self.ip}/app/handshake1", content=lokal, timeout=4)
        fern, pruef = r1.content[:16], r1.content[16:48]
        if hashlib.sha256(lokal + fern + self.auth).digest() != pruef:
            raise ValueError("Tapo-Anmeldung abgelehnt – E-Mail/Kennwort des Tapo-Kontos prüfen.")
        keks = r1.cookies.get("TP_SESSIONID")
        await http.post(f"http://{self.ip}/app/handshake2", content=hashlib.sha256(fern + lokal + self.auth).digest(),
                        cookies={"TP_SESSIONID": keks}, timeout=4)
        iv = hashlib.sha256(b"iv" + lokal + fern + self.auth).digest()
        self.sitzung = {"keks": keks, "key": hashlib.sha256(b"lsk" + lokal + fern + self.auth).digest()[:16],
                        "iv": iv[:12], "seq": int.from_bytes(iv[-4:], "big", signed=True),
                        "sig": hashlib.sha256(b"ldk" + lokal + fern + self.auth).digest()[:28], "bis": time.time() + 3000}

    async def anfrage(self, http, methode, params=None):
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        if not self.sitzung or self.sitzung["bis"] < time.time():
            await self._anmelden(http)
        s = self.sitzung
        s["seq"] += 1
        folge = s["seq"].to_bytes(4, "big", signed=True)
        polster = padding.PKCS7(128).padder()
        klar = polster.update(json.dumps({"method": methode, **({"params": params} if params else {})}).encode()) + polster.finalize()
        verschl = Cipher(algorithms.AES(s["key"]), modes.CBC(s["iv"] + folge)).encryptor()
        geheim = verschl.update(klar) + verschl.finalize()
        antwort = await http.post(f"http://{self.ip}/app/request", params={"seq": s["seq"]},
                                  content=hashlib.sha256(s["sig"] + folge + geheim).digest() + geheim,
                                  cookies={"TP_SESSIONID": s["keks"]}, timeout=4)
        if antwort.status_code != 200:
            self.sitzung = None
            raise ValueError(f"Tapo meldet {antwort.status_code}")
        entschl = Cipher(algorithms.AES(s["key"]), modes.CBC(s["iv"] + folge)).decryptor()
        roh = entschl.update(antwort.content[32:]) + entschl.finalize()
        entpolster = padding.PKCS7(128).unpadder()
        daten = json.loads(entpolster.update(roh) + entpolster.finalize())
        if daten.get("error_code"):
            raise ValueError(f"Tapo-Fehler {daten['error_code']}")
        return daten.get("result", {})


_TAPO = {}


def _tapo(ip):
    z = _z()
    if not z.get("TAPO_USER") or not z.get("TAPO_PASSWORD"):
        raise ValueError("Für Tapo bitte E-Mail und Kennwort des Tapo-Kontos eintragen.")
    if ip not in _TAPO:
        _TAPO[ip] = Tapo(ip, z["TAPO_USER"], z["TAPO_PASSWORD"])
    return _TAPO[ip]


async def tapo_liste(http):
    async def eines(ip):
        try:
            info = await _tapo(ip).anfrage(http, "get_device_info")
        except Exception as fehler:
            return geraet("tapo", ip, f"Tapo {ip}", "schalter", erreichbar=False, info=f"Tapo · {ip} · {fehler}")
        try:
            name = base64.b64decode(info.get("nickname", "")).decode() or info.get("model")
        except Exception:
            name = info.get("model") or ip
        licht = "BULB" in str(info.get("type", "")).upper() or "brightness" in info
        farbe = _vom_hsv(info.get("hue"), info.get("saturation")) if "hue" in info and not info.get("color_temp") else None
        kann = [k for k, ok in (("dimmen", "brightness" in info), ("farbe", "hue" in info), ("temp", "color_temp" in info)) if ok]
        return geraet("tapo", ip, name, "licht" if licht else "schalter", info.get("device_on"), info.get("brightness"), farbe,
                      info.get("color_temp") or None, kann, True, f"Tapo · {ip}")
    return list(await asyncio.gather(*(eines(ip) for ip in konfig()["tapo"])))


async def tapo_setzen(http, roh, ae):
    params = {}
    if ae.get("an") is not None:
        params["device_on"] = ae["an"]
    if ae.get("helligkeit") is not None:
        params.update(device_on=True, brightness=max(1, min(100, ae["helligkeit"])))
    if ae.get("farbe"):
        h, s, _ = _hsv(ae["farbe"])
        params.update(device_on=True, hue=h, saturation=s, color_temp=0)
    elif ae.get("farbtemp"):
        params.update(device_on=True, color_temp=ae["farbtemp"])
    await _tapo(roh).anfrage(http, "set_device_info", params)


# ---------------------------------------------------------------- FRITZ!DECT (AVM)
_FRITZ = {"sid": None, "bis": 0}


async def _fritz_sid(http):
    if _FRITZ["sid"] and _FRITZ["bis"] > time.time():
        return _FRITZ["sid"]
    z = _z()
    basis = (z.get("FRITZ_URL") or "http://fritz.box").rstrip("/")
    xml = ET.fromstring((await http.get(basis + "/login_sid.lua", params={"version": 2})).text)
    herausforderung = xml.findtext("Challenge")
    if herausforderung.startswith("2$"):
        _, iter1, salz1, iter2, salz2 = herausforderung.split("$")
        hash1 = hashlib.pbkdf2_hmac("sha256", z.get("FRITZ_PASSWORD", "").encode(), bytes.fromhex(salz1), int(iter1))
        hash2 = hashlib.pbkdf2_hmac("sha256", hash1, bytes.fromhex(salz2), int(iter2))
        antwort = f"{salz2}${hash2.hex()}"
    else:
        antwort = herausforderung + "-" + hashlib.md5(f"{herausforderung}-{z.get('FRITZ_PASSWORD', '')}".encode("utf-16le")).hexdigest()
    xml = ET.fromstring((await http.get(basis + "/login_sid.lua", params={"version": 2, "username": z.get("FRITZ_USER", ""),
                                                                            "response": antwort})).text)
    sid = xml.findtext("SID")
    if not sid or sid == "0000000000000000":
        raise ValueError("FRITZ!Box-Anmeldung abgelehnt – Benutzer und Kennwort prüfen.")
    _FRITZ.update(sid=sid, bis=time.time() + 900)
    return sid


async def _fritz(http, befehl, **werte):
    z = _z()
    basis = (z.get("FRITZ_URL") or "http://fritz.box").rstrip("/")
    antwort = await http.get(basis + "/webservices/homeautoswitch.lua", params={"switchcmd": befehl, "sid": await _fritz_sid(http), **werte})
    if antwort.status_code == 403:
        _FRITZ["sid"] = None
        raise ValueError("FRITZ!Box-Sitzung abgelaufen, bitte erneut versuchen.")
    return antwort.text


async def fritz_liste(http):
    z = _z()
    if not z.get("FRITZ_USER") or not z.get("FRITZ_PASSWORD"):
        return []
    xml = ET.fromstring(await _fritz(http, "getdevicelistinfos"))
    liste = []
    for d in xml.findall("device"):
        ain = d.get("identifier", "").replace(" ", "")
        bits = int(d.get("functionbitmask", "0"))
        schalter, dimmen, farbe_kann = d.find("switch"), d.find("levelcontrol"), d.find("colorcontrol")
        an = None
        if schalter is not None:
            an = schalter.findtext("state") == "1"
        elif d.find("simpleonoff") is not None:
            an = d.find("simpleonoff").findtext("state") == "1"
        if an is None and dimmen is None:
            continue  # z. B. reine Thermostate
        kann = [k for k, ok in (("dimmen", dimmen is not None), ("farbe", farbe_kann is not None), ("temp", farbe_kann is not None)) if ok]
        liste.append(geraet("fritz", ain, d.findtext("name"), "licht" if bits & (1 << 2) or dimmen is not None else "schalter", an,
                            int(dimmen.findtext("levelpercentage") or 0) if dimmen is not None else None, None,
                            int(farbe_kann.findtext("temperature") or 0) or None if farbe_kann is not None else None,
                            kann, d.findtext("present") == "1", "FRITZ!DECT"))
    return liste


async def fritz_setzen(http, roh, ae):
    if ae.get("an") is not None:
        await _fritz(http, "setsimpleonoff", ain=roh, onoff=1 if ae["an"] else 0)
    if ae.get("helligkeit") is not None:
        await _fritz(http, "setlevelpercentage", ain=roh, level=ae["helligkeit"])
    if ae.get("farbe"):
        h, s, _ = _hsv(ae["farbe"])
        await _fritz(http, "setunmappedcolor", ain=roh, hue=h, saturation=round(s * 2.55), duration=0)
    elif ae.get("farbtemp"):
        await _fritz(http, "setcolortemperature", ain=roh, temperature=ae["farbtemp"], duration=0)


# ---------------------------------------------------------------- Govee (Cloud)
async def govee_liste(http):
    schluessel = _z().get("GOVEE_API_KEY")
    if not schluessel:
        return []
    daten = (await http.get("https://openapi.api.govee.com/router/api/v1/user/devices", headers={"Govee-API-Key": schluessel})).json()
    liste = []
    for d in daten.get("data", []):
        faehig = {c.get("instance") for c in d.get("capabilities", [])}
        kann = [k for k, ok in (("dimmen", "brightness" in faehig), ("farbe", "colorRgb" in faehig),
                                ("temp", "colorTemperatureK" in faehig)) if ok]
        liste.append(geraet("govee", f"{d['sku']}|{d['device']}", d.get("deviceName"), "licht" if kann else "schalter",
                            None, None, None, None, kann, True, "Govee"))
    return liste


async def govee_setzen(http, roh, ae):
    sku, gid = roh.split("|", 1)
    schluessel = _z().get("GOVEE_API_KEY")
    befehle = []
    if ae.get("an") is not None:
        befehle.append(("devices.capabilities.on_off", "powerSwitch", 1 if ae["an"] else 0))
    if ae.get("helligkeit") is not None:
        befehle.append(("devices.capabilities.range", "brightness", max(1, ae["helligkeit"])))
    if ae.get("farbe"):
        r, g, b = _rgb(ae["farbe"])
        befehle.append(("devices.capabilities.color_setting", "colorRgb", (r << 16) + (g << 8) + b))
    elif ae.get("farbtemp"):
        befehle.append(("devices.capabilities.color_setting", "colorTemperatureK", ae["farbtemp"]))
    for art, instanz, wert in befehle:
        await http.post("https://openapi.api.govee.com/router/api/v1/device/control", headers={"Govee-API-Key": schluessel},
                        json={"requestId": uuid.uuid4().hex, "payload": {"sku": sku, "device": gid,
                                                                         "capability": {"type": art, "instance": instanz, "value": wert}}})


# ---------------------------------------------------------------- Tuya / Smart Life (Cloud)
async def tuya_liste(http):
    z = _z()
    if not z.get("TUYA_CLIENT_ID") or not z.get("TUYA_CLIENT_SECRET"):
        return []
    from .dienste import _tuya

    daten = await _tuya(http, "GET", "/v2.0/cloud/thing/device?page_size=50")
    geraete = daten.get("result") or []
    geraete = geraete if isinstance(geraete, list) else geraete.get("list", [])
    liste = []

    async def eines(d):
        try:
            status = {s["code"]: s["value"] for s in (await _tuya(http, "GET", f"/v1.0/iot-03/devices/{d['id']}/status")).get("result", [])}
        except Exception:
            status = {}
        licht = "switch_led" in status
        an = status.get("switch_led", status.get("switch_1", status.get("switch")))
        hell = status.get("bright_value_v2", status.get("bright_value"))
        kann = [k for k, ok in (("dimmen", hell is not None), ("farbe", "colour_data_v2" in status), ("temp", "temp_value_v2" in status)) if ok]
        liste.append(geraet("tuya", d["id"], d.get("name") or d.get("customName"), "licht" if licht else "schalter", an,
                            round(hell / 10) if isinstance(hell, int) and "bright_value_v2" in status else hell, None, None,
                            kann, d.get("isOnline", True), "Tuya"))

    await asyncio.gather(*(eines(d) for d in geraete[:50]))
    return liste


async def tuya_setzen(http, roh, ae):
    from .dienste import _tuya

    status = {s["code"] for s in (await _tuya(http, "GET", f"/v1.0/iot-03/devices/{roh}/status")).get("result", [])}
    schalter = next((c for c in ("switch_led", "switch_1", "switch") if c in status), "switch_1")
    befehle = []
    if ae.get("an") is not None:
        befehle.append({"code": schalter, "value": ae["an"]})
    if ae.get("helligkeit") is not None:
        befehle.append({"code": schalter, "value": True})
        befehle.append({"code": "bright_value_v2", "value": max(10, ae["helligkeit"] * 10)} if "bright_value_v2" in status
                       else {"code": "bright_value", "value": max(25, round(ae["helligkeit"] * 2.55))})
    if ae.get("farbe") and "colour_data_v2" in status:
        h, s, v = _hsv(ae["farbe"])
        befehle += [{"code": "work_mode", "value": "colour"}, {"code": "colour_data_v2", "value": {"h": h, "s": s * 10, "v": max(10, v * 10)}}]
    elif ae.get("farbtemp") and "temp_value_v2" in status:
        befehle += [{"code": "work_mode", "value": "white"},
                    {"code": "temp_value_v2", "value": max(0, min(1000, round((ae["farbtemp"] - 2700) / 3800 * 1000)))}]
    await _tuya(http, "POST", f"/v1.0/iot-03/devices/{roh}/commands", {"commands": befehle})


# ---------------------------------------------------------------- Gemeinsame Steuerung
ANBIETER = {"ha": (ha_liste, ha_setzen), "hue": (hue_liste, hue_setzen), "ikea": (dirigera_liste, dirigera_setzen),
            "shelly": (shelly_liste, shelly_setzen), "tasmota": (tasmota_liste, tasmota_setzen), "wiz": (wiz_liste, wiz_setzen),
            "kasa": (kasa_liste, kasa_setzen), "tapo": (tapo_liste, tapo_setzen), "fritz": (fritz_liste, fritz_setzen),
            "govee": (govee_liste, govee_setzen), "tuya": (tuya_liste, tuya_setzen)}
NAMEN = {"ha": "Home Assistant", "hue": "Philips Hue", "ikea": "IKEA Dirigera", "shelly": "Shelly", "tasmota": "Tasmota",
         "wiz": "WiZ", "kasa": "TP-Link Kasa", "tapo": "TP-Link Tapo", "fritz": "FRITZ!DECT", "govee": "Govee", "tuya": "Tuya / Smart Life"}
_LETZTE = {"liste": [], "zeit": 0, "fehler": {}}


def _client():
    return httpx.AsyncClient(timeout=httpx.Timeout(ZEIT, connect=3), follow_redirects=True)


async def alle_geraete(neu=False):
    if not neu and time.time() - _LETZTE["zeit"] < 3:
        return _LETZTE["liste"]
    fehler = {}
    async with _client() as http:
        async def anbieter(schluessel, funktion):
            try:
                return await asyncio.wait_for(funktion(http), ZEIT + 4)
            except Exception as problem:
                fehler[schluessel] = str(problem)[:200] or type(problem).__name__
                return []
        teile = await asyncio.gather(*(anbieter(k, f[0]) for k, f in ANBIETER.items()))
    eigen = konfig()["geraete"]
    liste = []
    for g in (g for teil in teile for g in teil):
        anpassung = eigen.get(g["id"], {})
        if anpassung.get("versteckt"):
            continue
        g.update(name=anpassung.get("name") or g["name"], raum=anpassung.get("raum") or "Ohne Raum")
        liste.append(g)
    liste.sort(key=lambda g: (g["raum"].casefold(), g["name"].casefold()))
    _LETZTE.update(liste=liste, zeit=time.time(), fehler=fehler)
    return liste


async def setzen(geraet_id, aenderung):
    anbieter, _, roh = str(geraet_id).partition(":")
    if anbieter not in ANBIETER:
        raise ValueError("Unbekanntes Gerät.")
    aenderung = {k: v for k, v in aenderung.items() if k in {"an", "helligkeit", "farbe", "farbtemp"} and v is not None}
    if isinstance(aenderung.get("helligkeit"), (int, float)):
        aenderung["helligkeit"] = max(0, min(100, int(aenderung["helligkeit"])))
        if aenderung["helligkeit"] == 0:
            aenderung = {"an": False}
    if aenderung.get("farbe") and not re.fullmatch(r"#[0-9a-fA-F]{6}", aenderung["farbe"]):
        raise ValueError("Ungültige Farbe.")
    async with _client() as http:
        await asyncio.wait_for(ANBIETER[anbieter][1](http, roh, aenderung), ZEIT + 4)
    _LETZTE["zeit"] = 0


def ziel_finden(ziel, liste):
    """Gerät(e) zu einem Namen, Raum oder „alle“ finden."""
    ziel = str(ziel or "").strip().casefold()
    if ziel in {"", "alle", "alles", "überall", "ueberall", "alle lampen", "alle lichter"}:
        return [g for g in liste if g["typ"] == "licht"] or liste
    raum = [g for g in liste if g["raum"].casefold() == ziel or ziel in g["raum"].casefold()]
    if raum:
        return raum
    genau = [g for g in liste if g["name"].casefold() == ziel]
    if genau:
        return genau
    woerter = [w for w in re.findall(r"\w+", ziel) if w not in {"licht", "lampe", "lampen", "im", "in", "der", "die", "das", "den"}]
    return [g for g in liste if woerter and all(w in (g["name"] + " " + g["raum"]).casefold() for w in woerter)]


def aenderung_aus_text(an=None, helligkeit=None, farbe=None, farbtemp=None):
    ae = {"an": an, "helligkeit": helligkeit, "farbtemp": farbtemp}
    if farbe:
        wert = str(farbe).strip().casefold()
        if wert in TEMPERATUREN:
            ae["farbtemp"] = TEMPERATUREN[wert]
        elif wert in FARBEN:
            ae["farbe"] = FARBEN[wert]
        elif re.fullmatch(r"#?[0-9a-f]{6}", wert):
            ae["farbe"] = "#" + wert.lstrip("#")
    return {k: v for k, v in ae.items() if v is not None}


# ---------------------------------------------------------------- Räume, Namen, Szenen
def geraet_anpassen(geraet_id, name=None, raum=None, versteckt=None):
    daten = konfig()
    eintrag = daten["geraete"].setdefault(geraet_id, {})
    if name is not None:
        eintrag["name"] = str(name).strip()[:60]
    if raum is not None:
        eintrag["raum"] = str(raum).strip()[:40]
    if versteckt is not None:
        eintrag["versteckt"] = bool(versteckt)
    konfig_speichern(daten)
    _LETZTE["zeit"] = 0


async def szene_speichern(name, nur_raum=None):
    name = str(name or "").strip()[:40]
    if not name:
        raise ValueError("Bitte einen Namen für die Szene eingeben.")
    liste = await alle_geraete(neu=True)
    zustaende = {}
    for g in liste:
        if not g["erreichbar"] or (nur_raum and g["raum"] != nur_raum) or g["an"] is None:
            continue
        zustand = {"an": g["an"]}
        if g["an"]:
            if g["helligkeit"] is not None:
                zustand["helligkeit"] = g["helligkeit"]
            if g["farbe"]:
                zustand["farbe"] = g["farbe"]
            elif g["farbtemp"]:
                zustand["farbtemp"] = g["farbtemp"]
        zustaende[g["id"]] = zustand
    if not zustaende:
        raise ValueError("Keine erreichbaren Geräte für die Szene gefunden.")
    daten = konfig()
    daten["szenen"] = [s for s in daten["szenen"] if s["name"].casefold() != name.casefold()]
    daten["szenen"].append({"id": uuid.uuid4().hex[:8], "name": name, "zustaende": zustaende})
    konfig_speichern(daten)
    return len(zustaende)


def szene_loeschen(ident):
    daten = konfig()
    for szene in daten["szenen"]:
        if szene["id"] == ident:
            in_papierkorb("szene", szene["name"], szene)
    daten["szenen"] = [s for s in daten["szenen"] if s["id"] != ident]
    konfig_speichern(daten)


async def szene_aktivieren(name_oder_id):
    suche = str(name_oder_id).casefold()
    szene = next((s for s in konfig()["szenen"] if s["id"] == name_oder_id or s["name"].casefold() == suche), None) or \
        next((s for s in konfig()["szenen"] if suche in s["name"].casefold()), None)
    if szene is None:
        raise ValueError("Diese Szene gibt es nicht.")
    ergebnisse = await asyncio.gather(*(setzen(gid, z) for gid, z in szene["zustaende"].items()), return_exceptions=True)
    fehler = sum(isinstance(e, Exception) for e in ergebnisse)
    return szene["name"], len(ergebnisse) - fehler, fehler


# ---------------------------------------------------------------- Geräte im Heimnetz suchen
def _eigenes_netz():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
        except OSError:
            ip = "192.168.178.2"
    return ip.rsplit(".", 1)[0]


async def suchen(fortschritt=None):
    """Heimnetz nach Shelly, Tasmota, Tapo, WiZ und Kasa durchsuchen und gefundene Geräte merken."""
    netz = _eigenes_netz()
    gefunden = {"shelly": set(), "tasmota": set(), "tapo": set()}
    grenze = asyncio.Semaphore(48)
    erledigt = [0]

    async def pruefen(http, ip):
        async with grenze:
            try:
                antwort = await http.get(f"http://{ip}/shelly", timeout=1.2)
                if antwort.status_code == 200 and ("gen" in antwort.text or '"type"' in antwort.text or "mac" in antwort.text):
                    gefunden["shelly"].add(ip)
                    return
            except Exception:
                pass
            try:
                antwort = await http.get(f"http://{ip}/cm", params={"cmnd": "Status"}, timeout=1.2)
                if antwort.status_code == 200 and '"Status"' in antwort.text:
                    gefunden["tasmota"].add(ip)
                    return
            except Exception:
                pass
            try:
                antwort = await http.post(f"http://{ip}/app/handshake1", content=os.urandom(16), timeout=1.2)
                if antwort.status_code == 200 and len(antwort.content) == 48:
                    gefunden["tapo"].add(ip)
            except Exception:
                pass
            finally:
                erledigt[0] += 1
                if fortschritt and erledigt[0] % 25 == 0:
                    fortschritt(round(erledigt[0] / 254 * 100))

    async with httpx.AsyncClient(timeout=1.5) as http:
        await asyncio.gather(*(pruefen(http, f"{netz}.{n}") for n in range(1, 255)))
    wiz, kasa = await asyncio.gather(asyncio.to_thread(wiz_suchen), asyncio.to_thread(kasa_suchen))
    daten = konfig()
    neu = 0
    for art, ips in (("shelly", gefunden["shelly"]), ("tasmota", gefunden["tasmota"]), ("tapo", gefunden["tapo"]),
                     ("wiz", set(wiz)), ("kasa", set(kasa))):
        for ip in sorted(ips):
            if ip not in daten[art]:
                daten[art].append(ip)
                neu += 1
    konfig_speichern(daten)
    _LETZTE["zeit"] = 0
    return {art: len(daten[art]) for art in ("shelly", "tasmota", "tapo", "wiz", "kasa")}, neu, netz


def ip_hinzufuegen(art, ip):
    if art not in {"shelly", "tasmota", "wiz", "kasa", "tapo"}:
        raise ValueError("Unbekannter Gerätetyp.")
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", str(ip or "").strip()):
        raise ValueError("Bitte eine IP-Adresse wie 192.168.178.40 eingeben.")
    daten = konfig()
    if ip.strip() not in daten[art]:
        daten[art].append(ip.strip())
    konfig_speichern(daten)
    _LETZTE["zeit"] = 0


def ip_entfernen(art, ip):
    daten = konfig()
    daten[art] = [x for x in daten.get(art, []) if x != ip]
    konfig_speichern(daten)
    _LETZTE["zeit"] = 0


def anbieter_status():
    z = _z()
    k = konfig()
    bereit = {"ha": bool((z.get("HA_URL") or os.environ.get("HA_URL")) and (z.get("HA_TOKEN") or os.environ.get("HA_TOKEN"))),
              "hue": bool(z.get("HUE_USERNAME")), "ikea": bool(z.get("DIRIGERA_TOKEN")), "shelly": bool(k["shelly"]),
              "tasmota": bool(k["tasmota"]), "wiz": bool(k["wiz"]), "kasa": bool(k["kasa"]),
              "tapo": bool(k["tapo"] and z.get("TAPO_USER")), "fritz": bool(z.get("FRITZ_USER") and z.get("FRITZ_PASSWORD")),
              "govee": bool(z.get("GOVEE_API_KEY")), "tuya": bool(z.get("TUYA_CLIENT_ID"))}
    return [{"id": a, "name": NAMEN[a], "bereit": bereit[a], "fehler": _LETZTE["fehler"].get(a), "ips": k.get(a, [])
             if a in {"shelly", "tasmota", "wiz", "kasa", "tapo"} else None,
             "felder": [{"key": key, "label": SECRETS[key], "gesetzt": bool(z.get(key))} for key in FELDER.get(a, [])]}
            for a in ANBIETER]


FELDER = {"ha": ["HA_URL", "HA_TOKEN"], "hue": ["HUE_BRIDGE_IP"], "ikea": ["DIRIGERA_IP"],
          "fritz": ["FRITZ_URL", "FRITZ_USER", "FRITZ_PASSWORD"], "govee": ["GOVEE_API_KEY"], "tapo": ["TAPO_USER", "TAPO_PASSWORD"],
          "tuya": ["TUYA_CLIENT_ID", "TUYA_CLIENT_SECRET", "TUYA_REGION"]}
