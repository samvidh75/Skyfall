"""Bounded public website checks. Never use browser cookies or execute page content."""

import asyncio
import ipaddress
import json
import re
import socket
import time
import uuid
from collections import deque
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET
import httpx

AGENT = "SkyfallAudit"


def request(text):
    m = re.fullmatch(
        r"(?:please )?(?:resume audit|audit|analyse|analyze|check) (?:the )?(?:https://)?((?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,})/?(?: website| site)?(?: (.*))?",
        text.lower().strip().rstrip(".!?"),
    )
    if not m:
        return
    tail = m[2] or ""
    if tail and not re.search(r"\b(urls?|pages?|links?|pagespeed|rating|seo|audit)\b", tail):
        return
    if re.search(r"\b(?:except|never|without|not|don't|only if|skip|avoid|unless)\b|[./:@]", tail):
        return
    n = re.search(r"([0-9,]+)\s*(?:urls?|pages?)\b", tail)
    limit = int(n[1].replace(",", "") or "0") if n and len(n[1]) < 10 else 100
    return (
        m[1],
        None if not n and re.match(r"^(?:please )?resume audit ", text.strip(), re.I) else max(1, min(3000, limit)),
        bool(re.search(r"\b(?:with|using|include|use) (?:google )?pagespeed\b", tail)),
    )


def safe(root, base, link):
    try:
        u = urlsplit(urljoin(base, link))
        if u.scheme != "https" or u.netloc.lower() != root or u.query or len(u.path) > 1024 or "\\" in u.path:
            return
        if re.search(
            r"logout|log-out|delete|unsubscribe|checkout|cart|wp-admin|reset|token|/account|/private", u.path, re.I
        ):
            return
        if re.search(r"\.(png|jpe?g|gif|webp|mp4|svg|pdf|zip|ico|css|js|woff2?)$", u.path, re.I):
            return
        return "https://" + root + (u.path or "/")
    except ValueError:
        return


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.heading = False
        self.title = False
        self.description = False
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "h1":
            self.heading = True
        if tag == "meta" and (d.get("name") or "").lower() == "description" and (d.get("content") or "").strip():
            self.description = True
        if tag == "a" and d.get("href") and len(self.links) < 2000:
            self.links.append(d["href"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title and data.strip():
            self.title = True


async def pin(host):
    addresses = await asyncio.get_running_loop().getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    ip = ipaddress.ip_address(addresses[0][4][0])
    if not ip.is_global or ip.is_multicast:
        raise ValueError("Public IPv4 required")
    return str(ip)


async def fetcher(client, host, ip, url):
    async with client.stream(
        "GET",
        "https://" + ip + urlsplit(url).path,
        headers={"Host": host, "User-Agent": AGENT, "Accept-Encoding": "identity", "Cookie": ""},
        extensions={"sni_hostname": host},
        follow_redirects=False,
    ) as r:
        data = bytearray()
        if r.status_code == 200:
            async for block in r.aiter_raw(65536):
                data.extend(block)
                if len(data) > 2000000:
                    raise ValueError("oversize")
            if r.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("encoded")
        return r.status_code, r.headers, data.decode("utf8", "replace")


def parse(body, xml):
    if xml:
        if "<!DOCTYPE" in body or "<!ENTITY" in body:
            raise ValueError("unsupported XML")
        doc = ET.fromstring(body)
        return doc.tag.endswith("sitemapindex"), [
            n.text for n in doc.iter() if n.tag.split("}")[-1] == "loc" and n.text
        ][:50000]
    page = Page()
    page.feed(body)
    return page


async def crawl(host, limit, get, *, spacing=0.125, restore=None, checkpoint=None):
    root = "https://" + host + "/"
    code, _, body = await get(root + "robots.txt")
    if code not in (200, 404, 410):
        raise ValueError("Cannot verify robots.txt")
    rules = RobotFileParser()
    rules.parse((body if code == 200 else "").splitlines())
    delay = max(spacing, rules.crawl_delay(AGENT) or 0)
    rate = rules.request_rate(AGENT)
    if rate:
        delay = max(delay, rate.seconds / max(1, rate.requests))
    maps = deque(rules.site_maps() or [root + "sitemap.xml"])
    seen = set()
    pending = deque()
    rows = []
    errors = []
    checked_maps = set()
    blocked = 0

    def add(base, link):
        nonlocal blocked
        url = safe(host, base, link)
        if url and url not in seen and len(seen) < 10000:
            seen.add(url)
            if rules.can_fetch(AGENT, url):
                pending.append((url, base))
            else:
                blocked += 1

    if restore is not None:
        # Redo DNS, robots and sitemap discovery. Persist only page metadata
        # and same-host public links, never responses or client credentials.
        for row in restore["rows"][:limit]:
            url = row["url"]
            if safe(host, root, url) == url and rules.can_fetch(AGENT, url) and url not in seen:
                rows.append(row)
                seen.add(url)
        for link in restore["pending"][:10000]:
            add(root, link)
    add(root, "/")
    lock = asyncio.Lock()
    last = time.monotonic()
    halted = False

    async def read(url, row=None):
        nonlocal last, halted
        async with lock:
            if delay:
                await asyncio.sleep(max(0, delay + last - time.monotonic()))
            if halted:
                return None, {}, ""
            last = time.monotonic()
        started = time.monotonic()
        if row is not None:
            row["queue_ms"] = round((started - row.pop("_queued")) * 1000)
        status, h, b = await get(url)
        if row is not None:
            row["ms"] = round((time.monotonic() - started) * 1000)
        if status in (429, 503):
            halted = True
        return status, h, b

    async def page(url, parent):
        row = dict(url=url, source=parent)
        row["_queued"] = time.monotonic()
        try:
            status, h, b = await read(url, row)
            if status is None:
                return
            row["status"] = status
            if 300 <= status < 400 and h.get("location"):
                add(url, h["location"])
            elif status == 200 and "html" in h.get("content-type", "").lower():
                p = await asyncio.to_thread(parse, b, False)
                row.update(title=p.title, h1=p.heading, description=p.description)
                for link in p.links:
                    add(url, link)
        except (httpx.HTTPError, ValueError, TimeoutError, AssertionError) as exc:
            row["error"] = type(exc).__name__
        rows.append(row)

    last_saved = 0
    while len(rows) < limit and not halted:
        if maps and len(checked_maps) < 20 and len(pending) < limit - len(rows):
            url = safe(host, root, maps.popleft())
            if not url or url in checked_maps or not rules.can_fetch(AGENT, url):
                continue
            checked_maps.add(url)
            try:
                code, _, b = await read(url)
                if code == 200:
                    index, links = await asyncio.to_thread(parse, b, True)
                    if index:
                        maps.extend(links[:100])
                    else:
                        for link in links:
                            add(url, link)
                else:
                    errors.append(code)
                    if halted and checkpoint:
                        await asyncio.to_thread(checkpoint, {"rows": rows, "pending": [u for u, _ in pending]})
            except (httpx.HTTPError, ValueError, TimeoutError, ET.ParseError):
                errors.append("unavailable")
            continue
        if not pending:
            break
        batch = [pending.popleft() for _ in range(min(4, len(pending), limit - len(rows)))]
        await asyncio.gather(*(page(*pair) for pair in batch))
        if halted:
            # Do not count throttled or unsent pages as completed on resume.
            completed = [r for r in rows if r.get("status") not in (429, 503)]
            done = {r["url"] for r in completed}
            retry = [url for url, _ in batch if url not in done]
            if checkpoint:
                await asyncio.to_thread(checkpoint, {"rows": completed, "pending": retry + [u for u, _ in pending]})
        if checkpoint and not halted and (len(rows) <= 4 or len(rows) // 40 > last_saved // 40):
            last_saved = len(rows)
            await asyncio.to_thread(checkpoint, {"rows":rows,"pending":[url for url,_ in pending]})
    valid = [r for r in rows if "title" in r]
    score = (
        round(sum(70 + 10 * sum(r[k] for k in ("title", "h1", "description")) for r in valid) / len(rows), 1)
        if valid
        else None
    )
    return dict(
        host=host,
        limit=limit,
        checked=len(rows),
        robots_skipped=blocked,
        sitemap_errors=errors,
        server_busy=halted,
        broken=sum(r.get("status", 0) >= 400 for r in rows),
        html=len(valid),
        score=score,
        rubric="Technical sample only. HTML 200 earns 70, title text, H1 presence and description earn 10 each. Other rows earn zero. Not an NSE assessment.",
        scope="Same-host HTTPS pages only, no queries or external links. Redirect targets checked separately within budget.",
        pages=rows,
    )


async def run(host, limit, psi, *, resume=False):
    folder = Path.home() / "Library/Application Support/Skyfall/Reports"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if len(host) > 230 or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise ValueError("Invalid host")
    import hashlib
    identifier = hashlib.sha256(host.encode()).hexdigest()[:24]
    partial = folder / (identifier + ".progress")
    state = None
    if resume:
        if not partial.is_file():
            return "No unfinished audit for this website."
        state = json.loads(partial.read_text())
        if state.get("host") != host or time.time() - state["created"] > 86400:
            return "Start a fresh audit. The checkpoint is too old."
        saved_limit = min(3000, state["limit"])
        if limit is not None and limit < saved_limit:
            return f"Saved audit covers up to {saved_limit} pages. Say “resume audit {host}” to keep its progress."
        limit = saved_limit
        # PageSpeed shares the homepage with Google. Only repeat on explicit request.
    created = time.time() if state is None else state["created"]
    def checkpoint(data):
        temp = partial.with_suffix("." + uuid.uuid4().hex)
        try:
            with temp.open("x") as stream:
                temp.chmod(0o600)
                json.dump(dict(data, host=host, limit=limit, created=created, psi=psi), stream)
            temp.replace(partial)
        finally:
            temp.unlink(missing_ok=True)

    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:
        ip = await pin(host)

        async def get(url):
            async with asyncio.timeout(15):
                return await fetcher(client, host, ip, url)

        result = await crawl(host, limit, get, restore=state, checkpoint=checkpoint)
        result["resumed"] = resume
        result["started"] = created
        if (
            psi
            and result["html"]
            and not result["server_busy"]
            and any(r["url"] == "https://" + host + "/" and "title" in r for r in result["pages"])
        ):
            try:
                async with asyncio.timeout(35):
                    r = await client.get(
                        "https://www.googleapis.com/pagespeedonline/v5/runPagespeed",
                        params={"url": "https://" + host + "/", "strategy": "mobile"},
                        timeout=32,
                    )
                    result["mobile_home"] = round(
                        100 * r.raise_for_status().json()["lighthouseResult"]["categories"]["performance"]["score"]
                    )
            except (httpx.HTTPError, KeyError, ValueError, TimeoutError, TypeError):
                result["mobile_home"] = "unavailable"
    folder = Path.home() / "Library/Application Support/Skyfall/Reports"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / (host + "-" + uuid.uuid4().hex[:8] + ".json")
    def publish():
        tmp = path.with_suffix(".tmp")
        try:
            with tmp.open("x") as stream:
                tmp.chmod(0o600)
                json.dump(result, stream, indent=2)
            saved = json.loads(tmp.read_text())
            if saved != result or saved["checked"] != len(saved["pages"]):
                raise ValueError("Incomplete report")
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    await asyncio.to_thread(publish)
    rating = str(result["score"]) + "/100" if result["score"] is not None else "unrated"
    extra = f" Mobile homepage PageSpeed {result.get('mobile_home', 'unavailable')}." if psi else ""
    if not result["server_busy"]:
        partial.unlink(missing_ok=True)
    if result["server_busy"]:
        extra += f" Server busy. Resume later with “resume audit {host}”."
    return f"{host} · {result['checked']}/{limit} URLs checked · {result['broken']} HTTP errors · technical sample {rating}.{extra} Report in {path}"
