# ruff: noqa: E702 - the little drawings of the icons
"""Windows for the practice computer.

An app writes its window as code that runs again for every picture:

    def view(self, u):
        u.text(20, 20, "Alarms", size=24)
        u.button(20, 60, 120, 32, "New alarm", self.new)

From that one description come the picture, the list of named controls, the
words that can be read in the picture, and what a click or a key does. `ax`
False makes a control that can only be seen, as in a drawn canvas.
"""

from __future__ import annotations

import copy
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from io import BytesIO
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 800
TEXT_ROLES = {"AXTextField", "AXTextArea", "AXSearchField"}
FONT = "/System/Library/Fonts/Helvetica.ttc"
BLUE, GREY, LINE, INK, SOFT = "#2d6cdf", "#6b7280", "#c9ced6", "#1b1f24", "#f1f3f6"


@lru_cache(64)
def font(size: int, bold: bool = False):
    try:
        return ImageFont.truetype(FONT, size, index=1 if bold else 0)
    except OSError:
        return ImageFont.load_default(size)


@dataclass
class Widget:
    role: str
    name: str
    x: int
    y: int
    w: int
    h: int
    on: Callable | None = None  # a click
    value: str | None = None
    show: str | None = None  # the words drawn; None: the name
    enabled: bool = True
    ax: bool = True
    layer: str | None = None
    dialog: str = ""
    depth: int = 0
    set: Callable | None = None  # new text or number
    submit: Callable | None = None  # Return in a field
    options: list[str] = field(default_factory=list)
    lo: float = 0
    hi: float = 100
    double: Callable | None = None
    right: Callable | None = None
    drag: Callable | None = None  # drag(x2, y2): let go there
    at: Callable | None = None  # at(x, y): a click inside a canvas, from its corner
    paint: Callable | None = None  # paint(draw, widget)
    style: str = ""
    size: int = 15
    bold: bool = False
    color: str = INK
    help: str = ""

    @property
    def key(self):
        return self.role, self.name, self.x, self.y

    def holds(self, x, y):
        return self.x <= x <= self.x + self.w and self.y <= y <= self.y + self.h

    @property
    def middle(self):
        return self.x + self.w // 2, self.y + self.h // 2


class U:
    """What an app draws with. Coordinates are the picture's pixels."""

    def __init__(self, app: "App"):
        self.app = app
        self.out: list[Widget] = []
        self.panels: list[tuple[int, int, int, int, int, str]] = []
        self.areas: list[tuple[str, int, int, int, int, int]] = []
        self._layer: tuple[str, str] | None = None
        self._depth = 0
        self._clip: tuple[int, int, int, int, int] | None = None
        self.dy = 0

    def add(self, w: Widget) -> Widget:
        w.y += self.dy
        if self._clip:
            x, y, cw, ch, off = self._clip
            w.y -= off
            if w.y < y or w.y + w.h > y + ch:
                return w  # scrolled out of sight
        w.depth = self._depth
        if self._layer:
            w.layer, w.dialog = self._layer[0], self._layer[1] if self._layer[0] in ("dialog", "sheet") else ""
        self.out.append(w)
        return w

    # ---------------------------------------------------------- controls
    def text(self, x, y, s, size=15, bold=False, color=INK, ax=True, name=None):
        s = str(s)
        w = int(font(size, bold).getlength(s)) + 2
        return self.add(Widget("AXStaticText", name or s, x, y, max(w, 2), size + 5, show=s, size=size, bold=bold, color=color, ax=ax))

    def lines(self, x, y, w, s, size=15, gap=5, **k):
        """Text over several lines, each a line of its own. The y below it."""
        for para in str(s).split("\n"):
            line = ""
            for word in para.split(" "):
                trial = f"{line} {word}".strip()
                if line and font(size).getlength(trial) > w:
                    self.text(x, y, line, size, **k)
                    y += size + gap
                    line = word
                else:
                    line = trial
            if line:
                self.text(x, y, line, size, **k)
            y += size + gap
        return y

    def button(self, x, y, w, h, name, on=None, *, enabled=True, show=None, style="button", role="AXButton", **k):
        return self.add(Widget(role, name, x, y, w, h, on, show=show, enabled=enabled, style=style, **k))

    def link(self, x, y, name, on=None, size=15, **k):
        w = int(font(size).getlength(name)) + 4
        return self.add(Widget("AXLink", name, x, y, w, size + 6, on, size=size, style="link", color=BLUE, **k))

    def row(self, x, y, w, h, name, on=None, *, chosen=False, show=None, role="AXRow", **k):
        """One line of a list."""
        return self.add(Widget(role, name, x, y, w, h, on, show=show, style="chosen" if chosen else "row", value="selected" if chosen else None, **k))

    def tab(self, x, y, w, h, name, on=None, *, chosen=False, **k):
        return self.add(Widget("AXRadioButton", name, x, y, w, h, on, value="1" if chosen else "0", style="chosen" if chosen else "button", **k))

    def check(self, x, y, name, ticked, on=None, *, role="AXCheckBox", w=None, **k):
        w = w or int(font(15).getlength(name)) + 34
        return self.add(Widget(role, name, x, y, w, 24, on, value="1" if ticked else "0", style="check", **k))

    def field(self, x, y, w, h, name, value, set, submit=None, *, area=False, role=None, **k):
        role = role or ("AXTextArea" if area else "AXTextField")
        return self.add(Widget(role, name, x, y, w, h, value=str(value), set=set, submit=submit, style="field", **k))

    def slider(self, x, y, w, name, value, lo, hi, set, **k):
        def click(px, _py):
            set(round(lo + (hi - lo) * min(1, max(0, (px - 6) / max(1, w - 12)))))
        return self.add(Widget("AXSlider", name, x, y, w, 24, at=click, value=f"{value:g}", set=set, lo=lo, hi=hi, style="slider",
                               drag=lambda x2, y2: click(x2 - x, 0), **k))

    def popup(self, x, y, w, name, value, options, set, **k):
        """A drop-down: a click opens it, a click on an option chooses it."""
        key = f"popup:{name}"

        def toggle():
            self.app.ui["open"] = None if self.app.ui.get("open") == key else key

        self.add(Widget("AXPopUpButton", name, x, y, w, 28, toggle, value=str(value), set=set, options=[str(o) for o in options], style="popup", **k))
        if self.app.ui.get("open") == key:
            top = min(y + 30, H - 30 * len(options) - 10)
            with self.layer("menu", name, x, top, w, 30 * len(options) + 6):
                for i, o in enumerate(options):
                    def pick(o=o):
                        self.app.ui["open"] = None
                        set(o)
                    self.add(Widget("AXMenuItem", str(o), x + 3, top + 3 + 30 * i, w - 6, 28, pick, style="row"))

    def canvas(self, x, y, w, h, name, at=None, paint=None, **k):
        return self.add(Widget("AXGroup", name, x, y, w, h, at=at, paint=paint, style="canvas", **k))

    def icon(self, x, y, glyph, name, on=None, *, size=34, **k):
        """A button with a drawn sign on it. `ax=False`: it has no name anywhere."""
        return self.add(Widget("AXButton", name, x, y, size, size, on, show="", style="icon:" + glyph, **k))

    def box(self, x, y, w, h, fill=SOFT, line=None):
        self.add(Widget("", "", x, y, w, h, ax=False, show="", style=f"box:{fill}:{line or ''}"))

    @contextmanager
    def layer(self, kind, title, x, y, w, h):
        """An open menu, popover, sheet or dialog: on top of everything so far."""
        old, self._layer, clip, self._clip = self._layer, (kind, title), self._clip, None
        self._depth += 1
        self.panels.append((x, y, w, h, self._depth, kind))
        try:
            yield
        finally:
            self._layer, self._clip = old, clip
            self._depth -= 1

    @contextmanager
    def area(self, key, x, y, w, h, total):
        """A part that scrolls. `total`: how high its content is."""
        most = max(0, total - h)
        off = min(self.app.ui.setdefault("scroll", {}).get(key, 0), most)
        self.app.ui["scroll"][key] = off
        self.areas.append((key, x, y, w, h, most))
        old, self._clip = self._clip, (x, y + self.dy, w, h, off)
        try:
            yield
        finally:
            self._clip = old
        if most:
            self.box(x + w - 6, y + int(off / total * h), 5, max(20, int(h / total * h)), "#b9bfc9")


class App:
    """An app. `s` is what it holds, plain data that a check can compare;
    `ui` is only what is on show, and never matters to a check."""

    name = "App"
    help: dict[str, str] = {}  # topic: what the app's own help says

    def __init__(self, desk=None):
        self.desk = desk
        self.s: dict[str, Any] = {}
        self.ui: dict[str, Any] = {}

    def view(self, u: U) -> None:
        raise NotImplementedError

    def title(self) -> str:
        return self.name

    def menus(self) -> dict[str, list[tuple]]:
        """Menu bar: {"File": [("New", "cmd+n", fn), ...]}."""
        return {}

    def key(self, combo: str) -> bool:
        """A key no field took. True: the app used it."""
        return False

    def scrolled(self, x, y, dx, dy) -> None:
        pass

    def go(self, **ui):
        self.ui.update(ui)

    # ------------------------------------------------------------- input
    def build(self) -> U:
        u = U(self)
        u.dy = getattr(self.desk, "shift", 0)  # something appeared above: everything sits lower
        self.view(u)
        popup = self.desk.popup if self.desk is not None else None
        if popup and popup["app"] is self:
            with u.layer("dialog", popup["title"], 440, 270, 400, 200):
                u.text(464, 294, popup["title"], 18, True)
                u.lines(464, 328, 352, popup["text"], 14)
                for i, b in enumerate(popup["buttons"]):
                    u.button(464 + 180 * i, 420, 170, 32, b, lambda b=b: self.desk.answer_popup(b))
        return u

    def top(self, u: U) -> int:
        return max([w.depth for w in u.out if w.layer], default=0)

    def hit(self, u: U, x, y) -> Widget | None:
        depth = self.top(u)
        for w in reversed(u.out):
            if w.depth == depth and w.role and w.holds(x, y):
                if w.on or w.at or w.set or w.drag or w.double or w.right or w.options:
                    return w
        return None

    def click(self, x, y, button="left", count=1) -> str:
        u = self.build()
        w = self.hit(u, x, y)
        depth = self.top(u)
        if w is None:
            if depth and any(p[4] == depth and p[5] in ("menu", "popover") for p in u.panels):
                self.close_layer()
            self.ui["focus"] = None
            return ""
        if not w.enabled:
            return ""
        if button == "right":
            if w.right:
                w.right()
            return ""
        self.press(w, x, y)
        if count >= 2 and w.double:
            w.double()
        return ""

    def close_layer(self):
        self.ui["open"] = None

    def press(self, w: Widget, x=None, y=None) -> None:
        if w.role in TEXT_ROLES:
            self.ui.update(focus=(w.role, w.name), all=False)
            if w.on:
                w.on()
            return
        self.ui["focus"] = None
        if w.at:
            mx, my = w.middle
            w.at((mx if x is None else x) - w.x, (my if y is None else y) - w.y)
        elif w.on:
            w.on()

    def focused(self, u: U | None = None) -> Widget | None:
        want = self.ui.get("focus")
        if not want:
            return None
        u = u or self.build()
        depth = self.top(u)
        return next((w for w in u.out if (w.role, w.name) == tuple(want) and w.depth == depth), None)

    def type(self, text: str) -> None:
        for i, part in enumerate(text.split("\n")):
            w = self.focused()
            if w is None:
                if part:
                    self.typed_nowhere(part)
                continue
            if i and w.role != "AXTextArea":
                self.do_key("return")
                w = self.focused()
                if w is None:
                    continue
            old = "" if self.ui.get("all") else (w.value or "")
            self.ui["all"] = False
            w.set(old + ("\n" if i and w.role == "AXTextArea" else "") + part)

    def typed_nowhere(self, text: str) -> None:
        for ch in text:
            self.key("space" if ch == " " else ch)

    def do_key(self, combo: str) -> None:
        u = self.build()
        w = self.focused(u)
        if w:
            if combo == "cmd+a":
                self.ui["all"] = True
                return
            if combo in ("delete", "backspace", "cmd+delete", "option+delete"):
                v = w.value or ""
                whole = self.ui.get("all") or combo == "cmd+delete"
                w.set("" if whole else v.rsplit(" ", 1)[0] if combo.startswith("option") and " " in v else "" if combo.startswith("option") else v[:-1])
                self.ui["all"] = False
                return
            if combo == "cmd+c" and self.ui.get("all"):
                self.desk.clipboard = w.value or ""
                return
            if combo == "cmd+v":
                self.type(self.desk.clipboard or "")
                return
            if combo in ("return", "enter"):
                if w.role == "AXTextArea" and not w.submit:
                    w.set(("" if self.ui.get("all") else w.value or "") + "\n")
                    self.ui["all"] = False
                elif w.submit:
                    w.submit()
                return
            if combo in ("tab", "shift+tab"):
                fields = [f for f in u.out if f.role in TEXT_ROLES and f.depth == w.depth]
                i = next(i for i, f in enumerate(fields) if f is w)
                nxt = fields[(i + (1 if combo == "tab" else -1)) % len(fields)]
                self.ui.update(focus=(nxt.role, nxt.name), all=False)
                return
            if combo == "escape":
                self.ui["focus"] = None
                if self.top(u):
                    self.close_layer()
                return
            if len(combo) == 1 or combo == "space":
                self.type(" " if combo == "space" else combo)
                return
        if combo == "escape" and self.top(u):
            self.close_layer()
            return
        for items in self.menus().values():
            for item in items:
                if item[1] == combo:
                    item[2]()
                    return
        self.key(combo)

    def scroll(self, x, y, dx, dy) -> None:
        u = self.build()
        for key, ax, ay, aw, ah, most in reversed(u.areas):
            if ax <= x <= ax + aw and ay <= y <= ay + ah:
                now = self.ui["scroll"].get(key, 0)
                self.ui["scroll"][key] = min(most, max(0, now + dy))
                return
        self.scrolled(x, y, dx, dy)

    def do_drag(self, x1, y1, x2, y2) -> None:
        w = self.hit(self.build(), x1, y1)
        if w and w.enabled and w.drag:
            w.drag(x2, y2)

    def data(self):
        return copy.deepcopy(self.s)


# ------------------------------------------------------------------ picture
def _glyph(d, kind, x, y, s, color):
    m = s * 0.28
    a, b, c, e = x + m, y + m, x + s - m, y + s - m
    cx, cy = x + s / 2, y + s / 2
    line = dict(fill=color, width=2)
    if kind == "plus":
        d.line([(cx, b), (cx, e)], **line); d.line([(a, cy), (c, cy)], **line)
    elif kind == "x":
        d.line([(a, b), (c, e)], **line); d.line([(a, e), (c, b)], **line)
    elif kind == "gear":
        d.ellipse([a, b, c, e], outline=color, width=3); d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=color)
    elif kind == "dots":
        for i in (-6, 0, 6):
            d.ellipse([cx + i - 2, cy - 2, cx + i + 2, cy + 2], fill=color)
    elif kind == "bars":
        for i in (-5, 0, 5):
            d.line([(a, cy + i), (c, cy + i)], **line)
    elif kind == "play":
        d.polygon([(a, b), (c, cy), (a, e)], fill=color)
    elif kind == "pause":
        d.rectangle([a, b, a + 4, e], fill=color); d.rectangle([c - 4, b, c, e], fill=color)
    elif kind == "next":
        d.polygon([(a, b), (c - 3, cy), (a, e)], fill=color); d.line([(c, b), (c, e)], **line)
    elif kind == "back":
        d.polygon([(c, b), (a + 3, cy), (c, e)], fill=color); d.line([(a, b), (a, e)], **line)
    elif kind == "left":
        d.line([(c - 3, b), (a, cy), (c - 3, e)], **line)
    elif kind == "right":
        d.line([(a + 3, b), (c, cy), (a + 3, e)], **line)
    elif kind == "heart":
        d.ellipse([a, b, cx + 1, cy + 1], fill=color); d.ellipse([cx - 1, b, c, cy + 1], fill=color); d.polygon([(a, cy - 2), (c, cy - 2), (cx, e)], fill=color)
    elif kind == "star":
        import math
        p = [(cx + math.sin(i * math.pi / 5) * (s * 0.26 if i % 2 == 0 else s * 0.11), cy - math.cos(i * math.pi / 5) * (s * 0.26 if i % 2 == 0 else s * 0.11)) for i in range(10)]
        d.polygon(p, fill=color)
    elif kind == "bin":
        d.rectangle([a + 1, b + 4, c - 1, e], outline=color, width=2); d.line([(a - 1, b + 2), (c + 1, b + 2)], **line)
    elif kind == "ring":
        d.ellipse([a, b, c, e], outline=color, width=2)
    elif kind == "drop":
        d.polygon([(cx, b), (c, cy + 2), (cx, e), (a, cy + 2)], outline=color)
    elif kind == "square":
        d.rectangle([a, b, c, e], outline=color, width=2)
    elif kind == "flag":
        d.line([(a, b), (a, e)], **line); d.polygon([(a, b), (c, b + 4), (a, cy + 2)], fill=color)
    elif kind == "search":
        d.ellipse([a, b, cx + 3, cy + 3], outline=color, width=2); d.line([(cx + 2, cy + 2), (c, e)], **line)
    elif kind == "wave":
        d.line([(a, cy), (a + 4, b), (cx, cy), (c - 4, e), (c, cy)], **line)
    else:
        d.rectangle([a, b, c, e], fill=color)


GLYPHS = ["plus", "x", "gear", "dots", "bars", "play", "next", "back", "heart", "star", "bin", "ring", "drop", "square", "flag", "search", "wave"]


def draw(app: App) -> tuple[bytes, U]:
    u = app.build()
    img = Image.new("RGB", (W, H), getattr(app, "paper", "white"))
    d = ImageDraw.Draw(img)
    focus = app.focused(u)
    for depth in range(max([w.depth for w in u.out], default=0) + 1):
        for x, y, w, h, at, _ in u.panels:
            if at == depth:
                d.rounded_rectangle([x + 3, y + 4, x + w + 3, y + h + 4], 10, fill="#9aa1ab")
                d.rounded_rectangle([x, y, x + w, y + h], 10, fill="white", outline="#8b929c")
        for w in u.out:
            if w.depth == depth:
                _paint(d, img, w, w is focus)
    out = BytesIO()
    img.save(out, "JPEG", quality=80)
    return out.getvalue(), u


def _paint(d, img, w: Widget, focus: bool):
    x, y, r, b = w.x, w.y, w.x + w.w, w.y + w.h
    kind, _, arg = w.style.partition(":")
    ink = w.color if w.enabled else "#a8adb5"
    label = w.name if w.show is None else w.show
    f = font(w.size, w.bold)
    if kind == "box":
        fill, _, line = arg.partition(":")
        d.rectangle([x, y, r, b], fill=fill or None, outline=line or None)
        return
    if w.paint:
        w.paint(d, w)
        return
    if kind in ("button", "popup"):
        d.rounded_rectangle([x, y, r, b], 6, fill="#e9ecf1", outline=LINE)
    elif kind == "blue":
        d.rounded_rectangle([x, y, r, b], 6, fill=BLUE if w.enabled else "#b8c7e6")
        ink = "white"
    elif kind == "chosen":
        d.rounded_rectangle([x, y, r, b], 6, fill="#cfe0ff")
    elif kind == "field":
        d.rounded_rectangle([x, y, r, b], 5, fill="white", outline=BLUE if focus else LINE, width=2 if focus else 1)
        shown = (w.value or "") + ("|" if focus else "")
        if not shown:
            d.text((x + 8, y + 7), w.name, font=font(14), fill="#9aa1ab")
        for i, line in enumerate(shown.split("\n")[: max(1, w.h // 20)]):
            while line and font(14).getlength(line) > w.w - 14:
                line = line[1:]
            d.text((x + 8, y + 7 + 19 * i), line, font=font(14), fill=INK)
        return
    elif kind == "check":
        d.rectangle([x, y + 3, x + 18, y + 21], fill=BLUE if w.value == "1" else "white", outline=GREY)
        if w.value == "1":
            d.line([(x + 4, y + 12), (x + 8, y + 17), (x + 15, y + 7)], fill="white", width=2)
        d.text((x + 26, y + 3), label, font=f, fill=ink)
        return
    elif kind == "slider":
        share = (float(w.value or 0) - w.lo) / max(1e-9, w.hi - w.lo)
        cx = x + 6 + (w.w - 12) * share
        d.line([(x + 6, y + 12), (r - 6, y + 12)], fill=LINE, width=4)
        d.line([(x + 6, y + 12), (cx, y + 12)], fill=BLUE, width=4)
        d.ellipse([cx - 8, y + 4, cx + 8, y + 20], fill="white", outline=GREY, width=2)
        return
    elif kind == "canvas":
        d.rectangle([x, y, r, b], fill="#fafbfc", outline=LINE)
        return
    elif kind == "icon":
        d.rounded_rectangle([x, y, r, b], 7, fill="#eef0f4", outline=LINE)
        _glyph(d, arg, x, y, w.w, ink)
        return
    if kind == "popup":
        label = w.value or ""
        d.polygon([(r - 18, y + 11), (r - 8, y + 11), (r - 13, y + 18)], fill=GREY)
    if not label:
        return
    if kind in ("button", "blue"):
        while label and f.getlength(label) > w.w - 6:
            label = label[:-1]
        d.text((x + (w.w - f.getlength(label)) / 2, y + (w.h - w.size) / 2 - 1), label, font=f, fill=ink)
    else:
        d.text((x + (8 if kind in ("row", "chosen", "popup") else 0), y + max(0, (w.h - w.size) // 2 - 1)), label, font=f, fill=ink)
        if kind == "link":
            d.line([(x, b - 2), (r - 4, b - 2)], fill=ink)


def words(u: U) -> list[dict]:
    """What a text reader finds in the picture."""
    depth = max([w.depth for w in u.out if w.layer], default=0)
    covers = [p for p in u.panels if p[4] == depth]
    out = []
    for w in u.out:
        s = w.value if w.style in ("field", "popup") else w.name if w.show is None else w.show
        if w.paint or not s or w.style.startswith(("box", "slider", "canvas")):
            continue
        if w.depth < depth and any(p[0] <= w.middle[0] <= p[0] + p[2] and p[1] <= w.middle[1] <= p[1] + p[3] for p in covers):
            continue
        for i, line in enumerate(str(s).split("\n")[:12]):
            if line.strip():
                out.append(dict(s=line[:100], x=w.x, y=w.y + 19 * i, w=max(2, min(w.w, int(font(w.size).getlength(line)) + 30)), h=min(w.h, 22)))
    return out[:120]


ACTIONABLE = {"AXButton", "AXLink", "AXCheckBox", "AXRadioButton", "AXMenuItem", "AXPopUpButton", "AXRow", "AXSlider", "AXCell"} | TEXT_ROLES


def controls(u: U) -> list[tuple[int, Widget]]:
    """The named controls in the order the Mac app lists them, numbered."""
    depth = max([w.depth for w in u.out if w.layer], default=0)
    covers = [p for p in u.panels if p[4] == depth]
    seen = []
    for w in u.out:
        if not (w.ax and w.role):
            continue
        if w.depth < depth and any(p[0] <= w.middle[0] <= p[0] + p[2] and p[1] <= w.middle[1] <= p[1] + p[3] for p in covers):
            continue
        rank = (0 if w.layer else 3) + ((0 if w.enabled else 1) if w.role in ACTIONABLE else 2)
        seen.append((rank, len(seen), w))
    seen.sort(key=lambda t: t[:2])
    return [(i, w) for i, (_, _, w) in enumerate(seen[:150], 1)]
