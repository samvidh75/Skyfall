"""Words said during a task, work behind the user, and results that are only
called done when something shows them. A simulated Mac: nothing here proves
that Chrome or a microphone did it."""

import asyncio
import types

import brain_host
import pytest

from skyfall import claims, mind, workflows
from skyfall.audio.handsfree import HandsFree
from skyfall.mind import app_of, parse


@pytest.mark.parametrize("text,op", [
    ("close all the tabs", "allTabs"), ("Close all tabs in Chrome please", "allTabs"), ("close every tab", "allTabs"),
    ("close all of the open tabs", "allTabs"), ("close the other tabs", "otherTabs"), ("close all tabs except this one", "otherTabs"),
    ("close all the GitHub tabs", "namedTabs"), ("close the YouTube tab", "namedTab"),
])
def test_which_tabs(text, op):
    assert workflows.tab_operation(text)[0] == op


@pytest.mark.parametrize("text", ["don't close all the tabs", "close all the windows", "close all tabs and open Notes", "close all"])
def test_not_every_tab(text):
    assert (workflows.tab_operation(text) or ("",))[0] not in ("allTabs", "otherTabs")


def test_plans_for_a_running_task():
    assert [(s.kind, s.value) for s in parse("REPLACE\nPLAY Varanasi trailer", "no the Varanasi one")] == [("REPLACE", ""), ("PLAY", "Varanasi trailer")]
    assert parse("REPLACE", "no") is None
    assert [s.kind for s in parse("DO close all tabs", "get rid of all of those pages")] == ["DO"]
    assert [s.kind for s in parse("DO close all tabs", "close this")] == ["APP"]
    assert app_of("Google Chrome: youtube.com, click the first result") == "Google Chrome"
    assert app_of("press play") == "" and app_of("https://x.com: open") == ""


class Session:
    """What HandsFree needs of a session while a task runs."""

    owner, mode, target_app, private_capture, eyes, overheard = True, "background", None, False, None, False

    def __init__(self, verdict):
        self.verdict, self.busy, self.heard, self.said = verdict, True, [], []
        self.job, self.live = None, None

    def turn_busy(self):
        return self.busy

    def guard_tripped(self):
        return False

    def thinks(self, text):
        return True

    async def while_busy(self, text):
        if isinstance(self.verdict, Exception):
            raise self.verdict
        return self.verdict

    async def listen(self, pcm, transcript=None):
        self.heard.append(transcript)

    async def emit(self, kind, **data):
        self.said.append(data.get("text"))


@pytest.mark.parametrize("verdict,kept", [(False, True), (True, False), (RuntimeError("offline"), True)])
def test_words_said_during_a_task_are_never_lost(monkeypatch, verdict, kept):
    monkeypatch.setattr("skyfall.audio.handsfree.allowed", lambda s: True)

    async def go():
        s = Session(verdict)
        live = s.live = HandsFree(s)
        await live.aside("open Notes", 0.0)  # said "at time 0": hours of waiting drop nothing
        await asyncio.sleep(.05)
        assert not s.heard and bool(live.pending) is kept
        s.busy = False
        await asyncio.sleep(.3)
        assert s.heard == (["open Notes"] if kept else [])
        assert not any("stop" in (t or "") for t in s.said)
    asyncio.run(go())


def sim(monkeypatch, scenario, plan):
    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as s:
            s.google.plan = plan
            async with s.client("Notes") as mac:
                return await scenario(s, mac)
    return asyncio.run(asyncio.wait_for(go(), 40))


def test_work_stays_in_the_named_app(monkeypatch):
    async def scenario(s, mac):
        await s.say(mac, "jot my shopping list down somewhere in the browser please", timeout=20)
        return [d for _, k, d in mac.events if k == "system.control" and d["action"] == "work_in"]
    calls = sim(monkeypatch, scenario, lambda p, n: 'done "ok"' if n else "APP Google Chrome: docs.google.com, type the list")
    assert [c["value"] for c in calls] == ["Google Chrome", ""]


def test_a_correction_replaces_and_a_question_runs_alongside(monkeypatch):
    async def scenario(s, mac):
        b = mac.session
        t = b.tasks.add("find the cheapest flight", activate=True)
        for reply, dealt, still in (("ANSWER Paris", True, True), ("DO scroll down", False, True), ("REPLACE\nANSWER ok", True, False)):
            b.current = t.id
            if b.job is None or b.job.done():
                b.job = asyncio.create_task(asyncio.sleep(30))
            s.google.plan = lambda p, n, reply=reply: reply
            assert await b.while_busy("some words here") is dealt, reply
            await asyncio.sleep(.1)
            assert (not b.job.done()) is still, reply
        assert "find the cheapest flight" in s.google.prompts[-1][0]
        b.job.cancel()
    sim(monkeypatch, scenario, lambda p, n: "ANSWER x")


@pytest.mark.parametrize("text", ["Clicked on the VARANASI video.", "I opened it.", "Selected the first result."])
def test_a_press_is_a_claim(text):
    assert claims.claims(text)


def loop(look, pressed=True):
    from skyfall.brain.loop import Brain

    b = Brain.__new__(Brain)
    b._pressed, b._look, b.claimed = pressed, look, False
    b.cfg = types.SimpleNamespace(dry_run=False, guide=False)
    return b


def test_unseen_results_are_not_called_done():
    b = loop("unsure")
    assert "couldn’t see" in b._honest("Clicked the video.") and b.claimed
    assert loop("done")._honest("The video plays.") == "The video plays."
    assert loop("unsure", pressed=False)._honest("Paris") == "Paris"


def test_a_short_task_that_pressed_something_is_looked_at():
    from skyfall.brain.loop import PRESSES
    from skyfall.types import Frame  # noqa: F401  the pictures come from the ring

    assert {"click", "press", "type", "el_press"} <= PRESSES and "scroll" not in PRESSES
    asked = []

    class Provider:
        supports_images, name = True, "gemini"

        async def stream(self, messages, images=(), max_tokens=0):
            asked.append((messages[1].content, len(images)))
            yield "MISSING: the video is not open, only a preview plays"

    async def go(pressed):
        b = loop(None, pressed)
        first, now = (types.SimpleNamespace(display=1, seq=i, jpeg=bytes([i])) for i in (1, 2))
        b.cfg = types.SimpleNamespace(dry_run=False, guide=False, verify_done=True, proof=True)
        b.board = None
        b._looks, b._acted, b._doubted, b.task, b._first_frame = 0, True, False, "click on the video", first
        b.decider, b.provider = types.SimpleNamespace(name="local"), Provider()
        b.ring = types.SimpleNamespace(newest=lambda: now)
        b._frames_held_now = lambda: False
        b._log = lambda *a, **k: None
        return await b._look_again("Clicked on the video.", 1, 1)
    assert "not open" in asyncio.run(go(True))
    assert asked[0][1] == 2 and "preview" in asked[0][0]
    assert asyncio.run(go(False)) is None and len(asked) == 1


def test_the_running_task_is_told_to_the_model():
    assert "{title}" in mind.RUNNING and "REPLACE" in mind.RUNNING and "APP" not in mind.ALONGSIDE


@pytest.mark.parametrize("text,kind", [("click on the video", "APP"), ("no, click the other one", "APP"), ("what is this", "LOOK"), ("tell me what this says", "LOOK")])
def test_a_click_is_not_a_question_about_the_screen(text, kind):
    assert parse("LOOK Is there a video?", text)[0].kind == kind


@pytest.mark.parametrize("slow,broken,asked", [(0, False, 1), (5, False, 2), (0, True, 2)])
def test_a_slow_or_failing_model_gets_help(monkeypatch, slow, broken, asked):
    monkeypatch.setattr(mind, "SECOND_ASK_S", .05)
    calls = []

    async def stream(model, *a, **k):
        calls.append(model)
        if model == "first":
            await asyncio.sleep(slow)
            if broken:
                raise RuntimeError("503")
        yield "ANSWER " + model
    monkeypatch.setattr(workflows, "text_stream", stream)
    plan = asyncio.run(asyncio.wait_for(mind.decide("first", "hi", backup="second"), 2))
    assert plan[0].value == ("first" if asked == 1 else "second") and len(calls) == asked


def test_after_scrolling_or_opening_an_unchecked_report_says_so():
    b = loop("unsure", pressed=False)
    b._acted = True
    assert b._honest("The page is open.") == "I couldn’t check this on the screen: The page is open." and b.claimed


def test_words_about_work_done_wait_for_the_look_however_they_are_put():
    from skyfall.commands import parse_line

    b = loop(None, pressed=False)
    b.cfg = types.SimpleNamespace(dry_run=False, guide=False, proof=True, routes=True)
    b.board, b.task, b._turn_verbs, b._log, b.print = None, "show me the page", set(), lambda *a, **k: None, lambda *a: None
    b._acted = False
    say = parse_line('say "All good, the page is up."')
    assert not b.withholds(say)  # nothing was done yet: it is a plain remark
    b._acted = True
    assert b.withholds(say) and b.claimed
    assert not b.withholds(parse_line('ask "Which page?"'))
