import asyncio
from unittest.mock import AsyncMock
from test_fast15 import session
from skyfall import site_audit
from skyfall.audio import handsfree

async def speak(s, text):
    s.transcribe = AsyncMock(return_value=text)
    s.live.feed_audio(b"\x00\x10" * 480 * 15 + bytes(960 * 32))
    await s.live.worker

def test_consecutive_commands():
    async def run():
        s = session()
        await s.live_start("local:stream")
        s.start = AsyncMock()
        for words in ("and open Clock", "then open Dictionary", "Start a timer for five minutes",
                      "Actually describe my screen", "don't open Chrome", "ordinary conversation"):
            await speak(s, words)
        assert [a.args[0].lower() for a in s.start.await_args_list] == [
            "open clock", "open dictionary", "start a timer for five minutes", "describe my screen"]
        assert handsfree.replacement("actually don't open Chrome") is None
        await s.close()
    asyncio.run(run())

def test_media_context():
    async def run():
        s = session()
        s.local = False
        await s.live_start("local:stream")
        s.request = AsyncMock(return_value="playing")
        await speak(s, "next video")
        s.request.assert_not_awaited()
        s.emit.assert_any_await("say", text="Which video or topic should I use for the next one?")
        await speak(s, "play Dune 3 on YouTube")
        await s.job
        for text in ("play another one", "open another video", "next video"):
            s.live.recent = float("inf")
            await speak(s, text)
            await s.job
            assert s.request.await_args.kwargs["title"] == "Dune 3"
            assert s.request.await_args.kwargs["another"] == "yes"
        assert s.request.await_count == 4
        await s.live_stop()
        assert s.last_video is None
        await s.close()
    asyncio.run(run())

def test_speaker_cannot_issue_commands():
    async def run():
        s = session()
        await s.live_start("local:stream")
        s.start = AsyncMock()
        s.live.reply_active = True
        await speak(s, "open Calculator")
        s.start.assert_not_awaited()
        await speak(s, "stop")
        s.emit.assert_any_await("speech.interrupt")
        await s.close()
    asyncio.run(run())

def test_queue_time_excluded():
    async def get(url):
        if url.endswith((".xml", ".txt")):
            return 404, {}, ""
        return 200, {"content-type": "text/html"}, '<a href="/page">page</a>'
    pages = asyncio.run(site_audit.crawl("example.com", 2, get, spacing=.03))["pages"]
    assert all(p["ms"] < p["queue_ms"] for p in pages)
