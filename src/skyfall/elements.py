"""Accessibility element tables from the client (`ax.elements`, PROTOCOL.md).

The client reads the target app's accessibility tree into a numbered table
(id, role, name, value, enabled, rect in the frame's pixels) and pushes it
when it changes. The planner gets it next to the screenshot and may act on an
element by id (`press #12`, `type #7 "Jev"`, `focus #3`) instead of guessing
pixels. The client re-reads the element before acting and refuses with
`stale_target` when its role, name or frame changed since the table.

Privacy: tables are accepted from a client that limits capture and input to
one target app (it reads only that app's process), or from a whole-screen
Background client with `ax.elements.front`: it reads the app in use, only while
a task runs, and lists only controls no other window covers. Elements whose
centre is outside the frame are dropped here as well, so nothing the
screenshot does not show reaches a model through the table.
"""

from __future__ import annotations

import asyncio
import dataclasses
import time
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from .commands import element_name, element_role, quote

FRONT_ELEMENTS = "ax.elements.front"  # client capability: tables without a target app
MAX_ELEMENTS = 150  # what the prompt may carry; the client sends at most this many
MAX_WIRE_ELEMENTS = 300  # a table longer than this is refused outright
MAX_TEXT = 200
MAX_SEEN = 120  # lines of text read in the picture
PROMPT_VALUE_CHARS = 60
# help: the AX help text (tooltip); ancestor: the nearest named ancestor of an
# element without a name of its own; dialog: the title and text of the dialog,
# sheet or alert around it. The safety gate reads all three.
TEXT_KEYS = ("title", "label", "placeholder", "id", "value", "help", "ancestor", "dialog")
# layer: the open menu, popover, sheet or dialog an element sits in. The
# client lists those elements first; the prompt marks them, so the model
# targets what is on top instead of a control behind it with the same name.
LAYERS = ("menu", "popover", "sheet", "dialog")
ACTIONABLE = {
    "AXButton",
    "AXCheckBox",
    "AXRadioButton",
    "AXMenuItem",
    "AXMenuButton",
    "AXPopUpButton",
    "AXLink",
    "AXDisclosureTriangle",
    "AXTab",
    "AXTextField",
    "AXTextArea",
    "AXSearchField",
    "AXComboBox",
    "AXCell",
    "AXRow",
    "AXSlider",
    "AXIncrementor",
    "AXColorWell",
}


def _printable_chars(text: str) -> Iterator[str]:
    for ch in text:
        if ch.isprintable():
            yield ch
        elif unicodedata.category(ch) != "Cf":
            yield " "


def _clean_text(v: Any) -> str | None:
    """One line of printable text, capped; None when empty or not a string.
    Format characters (zero-width space and joiners, soft hyphen, direction
    marks) are dropped rather than spaced, so "Se\u200bnd" reads as Send for
    the safety gate instead of "Se nd"."""
    if not isinstance(v, str):
        return None
    # Format characters are never printable. A printable label still needs
    # its spaces collapsed before applying the length cap.
    if not v.isprintable():
        v = "".join(_printable_chars(v))
    return " ".join(v.split())[:MAX_TEXT] or None


def _int(v: Any) -> int | None:
    return v if type(v) is int and -(2**31) <= v < 2**31 else None


# Controls that hold a setting. Never a secure field: the client does not list those.
SETTINGS = {"AXSlider", "AXIncrementor", "AXPopUpButton", "AXComboBox", "AXCheckBox", "AXSwitch", "AXRadioButton", "AXTextField", "AXTextArea", "AXSearchField"}


def ticked(el: dict) -> str:
    """A check box, switch or option in words: "1" says nothing to a reader."""
    role = str(el.get("role") or "").lower()
    if "radio" in role or role.endswith("tab"):
        return {"1": "selected"}.get(str(el.get("value") or ""), "")
    if any(kind in role for kind in ("checkbox", "switch", "toggle")):
        return {"1": "ticked", "0": "not ticked", "2": "partly ticked"}.get(str(el.get("value") or ""), "")
    return ""


@dataclass
class ElementTable:
    table: str  # the client's id for this table; element commands carry it back
    frame_seq: int
    width: int  # the frame size the rects are in
    height: int
    elements: dict[int, dict]
    truncated: bool = False
    # Text the client read in the same picture: (words, x, y) of each line's
    # middle. Drawn controls (a canvas, a game) are only here.
    seen: list[tuple[str, int, int]] = field(default_factory=list)
    # The app is behind and does not draw there: its picture is old, this list is not.
    frozen: bool = False
    blank: bool = False  # and its page was never drawn: only the window's own controls are listed
    read: float = field(default_factory=time.monotonic)  # when the client last read it, changed or not
    t: float = field(default_factory=time.monotonic)

    def get(self, n: int) -> dict | None:
        return self.elements.get(n)

    def __len__(self) -> int:
        return len(self.elements)

    def fits(self, width: int, height: int) -> bool:
        return (self.width, self.height) == (width, height)

    def lines(self, space: str = "pixels", limit: int = MAX_ELEMENTS, states: bool = False) -> list[str]:
        """Compact prompt lines: `#2 button "Search" @734,144`.

        The point is the element's centre in the coordinate space the model
        writes (pixels or the 0-1000 grid), so it can match ids to the image.
        """
        out = []
        for n, el in list(self.elements.items())[:limit]:
            cx, cy = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
            if space == "norm1000":
                cx, cy = round(cx * 1000 / max(1, self.width)), round(cy * 1000 / max(1, self.height))
            name = element_name(el)
            line = f"#{n} {element_role(el)}"
            if name:
                line += " " + quote(name[:PROMPT_VALUE_CHARS])
            value = el.get("value")
            if states and (tick := ticked(el)):  # the Rust reader has no `states`
                line += f" ({tick})"
            elif value and value != name:
                line += " = " + quote(value[:PROMPT_VALUE_CHARS])
            if el.get("enabled") is False:
                line += " (disabled)"
            if el.get("layer"):
                line += f" (in open {el['layer']})"
            out.append(f"{line} @{cx},{cy}")
        return out

    def settings(self, limit: int = 30) -> list[str]:
        """What the controls that hold a setting say: a slider's number, a
        menu's choice, a tick, the text in a field. A picture shows these
        only roughly."""
        held = {n: e for n, e in self.elements.items() if e.get("role") in SETTINGS and (ticked(e) or e.get("value"))}
        lines = dataclasses.replace(self, elements=dict(list(held.items())[:limit])).lines(states=True)
        return [line.split(" ", 1)[1].rsplit(" @", 1)[0] for line in lines]

    def name_at(self, x: float, y: float) -> str:
        """What is at this point: the smallest named control there, else the
        words read closest to it. "" when neither is known."""
        here = [(e["w"] * e["h"], element_name(e)) for e in self.elements.values()
                if element_name(e) and e["x"] <= x <= e["x"] + e["w"] and e["y"] <= y <= e["y"] + e["h"]]
        if here:
            return min(here)[1]
        near = [(abs(sx - x) + 3 * abs(sy - y), words) for words, sx, sy in self.seen if abs(sy - y) <= 14 and abs(sx - x) <= 90]
        return min(near)[1] if near else ""

    def places(self, name: str) -> list[tuple[int, int]]:
        """The middle of everything with exactly this name, each place once."""
        out: list[tuple[int, int]] = []
        found = [(e["x"] + e["w"] // 2, e["y"] + e["h"] // 2) for e in self.elements.values() if element_name(e) == name]
        for x, y in found or [(x, y) for words, x, y in self.seen if words == name]:
            if all(abs(x - a) > 8 or abs(y - b) > 8 for a, b in out):
                out.append((x, y))
        return out

    def seen_lines(self, space: str = "pixels") -> list[str]:
        """The words in the picture no listed element already names, each
        with its middle: `"Export PNG" @239,497`."""
        named: list[tuple[str, dict]] = [
            (" ".join(f"{element_name(e)} {e.get('value') or ''}".split()).casefold(), e) for e in self.elements.values()]
        out = []
        for words, x, y in self.seen:
            low = words.casefold()
            if any(low in name and e["x"] - 6 <= x <= e["x"] + e["w"] + 6 and e["y"] - 6 <= y <= e["y"] + e["h"] + 6 for name, e in named):
                continue
            if space == "norm1000":
                x, y = round(x * 1000 / max(1, self.width)), round(y * 1000 / max(1, self.height))
            out.append(f"{quote(words)} @{x},{y}")
        return out

    def state_text(self, limit: int = 40) -> str:
        """Names and values for a decision question ("App state ...")."""
        parts = []
        for el in list(self.elements.values())[:limit]:
            name, value = element_name(el), el.get("value")
            if not (name or value):
                continue
            s = f"{element_role(el)} {quote(name[:40])}" if name else element_role(el)
            if value and value != name:
                s += f" = {quote(value[:PROMPT_VALUE_CHARS])}"
            parts.append(s)
        return "; ".join(parts)


def parse_seen(data: dict, w: int, h: int) -> list[tuple[str, int, int]] | None:
    """The text lines of an `ax.elements` payload; None when it has none.
    A malformed line is left out: the text is a help, never a condition."""
    lines = data.get("text")
    if not isinstance(lines, list):
        return None
    out = []
    for line in lines[:MAX_SEEN]:
        if not isinstance(line, dict):
            continue
        words, box = _clean_text(line.get("s")), [_int(line.get(k)) for k in ("x", "y", "w", "h")]
        if words is None or None in box:
            continue
        x, y = box[0] + box[2] // 2, box[1] + box[3] // 2
        if 0 <= x < w and 0 <= y < h:
            out.append((words[:100], x, y))
    return out


def parse_table(data: dict) -> ElementTable:
    """Validate an `ax.elements` payload. Raises ValueError when malformed.

    Keeps elements whose centre lies inside the frame and caps the table at
    MAX_ELEMENTS in the client's order (actionable and enabled first).
    """
    table, seq, frame, els = data.get("table"), data.get("frame_seq"), data.get("frame"), data.get("elements")
    if not (isinstance(table, str) and 0 < len(table) <= 64 and table.isprintable()):
        raise ValueError("invalid element table id")
    if _int(seq) is None or seq < 0:
        raise ValueError("invalid element table frame_seq")
    if not (isinstance(frame, list) and len(frame) == 2 and all(_int(v) is not None and v > 0 for v in frame)):
        raise ValueError("invalid element table frame size")
    if not isinstance(els, list) or len(els) > MAX_WIRE_ELEMENTS:
        raise ValueError("invalid or oversized element list")
    w, h = frame
    out: dict[int, dict] = {}
    seen: set[int] = set()
    for e in els:
        if not isinstance(e, dict):
            raise ValueError("invalid element")
        n, role = _int(e.get("n")), _clean_text(e.get("role"))
        box = [_int(e.get(k)) for k in ("x", "y", "w", "h")]
        if n is None or n < 1 or role is None or None in box or n in seen:
            raise ValueError("invalid element")
        seen.add(n)
        x, y, ew, eh = box
        if ew <= 0 or eh <= 0 or not (0 <= x + ew // 2 < w and 0 <= y + eh // 2 < h):
            continue  # not on the frame: the model cannot see it, so it does not get it
        el: dict[str, Any] = {"role": role[:64], "x": x, "y": y, "w": ew, "h": eh}
        for k in TEXT_KEYS:
            v = _clean_text(e.get(k))
            if v:
                el[k] = v
        if e.get("enabled") is False:
            el["enabled"] = False
        if e.get("layer") in LAYERS:
            el["layer"] = e["layer"]
        out[n] = el
        if len(out) >= MAX_ELEMENTS:
            break
    capped = len(out) >= MAX_ELEMENTS and len(els) > len(out)
    return ElementTable(table, seq, w, h, out, truncated=data.get("truncated") is True or capped, seen=parse_seen(data, w, h) or [], frozen=data.get("frozen") is True, blank=data.get("blank") is True)


class ElementStore:
    """The newest table from the client, and a way to wait for one that
    matches a frame (the client reads AX right after it sends the frame)."""

    def __init__(self) -> None:
        self.latest: ElementTable | None = None
        self._changed = asyncio.Event()  # frame updates, including unchanged tables
        self._replaced = asyncio.Event()  # Live lookups wait for new contents only
        self.received = 0
        self.behind_changes = 0  # how often the list of a window that draws no pictures was another one
        self.awaited = False  # the client is known to send tables: wait for the first one too

    def put(self, table: ElementTable) -> None:
        self.latest = table
        self.received += 1
        self._changed.set()
        self._replaced.set()

    def receive(self, data: dict) -> None:
        """An `ax.elements` payload: a full table, or `unchanged: true` saying
        the table it names still holds for a newer frame."""
        if data.get("unchanged") is True:
            t, seq, frame = self.latest, data.get("frame_seq"), data.get("frame")
            if (
                t is not None
                and data.get("table") == t.table
                and _int(seq) is not None
                and frame == [t.width, t.height]
            ):
                t.frame_seq = max(t.frame_seq, seq)
                if (seen := parse_seen(data, t.width, t.height)) is not None:
                    t.seen = seen
                t.frozen = data.get("frozen") is True
                t.blank = data.get("blank") is True
                t.read = time.monotonic()
                self.received += 1
                self._changed.set()
            return
        table = parse_table(data)
        if table.frozen and self.latest is not None and self.latest.frozen:
            self.behind_changes += 1
        self.put(table)

    def clear(self) -> None:
        self.latest = None

    def for_frame(self, width: int, height: int) -> ElementTable | None:
        t = self.latest
        return t if t is not None and t.fits(width, height) else None

    async def next_table(self, previous: ElementTable | None) -> ElementTable:
        """Wait for new contents. An `unchanged` update only advances frame_seq."""
        while self.latest is None or self.latest is previous:
            self._replaced.clear()
            await self._replaced.wait()
        return self.latest

    async def wait_for(self, seq: int, width: int, height: int, timeout: float = 0.7) -> ElementTable | None:
        """The newest table for this frame size, waiting (bounded) for one
        read at or after frame `seq` when the newest is older."""
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while True:
            t = self.latest
            if t is not None and t.frame_seq >= seq:
                break
            left = end - loop.time()
            if left <= 0 or (self.received == 0 and not self.awaited):
                break
            self._changed.clear()
            try:
                async with asyncio.timeout(left):  # not wait_for: see tests/test_no_wait_for.py
                    await self._changed.wait()
            except TimeoutError:
                break
        return self.for_frame(width, height)
