"""Where an answer or an action comes from.

A request that no fixed skill recognizes is decided once, before anything
runs: from the model's own knowledge, the public web, the user's screen, a
website, or work in the user's apps. An unusable decision is never a dead end:
the screen planner takes the request instead.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from .open_links import instant_link, link_error
from .types import Message

KINDS = ("web", "screen", "site", "desktop")

# Services people name like apps. The client tries an installed app first.
SITES = {
    "airbnb": "https://www.airbnb.com/",
    "ajio": "https://www.ajio.com/",
    "amazon": "https://www.amazon.com/",
    "apple music": "https://music.apple.com/",
    "apple tv": "https://tv.apple.com/",
    "bbc": "https://www.bbc.com/",
    "blinkit": "https://blinkit.com/",
    "booking": "https://www.booking.com/",
    "bookmyshow": "https://in.bookmyshow.com/",
    "canva": "https://www.canva.com/",
    "chatgpt": "https://chatgpt.com/",
    "claude": "https://claude.ai/",
    "coursera": "https://www.coursera.org/",
    "cricbuzz": "https://www.cricbuzz.com/",
    "crunchyroll": "https://www.crunchyroll.com/",
    "digilocker": "https://www.digilocker.gov.in/",
    "discord": "https://discord.com/app",
    "disney plus": "https://www.disneyplus.com/",
    "dropbox": "https://www.dropbox.com/",
    "duolingo": "https://www.duolingo.com/",
    "ebay": "https://www.ebay.com/",
    "espn": "https://www.espn.com/",
    "espncricinfo": "https://www.espncricinfo.com/",
    "facebook": "https://www.facebook.com/",
    "figma": "https://www.figma.com/",
    "flipkart": "https://www.flipkart.com/",
    "gamma": "https://gamma.app/",
    "gemini": "https://gemini.google.com/",
    "github": "https://github.com/",
    "gmail": "https://mail.google.com/",
    "google": "https://www.google.com/",
    "google calendar": "https://calendar.google.com/",
    "google docs": "https://docs.google.com/",
    "google drive": "https://drive.google.com/",
    "google maps": "https://www.google.com/maps",
    "google meet": "https://meet.google.com/",
    "google news": "https://news.google.com/",
    "google photos": "https://photos.google.com/",
    "google sheets": "https://sheets.google.com/",
    "google slides": "https://slides.google.com/",
    "google translate": "https://translate.google.com/",
    "groww": "https://groww.in/",
    "hotstar": "https://www.hotstar.com/",
    "hulu": "https://www.hulu.com/",
    "imdb": "https://www.imdb.com/",
    "instagram": "https://www.instagram.com/",
    "irctc": "https://www.irctc.co.in/",
    "jiosaavn": "https://www.jiosaavn.com/",
    "khan academy": "https://www.khanacademy.org/",
    "linkedin": "https://www.linkedin.com/",
    "makemytrip": "https://www.makemytrip.com/",
    "max": "https://www.max.com/",
    "medium": "https://medium.com/",
    "meesho": "https://www.meesho.com/",
    "messenger": "https://www.messenger.com/",
    "moneycontrol": "https://www.moneycontrol.com/",
    "myntra": "https://www.myntra.com/",
    "naukri": "https://www.naukri.com/",
    "netflix": "https://www.netflix.com/",
    "notion": "https://www.notion.so/",
    "outlook": "https://outlook.office.com/mail/",
    "paypal": "https://www.paypal.com/",
    "paytm": "https://paytm.com/",
    "perplexity": "https://www.perplexity.ai/",
    "pinterest": "https://www.pinterest.com/",
    "prime video": "https://www.primevideo.com/",
    "quora": "https://www.quora.com/",
    "reddit": "https://www.reddit.com/",
    "slack": "https://app.slack.com/client",
    "snapchat": "https://web.snapchat.com/",
    "sony liv": "https://www.sonyliv.com/",
    "soundcloud": "https://soundcloud.com/",
    "spotify": "https://open.spotify.com/",
    "stack overflow": "https://stackoverflow.com/",
    "swiggy": "https://www.swiggy.com/",
    "telegram": "https://web.telegram.org/",
    "tiktok": "https://www.tiktok.com/",
    "trello": "https://trello.com/",
    "twitch": "https://www.twitch.tv/",
    "twitter": "https://x.com/",
    "udemy": "https://www.udemy.com/",
    "whatsapp": "https://web.whatsapp.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "x": "https://x.com/",
    "youtube": "https://www.youtube.com/",
    "youtube music": "https://music.youtube.com/",
    "zee5": "https://www.zee5.com/",
    "zerodha": "https://zerodha.com/",
    "zomato": "https://www.zomato.com/",
    "zoom": "https://app.zoom.us/wc",
}
_SQUASHED = {re.sub(r"[^a-z0-9]", "", k): v for k, v in SITES.items()}
# A name for something on this computer: never looked up on the web.
_LOCAL = re.compile(
    r"\b(?:my|folder|file|document|documents|downloads|desktop|project|settings|preferences|trash)\b|[/\\~@]|\.\w{1,5}$", re.I
)


@dataclass(frozen=True)
class Route:
    kind: str  # do | web | screen | site | desktop
    value: str = ""  # the command, the search query, the address, or the approach


RULES = (
    "You decide how a computer assistant handles one request. First work out the real goal, then where the "
    "answer or action must come from. Reply with exactly one line that starts with one of these words.\n"
    "ANSWER <the answer>: stable knowledge, explanation, writing, translation or brainstorming you can finish "
    "yourself. Give the actual answer in under 450 characters.\n"
    "DO <command>: the request is only one everyday command, however it is worded, in any language or misheard. "
    "Copy the command exactly from: close this tab | new tab | reopen the closed tab | next tab | previous tab | "
    "switch to the <title> tab | close the <title> tab | open <app or website> | quit <app> | hide <app> | quit this app | "
    "close this window | minimize this window | hide this app | full screen | exit full screen | scroll down | scroll up | "
    "scroll to the top | scroll to the bottom | go back | go forward | reload | volume up | volume down | mute | unmute | "
    "pause | resume | next song | previous song | brightness up | brightness down | take a screenshot | lock the screen | "
    "show the desktop | play <title> on youtube | search google for <words>. "
    "Names must be the user's own words. Talk that is not a request to the computer is never DO.\n"
    "WEB <search query>: a public fact that changes or that you are not sure of, such as news, prices, scores, "
    "weather, releases, opening hours. Write a short self-contained query from the user's words only.\n"
    "SCREEN: a question about what is visible on the user's screen, including a page, picture or video.\n"
    "SITE <https address>: the user only wants a website or online service opened. Streaming, shopping and social "
    "services are usually websites, not installed apps. Give the official address.\n"
    "DESKTOP <approach>: something must be done or looked up in the user's own apps, files, accounts or browser. "
    "Give the approach in under 200 characters: which app or website, and what result proves it worked.\n"
    "ASK <question>: only when a missing choice changes the result and no sensible default exists.\n"
    "Prefer acting on the likely meaning over asking. The request may be a speech transcript with sound-alike "
    "words. Never claim you did something, never invent current facts and do not describe your configuration. "
    "Use the user's language."
)


def named_site(name: str) -> str | None:
    """The website of a service in the table, or None."""
    name = re.sub(r"^(?:the )|(?: (?:app|website|site|web ?page|page))$", "", name.strip().casefold())
    return _SQUASHED.get(re.sub(r"[^a-z0-9]", "", name.replace("+", " plus")))


def web_name(name: str) -> bool:
    """True when `name` may be a public service, not something of the user's."""
    return bool(
        1 < len(name.strip()) <= 40 and name.isprintable() and re.search(r"[^\W\d_]", name) and not _LOCAL.search(name.strip())
    )


def safe_site(address: str, request: str) -> str | None:
    """`address` when it is a plain https page whose host the user named.

    A model proposes the address, so the host must resemble words in the
    request: a made-up or look-alike domain for something else never opens.
    """
    address = address.strip().strip("<>\"'`").rstrip(".,")
    if "://" not in address:
        address = instant_link(address) or ""
    if not address.startswith("https://") or link_error(address):
        return None
    url = urlsplit(address)
    host = (url.hostname or "").lower()
    if url.port or url.query or url.fragment or "." not in host or host.startswith("xn--") or ".xn--" in host:
        return None
    labels = [p for p in host.removeprefix("www.").split(".")[:-1] if len(p) > 1 or host.count(".") == 1]
    words = re.findall(r"[a-z0-9]+", request.casefold())
    names = {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(len(words), i + 4) + 1)}
    for label in (p.replace("-", "") for p in labels):
        for name in names:
            if label == name or (min(len(label), len(name)) >= 4 and SequenceMatcher(None, label, name).ratio() >= 0.8):
                return f"https://{host}{url.path or '/'}"
    return None


async def _ask(provider, system: str, text: str, max_tokens: int, timeout: float) -> str:
    from .workflows import text_stream

    async with asyncio.timeout(timeout):
        messages = [Message("system", system), Message("user", text)]
        return "".join([x async for x in text_stream(provider, messages, max_tokens=max_tokens, buffered=True) if x]).strip()


async def locate(provider, name: str) -> str | None:
    """The official website of a service that is not an installed app."""
    raw = await _ask(
        provider,
        "The user asked to open the name below. No app on their computer has it. If it is a well known website or "
        "online service, allowing for a misheard or misspelled name, reply with only its official https address. "
        "Otherwise reply NONE.",
        name,
        60,
        8,
    )
    return safe_site(raw.split()[0], name) if raw else None


def everyday(command: str, request: str):
    """The command a model named (spoken.Said), if it is one Bossmouse knows and
    every name in it came from the user."""
    from . import concepts
    from .spoken import understand

    said = understand(command.strip("*`\" ."))
    if said is None or said.control == "force_quit":
        return None
    given = re.sub(r"[^\w ]", " ", request.casefold())
    squashed = given.replace(" ", "")
    for word in re.findall(r"\w+", said.text.casefold()):
        # A level or a number of seconds is a judgement ("too loud", "thirty"), and easily changed back.
        if word.isdigit() and said.control in ("volume_set", "seek"):
            continue
        if concepts.known(word) is None and word not in {"youtube", "google"} and word not in squashed:
            return None
    return said


def parse(raw: str, request: str) -> Route | None:
    """The DO, WEB, SCREEN, SITE or DESKTOP decision in a reply, else None."""
    if m := re.match(r"^\W*DO\b[\s:*]*(.+)$", raw.strip()):
        return Route("do", m[1].strip("*`\" .")) if everyday(m[1], request) else Route("desktop")
    m = re.match(r"^\W*(WEB|SCREEN|SITE|DESKTOP)\b[\s:*]*(.*)$", raw.strip(), re.S)
    if not m:
        return None
    kind, value = m[1].lower(), " ".join(m[2].split()).strip("*`\" ")
    if kind == "site":
        url = named_site(value) or safe_site(value, request)
        return Route("site", url) if url else Route("desktop")
    if kind == "web":
        return Route("web", value[:180])
    return Route(kind, "" if kind == "screen" else value[:240])
