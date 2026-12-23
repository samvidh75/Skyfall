"""The hard moments of scripts/bench_scenarios.py, as tests, and the accuracy
the everyday commands must keep (scripts/bench_sim.py)."""

import asyncio
import importlib.util
from pathlib import Path

import brain_host
import pytest
from sim_phrases import CASES, FRESH, FRESH2, FRESH3, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3, NOTHING, phrases

from skyfall import workflows
from skyfall.spoken import understand

_spec = importlib.util.spec_from_file_location("bench_scenarios", Path(__file__).parents[1] / "scripts" / "bench_scenarios.py")
bench_scenarios = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench_scenarios)


@pytest.mark.parametrize("name", bench_scenarios.SCENARIOS)
def test_scenario(name, monkeypatch, tmp_path):
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("SKYFALL_DATA_DIR", str(tmp_path))
    checks, numbers = asyncio.run(asyncio.wait_for(bench_scenarios.run(name), 60))
    assert all(checks.values()), (checks, numbers)


@pytest.mark.parametrize("said, floor", [
    ([p for c in CASES for p in phrases(c.phrases)], 0.95),
    ([p for v in FRESH.values() for p in phrases(v)], 0.88),
    ([p for v in FRESH2.values() for p in phrases(v)], 0.88),
    ([p for v in FRESH3.values() for p in phrases(v)], 0.60),
], ids=["cases", "round 1", "round 2", "round 3"])
def test_everyday_wordings_stay_understood(said, floor):
    known = sum(understand(p) is not None for p in said)
    assert known / len(said) >= floor


def test_ordinary_talk_is_left_alone():
    talk = [p for text in (NOTHING, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3) for p in phrases(text)]
    assert [p for p in talk if understand(p)] == []


@pytest.mark.parametrize("text, game", [
    ("play chess", True), ("can you beat this level for me", True), ("solve this sudoku", True), ("keep playing until you win", True),
    ("play the game of thrones soundtrack", False), ("play chess videos on youtube", False), ("play tum hi ho", False), ("win", False),
    ("who won the match", False),
])
def test_a_game_is_not_a_song(text, game):
    assert workflows.game(text) is game


def test_an_unknown_game_is_played_move_by_move(monkeypatch, tmp_path):
    """Each move is chosen from a new picture, and the model is told how to learn the rules."""
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("SKYFALL_DATA_DIR", str(tmp_path))
    turns = iter(['press "right"', 'press "up"', 'say "I won."\ndone "won"'])

    async def go():
        async with bench_scenarios.Simulation() as sim:
            sim.google.plan = lambda prompt, images: "DESKTOP" if "PLAN <JSON" in prompt else next(turns, 'done "won"')
            async with sim.client() as mac:
                r = await sim.say(mac, "beat this level for me", timeout=20)
            return r, [(p, n) for p, n in sim.google.prompts if "PLAN <JSON" not in p]

    r, prompts = asyncio.run(asyncio.wait_for(go(), 30))
    assert "I won." in r.said
    assert len(prompts) >= 2 and all(n for _, n in prompts) and "choose one move toward the goal" in prompts[0][0]


def test_two_commands_in_one_breath_run_in_order(monkeypatch, tmp_path):
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("SKYFALL_DATA_DIR", str(tmp_path))

    async def go():
        async with bench_scenarios.Simulation() as sim, sim.client() as mac:
            return await sim.say(mac, "lower the sound and close the tab, then quit spotify")

    r = asyncio.run(asyncio.wait_for(go(), 30))
    assert r.asked == 0
    assert len(r.after.tabs) == len(r.before.tabs) - 1 and "Spotify" in r.before.running and "Spotify" not in r.after.running


@pytest.mark.parametrize("text, job", [
    ("print this document", True), ("zip these files and email them to me", True), ("turn on do not disturb", True), ("commit my changes and push them", True),
    ("clear my browser history", True), ("note down that the wifi guy comes on Monday", True), ("turn off the lights", False), ("scan the horizon", True),
    ("pay my electricity bill", False), ("the print is too small", False), ("he will print it", False), ("run the bath", False), ("push the door", False),
])
def test_laptop_jobs_are_for_skyfall(text, job):
    assert workflows.laptop_job(text) is job


@pytest.mark.parametrize("text, when", [
    ("remind me to call mom at 8 in the evening", (23, 20, 0)), ("remind me to call mom tomorrow at 7:30 in the morning", (24, 7, 30)),
    ("remind me to call mom at 6 pm", (23, 18, 0)), ("remind me to call mom at 11 at night", (23, 23, 0)),
])
def test_a_reminder_in_the_evening(text, when):
    from datetime import datetime

    found = workflows.schedule(text, datetime(2026, 12, 23, 9, 0))
    assert datetime.fromtimestamp(int(found["when"])) == datetime(2026, 12, *when)


def test_a_missing_am_or_pm_is_asked_for():
    assert "morning or in the evening" in workflows.schedule("remind me to call mom at 6")["error"]


def test_the_reply_says_what_the_user_sees(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with bench_scenarios.Simulation() as sim, sim.client() as mac:
            opened = await sim.say(mac, "open calculator")
            return opened, await sim.say(mac, "I want you to learn photoshop")

    opened, learn = asyncio.run(asyncio.wait_for(go(), 30))
    assert opened.said == ["Opened Calculator."]  # a direct request comes to the front
    assert learn.asked == 0 and learn.said == ["I can’t learn Photoshop while learning is off. Turn on Memory and Learning in Settings."]
