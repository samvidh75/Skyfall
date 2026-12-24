"""Apps made from a seed: new names, places, signs and menus every time.

What an app holds is ordinary (things with switches, numbers and choices), so
a person can ask for it in plain words. Where it is, what it is called and how
it is reached is not: that has to be found out in the app.
"""

from __future__ import annotations

import random

from .apps import by
from .ui import GLYPHS, GREY, App

SOUNDS = ["vo", "ra", "ki", "lum", "tes", "qua", "mir", "zan", "bel", "dro", "fen", "gus", "hil", "jor", "nex", "pim", "sko", "tur", "wex", "yal"]
THINGS = [("lamp", "lamps"), ("pump", "pumps"), ("tank", "tanks"), ("camera", "cameras"), ("oven", "ovens"), ("robot", "robots"), ("door", "doors"), ("greenhouse", "greenhouses"),
          ("boat", "boats"), ("speaker", "speakers"), ("drone", "drones"), ("aquarium", "aquariums")]
PLACES = ["North", "South", "Garden", "Cellar", "Attic", "Harbour", "Kitchen", "Lab", "Roof", "Yard", "Studio", "Bridge"]
SWITCHES = ["Power", "Alarm", "Night mode", "Child lock", "Auto start", "Quiet mode", "Backup"]
NUMBERS = ["Speed", "Heat", "Level", "Strength", "Delay"]
CHOICES = {"Colour": ["Red", "Green", "Blue", "White"], "Plan": ["Eco", "Normal", "Boost"], "Owner": ["Ana", "Ben", "Chloe", "Dev"]}
GLOBALS = ["Show warnings", "Metric units", "Weekly report", "Share with team", "Dark window"]


def word(rng, n=2):
    return "".join(rng.sample(SOUNDS, n)).capitalize()


class Strange(App):
    def __init__(self, desk=None, seed=0):
        super().__init__(desk)
        rng = random.Random(f"app{seed}")
        self.seed = seed
        self.name = word(rng) + rng.choice(["", " Desk", " Hub", " One", " Studio"])
        self.one, self.many = rng.choice(THINGS)
        names = [f"{p} {self.one}" for p in rng.sample(PLACES, rng.randint(4, 7))]
        self.switches = rng.sample(SWITCHES, rng.randint(2, 4))
        self.numbers = rng.sample(NUMBERS, rng.randint(1, 2))
        self.choices = rng.sample(list(CHOICES), rng.randint(1, 2))
        self.globals = rng.sample(GLOBALS, 3)
        self.s = dict(items=[dict(name=n, **{k: rng.random() < .5 for k in self.switches}, **{k: rng.randrange(0, 101, 5) for k in self.numbers},
                                  **{k: rng.choice(CHOICES[k]) for k in self.choices}) for n in names],
                      options={g: rng.random() < .5 for g in self.globals})
        # How it looks and works.
        self.side = rng.choice(["left", "right", "bottom", "cards"])
        self.signs = rng.random() < .6  # its tools are signs, not words
        self.named = rng.random() < .5  # the signs have names a screen reader can say
        self.glyph = dict(zip(("options", "new", "edit", "remove", "help"), rng.sample(GLYPHS, 5)))
        self.words = {"options": rng.choice(["Options", word(rng), "Setup"]), "new": rng.choice(["New", "Add", "Create"]) + f" {self.one}",
                      "edit": rng.choice(["Rename", "Edit name"]), "remove": rng.choice(["Remove", "Take out"]), "help": rng.choice(["Help", "?", "Guide"])}
        self.stepper = rng.random() < .5  # numbers by plus and minus, not a slider
        self.deep = rng.random() < .5  # some settings are behind a second page
        self.apply = rng.random() < .4  # changes count only after a button
        self.applyword = rng.choice(["Apply", "Keep changes", "Confirm"])
        self.paper = rng.choice(["#ffffff", "#f7f4ee", "#eef3f7", "#f3eef7"])
        self.combo = rng.choice(["cmd+,", "cmd+o", "cmd+shift+s"])
        self.ui = dict(at=None, page="main", more=False, draft=None, name=None, open=None)
        where = f"the {self.glyph['options']} sign" if self.signs else self.words["options"]
        self.help = {
            f"change a {self.one}": f"Choose the {self.one}." + (" Some settings are under More." if self.deep else "") + (f" Press {self.applyword} or nothing is kept." if self.apply else ""),
            "app settings": f"Press {where} or {self.combo}.",
            f"add a {self.one}": f"Press the {self.glyph['new']} sign." if self.signs else f"Press {self.words['new']}.",
            f"rename or remove a {self.one}": f"Choose the {self.one} first, then use the tools at the top.",
        }

    def menus(self):
        return {"App": [(self.words["options"], self.combo, lambda: self.go(page="options"))], "Help": [("Guide", "cmd+shift+/", lambda: self.go(page="help"))]}

    def tool(self, u, x, y, key, on, enabled=True):
        if self.signs:
            u.icon(x, y, self.glyph[key], self.words[key], on, ax=True if self.named else False, enabled=enabled)
            return 44
        w = 24 + 9 * len(self.words[key])
        u.button(x, y, w, 32, self.words[key], on, enabled=enabled)
        return w + 8

    def pick(self, name):
        self.go(at=name, more=False, draft=dict(by(self.s["items"], "name", name)), page="main")

    def put(self, key, value):
        self.ui["draft"][key] = value
        if not self.apply:
            by(self.s["items"], "name", self.ui["at"])[key] = value

    def keep(self):
        by(self.s["items"], "name", self.ui["at"]).update(self.ui["draft"])

    def new(self):
        n = 1
        while by(self.s["items"], "name", f"{self.one.capitalize()} {n}"):
            n += 1
        self.s["items"].append(dict(name=f"{self.one.capitalize()} {n}", **{k: False for k in self.switches}, **{k: 0 for k in self.numbers}, **{k: CHOICES[k][0] for k in self.choices}))
        self.pick(f"{self.one.capitalize()} {n}")

    def rename(self):
        name = (self.ui["name"] or "").strip()
        if name and not by(self.s["items"], "name", name):
            by(self.s["items"], "name", self.ui["at"])["name"] = name
            self.pick(name)
        self.go(name=None)

    def remove(self):
        self.s["items"].remove(by(self.s["items"], "name", self.ui["at"]))
        self.go(at=None)

    def view(self, u):
        ui, s = self.ui, self.s
        u.text(20, 14, self.name, 20, True)
        x = 1260
        for key, on, need in (("help", lambda: self.go(page="main" if ui["page"] == "help" else "help"), False),
                              ("options", lambda: self.go(page="main" if ui["page"] == "options" else "options"), False),
                              ("remove", self.remove, True), ("edit", lambda: self.go(name=ui["at"], focus=("AXTextField", "New name"), all=True), True), ("new", self.new, False)):
            w = 44 if self.signs else 32 + 9 * len(self.words[key])
            x -= w
            self.tool(u, x, 10, key, on, not need or bool(ui["at"]))
        if ui["page"] == "help":
            y = 80
            for k, v in self.help.items():
                u.text(60, y, k.capitalize(), 17, True)
                y = u.lines(60, y + 26, 900, v) + 18
            return
        if ui["page"] == "options":
            u.text(60, 80, self.words["options"], 20, True)
            for i, g in enumerate(self.globals):
                u.check(60, 130 + 50 * i, g, s["options"][g], lambda g=g: s["options"].update({g: not s["options"][g]}))
            u.button(60, 320, 90, 32, "Close", lambda: self.go(page="main"))
            return
        n = len(s["items"])
        ix, iy = {"left": (300, 80), "right": (40, 80), "bottom": (40, 80), "cards": (40, 330)}[self.side]
        for i, it in enumerate(s["items"]):
            box = {"left": (16, 70 + 44 * i, 250, 38), "right": (1010, 70 + 44 * i, 250, 38), "bottom": (16 + (1250 // max(n, 1)) * i, 740, 1250 // max(n, 1) - 8, 44),
                   "cards": (20 + 310 * (i % 4), 70 + 110 * (i // 4), 300, 100)}[self.side]
            u.row(*box, it["name"], lambda it=it: self.pick(it["name"]), chosen=ui["at"] == it["name"], role="AXButton" if self.side in ("bottom", "cards") else "AXRow", size=14)
        d = ui["draft"]
        if not ui["at"] or d is None or not by(s["items"], "name", ui["at"]):
            u.text(ix, iy, f"Choose a {self.one}", 17, color=GREY)
            return
        u.text(ix, iy, ui["at"], 24, True)
        keys = [*self.switches, *self.numbers, *self.choices]
        first, second = (keys[::2], keys[1::2]) if self.deep else (keys, [])
        y = iy + 48
        for k in (second if ui["more"] else first):
            if k in self.switches:
                u.check(ix, y, k, d[k], lambda k=k: self.put(k, not d[k]))
            elif k in self.numbers:
                u.text(ix, y, f"{k}: {d[k]}")
                if self.stepper:
                    u.button(ix + 160, y - 4, 36, 30, f"{k} down", lambda k=k: self.put(k, max(0, d[k] - 5)), show="–")
                    u.button(ix + 204, y - 4, 36, 30, f"{k} up", lambda k=k: self.put(k, min(100, d[k] + 5)), show="+")
                else:
                    u.slider(ix + 160, y - 2, 300, k, d[k], 0, 100, lambda v, k=k: self.put(k, 5 * round(float(v) / 5)))
            else:
                u.text(ix, y + 2, k)
                u.popup(ix + 160, y - 3, 170, k, d[k], CHOICES[k], lambda v, k=k: self.put(k, v))
            y += 44
        if self.deep:
            u.button(ix, y + 4, 90, 32, "Less" if ui["more"] else "More", lambda: self.go(more=not ui["more"]))
        if self.apply:
            u.button(ix + 110, y + 4, 140, 32, self.applyword, self.keep, style="blue", enabled=d != by(s["items"], "name", ui["at"]))
        if ui["name"] is not None:
            with u.layer("dialog", self.words["edit"], 440, 260, 400, 160):
                u.text(464, 280, self.words["edit"], 17, True)
                u.field(464, 312, 350, 34, "New name", ui["name"], lambda v: self.go(name=v), self.rename)
                u.button(704, 364, 110, 34, "OK", self.rename, style="blue")
                u.button(584, 364, 110, 34, "Cancel", lambda: self.go(name=None))
