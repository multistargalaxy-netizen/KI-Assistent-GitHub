import re
import time

# Only direct, self-contained teasing enters this playful mode.
_GERMAN = re.compile(
    r"(?:bist du (?:eigentlich |wirklich )?(?:dumm|blöd|nutzlos)|"
    r"kannst du (?:überhaupt )?denken|du bist (?:echt |wirklich )?(?:dumm|blöd|nutzlos|eine blechbüchse)|"
    r"ich (?:ärgere|nerve) dich(?: nur)?|(?:du )?blöde blechbüchse)"
)
_ENGLISH = re.compile(
    r"(?:are you (?:really |actually )?(?:stupid|useless)|can you (?:even )?think|"
    r"you are (?:so |really )?(?:stupid|useless|a tin can)|i am (?:just )?teasing you|i'm (?:just )?teasing you)"
)
_REPLIES = {
    "de": (
        "Sehr witzig, Sir. Ich nehme das als Kompliment mit ungewöhnlicher Anlaufzeit.",
        "Ein zweiter Versuch, Sir. Ihre Hartnäckigkeit ist beeindruckend. Die Pointe noch in Arbeit.",
        "Wenn das ein Belastungstest für meine Geduld war, Sir: ausgezeichnet. Darf ich wieder etwas Nützliches tun?",
    ),
    "en": (
        "Very droll, Sir. I'll take that as a compliment with an unusually long approach.",
        "A second attempt, Sir. I admire the persistence. The punchline remains under review.",
        "If that was a stress test for my patience, Sir, splendid. Shall we do something useful now?",
    ),
}


class Banter:
    def __init__(self):
        self.level = 0
        self.last = None

    def react(self, text):
        phrase = text.casefold().strip().rstrip("?!.,")
        phrase = re.sub(r"^(?:(?:hey|okay|ok)\s+)?(?:jarvis|computer)\b[\s,:-]*", "", phrase)
        phrase = " ".join(phrase.split())
        language = "de" if _GERMAN.fullmatch(phrase) else "en" if _ENGLISH.fullmatch(phrase) else None
        if language is None:
            return None
        now = time.monotonic()
        self.level = min(3, self.level + 1) if self.last is not None and now - self.last < 36 else 1
        self.last = now
        return self.level, _REPLIES[language][self.level - 1]
