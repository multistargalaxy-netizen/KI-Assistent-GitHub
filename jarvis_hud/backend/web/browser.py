import asyncio
import os
import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4
from urllib.parse import parse_qs

from .research import public_address, url

DESCRIBE = """node => ({
  tag: node.tagName.toLowerCase(), type: node.type || '',
  label: (node.getAttribute('aria-label') || [...(node.labels || [])].map(x => x.innerText).join(' ')
    || node.getAttribute('placeholder') || (node.isContentEditable ? '' : node.innerText)
    || node.getAttribute('title') || node.name || '').trim().slice(0, 170),
  name: node.name || '', href: node.tagName === 'A' ? node.href : '',
  action: node.form ? (node.getAttribute('formaction') ? node.formAction : node.form.action) : '',
  method: node.form ? (node.getAttribute('formmethod') || node.form.method) : '',
  editable: node.isContentEditable,
  autocomplete: node.getAttribute('autocomplete') || '',
})"""
FORM_VALUES = """node => node.form ? [...node.form.elements].filter(field => field.name && !field.matches(':disabled'))
    .map(field => ({ name: field.name, type: field.type || '', autocomplete: field.autocomplete || '',
      value: field.type === 'select-multiple' ? [...field.selectedOptions].map(x => x.value).join(', ')
        : field.type === 'file' ? [...field.files].map(x => x.name).join(', ') : field.value || '',
      checked: ['checkbox','radio'].includes(field.type) ? field.checked : null })) : null"""
VISIBLE_TEXT = """() => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const items = [];
  let size = 0;
  while (walker.nextNode() && size < 4800) {
    const node = walker.currentNode;
    const element = node.parentElement;
    if (!element || element.closest('script,style,noscript,form,[contenteditable],[hidden],[aria-hidden=true]')) continue;
    if (!element.getClientRects().length || getComputedStyle(element).visibility === 'hidden') continue;
    const text = node.textContent.trim();
    if (text) { items.push(text.slice(0, 4800 - size)); size += text.length + 1; }
  }
  return items.join(' ');
}"""
SELECTOR = "a[href],button,input:not([type=hidden]),textarea,select,[role=button],[role=link],[contenteditable=true]"
SECRET = re.compile(r"passw|kennwort|secret|token|cc-|cvv|cvc|credit|otp", re.I)
PORTABLE_BROWSERS = Path(__file__).resolve().parents[2] / "Browsers"


def origin(value):
    parsed = url(value)
    return (parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))


def youtube_link(value):
    parsed = url(value)
    if parsed.hostname == "youtu.be":
        video = parsed.path.strip("/")
    elif parsed.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        video = parsed.path.removeprefix("/shorts/") if parsed.path.startswith("/shorts/") else parse_qs(parsed.query).get("v", [""])[0]
    else:
        video = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
        raise ValueError("Eine gültige YouTube-Video-URL ist erforderlich.")
    return f"https://www.youtube.com/watch?v={video}"


@dataclass
class Plan:
    operation: str
    page_url: str
    details: dict
    address: str | None = None
    element: object = None
    descriptor: dict | None = None
    text: str | None = None
    fields: list | None = None
    pixels: int = 0


class BrowserSession:
    def __init__(self, *, headless=False):
        self.headless = headless
        self.playwright = self.browser = self.context = self.page = None
        self.references = {}
        self.sequence = 0
        self.approved = None
        self.allow_download = False
        self.hosts = {}
        self.blocked_write = False

    async def overlay_target(self, element=None):
        if self.headless or not self.page or self.page.is_closed():
            return None, None
        from vision import screen
        import psutil
        import win32gui

        title = await self.page.title()
        if not title:
            return None, None
        owned = {child.pid for child in psutil.Process().children(recursive=True)}
        matches = []
        for record in screen.available_windows():
            if record["title"] != title and not record["title"].startswith(title + " - "):
                continue
            try:
                target = screen.window(record["hwnd"])
                if target.pid in owned and win32gui.GetClassName(target.hwnd).startswith("Chrome_WidgetWin"):
                    matches.append(target)
            except (ValueError, OSError):
                continue
        if len(matches) != 1:
            return None, None
        target = matches[0]
        if element is None:
            return target, None
        box = await element.bounding_box()
        if not box:
            return target, None
        viewport, dpr = await self.page.evaluate("() => [window.outerHeight - window.innerHeight, window.devicePixelRatio]")
        with screen.physical_coordinates():
            left, top, _, _ = screen.client_rect(target.hwnd)
        point = (left + round((box["x"] + box["width"] / 2) * dpr),
                 top + round((viewport + box["y"] + box["height"] / 2) * dpr))
        return target, point

    async def close(self):
        self.references.clear()
        if self.playwright:
            try:
                if self.browser:
                    await self.browser.close()
            finally:
                await self.playwright.stop()
        self.playwright = self.browser = self.context = self.page = None
        self.hosts.clear()

    async def allow_host(self, value):
        scheme, host, port = origin(value)
        now = asyncio.get_running_loop().time()
        cached = self.hosts.get((host, port))
        if not cached or cached < now:
            await asyncio.wait_for(asyncio.to_thread(public_address, host, port), timeout=5)
            if len(self.hosts) >= 256:
                self.hosts.clear()
            self.hosts[(host, port)] = now + 30
        return scheme, host, port

    async def gate(self, route):
        request = route.request
        approved = self.approved
        try:
            target = await self.allow_host(request.url)
        except (ValueError, OSError, TimeoutError):
            await route.abort()
            return
        if self.approved is not approved:
            approved = None
        if request.method not in {"GET", "HEAD", "OPTIONS"} and (approved is None or target not in approved):
            self.blocked_write = True
            await route.abort()
        elif request.is_navigation_request() and approved is None:
            await route.abort()
        else:
            await route.continue_()

    def register_page(self, page):
        self.page = page

        async def download_started(download):
            if not self.allow_download:
                await download.cancel()
        page.on("download", download_started)

    async def ensure_page(self):
        if self.context is None:
            from playwright.async_api import async_playwright

            channel = os.environ.get("JARVIS_BROWSER_CHANNEL") or ("portable" if PORTABLE_BROWSERS.is_dir() else "msedge")
            if channel == "portable":
                os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(PORTABLE_BROWSERS))
            elif channel not in {"msedge", "chrome"}:
                raise ValueError("JARVIS_BROWSER_CHANNEL muss portable, msedge oder chrome sein.")
            self.playwright = await async_playwright().start()
            try:
                self.browser = await self.playwright.chromium.launch(
                    channel=None if channel == "portable" else channel, headless=self.headless, chromium_sandbox=True,
                )
                self.context = await self.browser.new_context(accept_downloads=True, service_workers="block")
                self.context.set_default_timeout(5000)
                self.context.set_default_navigation_timeout(16000)
                await self.context.route("**/*", self.gate)
                async def block_socket(ws):
                    await ws.close(code=1008)
                await self.context.route_web_socket("**/*", block_socket)
                self.context.on("page", self.register_page)
            except BaseException:
                await self.close()
                raise
        if self.page is None or self.page.is_closed():
            self.references.clear()
            self.page = await self.context.new_page()
        return self.page

    def current_page(self):
        if not self.page or self.page.is_closed() or self.page.url == "about:blank":
            raise ValueError("Zuerst eine Webseite im Autopilot öffnen.")
        return self.page

    async def inspect(self):
        from playwright.async_api import Error

        page = self.current_page()
        await self.allow_host(page.url)
        page_url = page.url
        scroll = await page.evaluate("() => Math.round(window.scrollY)")
        candidates = await page.locator(SELECTOR).element_handles()
        self.references.clear()
        controls = []
        for element in candidates[:140]:
            try:
                if not await element.is_visible():
                    continue
                descriptor = await element.evaluate(DESCRIBE)
            except Error:
                continue
            self.sequence += 1
            key = f"b{self.sequence}"
            self.references[key] = (page, page_url, element, descriptor)
            controls.append({"id": key, **{k: descriptor[k] for k in ("tag", "type", "label", "href", "action", "method") if descriptor[k]}})
            if len(controls) >= 28:
                break
        return {"url": page_url, "title": (await page.title())[:160],
                "text": await page.evaluate(VISIBLE_TEXT), "elemente": controls, "scroll_y": scroll}

    async def plan(self, args):
        op = args.operation
        if op in {"open", "play_youtube"}:
            address = youtube_link(args.url) if op == "play_youtube" else args.url
            await self.allow_host(address)
            return Plan(op, "", {"Aktion": "YouTube abspielen" if op == "play_youtube" else "Seite öffnen", "URL": address}, address=address)
        if op == "scroll":
            page = self.current_page()
            await self.allow_host(page.url)
            return Plan(op, page.url, {"Aktion": "Seite scrollen", "Seite": page.url, "Pixel": args.pixels}, pixels=args.pixels)
        saved = self.references.get(args.target)
        if saved is None:
            raise ValueError("Ziel-ID fehlt oder ist veraltet. Die aktuelle Seite zuerst mit inspect prüfen.")
        page, page_url, element, descriptor = saved
        if page is not self.current_page() or page.url != page_url or not await element.is_visible() or await element.evaluate(DESCRIBE) != descriptor:
            raise ValueError("Das Seitenelement hat sich geändert. Bitte erneut prüfen.")
        if op == "fill" and (descriptor["tag"] not in {"input", "textarea"} and not descriptor["editable"]):
            raise ValueError("Das markierte Element ist kein editierbares Feld.")
        if op == "fill" and descriptor["type"] in {"file", "hidden", "submit", "button", "reset", "checkbox", "radio"}:
            raise ValueError("Dieser Feldtyp kann nicht mit Text gefüllt werden.")
        if op == "submit" and (not descriptor["action"] or descriptor["type"] not in {"submit", "image"}):
            raise ValueError("Für submit ist das sichtbare Absendeelement des Formulars erforderlich.")
        if op == "download" and descriptor["tag"] not in {"a", "button"} and descriptor["type"] != "button":
            raise ValueError("Für Downloads ist ein sichtbarer Link oder Button erforderlich.")
        label = {"fill": "Feld ausfüllen", "submit": "Formular absenden",
                 "activate": "Element anklicken", "download": "Download starten"}[op]
        details = {"Aktion": label, "Seite": page_url, "Element": descriptor["label"] or args.target}
        fields = None
        if op != "fill":
            for key, title in (("href", "Linkziel"), ("action", "Formularziel"), ("method", "Formularmethode")):
                if descriptor[key]:
                    details[title] = descriptor[key]
            if descriptor["href"]:
                await self.allow_host(descriptor["href"])
            if descriptor["action"]:
                await self.allow_host(descriptor["action"])
                fields = await element.evaluate(FORM_VALUES)
                if fields is not None:
                    if len(fields) > 60 or any(len(field["value"]) > 4000 for field in fields):
                        raise ValueError("Das Formular ist zu groß für eine überprüfbare Einzelfreigabe.")
                    if any(field["type"] == "file" and field["value"] for field in fields):
                        raise ValueError("Das Formular enthält einen lokalen Dateiupload.")
                    details["Formularfelder"] = [
                        {"Feld": field["name"], "Wert": "verdeckt" if field["type"] == "hidden" or
                         any(SECRET.search(field[key]) for key in ("type", "name", "autocomplete")) else field["value"],
                         **({"Ausgewählt": field["checked"]} if field["checked"] is not None else {})}
                        for field in fields
                    ]
        else:
            sensitive = any(SECRET.search(descriptor[key]) for key in ("type", "label", "name", "autocomplete"))
            details["Eingabe"] = f"Verdeckter Wert · {len(args.text)} Zeichen" if sensitive else args.text
        return Plan(op, page_url, details, element=element, descriptor=descriptor, text=args.text, fields=fields)

    async def apply(self, plan):
        from playwright.async_api import Error

        self.blocked_write = False
        if plan.operation == "scroll":
            page = self.current_page()
            if page.url != plan.page_url:
                raise ValueError("Seite hat sich vor dem Scrollen geändert.")
            position = await page.evaluate("pixels => { window.scrollBy({ top: pixels, behavior: 'instant' }); return Math.round(window.scrollY) }", plan.pixels)
            return {"status": "Gescrollt.", "scroll_y": position, "url": page.url}
        if plan.address:
            page = await self.ensure_page()
            permitted_writes = set()
        else:
            page = self.current_page()
            if page.url != plan.page_url or not await plan.element.is_visible() or await plan.element.evaluate(DESCRIBE) != plan.descriptor:
                raise ValueError("Seite oder Element hat sich seit der Freigabe geändert.")
            if plan.fields is not None and await plan.element.evaluate(FORM_VALUES) != plan.fields:
                raise ValueError("Die Formularwerte haben sich seit der Freigabe geändert.")
            permitted_writes = {origin(plan.page_url)} if plan.operation in {"submit", "activate"} else set()
            if permitted_writes and plan.descriptor["action"]:
                permitted_writes.add(origin(plan.descriptor["action"]))
        self.allow_download = plan.operation == "download"
        self.approved = permitted_writes
        try:
            if plan.operation == "open":
                await page.goto(plan.address, wait_until="domcontentloaded")
                self.references.clear()
                return {"url": self.page.url, "status": "Seite geöffnet."}
            if plan.operation == "play_youtube":
                await page.goto(plan.address, wait_until="domcontentloaded")
                self.references.clear()
                video = page.locator("video").first
                started = False
                with suppress(Error, TimeoutError):
                    await video.wait_for(state="attached", timeout=10000)
                    play = page.locator("button.ytp-large-play-button:visible,button.ytp-play-button:visible").first
                    if await video.evaluate("video => video.paused") and await play.is_visible():
                        await play.click(timeout=4000)
                    started = await asyncio.wait_for(video.evaluate(
                        "async video => { try { await video.play(); return !video.paused; } catch { return false; } }"
                    ), timeout=7)
                return {"url": page.url, "status": "Wiedergabe gestartet." if started else "Video geöffnet. Wiedergabe noch nicht bestätigt."}
            if plan.operation == "fill":
                await plan.element.fill(plan.text)
                return {"status": "Das markierte Feld wurde ausgefüllt.", "url": page.url}
            if plan.operation == "download":
                async with page.expect_download(timeout=16000) as waiting:
                    await plan.element.click()
                download = await waiting.value
                folder = Path(__file__).resolve().parents[2] / ".runtime/downloads"
                folder.mkdir(parents=True, exist_ok=True)
                name = re.sub(r"[^A-Za-z0-9._-]", "_", download.suggested_filename)[-100:].strip(". ") or "download"
                destination = folder / f"{uuid4().hex[:12]}-{name}"
                async with asyncio.timeout(90):
                    await download.save_as(destination)
                self.references.clear()
                return {"status": "Download gespeichert.", "datei": str(destination), "url": self.page.url}
            await plan.element.click()
            await asyncio.sleep(0.35)
            self.references.clear()
            status = "Element angeklickt. Prüfe den Seitenzustand für das Ergebnis."
            if self.blocked_write:
                status += " Eine Netzwerkaktion außerhalb des freigegebenen Ziels wurde blockiert."
            return {"status": status, "url": self.page.url}
        except Error as error:
            raise RuntimeError("Die Webseite oder das Element antwortete nicht wie erwartet. Erfolg ist nicht bestätigt.") from error
        finally:
            self.approved = None
            self.allow_download = False
