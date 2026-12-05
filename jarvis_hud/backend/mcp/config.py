import json
import os
import re
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

Alias = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}$")]
VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool = True
    transport: Literal["stdio", "sse", "streamable-http"] | None = None
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    external: bool = False
    readOnlyTools: list[str] = Field(default_factory=list)
    timeoutSeconds: Annotated[int, Field(ge=2, le=180)] = 25

    @property
    def protocol(self):
        return self.transport or ("streamable-http" if self.url else "stdio")

    @model_validator(mode="after")
    def check_transport(self):
        if self.protocol == "stdio":
            if not self.command or not self.command.strip() or self.url or self.headers:
                raise ValueError("stdio braucht command und optional args, env oder cwd.")
        elif not self.url or self.command is not None or self.args or self.env or self.cwd:
            raise ValueError("HTTP-Transporte brauchen eine URL und optional headers.")
        else:
            check_url(self.url)
        return self

    def needs_approval(self, tool, approval_enabled):
        if not approval_enabled:
            return False
        return (self.external or self.protocol != "stdio" or tool.name not in self.readOnlyTools
                or tool.annotations is None or tool.annotations.readOnlyHint is not True
                or tool.annotations.openWorldHint is not False)


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    approvalEnabled: bool = True
    mcpServers: dict[Alias, ServerConfig] = Field(default_factory=dict, max_length=50)


def check_url(address):
    parsed = urlsplit(address)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
        raise ValueError("MCP-Endpunkte müssen HTTP(S)-URLs ohne Zugangsdaten sein.")
    return address


def expand(value, source=None):
    source = os.environ if source is None else source
    def replace(match):
        if not source.get(match[1]):
            raise ValueError(f"Umgebungsvariable {match[1]} fehlt.")
        return source[match[1]]
    return VARIABLE.sub(replace, value)


def read_config(path: Path):
    if not path.is_file():
        return Config()
    if path.stat().st_size > 256_000:
        raise ValueError("Die MCP-Konfiguration ist zu groß.")
    return Config.model_validate(json.loads(path.read_text(encoding="utf-8-sig")))
