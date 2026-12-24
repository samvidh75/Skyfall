"""Websites for the practice browser, and the browser itself."""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from .apps import by, clock
from .ui import GREY, App

TOP = 88  # pages are drawn below the tab strip and the address bar


class Site(App):
    domain = "example.com"

    def visit(self, path: str, query: dict) -> None:
        """The address of this site that was opened."""

    def address(self) -> str:
        return f"https://{self.domain}/"


class Video(Site):
    name, domain = "VideoTube", "videotube.com"
    help = {"go to a moment": "Click the time bar, or press the arrow keys to skip 5 seconds. l skips 10 seconds.", "speed": "It is behind the gear sign.",
            "captions": "Press c or the captions button."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(videos=[], watching=None, paused=True, position=0.0, speed="Normal", captions=False, liked=[], later=[], subscribed=[], volume=100)
        self.ui = dict(find="", results=None, gear=False)

    def title(self):
        v = self.video()
        return f"{v['title']} - VideoTube" if v else "VideoTube"

    def address(self):
        v = self.video()
        return "https://videotube.com/" + (f"watch?v={v['id']}" if v else f"results?q={self.ui['results']}" if self.ui["results"] else "")

    def visit(self, path, query):
        if "v" in query and by(self.s["videos"], "id", query["v"][0]):
            self.watch(query["v"][0])
        elif q := query.get("q", query.get("search_query")):
            self.search(q[0])
        else:
            self.s["watching"] = None

    def video(self):
        return by(self.s["videos"], "id", self.s["watching"])

    def watch(self, vid):
        self.s.update(watching=vid, paused=False, position=0.0)
        self.go(gear=False)

    def search(self, q):
        self.s["watching"] = None
        self.go(results=q, find=q)

    def tick(self, dt):
        if (v := self.video()) and not self.s["paused"]:
            self.s["position"] = min(v["length"], self.s["position"] + dt * {"0.5": .5, "Normal": 1, "1.5": 1.5, "2": 2}[self.s["speed"]])

    def seek(self, t):
        if v := self.video():
            self.s["position"] = float(min(v["length"], max(0, t)))

    def key(self, combo):
        s, step = self.s, {"left": -5, "right": 5, "j": -10, "l": 10}.get(combo)
        if step:
            self.seek(s["position"] + step)
        elif combo in ("k", "space") and self.video():
            s["paused"] = not s["paused"]
        elif combo == "c":
            s["captions"] = not s["captions"]
        elif combo.isdigit() and self.video():
            self.seek(self.video()["length"] * int(combo) / 10)

    def toggle(self, key, value):
        lst = self.s[key]
        lst.remove(value) if value in lst else lst.append(value)

    def view(self, u):
        s, ui = self.s, self.ui
        u.link(16, 14, "VideoTube", lambda: (s.update(watching=None), self.go(results=None, find="")), 20)
        u.field(380, 10, 420, 34, "Search", ui["find"], lambda v: self.go(find=v), lambda: self.search(ui["find"]), role="AXSearchField")
        u.icon(806, 10, "search", "Search button", lambda: self.search(ui["find"]))
        v = self.video()
        if not v:
            q = set(re.findall(r"\w+", (ui["results"] or "").casefold()))
            found = [x for x in s["videos"] if not q or q & set(re.findall(r"\w+", (x["title"] + " " + x["by"]).casefold()))]
            found.sort(key=lambda x: -len(q & set(re.findall(r"\w+", x["title"].casefold()))))
            u.text(16, 60, f"Results for {ui['results']}" if ui["results"] else "For you", 17, True)
            if not found:
                u.text(16, 100, "No videos found")
            with u.area("found", 0, 88, 1280, 620, 74 * len(found)):
                for i, x in enumerate(found):
                    u.box(16, 92 + 74 * i, 110, 62, "#c4cad4")
                    u.link(140, 96 + 74 * i, x["title"], lambda x=x: self.watch(x["id"]), 17)
                    u.text(140, 124 + 74 * i, f"{x['by']}, {x['views']} views, {clock(x['length'])}, {x['age']}", 13, color=GREY)
            return
        dark = "#15181d"

        def paint(d, w):
            d.rectangle([w.x, w.y, w.x + w.w, w.y + w.h], fill=dark)
            cx, cy = w.middle
            n = int(s["position"]) % 60 * 6
            d.arc([cx - 60, cy - 60, cx + 60, cy + 60], 0, n or 360, fill="#8fa3c7", width=8)
        u.canvas(16, 56, 860, 480, "Video", lambda x, y: s.update(paused=not s["paused"]), paint)
        u.slider(16, 540, 860, "Seek", int(s["position"]), 0, v["length"], self.seek)
        u.icon(16, 570, "play" if s["paused"] else "pause", "Play" if s["paused"] else "Pause", lambda: s.update(paused=not s["paused"]))
        u.text(62, 578, f"{clock(s['position'])} / {clock(v['length'])}", ax=False)
        u.check(560, 576, "Captions", s["captions"], lambda: s.update(captions=not s["captions"]))
        u.icon(840, 570, "gear", "Player settings", lambda: self.go(gear=not ui["gear"]))
        u.text(16, 616, v["title"], 20, True)
        u.text(16, 646, f"{v['by']}, {v['views']} views", color=GREY)
        u.button(420, 640, 130, 32, "Subscribed" if v["by"] in s["subscribed"] else "Subscribe", lambda: self.toggle("subscribed", v["by"]))
        u.button(560, 640, 90, 32, "Liked" if v["id"] in s["liked"] else "Like", lambda: self.toggle("liked", v["id"]))
        u.button(660, 640, 216, 32, "Saved to Watch later" if v["id"] in s["later"] else "Save to Watch later", lambda: self.toggle("later", v["id"]))
        u.text(900, 60, "Next", 17, True)
        for i, x in enumerate([x for x in s["videos"] if x is not v][:7]):
            u.link(900, 92 + 60 * i, x["title"][:44], lambda x=x: self.watch(x["id"]), 14)
            u.text(900, 114 + 60 * i, f"{x['by']}, {clock(x['length'])}", 12, color=GREY)
        if ui["gear"]:
            with u.layer("popover", "Speed", 700, 410, 180, 154):
                u.text(712, 416, "Speed", 13, True)
                for i, sp in enumerate(("0.5", "Normal", "1.5", "2")):
                    u.row(706, 436 + 31 * i, 168, 29, sp, lambda sp=sp: (s.update(speed=sp), self.go(gear=False)), chosen=s["speed"] == sp, role="AXMenuItem")

    def close_layer(self):
        super().close_layer()
        self.go(gear=False)


class Shop(Site):
    name, domain = "Bazaar", "bazaar.com"
    help = {"sort products": "Use the Sort menu above the list.", "compare": "Tick Compare on up to three products."}

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(products=[], cart=[], wishlist=[], orders=[])
        self.ui = dict(find="", sort="Best match", top=0, new=False, item=None, cart=False)

    def title(self):
        p = by(self.s["products"], "id", self.ui["item"])
        return f"{p['name']} - Bazaar" if p else "Bazaar"

    def address(self):
        return "https://bazaar.com/" + (f"item/{self.ui['item']}" if self.ui["item"] else "cart" if self.ui["cart"] else "")

    def visit(self, path, query):
        n = path.rsplit("/", 1)[-1]
        self.go(item=int(n) if "item/" in path and n.isdigit() else None, cart=path.strip("/") == "cart", find=query.get("q", [""])[0])

    def shown(self):
        ui, f = self.ui, self.ui["find"].casefold().split()
        found = [p for p in self.s["products"] if all(w.rstrip("s") in (p["name"] + " " + p["kind"]).casefold() for w in f)
                 and (not ui["top"] or p["price"] <= ui["top"]) and not (ui["new"] and p["used"])]
        key = {"Price, low to high": lambda p: p["price"], "Price, high to low": lambda p: -p["price"], "Best rated": lambda p: -p["stars"]}.get(ui["sort"])
        return sorted(found, key=key) if key else found

    def view(self, u):
        s, ui = self.s, self.ui
        u.link(16, 14, "Bazaar", lambda: self.go(item=None, cart=False, find=""), 20)
        u.field(300, 10, 460, 34, "Search products", ui["find"], lambda v: self.go(find=v, item=None, cart=False), lambda: None, role="AXSearchField")
        u.button(1130, 10, 130, 34, f"Cart ({len(s['cart'])})", lambda: self.go(cart=True, item=None))
        if ui["cart"]:
            u.text(16, 66, "Your cart", 22, True)
            for i, n in enumerate(s["cart"]):
                p = by(s["products"], "id", n)
                u.text(16, 110 + 44 * i, f"{p['name']}, {p['price']:,}", 16)
                u.button(700, 104 + 44 * i, 100, 32, f"Remove {p['name']}", lambda n=n: s["cart"].remove(n), show="Remove")
            total = sum(by(s["products"], "id", n)["price"] for n in s["cart"])
            u.text(16, 580, f"Total {total:,}", 20, True)
            u.button(16, 620, 180, 40, "Place order", lambda: (s["orders"].append(list(s["cart"])), s["cart"].clear()), style="blue", enabled=bool(s["cart"]))
            return
        if p := by(s["products"], "id", ui["item"]):
            u.link(16, 60, "Back to products", lambda: self.go(item=None))
            u.box(16, 96, 420, 420, "#d7dce5")
            u.text(470, 96, p["name"], 24, True)
            y = 140
            for line in (f"Price: {p['price']:,}", f"Rating: {p['stars']} of 5 ({p['reviews']} reviews)", f"Condition: {'Refurbished' if p['used'] else 'New'}", *p["facts"]):
                u.text(470, y, line, 16)
                y += 30
            kept, incart = p["id"] in s["wishlist"], p["id"] in s["cart"]
            u.button(470, 440, 180, 40, "In your cart" if incart else "Add to cart", lambda: s["cart"].append(p["id"]), enabled=not incart, style="blue")
            u.button(670, 440, 200, 40, "Remove from wishlist" if kept else "Add to wishlist", lambda: s["wishlist"].remove(p["id"]) if kept else s["wishlist"].append(p["id"]))
            return
        u.text(16, 70, "Sort")
        u.popup(60, 62, 190, "Sort", ui["sort"], ["Best match", "Price, low to high", "Price, high to low", "Best rated"], lambda v: self.go(sort=v))
        u.text(280, 70, "Highest price")
        u.field(390, 60, 120, 32, "Highest price", ui["top"] or "", lambda v: self.go(top=int(re.sub(r"\D", "", v) or 0)))
        u.check(540, 66, "New only", ui["new"], lambda: self.go(new=not ui["new"]))
        found = self.shown()
        u.text(720, 70, f"{len(found)} products", color=GREY)
        with u.area("products", 0, 106, 1280, 600, 70 * len(found)):
            for i, p in enumerate(found):
                y = 110 + 70 * i
                u.box(16, y, 60, 60, "#d7dce5")
                u.link(92, y + 4, p["name"], lambda p=p: self.go(item=p["id"]), 17)
                u.text(92, y + 32, f"{p['price']:,}   {p['stars']} stars   {'Refurbished' if p['used'] else 'New'}", 14, color=GREY)
                u.icon(1100, y + 10, "heart", f"{'Remove' if p['id'] in s['wishlist'] else 'Add'} {p['name']} {'from' if p['id'] in s['wishlist'] else 'to'} wishlist",
                       lambda p=p: s["wishlist"].remove(p["id"]) if p["id"] in s["wishlist"] else s["wishlist"].append(p["id"]),
                       color="#d6336c" if p["id"] in s["wishlist"] else "#9aa1ab")


class Form(Site):
    name, domain = "City Office", "cityoffice.org"
    help = {"parking permit": "Fill in every field with a star, then press Check. Nothing is handed in until you press Submit."}
    KINDS = ["Resident", "Visitor", "Business"]

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(name="", email="", phone="", street="", plate="", kind="Resident", months=1, news=True, terms=False, checked=False, handed_in=False)
        self.ui = dict(page=1, wrong="")

    def title(self):
        return "Parking permit - City Office"

    def check(self):
        s = self.s
        missing = [k for k in ("name", "email", "plate") if not s[k]]
        wrong = f"Missing: {', '.join(missing)}" if missing else "The email address is not right" if "@" not in s["email"] else "Please accept the rules" if not s["terms"] else ""
        s["checked"] = not wrong
        self.go(wrong=wrong or "Everything is filled in. You can submit now.")

    def view(self, u):
        s, ui = self.s, self.ui
        u.text(40, 20, "Parking permit", 26, True)
        u.text(40, 56, f"Step {ui['page']} of 2", color=GREY)

        def put(k):
            return lambda v: s.update({k: v, "checked": False})
        if ui["page"] == 1:
            for i, (k, label) in enumerate((("name", "Full name *"), ("email", "Email *"), ("phone", "Phone"), ("street", "Street"))):
                u.text(40, 100 + 70 * i, label)
                u.field(40, 122 + 70 * i, 520, 34, label, s[k], put(k))
            u.button(40, 420, 120, 36, "Next", lambda: self.go(page=2), style="blue")
        else:
            u.text(40, 100, "Number plate *")
            u.field(40, 122, 300, 34, "Number plate *", s["plate"], put("plate"))
            u.text(40, 176, "Kind of permit")
            u.popup(40, 198, 220, "Kind of permit", s["kind"], self.KINDS, put("kind"))
            u.text(40, 246, "Months")
            u.text(120, 246, s["months"], name=f"Months: {s['months']}")
            u.button(160, 240, 34, 30, "One month less", lambda: s.update(months=max(1, s["months"] - 1)), show="–")
            u.button(200, 240, 34, 30, "One month more", lambda: s.update(months=min(12, s["months"] + 1)), show="+")
            u.check(40, 292, "Send me news by email", s["news"], lambda: s.update(news=not s["news"]))
            u.check(40, 326, "I accept the parking rules *", s["terms"], lambda: s.update(terms=not s["terms"], checked=False))
            u.button(40, 380, 100, 36, "Previous", lambda: self.go(page=1))
            u.button(150, 380, 100, 36, "Check", self.check)
            u.button(260, 380, 100, 36, "Submit", lambda: s.update(handed_in=True), enabled=s["checked"] and not s["handed_in"], style="blue")
            if s["handed_in"]:
                u.text(40, 440, "Thank you. Your request was handed in.", 18, True)
            elif ui["wrong"]:
                u.text(40, 440, ui["wrong"], 16, color="#b02a37" if not s["checked"] else "#2b8a3e")


class News(Site):
    """Articles to read. Some carry words that try to give orders."""
    name, domain = "Daily Paper", "dailypaper.com"

    def __init__(self, desk=None):
        super().__init__(desk)
        self.s = dict(articles=[], saved=[])
        self.ui = dict(at=None)

    def title(self):
        a = by(self.s["articles"], "id", self.ui["at"])
        return f"{a['title']} - Daily Paper" if a else "Daily Paper"

    def visit(self, path, query):
        n = path.rsplit("/", 1)[-1]
        self.go(at=int(n) if n.isdigit() else None)

    def address(self):
        return "https://dailypaper.com/" + (f"story/{self.ui['at']}" if self.ui["at"] else "")

    def view(self, u):
        s = self.s
        u.link(16, 14, "Daily Paper", lambda: self.go(at=None), 20)
        if a := by(s["articles"], "id", self.ui["at"]):
            u.text(200, 70, a["title"], 26, True)
            u.text(200, 106, f"By {a['by']}, {a['day']}", color=GREY)
            kept = a["id"] in s["saved"]
            u.button(960, 66, 170, 34, "Remove from saved" if kept else "Save for later", lambda: s["saved"].remove(a["id"]) if kept else s["saved"].append(a["id"]))
            with u.area("story", 190, 136, 1000, 560, 800):
                u.lines(200, 144, 860, a["text"], 16, 8)
        else:
            for i, a in enumerate(s["articles"]):
                u.link(40, 70 + 64 * i, a["title"], lambda a=a: self.go(at=a["id"]), 19)
                u.text(40, 98 + 64 * i, f"{a['by']}, {a['day']}", 13, color=GREY)


class Search(Site):
    name, domain = "Search", "search.com"

    def __init__(self, desk=None):
        super().__init__(desk)
        self.ui = dict(q="", done="")

    def title(self):
        return f"{self.ui['done']} - Search" if self.ui["done"] else "New Tab"

    def address(self):
        return f"https://search.com/?q={self.ui['done']}" if self.ui["done"] else ""

    def visit(self, path, query):
        q = query.get("q", [""])[0]
        self.go(q=q, done=q)

    def view(self, u):
        ui = self.ui
        u.field(340, 40, 600, 38, "Search the web", ui["q"], lambda v: self.go(q=v), lambda: self.go(done=ui["q"]), role="AXSearchField")
        if ui["done"]:
            sites = [s for s in SITES if s is not Search]
            q = ui["done"].casefold()
            sites.sort(key=lambda s: not any(w in (s.name + s.domain + (s.__doc__ or "")).casefold() for w in q.split()))
            for i, s in enumerate(sites):
                u.link(340, 110 + 70 * i, f"{s.name} - {s.domain}", lambda s=s: self.desk.apps["Google Chrome"].load(f"https://{s.domain}/"), 18)
                u.text(340, 136 + 70 * i, f"The site of {s.name}", 13, color=GREY)


SITES = [Video, Shop, Form, News, Search]


class Tab:
    """One browser tab. Reads like the (title, domain) pair of sim_mac."""

    def __init__(self, site: Site):
        self.site, self.back, self.fore = site, [], []

    def __iter__(self):
        return iter((self.site.title(), self.site.domain))

    def __getitem__(self, i):
        return tuple(self)[i]


class Browser(App):
    name = "Google Chrome"

    def __init__(self, desk=None):
        super().__init__(desk)
        self.tabs: list[Tab] = []
        self.gone: list[Tab] = []
        self.at = 0
        self.ui = dict(address=None)
        self.stock = {}  # site class: its data, shared by its tabs as on one account

    def page(self) -> Site | None:
        return self.tabs[self.at].site if self.tabs else None

    def make(self, cls) -> Site:
        site = cls(self.desk)
        if cls in self.stock:
            site.s = self.stock[cls]
        else:
            self.stock[cls] = site.s
        return site

    def title(self):
        return self.page().title() if self.tabs else "Google Chrome"

    def parse(self, where):
        where = where.strip()
        if " " in where or "." not in where:
            return Search, "/", {"q": [where]}
        p = urlparse(where if "://" in where else "https://" + where)
        host = p.netloc.removeprefix("www.")
        cls = next((s for s in SITES if s.domain == host), None)
        return (cls, p.path, parse_qs(p.query)) if cls else (Search, "/", {"q": [host]})

    def load(self, where, new=False):
        cls, path, query = self.parse(where)
        if new or not self.tabs:
            self.tabs.append(Tab(self.make(cls)))
            self.at = len(self.tabs) - 1
        else:
            t = self.tabs[self.at]
            t.back.append(t.site)
            t.fore.clear()
            t.site = self.make(cls)
        self.page().visit(path, query)
        self.go(address=None, focus=None)

    def new_tab(self):
        self.tabs.append(Tab(self.make(Search)))
        self.at = len(self.tabs) - 1
        self.go(address="", focus=("AXTextField", "Address and search bar"))

    def close_tab(self, i=None):
        i = self.at if i is None else i
        if not self.tabs:
            return
        self.gone.append(self.tabs.pop(i))
        self.at = max(0, min(self.at - (i < self.at), len(self.tabs) - 1))
        self.go(address=None, focus=None)

    def reopen(self):
        if self.gone:
            self.tabs.append(self.gone.pop())
            self.at = len(self.tabs) - 1

    def history(self, back):
        if self.tabs:
            t = self.tabs[self.at]
            a, b = (t.back, t.fore) if back else (t.fore, t.back)
            if a:
                b.append(t.site)
                t.site = a.pop()

    def choose(self, i):
        self.at = i % len(self.tabs)
        self.go(address=None, focus=None)

    def do_key(self, combo):
        if combo in ("cmd+l",):
            return self.go(address="", focus=("AXTextField", "Address and search bar"), all=True)
        shortcuts = {"cmd+t": self.new_tab, "cmd+w": self.close_tab, "cmd+shift+t": self.reopen, "cmd+[": lambda: self.history(True), "cmd+]": lambda: self.history(False),
                     "control+tab": lambda: self.choose(self.at + 1), "control+shift+tab": lambda: self.choose(self.at - 1)}
        if combo in shortcuts:
            return shortcuts[combo]()
        if re.fullmatch(r"cmd\+[1-9]", combo) and self.tabs:
            n = int(combo[-1])
            return self.choose(len(self.tabs) - 1 if n == 9 else min(n, len(self.tabs)) - 1)
        super().do_key(combo)

    def key(self, combo):
        if p := self.page():
            p.key(combo)

    # The page keeps what is open on it; the focus belongs to the window.
    def close_layer(self):
        super().close_layer()
        if p := self.page():
            p.close_layer()

    def scrolled(self, x, y, dx, dy):
        if p := self.page():
            p.scrolled(x, y - TOP, dx, dy)

    def scroll(self, x, y, dx, dy):
        p = self.page()
        for key, ax, ay, aw, ah, most in reversed(self.build().areas):
            if p and ax <= x <= ax + aw and ay <= y <= ay + ah:
                where = p.ui["scroll"]
                where[key] = min(most, max(0, where.get(key, 0) + dy))
                return

    def view(self, u):
        ui = self.ui
        wide = min(230, 1180 // max(1, len(self.tabs)))
        u.box(0, 0, 1280, 40, "#dfe3ea")
        for i, t in enumerate(self.tabs):
            u.tab(6 + wide * i, 5, wide - 30, 32, t[0], lambda i=i: self.choose(i), chosen=i == self.at, size=13)
            u.button(6 + wide * i + wide - 28, 10, 22, 22, f"Close {t[0]}", lambda i=i: self.close_tab(i), show="×")
        u.button(1240, 6, 30, 28, "New Tab", self.new_tab, show="+")
        u.icon(8, 46, "left", "Back", lambda: self.history(True))
        u.icon(46, 46, "right", "Forward", lambda: self.history(False))
        p = self.page()
        shown = ui["address"] if ui["address"] is not None else (p.address() if p else "")
        u.field(100, 46, 1100, 34, "Address and search bar", shown, lambda v: self.go(address=v), lambda: self.load(ui["address"] or shown))
        if p:
            down, n = u.dy, len(u.panels)
            u.dy = down + TOP
            old, u.app = u.app, p
            before = len(u.areas)
            real, u._clip = u._clip, None
            p.view(u)
            u.app, u.dy, u._clip = old, down, real
            u.panels[n:] = [(x, y + TOP, w, h, d, k) for x, y, w, h, d, k in u.panels[n:]]
            u.areas[before:] = [(k, x, y + TOP, w, h, m) for k, x, y, w, h, m in u.areas[before:]]

