from unittest.mock import AsyncMock
import asyncio
from unittest.mock import patch
from skyfall import skills_local as sk, connection_check, site_audit
from skyfall.config import Config
from skyfall.elements import ElementTable
from test_fast15 import session


def test_simultaneous_reads():
    async def run():
        s = session()
        desktop = asyncio.create_task(asyncio.sleep(10))
        s.job = desktop
        with patch.object(site_audit, "run", side_effect=lambda *args: None) as audit:

            async def pending(*args):
                await asyncio.sleep(10)

            audit.side_effect = pending
            await s.start("audit example.com 50 pages", user=True)
            await s.start("calculate 4 times 6 and calculate 3 plus 8", user=True)
            await asyncio.gather(*s.read_jobs)
            s.emit.assert_any_await("say", text="4 times 6 is 24, and 3 plus 8 is 11.")
            assert s.job is desktop and not desktop.done() and not s.audit_job.done()
            await s.stop()
            assert desktop.cancelled() and s.audit_job.cancelled()
        await s.close()

    asyncio.run(run())


def test_match():
    p = sk.Playback("Play Dune 3 on YouTube")

    def frame(seq, title, ad=False):
        items = {
            1: dict(role="AXSlider", title="Seek", value=seq),
            2: dict(role="AXButton", title="Pause (k)"),
            3: dict(role="AXWebArea", title=title + " - YouTube"),
        }
        if ad:
            items[4] = dict(role="AXButton", title="Skip ad")
        p.observe(ElementTable(str(seq), seq, 1, 1, items, t=seq))

    frame(1, "Dune 2")
    frame(2, "Dune 2")
    assert p.confirmed and not p.title
    frame(3, "Dune 3")
    assert not p.confirmed
    frame(4, "Dune 3")
    assert sk.playback_report("Now playing", p.confirmed, p.title) == "Playing Dune 3 on YouTube."
    frame(5, "Dune 3", True)
    assert not p.title and not p.confirmed


def test_check(monkeypatch):
    cfg = Config(provider="gemini:gemini-3.1-flash-lite")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert "Save your Gemini API key" in asyncio.run(connection_check.gemini(cfg))
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")

    async def stream(self, messages, **kwargs):
        assert len(messages) == 1 and messages[0].content == "Reply with exactly OK"
        yield "OK"

    monkeypatch.setattr(connection_check.GeminiProvider, "stream", stream)
    assert "verified" in asyncio.run(connection_check.gemini(cfg))

    async def denied(self, *args, **kwargs):
        raise RuntimeError("403 test-secret")
        yield ""

    monkeypatch.setattr(connection_check.GeminiProvider, "stream", denied)
    assert asyncio.run(connection_check.gemini(cfg)) == "Gemini check failed · access denied."


def test_desktop_player_query():
    async def go():
        s = session()
        s.local = False
        s.playback = sk.Playback("Play Dune 3 on YouTube in Chrome")

        def frame(n):
            return {
                "app": "Google Chrome",
                "elements": [
                    dict(role="AXWebArea", title="Dune 3 - YouTube"),
                    dict(role="AXSlider", title="Seek", value=str(n)),
                    dict(role="AXButton", title="Pause (k)"),
                ],
            }

        s.request = AsyncMock(side_effect=[frame(2), frame(3)])
        await s.verify_player()
        assert s.playback.title == "Dune 3"
        assert s.request.await_count == 2 and s.request.await_args.kwargs["app"] == "Google Chrome"
        s.target_app = "Other"
        await s.verify_player()
        assert s.request.await_count == 2
        await s.close()

    asyncio.run(go())


def test_route_video():
    for t in [
        "Play Dune 3 on YouTube in Chrome",
        "Open YouTube and then play Dune 3",
        "Play Dune 3 on YouTube in the existing tab and verify playback",
    ]:
        assert sk.youtube_title(t) == "Dune 3"
    for t in [
        "don't play Dune on youtube",
        "Play it on YouTube",
        "Play another one on youtube",
        "Play Dune on YouTube in Safari",
        "Play Dune and then send it on YouTube",
    ]:
        assert not sk.youtube_title(t)

    async def go():
        s = session()
        s.local = False
        s.request = AsyncMock(return_value="opened")
        await s.start("Play Dune 3 on YouTube in Chrome", user=True)
        await s.job
        assert s.request.await_args.args[1] == "video.request"
        assert s.request.await_args.kwargs["title"] == "Dune 3"
        s.emit.assert_any_await("say", text="Opened the matching video in Chrome. Playback is unconfirmed.")
        await s.close()

    asyncio.run(go())
