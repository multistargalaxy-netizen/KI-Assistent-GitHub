"""Webbrowser in Solaris: Seiten abrufen und lesbar darstellen (Lesemodus)."""

import re
from urllib.parse import quote_plus, unquote, urljoin, urlparse

import httpx

KOPF = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/131.0 Safari/537.36 Solaris-Lesemodus", "Accept-Language": "de,en;q=0.8"}


def adresse(text):
    text = str(text or "").strip()
    if not text:
        raise ValueError("Bitte eine Adresse oder einen Suchbegriff eingeben.")
    if " " in text or "." not in text:
        return "https://html.duckduckgo.com/html/?q=" + quote_plus(text)
    if not re.match(r"https?://", text):
        text = "https://" + text
    if urlparse(text).scheme not in {"http", "https"}:
        raise ValueError("Nur http- und https-Adressen.")
    return text


async def laden(eingabe):
    from bs4 import BeautifulSoup

    url = adresse(eingabe)
    async with httpx.AsyncClient(follow_redirects=True, timeout=25, headers=KOPF) as client:
        antwort = await client.get(url)
    art = antwort.headers.get("content-type", "")
    if "html" not in art and "text" not in art:
        return {"url": str(antwort.url), "titel": url, "absaetze": [f"Diese Adresse liefert keine Webseite ({art})."],
                "links": [], "status": antwort.status_code}
    suppe = BeautifulSoup(antwort.text, "html.parser")
    for weg in suppe(["script", "style", "noscript", "svg", "form", "iframe", "header", "footer", "nav", "aside"]):
        weg.decompose()
    titel = (suppe.title.string or "").strip() if suppe.title and suppe.title.string else str(antwort.url)
    absaetze = []
    for element in suppe.find_all(["h1", "h2", "h3", "p", "li", "pre", "blockquote"]):
        text = re.sub(r"\s+", " ", element.get_text(" ", strip=True)).strip()
        if len(text) >= 3 and (not absaetze or absaetze[-1]["text"] != text):
            absaetze.append({"art": element.name, "text": text[:2000]})
        if len(absaetze) >= 400:
            break
    links = []
    gesehen = set()
    for verweis in suppe.find_all("a", href=True):
        ziel = urljoin(str(antwort.url), verweis["href"])
        # DuckDuckGo-Ergebnisse auf die echte Adresse kürzen
        treffer = re.search(r"uddg=([^&]+)", ziel)
        if treffer:
            ziel = unquote(treffer.group(1))
        text = re.sub(r"\s+", " ", verweis.get_text(" ", strip=True)).strip()
        if urlparse(ziel).scheme in {"http", "https"} and text and ziel not in gesehen:
            gesehen.add(ziel)
            links.append({"text": text[:120], "url": ziel})
        if len(links) >= 80:
            break
    return {"url": str(antwort.url), "titel": titel[:200], "absaetze": absaetze, "links": links,
            "status": antwort.status_code}


def als_text(seite, grenze=9000):
    return (seite["titel"] + "\n" + "\n".join(item["text"] for item in seite["absaetze"]))[:grenze]
