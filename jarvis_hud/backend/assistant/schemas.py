from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Title = Annotated[str, Field(min_length=1, max_length=180)]
ID = Annotated[int, Field(gt=0)]


class AssistantArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Briefing(AssistantArgs):
    pass


class Agenda(AssistantArgs):
    operation: Literal["list", "add", "finish", "cancel"]
    kind: Literal["task", "event"] | None = None
    id: ID | None = None
    title: Title | None = None
    due: Annotated[str, Field(max_length=45)] | None = Field(default=None, description="ISO-8601-Datum mit Uhrzeit. Ohne Offset gilt das konfigurierte JARVIS-Zeitzonenformat.")
    priority: Annotated[int, Field(ge=0, le=2)] = 0


class Timer(AssistantArgs):
    operation: Literal["list", "start", "remind", "cancel"]
    id: ID | None = None
    seconds: Annotated[int, Field(ge=1, le=604800)] | None = None
    title: Title | None = None


class Mail(AssistantArgs):
    operation: Literal["accounts", "inbox", "read", "draft", "drafts", "send"]
    account: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_]{1,24}$")] | None = None
    uid: Annotated[str, Field(pattern=r"^[1-9][0-9]{0,15}$")] | None = None
    speak: bool = False
    id: ID | None = None
    recipients: list[Annotated[str, Field(min_length=3, max_length=254)]] = Field(default_factory=list, max_length=8)
    subject: Annotated[str, Field(min_length=1, max_length=250)] | None = None
    body: Annotated[str, Field(min_length=1, max_length=6000)] | None = None


class Media(AssistantArgs):
    operation: Literal["status", "play", "pause", "next", "previous", "volume_get", "volume_set", "mute", "unmute"]
    target: Literal["active", "spotify", "youtube"] = "active"
    value: Annotated[int, Field(ge=0, le=100)] | None = None
