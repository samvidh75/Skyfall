"""Which steps of a request are ordinary work.

Without a decider key the risk check only reads words, so "make a note: buy
milk" looked like a purchase and every step asked. What the user dictates into
their own note is text. Sending, posting, paying, deleting and credentials are
untouched: any such word outside the dictated text still asks.
"""

from __future__ import annotations

import re

from ..commands import Command

# Places where written text stays with the user.
_PRIVATE_PLACE = re.compile(
    r"\b(?:(?:apple )?notes?|reminders?|to-?do(?: list)?|textedit|text edit|stickies|sticky note|shopping list|checklist)\b", re.I)
_DICTATED = re.compile(
    r"\b(?:write|writes|writing|type|typing|jot(?: down)?|note down|add|saying|(?:that|which) says|remind me to|reminder to|"
    r"called|titled|named)\b\s*:?\s*(?P<body>[^\n.;]+)", re.I)
# The rest of the request after the dictated words: "write buy milk and send it to Bob".
_NEXT = re.compile(
    r"(?:,\s*|\s+)(?:and|then|after that|&)\s+|,\s*(?=(?:send|share|post|e-?mail|mail|delete|submit|publish|forward|reply|pay|transfer|erase|remove)\b)", re.I)
_TYPED = re.compile(r'\b(type(?: #\d+)?) "(?:[^"\\]|\\.)*"')

_NEW_ITEM = ({"cmd", "n"}, {"cmd", "shift", "n"}, {"cmd", "s"}, {"cmd", "b"}, {"cmd", "i"}, {"cmd", "u"}, {"cmd", "shift", "z"})


def typed_removed(text: str) -> str:
    return _TYPED.sub(r"\1", text)


def _task(line: str) -> str:
    def keep(m):
        cut = _NEXT.search(m["body"])
        return m[0][: m.start("body") - m.start()] + (m["body"][cut.start():] if cut else "")
    return _DICTATED.sub(keep, line)


def without_dictation(text: str) -> str:
    """The request without the words it asks to write into a private note.
    Only a note's own words go: after "and" or "then" the request goes on."""
    lines = text.split("\n")
    task = next((i for i, line in enumerate(lines) if line.startswith("Task: ")), None)
    if task is None or not _PRIVATE_PLACE.search(lines[task]):
        return text
    lines[task] = _task(lines[task])
    return typed_removed("\n".join(lines))


def opens_app(cmd: Command) -> bool:
    """`open "Notes"`: an app by name, no address and no file."""
    return cmd.verb == "open" and re.fullmatch(r"[\w][\w +&'-]{0,48}", str(cmd.args.get("text") or "")) is not None


def starts_or_formats(cmd: Command) -> bool:
    return cmd.verb == "press" and set(cmd.args["keys"]) in _NEW_ITEM


def opens_document(cmd: Command) -> bool:
    return cmd.verb == "open" and re.fullmatch(
        r"(?:apple )?notes|text ?edit|(?:apple )?pages|(?:microsoft )?word|obsidian|bear", str(cmd.args.get("text") or "").strip(), re.I) is not None


_READS = re.compile(r"^(?:(?:hey |ok )?(?:skyfall|boss ?mouse)[, ]+)?(?:please |can you |could you )?(?:read|summari[sz]e|explain|describe|translate|what|who|why|how|which|"
                    r"tell me (?:what|who|why|how|about|if|whether))\b", re.I)
_DOES = re.compile(r"\b(?:send|post|publish|share|upload|submit|reply|forward|e?mail|message|text|delete|remove|erase|trash|clear|empty|pay|buy|order|book|"
                   r"purchase|subscribe|save|write|type|fill|enter|press|click|tap|close|quit|open|play|search|make|create|add|put|copy|paste|move|"
                   r"rename|install|download|sign|log|like|follow|accept|approve|confirm|run|start|turn|set|then)\b", re.I)


def only_reads(request: str) -> bool:
    """The user asked to read or explain, and for nothing to be done. A step
    that sends, pays or deletes then comes from a page, not from the user."""
    return bool(_READS.match(request.strip())) and not _DOES.search(request)
