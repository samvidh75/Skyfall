"""What was asked for in item 38: a claim is checked before it is said, a
blocked task goes another way, the user's own steps are learned, and the
conversation survives a restart. The shipped brain, a stand-in Google and a
simulated Mac; nothing here says how good a real model or screen is."""

import asyncio
import io
import time
from datetime import datetime, timedelta

import brain_host
import pytest
from PIL import Image
from sim_mac import HEADER, SHOP, Mac, Simulation

from skyfall import watch
from skyfall.brain.budget import RunBudget
from skyfall.claims import another_route, claims, gives_up, lasting
from skyfall.config import LONG_TASK_SECONDS, LONG_TASK_TURNS, Config
from skyfall.experience import Experience, Trail
from skyfall.history import History, question
from skyfall.workflows import interpret


# --------------------------------------------------------------------- words
@pytest.mark.parametrize("text, is_claim", [
    ("I uploaded the new video.", True), ("I've removed the background.", True), ("The background has been removed", True),
    ("Done.", True), ("Your post is live.", True), ("Uploaded the video to Instagram", True),
    ("Opening Photoshop.", False), ("I haven't uploaded it yet.", False), ("Shall I say it is done?", False),
    ("I'm going to remove the background.", False), ("Once it is uploaded I will tell you.", False), ("Which video was created last?", False),
])
def test_what_counts_as_a_claim(text, is_claim):
    assert claims(text) is is_claim


@pytest.mark.parametrize("text, gave_up", [
    ("I can't find an export button.", True), ("This is not possible in Preview.", True), ("I was unable to crop it.", True),
    ("I can't sign in: please type your password.", False), ("I can't continue, there is a CAPTCHA.", False),
    ("Which file do you mean? I can't tell.", True), ("I can't tell which file, is it the first?", False), ("Cropped it.", False),
])
def test_what_counts_as_giving_up(text, gave_up):
    assert gives_up(text) is gave_up


@pytest.mark.parametrize("task, yes", [
    ("upload the video on Instagram", True), ("open Photoshop and remove the background", True), ("please send it to Priya", True),
    ("open Netflix", False), ("scroll down", False), ("what did you upload?", False), ("how do I export a PNG", False),
])
def test_which_tasks_leave_something_to_look_at(task, yes):
    assert lasting(task) is yes


def test_every_route_keeps_the_limits():
    for n in range(5):
        text = another_route("no button", n)
        assert "Never repeat a send" in text and "Never work around a password" in text
    assert another_route("x", 0) != another_route("x", 1)


def test_a_text_answer_cannot_claim_work_on_the_computer(monkeypatch):
    async def said(reply, asked):
        async def stream(*a, **k):
            yield reply
        monkeypatch.setattr("skyfall.workflows.text_stream", stream)
        return await interpret(None, asked)

    assert asyncio.run(said("ANSWER I uploaded your video to Instagram.", "upload my video to Instagram")) is None
    assert asyncio.run(said("ANSWER Paris.", "capital of France")) == "Paris."


# --------------------------------------------------------------- whole tasks
def moving(monkeypatch):
    """Every frame looks different: the screen reacts."""
    async def frame(self):
        self.seq += 1
        jpeg = io.BytesIO()
        Image.new("RGB", (640, 400), (20 * self.seq % 256, 90, 90)).save(jpeg, "JPEG")
        await self.ws.send(HEADER.pack(1, time.monotonic() % 1000, self.seq) + jpeg.getvalue())
        await self.send("media.frame.meta", seq=self.seq, display=0)

    monkeypatch.setattr(Mac, "frame", frame)


def run(monkeypatch, tmp_path, lines, turns, look="DONE", learning=False, before=None):
    """`turns`: what the planner writes, one entry a turn; the last one repeats."""
    brain_host.as_brain_host(monkeypatch, "macos")
    moving(monkeypatch)
    turns, looks = list(turns), [look] if isinstance(look, str) else list(look)

    async def go():
        cfg = Config(provider="gemini:gemini-3.1-flash-lite", stt="parakeet:v3", data_dir=str(tmp_path), decider="local")
        async with Simulation(cfg) as sim:
            sim.google.plan = lambda p, images: (turns.pop(0) if len(turns) > 1 else turns[0]) if images else "DESKTOP " + lines[-1]
            sim.google.look = lambda p: looks.pop(0) if len(looks) > 1 else looks[0]
            async with sim.client(front=SHOP) as mac:
                await mac.send("memory.set", text="")
                await mac.send("conversation.memory", enabled=True, learning=learning)
                await asyncio.sleep(0.1)
                if before:
                    await before(mac)
                results = [await sim.say(mac, line, timeout=25) for line in lines]
                await asyncio.sleep(0.4)
                return results, [p for p, images in sim.google.prompts if images], sim.google.looks, mac

    return asyncio.run(go())


UPLOAD = "upload the holiday clip to the shop page in Photoshop"


def test_an_upload_nobody_can_see_is_not_reported_as_uploaded(monkeypatch, tmp_path):
    [r], prompts, looks, _ = run(monkeypatch, tmp_path, [UPLOAD], ['press cmd+u\nsay "I uploaded the video."\ndone "Uploaded the video."'], "UNSURE")
    assert not any("uploaded the video" in s.lower() for s in r.said), r.said
    assert "can’t see that it worked" in r.said[-1]
    assert len(looks) == 2 and "Bring the result into view" in prompts[1]


def test_an_upload_that_shows_is_reported_once(monkeypatch, tmp_path):
    [r], _, looks, _ = run(monkeypatch, tmp_path, [UPLOAD], ['press cmd+u\nsay "I uploaded the video."\ndone "Uploaded the video."'])
    assert [s for s in r.said if "pload" in s] == ["Uploaded the video."] and len(looks) == 1


def test_a_missing_result_is_worked_on_and_then_told(monkeypatch, tmp_path):
    [r], prompts, looks, mac = run(monkeypatch, tmp_path, [UPLOAD], ['press cmd+u\ndone "Uploaded."', 'press return\ndone "Uploaded now."'],
                                   ["MISSING: the file dialog is still open", "DONE"])
    assert r.said[-1] == "Uploaded now." and "file dialog is still open" in prompts[1]


def test_done_with_nothing_done_is_never_a_result(monkeypatch, tmp_path):
    [r], prompts, _, _ = run(monkeypatch, tmp_path, [UPLOAD], ['done "Uploaded the video."'], "UNSURE")
    assert not any("Uploaded the video" in s for s in r.said) and len(prompts) > 1


def test_a_blocked_task_goes_another_way_before_anyone_hears_no(monkeypatch, tmp_path):
    [r], prompts, _, mac = run(monkeypatch, tmp_path, ["crop the picture in Photoshop to a square"],
                               ['say "I can\'t find the crop tool."', 'done "It is not possible to crop here."', 'press c\npress return\ndone "Cropped it."'])
    assert r.said[-1] == "Cropped it." and not any("can't" in s or "not possible" in s for s in r.said)
    assert "That route is blocked" in prompts[1] and "That route is blocked" in prompts[2]


def test_after_every_way_failed_it_says_so_plainly(monkeypatch, tmp_path):
    [r], prompts, _, _ = run(monkeypatch, tmp_path, ["crop the picture in Photoshop to a square"], ['say "I can\'t find the crop tool."'])
    assert len(prompts) == 5 and r.said[-1].startswith("I tried several ways") and "crop tool" in r.said[-1]


def test_what_only_the_user_can_do_is_asked_at_once(monkeypatch, tmp_path):
    [r], prompts, _, _ = run(monkeypatch, tmp_path, [UPLOAD], ['say "Please sign in first. I can\'t type your password."'])
    assert len(prompts) == 1 and "sign in" in r.said[-1]


def test_a_long_task_goes_on_while_it_gets_somewhere(monkeypatch, tmp_path):
    turns = [f"click {20 + 7 * n} {30 + 5 * n}" for n in range(14)] + ['done "All 14 are named."']
    [r], prompts, _, _ = run(monkeypatch, tmp_path, ["rename every layer in Photoshop"], turns)
    assert r.said[-1] == "All 14 are named." and len(prompts) == 15


def test_the_hard_limit_is_an_hour_of_progress():
    budget = RunBudget(6, 120, turn_limit=LONG_TASK_TURNS, second_limit=LONG_TASK_SECONDS)
    for turn in range(1, LONG_TASK_TURNS):
        budget.note(turn, turn * 20.0, [f"click {turn} 1"], ran=True, moved=True)
        assert budget.turns_left(turn) and budget.deadline > turn * 20.0
    assert not budget.turns_left(LONG_TASK_TURNS)


# ------------------------------------------------------------ the user's steps
def test_only_names_of_controls_and_shortcuts_are_taken():
    assert watch.step({"app": "Photoshop", "role": "AXButton", "name": "Remove Background"}) == ("Photoshop", 'press the "Remove Background" button')
    assert watch.step({"app": "Photoshop", "keys": "cmd+shift+e"}) == ("Photoshop", "press cmd+shift+e")
    assert watch.step({"app": "Adobe Photoshop 2026", "keys": "cmd+j"}) == ("Photoshop", "press cmd+j")
    for bad in ({"app": "Notes", "keys": "a"}, {"app": "Notes", "keys": "shift+a b"}, {"app": "1Password", "role": "AXButton", "name": "Copy"},
                {"app": "Mail", "role": "AXLink", "name": "Invoice"}, {"app": "Mail", "role": "AXButton", "name": "me@example.com"},
                {"app": "Bank", "role": "AXButton", "name": "Card 1234"}, {"role": "AXButton", "name": "x"}, {}):
        assert watch.step(bad) is None, bad


def test_a_lesson_needs_the_same_app_and_ends_when_the_user_stops():
    w = watch.Watch()
    w.begin(0, "crop the picture", apps=frozenset({"Photoshop"}))
    w.saw(1, {"app": "Mail", "role": "AXButton", "name": "Reply"})
    w.saw(2, {"app": "Photoshop", "role": "AXMenuItem", "name": "Crop"})
    assert w.finish() is None  # one step shows nothing
    w.begin(0, "crop the picture", apps=frozenset({"photoshop"}))
    for t, name in ((1, "Image"), (2, "Crop"), (60, "Unrelated")):
        w.saw(t, {"app": "Photoshop", "role": "AXMenuItem", "name": name})
    request, trail, asked = w.finish()
    assert trail.steps == ['open "Photoshop"', 'press the "Image" menu item', 'press the "Crop" menu item'] and not asked


@pytest.mark.parametrize("text, task", [("watch me export a PNG", "export a PNG"), ("let me show you how to crop it", "crop it"),
                                        ("watch me do it", ""), ("watch a movie", None), ("show me how to crop", None)])
def test_watch_me(text, task):
    assert watch.watch_request(text) == task


def press(*names):
    async def go(mac):
        for name in names:
            await mac.send("user.action", app=SHOP, role="AXMenuItem", name=name)
        await asyncio.sleep(0.05)
    return go


def test_what_the_user_shows_is_used_the_next_time(monkeypatch, tmp_path):
    brain_host.as_brain_host(monkeypatch, "macos")
    moving(monkeypatch)

    async def go():
        cfg = Config(provider="gemini:gemini-3.1-flash-lite", stt="parakeet:v3", data_dir=str(tmp_path), decider="local")
        async with Simulation(cfg) as sim:
            sim.google.plan = lambda p, images: 'press cmd+n\ndone "Exported."' if images else "DESKTOP export a PNG in Photoshop"
            sim.google.look = lambda p: "DONE"
            async with sim.client(front=SHOP) as mac:
                await mac.send("conversation.memory", enabled=True, learning=True)
                await asyncio.sleep(0.1)
                first = await sim.say(mac, "watch me export a PNG in Photoshop")
                await press("File", "Export As", "PNG")(mac)
                second = await sim.say(mac, "done")
                await sim.say(mac, "export a PNG in Photoshop", timeout=15)
                return first, second, [p for p, images in sim.google.prompts if images]

    first, second, prompts = asyncio.run(go())
    assert "watching" in first.said[-1] and "4 steps" in second.said[-1]
    assert 'press the "Export As" menu item' in prompts[0] and "worked 3 of 3" in prompts[0]


def test_nothing_is_learned_from_the_user_with_learning_off(monkeypatch, tmp_path):
    run(monkeypatch, tmp_path, ["volume up"], ['done "x"'], before=press(*["Crop"] * 9))
    assert Experience(tmp_path).habits(SHOP) == [] and not Experience(tmp_path).path.exists()


def test_habits_are_counted_told_and_reset(tmp_path):
    store = Experience(tmp_path)
    store.add_habits({("Photoshop", "press cmd+j"): 9, ("Photoshop", "press cmd+t"): 2})
    assert store.habits("photoshop") == [("press cmd+j", 9)]
    assert "press cmd+j (9 times)" in store.habit_hint("Photoshop") and store.habit_hint("Mail") == ""
    assert store.record("crop it nicely", Trail(), True) is None
    assert store.clear() and store.habits("Photoshop") == []


# -------------------------------------------------------------------- history
def test_history_survives_a_restart(monkeypatch, tmp_path):
    run(monkeypatch, tmp_path, ["open Photoshop"], ['done "x"'])
    [r, told], prompts, _, _ = run(monkeypatch, tmp_path, ["create a new file in it", "what did you do today?"], ['press cmd+n\ndone "Created it."'])
    assert "create a new file in Photoshop" in prompts[-1] and "'open Photoshop'" in prompts[-1]
    assert "open Photoshop" in told.said[-1] and "create a new file in it (done)" in told.said[-1]


def test_an_unfinished_task_can_be_continued_after_a_restart(monkeypatch, tmp_path):
    run(monkeypatch, tmp_path, [UPLOAD], ['press cmd+u\ndone "Uploaded."'], "UNSURE")
    assert History(tmp_path).unfinished().said == UPLOAD
    [r], prompts, _, _ = run(monkeypatch, tmp_path, ["continue where you left off"], ['press return\ndone "Uploaded it."'])
    assert "holiday clip" in prompts[-1] and "do only what is left" in prompts[-1] and r.said[-1] == "Uploaded it."


def test_memory_off_deletes_the_history_and_secrets_never_enter_it(monkeypatch, tmp_path):
    run(monkeypatch, tmp_path, ["open Photoshop", "my password is hunter2"], ['done "x"'])
    store = History(tmp_path)
    assert [r.said for r in store.rows()] == ["open Photoshop"] and store.path.stat().st_mode & 0o77 == 0

    async def off(mac):
        await mac.send("conversation.memory", enabled=False, learning=False)
        await asyncio.sleep(0.1)

    run(monkeypatch, tmp_path, ["volume up"], ['done "x"'], before=off)
    assert not store.path.exists()


def test_history_answers(tmp_path):
    store, now = History(tmp_path), datetime.now().replace(hour=12)
    store.save("a", (now - timedelta(days=1)).timestamp(), "open Canva", "ok", True)
    assert store.tell("yesterday", now) == "Yesterday you asked for 1 thing: open Canva (done)."
    assert store.tell("today", now) == "Today: nothing I remember."
    assert question("What did you do yesterday?") == "yesterday" and question("what was my last task") == "any"
    assert question("what did you do to my file") is None and question("what did Napoleon do today") is None


def test_a_step_that_needed_approval_is_not_tried_another_way(monkeypatch, tmp_path):
    """With approvals on, repeating a refused deletion ends the task."""
    from types import SimpleNamespace

    from skyfall.brain.loop import Brain

    brain = SimpleNamespace(_turn_actions=["press delete"], _prev_actions=["press delete"], _repeat_streak=1, _repeat_blocked=["press delete"],
                            _refused_streak=0, needed_approval=True, _again=[], _again_turns=0, _turn_ran=True, ring=SimpleNamespace(changes=0), feedback=[],
                            _another_route=lambda why: pytest.fail("looked for a way around"))
    result = SimpleNamespace(status="", error="")
    assert Brain._after_repeat(brain, 0, result) and result.status == "stuck"


@pytest.mark.parametrize("text, want", [
    ("use the chrome", "open chrome"),
    ("use chrome to open netflix", "open netflix in chrome"),
    ("use the Chrome and open Netflix", "open netflix in chrome"),
    ("go to chrome and open youtube", "open youtube in chrome"),
    ("open youtube using chrome", "open youtube in chrome"),
    ("chrome mein youtube kholo", "open youtube in chrome"),
    ("use chrome to close this tab", "close this chrome tab"),
    ("use chrome to close the quarterly plan tab", "close the quarterly plan tab"),
    ("use chrome to search for cheap flights", "search google for cheap flights"),
    ("use chrome to buy milk", None),
    ("don't use chrome to open netflix", None),
    ("use chrome to open netflix and play dark", None),
])
def test_use_chrome_to(text, want):
    from skyfall.spoken import understand

    said = understand(text)
    assert (said and said.text.lower()) == want


def test_use_chrome_to_open_a_site_needs_no_model(monkeypatch, tmp_path):
    import brain_host
    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim, sim.client() as mac:
            out = await sim.say(mac, "use the chrome to open netflix", timeout=15)
            return out, len(sim.google.prompts)

    out, asked = asyncio.run(asyncio.wait_for(go(), 40))
    screen = str(vars(out.after)).lower()
    assert asked == 0 and "netflix" in screen and "netflix" not in str(vars(out.before)).lower(), screen
