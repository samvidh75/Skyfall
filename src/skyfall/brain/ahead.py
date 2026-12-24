"""Planning past a screen change without asking the model again.

    open "Notes"
    expect "New Note"
    press #"New Note"
    type "Buy milk"

`expect "Name"` holds the lines after it back until a control with that name is
on the screen. They then run like a new turn on that screen: the newest frame
and element table, the same safety gate. They may name controls (`#"Name"`) and
press keys. Element numbers and coordinates belong to the screenshot the model
saw, so a line with those ends the plan and the model looks again.
"""

from __future__ import annotations

import re

from ..commands import LineParser, element_names

EXPECT = re.compile(r"^(?:[-*•]\s+|\d+[.)]\s+)?`?expect\s+[\"“”']([^\"“”]{1,80}?)[\"“”']`?\s*$", re.I)
_LOOSE = re.compile(r"^(?:[-*•]\s+|\d+[.)]\s+)?`?expect\b", re.I)
_NAMED = re.compile(r"^(press|click|focus|type)\s+#\s*[\"“”]([^\"“”]{1,80})[\"“”](.*)$", re.I | re.S)
_BLIND = re.compile(r"^(?:type|press|hold|release|open|wait|say|note|task|done|use|ask)\b(?!\s*#)(?!\s+mouse\b)", re.I)
EXPECT_S = 6.0
EXPECT_STILL_S = 2.0  # the new screen has not changed for this long: the control is not coming
MAX_STAGES = 4


class AheadParser(LineParser):
    """LineParser that keeps `expect` and everything after it in `later`."""

    def __post_init__(self) -> None:
        super().__post_init__()
        self.later: list[str] = []

    def _line(self, line: str) -> list:
        text = line.strip()
        if self.later or _LOOSE.match(text):
            if text and not text.startswith("```"):
                self.later.append(text)
            return []
        return super()._line(line)


def expected(line: str) -> str | None:
    m = EXPECT.match(line)
    return m[1].strip() if m else None


def _key(name: str) -> str:
    return " ".join(name.casefold().rstrip(" .…").split())


def named(table, name: str) -> list[int]:
    """Numbers of the enabled controls with exactly this name. Those in an
    open menu or dialog hide the ones behind them."""
    want = _key(name)
    live = {n: list(map(_key, element_names(el))) for n, el in table.elements.items() if el.get("enabled") is not False}
    hits = [n for n, names in live.items() if want in names]
    if not hits:  # the name with a count or a state behind it: "Mr Novak (2 new)", "Inbox, 3 unread"
        hits = [n for n, names in live.items() if any(re.match(r"\s?[(,:–—]", x[len(want):]) for x in names if x.startswith(want))]
    return [n for n in hits if table.elements[n].get("layer")] or hits


_FIELDS = re.compile(r"text ?(?:field|area|box)|textfield|textarea|combo ?box|search ?field|edit|slider|incrementor", re.I)
_LABELS = re.compile(r"static ?text|heading|group|image", re.I)


def fitting(table, hits: list[int], verb: str) -> list[int]:
    """Of several controls with one name (a label and its field), those the
    action is for: one that takes text, or one that is not just a label."""
    def role(n):
        return str(table.elements[n].get("role") or "")
    if len(hits) < 2:
        return hits
    best = [n for n in hits if _FIELDS.search(role(n))] if verb.lower() in ("type", "focus") else []
    return best or [n for n in hits if not _LABELS.search(role(n))] or hits


def resolve(lines: list[str], table) -> tuple[list[str], str]:
    """The lines that can run on this screen, with names turned into element
    numbers, and why the next one cannot ("" when all can). Lines after
    another `expect` are left for the screen they are about."""
    out: list[str] = []
    for i, line in enumerate(lines):
        if _LOOSE.match(line):
            return out + lines[i:], ""
        if m := _NAMED.match(line):
            hits = fitting(table, named(table, m[2]), m[1]) if table is not None else []
            if len(hits) != 1:
                return out, f"{len(hits) or 'no'} controls are named {m[2]!r}"
            out.append(f"{m[1]} #{hits[0]}{m[3]}")
        elif _BLIND.match(line):
            out.append(line)
        else:
            return out, f"{line[:60]!r} needs the new screenshot"
    return out, ""
