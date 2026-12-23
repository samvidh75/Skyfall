"""Follow-ups are understood from the conversation (talk.py)."""

import asyncio

import brain_host
import pytest
from sim_mac import CHROME, SHOP, Simulation

from skyfall.talk import KEEP_S, MESSAGES, Talk

SCOPE = ("gemini:x", True, "background", None)


def said(*turns, now=0.0):
    talk = Talk()
    for text, reply in turns:
        now += 1
        talk.heard(now, SCOPE, text)
        talk.replied(now, reply)
        talk.open = None
    return talk, now


@pytest.mark.parametrize("before, text, means", [
    ([("open Photoshop", "Opened Photoshop.")], "create a new file in it", "create a new file in Photoshop"),
    ([("open Photoshop", "Opened Photoshop.")], "Now create a new file in it.", "create a new file in Photoshop."),
    ([("open Photoshop", "Opened Photoshop."), ("volume up", "")], "now close it", "close Photoshop"),
    ([("open Notes", "Opened Notes.")], "make a new note in it and write hello", "make a new note in Notes and write hello"),
    ([("open youtube in chrome", "Opening YouTube.")], "search for lofi music there", "search for lofi music on youtube"),
    ([("open youtube in chrome", "Opening YouTube.")], "close it", "close the youtube tab"),
    ([("write a poem in Notes", "Written.")], "add a title in it", "add a title in Notes"),
    ([("open Instagram in chrome", "Opening Instagram.")], "upload the video that I just created there", "upload the video that I just created on Instagram"),
    ([("open Instagram in chrome", "Opening Instagram.")], "post my latest video in it", "post my latest video on Instagram"),
    # Something else came between, or the words have their own meaning: left alone.
    ([("open Photoshop", "Opened Photoshop."), ("draw a red circle", "Drawn.")], "close it", "close it"),
    ([("open Photoshop", "Opened Photoshop.")], "make a folder and put the file in it", "make a folder and put the file in it"),
    ([("open Photoshop", "Opened Photoshop.")], "what is in it?", "what is in it?"),
    ([("open Photoshop", "“open Photoshop” did not run: no app")], "create a new file in it", "create a new file in it"),
    ([("open Photoshop", "Opened Photoshop."), ("close Photoshop", "Closed.")], "create a new file in it", "create a new file in it"),
    ([("open the last file", "Opened report.pdf.")], "create a new file in it", "create a new file in it"),
    ([], "create a new file in it", "create a new file in it"),
])
def test_what_it_means(before, text, means):
    talk, now = said(*before)
    talk.heard(now + 1, SCOPE, text)
    assert talk.resolve(now + 1, SCOPE, text) == means


def test_twenty_messages_are_kept_and_older_ones_go():
    talk, now = said(*[(f"task {i}", f"did {i}") for i in range(30)])
    rows = talk.rows(now, SCOPE)
    assert len(rows) == MESSAGES == 20 and rows[0][0] == "task 10" and rows[-1] == ("task 29", "did 29", True)


def test_photoshop_is_still_known_fifteen_messages_later():
    talk, now = said(("open Photoshop", "Opened Photoshop."), *[(f"what is {i} plus {i}", str(2 * i)) for i in range(15)])
    assert talk.resolve(now, SCOPE, "create a new file in it") == "create a new file in Photoshop"


def test_another_conversation_is_not_mixed_in():
    talk, now = said(("open Photoshop", "Opened Photoshop."))
    assert talk.rows(now, ("other:model", *SCOPE[1:])) == [] and talk.turns == []
    talk, now = said(("open Photoshop", "Opened Photoshop."))
    assert talk.rows(now + KEEP_S + 1, SCOPE) == []


def test_secrets_and_what_was_on_the_screen_stay_out():
    talk, now = said(("my password is hunter2", "No."), ("read this page", ""))
    assert [t.said for t in talk.turns] == ["read this page"]
    talk.heard(now, SCOPE, "what does the mail say")
    talk.replied(now, "It says the meeting is on Monday", private=True, final=True)
    assert "Monday" in str(talk.rows(now, SCOPE)) and "Monday" not in talk.lines(now, SCOPE)


@pytest.mark.parametrize("before, text, later, mine", [
    (("open Photoshop", "Opened Photoshop."), "now close it", 5, True),
    (("open Photoshop", "Opened Photoshop."), "make it bigger", 5, False),
    (("open Photoshop", "Opened Photoshop."), "remove its background", 5, True),
    (("make a poster", "Which size should it be?"), "A4 portrait", 5, True),
    (("open Photoshop", "Opened Photoshop."), "now close it", 200, False),
    (("open Photoshop", "Opened Photoshop."), "I told him it was fine", 5, False),
])
def test_live_knows_a_follow_up_without_hearing_its_name(before, text, later, mine):
    talk, now = said(before)
    assert talk.follows(now + later, SCOPE, text) is mine


# ------------------------------------------------- through the whole brain
def converse(monkeypatch, lines, plan, memory=True):
    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            sim.google.plan, sim.google.look = plan, lambda prompt: "DONE"
            async with sim.client() as mac:
                # What the app sends at the start with Memory on and nothing saved yet.
                await mac.send("memory.set", text="")
                await mac.send("conversation.memory", enabled=memory, learning=False)
                await asyncio.sleep(0.05)
                results = [await sim.say(mac, line, timeout=15) for line in lines]
                return results, [p for p, _ in sim.google.prompts], mac.desktop

    return asyncio.run(go())


def act(prompt, images):
    return 'press cmd+n\ndone "Created a new file."' if images else "DESKTOP Create a new document in Photoshop"


def test_open_photoshop_then_create_a_new_file_in_it(monkeypatch):
    results, prompts, desktop = converse(monkeypatch, ["open Photoshop", "create a new file in it"], act)
    assert results[0].said == ["Opening Photoshop."] and results[1].said == ["Created a new file."]
    assert desktop.front == SHOP and desktop.keys == ["cmd+n"]
    assert "create a new file in Photoshop" in prompts[-1] and "'open Photoshop'; result: Opening Photoshop." in prompts[-1]


def test_now_close_it_closes_what_was_opened(monkeypatch):
    results, prompts, desktop = converse(monkeypatch, ["open Photoshop", "volume up", "now close it"], act)
    assert SHOP not in desktop.running and CHROME in desktop.running and not prompts


def test_an_answer_to_its_question_goes_with_the_question(monkeypatch):
    def plan(prompt, images):
        if images:
            return 'press cmd+n\ndone "Made it."'
        return "DESKTOP Make an A4 poster" if "A4 portrait" in prompt else "ASK Which size should the poster be?"

    results, prompts, desktop = converse(monkeypatch, ["design something nice for the shop", "A4 portrait"], plan)
    assert results[0].said[-1] == "Which size should the poster be?" and desktop.keys == ["cmd+n"]
    assert "Which size should the poster be?" in prompts[1] and "design something nice for the shop" in prompts[-1]


def test_with_memory_off_nothing_is_kept(monkeypatch):
    _, prompts, _ = converse(monkeypatch, ["open Photoshop", "create a new file in it"], act, memory=False)
    assert all("open Photoshop" not in p for p in prompts)


# ------------------------------------------------- what else the app relies on
def test_a_mac_that_drops_clicks_is_named_not_reported_as_done(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            sim.google.plan = lambda p, images: 'click 10 10\ndone "Clicked."' if images else "DESKTOP Click the blue button"
            async with sim.client() as mac:
                mac.desktop.line = lambda line: "input_not_allowed: off" if line.startswith("click") else ""
                return (await sim.say(mac, "click the blue button in the sidebar", timeout=15)).said

    said = " ".join(asyncio.run(go()))
    assert "Accessibility" in said and "Clicked." not in said


def test_empty_saved_memory_does_not_turn_learning_off(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            async with sim.client() as mac:
                await mac.send("conversation.memory", enabled=True, learning=True)
                await mac.send("memory.set", text="")
                await asyncio.sleep(0.1)
                s = next(iter(sim.hub.sessions))
                return s.recall_enabled, s.learning

    assert asyncio.run(go()) == (True, True)


@pytest.mark.parametrize("consent, words", [(True, "real mouse allowed. An app or page you open stays behind"), (False, "stays behind the window in front")])
def test_the_planner_knows_whether_apps_come_forward(monkeypatch, consent, words):
    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            sim.google.plan = act
            async with sim.client() as mac:
                next(iter(sim.hub.sessions)).confirmations = False
                await mac.send("client.state", frontmost_app=CHROME, frontmost_bundle="com.google.Chrome", drive_consent=consent)
                await sim.say(mac, "create a new file in Photoshop", timeout=15)
                return next(p for p, images in sim.google.prompts if images)

    assert words in asyncio.run(go())
