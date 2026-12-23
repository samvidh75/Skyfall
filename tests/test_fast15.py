import asyncio, time
from unittest.mock import AsyncMock, patch
from skyfall import site_audit as audit
from skyfall.config import Config
from skyfall.server.session import Session


def session():
    s = Session(Config(stt="parakeet:v3"))
    s.mode = "background"
    s.modes.add(s.mode)
    s.platform = "macos"
    s.owner = True
    s.emit = AsyncMock()
    return s


def test_exact_domain():
    assert audit.request(
        "Analyze the somaxindia.com website and check all the individual 3000 URLs and give it a rating for an NSE listed company"
    ) == ("somaxindia.com", 3000, False)
    assert audit.request("audit example.com 3,000 pages with Google PageSpeed") == ("example.com", 3000, True)
    for t in (
        "don't audit example.com",
        "audit localhost",
        "audit example.com except 3 pages",
        "audit example.com@private.net",
    ):
        assert not audit.request(t)
    for t in (
        "//external.com",
        "https://example.com@evil.com",
        "http://example.com",
        "/logout",
        "/x?token=x",
        "https://127.0.0.1",
    ):
        assert not audit.safe("example.com", "https://example.com/", t)


def test_crawl():
    async def go():
        active = peak = 0

        async def get(url):
            nonlocal active, peak
            if url.endswith("robots.txt"):
                return 200, {}, "User-agent: *\nDisallow: /secret"
            if url.endswith("sitemap.xml"):
                return (
                    200,
                    {},
                    "<urlset>"
                    + "".join(f"<url><loc>https://example.com/{i}</loc></url>" for i in range(1, 3000))
                    + "</urlset>",
                )
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return (
                (404 if url.endswith("/55") else 200),
                {"content-type": "text/html"},
                '<title>Demo</title><h1>Test</h1><meta name="description" content="Hello"><a href="/secret">secret</a>',
            )

        t = time.monotonic()
        r = await audit.crawl("example.com", 3000, get, spacing=0)
        print("3000 synthetic pages", round(time.monotonic() - t, 3), peak)
        assert r["checked"] == len(set(x["url"] for x in r["pages"])) == 3000
        assert peak == 4 and r["robots_skipped"] == r["broken"] == 1 and r["html"] == 2999

    asyncio.run(go())


def test_throttle():
    async def go():
        async def get(u):
            return (404 if u.endswith("txt") else 429), {}, ""

        r = await audit.crawl("example.com", 30, get, spacing=0)
        assert r["server_busy"] and r["score"] is None

    asyncio.run(go())


def test_session():
    async def go():
        s = session()
        with patch.object(audit, "run", AsyncMock(return_value="sample report")) as run:
            await s.start("audit example.com 3000 URLs", user=True)
            await s.audit_job
            run.assert_awaited_once_with("example.com", 3000, False)
            s.emit.assert_any_await("say", text="sample report")
        await s.close()

    asyncio.run(go())


def test_live():
    async def go():
        s = session()
        s.owner = False
        await s.live_start("local:stream")
        assert not s.live
        s.owner = True
        await s.live_start("local:stream")
        s.transcribe = AsyncMock(side_effect=["open youtube and then", "Open YouTube and then play Dune 3"])
        s.start = AsyncMock()
        a = s.live
        a.feed_audio(bytes(48000))
        assert not a.worker
        a.feed_audio(b"\x00\x0a" * 480 * 55)
        await a.worker
        s.start.assert_awaited_once_with("Open YouTube", user=True)
        a.feed_audio(bytes(80 * 960))
        await a.worker
        assert s.start.await_count == 2 and s.start.await_args.args[0].startswith("Play Dune 3")
        await s.live_stop()
        assert not s.live and not a.parts and not a.queue
        await s.close()

    asyncio.run(go())


def test_no_speculative_arbitrary_actions():
    async def go():
        s = session()
        await s.live_start("local:stream")
        s.transcribe = AsyncMock(return_value="Don't open YouTube and play anything")
        s.start = AsyncMock()
        s.live.feed_audio(b"\x00\x0a" * 480 * 55)
        await s.live.worker
        s.live.feed_audio(bytes(80 * 960))
        await s.live.worker
        s.start.assert_not_awaited()
        await s.close()

    asyncio.run(go())
