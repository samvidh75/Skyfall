"""A simulated Mac for the shipped brain.

It speaks the client's protocol and keeps the state a command should change:
apps, windows, Chrome tabs, volume, scroll position. Native tab and app
requests follow the matching rules of the Swift client (AppClose.swift). It
says nothing about real screens, microphones or models.
"""

from __future__ import annotations

import asyncio
import copy
import json
import re
import tempfile
import time
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import unquote_plus

from fake_google import fake_google
from PIL import Image
from sim_phrases import CHROME, SAFARI, SHOP
from ws_test_server import APP_OWNER_TOKEN, owner_fields, socket_dir, ws_connection

from skyfall.cli import serve_notes
from skyfall.config import Config
from skyfall.safety import acting
from skyfall.server import Hub
from skyfall.server.session import HEADER, Session

BUNDLES = {CHROME: "com.google.Chrome", SAFARI: "com.apple.Safari", SHOP: "com.adobe.Photoshop", "Notes": "com.apple.Notes"}
INSTALLED = {"calculator": "Calculator", "spotify": "Spotify", "safari": SAFARI, "google chrome": CHROME, "chrome": CHROME,
             "notes": "Notes", "finder": "Finder", "adobe photoshop 2026": SHOP, "photoshop": SHOP, "calendar": "Calendar"}
SPEECH = b"\x00\x10" * 480 * 15 + bytes(960 * 80)
_JPEG = BytesIO()
Image.new("RGB", (1280, 800), "white").save(_JPEG, "JPEG")


def words(s: str) -> str:
    return " ".join(re.findall(r"\w+", s.casefold()))


class Desktop:
    """What can be seen to change."""

    def __init__(self, front=CHROME):
        self.running = [CHROME, "Spotify", SAFARI, SHOP]
        self.front = front
        self.tabs = [("Inbox - Gmail", "mail.google.com"), ("BBC News", "bbc.com"),
                     ("YouTube", "youtube.com"), ("Quarterly plan - Google Docs", "docs.google.com")]
        self.selected = 1
        self.closed = [("Flight status", "airline.example")]
        self.docs = {SAFARI: 3, SHOP: 2}  # tabs or documents in the other apps
        self.minimized, self.hidden, self.full = set(), set(), set()
        self.volume, self.muted, self.playing = 50, False, True
        self.scroll, self.history, self.reloads, self.shots = 1000, 5, 0, 0
        self.shown = 0
        self.urls: list[str] = []
        self.seeks: list[int] = []
        self.behind: list[bool] = []  # for each open the user asked for
        self.videos: list[str] = []
        self.keys: list[str] = []
        self.typed: list[str] = []

    def count(self, app):
        return self.docs.get(app, 0)

    def state(self):
        return {k: v for k, v in self.__dict__.items() if k not in {"keys", "history_log"}}

    def close_selected(self):
        self.closed.append(self.tabs.pop(self.selected))
        self.selected = min(self.selected, max(0, len(self.tabs) - 1))

    # ------------------------------------------------------- planner lines
    def line(self, line: str) -> str:
        """Run one command line; an error code or ""."""
        verb, _, rest = line.partition(" ")
        if verb == "open":
            return self.open(json.loads(rest) if rest.startswith('"') else rest)
        if verb == "press":
            self.press(rest)
        elif verb == "scroll":
            numbers = [int(float(n)) for n in re.findall(r"-?\d+(?:\.\d+)?", rest)]
            self.scroll = max(0, self.scroll + (numbers[-1] if numbers else 0))
        elif verb == "type":
            self.typed.append(rest)
        elif verb == "youtube":
            self.videos.append(json.loads(rest))
        return ""

    def open(self, name: str) -> str:
        if "://" in name:
            self.urls.append(name)
            if "youtube.com/results" in name:
                self.videos.append("search " + unquote_plus(name))
            return ""
        key = name.casefold()
        if key.endswith(" in chrome") or key == "netflix":  # Executor.open knows these sites
            self.urls.append("https://www." + key.removesuffix(" in chrome").replace(" ", "") + ".com/")
            return ""
        if (app := INSTALLED.get(key)) is None:
            return "open_not_found"
        if app not in self.running:
            self.running.append(app)
        self.front = app
        return ""

    def press(self, combo: str) -> None:
        keys = frozenset(combo.split()[0].split("+"))
        self.keys.append(combo)
        browser = self.front in (CHROME, SAFARI)
        if keys == {"cmd", "w"}:
            if self.front == CHROME:
                self.close_selected()
            elif self.docs.get(self.front):
                self.docs[self.front] -= 1
        elif keys == {"cmd", "t"} and self.front == CHROME:
            self.tabs.append(("New Tab", ""))
            self.selected = len(self.tabs) - 1
        elif keys == {"cmd", "shift", "t"} and self.front == CHROME and self.closed:
            self.tabs.append(self.closed.pop())
            self.selected = len(self.tabs) - 1
        elif keys == {"control", "tab"}:
            self.selected = (self.selected + 1) % len(self.tabs)
        elif keys == {"control", "shift", "tab"}:
            self.selected = (self.selected - 1) % len(self.tabs)
        elif keys == {"cmd", "q"}:
            self.running.remove(self.front)
        elif keys == {"cmd", "["} and browser:
            self.history -= 1
        elif keys == {"cmd", "r"} and browser:
            self.reloads += 1
        elif keys in ({"cmd", "up"}, {"home"}):
            self.scroll = 0
        elif keys in ({"cmd", "down"}, {"end"}):
            self.scroll = 9000

    # -------------------------------------------------- native requests
    def native(self, kind: str, d: dict) -> bool:
        if kind == "apps.close":
            return self.close(d["action"], d["names"].split("\n"))
        if kind == "desktop.navigate" and d["destination"] == "tab":
            where = d["value"]
            self.selected = {"next": (self.selected + 1) % len(self.tabs), "previous": (self.selected - 1) % len(self.tabs),
                             "last": len(self.tabs) - 1}.get(where, int(where) - 1 if where.isdigit() else self.selected)
            return True
        if kind == "system.control":
            return self.control(d["action"], d["value"])
        return False

    def control(self, action: str, value: str = "") -> bool:
        if action in ("show_next_open", "open_next_behind"):
            self.behind.append(action == "open_next_behind")
        elif action == "seek":
            self.seeks.append(int(value))
        elif action == "duplicate_tab":
            self.tabs.insert(self.selected + 1, self.tabs[self.selected])
            self.selected += 1
        elif action in ("volume_up", "volume_down"):
            self.volume += 10 if action == "volume_up" else -10
        elif action in ("mute", "unmute"):
            self.muted = action == "mute"
        elif action in ("minimize", "hide", "full_screen"):
            named = next((a for a in self.running if value and words(a) == words(value)), None)
            if value and not named:
                return False
            {"minimize": self.minimized, "hide": self.hidden, "full_screen": self.full}[action].add(named or self.front)
        elif action == "volume_set":
            self.volume = int(value)
        elif action == "screenshot":
            self.shots += 1
        elif action == "show_screenshot":
            if not self.shots:
                return False
            self.shown = self.shots
        elif action in ("pause", "resume"):  # one key on a keyboard: it toggles
            self.playing = not self.playing
        else:
            return False
        return True

    def close(self, action: str, names: list[str]) -> bool:
        if action in ("frontTab", "frontItem") and self.front == CHROME:
            self.close_selected()
            return True
        if action == "frontTab":
            return False  # "Chrome isn't in front"
        if action == "frontApp":
            self.running.remove(self.front)
            return True
        if action in ("frontWindow", "frontItem"):
            return bool(self.docs.pop(self.front, 0))
        if action == "namedTabs":
            key = f" {words(names[0])} "
            kept = [t for t in self.tabs if key not in f" {words(t[1])} "]
            closed, self.tabs = len(kept) < len(self.tabs), kept
            self.selected = min(self.selected, max(0, len(kept) - 1))
            return closed
        if action in ("namedTab", "focusTab", "tab"):
            key = " " + words(names[0]) + " "
            found = [i for i, t in enumerate(self.tabs)
                     if key in f" {words(t[0])} " or key in f" {words(t[1])} " or key.strip() == words(t[1]).split(" ")[-2]]
            if action == "tab" and self.selected in found:
                found = [self.selected]
            if len(found) != 1:
                return False
            if action == "focusTab":
                self.selected, self.front = found[0], CHROME
            else:
                self.selected = found[0]
                self.close_selected()
            return True
        if action == "visibleClose" and words(names[0]) in words(" ".join(self.tabs[self.selected])):
            self.close_selected()
            return True
        if action in ("quit", "visibleClose"):
            apps = [next((a for a in self.running if f" {words(n)} " in f" {words(a)} "), None) for n in names]
            if not any(apps) and action == "visibleClose":
                return self.close("namedTab", names)
            for app in filter(None, apps):
                self.running.remove(app)
            return all(apps)
        return False


class Mac:
    """One client connection around a Desktop."""

    CAPABILITIES = ("visible.close", "native.result", "system.control", "user.action")

    def __init__(self, ws, google, heard):
        self.ws, self.google, self._heard = ws, google, heard
        self.desktop = Desktop()
        self.events: list[tuple[float, str, dict]] = []
        self.busy = 0
        self.seq = 0
        self.changed_at = 0.0
        self.ack_s = 0.0
        self.asked_ok: list[str] = []  # approvals the user was shown

    async def send(self, kind, **data):
        await self.ws.send(json.dumps({"type": kind, "data": data}))

    async def frame(self):
        self.seq += 1
        await self.ws.send(HEADER.pack(1, time.monotonic() % 1000, self.seq) + _JPEG.getvalue())
        await self.send("media.frame.meta", seq=self.seq, display=0)

    async def report(self):
        front = self.desktop.front
        await self.send("client.state", frontmost_app=front, frontmost_bundle=BUNDLES.get(front, "app." + front))

    async def read(self):
        async for raw in self.ws:
            event = json.loads(raw)
            kind, d = event["type"], event["data"]
            self.events.append((time.monotonic(), kind, d))
            before = copy.deepcopy(self.desktop.state())
            if kind == "computer.commands":
                if self.ack_s:
                    await asyncio.sleep(self.ack_s)
                for c in d["cmds"]:
                    error = self.desktop.line(c["line"])
                    await self.send("computer.command.results",
                                    results=[{"cmd_id": c["cmd_id"], "at": 1, "ok": not error, "error": error}])
                await self.report()
                await self.frame()
            elif kind == "video.request":
                self.desktop.videos.append(d["title"])
                await self.send("video.result", id=d["id"], result="playing")
            elif kind == "confirm.request":
                self.asked_ok.append(d["summary"])
                await self.send("confirm.reply", confirm_id=d["confirm_id"], approved=True)
            elif kind in ("apps.close", "desktop.navigate", "system.control"):
                ok = self.desktop.native(kind, d)
                if d.get("id"):
                    await self.send("native.result", id=d["id"], ok=ok)
                await self.report()
            elif kind == "app.menu":
                await self.handle_menu(d)
            if self.desktop.state() != before:
                self.changed_at = time.monotonic()

    def said(self, start=0):
        return [d.get("text") or d.get("message") or "" for _, k, d in self.events[start:] if k in ("say", "answer.preview", "error")]


class Simulation:
    """The real hub, a stand-in Google and one client per phrase."""

    def __init__(self, cfg=None):
        self.heard = {}
        self.cfg = cfg

    async def __aenter__(self):
        import os

        os.environ.setdefault("GEMINI_API_KEY", "test-key")
        # One lock file per simulation: several run at once on one machine.
        self._lock = acting.lock_path
        self._home = tempfile.TemporaryDirectory()
        acting.lock_path = lambda: Path(self._home.name) / acting.FILE_NAME
        self._transcribe = Session.transcribe
        heard = self.heard

        async def transcribe(session, pcm):
            return heard["text"]

        Session.transcribe = transcribe
        self._google = fake_google()
        self.google = await self._google.__aenter__()
        cfg = self.cfg = self.cfg or Config(provider="gemini:gemini-3.1-flash-lite", stt="parakeet:v3", data_dir=self._home.name, dry_run=False)
        cfg.base_urls["gemini"] = self.google.base_url
        serve_notes(cfg)
        self.hub = Hub(cfg, owner_token=APP_OWNER_TOKEN)
        self._dir = socket_dir()
        self.path = self._dir.__enter__() + "/ws"
        return self

    async def __aexit__(self, *exc):
        Session.transcribe = self._transcribe
        acting.lock_path = self._lock
        self._home.cleanup()
        self._dir.__exit__(None, None, None)
        await self._google.__aexit__(None, None, None)

    def client(self, front=CHROME, make=None):
        """`make(ws)`: another kind of Mac, such as the practice computer."""
        sim = self

        class Client:
            async def __aenter__(self):
                self.cm = ws_connection(sim.hub.websocket, sim.path)
                ws = await self.cm.__aenter__()
                mac = make(ws) if make else Mac(ws, sim.google, sim.heard)
                if not make:
                    mac.desktop = Desktop(front)
                self.reader = asyncio.create_task(mac.read())
                await mac.send("session.create", mode="background", modes=["dry-run", "background", "drive"],
                               platform="macos", capabilities=list(mac.CAPABILITIES), **owner_fields())
                await mac.report()
                await mac.frame()
                await mac.send("live.start", provider="local:stream")
                async with asyncio.timeout(5):
                    while not any(k == "live.state" for _, k, _ in mac.events):
                        await asyncio.sleep(0.002)
                mac.session = max(sim.hub.sessions, key=lambda s: s.created if hasattr(s, "created") else id(s)) \
                    if len(sim.hub.sessions) > 1 else next(iter(sim.hub.sessions))
                return mac

            async def __aexit__(self, *exc):
                self.reader.cancel()
                await self.cm.__aexit__(None, None, None)
                async with asyncio.timeout(5):
                    while sim.hub.sessions:
                        await asyncio.sleep(0.002)

        return Client()

    async def say(self, mac, text, timeout=6.0):
        """Speak, wait until the brain is idle, and tell what happened."""
        self.heard["text"] = text
        before, start, asked = copy.deepcopy(mac.desktop), len(mac.events), len(self.google.prompts)
        began = time.monotonic()
        mac.changed_at = 0.0
        await mac.ws.send(HEADER.pack(2, 0, 0) + SPEECH)
        s = mac.session
        quiet = 0
        async with asyncio.timeout(timeout):
            await asyncio.sleep(0.01)
            while quiet < 3:
                live = s.live
                busy = (s.turn_busy() or (s.several_job and not s.several_job.done()) or any(not t.done() for t in s.read_jobs) or any(not t.done() for t in s.native_pending)
                        or live is None or live.queue or (live.worker and not live.worker.done()) or live.pending)
                quiet = 0 if busy else quiet + 1
                await asyncio.sleep(0.004)
        return SimpleNamespace(before=before, after=mac.desktop, said=mac.said(start), asked=len(self.google.prompts) - asked,
                               events=[k for _, k, _ in mac.events[start:]],
                               ms=(mac.changed_at - began) * 1000 if mac.changed_at else None)
