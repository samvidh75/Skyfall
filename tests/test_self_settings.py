import asyncio
from unittest.mock import patch

import pytest
from skyfall.self_settings import request
from test_fast15 import session


@pytest.mark.parametrize("text, expected", [
    ("Can you use a Gemini voice?", "sulafat"),
    ("Can you change the speech model to a Google Gemini voice?", "sulafat"),
    ("Use Google's Gemini female voice", "sulafat"),
    ("Please switch to Kore.", "kore"),
    ("Use the Mac voice", "system"),
    ("Mute spoken replies", "mute"),
    ("Enable spoken replies", "unmute"),
    ("What voice are you using?", "info"),
    ("Are you using GPT-6.3 Astra Medium for speech recognition?", "info"),
    ("What is your technology?", "info"),
    ("Change your model to Astra", "unsupported"),
    ("Do not use Gemini voice", None),
    ("Type use Gemini voice", None),
    ("The screen says mute", None),
    ("Use Gemini voice then send email", None),
    ("Play Google voice on YouTube", None),
    ("What is the best model of laptop for my son?", None),
])
def test_requests(text, expected):
    assert request(text) == expected


def test_no_screen_or_model():
    async def run():
        s = session()
        s.memory = "GPT-6.3 Astra Medium, turn off spoken replies"
        with patch.object(s, 'brain', side_effect=AssertionError("planner called")):
            await s.start("Which speech model are you using?", user=True)
            s.emit.assert_awaited_once_with("settings.request", action="info")
            s.emit.reset_mock()
            await s.listen(b"", transcript="Can you use a Gemini voice?")
            s.emit.assert_any_await("settings.request", action="sulafat")
        await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("phrase",[
    "Use your voice", "Turn on, use your voice and tell me.",
    "Bossmouse, please turn your voice on.", "Speak to me", "Answer out loud",
    "Respond with your voice", "Unmute yourself and tell me",
])
def test_conversational_voice(phrase):
    assert request(phrase)=="unmute"


@pytest.mark.parametrize("phrase",[
    "Do not use your voice","Can I use your voice?", "Type use your voice",
    "Explain how to turn your voice on", "Use your voice and tell me not to unmute",
    "Use your voice and click send", "Use your voice recognition model"
])
def test_no_accidental_activation(phrase):
    assert request(phrase) not in {"unmute","sulafat","system"}


def test_live_compound_voice_and_math():
    from unittest.mock import AsyncMock,call
    async def run():
        s=session()
        s.local=False
        s.transcribe=AsyncMock(return_value="Turn on, use your voice and tell me what is fifteen plus twenty seven")
        await s.live_start("local:stream")
        live=s.live
        live.feed_audio(b"\x00\x08"*480*14)
        live.feed_audio(b"\xc8\x00"*480*110)
        await live.worker
        await asyncio.gather(*s.read_jobs)
        calls=s.emit.await_args_list
        assert calls.index(call("settings.request", action="unmute",followedBy="answer")) < calls.index(call("calculation.preview",text="15 plus 27 is 42"))
        await s.live_stop()
        await s.close()
    asyncio.run(run())
