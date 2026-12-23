"""Live listens until the user is done: pauses inside a request do not cut it,
and a long request is never thrown away."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from skyfall import workflows
from skyfall.audio import handsfree as hf
from skyfall.server.session import CONTINUE
from skyfall.spoken import several
from test_fast15 import session

LOUD, SOFT = b"\x00\x08" * 480, b"\x01\x00" * 480  # 20 ms each


async def heard(chunks, text):
    """The final requests Live made out of `chunks`."""
    s = session()
    s.local = False
    s.transcribe = AsyncMock(return_value=text)
    await s.live_start("local:stream")
    live, finals, submit = s.live, [], s.live.submit
    def note(final, preview=False):
        if final:
            finals.append(len(live.parts))
        submit(final, preview=preview)
    live.submit = note
    for chunk, n in chunks:
        for _ in range(n):
            live.feed_audio(chunk)
        for _ in range(20):  # the words of the pause are decoded meanwhile
            await asyncio.sleep(0)
    said = [c.kwargs.get("message", "") for c in s.emit.await_args_list]
    await s.live_stop()
    await s.close()
    return finals, said


def test_a_pause_to_think_does_not_end_the_request():
    finals, _ = asyncio.run(heard([(LOUD, 60), (SOFT, 45), (LOUD, 60), (SOFT, 140)], "find me a good laptop for my son"))
    assert len(finals) == 1 and finals[0] > 160


def test_a_long_request_is_kept_whole():
    finals, _ = asyncio.run(heard([(LOUD, 3000), (SOFT, 140)], "a long story about my day"))  # one minute
    assert len(finals) == 1 and finals[0] > 3000


def test_past_the_limit_what_was_said_is_still_used():
    finals, said = asyncio.run(heard([(LOUD, hf.LONGEST + 50)], "a very long story"))
    assert len(finals) == 1 and finals[0] == hf.LONGEST
    assert any("two minutes" in m for m in said)


@pytest.mark.parametrize("text", ["why aren't you playing it", "nothing happened", "you didn't open it", "it didn't work"])
def test_a_complaint_continues_the_last_task(text):
    assert CONTINUE.fullmatch(text)


@pytest.mark.parametrize("text", ["why is the sky blue", "why do you play music", "it did not work out for them"])
def test_other_questions_do_not(text):
    assert not CONTINUE.fullmatch(text)


def test_refusals_the_user_got_are_recognised():
    assert workflows.blind("I cannot close browser tabs or control your desktop applications.")
    assert workflows.blind("I am a text-based assistant and do not have the capability to play games.")
    assert not workflows.blind("Penguins cannot fly because their wings are flippers.")


def test_closing_this_tab_happens_before_another_opens():
    assert several("open Photoshop and close this tab") == ["close this tab", "open Photoshop"]
