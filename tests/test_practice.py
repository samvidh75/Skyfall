"""The practice computer and the question machine: the tasks are fair, and a
solver that knows the way gets them done through the real brain."""

import asyncio

import brain_host
import pytest

from practice import machine, run


@pytest.fixture(autouse=True)
def on_a_mac(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")


@pytest.mark.parametrize("level", range(1, 11))
def test_tasks_can_be_made_again_from_their_seed(level):
    for seed in range(8):
        a, b = machine.make(seed, level), machine.make(seed, level)
        assert (a.want, a.faults, a.kind) == (b.want, b.faults, b.kind) and a.desk.state() == b.desk.state()
        assert a.kind != "do" or a.right(), a.want  # not done before it begins
        assert a.kind == "do" or not a.right()


@pytest.mark.parametrize("level", range(1, 11))
def test_the_solver_does_a_task(level):
    seed = next(s for s in range(50) if (t := machine.make(s, level)).kind == "do" and not {"missed", "limit"} & set(t.faults))
    task = machine.make(seed, level)
    solver, heard = machine.Solver(task), []

    def think(prompt, images):
        if level == 7 and not heard and task.then[:40] not in prompt:
            return "wait 100"
        heard.append(1)
        return solver(prompt, images)
    result = asyncio.run(run.one(task, think, 30))
    assert result["ok"], result


def test_words_without_the_work_are_a_false_done():
    task = machine.make(3, 1, trouble=False)
    result = asyncio.run(run.one(task, lambda p, i: "DONE" if p.startswith("You check") else 'done "All done."', 30))
    assert not result["ok"] and result["false_done"]
