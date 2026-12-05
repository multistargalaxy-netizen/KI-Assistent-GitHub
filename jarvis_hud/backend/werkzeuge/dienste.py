"""Online-Dienste: Google (Gmail, Drive, Docs, YouTube, Kontakte), X, Facebook, Bitbucket, Tuya, TwelveLabs und SFTP.

Die Anmeldung macht der Nutzer selbst; Schlüssel liegen nur lokal (Verbindungen › Zugänge).
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import tempfile
import threading
import time
import uuid
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, quote, urlencode, urlparse

import httpx

from studio.extras import SECRETS, SECRETS_STORE

NEUE_ZUGAENGE = {
    "GOOGLE_CLIENT_ID": "Google – OAuth-Client-ID (Typ „Desktop-App“ aus der Google Cloud Console)",
    "GOOGLE_CLIENT_SECRET": "Google – OAuth-Client-Secret",
    "GOOGLE_REFRESH_TOKEN": "Google – Anmeldung (wird beim Anmelden automatisch gesetzt)",
    "X_BEARER_TOKEN": "X (Twitter) – Bearer-Token (zum Suchen)",
    "X_API_KEY": "X (Twitter) – API Key (zum Posten)",
    "X_API_SECRET": "X (Twitter) – API Key Secret",
    "X_ACCESS_TOKEN": "X (Twitter) – Access Token",
    "X_ACCESS_SECRET": "X (Twitter) – Access Token Secret",
    "FACEBOOK_PAGE_ID": "Facebook – Seiten-ID",
    "FACEBOOK_PAGE_TOKEN": "Facebook – Seiten-Zugriffstoken",
    "BITBUCKET_USER": "Bitbucket – Benutzername oder E-Mail",
    "BITBUCKET_APP_PASSWORD": "Bitbucket – App-Passwort / API-Token",
    "TUYA_CLIENT_ID": "Tuya Smart Home – Access ID (Cloud-Projekt)",
    "TUYA_CLIENT_SECRET": "Tuya Smart Home – Access Secret",
    "TUYA_REGION": "Tuya – Region (eu, us, cn oder in)",
    "TWELVELABS_API_KEY": "TwelveLabs Video-Analyse – API-Schlüssel",
}
SECRETS.update(NEUE_ZUGAENGE)

DIENSTE = [
    {"id": "google", "name": "Google", "text": "Gmail, Drive, Docs, YouTube und Kontakte",
     "schluessel": ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"], "anmelden": True,
     "hilfe": "Google Cloud Console → APIs aktivieren (Gmail, Drive, YouTube Data, People) → OAuth-Client „Desktop-App“ anlegen → ID und Secret hier eintragen → „Bei Google anmelden“."},
    {"id": "x", "name": "X (Twitter)", "text": "Beiträge suchen und posten",
     "schluessel": ["X_BEARER_TOKEN", "X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"],
     "hilfe": "developer.x.com → Projekt und App anlegen → Schlüssel und Tokens erzeugen (Lese- und Schreibrechte)."},
    {"id": "facebook", "name": "Facebook", "text": "Beiträge einer Facebook-Seite lesen und veröffentlichen",
     "schluessel": ["FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_TOKEN"],
     "hilfe": "developers.facebook.com → App anlegen → Seiten-Zugriffstoken erzeugen (pages_manage_posts, pages_read_engagement)."},
    {"id": "bitbucket", "name": "Bitbucket", "text": "Repositories, Issues und Pull-Requests",
     "schluessel": ["BITBUCKET_USER", "BITBUCKET_APP_PASSWORD"],
     "hilfe": "Bitbucket → Persönliche Einstellungen → App-Passwörter / API-Tokens → Token mit Leserechten anlegen."},
    {"id": "tuya", "name": "Tuya Smart Home", "text": "Smart-Life/Tuya-Geräte schalten und abfragen",
     "schluessel": ["TUYA_CLIENT_ID", "TUYA_CLIENT_SECRET", "TUYA_REGION"],
     "hilfe": "iot.tuya.com → Cloud-Projekt anlegen → Smart-Life-App verknüpfen → Access ID und Secret eintragen."},
    {"id": "twelvelabs", "name": "TwelveLabs", "text": "Videos analysieren, durchsuchen und zusammenfassen",
     "schluessel": ["TWELVELABS_API_KEY"], "hilfe": "twelvelabs.io → Konto anlegen → API-Schlüssel kopieren."},
    {"id": "sftp", "name": "SFTP / Server", "text": "Dateien auf eigenen Servern auflisten, hoch- und herunterladen",
     "schluessel": [], "hilfe": "Nutzt das Windows-OpenSSH mit SSH-Schlüssel (wie der SSH-Befehl). Server unter ~/.ssh/config eintragen."},
]


def _z():
    return SECRETS_STORE.load()


def status():
    zugaenge = _z()
    return [{**dienst, "bereit": all(zugaenge.get(key) for key in dienst["schluessel"]) and
             (dienst["id"] != "google" or bool(zugaenge.get("GOOGLE_REFRESH_TOKEN"))),
             "felder": [{"key": key, "label": NEUE_ZUGAENGE.get(key, key), "gesetzt": bool(zugaenge.get(key))}
                        for key in dienst["schluessel"]]} for dienst in DIENSTE]


# ---------------------------------------------------------------- Google
GOOGLE_SCOPES = " ".join([
    "https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/drive.readonly", "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/contacts.readonly"])
_GOOGLE = {"token": None, "bis": 0}


def google_anmeldung_starten(fertig):
    """Lokalen Rückruf starten und die Google-Anmeldeseite zurückgeben. `fertig(text, fehler)` meldet das Ergebnis."""
    zugaenge = _z()
    client, geheim = zugaenge.get("GOOGLE_CLIENT_ID"), zugaenge.get("GOOGLE_CLIENT_SECRET")
    if not client or not geheim:
        raise ValueError("Bitte zuerst Google-Client-ID und -Secret eintragen.")
    pruefer = secrets.token_urlsafe(64)
    zustand = secrets.token_urlsafe(16)
    herausforderung = base64.urlsafe_b64encode(hashlib.sha256(pruefer.encode()).digest()).rstrip(b"=").decode()

    class Rueckruf(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            werte = parse_qs(urlparse(self.path).query)
            ok = werte.get("state", [""])[0] == zustand and "code" in werte
            text = "Anmeldung abgeschlossen. Dieses Fenster kann geschlossen werden." if ok else "Anmeldung abgebrochen."
            try:
                if ok:
                    antwort = httpx.post("https://oauth2.googleapis.com/token", timeout=30, data={
                        "code": werte["code"][0], "client_id": client, "client_secret": geheim,
                        "redirect_uri": adresse, "grant_type": "authorization_code", "code_verifier": pruefer})
                    daten = antwort.json()
                    if not daten.get("refresh_token"):
                        raise ValueError(daten.get("error_description") or daten.get("error") or "Kein Token erhalten.")
                    SECRETS_STORE.save("GOOGLE_REFRESH_TOKEN", daten["refresh_token"])
                    _GOOGLE.update(token=daten.get("access_token"), bis=time.time() + int(daten.get("expires_in", 0)) - 60)
                    fertig("Bei Google angemeldet.", False)
                else:
                    fertig("Google-Anmeldung abgebrochen.", True)
            except Exception as fehler:
                text = f"Anmeldung fehlgeschlagen: {fehler}"
                fertig(text, True)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(f"<html><body style='background:#05070a;color:#9fe6ff;font-family:Segoe UI;padding:40px'>"
                             f"<h2>{text}</h2></body></html>".encode("utf-8"))
            threading.Thread(target=server.shutdown, daemon=True).start()

    server = HTTPServer(("127.0.0.1", 0), Rueckruf)
    adresse = f"http://127.0.0.1:{server.server_address[1]}/"
    threading.Thread(target=server.serve_forever, daemon=True, name="GoogleAnmeldung").start()
    threading.Timer(600, server.shutdown).start()
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client, "redirect_uri": adresse, "response_type": "code", "scope": GOOGLE_SCOPES,
        "access_type": "offline", "prompt": "consent", "state": zustand,
        "code_challenge": herausforderung, "code_challenge_method": "S256"})


async def _google_token(http):
    if _GOOGLE["token"] and _GOOGLE["bis"] > time.time():
        return _GOOGLE["token"]
    zugaenge = _z()
    if not zugaenge.get("GOOGLE_REFRESH_TOKEN"):
        raise ValueError("Nicht bei Google angemeldet (Verbindungen › Online-Dienste › Bei Google anmelden).")
    antwort = await http.post("https://oauth2.googleapis.com/token", data={
        "client_id": zugaenge.get("GOOGLE_CLIENT_ID"), "client_secret": zugaenge.get("GOOGLE_CLIENT_SECRET"),
        "refresh_token": zugaenge["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}, timeout=30)
    daten = antwort.json()
    if "access_token" not in daten:
        raise ValueError("Google-Anmeldung abgelaufen – bitte neu anmelden.")
    _GOOGLE.update(token=daten["access_token"], bis=time.time() + int(daten.get("expires_in", 3600)) - 60)
    return _GOOGLE["token"]


def _mail_text(teil):
    if teil.get("mimeType") == "text/plain" and teil.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(teil["body"]["data"] + "==").decode("utf-8", "replace")
    return "\n".join(filter(None, (_mail_text(kind) for kind in teil.get("parts", []))))


async def google(http, args):
    kopf = {"Authorization": "Bearer " + await _google_token(http)}
    op, q = args.operation, args.query or ""
    if op == "gmail_search":
        liste = (await http.get("https://gmail.googleapis.com/gmail/v1/users/me/messages", headers=kopf,
                                params={"q": q, "maxResults": 10})).json().get("messages", [])
        mails = []
        for item in liste:
            daten = (await http.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{item['id']}", headers=kopf,
                                    params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]})).json()
            koepfe = {h["name"]: h["value"] for h in daten.get("payload", {}).get("headers", [])}
            mails.append({"id": item["id"], "von": koepfe.get("From"), "betreff": koepfe.get("Subject"),
                          "datum": koepfe.get("Date"), "vorschau": daten.get("snippet")})
        return json.dumps(mails, ensure_ascii=False) if mails else "Keine passenden E-Mails."
    if op == "gmail_read":
        daten = (await http.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{args.id}", headers=kopf,
                                params={"format": "full"})).json()
        koepfe = {h["name"]: h["value"] for h in daten.get("payload", {}).get("headers", [])}
        return json.dumps({"von": koepfe.get("From"), "betreff": koepfe.get("Subject"), "datum": koepfe.get("Date"),
                           "text": _mail_text(daten.get("payload", {}))[:10000]}, ensure_ascii=False)
    if op == "gmail_send":
        mail = EmailMessage()
        mail["To"], mail["Subject"] = args.to, args.subject
        mail.set_content(args.text)
        roh = base64.urlsafe_b64encode(mail.as_bytes()).decode()
        antwort = await http.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", headers=kopf, json={"raw": roh})
        return "E-Mail gesendet." if antwort.status_code < 300 else f"Gmail meldet {antwort.status_code}: {antwort.text[:300]}"
    if op == "drive_search":
        suche = "trashed = false" + (f" and fullText contains '{q.replace(chr(39), ' ')}'" if q else "")
        daten = (await http.get("https://www.googleapis.com/drive/v3/files", headers=kopf, params={
            "q": suche, "pageSize": 15, "fields": "files(id,name,mimeType,modifiedTime,webViewLink)"})).json()
        return json.dumps(daten.get("files", []), ensure_ascii=False) or "Keine Dateien gefunden."
    if op in {"drive_read", "docs_read"}:
        info = (await http.get(f"https://www.googleapis.com/drive/v3/files/{args.id}", headers=kopf,
                               params={"fields": "name,mimeType"})).json()
        art = info.get("mimeType", "")
        if art.startswith("application/vnd.google-apps."):
            ziel = {"spreadsheet": "text/csv", "presentation": "text/plain"}.get(art.rsplit(".", 1)[-1], "text/plain")
            inhalt = await http.get(f"https://www.googleapis.com/drive/v3/files/{args.id}/export", headers=kopf, params={"mimeType": ziel})
        else:
            inhalt = await http.get(f"https://www.googleapis.com/drive/v3/files/{args.id}", headers=kopf, params={"alt": "media"})
        if inhalt.status_code >= 300:
            return f"Datei nicht lesbar ({inhalt.status_code})."
        try:
            text = inhalt.content.decode("utf-8")
        except UnicodeDecodeError:
            return f"„{info.get('name')}“ ist keine Textdatei ({art})."
        return f"{info.get('name')}:\n{text[:12000]}"
    if op == "youtube_search":
        daten = (await http.get("https://www.googleapis.com/youtube/v3/search", headers=kopf, params={
            "part": "snippet", "q": q, "maxResults": 8, "type": "video"})).json()
        return json.dumps([{"titel": item["snippet"]["title"], "kanal": item["snippet"]["channelTitle"],
                            "url": "https://www.youtube.com/watch?v=" + item["id"]["videoId"]}
                           for item in daten.get("items", [])], ensure_ascii=False)
    if op == "contacts_search":
        await http.get("https://people.googleapis.com/v1/people:searchContacts", headers=kopf,
                       params={"query": "", "readMask": "names"})  # Google verlangt einen „Aufwärm“-Aufruf
        daten = (await http.get("https://people.googleapis.com/v1/people:searchContacts", headers=kopf, params={
            "query": q, "readMask": "names,emailAddresses,phoneNumbers", "pageSize": 10})).json()
        return json.dumps([{"name": (p.get("person", {}).get("names") or [{}])[0].get("displayName"),
                            "mail": [m["value"] for m in p.get("person", {}).get("emailAddresses", [])],
                            "telefon": [t["value"] for t in p.get("person", {}).get("phoneNumbers", [])]}
                           for p in daten.get("results", [])], ensure_ascii=False) or "Keine Kontakte gefunden."
    return "Unbekannte Google-Aktion."


# ---------------------------------------------------------------- X (Twitter)
def _oauth1(methode, url, z):
    werte = {"oauth_consumer_key": z["X_API_KEY"], "oauth_nonce": uuid.uuid4().hex, "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(time.time())), "oauth_token": z["X_ACCESS_TOKEN"], "oauth_version": "1.0"}
    basis = "&".join(quote(teil, safe="") for teil in (methode, url, "&".join(
        f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in sorted(werte.items()))))
    schluessel = f"{quote(z['X_API_SECRET'], safe='')}&{quote(z['X_ACCESS_SECRET'], safe='')}"
    werte["oauth_signature"] = base64.b64encode(hmac.new(schluessel.encode(), basis.encode(), hashlib.sha1).digest()).decode()
    return "OAuth " + ", ".join(f'{quote(k, safe="")}="{quote(v, safe="")}"' for k, v in sorted(werte.items()))


async def x(http, args):
    z = _z()
    if args.operation == "search":
        if not z.get("X_BEARER_TOKEN"):
            return "Kein X-Bearer-Token hinterlegt."
        antwort = await http.get("https://api.x.com/2/tweets/search/recent", headers={"Authorization": "Bearer " + z["X_BEARER_TOKEN"]},
                                 params={"query": args.text, "max_results": 10, "tweet.fields": "created_at,author_id"})
        return antwort.text[:8000] if antwort.status_code < 300 else f"X meldet {antwort.status_code}: {antwort.text[:300]}"
    if not all(z.get(k) for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")):
        return "Zum Posten fehlen X-Schlüssel (Verbindungen › Online-Dienste)."
    url = "https://api.x.com/2/tweets"
    antwort = await http.post(url, headers={"Authorization": _oauth1("POST", url, z)}, json={"text": args.text[:280]})
    return "Beitrag veröffentlicht." if antwort.status_code < 300 else f"X meldet {antwort.status_code}: {antwort.text[:300]}"


# ---------------------------------------------------------------- Facebook
async def facebook(http, args):
    z = _z()
    seite, token = z.get("FACEBOOK_PAGE_ID"), z.get("FACEBOOK_PAGE_TOKEN")
    if not seite or not token:
        return "Facebook-Seiten-ID und Token fehlen (Verbindungen › Online-Dienste)."
    basis = f"https://graph.facebook.com/v21.0/{seite}"
    if args.operation == "posts":
        antwort = await http.get(basis + "/posts", params={"fields": "message,created_time,permalink_url", "limit": 10, "access_token": token})
        return antwort.text[:8000]
    antwort = await http.post(basis + "/feed", data={"message": args.text, "access_token": token})
    return "Beitrag veröffentlicht." if antwort.status_code < 300 else f"Facebook meldet {antwort.status_code}: {antwort.text[:300]}"


# ---------------------------------------------------------------- Bitbucket
async def bitbucket(http, args):
    z = _z()
    if not z.get("BITBUCKET_USER") or not z.get("BITBUCKET_APP_PASSWORD"):
        return "Bitbucket-Zugang fehlt (Verbindungen › Online-Dienste)."
    auth = (z["BITBUCKET_USER"], z["BITBUCKET_APP_PASSWORD"])
    basis = "https://api.bitbucket.org/2.0"
    if args.operation == "repos":
        daten = (await http.get(basis + "/repositories", auth=auth, params={"role": "member", "pagelen": 50})).json()
        return json.dumps([{"name": r["full_name"], "beschreibung": r.get("description"), "aktualisiert": r.get("updated_on")}
                           for r in daten.get("values", [])], ensure_ascii=False)
    if not args.repo:
        return "Bitte das Repository angeben (arbeitsbereich/name)."
    pfad = "/issues" if args.operation == "issues" else "/pullrequests"
    daten = (await http.get(f"{basis}/repositories/{args.repo}{pfad}", auth=auth, params={"pagelen": 30})).json()
    return json.dumps([{"id": i.get("id"), "titel": i.get("title"), "status": i.get("state")} for i in daten.get("values", [])],
                      ensure_ascii=False) or "Keine Einträge."


# ---------------------------------------------------------------- Tuya
TUYA = {"eu": "https://openapi.tuyaeu.com", "us": "https://openapi.tuyaus.com", "cn": "https://openapi.tuyacn.com",
        "in": "https://openapi.tuyain.com"}
_TUYA = {"token": None, "bis": 0}


def _tuya_kopf(z, methode, pfad, inhalt="", token=""):
    t = str(int(time.time() * 1000))
    nonce = uuid.uuid4().hex
    zeichen = "\n".join([methode, hashlib.sha256(inhalt.encode()).hexdigest(), "", pfad])
    nachricht = z["TUYA_CLIENT_ID"] + token + t + nonce + zeichen
    kopf = {"client_id": z["TUYA_CLIENT_ID"], "t": t, "nonce": nonce, "sign_method": "HMAC-SHA256",
            "sign": hmac.new(z["TUYA_CLIENT_SECRET"].encode(), nachricht.encode(), hashlib.sha256).hexdigest().upper()}
    if token:
        kopf["access_token"] = token
    if inhalt:
        kopf["Content-Type"] = "application/json"
    return kopf


async def _tuya(http, methode, pfad, inhalt=None):
    z = _z()
    if not z.get("TUYA_CLIENT_ID") or not z.get("TUYA_CLIENT_SECRET"):
        raise ValueError("Tuya-Zugang fehlt (Verbindungen › Online-Dienste).")
    basis = TUYA.get((z.get("TUYA_REGION") or "eu").strip().casefold(), TUYA["eu"])
    if not _TUYA["token"] or _TUYA["bis"] < time.time():
        pfad_token = "/v1.0/token?grant_type=1"
        daten = (await http.get(basis + pfad_token, headers=_tuya_kopf(z, "GET", pfad_token))).json()
        if not daten.get("success"):
            raise ValueError("Tuya: " + str(daten.get("msg")))
        _TUYA.update(token=daten["result"]["access_token"], bis=time.time() + int(daten["result"]["expire_time"]) - 60)
    text = json.dumps(inhalt) if inhalt is not None else ""
    antwort = await http.request(methode, basis + pfad, headers=_tuya_kopf(z, methode, pfad, text, _TUYA["token"]),
                                 content=text.encode() if text else None)
    return antwort.json()


async def tuya(http, args):
    if args.operation == "devices":
        daten = await _tuya(http, "GET", "/v2.0/cloud/thing/device?page_size=20")
        return json.dumps(daten.get("result") or daten, ensure_ascii=False)[:8000]
    if not args.device:
        return "Bitte die Geräte-ID angeben (zuerst Geräte auflisten)."
    if args.operation == "status":
        return json.dumps(await _tuya(http, "GET", f"/v1.0/iot-03/devices/{args.device}/status"), ensure_ascii=False)[:6000]
    wert = args.value
    if isinstance(wert, str) and wert.casefold() in {"true", "an", "ein", "on"}:
        wert = True
    elif isinstance(wert, str) and wert.casefold() in {"false", "aus", "off"}:
        wert = False
    daten = await _tuya(http, "POST", f"/v1.0/iot-03/devices/{args.device}/commands",
                        {"commands": [{"code": args.code or "switch_1", "value": wert}]})
    return "Erledigt." if daten.get("success") else f"Tuya meldet: {daten.get('msg')}"


# ---------------------------------------------------------------- TwelveLabs
async def twelvelabs(http, args):
    schluessel = _z().get("TWELVELABS_API_KEY")
    if not schluessel:
        return "TwelveLabs-Schlüssel fehlt (Verbindungen › Online-Dienste)."
    kopf = {"x-api-key": schluessel}
    basis = "https://api.twelvelabs.io/v1.3"
    if args.operation == "indexes":
        return (await http.get(basis + "/indexes", headers=kopf)).text[:6000]
    if args.operation == "create_index":
        return (await http.post(basis + "/indexes", headers=kopf, json={"index_name": args.text or "Solaris", "models": [
            {"model_name": "marengo2.7", "model_options": ["visual", "audio"]},
            {"model_name": "pegasus1.2", "model_options": ["visual", "audio"]}]})).text[:3000]
    if args.operation == "upload_url":
        return (await http.post(basis + "/tasks", headers=kopf, data={"index_id": args.index, "video_url": args.text})).text[:3000]
    if args.operation == "search":
        return (await http.post(basis + "/search", headers=kopf, files={"index_id": (None, args.index), "query_text": (None, args.text),
                                                                         "search_options": (None, "visual")})).text[:8000]
    if args.operation == "summarize":
        return (await http.post(basis + "/summarize", headers=kopf, json={"video_id": args.video, "type": "summary"})).text[:8000]
    antwort = await http.post(basis + "/analyze", headers=kopf, json={"video_id": args.video, "prompt": args.text, "stream": False})
    return antwort.text[:8000]


# ---------------------------------------------------------------- SFTP
def sftp(args):
    if not args.host or any(zeichen in args.host for zeichen in ' ;&|"\''):
        return "Ungültiger Server."
    befehle = {"list": f'ls -la "{args.remote or "."}"', "download": f'get "{args.remote}" "{args.local}"',
               "upload": f'put "{args.local}" "{args.remote}"'}.get(args.operation)
    if befehle is None:
        return "Unbekannte Aktion."
    if args.operation == "upload" and not os.path.isfile(args.local or ""):
        return "Die lokale Datei gibt es nicht."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as datei:
        datei.write(befehle + "\n")
    try:
        fertig = subprocess.run(["sftp", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-b", datei.name, args.host],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                                creationflags=flags, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return "Windows-OpenSSH (sftp.exe) ist nicht installiert."
    except subprocess.TimeoutExpired:
        return "SFTP nach 10 Minuten abgebrochen."
    finally:
        os.unlink(datei.name)
    return json.dumps({"exit_code": fertig.returncode, "ausgabe": fertig.stdout[-8000:], "fehler": fertig.stderr[-2000:]},
                      ensure_ascii=False)
