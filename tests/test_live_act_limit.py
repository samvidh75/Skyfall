"""A Live act call over the line limit is refused whole: it never runs a prefix
and then reports success. Contributed by jiangjiangshishi123 (public #1118)."""

import asyncio
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from skyfall.capture.ring import FrameRing
from skyfall.clock import SessionClock
from skyfall.live.agent import ACT_LINE_LIMIT, TOOLS, LiveAgent
from skyfall.live.base import LiveEvent
from skyfall.live.fake import FakeLiveBackend


def recording_agent():
    """An agent whose session records every line sent and every turn taken."""
    act = AsyncMock(return_value=["press tab (ok)"])
    turns: list[str] = []

    @contextmanager
    def live_turn():
        turns.append("taken")
        yield True

    session = SimpleNamespace(ring=FrameRing(), clock=SessionClock(), live_act=act, live_turn=live_turn)
    agent = LiveAgent(session, FakeLiveBackend(), None, None)
    resolve = AsyncMock(side_effect=lambda line: (line, None))
    agent._resolve_line = resolve
    return agent, act, turns, resolve


def test_the_limit_is_twelve_and_the_model_is_told():
    assert ACT_LINE_LIMIT == 12
    act = next(t for t in TOOLS if t.name == "act")
    assert f"at most {ACT_LINE_LIMIT}" in act.parameters["properties"]["lines"]["description"]


@pytest.mark.parametrize("multiline", [False, True])
@pytest.mark.parametrize("count", [13, 20])
def test_oversized_act_is_refused_before_any_line_is_sent(count, multiline):
    # Condition 1: no turn taken, no target looked up, nothing reaches the screen.
    agent, act, turns, resolve = recording_agent()
    lines = ["press tab"] * count
    result = asyncio.run(agent.tool_act("\n\n".join(lines) if multiline else lines))
    assert result["ok"] is False and result["done"] == []
    assert turns == []
    resolve.assert_not_awaited()
    act.assert_not_awaited()


@pytest.mark.parametrize("count", [13, 20])
def test_oversized_act_refusal_says_how_many_lines_are_allowed(count):
    # Condition 2: the refusal names the limit, not the size of the request.
    agent, _act, _turns, _resolve = recording_agent()
    result = asyncio.run(agent.tool_act(["press tab"] * count))
    assert result["error"] == f"act accepts at most {ACT_LINE_LIMIT} lines. No lines ran."
    assert str(count) not in result["error"]


@pytest.mark.parametrize("multiline", [False, True])
def test_a_batch_at_the_limit_runs_every_line(multiline):
    agent, act, turns, _resolve = recording_agent()
    lines = ["press tab"] * ACT_LINE_LIMIT
    result = asyncio.run(agent.tool_act("\n\n".join(lines) if multiline else lines))
    assert result == {"ok": True, "done": ["press tab (ok)"] * ACT_LINE_LIMIT}
    assert act.await_count == ACT_LINE_LIMIT
    assert turns == ["taken"]


def test_redelivered_oversized_call_never_runs_a_prefix():
    async def run():
        agent, act, turns, _resolve = recording_agent()
        event = LiveEvent("tool_call", name="act", call_id="a", args={"lines": ["press tab"] * 13})
        await agent._on_event(event)
        await asyncio.gather(*list(agent.tasks))
        await agent._on_event(event)
        await asyncio.gather(*list(agent.tasks))
        first, retry = agent.backend.results
        assert first == retry and not first[1]["ok"] and first[1]["done"] == []
        act.assert_not_awaited()
        assert turns == []
        corrected = await agent.tool_act(["press tab"])
        assert corrected["ok"]
        act.assert_awaited_once_with(["press tab"])

    asyncio.run(run())


def test_waiting_for_a_reply_does_not_extend_the_checked_batch():
    agent, act, _turns, _resolve = recording_agent()
    lines = ["press tab"] * ACT_LINE_LIMIT

    async def acknowledge(_):
        lines.append("press right")
        return ["press tab (ok)"]

    act.side_effect = acknowledge
    reply = asyncio.run(agent.tool_act(lines))
    assert reply["ok"] and len(reply["done"]) == act.await_count == ACT_LINE_LIMIT


def test_act_verifies_only_a_fresh_frame_and_reports_what_already_ran():
    async def run():
        agent, act, _, _ = recording_agent()
        old = SimpleNamespace(t=-1)
        fresh = SimpleNamespace(t=100)
        wait_for = AsyncMock(side_effect=[None, fresh])
        agent.s.ring = SimpleNamespace(newest=lambda: old, wait_for=wait_for)
        decide = AsyncMock(return_value=[SimpleNamespace(probability=0.96)])
        agent.decider = SimpleNamespace(decide=decide)

        result = await agent.tool_act(["press tab"], verify="Is the next field focused?")
        assert result["done"] == ["press tab (ok)"]
        assert result["ok"] and not result["verification"]["ok"]
        decide.assert_not_awaited()
        predicate = wait_for.await_args.args[0]
        assert not predicate(old) and predicate(fresh)

        checked = await agent.tool_check("Is the next field focused?")
        assert checked["answer"] == "yes"
        assert decide.await_args.kwargs["images"] == [fresh]
        act.assert_awaited_once()

    asyncio.run(run())


def test_offline_verifier_sends_the_frame_without_claiming_success():
    async def run():
        agent, _, _, _ = recording_agent()
        frame = SimpleNamespace(t=1)
        agent.s.ring = SimpleNamespace(newest=lambda: frame)
        agent.decider = SimpleNamespace(name="local", decide=AsyncMock())
        agent._share_verification_frame = AsyncMock(return_value=True)

        result = await agent.tool_check("Is the menu open?")
        assert not result["ok"] and "inspect the latest frame" in result["error"]
        agent._share_verification_frame.assert_awaited_once_with(frame)
        agent.decider.decide.assert_not_awaited()

    asyncio.run(run())


def test_equivocal_verification_cannot_be_reported_as_confirmed():
    agent, _, _, _ = recording_agent()
    agent.s.ring = SimpleNamespace(newest=lambda: SimpleNamespace(t=1))
    agent.decider = SimpleNamespace(decide=AsyncMock(return_value=[SimpleNamespace(probability=0.51)]))

    result = asyncio.run(agent.tool_check("Did the intended app open?"))
    assert result == {"ok": False, "answer": "uncertain", "probability": 0.51}


def test_dry_run_reports_simulation_without_claiming_an_observed_outcome():
    agent, act, _, _ = recording_agent()
    act.return_value = ["press tab (ok, simulated)"]
    check = AsyncMock()
    agent.tool_check = check

    result = asyncio.run(agent.tool_act(["press tab"], verify="Did focus move?"))
    assert result["simulated"] is True
    check.assert_not_awaited()


def test_delegated_queue_stops_on_unverified_result():
    async def run():
        agent, _, _, _ = recording_agent()
        session = agent.s
        session.emit = AsyncMock()
        session.mode = "background"
        session.tasks = SimpleNamespace(get=lambda task_id: task_id)
        session.describe_mcp = lambda task: {"outcome": "needs_input", "state": "done"}
        release = asyncio.Event()

        async def start(text, user):
            assert not user
            session.job = asyncio.create_task(release.wait())
            return {"task_id": 1, "state": "active"}

        session.start = AsyncMock(side_effect=start)
        result = await agent.tool_task("queue", items=["Inspect the document", "Save the result"])
        assert result["ok"] and result["pending"] == 1
        worker = agent._task_queue
        release.set()
        await worker
        session.start.assert_awaited_once()
        assert agent.pending_jobs == []
        session.emit.assert_any_await(
            "answer.preview", text="Queue stopped: needs input · Inspect the document",
        )

    asyncio.run(run())
