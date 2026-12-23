"""URL rules for open. No DNS, network calls or application lookup."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from .tlds import TLDS

SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
# Never infer a web address from an absolute path or an application suffix.
_DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", re.I | re.ASCII)
REFUSED = "open_scheme_refused: use an HTTP or HTTPS link or a mailto draft"
INVALID = "open_invalid_url: check the address and encode spaces as %20"


def instant_link(name: str) -> str | None:
    """Recognize explicit schemes even when invalid, so the planner never retries them.

    A bare name becomes an https link only when it parses as a host whose
    top-level domain is real (IANA root zone): "budget.csv" or "Notes" stay
    names for the client to resolve as an app or folder.
    """
    host = re.split(r"[/#?]", name, maxsplit=1)[0]
    domain, _, port = host.partition(":")
    # Preserve bundle identifiers and common local names such as Notes.app.
    local = domain.lower().startswith(("com.", "org.", "net.", "io.")) and domain.count(".") >= 2
    local |= domain.lower().endswith((".app", ".exe", ".txt", ".md", ".pdf", ".docx", ".xlsx"))
    real = domain.rpartition(".")[2].lower() in TLDS
    if not local and real and _DOMAIN.fullmatch(domain) and (not port or port.isdecimal()):
        return "https://" + name
    if SCHEME.match(name):
        return name
    return None


# Sites a planner may search without asking: what follows the ? reaches only
# them, not whoever wrote the page the planner is reading.
_SEARCHED = re.compile(
    r"(?:^|\.)(?:google\.(?:com|co\.[a-z]{2}|[a-z]{2})|bing\.com|duckduckgo\.com|youtube\.com|wikipedia\.org|amazon\.(?:com|in|co\.uk|de)|"
    r"flipkart\.com|netflix\.com|spotify\.com|apple\.com|adobe\.com|microsoft\.com)$")
_PLAIN_PATH = 60


def carries_data(text: str, task: str) -> bool:
    """A web address with room for data (a query, a fragment, a long path or
    host) on a site the user's request does not name. A page that takes over
    the planner could use one to send away what is on the screen: opening it
    is enough, no button is pressed."""
    link = instant_link(text.strip()) or ""
    if link_error(link) or not link.lower().startswith(("http://", "https://")):
        return False
    url = urlsplit(link)
    host = (url.hostname or "").lower().removeprefix("www.")
    words = re.sub(r"[^\w]+", "", task.casefold())
    labels = host.split(".")
    site = labels[-3] if len(labels) > 2 and labels[-2] in {"co", "com", "org", "gov", "ac", "net"} else labels[-2] if len(labels) > 1 else host
    if len(site) >= 3 and re.sub(r"[^\w]+", "", site) in words and len(labels) <= 4 and max(map(len, labels)) <= 30:
        return False
    if _SEARCHED.search(host) and not url.path.startswith(("/url", "/ck")) and host.count(".") <= 3:
        return False
    return bool(url.query or url.fragment or len(url.path) > _PLAIN_PATH or len(labels) > 4 or max(map(len, labels)) > 30)


def link_error(name: str) -> str | None:
    """Plain app and folder names are resolved by the client as before."""
    name = name.strip()
    if not SCHEME.match(name):
        return None
    if name.partition(":")[0].lower() not in {"http", "https", "mailto"}:
        return REFUSED
    if re.search(r'[\s\\"<>]|%(?![0-9a-fA-F]{2})', name) or not unquote(name).isprintable():
        return INVALID
    try:
        url = urlsplit(name)
        if url.scheme == "mailto":
            # Only ordinary draft fields. Never allow arbitrary mail-client options.
            if name[7:].startswith("//") or "#" in name or not re.fullmatch(r"[^@/:,;?&%]+@[\w.-]+", url.path):
                return INVALID
            if url.query and any(
                field.partition("=")[0].lower() not in {"subject", "body"} or "=" not in field
                for field in url.query.split("&")
            ):
                return INVALID
        elif not url.hostname or "@" in url.netloc or "%" in url.netloc or url.port == 0 or url.netloc.endswith(":"):
            return INVALID
    except ValueError:
        return INVALID
    return None
