import pytest
from skyfall.audio.refine import refine, reconcile, number


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Um, please open Calculatr", "open Calculator"),
        ("Could you open, uh, open Chrome", "open Chrome"),
        ("Calculate one hundred and twenty-five times twenty four.", "Calculate 125 times 24"),
        ("What is ninety-one minus sixteen?", "What is 91 minus 16"),
        ("Actually, open Chess instead of Stickies.", "Actually, open Chess."),
        ("Play Sammy Rainers India's got latent on YouTube.", "Play Samay Raina’s India’s Got Latent on YouTube."),
        ("Open Sticky", "Open Stickies"),
    ],
)
def test_correction(raw, expected):
    assert refine(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "Please don't open Calculatr",
        "Never open Calculatr",
        "Please send 44",
        "Please delete Calendar",
        "Type please open Calculatr",
        "Open https://example.com",
        "Play Summer Rain on YouTube",
        "What is one two plus seven",
        "I think I saw something",
        "Actually open Chess instead of Chess",
        "Open Calculatr and delete Photos",
        "Please write open open",
    ],
)
def test_unchanged(raw):
    assert refine(raw) == raw


@pytest.mark.parametrize(
    "raw", ["twenty zero", "one two", "one hundred and", "eleven hundred", "two thousand and", "two five six"]
)
def test_numeric_fragments(raw):
    assert number(raw) is None


def test_conflicting_decodes():
    assert not reconcile("Open Clock", "Don't open Clock")
    assert not reconcile("Open Clock", "Open Notes")
    assert not reconcile("Search YouTube for episode 3", "Search YouTube for episode 4")
    assert not reconcile("Actually, open chat instead of sticky", "Actually, open chess instead of sticky")
    assert reconcile("Open Calndar and Music", "Open Calendar and Music") == "Open Calendar and Music"
    assert reconcile("Type fifty and stop", "Type 50") == "Type fifty and stop"


def test_group():
    assert refine("Open Calendar and Note.") == "Open Calendar and Notes."
    assert refine("Open Map and Weather in the background.") == "Open Maps and Weather in the background."
    assert refine("Open Note") == "Open Note"


def test_unclear_never_executes_or_retries(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from skyfall.audio.refine import UnclearSpeech
    from skyfall.server import session
    from skyfall.config import Config

    async def run():
        s = session.Session(Config(stt="parakeet:v3"))
        s.emit = AsyncMock()
        s.start = AsyncMock()
        speech = AsyncMock()
        speech.transcribe.side_effect = UnclearSpeech()
        monkeypatch.setattr(session, "make_stt", lambda *args: speech)
        await s.listen(b"\x20\x10" * 24000)
        speech.transcribe.assert_awaited_once()
        s.start.assert_not_awaited()
        s.emit.assert_awaited_once_with("error", code="audio", message="Unclear speech. Please repeat.")
        await s.close()

    asyncio.run(run())


def test_uncertain_noisy_digits(monkeypatch):
    from skyfall.audio import local_speech, clarity, refine as review

    class Primary:
        spec = "parakeet:v3"

        def transcribe(self, *args, enhance=True):
            return "Calculate 73 plus 9" if enhance else "Calculate 72 plus 9"

    class Blank:
        def transcribe(self, *args):
            return ""

    monkeypatch.setattr(local_speech, "_model", Primary())
    monkeypatch.setattr(local_speech, "_reviewer", Blank())
    monkeypatch.setattr(local_speech, "installed", lambda _: True)
    monkeypatch.setattr(clarity, "noisy", lambda *_: True)
    with pytest.raises(review.UnclearSpeech):
        local_speech._run("parakeet:v3", b"clip", 24000, "en")


def test_complete_thousands():
    assert number("two thousand") == 2000
