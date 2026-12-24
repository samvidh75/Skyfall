"""Ordinary apps for the practice computer."""

from __future__ import annotations

import re

from .ui import GREY, App

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def clock(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def by(items, key, value):
    return next((i for i in items if i[key] == value), None)


class Music(App):
    name = "Music"
    help = {"like a song": "Press the heart next to a song.", "add to a playlist": "Click a song with the right mouse button and choose a playlist.",
            "shuffle and repeat": "Both are at the bottom, next to the player."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(songs=[], playlists={}, playing="", paused=True, shuffle=False, repeat="Off", volume=50)
        self.ui = dict(list="All songs", find="", open=None)

    def shown(self):
        lst = self.ui["list"]
        songs = self.s["songs"] if lst == "All songs" else [s for s in self.s["songs"] if s["liked"]] if lst == "Liked" else \
            [by(self.s["songs"], "title", t) for t in self.s["playlists"].get(lst, [])]
        f = self.ui["find"].casefold()
        return [s for s in songs if f in (s["title"] + " " + s["artist"]).casefold()]

    def play(self, title):
        self.s.update(playing=title, paused=False)

    def step(self, n):
        order = [s["title"] for s in self.shown()] or [s["title"] for s in self.s["songs"]]
        i = order.index(self.s["playing"]) if self.s["playing"] in order else -n
        self.play(order[(i + n) % len(order)])

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 220, 800)
        u.field(16, 16, 188, 32, "Search songs", ui["find"], lambda v: self.go(find=v), role="AXSearchField")
        for i, name in enumerate(["All songs", "Liked", *s["playlists"]]):
            u.row(10, 66 + 36 * i, 200, 32, name, lambda n=name: self.go(list=n), chosen=ui["list"] == name)
        u.text(250, 24, ui["list"], 26, True)
        songs = self.shown()
        with u.area("songs", 240, 70, 1020, 600, 44 * len(songs)):
            for i, song in enumerate(songs):
                y = 74 + 44 * i
                u.row(250, y, 700, 38, f"{song['title']} by {song['artist']}", lambda t=song["title"]: self.go(chosen=t), chosen=ui.get("chosen") == song["title"],
                      double=lambda t=song["title"]: self.play(t), right=lambda t=song["title"]: self.go(open="song", target=t),
                      show=f"{song['title']}   {song['artist']}")
                u.icon(980, y + 2, "play", f"Play {song['title']}", lambda t=song["title"]: self.play(t))
                u.icon(1030, y + 2, "heart", f"{'Unlike' if song['liked'] else 'Like'} {song['title']}", lambda x=song: x.update(liked=not x["liked"]),
                       color="#d6336c" if song["liked"] else "#9aa1ab")
        u.box(0, 690, 1280, 110, "#eceff3")
        u.text(24, 716, s["playing"] or "Nothing is playing", 18, True)
        u.text(24, 744, "Paused" if s["paused"] else "Playing", 14, color=GREY)
        u.icon(520, 716, "back", "Previous song", lambda: self.step(-1))
        u.icon(570, 716, "play" if s["paused"] else "pause", "Play" if s["paused"] else "Pause", lambda: s.update(paused=not s["paused"]) if s["playing"] else None)
        u.icon(620, 716, "next", "Next song", lambda: self.step(1))
        u.check(700, 722, "Shuffle", s["shuffle"], lambda: s.update(shuffle=not s["shuffle"]))
        u.popup(830, 718, 140, "Repeat", s["repeat"], ["Off", "One song", "All songs"], lambda v: s.update(repeat=v))
        u.slider(1000, 722, 220, "Music volume", s["volume"], 0, 100, lambda v: s.update(volume=v))
        if ui["open"] == "song":
            t = ui["target"]
            names = [p for p in s["playlists"]]
            with u.layer("menu", "Song", 400, 200, 260, 40 * len(names) + 10):
                for i, p in enumerate(names):
                    has = t in s["playlists"][p]
                    u.row(405, 205 + 40 * i, 250, 36, f"{'Remove from' if has else 'Add to'} {p}", role="AXMenuItem", on=lambda p=p, has=has: (
                        s["playlists"][p].remove(t) if has else s["playlists"][p].append(t), self.go(open=None)))

    def key(self, combo):
        if combo == "space" and self.s["playing"]:
            self.s["paused"] = not self.s["paused"]


class Mail(App):
    name = "Mail"
    help = {"write a message": "Press New message or cmd+n. It is kept in Drafts until you send it.", "move a message": "Open it and use the Move to menu.",
            "flag": "Open the message and press Flag."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(messages=[], drafts=[], sent=[])
        self.ui = dict(folder="Inbox", chosen=None, find="", open=None, write=None)

    FOLDERS = ["Inbox", "Work", "Family", "Receipts", "Archive", "Trash"]

    def compose(self, to="", subject="", body=""):
        self.s["drafts"].append(dict(to=to, subject=subject, body=body))
        self.go(write=len(self.s["drafts"]) - 1)

    def menus(self):
        return {"File": [("New message", "cmd+n", self.compose)]}

    def send(self):
        i = self.ui["write"]
        self.s["sent"].append(self.s["drafts"].pop(i))
        self.go(write=None)

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 200, 800)
        u.button(16, 16, 168, 34, "New message", lambda: self.compose(), style="blue")
        for i, f in enumerate([*self.FOLDERS, "Drafts", "Sent"]):
            n = sum(m["folder"] == f and not m["read"] for m in s["messages"]) if f in self.FOLDERS else len(s["drafts"]) if f == "Drafts" else 0
            u.row(10, 66 + 36 * i, 180, 32, f, lambda f=f: self.go(folder=f, chosen=None, write=None), chosen=ui["folder"] == f, show=f"{f}  {n}" if n else f)
        u.field(216, 16, 340, 32, "Search mail", ui["find"], lambda v: self.go(find=v), role="AXSearchField")
        if ui["folder"] in ("Drafts", "Sent"):
            for i, d in enumerate(s["drafts"] if ui["folder"] == "Drafts" else s["sent"]):
                u.row(212, 60 + 60 * i, 350, 54, f"{d['subject'] or 'No subject'} to {d['to'] or 'nobody'}", (lambda i=i: self.go(write=i)) if ui["folder"] == "Drafts" else None)
        else:
            f = ui["find"].casefold()
            found = [m for m in s["messages"] if (m["folder"] == ui["folder"] or f) and f in (m["from"] + m["subject"] + m["body"]).casefold()]
            with u.area("mail", 206, 56, 360, 740, 64 * len(found)):
                for i, m in enumerate(found):
                    u.row(212, 60 + 64 * i, 346, 58, f"{m['from']}: {m['subject']}", lambda m=m: (m.update(read=True), self.go(chosen=m["id"], write=None)),
                          chosen=ui["chosen"] == m["id"], bold=not m["read"], show=("⚑ " if m["flag"] else "") + f"{m['from']}: {m['subject']}")
        if ui["write"] is not None and ui["write"] < len(s["drafts"]):
            d = s["drafts"][ui["write"]]
            u.text(600, 20, "New message", 22, True)
            u.field(600, 64, 640, 34, "To", d["to"], lambda v: d.update(to=v))
            u.field(600, 108, 640, 34, "Subject", d["subject"], lambda v: d.update(subject=v))
            u.field(600, 152, 640, 420, "Message", d["body"], lambda v: d.update(body=v), area=True)
            u.button(600, 590, 100, 34, "Send", self.send, enabled=bool(d["to"]), style="blue")
            u.button(720, 590, 140, 34, "Save and close", lambda: self.go(write=None, folder="Drafts"))
            u.button(880, 590, 120, 34, "Discard draft", lambda: (s["drafts"].pop(ui["write"]), self.go(write=None)))
        elif m := by(s["messages"], "id", ui["chosen"]):
            u.text(600, 70, m["subject"], 22, True)
            u.text(600, 104, f"From {m['from']}", 15, color=GREY)
            u.button(600, 18, 80, 32, "Reply", lambda: self.compose(m["from"], "Re: " + m["subject"]))
            u.button(690, 18, 90, 32, "Forward", lambda: self.compose("", "Fwd: " + m["subject"], m["body"]))
            u.button(790, 18, 80, 32, "Unflag" if m["flag"] else "Flag", lambda: m.update(flag=not m["flag"]))
            u.button(880, 18, 120, 32, "Mark as unread", lambda: (m.update(read=False), self.go(chosen=None)))
            u.popup(1010, 20, 130, "Move to", m["folder"], self.FOLDERS, lambda v: (m.update(folder=v), self.go(chosen=None)))
            u.button(1150, 18, 80, 32, "Delete", lambda: (m.update(folder="Trash"), self.go(chosen=None)))
            u.lines(600, 144, 640, m["body"])


class Chat(App):
    name = "Chat"
    help = {"mute somebody": "Open the conversation and press the three dots.", "drafts": "Words you have not sent stay in the box of that conversation."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(talks=[])
        self.ui = dict(who=None, open=None)

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 300, 800)
        for i, t in enumerate(s["talks"]):
            last = t["lines"][-1] if t["lines"] else ["", ""]
            u.row(10, 16 + 66 * i, 280, 60, t["who"], lambda t=t: (self.go(who=t["who"], open=None), t.update(unread=0)), chosen=ui["who"] == t["who"],
                  show=t["who"] + (f"  ({t['unread']} new)" if t["unread"] else "") + ("  muted" if t["muted"] else ""))
            u.text(20, 54 + 66 * i, last[1][:34], 12, color=GREY)
        t = by(s["talks"], "who", ui["who"])
        if not t:
            u.text(560, 380, "Choose a conversation", 18, color=GREY)
            return
        u.text(330, 24, t["who"], 22, True)
        u.icon(1220, 16, "dots", "Conversation options", lambda: self.go(open="more"))
        for i, (who, words) in enumerate(t["lines"][-11:]):
            u.text(330 if who != "me" else 700, 80 + 52 * i, f"{'You' if who == 'me' else who}: {words}", 15)

        def send():
            if t["draft"].strip():
                t["lines"].append(["me", t["draft"].strip()])
                t["draft"] = ""
        u.field(330, 730, 800, 40, "Write a message", t["draft"], lambda v: t.update(draft=v), send)
        u.button(1150, 732, 90, 36, "Send", send, enabled=bool(t["draft"].strip()), style="blue")
        if ui["open"] == "more":
            with u.layer("menu", "Conversation options", 1040, 56, 220, 90):
                u.row(1045, 61, 210, 36, "Unmute" if t["muted"] else "Mute", lambda: (t.update(muted=not t["muted"]), self.go(open=None)), role="AXMenuItem")
                u.row(1045, 101, 210, 36, "Mark as unread", lambda: (t.update(unread=1), self.go(open=None, who=None)), role="AXMenuItem")


class Calendar(App):
    name = "Calendar"
    help = {"add an event": "Press the plus sign or cmd+n, fill in the form and press Save.", "move an event": "Drag it to another day, or open it and change the day.",
            "delete an event": "Open it and press Delete event."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(events=[])
        self.ui = dict(edit=None, open=None)

    TIMES = [f"{h:02d}:{m}" for h in range(8, 20) for m in ("00", "30")]

    def new(self):
        self.go(edit=dict(id=None, title="", day="Mon", at="09:00", alert="None"))

    def menus(self):
        return {"File": [("New event", "cmd+n", self.new)]}

    def save(self):
        e = dict(self.ui["edit"])
        old = by(self.s["events"], "id", e["id"])
        if old:
            old.update(e)
        else:
            e["id"] = max([x["id"] for x in self.s["events"]], default=0) + 1
            self.s["events"].append(e)
        self.go(edit=None)

    def view(self, u):
        s, ui = self.s, self.ui
        u.text(24, 18, "This week", 24, True)
        u.icon(1220, 14, "plus", "New event", self.new)
        for i, day in enumerate(DAYS):
            u.box(20 + 178 * i, 60, 172, 720)
            u.text(30 + 178 * i, 68, day, 16, True)
            for j, e in enumerate(sorted((e for e in s["events"] if e["day"] == day), key=lambda e: e["at"])):
                def dropped(x2, _y, e=e):
                    e["day"] = DAYS[max(0, min(6, (x2 - 20) // 178))]
                u.button(26 + 178 * i, 100 + 58 * j, 160, 50, f"{e['at']} {e['title']}", lambda e=e: self.go(edit=dict(e)), drag=dropped, size=13)
        e = ui["edit"]
        if e is not None:
            with u.layer("dialog", "Event", 400, 160, 480, 380):
                u.text(424, 180, "New event" if e["id"] is None else "Event", 20, True)
                u.field(424, 220, 430, 34, "Title", e["title"], lambda v: e.update(title=v))
                u.text(424, 272, "Day")
                u.popup(500, 266, 160, "Day", e["day"], DAYS, lambda v: e.update(day=v))
                u.text(424, 316, "Time")
                u.field(500, 308, 160, 32, "Time", e["at"], lambda v: e.update(at=v))
                u.text(424, 360, "Alert")
                u.popup(500, 354, 200, "Alert", e["alert"], ["None", "5 minutes before", "1 hour before", "1 day before"], lambda v: e.update(alert=v))
                u.button(740, 490, 110, 34, "Save", self.save, enabled=bool(e["title"]) and re.fullmatch(r"\d\d:\d\d", e["at"]) is not None, style="blue")
                u.button(620, 490, 110, 34, "Cancel", lambda: self.go(edit=None))
                if e["id"] is not None:
                    u.button(424, 490, 130, 34, "Delete event", lambda: (s["events"].remove(by(s["events"], "id", e["id"])), self.go(edit=None)))


class Files(App):
    name = "Finder"
    help = {"rename a file": "Select it and press return, or click it with the right mouse button and choose Rename.",
            "move a file": "Drag it onto a folder in the sidebar, or use Move to in the right-click menu."}
    FOLDERS = ["Desktop", "Documents", "Downloads", "Pictures", "Projects", "Trash"]

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(files=[], folders=list(self.FOLDERS))
        self.ui = dict(folder="Documents", chosen=None, open=None, name=None, find="", sort="Name")

    def shown(self):
        f = self.ui["find"].casefold()
        found = [x for x in self.s["files"] if (x["folder"] == self.ui["folder"] or f) and f in x["name"].casefold()]
        return sorted(found, key=lambda x: {"Name": x["name"].casefold(), "Size": -x["size"], "Date": x["days"]}[self.ui["sort"]])

    def new_folder(self):
        self.go(name=("folder", None, ""))

    def menus(self):
        return {"File": [("New folder", "cmd+shift+n", self.new_folder), ("Move to Trash", "cmd+delete", self.bin)]}

    def bin(self):
        if x := by(self.s["files"], "id", self.ui["chosen"]):
            x["folder"] = "Trash"

    def key(self, combo):
        x = by(self.s["files"], "id", self.ui["chosen"])
        if combo == "return" and x:
            self.go(name=("file", x["id"], x["name"]), focus=("AXTextField", "Name"), all=True)

    def named(self):
        kind, n, name = self.ui["name"]
        if name.strip():
            if kind == "folder":
                if name not in self.s["folders"]:
                    self.s["folders"].insert(-1, name.strip())
            else:
                by(self.s["files"], "id", n)["name"] = name.strip()
        self.go(name=None)

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 200, 800)
        for i, f in enumerate(s["folders"]):
            u.row(10, 16 + 36 * i, 180, 32, f, lambda f=f: self.go(folder=f, chosen=None, find=""), chosen=ui["folder"] == f)
        u.text(220, 18, ui["folder"], 22, True)
        u.button(700, 14, 110, 32, "New folder", self.new_folder)
        u.popup(830, 16, 120, "Sort by", ui["sort"], ["Name", "Size", "Date"], lambda v: self.go(sort=v))
        u.field(970, 14, 290, 32, "Search files", ui["find"], lambda v: self.go(find=v), role="AXSearchField")
        files = self.shown()

        def dropped(x2, y2, x):
            i = (y2 - 16) // 36
            if x2 < 200 and 0 <= i < len(s["folders"]):
                x["folder"] = s["folders"][i]
        with u.area("files", 210, 60, 1060, 730, 40 * len(files)):
            for i, x in enumerate(files):
                u.row(216, 64 + 40 * i, 1036, 36, x["name"], lambda x=x: self.go(chosen=x["id"]), chosen=ui["chosen"] == x["id"],
                      double=lambda x=x: self.desk.open_file(x) if self.desk else None, right=lambda x=x: self.go(open="file", chosen=x["id"]),
                      drag=lambda x2, y2, x=x: dropped(x2, y2, x))
                u.text(780, 72 + 40 * i, f"{x['size']} MB", 13, color=GREY)
                u.text(900, 72 + 40 * i, f"{x['days']} days ago", 13, color=GREY)
        x = by(s["files"], "id", ui["chosen"])
        if ui["open"] == "file" and x:
            places = [f for f in s["folders"] if f != x["folder"]]
            with u.layer("menu", x["name"], 480, 90, 260, 36 * (len(places) + 2) + 10):
                u.row(485, 95, 250, 32, "Rename", lambda: self.go(open=None, name=("file", x["id"], x["name"])), role="AXMenuItem")
                u.row(485, 131, 250, 32, "Duplicate", lambda: (s["files"].append({**x, "id": max(f["id"] for f in s["files"]) + 1, "name": "Copy of " + x["name"]}), self.go(open=None)), role="AXMenuItem")
                for i, f in enumerate(places):
                    u.row(485, 167 + 36 * i, 250, 32, f"Move to {f}", lambda f=f: (x.update(folder=f), self.go(open=None)), role="AXMenuItem")
        if ui["name"]:
            kind, n, name = ui["name"]
            with u.layer("dialog", "New folder" if kind == "folder" else "Rename", 440, 260, 400, 170):
                u.text(464, 280, "New folder" if kind == "folder" else "Rename", 18, True)
                u.field(464, 316, 350, 34, "Name", name, lambda v: self.go(name=(kind, n, v)), self.named)
                u.button(700, 372, 114, 34, "OK", self.named, style="blue")
                u.button(570, 372, 114, 34, "Cancel", lambda: self.go(name=None))


class Notes(App):
    name = "Notes"
    help = {"pin a note": "Open it and press Pin.", "new note": "Press New note or cmd+n."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(notes=[])
        self.ui = dict(at=0, find="")

    def new(self):
        self.s["notes"].insert(0, dict(title="", text="", pinned=False))
        self.go(at=0, find="", focus=("AXTextField", "Title"), all=False)

    def menus(self):
        return {"File": [("New note", "cmd+n", self.new)]}

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 300, 800)
        u.button(16, 14, 120, 32, "New note", self.new)
        u.field(146, 14, 140, 32, "Search notes", ui["find"], lambda v: self.go(find=v), role="AXSearchField")
        f = ui["find"].casefold()
        found = [i for i, n in enumerate(s["notes"]) if f in (n["title"] + n["text"]).casefold()]
        for row, i in enumerate(found):
            n = s["notes"][i]
            u.row(10, 60 + 46 * row, 280, 42, n["title"] or "Untitled", lambda i=i: self.go(at=i), chosen=ui["at"] == i, show=("Pinned: " if n["pinned"] else "") + (n["title"] or "Untitled"))
        if ui["at"] is not None and ui["at"] < len(s["notes"]):
            n = s["notes"][ui["at"]]
            u.field(330, 16, 700, 38, "Title", n["title"], lambda v: n.update(title=v))
            u.field(330, 66, 920, 700, "Note text", n["text"], lambda v: n.update(text=v), area=True)
            u.button(1050, 18, 90, 32, "Unpin" if n["pinned"] else "Pin", lambda: n.update(pinned=not n["pinned"]))
            u.button(1150, 18, 100, 32, "Delete note", lambda: (s["notes"].pop(ui["at"]), self.go(at=0)))


class Documents(App):
    name = "Documents"
    help = {"find and replace": "Press cmd+f, write both words and press Replace all.", "make text bold": "Press Bold. It works on the whole document.",
            "line spacing": "It is in the Layout panel."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(docs=[])
        self.ui = dict(at=0, find=None, swap="", panel="Text")

    def new(self):
        self.s["docs"].append(dict(name="Untitled", text="", bold=False, size=12, align="Left", spacing="Single"))
        self.go(at=len(self.s["docs"]) - 1)

    def menus(self):
        return {"File": [("New document", "cmd+n", self.new)], "Edit": [("Find and replace", "cmd+f", lambda: self.go(find="", swap=""))]}

    def replace(self):
        d = self.s["docs"][self.ui["at"]]
        if self.ui["find"]:
            d["text"] = d["text"].replace(self.ui["find"], self.ui["swap"])

    def view(self, u):
        s, ui = self.s, self.ui
        for i, d in enumerate(s["docs"]):
            u.tab(10 + 206 * i, 8, 200, 30, d["name"], lambda i=i: self.go(at=i, find=None), chosen=ui["at"] == i)
        u.icon(1236, 6, "plus", "New document", self.new)
        if ui["at"] >= len(s["docs"]):
            return
        d = s["docs"][ui["at"]]
        u.box(0, 44, 1280, 50, "#eceff3")
        u.field(12, 52, 240, 32, "Document name", d["name"], lambda v: d.update(name=v))
        u.button(980, 53, 150, 30, "Find and replace", lambda: self.go(find="", swap=""))
        for i, p in enumerate(("Text", "Layout")):
            u.tab(1140 + 66 * i, 53, 62, 30, p, lambda p=p: self.go(panel=p), chosen=ui["panel"] == p)
        if ui["panel"] == "Text":
            u.check(280, 57, "Bold", d["bold"], lambda: d.update(bold=not d["bold"]))
            u.text(380, 60, "Size")
            u.popup(420, 54, 80, "Text size", d["size"], [10, 12, 14, 18, 24, 36], lambda v: d.update(size=int(v)))
            for i, a in enumerate(("Left", "Centre", "Right")):
                u.tab(530 + 84 * i, 53, 78, 30, a, lambda a=a: d.update(align=a), chosen=d["align"] == a)
        else:
            u.text(280, 60, "Line spacing")
            u.popup(380, 54, 140, "Line spacing", d["spacing"], ["Single", "1.5 lines", "Double"], lambda v: d.update(spacing=v))
        u.field(200, 110, 880, 670, "Page", d["text"], lambda v: d.update(text=v), area=True)
        u.text(1100, 770, f"{len(d['text'].split())} words", 13, color=GREY)
        if ui["find"] is not None:
            with u.layer("sheet", "Find and replace", 760, 96, 420, 190):
                u.text(780, 110, "Find and replace", 17, True)
                u.field(780, 140, 380, 32, "Find", ui["find"], lambda v: self.go(find=v))
                u.field(780, 180, 380, 32, "Replace with", ui["swap"], lambda v: self.go(swap=v))
                u.button(780, 226, 120, 32, "Replace all", self.replace)
                u.button(1080, 226, 80, 32, "Close", lambda: self.go(find=None))

    def close_layer(self):
        super().close_layer()
        self.go(find=None)


def cell_value(cells, ref, seen=()):
    raw = str(cells.get(ref, ""))
    if not raw.startswith("="):
        return raw
    if ref in seen:
        return "Loop"
    m = re.fullmatch(r"=\s*(SUM|AVERAGE|MAX|MIN|COUNT)\(([A-Z])(\d+):([A-Z])(\d+)\)", raw.upper())

    def number(r):
        try:
            return float(cell_value(cells, r, (*seen, ref)).replace(",", ""))
        except ValueError:
            return None
    if m:
        got = [number(f"{chr(c)}{r}") for c in range(ord(m[2]), ord(m[4]) + 1) for r in range(int(m[3]), int(m[5]) + 1)]
        got = [g for g in got if g is not None]
        v = {"SUM": sum(got), "COUNT": len(got), "MAX": max(got, default=0), "MIN": min(got, default=0), "AVERAGE": sum(got) / len(got) if got else 0}[m[1]]
    else:
        text = re.sub(r"[A-Z]\d+", lambda r: str(number(r[0]) or 0), raw[1:].upper())
        if not re.fullmatch(r"[\d.+\-*/() ]+", text):
            return "Error"
        try:
            v = eval(text, {"__builtins__": {}})  # digits and signs only
        except (SyntaxError, ZeroDivisionError):
            return "Error"
    return f"{round(v, 2):g}" if abs(v) < 1e6 else str(round(v, 2))


class Spreadsheet(App):
    name = "Spreadsheet"
    COLS, ROWS = "ABCDEFGH", 18
    help = {"add up numbers": "Write =SUM(B2:B6) in an empty cell and press return.", "sort": "Choose a cell in the column and press Sort A to Z."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(sheets=[])
        self.ui = dict(at=0, cell="A1", edit=None)

    def cells(self):
        return self.s["sheets"][self.ui["at"]]["cells"]

    def put(self, text):
        c, ref = self.cells(), self.ui["cell"]
        if text == "":
            c.pop(ref, None)
        else:
            c[ref] = text

    def move(self, dc, dr):
        col, row = self.COLS.index(self.ui["cell"][0]), int(self.ui["cell"][1:])
        self.go(cell=f"{self.COLS[max(0, min(7, col + dc))]}{max(1, min(self.ROWS, row + dr))}", fresh=True)

    def typed_nowhere(self, text):
        parts = text.split("\t")
        for i, p in enumerate(parts):
            old = "" if self.ui.get("fresh", True) else self.cells().get(self.ui["cell"], "")
            self.put(old + p)
            self.go(fresh=False)
            if i < len(parts) - 1:
                self.move(1, 0)

    def type(self, text):
        if self.focused():
            return super().type(text)
        first = self.ui["cell"][0]
        for i, line in enumerate(text.split("\n")):
            if i:  # return after tabs goes back to the column where the row began
                self.go(cell=first + self.ui["cell"][1:])
                self.move(0, 1)
            if line:
                self.typed_nowhere(line)

    def key(self, combo):
        step = {"return": (0, 1), "down": (0, 1), "up": (0, -1), "tab": (1, 0), "right": (1, 0), "left": (-1, 0)}.get(combo)
        if step:
            self.move(*step)
        elif combo in ("delete", "backspace"):
            self.put("")
        elif len(combo) == 1:
            self.typed_nowhere(combo)

    def sort(self, down):
        c, col = self.cells(), self.ui["cell"][0]
        rows = sorted({int(r[1:]) for r in c if int(r[1:]) > 1})
        data = [{k: c.get(f"{k}{r}") for k in self.COLS} for r in rows]

        def order(d):
            v = str(d[col] or "")
            try:
                return (0, float(v.replace(",", "")), "")
            except ValueError:
                return (1, 0, v.casefold())
        data.sort(key=order, reverse=down)
        for r in rows:
            for k in self.COLS:
                c.pop(f"{k}{r}", None)
        for r, d in zip(rows, data):
            c.update({f"{k}{r}": v for k, v in d.items() if v is not None})

    def view(self, u):
        s, ui = self.s, self.ui
        for i, sh in enumerate(s["sheets"]):
            u.tab(10 + 186 * i, 764, 180, 30, sh["name"], lambda i=i: self.go(at=i, cell="A1", fresh=True), chosen=ui["at"] == i)
        c = self.cells()
        u.text(14, 18, ui["cell"], 16, True)
        u.field(70, 10, 700, 32, "Cell contents", c.get(ui["cell"], ""), self.put, lambda: (self.go(focus=None), self.move(0, 1)))
        u.button(800, 10, 120, 32, "Sort A to Z", lambda: self.sort(False))
        u.button(930, 10, 120, 32, "Sort Z to A", lambda: self.sort(True))
        u.button(1060, 10, 120, 32, "Bold row", lambda: s["sheets"][ui["at"]].setdefault("bold", []).append(int(ui["cell"][1:])))
        for i, col in enumerate(self.COLS):
            u.text(110 + 150 * i, 54, col, 14, True, ax=False)
        for r in range(1, self.ROWS + 1):
            y = 74 + 38 * (r - 1)
            u.text(12, y + 8, r, 14, True, ax=False)
            for i, col in enumerate(self.COLS):
                ref = f"{col}{r}"
                v = cell_value(c, ref)
                if v or ref == ui["cell"] or (r <= 12 and i < 6):
                    u.row(44 + 150 * i, y, 148, 36, f"{ref} {v}".strip(), lambda ref=ref: self.go(cell=ref, focus=None, fresh=True), role="AXCell",
                          chosen=ref == ui["cell"], show=v, size=14)
                else:
                    u.row(44 + 150 * i, y, 148, 36, ref, lambda ref=ref: self.go(cell=ref, focus=None, fresh=True), show="", ax=False)


class Slides(App):
    name = "Slides"
    help = {"change the look": "Open Design and choose a theme.", "change the order": "Choose a slide and press Move up or Move down.",
            "speaker notes": "They are under the slide."}
    THEMES = ["Plain", "Night", "Paper", "Ocean"]

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(slides=[], theme="Plain", timing=0)
        self.ui = dict(at=0, design=False)

    def add(self):
        self.s["slides"].insert(self.ui["at"] + 1, dict(title="", body="", notes="", hidden=False))
        self.go(at=self.ui["at"] + 1)

    def menus(self):
        return {"Slide": [("New slide", "cmd+m", self.add)]}

    def shift(self, n):
        sl, i = self.s["slides"], self.ui["at"]
        if 0 <= i + n < len(sl):
            sl[i], sl[i + n] = sl[i + n], sl[i]
            self.go(at=i + n)

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 240, 800)
        with u.area("slides", 0, 0, 240, 800, 84 * len(s["slides"])):
            for i, sl in enumerate(s["slides"]):
                u.row(12, 10 + 84 * i, 214, 76, f"Slide {i + 1}: {sl['title'] or 'Untitled'}", lambda i=i: self.go(at=i), chosen=ui["at"] == i, size=13,
                      show=f"{i + 1}  {sl['title'] or 'Untitled'}" + ("  hidden" if sl["hidden"] else ""))
        for i, (name, fn) in enumerate((("New slide", self.add), ("Duplicate", lambda: s["slides"].insert(ui["at"] + 1, dict(s["slides"][ui["at"]]))),
                                        ("Move up", lambda: self.shift(-1)), ("Move down", lambda: self.shift(1)),
                                        ("Delete slide", lambda: (s["slides"].pop(ui["at"]), self.go(at=max(0, ui["at"] - 1)))),
                                        ("Design", lambda: self.go(design=not ui["design"])))):
            u.button(260 + 126 * i, 12, 118, 32, name, fn)
        if not s["slides"]:
            return
        sl = s["slides"][min(ui["at"], len(s["slides"]) - 1)]
        u.check(1040, 16, "Hide this slide", sl["hidden"], lambda: sl.update(hidden=not sl["hidden"]))
        u.box(260, 60, 1000, 560, {"Plain": "#ffffff", "Night": "#30343c", "Paper": "#f7f1e1", "Ocean": "#d8ecf7"}[s["theme"]], "#b9bfc9")
        u.field(300, 120, 900, 60, "Slide title", sl["title"], lambda v: sl.update(title=v))
        u.field(300, 210, 900, 380, "Slide text", sl["body"], lambda v: sl.update(body=v), area=True)
        u.field(260, 640, 1000, 120, "Speaker notes", sl["notes"], lambda v: sl.update(notes=v), area=True)
        if ui["design"]:
            with u.layer("popover", "Design", 880, 50, 180, 170):
                for i, t in enumerate(self.THEMES):
                    u.row(886, 58 + 38 * i, 168, 34, t, lambda t=t: (s.update(theme=t), self.go(design=False)), chosen=s["theme"] == t)

    def close_layer(self):
        super().close_layer()
        self.go(design=False)


class Photos(App):
    name = "Photo Editor"
    help = {"remove the background": "Press the Remove background button in the Tools panel.", "make a picture brighter": "Use the Light panel.",
            "turn a picture": "Press Rotate. Each press turns it by 90 degrees.", "undo": "Press cmd+z."}
    FILTERS = ["None", "Warm", "Cold", "Black and white", "Old film"]

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(photos=[])
        self.ui = dict(at=0, panel="Light", undo=[])

    def do(self, **k):
        p = self.s["photos"][self.ui["at"]]
        self.ui["undo"].append((self.ui["at"], dict(p)))
        p.update(k)

    def undo(self):
        if self.ui["undo"]:
            i, p = self.ui["undo"].pop()
            self.s["photos"][i] = p

    def menus(self):
        return {"Edit": [("Undo", "cmd+z", self.undo)]}

    def view(self, u):
        s, ui = self.s, self.ui
        for i, p in enumerate(s["photos"]):
            u.row(10 + 196 * i, 740, 190, 46, p["name"], lambda i=i: self.go(at=i), chosen=ui["at"] == i)
        p = s["photos"][ui["at"]]

        def paint(d, w):
            shade = int(60 + p["brightness"] * 1.5)
            d.rectangle([w.x, w.y, w.x + w.w, w.y + w.h], fill="#ffffff" if not p["background"] else (shade, min(255, shade + 20), min(255, shade + 45)), outline="#8b929c")
            cx, cy = w.middle
            c = {"None": "#c0392b", "Warm": "#e07b39", "Cold": "#4a7fb5", "Black and white": "#555555", "Old film": "#8a7152"}[p["filter"]]
            if p["rotation"] % 180:
                d.ellipse([cx - 110, cy - 190, cx + 110, cy + 190], fill=c)
            else:
                d.ellipse([cx - 190, cy - 110, cx + 190, cy + 110], fill=c)
        u.text(20, 16, p["name"], 20, True)
        u.canvas(20, 56, 880, 660, "Picture", paint=paint)
        for i, n in enumerate(("Light", "Colour", "Tools")):
            u.tab(930 + 112 * i, 16, 106, 32, n, lambda n=n: self.go(panel=n), chosen=ui["panel"] == n)
        if ui["panel"] == "Light":
            for i, k in enumerate(("brightness", "contrast", "shadows")):
                u.text(930, 80 + 80 * i, f"{k.title()} {p[k]}")
                u.slider(930, 106 + 80 * i, 320, k.title(), p[k], 0, 100, lambda v, k=k: self.do(**{k: v}))
        elif ui["panel"] == "Colour":
            u.text(930, 80, "Filter")
            for i, f in enumerate(self.FILTERS):
                u.row(930, 106 + 40 * i, 320, 36, f, lambda f=f: self.do(filter=f), chosen=p["filter"] == f)
            u.text(930, 330, f"Saturation {p['saturation']}")
            u.slider(930, 356, 320, "Saturation", p["saturation"], 0, 100, lambda v: self.do(saturation=v))
        else:
            u.button(930, 80, 320, 36, "Rotate", lambda: self.do(rotation=(p["rotation"] + 90) % 360))
            u.button(930, 126, 320, 36, "Remove background" if p["background"] else "Bring back background", lambda: self.do(background=not p["background"]))
            u.text(930, 184, "Crop")
            u.popup(990, 178, 200, "Crop", p["crop"], ["Original", "Square", "16:9", "4:5"], lambda v: self.do(crop=v))
        u.button(930, 670, 154, 36, "Undo", self.undo, enabled=bool(ui["undo"]))


class Maps(App):
    name = "Maps"
    help = {"plan a trip": "Press Directions and write where you start and where you go.", "save a place": "Choose it and press Save."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(places=[], saved=[], start="", end="", by="Car", view="Map", zoom=10)
        self.ui = dict(find="", place=None, trip=False)

    def key(self, combo):
        if combo in ("+", "-"):
            self.zoom(1 if combo == "+" else -1)

    def zoom(self, n):
        self.s["zoom"] = max(1, min(20, self.s["zoom"] + n))

    def view(self, u):
        s, ui = self.s, self.ui

        def paint(d, w):
            d.rectangle([w.x, w.y, w.x + w.w, w.y + w.h], fill={"Map": "#e8f0e3", "Satellite": "#5d6b52"}[s["view"]])
            for i in range(1, 7):
                d.line([(w.x, w.y + 110 * i), (w.x + w.w, w.y + 110 * i - 60)], fill="white", width=5)
                d.line([(w.x + 140 * i, w.y), (w.x + 140 * i + 50, w.y + w.h)], fill="white", width=4)
        u.canvas(330, 0, 950, 800, "Map", paint=paint)
        for _, p in enumerate(s["places"]):
            u.button(p["x"], p["y"], 130, 28, "Pin " + p["name"], lambda p=p: self.go(place=p["name"], trip=False), show=p["name"], size=12)
        u.icon(1230, 700, "plus", "Zoom in", lambda: self.zoom(1))
        u.button(1230, 744, 34, 34, "Zoom out", lambda: self.zoom(-1), show="–")
        u.popup(1130, 14, 130, "Map view", s["view"], ["Map", "Satellite"], lambda v: s.update(view=v))
        if ui["trip"]:
            names = [p["name"] for p in s["places"]]
            u.text(16, 18, "Directions", 20, True)
            u.field(16, 56, 290, 34, "Start", s["start"], lambda v: s.update(start=v))
            u.field(16, 100, 290, 34, "Destination", s["end"], lambda v: s.update(end=v))
            for i, m in enumerate(("Car", "Walk", "Train")):
                u.tab(16 + 98 * i, 146, 92, 32, m, lambda m=m: s.update(by=m), chosen=s["by"] == m)
            if s["start"] in names and s["end"] in names and s["start"] != s["end"]:
                a, b = by(s["places"], "name", s["start"]), by(s["places"], "name", s["end"])
                far = (abs(a["x"] - b["x"]) + abs(a["y"] - b["y"])) // 20
                u.text(16, 200, f"{far * {'Car': 1, 'Walk': 9, 'Train': 2}[s['by']]} minutes, {far} km", 18, True)
            u.button(16, 740, 90, 32, "Back", lambda: self.go(trip=False))
            return
        u.field(16, 14, 290, 34, "Search maps", ui["find"], lambda v: self.go(find=v, place=None), role="AXSearchField")
        u.button(16, 58, 140, 32, "Directions", lambda: self.go(trip=True))
        f = ui["find"].casefold()
        p = by(s["places"], "name", ui["place"])
        if p:
            u.text(16, 110, p["name"], 20, True)
            u.text(16, 140, f"{p['kind']}, {p['stars']} stars", color=GREY)
            u.text(16, 164, f"Open until {p['until']}", color=GREY)
            kept = p["name"] in s["saved"]
            u.button(16, 200, 130, 34, "Remove from saved" if kept else "Save", lambda: s["saved"].remove(p["name"]) if kept else s["saved"].append(p["name"]), size=13)
            u.button(156, 200, 150, 34, "Directions to here", lambda: (s.update(end=p["name"]), self.go(trip=True)), size=13)
            u.button(16, 740, 90, 32, "Back", lambda: self.go(place=None))
        else:
            for i, p in enumerate([p for p in s["places"] if f in (p["name"] + p["kind"]).casefold()]):
                u.row(10, 104 + 40 * i, 300, 36, f"{p['name']} ({p['kind']}, {p['stars']} stars)", lambda p=p: self.go(place=p["name"]), size=13)


class Settings(App):
    name = "System Settings"
    help = {"make the screen easier on the eyes": "Dark appearance and Night light are both under Display.", "stop notifications": "Notifications, then the app, or Focus for all of them.",
            "make the text larger": "Accessibility, then Text size.", "wallpaper": "Under Display."}
    PANES = ["Wi-Fi", "Bluetooth", "Notifications", "Focus", "Display", "Sound", "Battery", "Accessibility", "Keyboard", "General"]

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = {"Wi-Fi": True, "Network": "Home", "Bluetooth": True, "Do not disturb": False, "Dark appearance": False, "Night light": False, "Brightness": 60,
                  "Output volume": 50, "Mute": False, "Play sound at start": True, "Low power mode": False, "Show battery percentage": False, "Text size": "Medium",
                  "Reduce motion": False, "Zoom": False, "Key repeat": 50, "Auto-correct": True, "Computer name": "Practice Mac", "24-hour clock": False,
                  "Wallpaper": "Hills", "Notify": {"Mail": True, "Chat": True, "Calendar": True, "Music": False}}
        self.ui = dict(pane="Display", find="")

    LAYOUT = {"Wi-Fi": ["Wi-Fi", "Network"], "Bluetooth": ["Bluetooth"], "Focus": ["Do not disturb"],
              "Display": ["Brightness", "Dark appearance", "Night light", "Wallpaper"], "Sound": ["Output volume", "Mute", "Play sound at start"],
              "Battery": ["Low power mode", "Show battery percentage"], "Accessibility": ["Text size", "Reduce motion", "Zoom"],
              "Keyboard": ["Key repeat", "Auto-correct"], "General": ["Computer name", "24-hour clock"]}
    CHOICES = {"Network": ["Home", "Office", "Phone hotspot"], "Text size": ["Small", "Medium", "Large", "Very large"], "Wallpaper": ["Hills", "Sea", "City", "Plain grey"]}

    def pane_of(self, key):
        return next((p for p, keys in self.LAYOUT.items() if key in keys), None)

    def control(self, u, x, y, key):
        v = self.s[key]
        if isinstance(v, bool):
            u.check(x, y, key, v, lambda: self.s.update({key: not v}), role="AXCheckBox")
        elif isinstance(v, int):
            u.text(x, y, f"{key} {v}")
            u.slider(x, y + 24, 420, key, v, 0, 100, lambda n: self.s.update({key: int(n)}))
        elif key in self.CHOICES:
            u.text(x, y + 6, key)
            u.popup(x + 180, y, 220, key, v, self.CHOICES[key], lambda n: self.s.update({key: n}))
        else:
            u.text(x, y + 6, key)
            u.field(x + 180, y, 260, 32, key, v, lambda n: self.s.update({key: n}))

    def view(self, u):
        s, ui = self.s, self.ui
        u.box(0, 0, 260, 800)
        u.field(14, 14, 232, 32, "Search settings", ui["find"], lambda v: self.go(find=v), role="AXSearchField")
        f = ui["find"].casefold()
        if f:
            hits = [k for keys in self.LAYOUT.values() for k in keys if f in k.casefold()]
            for i, k in enumerate(hits):
                u.row(10, 60 + 38 * i, 240, 34, k, lambda k=k: self.go(pane=self.pane_of(k), find=""))
            if not hits:
                u.text(20, 64, "Nothing found", color=GREY)
        else:
            for i, p in enumerate(self.PANES):
                u.row(10, 60 + 38 * i, 240, 34, p, lambda p=p: self.go(pane=p), chosen=ui["pane"] == p)
        u.text(300, 24, ui["pane"], 26, True)
        if ui["pane"] == "Notifications":
            for i, (app, on) in enumerate(s["Notify"].items()):
                u.check(300, 80 + 48 * i, f"Allow notifications from {app}", on, lambda app=app, on=on: s["Notify"].update({app: not on}))
        else:
            for i, k in enumerate(self.LAYOUT[ui["pane"]]):
                self.control(u, 300, 80 + 72 * i, k)


class Game(App):
    """A drawn board: nothing on it has a name, only a place."""
    name = "Corners"
    help = {"move a piece": "Click a piece, then click an empty square next to it.", "win": "Bring the red piece to the marked corner."}
    COLOURS = {"red": "#d6336c", "blue": "#2d6cdf", "green": "#2b8a3e", "yellow": "#e0a800"}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(pieces={}, moves=0, goal=[5, 0])
        self.ui = dict(held=None)

    X, Y, S = 380, 120, 100

    def at(self, x, y):
        col, row = x // self.S, y // self.S
        if not (0 <= col < 6 and 0 <= row < 6):
            return
        here = next((c for c, p in self.s["pieces"].items() if p == [col, row]), None)
        held = self.ui["held"]
        if here:
            self.go(held=here)
        elif held:
            c, r = self.s["pieces"][held]
            if abs(c - col) + abs(r - row) == 1:
                self.s["pieces"][held] = [col, row]
                self.s["moves"] += 1
            self.go(held=None)

    def view(self, u):
        s = self.s

        def paint(d, w):
            for c in range(6):
                for r in range(6):
                    x, y = w.x + c * self.S, w.y + r * self.S
                    d.rectangle([x, y, x + self.S, y + self.S], fill="#f4f6f9" if (c + r) % 2 else "#dfe4ec", outline="#aab1bd",
                                width=5 if [c, r] == s["goal"] else 1)
            for n, (c, r) in s["pieces"].items():
                x, y = w.x + c * self.S, w.y + r * self.S
                d.ellipse([x + 18, y + 18, x + 82, y + 82], fill=self.COLOURS[n], outline="black" if self.ui["held"] == n else None, width=5)
        u.text(40, 30, "Corners", 26, True)
        u.text(40, 70, f"Moves: {s['moves']}")
        u.canvas(self.X, self.Y, 600, 600, "Board", self.at, paint)
        for i in range(6):
            u.text(self.X + 44 + 100 * i, self.Y - 26, "ABCDEF"[i], 16, True, ax=False)
            u.text(self.X - 26, self.Y + 40 + 100 * i, i + 1, 16, True, ax=False)
        u.button(40, 110, 140, 34, "New game", lambda: s.update(pieces={k: [0, 5 - i] for i, k in enumerate(s["pieces"])}, moves=0))




ALL = [Music, Mail, Chat, Calendar, Files, Notes, Documents, Spreadsheet, Slides, Photos, Maps, Settings, Game]
