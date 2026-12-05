from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WebArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class WebResearch(WebArgs):
    query: Annotated[str, Field(min_length=1, max_length=400)]
    mode: Literal["web", "news"] = "web"
    region: Literal["de-de", "us-en", "uk-en", "wt-wt"] = "de-de"
    freshness: Literal["d", "w", "m", "y"] | None = None


class BrowserAutopilot(WebArgs):
    operation: Literal["open", "inspect", "fill", "activate", "submit", "download", "play_youtube", "scroll", "close"]
    url: Annotated[str, Field(min_length=1, max_length=2000)] | None = None
    target: Annotated[str, Field(pattern=r"^b[1-9]\d{0,6}$")] | None = Field(default=None, description="Element-ID aus inspect der aktuellen Seite.")
    text: Annotated[str, Field(max_length=4000)] | None = None
    pixels: Annotated[int, Field(ge=-2400, le=2400)] | None = None

    @model_validator(mode="after")
    def check_fields(self):
        if (self.operation in {"open", "play_youtube"}) != (self.url is not None):
            raise ValueError("URL nur für open oder play_youtube erforderlich.")
        if (self.operation in {"fill", "activate", "submit", "download"}) != (self.target is not None):
            raise ValueError("Ziel-ID für diese Operation erforderlich.")
        if (self.operation == "fill") != (self.text is not None):
            raise ValueError("Text nur für fill erforderlich.")
        if (self.operation == "scroll") != (self.pixels is not None) or self.pixels == 0:
            raise ValueError("Für scroll sind positive oder negative Pixel erforderlich.")
        return self
