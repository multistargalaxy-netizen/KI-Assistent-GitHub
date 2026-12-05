BESCHREIBUNG = "Erzählt einen zufälligen Programmierer-Witz"
MUSTER = r"\berz(?:ä|ae)hl\w*\s+(?:mir\s+)?(?:doch\s+)?(?:mal\s+)?(?:einen|nen|'nen)\s+witz\b"

WITZE = [
    "Warum verwechseln Programmierer Halloween und Weihnachten? Weil Oct 31 gleich Dec 25 ist.",
    "Wie viele Programmierer braucht man, um eine Glühbirne zu wechseln? Keinen, das ist ein Hardwareproblem.",
    "Ein SQL-Statement geht in eine Bar, sieht zwei Tische und fragt: Darf ich euch joinen?",
    "Warum mögen Programmierer die Natur nicht? Zu viele Bugs.",
    "Es gibt 10 Arten von Menschen: die, die Binär verstehen, und die, die es nicht tun.",
    "Warum tragen Programmierer Brillen? Weil sie nicht C sharp sehen.",
    "Mein Code funktioniert nicht und ich weiß nicht warum. Mein Code funktioniert und ich weiß nicht warum.",
    "Warum ging der Programmierer pleite? Er hat seinen ganzen Cache ausgegeben.",
    "Warum war der JavaScript-Entwickler traurig? Weil er nicht wusste, wie man null fühlt.",
    "Ein Programmierer geht einkaufen. Seine Frau sagt: Hol ein Brot, und wenn es Eier gibt, bring sechs. Er kommt mit sechs Broten zurück.",
]


def ausfuehren(text: str) -> str:
    import random
    return f"Sehr wohl, Sir: {random.choice(WITZE)}"
