import asyncio
from skyfall import site_audit, skills_local
from skyfall.audio.refine import refine
from skyfall.elements import ElementTable
from skyfall.server.session import Session
from skyfall.config import Config


def test_multiple_bursts():
    async def run():
        s = Session(Config(stt="parakeet:v3"))
        s.owner, s.mode, s.platform = True, "background", "macos"
        s.modes.add(s.mode)
        answers = []
        async def collect(event, **fields):
            if event == "say":
                answers.append(fields["text"])
        s.emit = collect
        try:
            for n in range(10, 22):
                await s.start(f"calculate {n} plus 1", user=True)
            await asyncio.gather(*list(s.read_jobs))
            assert set(answers) == {str(n) for n in range(11, 23)}
            for n in range(8):
                await s.start(f"calculate {n} plus 1", user=True)
            await s.stop(notify=False)
            assert len(answers) == 12
        finally:
            await s.close()
    asyncio.run(run())


def test_verify_browser():
    p = skills_local.Playback("Open YouTube in Chrome and play Dune 3.")
    for n in range(1, 3):
        items = {1: dict(role="AXSlider", title="Seek", value=n),
                 2: dict(role="AXButton", title="Pause (k)"),
                 3: dict(role="AXWebArea", title="Dune 3 - YouTube"),
                 4: dict(role="AXWindow", title="Dune 3 - YouTube - Google Chrome")}
        p.observe(ElementTable(str(n), n, 1, 1, items, t=n))
    assert p.title == "Dune 3"
    items[4]["title"] = "Dune 2 - YouTube - Google Chrome"
    for n in (3, 4):
        items[1]["value"] = n
        p.observe(ElementTable(str(n), n, 1, 1, items, t=n))
    assert not p.title


def test_resume_scope():
    assert site_audit.request("please resume audit example.com")[1] is None
    assert site_audit.request("resume audit example.com 6 pages")[1] == 6
    assert site_audit.request("audit example.com")[1] == 100


def test_voice():
    assert refine("please calculate fifteen plus twenty seven and calculate two times three") == "calculate 15 plus 27 and calculate 2 times 3"
    assert refine("don't calculate two times three") == "don't calculate two times three"


def test_throttled_work_remains_pending():
    async def run():
        states = []
        async def get(url):
            if url.endswith(("robots.txt", "sitemap.xml")):
                return 404, {}, ""
            return 429, {}, ""
        r = await site_audit.crawl("example.com", 100, get, spacing=0, checkpoint=states.append)
        assert r["server_busy"]
        assert states[-1] == {"rows": [], "pending": ["https://example.com/"]}
    asyncio.run(run())
