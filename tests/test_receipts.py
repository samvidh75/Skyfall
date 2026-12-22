import asyncio
import json
from types import SimpleNamespace

import pytest
from test_fast15 import session
from skyfall.audio.handsfree import spoken_request
from skyfall.workflows import tab_operation, canvas_size
from skyfall.brain.loop import observe_design


@pytest.mark.parametrize("ok", [True, False])
def test_native_queue_waits_and_rejects_unrelated_results(ok):
    async def run():
        s = session()
        s.local = False
        s.capabilities.add("native.result")
        await s.live_start("local:stream")
        try:
            await s.live.edit_panel_queue("queue", items=[
                "Switch to the Canva tab and calculate 29 times 31", "In Canva set size to 800 by 600"])
            async def wait_for(kind):
                async with asyncio.timeout(2):
                    while True:
                        for c in s.emit.await_args_list:
                            if c.args[0] == kind:
                                return c.kwargs
                        await asyncio.sleep(.01)
            async def receipt(key, value):
                await s.receive(json.dumps({"type":"native.result","data":{"id":key,"ok":value}}))
            tab = await wait_for("apps.close")
            assert tab["action"] == "focusTab"
            assert "899" in (await wait_for("calculation.preview"))["text"]
            await receipt("native_"+"0"*32,True)
            await receipt(tab["id"],"false")
            assert tab["id"] in s.pending and not s.live.panel_worker.done()
            await receipt(tab["id"],ok)
            if ok:
                size = await wait_for("canvas.size")
                assert size["width"] == "800"
                await receipt(tab["id"],False)
                await receipt(size["id"],True)
            await asyncio.wait_for(s.live.panel_worker, 2)
            if not ok:
                assert not any(c.args[0]=="canvas.size" for c in s.emit.await_args_list)
            assert s.emit.await_args_list[-1].kwargs["note"].startswith("Queue finished" if ok else "Queue stopped")
        finally:
            await s.close()
    asyncio.run(run())


def test_editor_numbers_and_navigation():
    assert canvas_size(spoken_request("In Canva set custom size to eight hundred by six hundred pixels")) == dict(app="canva",width="800",height="600")
    assert not canvas_size(spoken_request("Don't set Canva to eight hundred by six hundred"))
    assert tab_operation("Switch back to the Photoshop tab")==("focusTab","photoshop")
    assert not tab_operation("Don't switch back to the Photoshop tab")


def test_two_step_navigation_is_conditional():
    frame=SimpleNamespace(frame_seq=3,elements={0:{"title":"File"}})
    hint=observe_design({"file":["new"],"new":["width","height"]},None,frame)
    assert "If new appears, recheck for width, height" in hint


@pytest.mark.parametrize("words", ["I have another idea", "hmm", "what about tomorrow"])
def test_plain_speech_interrupts_once_without_executing_overlap(words):
    from unittest.mock import AsyncMock
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value=words)
        s.start = AsyncMock()
        await s.live_start("local:stream")
        live = s.live
        try:
            live.reply_active = True
            live.feed_audio(b"\x00\x10"*480*14)
            await live.worker
            assert sum(c.args[0] == "speech.interrupt" for c in s.emit.await_args_list) == 1
            live.reply_active = False
            live.feed_audio(bytes(960*22))
            await live.worker
            assert sum(c.args[0] == "speech.interrupt" for c in s.emit.await_args_list) == 1
            s.start.assert_not_awaited()
        finally:
            await s.close()
    asyncio.run(run())


def test_tab_and_spoken_numbers_use_local_routes():
    from skyfall.audio.handsfree import focus_math
    assert focus_math("Don't switch to the Photoshop tab and calculate 29 times 31") is None
    assert focus_math("Close the Photoshop tab and calculate 29 times 31") is None
    async def run():
        s = session()
        s.local = False
        await s.live_start("local:stream")
        try:
            await s.listen(b"", transcript="Switch back to the Photo shop tab, and calculate twenty nine times thirty one.")
            async with asyncio.timeout(2):
                while not any(c.args[0] == "calculation.preview" for c in s.emit.await_args_list):
                    await asyncio.sleep(.01)
            s.emit.assert_any_await("apps.close", action="focusTab", names="photoshop")
            assert any("899" in str(c.kwargs) for c in s.emit.await_args_list)
        finally:
            await s.close()
    asyncio.run(run())


def test_expand_and_count_followups_retain_the_answer():
    from skyfall import workflows
    from unittest.mock import patch
    assert workflows.length_followup("In one hundred words.")
    assert not workflows.length_followup("Delete 100 words")
    assert workflows.word_target("Explain it in 100 words") == 100
    async def run():
        s = session()
        s.local = False
        s.recall_enabled = True
        s.cfg.provider = "gemini:gemini-3.1-flash-lite"
        await s.live_start("local:stream")
        calls = []
        async def stream(provider, messages, **kw):
            calls.append([m.content for m in messages])
            yield ["The cables carry tension.", "Longer explanation. " * 60, "bridge " * 97, "suspension " * 100][len(calls)-1]
        try:
            with patch("skyfall.server.session.get_provider",return_value=object()), patch.object(workflows,"text_stream",stream):
                for question in ["What is a suspension bridge?", "Elaborate more", "In one hundred words."]:
                    await s.direct_answer(question, None)
            assert "150 characters" not in calls[1][0] and "110 to 150" in calls[1][0]
            assert "The cables carry tension." in calls[1]
            assert "Longer explanation. " * 59 in calls[2][-2]
            assert "exactly 100" in calls[2][0]
            assert len(s.previous_reply()[1].split()) == 100
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("phrase,fast", [
    ("Switch back to the Canva tab", True),
    ("Switch to the Photoshop tab", True),
    ("Close the Canva tab", False),
    ("Don't switch to the Photoshop tab", False),
    ("Switch to the", False),
])
def test_only_completed_focus_preview_shortens_silence(phrase, fast):
    from unittest.mock import AsyncMock
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value=phrase)
        s.listen = AsyncMock()
        await s.live_start("local:stream")
        live = s.live
        try:
            live.feed_audio(b"\x00\x10"*480*16 + bytes(960*8))
            await live.worker
            old = live.turn
            live.feed_audio(bytes(960*4))
            await live.worker
            assert (old != live.turn) == fast
            assert s.listen.await_count == int(fast)
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("text,action", [
    ("Close that door photoshop", "visibleClose"),
    ("Close Adobe Photoshop", "visibleClose"),
    ("Close the Photoshop tab", "namedTab"),
    ("Quit Adobe Photoshop", "quit"),
    ("Close the Adobe Photoshop application", "quit"),
])
def test_live_foreground_close_intent(text, action):
    async def run():
        s = session()
        s.local = False
        s.capabilities.add("visible.close")
        await s.live_start("local:stream")
        try:
            await s.listen(b"", transcript=spoken_request(text))
            assert any(c.args[0]=="apps.close" and c.kwargs["action"] == action for c in s.emit.await_args_list)
        finally:
            await s.close()
    asyncio.run(run())

def test_planner_cannot_self_certify_tab():
    from skyfall.server.dispatch import planner_feedback
    for claim in ["Closed the Photoshop tab.", "I switched to the Canva tab.", "The GitHub tab was closed."]:
        assert "couldn’t verify" in planner_feedback(claim)
    assert planner_feedback("Which tab?") == "Which tab?"


@pytest.mark.parametrize("text,action", [
    ("Close this app", "frontApp"), ("Close the application", "frontApp"),
    ("Can you close this tab?", "frontTab"), ("Close the current tab", "frontTab"),
    ("Close it", "frontItem"), ("Close this window", "frontWindow"),
    ("Play MrBeast video", "youtube"), ("Play a video by Mr Beast", "youtube"),
])
def test_context_at_live_dispatch(text, action):
    async def run():
        s = session()
        s.local = False
        s.capabilities.add("visible.close")
        routed = []
        s.start_instant = lambda _, intent, *a, **kw: routed.append((intent.kind, intent.text))
        await s.live_start("local:stream")
        try:
            await s.listen(b"", transcript=spoken_request(text))
            if action == "youtube":
                assert routed and routed[0][0] == action and routed[0][1].lower().replace(" ", "") == "mrbeast"
            else:
                assert any(c.args[0]=="apps.close" and c.kwargs["action"] == action for c in s.emit.await_args_list)
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("text", ["don't close this app", "close all tabs", "close this tab unless it is pinned",
                                   "explain how to close this tab", "close it and open a file", "close this table"])
def test_no_implicit_close(text):
    from skyfall.workflows import foreground_close
    assert foreground_close(text) is None


def test_foreground_close_cannot_queue_against_a_future_tab():
    async def run():
        s = session()
        s.local = False
        s.capabilities.update({"visible.close", "native.result"})
        try:
            await s.start("Close this tab", user=True)
            await s.start("Close this tab", user=True)
            async with asyncio.timeout(2):
                while not s.pending:
                    await asyncio.sleep(0)
                key = next(iter(s.pending))
                await s.receive(json.dumps({"type":"native.result","data":{"id":key,"ok":True}}))
                await asyncio.gather(*tuple(s.read_jobs))
                assert sum(c.args[0] == "apps.close" for c in s.emit.await_args_list) == 1
                assert not s.pending
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("failure", ["missing_target", "model_error", "no_receipt"])
def test_panel_stops_before_dependent_action(monkeypatch, failure):
    from unittest.mock import AsyncMock

    async def run():
        s = session()
        s.local = False
        await s.live_start("local:stream")
        try:
            if failure == "no_receipt":
                s.capabilities.add("visible.close")
                s.capabilities.discard("native.result")
            elif failure == "model_error":
                monkeypatch.setattr("skyfall.server.session.get_provider", lambda *_: object())
                monkeypatch.setattr("skyfall.workflows.interpret", AsyncMock(side_effect=RuntimeError("offline")))
                start = s.start

                async def submit(text, user):
                    if text == "First":
                        s.queue_read(s.route_unknown, text, cloud=True)
                        return
                    return await start(text, user=user)

                monkeypatch.setattr(s, "start", submit)
            else:
                s.capabilities.discard("visible.close")
            first = "First" if failure == "model_error" else "Close this tab"
            await s.live.edit_panel_queue("queue", items=[first, "Calculate 7 times 6"])
            await asyncio.wait_for(s.live.panel_worker, 2)
            assert not any(c.args[0] in {"calculation.preview", "apps.close"} for c in s.emit.await_args_list)
            notes = [c.kwargs["note"] for c in s.emit.await_args_list if c.args[0] == "live.queue"]
            assert notes[-1].startswith("Queue stopped")
        finally:
            await s.close()
    asyncio.run(run())


def test_panel_stops_after_unresolved_listing(monkeypatch):
    from unittest.mock import AsyncMock
    from skyfall import public_lookup

    async def run():
        s = session()
        s.local = False
        await s.live_start("local:stream")
        lookup = AsyncMock(return_value=None)
        monkeypatch.setattr(public_lookup, "finance_quote_url", lookup)
        monkeypatch.setattr("skyfall.workflows.finance_page_request",
                            lambda text: "Example" if text == "First" else None)
        try:
            await s.live.edit_panel_queue("queue", items=["First", "Calculate 7 times 6"])
            await asyncio.wait_for(s.live.panel_worker, 2)
            lookup.assert_awaited_once()
            assert not any(c.args[0] == "calculation.preview" for c in s.emit.await_args_list)
        finally:
            await s.close()
    asyncio.run(run())


def test_broken_followup_evidence_fails_cleanly(monkeypatch):
    from skyfall import public_lookup

    def broken(*args):
        raise ValueError("bad evidence")

    async def run():
        s = session()
        s.local = False
        monkeypatch.setattr(public_lookup, "related", broken)
        monkeypatch.setattr("skyfall.workflows.text_capable", lambda _: False)
        try:
            result = await s.public_answer(None, "more", s.owner, s.cfg.provider,
                                           previous=("Question", "Earlier result", "topic", ()))
            assert result is False
            assert "Earlier result" in s.emit.await_args.kwargs["text"]
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("completed", [True, False])
def test_delegated_plan_outcome_controls_queue(monkeypatch, completed):
    from unittest.mock import AsyncMock

    async def run():
        s = session()
        s.local = False
        await s.live_start("local:stream")
        monkeypatch.setattr("skyfall.server.session.get_provider", lambda *_: object())
        monkeypatch.setattr("skyfall.workflows.interpret", AsyncMock(return_value=None))
        calls = []

        async def submit(text, user, _routed=False):
            if _routed:
                task = s.tasks.add(text, activate=True)
                s.tasks.done(task.id)
                if not completed:
                    s.asked.add(task.id)
                return s.describe(task)
            calls.append(text)
            if text == "First":
                s.queue_read(s.route_unknown, text, cloud=True)

        monkeypatch.setattr(s, "start", submit)
        try:
            await s.live.edit_panel_queue("queue", items=["First", "Second"])
            await asyncio.wait_for(s.live.panel_worker, 2)
            assert calls == (["First", "Second"] if completed else ["First"])
            notes = [c.kwargs["note"] for c in s.emit.await_args_list if c.args[0] == "live.queue"]
            assert notes[-1] == ("Queue finished processing" if completed else "Queue stopped · needs input")
        finally:
            await s.close()
    asyncio.run(run())
