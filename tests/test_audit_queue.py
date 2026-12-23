import asyncio
from unittest.mock import AsyncMock

import pytest

from test_fast15 import session


def test_enqueue_during_last_status_write_runs_without_a_third_submission():
    async def run():
        s = session()
        s.start = AsyncMock(return_value=None)
        await s.live_start("local:stream")
        live = s.live
        finishing = asyncio.Event()
        release = asyncio.Event()

        async def write(kind, **fields):
            if kind == "live.queue" and fields.get("note") == "Queue finished processing":
                finishing.set()
                await release.wait()

        s.emit = write
        try:
            await live.edit_panel_queue("queue", items=["First"])
            first = live.panel_worker
            await asyncio.wait_for(finishing.wait(), 1)
            await live.edit_panel_queue("queue", items=["Second"])
            release.set()
            await first
            if live.panel_worker:
                await asyncio.wait_for(live.panel_worker, 1)
            assert [c.args[0] for c in s.start.await_args_list] == ["First", "Second"]
        finally:
            release.set()
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("spoken,expected", [
    ("Say that again", "say that again"),
    ("Repeat that", "repeat that"),
    ("I need you to explain rainbows", "explain rainbows"),
    ("I want you to quit Calculator", "quit calculator"),
    ("I would like you to summarize this", "summarize this"),
    ("I want you to not quit Calculator", None),
    ("Say hello to my friend", None),
])
def test_voice_routing(spoken, expected):
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value=spoken)
        s.start = AsyncMock()
        await s.live_start("local:stream")
        try:
            s.live.feed_audio(b"\x00\x08" * 480 * 15 + bytes(960 * 80))
            await s.live.worker
            assert [c.args[0].lower() for c in s.start.await_args_list] == ([expected] if expected else [])
        finally:
            await s.close()
    asyncio.run(run())


def test_local_queue_does_not_start_next_action_after_read_failure(monkeypatch):
    async def run():
        s = session()
        s.local = True
        answers = AsyncMock(side_effect=RuntimeError("failed"))
        monkeypatch.setattr("skyfall.skills_local.answers", answers)
        await s.live_start("local:stream")
        try:
            await s.live.edit_panel_queue("queue", items=["Calculate 5 times 7", "Calculate 4 plus 8"])
            await asyncio.wait_for(s.live.panel_worker, 2)
            answers.assert_awaited_once()
            assert any(c.args[0] == "live.queue" and c.kwargs["note"].startswith("Queue stopped")
                       for c in s.emit.await_args_list)
        finally:
            await s.close()
    asyncio.run(run())


def test_screenshot_needs_the_desktop():
    from skyfall.workflows import needs_desktop
    assert needs_desktop("take a screenshot of just the board")
    assert not needs_desktop("explain how to take a screenshot")


def test_bad_lesson_does_not_erase_all_valid_routes(tmp_path):
    import sqlite3
    from skyfall.tool_learning import database, load, save_verified
    from types import SimpleNamespace
    save_verified(tmp_path, "scope", {"file": ["new"], "edit": ["text"]},
                  SimpleNamespace(status="done", commands=1, verified_p=.9))
    with sqlite3.connect(database(tmp_path)) as db:
        db.execute("UPDATE routes SET children='[' WHERE control='file'")
    assert load(tmp_path, "scope") == {"edit": ["text"]}
