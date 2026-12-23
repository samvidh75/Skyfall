"""The planner sees the last seconds of the screen during Live, and a request
that needs eyes asks for Live and then goes on (live/eyes.py Reel)."""

import asyncio
from io import BytesIO

import brain_host
import pytest
from PIL import Image
from test_fast15 import session
from test_live_eyes import Backend, Ready, frame, until

from skyfall.live.eyes import Reel, why_off


def no(f):
    return False


def test_the_reel_keeps_one_changed_frame_a_second_and_drops_old_ones():
    reel = Reel()
    for i in range(80):  # 20 s at 4 frames a second
        reel.add(frame(i / 4, ("red", "green", "blue")[i % 3]))
    now = frame(20, "white")
    clip = reel.clip(now, 3, no)
    assert len(clip) == 3 and [f.t for f in clip] == sorted(f.t for f in clip)
    assert all(now.t - Reel.KEEP_S <= f.t < now.t for f in clip) and clip[-1].t >= 18
    assert [f.t for f in reel.clip(now, 9, no, since=18)] == [f.t for f in reel._frames if f.t >= 18]
    still = frame(21)
    still.changed = False
    before = len(reel._frames)
    reel.add(still)
    assert len(reel._frames) == before


def test_a_clip_leaves_out_hidden_frames_and_repeats():
    reel = Reel()
    reel.add(frame(1, "red"))
    reel.add(frame(3, "blue"))
    assert [f.t for f in reel.clip(frame(4, "blue"), 3, no)] == [1]
    assert reel.clip(frame(4, "green"), 3, lambda f: True) == []


def test_clip_pictures_are_small():
    out = BytesIO()
    Image.new("RGB", (1280, 800), "red").save(out, "JPEG")
    big = frame(1)
    big.jpeg, big.width, big.height = out.getvalue(), 1280, 800
    now = frame(2, "blue")
    now.width, now.height = 1280, 800
    reel = Reel()
    reel.add(big)
    assert (reel.clip(now, 3, no)[0].width, reel.clip(now, 3, no)[0].height) == (768, 480)


@pytest.mark.parametrize("error, words", [
    ("ProviderError: 429 RESOURCE_EXHAUSTED", "quota"), ("HTTP 403 PERMISSION_DENIED", "refused"), ("404 model NOT_FOUND", "not available"),
    ("TimeoutError: ", "connection failed"),
])
def test_a_failed_feed_is_explained(error, words):
    assert words in why_off(error)


def test_the_user_hears_once_why_live_cannot_watch():
    async def run():
        s = session()
        s.local = False
        s.cfg.provider, s.cfg.api_key = "gemini:gemini-3.1-flash-lite", lambda vendor: "k"
        with pytest.MonkeyPatch.context() as m:
            m.setattr("skyfall.live.make_backend", lambda *a, **k: Backend(refuse="429 RESOURCE_EXHAUSTED"))
            await s.live_start("local:stream", vision=True)
            s.eyes.retry_s = (0.01,)
            await asyncio.sleep(0.8)
            shown = [c.kwargs["text"] for c in s.emit.await_args_list if c.args[0] == "answer.preview"]
            await s.close()
        return shown

    shown = asyncio.run(run())
    assert len(shown) == 1 and "can’t watch your screen" in shown[0] and "quota" in shown[0]


# ------------------------------------------------- "close my tab" and Live off
def mac_tabs(s, *results):
    """A Mac whose tab actions end with `results`, one after another."""
    calls, results = [], list(results)

    async def native(kind, **data):
        calls.append(data)
        job = asyncio.get_running_loop().create_future()
        job.set_result(results.pop(0) if results else True)
        return job

    s.native_action = native
    return calls


def events(s, kind):
    return [c.kwargs for c in s.emit.await_args_list if c.args[0] == kind]


def on_a_mac(go):
    async def run():
        s = session()
        s.local, s.confirmations = False, False
        s.capabilities.add("visible.close")
        s.cfg.provider, s.cfg.api_key = "gemini:gemini-3.1-flash-lite", lambda vendor: "k"
        try:
            with pytest.MonkeyPatch.context() as m:
                m.setattr("skyfall.live.make_backend", lambda *a, **k: Backend(["Cooking pasta"]))
                return await go(s)
        finally:
            await s.close()

    return asyncio.run(run())


def test_a_tab_it_can_identify_closes_without_live():
    async def go(s):
        calls = mac_tabs(s, True)
        await s.start("close my tab", user=True)
        await asyncio.gather(*s.read_jobs)
        assert calls == [{"action": "frontTab", "names": "foreground"}] and not events(s, "settings.request")

    on_a_mac(go)


@pytest.mark.parametrize("said, tries", [("close my tab", 1), ("close the cooking tab", 1), ("close the red one", 0)])
@pytest.mark.parametrize("answer", ["yes", "turn on live", None])
def test_live_is_asked_for_and_then_the_same_request_goes_on(said, tries, answer):
    async def go(s):
        calls = mac_tabs(s, *[False] * tries)
        await s.start(said, user=True)
        await asyncio.gather(*s.read_jobs)
        assert events(s, "settings.request") == [{"action": "offer_live"}] and len(calls) == tries
        if answer:
            await s.start(answer, user=True)
            assert events(s, "settings.request")[-1] == {"action": "live"}
        await s.live_start("local:stream", vision=True)  # the app turns it on, or the user does
        s.ring.push(frame(1))
        await until(lambda: len(calls) > tries, 5)
        assert calls[-1] == {"action": "namedTab", "names": "cooking pasta"}
        assert s.offer is None and s.after_live is None

    on_a_mac(go)


def test_no_leaves_the_tab_alone():
    async def go(s):
        calls = mac_tabs(s, False)
        await s.start("close my tab", user=True)
        await asyncio.gather(*s.read_jobs)
        await s.start("no", user=True)
        await s.live_start("local:stream", vision=True)
        await asyncio.sleep(0.1)
        assert len(calls) == 1 and s.after_live is None

    on_a_mac(go)


def test_with_live_on_a_tab_nobody_can_name_goes_to_the_planner_with_the_video():
    async def go(s):
        mac_tabs(s, False)
        await s.live_start("local:stream", vision=True)
        s.eyes = Ready(None)
        real, planned = s.start, []

        async def start(text, **kw):
            if kw.get("_routed"):
                planned.append(text)
                return True
            return await real(text, **kw)

        s.start = start
        await start("close my tab", user=True)
        await asyncio.gather(*s.read_jobs)
        assert planned == ["close this tab"] and not events(s, "settings.request")

    on_a_mac(go)


# ------------------------------------------------------------ in a whole task
@pytest.mark.parametrize("vision", [True, False])
def test_the_planner_gets_the_video_during_live(monkeypatch, vision):
    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setattr("skyfall.live.make_backend", lambda *a, **k: Backend())

    async def go():
        async with Simulation() as sim:
            sim.google.plan = lambda prompt, images: 'say "ok"\ndone "ok"' if images else "DESKTOP x"
            async with sim.client() as mac:
                s = mac.session
                s.wants_eyes = vision
                now = s.clock.now()
                for i, color in enumerate(("red", "green", "blue")):
                    if s.watching_live():
                        s.reel.add(size_like(s.ring.newest(), now - 4 + i, color))
                await sim.say(mac, "Remove the background of the product", timeout=15)
                return next((p, n) for p, n in sim.google.prompts if n)

    prompt, images = asyncio.run(go())
    assert (images > 1) is vision and ("live screen video before now" in prompt) is vision
    if vision:
        assert f"Image {images} is the screen now" in prompt


def size_like(newest, t, color):
    f = frame(t, color)
    f.width, f.height = newest.width, newest.height
    return f
