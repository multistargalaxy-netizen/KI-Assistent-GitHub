import json
import re
import unicodedata
from uuid import uuid4

OWNER = "owner"
LIMIT = 8
SIR = re.compile(r"\bsir\b", re.I)
_LEAD = re.compile(r"(?m)(^|[.!?:„\"]\s*)sir\s*[,!.:]?\s+(\w)", re.I)
_TAIL = re.compile(r"[,\s]*\bsir\b(?=\s*(?:[.,!?;:)\]–\-]|$))", re.I)
_REST = re.compile(r"\s*\bsir\b[,]?", re.I)


def personal_text(text, name):
    """„Sir“ gegen die eigene Anrede tauschen oder – ohne Anrede – sauber entfernen."""
    if not isinstance(text, str) or not SIR.search(text):
        return text
    if name:
        return SIR.sub(name, text)
    text = _LEAD.sub(lambda match: match[1] + match[2].upper(), text)
    text = _TAIL.sub("", text)
    text = _REST.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", text).replace(" ,", ",").replace(" .", ".")


def address_of(profile):
    """Wie die Person angesprochen werden möchte: eigene Anrede, sonst Rufname, sonst ohne Anrede."""
    if not profile:
        return ""
    return profile.get("anrede") or profile.get("name") or ""


def field(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or any(
        unicodedata.category(char).startswith("C") for char in value
    ):
        raise ValueError("Bitte einen kurzen Namen und optional einen Herkunftsort eingeben.")
    value = " ".join(value.split())
    if required and not value:
        raise ValueError("Bitte gib einen Namen ein.")
    return value


class People:
    def __init__(self, path, save):
        self.path = path
        self.save = save
        self.profiles = {OWNER: {"name": "", "origin": "", "anrede": ""}}
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(values, dict) or OWNER not in values or len(values) > LIMIT:
                return
            self.profiles = {
                key: {"name": field(value["name"], 50), "origin": field(value["origin"], 80),
                      "anrede": field(value.get("anrede", ""), 50)}
                for key, value in values.items() if key == OWNER or re.fullmatch(r"[a-f0-9]{32}", key)
            }
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def change(self, key, *, remove=False, name="", origin="", anrede=None):
        values = self.profiles.copy()
        if remove:
            if key == OWNER or key not in values:
                raise ValueError("Dieses Personenprofil kann nicht gelöscht werden.")
            del values[key]
        else:
            if key is None:
                if len(values) >= LIMIT:
                    raise ValueError("Es sind höchstens acht Personenprofile möglich.")
                key = uuid4().hex
            elif key not in values:
                raise ValueError("Das Personenprofil ist nicht mehr vorhanden.")
            name = field(name, 50, required=key != OWNER)
            origin = field(origin, 80)
            if name and any(value["name"].casefold() == name.casefold() for item, value in values.items() if item != key):
                raise ValueError("Dieser Name wird bereits verwendet. Verwende einen eindeutigen Rufnamen.")
            if anrede is None:
                anrede = values.get(key, {}).get("anrede", "")
            anrede = field(anrede, 50)
            if re.fullmatch(r"(?i)sir", anrede):
                anrede = ""
            values[key] = {"name": name, "origin": origin, "anrede": anrede}
        data = json.dumps(values, ensure_ascii=False).encode("utf-8")
        self.save(self.path, lambda file: file.write(data))
        self.profiles = values
        return key
