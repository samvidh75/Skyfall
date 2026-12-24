"""`./practice --score`: the limit is "not tested", and a stopped run goes on."""

import brain_host
import pytest
from practice import machine, real


@pytest.fixture(autouse=True)
def host(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")


def tasks():
    return [dict(level=1, seed=9001, said=[machine.make(9001, 1).want]), dict(level=1, seed=9002, said=[machine.make(9002, 1).want])]


def test_a_refused_task_is_not_tested_and_is_done_later(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(real, "chosen", lambda each: tasks())
    monkeypatch.setattr(real, "print", lambda *a, **k: None, raising=False)

    async def limit(prompt, images):
        return 429, {"message": "the day's limit"}

    assert real.main(limit, "m", 1, 0, tmp_path) == "" and not list(tmp_path.glob("1-*.json"))
    asked = []

    async def nothing_done(prompt, images):
        asked.append(prompt)
        return 'done "It is done."'

    page = real.main(nothing_done, "m", 1, 0, tmp_path)
    assert "2 hidden tasks tested, 0 not tested" in page and "real Gemini" in page and "Stand-in" not in page
    assert "| **All** | **2** | **0 (0%)**" in page
    n = len(asked)
    real.main(nothing_done, "m", 1, 0, tmp_path)
    assert len(asked) == n  # kept, not asked again


def test_the_earlier_conversation_reaches_the_model():
    import asyncio

    from practice.run import one

    task = machine.make(9112, 5)
    assert task.talk
    seen = []

    def think(prompt, images):
        seen.append(prompt)
        return 'done "Nothing."'

    asyncio.run(one(task, think, 20))
    assert task.talk[0][0][:30] in seen[0]


def test_a_second_confirm_for_another_change_goes_through():
    import asyncio

    from practice.run import one

    task = machine.make(8805, 8)  # two items of one app, each change with its own Confirm
    out = asyncio.run(one(task, machine.Solver(task), 40))
    assert out["ok"] and sum(x.startswith("press") for x in out["trail"]) >= 7
