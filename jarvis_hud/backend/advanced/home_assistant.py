from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

Entity = Annotated[str, Field(pattern=r"^[a-z0-9_]+\.[a-z0-9_]+$", max_length=128)]
SWITCHABLE = {"light", "switch", "fan", "input_boolean"}
VISIBLE = SWITCHABLE | {"scene", "sensor", "binary_sensor", "climate"}


class HomeAssistantArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation: Literal["discover", "state", "turn_on", "turn_off", "activate_scene"]
    entity_id: Entity | None = None
    query: Annotated[str, Field(min_length=1, max_length=100)] | None = None

    @model_validator(mode="after")
    def check_target(self):
        if self.operation == "discover":
            if self.entity_id:
                raise ValueError("Für discover einen optionalen Suchbegriff statt einer Entity-ID verwenden.")
            return self
        if not self.entity_id or self.query is not None:
            raise ValueError("Eine eindeutige Entity-ID ist erforderlich.")
        domain, _ = self.entity_id.split(".")
        allowed = (VISIBLE if self.operation == "state" else
                   {"scene"} if self.operation == "activate_scene" else SWITCHABLE)
        if domain not in allowed:
            raise ValueError("Diese Aktion ist für die angegebene Entity-Domäne nicht verfügbar.")
        return self

    @property
    def changes_state(self):
        return self.operation not in {"discover", "state"}


class HomeAssistant:
    def __init__(self, client, url, token):
        try:
            parsed = urlsplit(url)
            valid = (parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username
                     and parsed.password is None and not parsed.query and not parsed.fragment)
            _ = parsed.port
        except ValueError:
            valid = False
        self.url = url.rstrip("/") if valid and token else None
        self.token = token
        self.client = client

    @property
    def enabled(self):
        return self.url is not None

    async def request(self, method, path, **kwargs):
        if not self.enabled:
            raise ValueError("Home Assistant ist nicht eingerichtet.")
        try:
            response = await self.client.request(
                method, self.url + "/api/" + path,
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=8, follow_redirects=False, **kwargs,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            raise ValueError("Home Assistant konnte die Anfrage nicht erfolgreich abschließen.") from None

    @staticmethod
    def summary(item):
        attributes = item.get("attributes") or {}
        return {key: value for key, value in {
            "entity_id": item["entity_id"], "name": attributes.get("friendly_name"),
            "state": item.get("state"), "unit": attributes.get("unit_of_measurement"),
        }.items() if isinstance(value, str)}

    async def run(self, args):
        if args.operation == "discover":
            items = await self.request("GET", "states")
            query = (args.query or "").casefold()
            matches = []
            for item in items:
                entity = self.summary(item)
                if entity["entity_id"].split(".")[0] in VISIBLE and query in (
                    entity["entity_id"] + " " + entity.get("name", "")
                ).casefold():
                    matches.append(entity)
            return {"entities": matches[:35], "truncated": len(matches) > 35}
        if args.operation == "state":
            return self.summary(await self.request("GET", f"states/{args.entity_id}"))
        domain, _ = args.entity_id.split(".")
        service = "turn_on" if args.operation == "activate_scene" else args.operation
        await self.request("POST", f"services/{domain}/{service}", json={"entity_id": args.entity_id})
        return {"entity_id": args.entity_id, "service": f"{domain}.{service}", "requested": True}
