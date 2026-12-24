"""The practice computer around the apps, and its connection to the brain.

It answers the brain's real messages the way the Mac app does: a picture and
the list of controls after every change, a result for each command, and the
same refusals. Nothing here touches the real computer, its files or the web.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
import time
from contextlib import asynccontextmanager

from sim_mac import BUNDLES, Desktop, Mac, Simulation, words
from skyfall.server.session import HEADER

from . import apps, ui, web

PNAMES = {"finder": "Finder", "files": "Finder", "photo editor": "Photo Editor", "settings": "System Settings", "chrome": "Google Chrome", "browser": "Google Chrome"}
POPUPS = [("Enjoying {app}?", "Tell others what you think about it.", ["Not now", "Rate it"]), ("Update ready", "A new version of {app} can be installed.", ["Later", "Install"]),
          ("Turn on tips?", "{app} can show a tip every day.", ["No thanks", "Turn on"])]


class Faults:
    """What goes wrong, and when. Counted, so that a run can be repeated."""
    KINDS = ["missed", "slow", "popup", "moved", "old", "garbled", "limit"]

    def __init__(self, *kinds, at=1):
        self.kinds, self.at = set(kinds), at
        self.done: set[str] = set()

    def due(self, kind, n):
        if kind in self.kinds and kind not in self.done and n >= self.at:
            self.done.add(kind)
            return True
        return False


class Desk(Desktop):
    """Apps with real contents. Reads like the Desktop of sim_mac."""

    def __init__(self, front="Notes", strange=()):
        self.apps: dict[str, ui.App] = {}
        super().__init__(front)
        for cls in [*apps.ALL, web.Browser]:
            a = cls(self)
            self.apps[a.name] = a
        for a in strange:
            a.desk = self
            self.apps[a.name] = a
        self.running = ["Finder", front] if front != "Finder" else ["Finder"]
        self.where = ""  # the window the brain works in; "" is the front one
        self.clipboard = ""
        self.popup = None
        self.docs = {}
        self.actions = 0
        self.faults = Faults()
        self.shift = 0  # a button moved after the last reading
        self.offline = False
        self.reminders: list[tuple[str, str]] = []

    # sim_mac's Chrome tabs are those of the practice browser.
    @property
    def tabs(self):
        return self.apps["Google Chrome"].tabs if "Google Chrome" in self.apps else []

    @tabs.setter
    def tabs(self, v):
        if "Google Chrome" in self.apps:
            b = self.apps["Google Chrome"]
            b.gone += [t for t in b.tabs if t not in v]
            b.tabs = v

    @property
    def selected(self):
        return self.apps["Google Chrome"].at if "Google Chrome" in self.apps else 0

    @selected.setter
    def selected(self, v):
        if "Google Chrome" in self.apps:
            self.apps["Google Chrome"].at = v

    def close_selected(self):
        self.apps["Google Chrome"].close_tab()

    @property
    def volume(self):
        return self.apps["System Settings"].s["Output volume"] if "System Settings" in self.apps else 50

    @volume.setter
    def volume(self, v):
        if "System Settings" in self.apps:
            self.apps["System Settings"].s["Output volume"] = max(0, min(100, v))

    @property
    def muted(self):
        return "System Settings" in self.apps and self.apps["System Settings"].s["Mute"]

    @muted.setter
    def muted(self, v):
        if "System Settings" in self.apps:
            self.apps["System Settings"].s["Mute"] = v

    # ------------------------------------------------------------- windows
    @property
    def window(self) -> ui.App:
        return self.apps[self.where or self.front]

    def find(self, name):
        key = name.strip().casefold()
        key = PNAMES.get(key, name.strip()).casefold()
        return next((n for n in self.apps if n.casefold() == key), None)

    def state(self):
        """Everything the user would call theirs: what a check compares."""
        out = {n: a.data() for n, a in self.apps.items() if n != "Google Chrome"}
        for cls, s in self.apps["Google Chrome"].stock.items():
            out[cls.name] = copy.deepcopy(s)
        out["tabs"] = [t[1] for t in self.tabs]
        return out

    def open(self, name):
        if name.startswith("mailto:"):
            self.apps["Mail"].compose(name[7:].split("?")[0])
            name = "Mail"
        if "://" in name:
            self.apps["Google Chrome"].load(name, new=True)
            name = "Google Chrome"
        found = self.find(name)
        if not found:
            folder = next((f for f in self.apps["Finder"].s["folders"] if f.casefold() == name.casefold()), None)
            if not folder:
                return "open_not_found"
            self.apps["Finder"].go(folder=folder, chosen=None, find="")
            found = "Finder"
        if found not in self.running:
            self.running.append(found)
        return ""

    def open_file(self, x):
        docs = self.apps["Documents"]
        i = next((i for i, d in enumerate(docs.s["docs"]) if d["name"] == x["name"].rsplit(".", 1)[0]), None)
        if i is not None:
            docs.go(at=i)
            self.open("Documents")
            self.where = "Documents"

    def answer_popup(self, button):
        self.popup = {**self.popup, "app": None, "answer": button}

    # -------------------------------------------------------------- lines
    def line(self, line, table=None):
        """Run one command line. An error code or ""."""
        self.actions += 1
        verb, _, rest = line.partition(" ")
        app = self.window
        if verb in ("click", "double", "press", "drag", "type") and self.faults.due("missed", self.actions):
            return ""  # delivered, and nothing took it
        if verb == "open":
            return self.open(json.loads(rest) if rest.startswith('"') else rest)
        if verb in ("press", "focus", "type") and (m := re.match(r"#(\d+)\s*(.*)$", rest, re.S)):
            return self.element(verb, int(m[1]), m[2], table)
        nums = [round(float(n)) for n in re.findall(r"-?\d+(?:\.\d+)?", rest)]
        if verb in ("click", "double"):
            button = "right" if "right" in rest else "left"
            n = 2 if verb == "double" or re.search(r"\bx2\b", rest) else 1
            app.click(nums[0], nums[1], button, n)
        elif verb == "drag":
            app.do_drag(*nums[:4])
        elif verb == "scroll":
            app.scroll(*nums[:4])
        elif verb == "type":
            app.type(json.loads(rest, strict=False))
        elif verb == "press":
            self.press(rest)
        return ""

    def press(self, combo):
        combo = combo.split()[0].lower().replace("command", "cmd").replace("ctrl", "control").replace("esc+", "escape+")
        combo = {"esc": "escape", "enter": "return", "arrowleft": "left", "arrowright": "right"}.get(combo, combo)
        app = self.window
        self.keys.append(combo)
        if combo in ("up", "down", "pageup", "pagedown", "page_down", "page_up") and not app.focused() and not isinstance(app, apps.Spreadsheet):
            app.scroll(640, 420, 0, {"up": -60, "down": 60}.get(combo, 600 if "down" in combo else -600))
            return
        app.do_key(combo)

    def element(self, verb, n, rest, table):
        if table is None or n not in table:
            return "stale_target"
        then = table[n]
        app = self.window
        u = app.build()
        w = next((x for _, x in ui.controls(u) if x.key == then.key), None)
        if w is None:
            return "stale_target"
        if verb != "focus" and not w.enabled:
            return "element_disabled"
        if verb != "type":
            app.press(w)
            return ""
        text = json.loads(rest, strict=False)
        if w.role == "AXSlider":
            if not re.fullmatch(r"\s*-?\d+(\.\d+)?\s*%?\s*", text):
                return "slider_not_set"
            w.set(min(w.hi, max(w.lo, float(text.strip(" %")))))
            return ""
        if w.role == "AXPopUpButton":
            option = next((o for o in w.options if o.casefold() == text.strip().casefold()), None)
            if option is None:
                return "option_not_chosen"
            w.set(option)
            return ""
        app.press(w)
        app.type(text)
        return ""

    # ------------------------------------------------------ native requests
    def media(self):
        """(app, is it paused) of what plays or can play."""
        b = self.apps["Google Chrome"]
        for t in [b.tabs[b.at], *b.tabs] if b.tabs else []:
            if isinstance(t.site, web.Video) and t.site.s["watching"]:
                return t.site
        return self.apps["Music"] if self.apps["Music"].s["playing"] else None

    def control(self, action, value=""):
        if action == "work_in":
            found = self.find(value) if value else ""
            if found is None or (found and found not in self.running):
                return False
            if found == "Google Chrome" and not self.tabs:
                return False
            self.where = found
            return True
        m = self.media()
        if action in ("seek", "seek_to"):
            if not isinstance(m, web.Video):
                return False
            m.seek(int(value) + (m.s["position"] if action == "seek" else 0))
            return True
        if action in ("pause", "resume"):
            if m:
                m.s["paused"] = action == "pause"
            return m is not None
        if action in ("next_track", "previous_track"):
            self.apps["Music"].step(1 if action == "next_track" else -1)
            return True
        if action in ("brightness_up", "brightness_down"):
            s = self.apps["System Settings"].s
            s["Brightness"] = max(0, min(100, s["Brightness"] + (10 if action.endswith("up") else -10)))
            return True
        if action == "duplicate_tab":
            b = self.apps["Google Chrome"]
            if not b.tabs:
                return False
            b.load(b.page().address() or "https://search.com/", new=True)
            return True
        if action in ("exit_full_screen", "lock_screen", "show_desktop", "mission_control"):
            return True
        return super().control(action, value)

    def close(self, action, names):
        if action in ("frontTab", "frontItem") and (self.where or self.front) != "Google Chrome":
            return False
        before = self.front
        ok = super().close(action, names)
        if self.front not in self.running:
            self.front = self.running[-1] if self.running else before
        if self.where and self.where not in self.running:
            self.where = ""
        return ok

    def video(self, title):
        b = self.apps["Google Chrome"]
        b.load("https://videotube.com/", new=True)
        site = b.page()
        site.search(title)
        if "Google Chrome" not in self.running:
            self.running.append("Google Chrome")
        q = set(words(title).split())
        best = max(site.s["videos"], key=lambda v: len(q & set(words(v["title"] + " " + v["by"]).split())), default=None)
        if not best or not q & set(words(best["title"]).split()):
            return "search"
        site.watch(best["id"])
        return "playing"

    def tick(self, dt):
        for t in self.tabs:
            if isinstance(t.site, web.Video):
                t.site.tick(dt)
                break


class PracticeMac(Mac):
    """The connection: pictures, controls, words and results."""
    CAPABILITIES = (*Mac.CAPABILITIES, "ax.elements.front")

    def __init__(self, ws, google, heard, desk):
        super().__init__(ws, google, heard)
        self.desktop = desk
        self.tables: dict[str, dict] = {}
        self.last = b""
        self.table = 0
        self.sent = None
        self.log: list[tuple] = []  # ("line", text, error) and ("native", what, ok), for the directions
        self.held_picture = None
        self.lock = asyncio.Lock()
        self.after_line = None  # a test's hook: words said while a task runs

    async def frame(self, force=True):
        async with self.lock:
            d = self.desktop
            jpeg, u = ui.draw(d.window)
            if d.faults.due("old", max(1, d.actions)):
                self.held_picture = self.last  # the next picture is an old one
            if self.held_picture:
                jpeg, self.held_picture = self.held_picture, None
            listed = ui.controls(u)
            rows = [dict(n=n, role=w.role, title=w.name, x=w.x, y=w.y, w=w.w, h=w.h, **({"value": w.value} if w.value is not None else {}),
                         **({"enabled": False} if not w.enabled else {}), **({"layer": w.layer} if w.layer else {}), **({"dialog": w.dialog} if w.dialog else {}),
                         **({"help": w.help} if w.help else {})) for n, w in listed]
            same = rows == self.sent
            if jpeg == self.last and same and not force:
                return
            self.last = jpeg
            self.seq += 1
            await self.ws.send(HEADER.pack(1, time.monotonic() % 1000, self.seq) + jpeg)
            await self.send("media.frame.meta", seq=self.seq, display=0, captured=time.monotonic() % 1000)
            text = ui.words(u)
            if self.session_busy():
                if same and self.table:
                    await self.send("ax.elements", table=f"p{self.table}", frame_seq=self.seq, frame=[ui.W, ui.H], unchanged=True, text=text)
                else:
                    self.table += 1
                    self.sent = rows
                    self.tables[f"p{self.table}"] = {n: w for n, w in listed}
                    await self.send("ax.elements", table=f"p{self.table}", frame_seq=self.seq, frame=[ui.W, ui.H], elements=rows, text=text)

    def session_busy(self):
        s = getattr(self, "session", None)
        return s is not None and s.lists_front

    async def report(self, after=None):
        d = self.desktop
        w = d.window.focused()
        focus = {}
        if w:
            focus = dict(ax_focus=dict(role=w.role, title=w.name, **({"after_cmd": after} if after else {})))
        await self.send("client.state", frontmost_app=d.front, frontmost_bundle=BUNDLES.get(d.front, "app." + d.front), **focus)

    async def pulse(self):
        """The screen goes on by itself: a video plays, a slow page arrives."""
        before = time.monotonic()
        while True:
            await asyncio.sleep(0.15)
            now = time.monotonic()
            self.desktop.tick(now - before)
            before = now
            await self.frame(force=False)

    async def read(self):
        pulse = asyncio.create_task(self.pulse())
        try:
            async for raw in self.ws:
                event = json.loads(raw)
                await self.take(event["type"], event["data"])
        finally:
            pulse.cancel()

    async def take(self, kind, d):
        self.events.append((time.monotonic(), kind, d))
        desk = self.desktop
        if kind == "computer.commands":
            for c in d["cmds"]:
                n = desk.actions + 1
                if desk.faults.due("popup", n):
                    title, text, buttons = POPUPS[n % len(POPUPS)]
                    desk.popup = dict(app=desk.window, title=title.format(app=desk.window.title()), text=text.format(app=desk.window.name), buttons=buttons)
                if desk.faults.due("moved", n):
                    desk.shift = 34
                table = self.tables.get((c.get("element") or {}).get("table"))
                if desk.faults.due("slow", n):
                    await asyncio.sleep(1.2)
                error = desk.line(c["line"], table)
                self.log.append(("line", c["line"], error, c.get("element")))
                await self.report(c["cmd_id"])
                await self.send("computer.command.results", results=[{"cmd_id": c["cmd_id"], "at": time.monotonic() % 1000, "ok": not error, "error": error or None,
                                                                      "observed": {"open": "url" if "://" in c["line"] else "app"} if c["line"].startswith("open") else {}}])
            await self.frame()
            self.changed_at = time.monotonic()
            if self.after_line:
                await self.after_line(self)
        elif kind == "video.request":
            result = "search" if desk.offline else desk.video(d["title"])
            self.log.append(("native", f"play {d['title']!r}", result == "playing"))
            await self.send("video.result", id=d["id"], result=result)
            await self.frame()
        elif kind == "confirm.request":
            self.asked_ok.append(d["summary"])
            await self.send("confirm.reply", confirm_id=d["confirm_id"], approved=True)
        elif kind == "schedule.preview":
            desk.reminders.append((d["title"], d["when"]))
        elif kind in ("apps.close", "desktop.navigate", "system.control"):
            ok = desk.native(kind, d)
            if d.get("action") != "work_in":
                desk.actions += 1
                self.log.append(("native", " ".join(str(v) for k, v in d.items() if k != "id" and v), ok))
            await self.report()
            await self.frame()
            if d.get("id"):
                await self.send("native.result", id=d["id"], ok=ok)


@asynccontextmanager
async def practice(desk: Desk, cfg=None):
    """The real brain connected to `desk`. Gives (simulation, mac). What a
    tool would read from the real computer or the web is the desk's own."""
    from skyfall import mac_facts, public_lookup, recent_files
    from skyfall.server import dispatch, session, tools

    async def running():
        return [n for n in desk.running]

    async def lookup(q, provider=None):
        return ""

    async def manual_hint(self, text, app):
        return ""

    async def do_help(self, value):
        app, _, question = value.partition(":")
        found = desk.find(app) or (self.where or desk.front)
        topics = {**desk.apps[found].help, **(getattr(desk.apps[found], "page", lambda: None)() or desk.apps[found]).help}
        q = set(words(question).split()) - {"how", "to", "a", "the", "do"}
        best = sorted(topics.items(), key=lambda t: -len(q & set(words(" ".join(t)).split())))
        hits = [f"{k}: {v}" for k, v in best if q & set(words(k + " " + v).split())][:2]
        return tools.Result(True, f"From the help of {found}: " + " | ".join(hits)) if hits else tools.bad(f"the help of {found} says nothing about it")

    kept = [(tools, "running_apps"), (dispatch, "running_apps"), (session, "running_apps"), (public_lookup, "lookup"), (session.Session, "manual_hint"),
            (tools.Tools, "do_help"), (mac_facts, "tell"), (recent_files, "find")]
    old = [getattr(o, n) for o, n in kept]
    for (o, n), v in zip(kept, [running, running, running, lookup, manual_hint, do_help, lambda what: "nothing to report", lambda w, home=None: (None, [])]):
        setattr(o, n, v)
    try:
        async with Simulation(cfg) as sim:
            sim.cfg.one_brain = True
            async with sim.client(desk.front, make=lambda ws: PracticeMac(ws, sim.google, sim.heard, desk)) as mac:
                await mac.send("conversation.memory", enabled=True, learning=True)
                mac.sent = None
                await mac.frame()
                yield sim, mac
    finally:
        for (o, n), v in zip(kept, old):
            setattr(o, n, v)
