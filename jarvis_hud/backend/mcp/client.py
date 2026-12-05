import asyncio
import hashlib
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.sse import sse_client
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from referencing import Registry

from .config import Config, check_url, expand as expand_value, read_config

LOG = logging.getLogger("uvicorn.error")


def http_client(**options):
    return httpx.AsyncClient(trust_env=False, **options)


@asynccontextmanager
async def transport(config, root, environment=None):
    def expand(value):
        return expand_value(value, environment)

    if config.protocol == "stdio":
        cwd = root / expand(config.cwd) if config.cwd else root
        params = StdioServerParameters(command=expand(config.command), args=[expand(arg) for arg in config.args],
                                      env={key: expand(value) for key, value in config.env.items()}, cwd=cwd)
        with open(os.devnull, "w", encoding="utf-8") as stderr:
            async with stdio_client(params, errlog=stderr) as (read, write):
                yield read, write
    elif config.protocol == "sse":
        headers = {key: expand(value) for key, value in config.headers.items()}
        async with sse_client(check_url(expand(config.url)), headers=headers, timeout=config.timeoutSeconds,
                              httpx_client_factory=http_client) as (read, write):
            yield read, write
    else:
        headers = {key: expand(value) for key, value in config.headers.items()}
        async with http_client(headers=headers, timeout=httpx.Timeout(300, connect=config.timeoutSeconds)) as client:
            async with streamable_http_client(check_url(expand(config.url)), http_client=client) as (read, write, _):
                yield read, write


def tool_name(alias, name):
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", alias + "_" + name)[:43]
    digest = hashlib.sha256(f"{alias}\0{name}".encode()).hexdigest()[:12]
    return f"mcp_{stem}_{digest}"


@dataclass(frozen=True)
class Binding:
    server: object
    tool: types.Tool

    @property
    def name(self):
        return tool_name(self.server.alias, self.tool.name)

    @property
    def approval(self):
        return self.server.config.needs_approval(self.tool, self.server.approval_enabled)

    def schema(self):
        return {"type": "function", "function": {
            "name": self.name,
            "description": f"MCP {self.server.alias} / {self.tool.name}: {(self.tool.description or '')[:1100]}",
            "parameters": self.tool.inputSchema,
        }}

    def arguments(self, raw):
        if not isinstance(raw, str) or len(raw) > 40000:
            raise ValueError("MCP-Argumente fehlen oder sind zu groß.")
        try:
            values = json.loads(raw)
            if not isinstance(values, dict):
                raise ValueError("Kein Objekt")
            json.dumps(values, allow_nan=False)
            validator = Draft202012Validator(self.tool.inputSchema, registry=Registry())
            if not validator.is_valid(values):
                raise ValueError("Ungültige Parameter")
        except Exception as error:
            raise ValueError("Die MCP-Argumente entsprechen nicht dem veröffentlichten JSON-Schema.") from error
        return values


def result_payload(result):
    chunks = []
    remaining = 12000
    for part in result.content[:30]:
        if isinstance(part, types.TextContent):
            text = part.text
        elif isinstance(part, types.ResourceLink):
            text = f"Ressource: {part.name} · {part.uri}"
        elif isinstance(part, types.EmbeddedResource) and isinstance(part.resource, types.TextResourceContents):
            text = f"Ressource: {part.resource.uri}\n{part.resource.text}"
        else:
            text = f"[MCP-Inhalt vom Typ {part.type}; für das Textmodell ausgelassen]"
        if remaining <= 0:
            break
        chunks.append(text[:remaining])
        remaining -= len(chunks[-1])
    output = {"isError": bool(result.isError), "content": chunks}
    if result.structuredContent is not None and remaining > 0:
        data = json.dumps(result.structuredContent, ensure_ascii=False)
        if len(data) <= remaining:
            output["structuredContent"] = result.structuredContent
        else:
            output["structuredPreview"] = data[:remaining]
    return output


class Connection:
    def __init__(self, alias, config, root, changed, approval_enabled, environment=None):
        self.alias = alias
        self.config = config
        self.root = root
        self.changed = changed
        self.approval_enabled = approval_enabled
        self.environment = environment
        self.status = "connecting" if config.enabled else "disabled"
        self.error = None
        self.binding = {}
        self.session = None
        self.refresh = asyncio.Event()
        self.task = None

    def update(self, status, error=None):
        if (self.status, self.error) != (status, error):
            self.status, self.error = status, error
            self.changed()

    async def notified(self, message):
        if isinstance(message, types.ServerNotification) and isinstance(message.root, types.ToolListChangedNotification):
            self.refresh.set()

    async def discover(self, session):
        cursor = None
        seen = set()
        found = {}
        for _ in range(100):
            page = await session.list_tools(cursor=cursor) if cursor else await session.list_tools()
            for item in page.tools:
                try:
                    if not item.name or len(json.dumps(item.inputSchema)) > 48000 or item.inputSchema.get("type") not in {None, "object"}:
                        continue
                    Draft202012Validator.check_schema(item.inputSchema)
                except (SchemaError, TypeError):
                    continue
                new = Binding(self, item)
                prior = self.binding.get(new.name)
                found[new.name] = prior if prior and prior.tool == item else new
            cursor = page.nextCursor
            if not cursor:
                break
            if cursor in seen:
                raise ValueError("MCP-Server wiederholt einen Ergebnisseiten-Cursor.")
            seen.add(cursor)
        else:
            raise ValueError("Zu viele Ergebnisseiten bei MCP tools/list.")
        if found != self.binding:
            self.binding = found
            self.changed()

    async def run(self):
        limit = self.config.timeoutSeconds
        while True:
            self.update("connecting")
            self.refresh.clear()
            try:
                async with asyncio.timeout(limit) as startup, transport(self.config, self.root, self.environment) as (read, write):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=limit),
                                             message_handler=self.notified) as session:
                        await session.initialize()
                        await self.discover(session)
                        startup.reschedule(None)
                        self.session = session
                        self.update("online")
                        while True:
                            try:
                                await asyncio.wait_for(self.refresh.wait(), timeout=25)
                            except TimeoutError:
                                pass
                            self.refresh.clear()
                            await asyncio.wait_for(self.discover(session), timeout=limit)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                LOG.info("MCP %s offline (%s)", self.alias, type(error).__name__)
                self.update("offline", "Verbindung fehlgeschlagen oder beendet. Prüfe Startbefehl, Endpunkt und Zugangsdaten.")
            finally:
                self.session = None
                if self.binding:
                    self.binding = {}
                    self.changed()
            await asyncio.sleep(10)

    async def call(self, item, arguments):
        session = self.session
        if session is None or self.binding.get(item.name) is not item:
            raise ValueError("Das MCP-Tool ist nach einem Verbindungs- oder Werkzeugwechsel nicht mehr aktuell.")
        try:
            result = await asyncio.wait_for(session.call_tool(item.tool.name, arguments),
                                            timeout=self.config.timeoutSeconds)
        except Exception as error:
            raise RuntimeError("Der MCP-Aufruf wurde nicht bestätigt. Prüfe den Server, bevor du den Auftrag wiederholst.") from error
        return result_payload(result)

    def view(self):
        return {"id": self.alias, "transport": self.config.protocol, "status": self.status, "error": self.error,
                "tools": [{"name": binding.tool.name, "id": binding.name, "approval": binding.approval}
                          for binding in self.binding.values()]}


class Manager:
    def __init__(self, path: Path, environment=None):
        self.path = path
        self.config = Config()
        self.connections = {}
        self.revision = 0
        self.error = None
        self.job = None
        self.environment = environment

    def changed(self):
        self.revision += 1

    def status(self):
        return {"servers": [server.view() for server in self.connections.values()], "error": self.error,
                "approvalEnabled": self.config.approvalEnabled, "reloading": self.job is not None}

    def request_reload(self, alias=None):
        if self.job is not None:
            return
        self.job = asyncio.create_task(self.reload(alias))
        self.changed()

    async def reload(self, alias):
        try:
            try:
                config = await asyncio.to_thread(read_config, self.path)
            except (OSError, ValueError):
                self.error = "mcp_servers.json konnte nicht geladen werden. Prüfe JSON, Servernamen und Transportfelder."
                return
            self.error = None
            previous = self.connections
            # A global policy change must reach every live connection.
            restart_all = alias is None or config.approvalEnabled != self.config.approvalEnabled
            if alias is not None and alias not in config.mcpServers and alias not in previous:
                self.error = "Der MCP-Server wurde in der Konfiguration nicht gefunden."
                return
            updated = {}
            closing = []
            for name, old in previous.items():
                if restart_all or name == alias:
                    if old.task is not None:
                        old.task.cancel()
                        closing.append(old.task)
                else:
                    updated[name] = old
            for name, options in config.mcpServers.items():
                if restart_all or name == alias:
                    updated[name] = Connection(name, options, self.path.parent, self.changed,
                                               config.approvalEnabled, self.environment)
            self.connections = updated
            self.config = config
            self.changed()
            if closing:
                await asyncio.gather(*closing, return_exceptions=True)
            for server in updated.values():
                if server.task is None and server.config.enabled:
                    server.task = asyncio.create_task(server.run())
        finally:
            self.job = None
            self.changed()

    async def close(self):
        if self.job:
            await self.job
        tasks = [server.task for server in self.connections.values() if server.task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def schemas(self):
        return [tool.schema() for server in self.connections.values() if server.status == "online"
                for tool in server.binding.values()]

    def get(self, name):
        return next((server.binding[name] for server in self.connections.values()
                     if server.status == "online" and name in server.binding), None)

    async def call(self, item, args):
        if self.get(item.name) is not item:
            raise ValueError("Der MCP-Server oder das Werkzeug wurde seit der Freigabe neu geladen.")
        return await item.server.call(item, args)
