"""A video named by the user is taken from the screen before any search, and a
moment in it needs no model: said to a whole session, over the socket."""
import asyncio

import pytest

import sim_mac
from sim_mac import CHROME, Simulation
from test_sight import YOUTUBE


def talk(monkeypatch, line, rows=YOUTUBE):
    seeks = []
    real = sim_mac.Desktop.control

    def control(self, action, value=""):
        if action == "seek_to":
            seeks.append(int(value))
            return True
        return real(self, action, value)

    monkeypatch.setattr(sim_mac.Desktop, "control", control)

    async def go():
        async with Simulation() as sim:
            sim.google.plan = lambda *a: "IGNORE"
            async with sim.client(CHROME) as mac:
                s = mac.session
                calls = []

                async def play_seen(title, open_too=False):
                    calls.append(title)
                    return "G2 THUNDER", True

                s.play_seen = play_seen
                s.sight.receive({"frame_seq": 1, "frame": [1568, 1015], "text": [dict(zip("sxywh", r)) for r in rows]}, s.clock.now())
                out = await sim.say(mac, line, timeout=20)
                return out, calls, seeks
    return asyncio.run(go())


@pytest.mark.parametrize("line", ["Play it from 1 minute 10 seconds.", "The trailer that you opened, I want you to set it to 1 minute 10 seconds."])
def test_a_moment_goes_to_the_player_and_never_to_a_search(monkeypatch, line):
    out, calls, seeks = talk(monkeypatch, line)
    assert seeks == [70] and not calls and not out.asked


def test_a_video_on_the_screen_is_opened_without_a_model(monkeypatch):
    out, calls, seeks = talk(monkeypatch, "Play the Imran Hashmi video")
    assert calls == ["Imran Hashmi"] and not seeks and not out.asked


def test_the_named_video_from_a_moment(monkeypatch):
    out, calls, seeks = talk(monkeypatch, "Play the Iron Man trailer from 1:10")
    assert calls == ["iron man"] and seeks == [70]


def test_the_video_is_picked_among_the_controls_as_the_app_lists_them():
    from types import SimpleNamespace

    from skyfall.server.session import Session

    def el(role, title, y, **kw):
        return {"role": role, "title": title, "x": 900, "y": y, "w": 200, "h": 40, **kw}

    table = SimpleNamespace(width=1568, height=1015, frozen=True, elements={
        1: el("AXRadioButton", "Gordon Ramsay Can't Stop Laughing", 40), 2: el("AXLink", "Gordon Ramsay", 300),
        3: el("AXLink", "INDIA’S GOT LATENT S2 Bonus EP1 ft. Raghav Juyal 57 minutes", 700), 4: el("AXLink", "I Cooked Against Gordon Ramsay 23 minutes", 500),
        5: el("AXButton", "Subscribe to Gordon Ramsay.", 450)})
    pick = lambda name: Session.seen_target(None, name, table, True)
    assert pick("Gordon Ramsay")[1] == "press #4" and pick("Indias Got Latent")[1] == "press #3" and pick("Shah Rukh Khan") is None


def test_a_jump_that_did_not_happen_is_said():
    said = []

    async def go():
        async with Simulation() as sim:
            sim.google.plan = lambda *a: "IGNORE"
            async with sim.client(CHROME) as mac:  # this desktop knows no seek_to: it answers that it failed
                s = mac.session

                async def play_seen(title, open_too=False):
                    return "Iron Man - YouTube – Audio playing", True

                s.play_seen = play_seen
                await sim.say(mac, "Play the Iron Man trailer from 1:10", timeout=20)
                said.extend(t["notes"] for t in (s.describe_mcp(t) for t in s.tasks.list()))
    asyncio.run(go())
    assert said == [["Playing “Iron Man”, but it did not go to 1:10."]]
