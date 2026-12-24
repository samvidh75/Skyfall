"""Planning past a screen change (brain/ahead.py): `expect "Name"` holds the
rest of a reply back until that control is on the screen. A small Notes app
stands in for the Mac, and a scripted planner for the model."""

import asyncio
import json
import time
import types

import pytest
from brain_host import as_brain_host
from test_front_elements import screen_client
from test_server import frame, send

from skyfall.brain.ahead import AheadParser, expected, named, resolve
from skyfall.elements import parse_table

COLORS = ("red", "green", "blue", "yellow", "purple", "orange")


@pytest.fixture(autouse=True)
def _mac_brain(monkeypatch):
    as_brain_host(monkeypatch, "macos")


def table(*names, seq=18, tid="t", **extra):
    return dict(table=tid, frame_seq=seq, frame=[128, 96], elements=[
        dict(n=i + 1, role="AXTextArea" if name == "Note text" else "AXButton", title=name, x=4, y=4 + 10 * i, w=20, h=8, **extra) for i, name in enumerate(names)])


SCREENS = {"": ("Search",), 'open "Notes"': ("New Note", "Search"), "New Note": ("Search", "Note text", "Send"), "Send": ("Sent",)}


async def notes(monkeypatch, replies, *, screens=SCREENS, delay=0.0, dies=False):
    """Run one task on the Notes stand-in. Returns the lines that ran, the
    prompts, what was asked, how the task ended and how long it took."""
    async with screen_client(monkeypatch, replies) as (ws, s, planner):
        if delay:
            stream = planner.stream

            async def slow(*args, **kwargs):
                await asyncio.sleep(delay)
                async for piece in stream(*args, **kwargs):
                    yield piece

            planner.stream = slow
        s.cfg.verify_done = False
        seq, shown, ran, asked, began = 18, screens[""], [], [], time.monotonic()

        async def show(names):
            nonlocal seq, shown
            seq, shown = seq + 1, names
            await ws.send(frame(seq, COLORS[seq % 6]))
            await send(ws, "media.frame.meta", seq=seq, display=7)
            await send(ws, "ax.elements", **table(*names, seq=seq, tid=f"t{seq}"))

        await send(ws, "input.text.append", text="write buy milk in a new note in the Notes app")
        await show(shown)
        async with asyncio.timeout(25):
            async for raw in ws:
                event = json.loads(raw)
                kind, data = event["type"], event["data"]
                if kind == "confirm.request":
                    asked.append(data["summary"])
                    await send(ws, "confirm.reply", confirm_id=data["confirm_id"], approved=False)
                if kind == "computer.commands":
                    for c in data["cmds"]:
                        ran.append(c["line"])
                        await send(ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)])
                        n = (c.get("element") or {}).get("n")
                        after = screens.get(shown[n - 1] if n and c["line"].startswith("press") else c["line"])
                        if after or c["line"].startswith("type"):
                            await asyncio.sleep(0.05)  # the app takes a moment
                            await show(after or shown)
                if kind == "task.updated" and data["state"] in ("done", "failed", "stopped"):
                    prompts = [call["messages"][1].content for call in planner.calls]
                    return ran, prompts, asked, data["state"], time.monotonic() - began


def run(*args, **kwargs):
    return asyncio.run(asyncio.wait_for(notes(*args, **kwargs), 30))


AHEAD = 'open "Notes"\nexpect "New Note"\npress #"New Note"\nexpect "Note text"\ntype #"Note text" "Buy milk"\ndone "Wrote it"\n'
STEPS = ['open "Notes"\n', "press #1\n", 'type #2 "Buy milk"\ndone "Wrote it"\n']


def test_one_reply_carries_a_task_across_two_new_screens(monkeypatch):
    ran, prompts, asked, state, _ = run(monkeypatch, [AHEAD])
    assert [x for x in ran if not x.startswith("done")] == ['open "Notes"', "press #1", 'type #2 "Buy milk"']
    assert len(prompts) == 1 and state == "done" and not asked


def test_it_saves_the_round_trips(monkeypatch):
    slow = run(monkeypatch, STEPS, delay=0.5)
    fast = run(monkeypatch, [AHEAD], delay=0.5)
    assert slow[3] == fast[3] == "done"
    assert len(slow[1]) == 3 and len(fast[1]) == 1
    assert fast[4] < slow[4] - 0.7


def test_a_control_that_never_comes_drops_the_plan(monkeypatch):
    monkeypatch.setattr("skyfall.brain.ahead.EXPECT_S", 0.4)
    plan = 'open "Notes"\nexpect "Compose"\npress #"Compose"\ntype "secret plan"\n'
    ran, prompts, _, _, _ = run(monkeypatch, [plan, 'done "stopped there"\n'])
    assert not any("press" in x or "type" in x for x in ran)
    assert "no control named 'Compose' is on the new screen" in prompts[1]


def test_send_still_asks_after_expect(monkeypatch):
    plan = 'open "Notes"\nexpect "New Note"\npress #"New Note"\nexpect "Send"\npress #"Send"\ndone "sent"\n'
    ran, _, asked, _, _ = run(monkeypatch, [plan, 'done "ok"\n'])
    assert asked == ['press #3 (button "Send")'] and "press #3" not in ran


def test_nothing_goes_on_after_a_line_that_did_not_run(monkeypatch):
    screens = {**SCREENS, "": ("Send", "New Note")}
    ran, prompts, asked, state, _ = run(monkeypatch, ['press #1\nexpect "New Note"\npress #"New Note"\n', 'done "ok"\n'], screens=screens)
    assert asked and not any(x.startswith("press") for x in ran)
    assert state == "stopped" and len(prompts) == 1  # a refusal ends the task


@pytest.mark.parametrize("line", ["click 10 10", "press #1", "drag 1 1 5 5", "scroll 5 5 0 300", "hold mouse left", "inspect 1 1 5 5"])
def test_old_numbers_and_places_do_not_run_on_a_new_screen(line):
    ready, why = resolve(["wait 10", line, "press return"], parse_table(table("Search")))
    assert ready == ["wait 10"] and "new screenshot" in why


def test_names():
    t = parse_table(table("Delete All", "Search…", "Copy", "Copy"))
    assert named(t, "search") == [2] and named(t, "Delete") == []
    assert resolve(['press #"Copy"'], t) == ([], "2 controls are named 'Copy'")
    assert resolve(['press #"Search"', 'expect "Results"', 'press #"Copy"'], t) == (["press #2", 'expect "Results"', 'press #"Copy"'], "")
    menu = parse_table(table("Copy", "Copy"))
    menu.elements[2]["layer"] = "menu"
    assert named(menu, "Copy") == [2]
    menu.elements[2]["enabled"] = False
    assert named(menu, "Copy") == [1]


def test_only_an_expect_line_holds_lines_back():
    p = AheadParser(width=100, height=100)
    assert [c.verb for c in p.feed('click 1 1\ntype "expect rain"\nexpect "OK"\nclick 2 2\n')] == ["click", "type"]
    assert p.later == ['expect "OK"', "click 2 2"] and expected(p.later[0]) == "OK"
    assert expected("expect a page") is None


def test_a_label_and_its_field_with_one_name():
    from skyfall.brain.ahead import resolve

    t = types.SimpleNamespace(elements={1: {"role": "statictext", "title": "Plan"}, 2: {"role": "textfield", "title": "Plan"}, 3: {"role": "button", "title": "Plan"}})
    assert resolve(['type #"Plan" "Eco"'], t) == (['type #2 "Eco"'], "")
    del t.elements[2]
    assert resolve(['press #"Plan"'], t) == (["press #3"], "")
    t.elements[4] = {"role": "button", "title": "Plan"}
    assert resolve(['press #"Plan"'], t)[0] == []  # really two: the model looks


def test_a_name_with_a_count_behind_it_is_found_and_a_longer_name_is_not():
    t = parse_table(table("Mr Novak (2 new)", "Inbox, 3 unread", "Delete All"))
    assert named(t, "Mr Novak") == [1] and named(t, "inbox") == [2]
    assert named(t, "Delete") == [] and named(t, "In") == []
