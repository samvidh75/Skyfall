"""Live vision: the screen as a feed during hands-free Live (live/eyes.py)."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from PIL import Image
from io import BytesIO
from test_fast15 import session

from skyfall import workflows
from skyfall.capture.ring import FrameRing
from skyfall.live.base import LiveEvent
from skyfall.live.eyes import PROMPT, Eyes
from skyfall.types import Frame


def frame(t, color="red"):
    out = BytesIO()
    Image.new("RGB", (64, 48), color).save(out, "JPEG")
    return Frame(out.getvalue(), 64, 48, t)


class Backend:
    """A realtime model that answers each question with the next reply."""

    max_fps = 50.0
    idle_s = 0.0

    def __init__(self, *replies, refuse=None):
        self.replies, self.refuse = list(replies), refuse
        self.frames, self.asked, self.closed = [], [], False
        self.tools = self.system = None
        self.q = asyncio.Queue()

    async def connect(self, system, tools):
        if self.refuse:
            raise RuntimeError(self.refuse)
        self.system, self.tools = system, tools

    async def send_frame(self, f, note=""):
        self.frames.append(f)
        return True

    async def send_audio(self, pcm, rate):
        raise AssertionError("the eyes never get audio")

    async def send_text(self, text):
        self.asked.append((text, len(self.frames)))
        reply = self.replies.pop(0) if self.replies else None
        if reply is not None:
            for word in reply:
                await self.q.put(LiveEvent("transcript_out", text=word))
            await self.q.put(LiveEvent("turn_complete"))

    async def events(self):
        while True:
            yield await self.q.get()

    async def close(self):
        self.closed = True


async def until(check, s=2.0):
    async with asyncio.timeout(s):
        while not check():
            await asyncio.sleep(0.01)


def watch(*backends, held=lambda f: False, **kw):
    ring, states, queue = FrameRing(), [], list(backends)

    async def state(name):
        states.append(name)

    eyes = Eyes(ring, lambda: [lambda: queue.pop(0) if len(queue) > 1 else queue[0]], held=held, on_state=state,
                retry_s=(0.01,), **kw)
    return eyes, ring, states


def test_the_feed_follows_the_screen_and_answers_from_it():
    async def run():
        b = Backend(["A cat ", "jumps."], ["LOOK"])
        eyes, ring, states = watch(b)
        assert not eyes.ready and await eyes.ask("x") is None
        eyes.start()
        ring.push(frame(1))
        await until(lambda: eyes.ready)
        ring.push(frame(2))  # the same picture: not sent again
        await asyncio.sleep(0.1)
        assert len(b.frames) == 1
        ring.push(frame(3, "blue"))
        await until(lambda: len(b.frames) == 2)
        assert await eyes.ask("What happens in the video?") == "A cat jumps."
        # The newest frame went in before the question.
        assert b.asked[0] == ("What happens in the video?", 3) and b.frames[-1].t == 3
        assert await eyes.ask("What does the small print say?") is None  # LOOK
        assert b.tools == () and b.system == PROMPT
        await eyes.close()
        assert b.closed and states == ["connecting", "watching", "off"] and not eyes.ready

    asyncio.run(run())


def test_a_restarted_capture_keeps_feeding():
    async def run():
        b = Backend()
        eyes, ring, _ = watch(b)
        eyes.start()
        ring.push(frame(1), seq=500)
        await until(lambda: len(b.frames) == 1)
        ring.push(frame(2, "blue"), seq=1)
        await until(lambda: len(b.frames) == 2)
        await eyes.close()

    asyncio.run(run())


def test_a_hidden_screen_is_never_sent_or_described():
    async def run():
        hidden = {"on": True}
        b = Backend(["secret"])
        eyes, ring, _ = watch(b, held=lambda f: hidden["on"])
        eyes.start()
        ring.push(frame(1))
        await asyncio.sleep(0.1)
        assert not b.frames and not eyes.ready
        hidden["on"] = False
        ring.push(frame(2, "blue"))
        await until(lambda: eyes.ready)
        hidden["on"] = True
        ring.push(frame(3, "green"))
        assert await eyes.ask("What is here?") is None
        assert len(b.frames) == 1 and not b.asked
        await eyes.close()

    asyncio.run(run())


def test_a_late_answer_never_reaches_the_next_question():
    async def run():
        slow, fresh = Backend(), Backend(["Second answer."])
        eyes, ring, _ = watch(slow, fresh)
        eyes.start()
        ring.push(frame(1))
        await until(lambda: eyes.ready)
        assert await eyes.ask("First?", timeout=0.2) is None
        await until(lambda: slow.closed and eyes.ready)
        await slow.q.put(LiveEvent("transcript_out", text="late"))
        assert await eyes.ask("Second?") == "Second answer."
        await eyes.close()

    asyncio.run(run())


def test_a_question_stopped_by_the_user_leaves_nothing_behind():
    async def run():
        slow, fresh = Backend(), Backend(["New."])
        eyes, ring, _ = watch(slow, fresh)
        eyes.start()
        ring.push(frame(1))
        await until(lambda: eyes.ready)
        job = asyncio.create_task(eyes.ask("Old?"))
        await until(lambda: slow.asked)
        job.cancel()
        await until(lambda: slow.closed and eyes.ready)
        assert await eyes.ask("New?") == "New."
        await eyes.close()

    asyncio.run(run())


def test_a_refused_connection_is_tried_again_and_a_drop_reconnects():
    async def run():
        first, second, third = Backend(refuse="429 quota"), Backend(), Backend(["Back."])
        eyes, ring, states = watch(first, second, third)
        eyes.start()
        ring.push(frame(1))
        await until(lambda: eyes.ready)
        assert "429" in eyes.error and "off" in states
        await second.q.put(LiveEvent("closed"))
        await until(lambda: second.closed and eyes.ready)
        assert await eyes.ask("Still there?") == "Back."
        await eyes.close()

    asyncio.run(run())


def test_unasked_words_are_dropped():
    async def run():
        b = Backend(["Yes."])
        eyes, ring, _ = watch(b)
        eyes.start()
        ring.push(frame(1))
        await until(lambda: eyes.ready)
        await b.q.put(LiveEvent("transcript_out", text="I notice something."))
        await b.q.put(LiveEvent("turn_complete"))
        await asyncio.sleep(0.02)
        assert await eyes.ask("Is it red?") == "Yes."
        await eyes.close()

    asyncio.run(run())


# ------------------------------------------------------------- in a session
class Ready:
    ready, error = True, ""

    def __init__(self, *answers):
        self.answers, self.asked, self.closed = list(answers), [], False

    async def ask(self, question, timeout=9.0):
        self.asked.append(question)
        return self.answers.pop(0)

    async def close(self):
        self.closed = True


def live(vision=True, provider="gemini:gemini-3.1-flash-lite", key="k", start="local:stream"):
    s = session()
    s.local = False
    s.cfg.provider = provider
    s.cfg.api_key = lambda vendor: key
    made = []

    def make(spec, cfg, **kw):
        made.append((spec, kw))
        return Backend()

    async def run():
        with pytest.MonkeyPatch.context() as m:
            m.setattr("skyfall.live.make_backend", make)
            await s.live_start(start, vision=vision)
            opened = s.eyes is not None
            await asyncio.sleep(0.02)
            await s.close()
            return opened, made, s.eyes

    return asyncio.run(run())


def test_live_streams_the_screen_only_to_the_planners_company():
    opened, made, after = live()
    assert opened and after is None  # and Live off ends it
    assert made[0] == ("gemini-live:gemini-live-1", {"media_resolution": "MEDIA_RESOLUTION_MEDIUM"})
    assert not live(vision=False)[0]
    assert not live(provider="openai:gpt-6-luna")[0]
    assert not live(key=None)[0]
    assert not live(start="local:wake")[0]  # nothing before the wake word


def test_switching_to_another_company_stops_the_stream():
    async def run():
        s = session()
        s.local = False
        s.cfg.provider, s.cfg.api_key = "gemini:gemini-3.1-flash-lite", lambda vendor: "k"
        b = Backend()
        with pytest.MonkeyPatch.context() as m:
            m.setattr("skyfall.live.make_backend", lambda *a, **k: b)
            await s.live_start("local:stream", vision=True)
            s.ring.push(frame(1))
            await until(lambda: len(b.frames) == 1)
            s.cfg.provider = "openai:gpt-6-luna"
            s.ring.push(frame(2, "blue"))
            await asyncio.sleep(0.1)
            assert len(b.frames) == 1 and not s.eyes.ready
            await s.live_stop()
            assert b.closed and s.eyes is None
        await s.close()

    asyncio.run(run())


def asked(text, *answers, state=None):
    async def run():
        s = session()
        s.local = False
        s.recall_enabled = True
        s.eyes = eyes = Ready(*answers)
        s.state = state or {"frontmost_app": "Google Chrome", "frontmost_bundle": "com.google.Chrome"}
        real, again = s.start, []

        async def start(text, **kw):
            if kw.get("_look"):
                again.append((text, kw))
                return "looked"
            return await real(text, **kw)

        s.start = start
        await start(text, user=True)
        await asyncio.gather(*s.read_jobs)
        shown = [c.kwargs["text"] for c in s.emit.await_args_list if c.args[0] == "answer.preview"]
        turn = s.visual_turn
        await s.close()
        return eyes.asked, shown, again, turn

    return asyncio.run(run())


def test_a_screen_question_is_answered_from_the_feed():
    questions, shown, again, turn = asked("What is happening in this video?", "A goal is scored.")
    assert "What is happening in this video?" in questions[0] and shown == ["A goal is scored."] and not again
    assert turn is not None  # "what about now" continues it


def test_a_picture_is_used_when_the_feed_cannot_answer():
    questions, shown, again, _ = asked("What does this error say?", None)
    assert len(questions) == 1 and not shown
    assert again[0][0] == "What does this error say?" and again[0][1]["_observe"] is True


def test_actions_never_go_to_the_eyes():
    async def run():
        s = session()
        s.local = False
        s.eyes = eyes = Ready("x")
        s.capabilities.add("visible.close")
        s.native_action = AsyncMock()
        await s.start("Close the current tab", user=True)
        await s.close()
        return eyes.asked, s.native_action.await_args.kwargs

    questions, action = asyncio.run(run())
    assert not questions and action == {"action": "frontTab", "names": "foreground"}


@pytest.mark.parametrize(
    "said, title, action, note",
    [("switch to the cooking tab", "Best pasta recipes", "focusTab", False), ("close the cooking tab", "Best pasta recipes", "focusTab", True)],
)
def test_a_tab_described_in_other_words_is_found_but_not_closed(said, title, action, note):
    async def run():
        s = session()
        s.local = False
        s.eyes = Ready(title)
        calls = []

        async def native(kind, **data):
            calls.append(data)
            job = asyncio.get_running_loop().create_future()
            job.set_result(len(calls) > 1)
            return job

        s.native_action = native
        await s.start(said, user=True)
        await asyncio.gather(*s.read_jobs)
        shown = [c.kwargs["text"] for c in s.emit.await_args_list if c.args[0] == "answer.preview"]
        await s.close()
        return calls, shown

    calls, shown = asyncio.run(run())
    assert calls[0]["names"] == "cooking" and calls[1] == {"action": action, "names": title.lower()}
    assert bool(shown) is note


@pytest.mark.parametrize("text", ["What is happening in this video", "Who is speaking in the clip", "What does this link do"])
def test_video_questions_are_about_the_screen(text):
    assert workflows.observe_only(text)


@pytest.mark.parametrize("text", ["How are jumps made in the video game Celeste", "Who works in the video industry"])
def test_other_video_questions_are_not(text):
    assert not workflows.observe_only(text)
