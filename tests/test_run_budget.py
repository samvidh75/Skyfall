"""A run that makes progress may go past its free turns and seconds; one that does not still stops there."""

import asyncio

import pytest

from skyfall.brain.budget import PATIENCE, SAME_TURN_COUNTS, RunBudget
from skyfall.brain.prompt import build_context
from skyfall.config import LONG_TASK_SECONDS, LONG_TASK_TURNS, Config, load_config
from skyfall.decide.fake import FakeDecider
from skyfall.types import Frame
from test_brain import _live, _screen_moves_after_each_action


def budget(**kw):
    return RunBudget(3, 100, **{"turn_limit": 20, "second_limit": 500, **kw})


def test_progress_extends_turns_and_time_up_to_the_hard_limits():
    b = budget()
    for turn in range(1, 20):
        assert b.note(turn, turn * 50, [f"click {turn} 1"], ran=True, moved=True)
        assert b.turns_left(turn)
    assert b.deadline == 500 and not b.turns_left(20)


@pytest.mark.parametrize("ran, moved, acts", [(False, True, ["a"]), (True, False, ["a"]), (True, True, [])])
def test_without_progress_the_free_limits_hold(ran, moved, acts):
    b = budget()
    for turn in (1, 2, 3):
        assert not b.note(turn, 10, acts, ran=ran, moved=moved)
    assert b.turns_left(2) and not b.turns_left(3) and b.deadline == 100


def test_an_extended_run_stops_soon_after_progress_ends():
    b = budget()
    for turn in range(1, 6):
        b.note(turn, 0, [str(turn)], ran=True, moved=True)
    for turn in range(6, 5 + PATIENCE):
        b.note(turn, 0, ["x"], ran=True, moved=False)
        assert b.turns_left(turn)
    assert not b.turns_left(5 + PATIENCE)


def test_a_cycle_between_two_screens_is_not_progress_forever():
    b = budget(turn_limit=1000)
    turn = 0
    while b.turns_left(turn):
        turn += 1
        b.note(turn, 0, ["A" if turn % 2 else "B"], ran=True, moved=True)
    assert turn == 2 * SAME_TURN_COUNTS + PATIENCE


def test_no_limits_given_means_never_extended():
    b = RunBudget(2, 100)
    b.note(1, 0, ["a"], ran=True, moved=True)
    b.note(2, 90, ["b"], ran=True, moved=True)
    assert not b.turns_left(2) and b.deadline == 100


def steps(n):
    return [f"click {10 * i} 700\n" for i in range(1, n + 1)]


def test_a_long_task_finishes_instead_of_stopping_at_the_free_turns():
    brain, provider, _, _ = _live(
        [*steps(14), 'done "all filed"\n'],
        decider=FakeDecider({"risk": 0, "step_done": 0.9}),
        max_turns=6,
        turn_limit=40,
        early_done_threshold=None,
    )
    _screen_moves_after_each_action(brain)
    extended = []
    brain.on_extend = extended.append
    result = asyncio.run(brain.run("file all the invoices"))
    assert result.status == "done" and result.turns == 15
    assert "Turn 6 of 6" in str(provider.calls[5]["messages"]) and "Turn 7 of 40" in str(provider.calls[6]["messages"])
    assert not extended  # second_limit is off here, so the time limit did not move


def test_the_same_task_stops_when_extension_is_off():
    brain, _, _, _ = _live([*steps(14), 'done "all filed"\n'], max_turns=6)
    _screen_moves_after_each_action(brain)
    result = asyncio.run(brain.run("file all the invoices"))
    assert result.status == "max_turns" and result.turns == 6


def test_a_run_on_a_still_screen_is_not_extended():
    brain, _, _, _ = _live([*steps(30)], max_turns=6, turn_limit=40)
    result = asyncio.run(brain.run("file all the invoices"))
    assert result.status == "max_turns" and result.turns == 6


def test_the_session_time_limit_is_told_about_an_extension():
    brain, _, _, _ = _live([*steps(3), 'done "ok"\n'], max_turns=6, turn_limit=40, second_limit=900)
    _screen_moves_after_each_action(brain)
    extended = []
    brain.on_extend = extended.append
    asyncio.run(brain.run("file all the invoices"))
    assert extended and all(0 < left <= brain.cfg.max_seconds for left in extended)


def test_which_runs_may_be_extended(tmp_path):
    cfg = Config()
    assert cfg.long_task_limits("background") == cfg.long_task_limits("drive") == (LONG_TASK_TURNS, LONG_TASK_SECONDS)
    assert cfg.long_task_limits("dry-run") == cfg.long_task_limits("guide") == (0, 0.0)
    assert Config(long_tasks=False).long_task_limits("drive") == (0, 0.0)
    # A limit the user chose is never exceeded.
    assert Config(max_turns=8).long_task_limits("drive") == (0, LONG_TASK_SECONDS)
    toml = tmp_path / "t.toml"
    toml.write_text("max_seconds = 120.0\n", encoding="utf-8")
    assert load_config(toml).long_task_limits("drive") == (LONG_TASK_TURNS, 0.0)


def test_a_long_run_keeps_its_plan_and_says_what_it_no_longer_lists():
    text = build_context(
        task="t", frame=Frame(b"", 10, 10, 0), turn=1, max_turns=6, held="none", feedback=[],
        confirmed=[f"click {i} 1 (ok)" for i in range(30)], notes=["plan: a, b", *(f"note {i}" for i in range(9))],
    )  # fmt: skip
    assert "(18 earlier not shown) click 18 1 (ok)" in text and "plan: a, b" in text
