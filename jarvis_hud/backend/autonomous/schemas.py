import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Handle = Annotated[int, Field(gt=0, le=2**53 - 1)]
Label = Annotated[str, Field(min_length=1, max_length=250)]
Text = Annotated[str, Field(min_length=1, max_length=1000)]
Target = Annotated[str, Field(min_length=1, max_length=1024)]
COMMAND = re.compile(
    r"^(?:bitte\s+)?(?:öffne|oeffne|starte|open|launch)\s+(?:(?:(?:das|die)\s+)?(?:programm|app|program)\s+)?"
    r'(?P<app>„[^“]+“|"[^"]+"|.+?)\s+(?:und|and)\s+(?:(?:erledige(?:\s+(?:die\s+)?aufgabe)?|do(?:\s+the\s+task)?)\s*[:：]?\s+)?(?P<goal>.+)$',
    re.I | re.S,
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class InspectApp(Strict):
    hwnd: Handle | None = None
    app: Target | None = None
    question: Text = "Beschreibe Zustand, sichtbare Bedienelemente und eventuelle Fehlermeldungen."


class AutonomousTask(Strict):
    app: Target
    goal: Annotated[str, Field(min_length=1, max_length=3000)]
    hwnd: Handle | None = None

    @classmethod
    def from_text(cls, text):
        match = COMMAND.fullmatch(text)
        if match is None:
            return None
        app = match["app"].strip().strip('"„“')
        return cls(app=app, goal=match["goal"].strip())


class Planned(Strict):
    summary: Label
    expected: Label


class Invoke(Planned):
    action: Literal["invoke"]
    element: Label


class SetValue(Planned):
    action: Literal["set_value"]
    element: Label
    text: Text


KeyName = Literal["Tab", "Shift+Tab", "Enter", "Escape", "Ctrl+A", "Ctrl+S", "Backspace", "Delete", "Up", "Down", "Left", "Right"]


class Key(Planned):
    action: Literal["key"]
    key: KeyName


class Visual(Planned):
    action: Literal["visual_click"]
    target: Label


class VisualType(Planned):
    action: Literal["visual_type"]
    target: Label
    text: Text


class Scroll(Planned):
    action: Literal["scroll"]
    direction: Literal["up", "down"]
    lines: Annotated[int, Field(ge=1, le=12)] = 3


class Read(Planned):
    action: Literal["read_local"]
    path: Target
    operation: Literal["read", "list"]


class Learn(Planned):
    action: Literal["learn"]
    need: Text
    example: Text


class Terminal(Planned):
    action: Literal["finish", "blocked", "wait"]


class NextStep(Strict):
    step: Annotated[Invoke | SetValue | Key | Visual | VisualType | Scroll | Read | Learn | Terminal, Field(discriminator="action")]


class Check(Strict):
    status: Literal["confirmed", "unclear", "failed"]
    goal_reached: bool
    evidence: Label
