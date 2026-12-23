"""Conservative speech-only corrections. Never generate an action from history."""

import re
from difflib import SequenceMatcher

from .. import instant
from .utterance import is_stop

NEGATIVE = re.compile(r"\b(?:don['’]?t|do not|not|never|no|cancel|stop|avoid|except|without|cannot|can['’]?t)\b", re.I)
LITERAL = re.compile(
    r'\b(?:type|write|dictate|paste|insert|message|text me|email|send|password|delete|transfer|buy|pay|quote|spell)\b|["“”@/:=]',
    re.I,
)
FILLER = re.compile(r"^(?:(?:um+|uh+|erm+|(?:hey )?(?:skyfall|boss ?mouse)|please|could you|can you|would you)[, ]+)+", re.I)
ACTION = re.compile(
    r"^(?:open|launch|play|watch|search|look up|show|calculate|what is|actually|instead|change that to)\b", re.I
)
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(text):
    if re.fullmatch(r"\d{1,9}", text):
        return int(text)
    tokens = text.lower().replace("-", " ").split()
    if not tokens:
        return None
    if tokens.count("thousand") == 1:
        i = tokens.index("thousand")
        left = number(" ".join(tokens[:i]))
        tail = tokens[i+1:]
        if tail and tail[0] == "and" and len(tail) > 1:
            tail = tail[1:]
        right = number(" ".join(tail)) if tail else 0
        if left and left < 1000 and right is not None and right < 1000:
            return 1000 * left + right
        return None
    base = 0
    if len(tokens) >= 2 and tokens[0] in ONES[1:10] and tokens[1] == "hundred":
        base = 100 * ONES.index(tokens[0])
        tokens = tokens[2:]
        if not tokens:
            return base
        if tokens[0] == "and":
            tokens = tokens[1:]
    if len(tokens) == 1 and tokens[0] in ONES:
        return base + ONES.index(tokens[0])
    if tokens and tokens[0] in TENS:
        base += 10 * (2 + TENS.index(tokens[0]))
        if len(tokens) == 1:
            return base
        if len(tokens) == 2 and tokens[1] in ONES[1:10]:
            return base + ONES.index(tokens[1])
    return None


def similar(a, b):
    return SequenceMatcher(None, re.sub(r"\W", "", a.lower()), re.sub(r"\W", "", b.lower())).ratio()


def application(name):
    key = name.casefold()
    if key in instant._MAC_APPS:
        return name
    if key in ("sticky", "sticky's", "sticky’s", "stikeys"):
        return "Stickies"
    # Unique single insertion, substitution or deletion on longer names.
    choices = {
        v
        for k, v in instant._MAC_APPS.items()
        if len(key) >= 6
        and len(k) >= 6
        and key[0] == k[0]
        and abs(len(k) - len(key)) <= 1
        and similar(k, key) >= 1 - 1 / max(len(k), len(key)) - 1e-6
        and " " not in key
    }
    return choices.pop() if len(choices) == 1 else name


class UnclearSpeech(Exception):
    """Two local decoders heard different targets. No command should be sent."""


def app_group(text):
    # In an explicit app list, a dropped plural is common. Require another known app.
    m = re.fullmatch(r"(open|launch) ([a-z]+) and ([a-z]+)( in (?:the )?background)?([.!?]*)", text, re.I)
    if not m:
        return text
    left, right = m[2].lower(), m[3].lower()
    known = instant._MAC_APPS
    if left not in known and right not in known:
        return text

    def resolve(word):
        return known.get(word) or known.get(word + "s")

    a, b = resolve(left), resolve(right)
    if not a or not b or (left in known and right in known):
        return text
    return f"{m[1]} {a} and {b}{m[4] or ''}{m[5]}"


def refine(text):
    if len(text) > 260 or not text.isprintable() or NEGATIVE.search(text) or LITERAL.search(text):
        return text
    cleaned = FILLER.sub("", text)
    if not ACTION.match(cleaned):
        return text
    text = re.sub(r"^(open|launch|play|search|calculate)[, ]+(?:uh+[, ]+|um+[, ]+)?\1\b", r"\1", cleaned, flags=re.I)
    text = re.sub(r"^(open|launch|play|search|calculate)[, ]+(?:uh+|um+|erm+)[, ]+", r"\1 ", text, flags=re.I)
    if re.match(r"^(calculate|what is) ", text, re.I):
        text = re.sub(r"\bmultiplied by\b", "times", text, flags=re.I)
        parts = re.split(r",? and (?:then )?(?=calculate )", text, flags=re.I)
        if 1 < len(parts) <= 4:
            return " and ".join(refine(part) for part in parts)
    text = app_group(text)
    m = re.fullmatch(r"(calculate|what is) (.+?) (times|plus|minus|divided by|percent of) (.+?)[.!?]*", text, re.I)
    if m:
        a, b = number(m[2]), number(m[4])
        if a is not None and b is not None:
            return f"{m[1]} {a} {m[3]} {b}"
    m = re.fullmatch(
        r"((?:(?:actually|instead|change that to)[, ]+)?(?:open|launch) )([a-z’']+)(?: instead of ([a-z’']+))?([.!?]*)",
        text,
        re.I,
    )
    if m:
        name = application(m[2])
        if m[3]:
            old = application(m[3])
            if (
                name.casefold() in instant._MAC_APPS
                and old.casefold() in instant._MAC_APPS
                and name.casefold() != old.casefold()
            ):
                return m[1] + name + m[4]
        else:
            return m[1] + name + m[4]
    # Require both the show and a matching creator before normalizing a name.
    m = re.fullmatch(
        r"((?:play|watch|show|search youtube for|open youtube in chrome and play) )([a-z ’']{3,24}?) (india[a-z'’]* (?:got|god|dot) [a-z ]{4,10}?)( on (?:you ?tube|yt)(?: in chrome)?|[.!?]*)([.!?]*)",
        text,
        re.I,
    )
    if m and similar(m[3], "Indias got latent") >= 0.82 and similar(m[2], "Samay Rainas") >= 0.62:
        return m[1] + "Samay Raina’s India’s Got Latent" + m[4] + m[5]
    return text


def reconcile(first, second):
    """Only accept an alternative app spelling with matching intent and context."""
    if not first or LITERAL.search(first) or NEGATIVE.search(first):
        return first
    if not second:
        if re.match(r"^(open|launch|actually|instead)\b", refine(first), re.I) and not instant.background_apps(
            refine(first)
        ):
            return ""
        return first
    if NEGATIVE.search(second) or is_stop(second):
        return ""
    a, b = refine(first), refine(second)
    if a.casefold().strip(" .!?") == b.casefold().strip(" .!?"):
        return first
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return ""
    if instant.background_apps(a) and instant.background_apps(b):
        return first if instant.background_apps(a) == instant.background_apps(b) else ""
    if re.match(r"^(open|launch) ", a, re.I) and instant.background_apps(b) and not re.search(r"\d", a):
        x, y = a.lower().strip(" .!?").split(), b.lower().strip(" .!?").split()
        if len(x) == len(y) and x[0] == y[0] and len(x) >= 4:
            diff = [(u, v) for u, v in zip(x, y) if u != v]
            if len(diff) == 1 and diff[0][1] in instant._MAC_APPS and similar(*diff[0]) >= 0.6:
                return second
    if re.match(r"^(?:open|launch) ", a, re.I) and not instant.background_apps(a):
        if similar(a, b) < 0.90:
            return ""
    if re.match(r"^(?:actually[, ]+|instead[, ]+|change that to[, ]+)(open|launch) ", a, re.I):
        return ""
    if similar(a, b) < 0.58:
        return ""
    return first
