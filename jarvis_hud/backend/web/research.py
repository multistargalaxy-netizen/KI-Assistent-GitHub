import asyncio
import http.client
import ipaddress
import socket
import ssl
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_BODY = 1024 * 1024


def url(value):
    parsed = urlsplit(value.strip())
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or any(char.isspace() or ord(char) < 32 or char == "\\" for char in value)):
        raise ValueError("Eine HTTP- oder HTTPS-Adresse ohne Zugangsdaten ist erforderlich.")
    if parsed.port not in {None, 80, 443}:
        raise ValueError("Es werden öffentliche Webadressen auf Standard-Ports unterstützt.")
    return parsed


def public_address(host, port):
    addresses = {address[4][0] for address in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast for ip in addresses):
        raise ValueError("Die Adresse verweist auf kein öffentliches Ziel.")
    return min(addresses, key=lambda ip: (":" in ip, ip))


class PublicHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, address):
        self.tls = ssl.create_default_context()
        super().__init__(host, port, timeout=5, context=self.tls)
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = self.tls.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def fetch(value):
    from bs4 import BeautifulSoup

    for _ in range(4):
        parsed = url(value)
        host = parsed.hostname.encode("idna").decode("ascii")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        address = public_address(host, port)
        connection = (PublicHTTPS(host, port, address) if parsed.scheme == "https"
                      else http.client.HTTPConnection(address, port, timeout=5))
        try:
            path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
            connection.request("GET", path, headers={"Host": host if port in (80, 443) else parsed.netloc,
                               "User-Agent": "JARVIS/1.0", "Accept-Encoding": "identity", "Accept": "text/html, text/plain"})
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308} and response.getheader("Location"):
                value = urljoin(value, response.getheader("Location"))
                continue
            if response.status != 200:
                break
            media = response.getheader("Content-Type", "").partition(";")[0].strip().lower()
            if media not in {"text/html", "application/xhtml+xml", "text/plain"}:
                break
            body = bytearray()
            deadline = time.monotonic() + 8
            while len(body) < MAX_BODY and time.monotonic() < deadline:
                block = response.read1(min(65536, MAX_BODY - len(body)))
                if not block:
                    break
                body.extend(block)
            if media == "text/plain":
                return body.decode("utf-8", "replace")[:2300], value
            document = BeautifulSoup(bytes(body), "html.parser")
            for node in document.find_all(["script", "style", "noscript", "nav", "footer", "header", "aside", "form"]):
                node.decompose()
            content = document.find("main") or document.find("article") or document.body or document
            return " ".join(content.stripped_strings)[:2300], value
        finally:
            connection.close()
    return "", value


def search(query, mode, region, freshness):
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    client = DDGS(timeout=6)
    options = [(client.news if mode == "news" else client.text, "duckduckgo"), (client.text, "google")]
    for method, provider in options:
        try:
            rows = method(query, region=region, timelimit=freshness, max_results=6, backend=provider)
        except DDGSException:
            continue
        if rows:
            return rows, provider
    return [], None


async def research(args):
    async with asyncio.timeout(35):
        rows, provider = await asyncio.to_thread(search, args.query, args.mode, args.region, args.freshness)
        items = []
        seen = set()
        for row in rows:
            address = row.get("href") or row.get("url")
            if not isinstance(address, str) or address in seen:
                continue
            try:
                url(address)
            except ValueError:
                continue
            seen.add(address)
            items.append({"title": str(row.get("title", ""))[:180], "url": address,
                          "date": str(row.get("date", ""))[:80], "snippet": str(row.get("body", ""))[:460]})
            if len(items) >= 5:
                break

        async def extract(item):
            try:
                parsed = url(item["url"])
                await asyncio.to_thread(public_address, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            except (OSError, ValueError):
                return None
            try:
                text, resolved = await asyncio.to_thread(fetch, item["url"])
            except (OSError, ValueError, http.client.HTTPException):
                return item
            if text:
                return {**item, "url": resolved, "excerpt": text}
            return item

        valid = [item for item in await asyncio.gather(*(extract(item) for item in items)) if item]
        return {"recherchiert_utc": datetime.now(timezone.utc).isoformat(), "suchanbieter": provider,
                "quellen": [{**item, "ref": index} for index, item in enumerate(valid, 1)]}
