import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Final

import httpx
from openai import APIConnectionError, APIError, AsyncOpenAI
from openai.types.chat import ChatCompletion
from runtime_config import OLLAMA_ORIGIN
from .local_models import MODELS

OLLAMA_URL = OLLAMA_ORIGIN + "/v1"
LOCAL_TIMEOUT = httpx.Timeout(600, connect=3)
LOCAL_MODEL = MODELS["chat"]
LOCAL_CODER = MODELS["coder"]
ORDER = ("gemini", "groq", "openrouter")
LABELS = {"ollama": "OLLAMA LOCAL", "gemini": "GEMINI FREE", "groq": "GROQ SPEED",
          "openrouter": "OPENROUTER FREE", "smart": "Smart Hybrid", "openai": "OPENAI (PAID)", "anthropic": "CLAUDE (PAID)"}
GEMINI_MODEL = "gemini-3.5-flash-lite"
GROQ_MODEL = "openai/gpt-oss-120b"
GEMINI_FREE = {GEMINI_MODEL, "gemini-3.1-flash-lite"}
GROQ_FREE = {GROQ_MODEL, "openai/gpt-oss-20b"}
FREE_ID = re.compile(r"[a-z0-9._-]+/[a-z0-9._-]+:free")
PUBLIC_SYSTEM: Final = (
    "Du bist ein persönlicher KI-Assistent. Sprich den Nutzer als Sir an und antworte knapp und präzise in seiner Sprache. "
    "Du bist ein Textassistent ohne Zugriff auf seine Geräte, Dateien, Konten, Erinnerungen, "
    "vorherige Nachrichten oder Werkzeuge. Behaupte keine ausgeführte Aktion."
)
LOCAL_INTENT = re.compile(
    r"\b(?:[a-z]:[\\/]|datei(?:en)?|ordner|mietvertrag|dokumenten[- ]?tresor|vault|passwort\w*|password\w*|"
    r"api[- _]?key|zugangsdaten|screenshot|bildschirm\w*|desktop|powershell|mcp|browser|maus|"
    r"kalender|calendar|termine?|aufgabenliste|timer|timer\w+|erinnerung\w*|memory|posteingang|e[- ]?mail\w*|"
    r"home[- ]assistant|smart[- ]home|telemetrie|auslastung|cpu|gpu|vram|ram|recherchiere|autonom\w*|"
    r"dateistruktur|fenster\w*|task[- ]?manager|open_windows_app|delete|neustart|restart)\b"
    r"|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b(?:gsk_|sk-or-|AIza)[a-z0-9_-]{12,}|https?://|\\\\"
    r"|^\s*(?:bitte\s+)?(?:öffne|oeffne|starte|schließe|schliesse|lösche|loesche|"
    r"schalte|sende|verschiebe|klicke|tippe|erinnere|open|launch|click|send|shutdown)\b",
    re.I,
)
SWITCH = re.compile(
    r"^(?:bitte\s+)?(?:(?:wechs(?:le|ele|eln|el)|schalt(?:e|en)?|stell(?:e|en)?|setze)"
    r"\s+(?:(?:das\s+)?gehirn\s+)?(?:zu|auf)\s+|(?:gehirn|brain)\s+(?:auf|zu)\s+|"
    r"(?:nutze|verwende|use|switch to)\s+)"
    r"(ollama(?:\s+local)?|lokal|gemini(?:\s+free)?|groq(?:\s+speed)?|open\s*router(?:\s+free)?|"
    r"smart[ -]hybrid|hybrid)[.!?\s]*$",
    re.I,
)


def voice_switch(prompt):
    match = SWITCH.fullmatch(prompt)
    if not match:
        return None
    name = " ".join(match[1].casefold().split()).replace("open router", "openrouter").split()[0]
    return {"lokal": "ollama", "smart": "smart", "smart-hybrid": "smart", "hybrid": "smart"}.get(name, name)


def public_text(prompt):
    return None if LOCAL_INTENT.search(prompt) else prompt


@dataclass(frozen=True)
class Provider:
    url: str
    model: str
    token: str


def configured(env):
    result = {}
    gemini = env.get("GEMINI_API_KEY", "").strip()
    google_model = env.get("GEMINI_FREE_MODEL", "").strip() or GEMINI_MODEL
    if gemini and google_model in GEMINI_FREE and env.get("GEMINI_FREE_TIER_CONFIRMED", "").strip().casefold() == "true":
        result["gemini"] = Provider("https://generativelanguage.googleapis.com/v1beta/openai/", google_model, gemini)
    groq = env.get("GROQ_API_KEY", "").strip()
    groq_model = env.get("GROQ_FREE_MODEL", "").strip() or GROQ_MODEL
    if groq and groq_model in GROQ_FREE and env.get("GROQ_FREE_TIER_CONFIRMED", "").strip().casefold() == "true":
        result["groq"] = Provider("https://api.groq.com/openai/v1", groq_model, groq)
    openrouter = env.get("OPENROUTER_API_KEY", "").strip()
    model = env.get("OPENROUTER_FREE_MODEL", "").strip() or "openrouter/free"
    if openrouter and (model == "openrouter/free" or FREE_ID.fullmatch(model)):
        result["openrouter"] = Provider("https://openrouter.ai/api/v1", model, openrouter)
    # Kostenpflichtige Anbieter nur, wenn der Nutzer Schlüssel UND Modellname selbst hinterlegt hat.
    # Sie gehören nicht zur Smart-Route und werden nur bei ausdrücklicher Auswahl verwendet.
    openai_key = env.get("OPENAI_API_KEY", "").strip()
    openai_model = env.get("OPENAI_CHAT_MODEL", "").strip()
    if openai_key and openai_model:
        result["openai"] = Provider("https://api.openai.com/v1", openai_model, openai_key)
    claude_key = env.get("ANTHROPIC_API_KEY", "").strip()
    claude_model = env.get("ANTHROPIC_CHAT_MODEL", "").strip() or "claude-sonnet-4-5"
    if claude_key:
        result["anthropic"] = Provider("https://api.anthropic.com/v1/", claude_model, claude_key)
    return result


class BrainUnavailable(ValueError):
    pass


# Hinweise, wenn im Cloud-Modus kein lokales Modell da ist
NUR_PC = ("Für diese Anfrage braucht der Assistent dein Gedächtnis oder Zugriff auf deinen PC. "
          "Schalte unter Einstellungen › KI-Modell & API „Gedächtnis & PC-Steuerung über Cloud“ ein "
          "oder richte dort das lokale Modell ein.")
KEIN_ANBIETER = ("Es ist noch kein KI-Zugang eingerichtet. Unter Einstellungen › KI-Modell & API kannst du "
                 "kostenlos einen Groq- oder Gemini-Schlüssel hinterlegen.")


async def local_completion(client, model, options, report_delta):
    stream = await client.chat.completions.create(model=model, stream=True, timeout=LOCAL_TIMEOUT, **options)
    text = []
    calls = {}
    finish = None
    async with stream:
        async for part in stream:
            if not part.choices:
                continue
            choice = part.choices[0]
            delta = choice.delta
            if delta.content:
                text.append(delta.content)
                if not calls:
                    await report_delta(delta.content)
            for entry in delta.tool_calls or []:
                call = calls.setdefault(entry.index, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                if entry.id:
                    call["id"] = entry.id
                if entry.function:
                    call["function"]["name"] += entry.function.name or ""
                    call["function"]["arguments"] += entry.function.arguments or ""
            if choice.finish_reason:
                finish = choice.finish_reason
    if finish is None:
        raise BrainUnavailable("Der lokale Antwortstrom wurde unterbrochen.")
    if calls and finish not in {"stop", "tool_calls"}:
        raise BrainUnavailable("Der lokale Werkzeugaufruf wurde unterbrochen.")
    message = {"role": "assistant", "content": "".join(text)}
    if calls:
        message["tool_calls"] = [calls[index] for index in sorted(calls)]
    return ChatCompletion.model_validate({"id": part.id, "model": part.model or model, "object": "chat.completion",
                                          "created": part.created, "choices": [{"index": 0, "finish_reason": finish, "message": message}]})


class BrainRouter:
    def __init__(self, local, env, gpu_load, *, transport=None, local_available=True):
        self.local = local
        self.gpu_load = gpu_load
        self.transport = transport
        self.local_available = local_available
        self._setup(env)

    def _setup(self, env):
        transport = self.transport
        self.providers = configured(env)
        self.clients = {
            name: AsyncOpenAI(
                base_url=provider.url, api_key=provider.token, max_retries=0,
                http_client=httpx.AsyncClient(
                    trust_env=False, follow_redirects=False, timeout=httpx.Timeout(30, connect=5),
                    transport=transport,
                ),
                timeout=httpx.Timeout(30, connect=5),
            )
            for name, provider in self.providers.items()
        }
        requested = env.get("JARVIS_BRAIN_MODE", "smart").strip().casefold()
        if not self.local_available:
            requested = requested if requested in self.providers else "smart"
        self.default_mode = requested if self.supports(requested) else ("ollama" if self.local_available else "smart")

    async def reload(self, env):
        """Neue oder geänderte Schlüssel sofort übernehmen – ohne Neustart."""
        old = self.clients
        self._setup(env)
        for client in old.values():
            await client.close()

    def supports(self, mode):
        if mode == "ollama":
            return self.local_available
        return mode in self.providers or (mode == "smart" and bool(self.providers))

    async def close(self):
        for client in self.clients.values():
            await client.close()

    def can_remote(self, mode):
        return mode in self.providers or (mode == "smart" and bool(self.providers))

    async def complete(self, mode, *, model=LOCAL_MODEL, messages, external_text, report, report_delta=None,
                       full_cloud=False, **options):
        # full_cloud: der Nutzer hat zugestimmt, dass die Cloud Gedächtnis-Kontext und Werkzeuge bekommt.
        if mode == "ollama" and not self.local_available:
            mode = "smart"
        remote_allowed = (full_cloud or external_text is not None) and self.can_remote(mode)
        remotes = [name for name in ORDER if name in self.providers] if mode == "smart" else [mode]
        hot_gpu = remote_allowed and mode == "smart" and self.local_available and self.gpu_load() > 95
        if not remote_allowed and not self.local_available:
            raise BrainUnavailable(NUR_PC if self.providers else KEIN_ANBIETER)
        if not remote_allowed:
            route, reason = ["ollama"], "local_task" if mode != "ollama" else "local"
        elif not self.local_available:
            route, reason = remotes, "manual" if mode != "smart" else "cloud"
        elif mode != "smart":
            route, reason = remotes, "manual"
        elif hot_gpu:
            route, reason = remotes + ["ollama"], "gpu"
        else:
            route, reason = ["ollama", "ollama", *remotes], "local"
        local_error = None
        prior = False
        for name in route:
            if name == "ollama":
                if prior and isinstance(local_error, APIError) and (
                    getattr(local_error, "status_code", None) in {400, 401, 403, 404} or
                    isinstance(local_error, APIConnectionError)
                ):
                    continue
                client = self.local
                selected = model
                request = {"messages": messages, **options}
            else:
                provider = self.providers[name]
                client, selected = self.clients[name], provider.model
                if full_cloud:
                    # Mit Zustimmung: kompletter Verlauf inkl. Gedächtnis-Kontext und Werkzeugliste.
                    request = {"messages": messages, **options}
                    request.setdefault("max_tokens", 1600)
                else:
                    request = {"messages": [{"role": "system", "content": PUBLIC_SYSTEM},
                                            {"role": "user", "content": external_text}],
                               "max_tokens": 1600}
                if name == "openrouter":
                    request["extra_body"] = {"provider": {"max_price": {"prompt": 0, "completion": 0, "request": 0}}}
                if name == "groq":
                    request["reasoning_effort"] = "low"
            attempt_reason = "gpu_return" if hot_gpu and name == "ollama" else reason
            await report(name, selected, attempt_reason, False)
            try:
                if name == "ollama" and report_delta is not None:
                    result = await local_completion(client, selected, request, report_delta)
                else:
                    result = await client.chat.completions.create(model=selected, **request)
                choice = result.choices[0] if result.choices else None
                message = choice.message if choice else None
                rejected = {"content_filter"} if name == "ollama" else {"length", "content_filter"}
                if (message is None or
                        (message.tool_calls and name != "ollama" and not full_cloud) or
                        (not message.tool_calls and (not (message.content or "").strip() or
                                                     choice.finish_reason in rejected))):
                    raise BrainUnavailable("Das Modell lieferte keine vollständige Textantwort.")
            except (APIError, BrainUnavailable) as error:
                if name == "ollama":
                    local_error = error
                    prior = True
                    if reason == "local":
                        reason = "fallback"
                continue
            actual = result.model or selected
            await report(name, actual, attempt_reason, True)
            return result
        if not remote_allowed and isinstance(local_error, APIError):
            raise local_error
        if not remote_allowed and local_error is not None:
            raise local_error
        raise BrainUnavailable("Kein erreichbarer Gratisanbieter konnte diese Anfrage beantworten.")


class CloudKlient:
    """Verhält sich wie ein OpenAI-Client, schickt aber an den ersten erreichbaren Gratisanbieter.

    Für Lernfunktionen im Cloud-Modus (ohne lokales Modell). `erlaubt` entscheidet bei jedem Aufruf,
    ob der Inhalt an die Cloud darf (z. B. nur mit Zustimmung des Nutzers)."""

    def __init__(self, router, erlaubt=lambda: True):
        self.router = router
        self.erlaubt = erlaubt
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, *, model=None, messages, **options):
        if not self.erlaubt():
            raise BrainUnavailable(NUR_PC)
        namen = [name for name in ORDER if name in self.router.providers]
        if not namen:
            raise BrainUnavailable(KEIN_ANBIETER)
        letzter = None
        for name in namen:
            anfrage = dict(options)
            anfrage.setdefault("max_tokens", 1600)
            if name == "groq":
                anfrage["reasoning_effort"] = "low"
            try:
                return await self.router.clients[name].chat.completions.create(
                    model=self.router.providers[name].model, messages=messages, **anfrage)
            except APIError as error:
                letzter = error
        raise BrainUnavailable("Kein Gratisanbieter konnte die Lern-Anfrage beantworten.") from letzter
