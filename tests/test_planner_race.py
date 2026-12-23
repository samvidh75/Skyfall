"""A slow or busy planner model never holds a turn up alone."""
import asyncio
import time

import pytest

from skyfall.providers import gemini
from skyfall.providers.base import ProviderError

URL = "https://generativelanguage.googleapis.com/v1beta"
A, B = gemini.LITE


def run(monkeypatch, plan):
    asked = []

    async def stream(self, messages, *, images=(), tools=(), max_tokens=800):
        asked.append(self.model)
        wait, reply = plan[self.model]
        await asyncio.sleep(wait)
        if isinstance(reply, Exception):
            raise reply
        for piece in reply:
            yield piece

    monkeypatch.setattr(gemini, "RACE_S", 0.05)
    monkeypatch.setattr(gemini.GeminiProvider, "stream", stream)
    monkeypatch.setattr(gemini.GeminiProvider, "ready_in", lambda self: 0)

    async def go():
        return "".join([p async for p in gemini.GeminiProvider(A, "k", URL).planned([])])

    began = time.monotonic()
    return asyncio.run(go()), asked, time.monotonic() - began


def test_a_quick_model_is_asked_alone(monkeypatch):
    assert run(monkeypatch, {A: (0, ["cl", "ick"]), B: (0, ["no"])})[:2] == ("click", [A])


def test_a_slow_one_is_overtaken_and_never_mixed(monkeypatch):
    text, asked, took = run(monkeypatch, {A: (2, ["late"]), B: (0, ["do", "ne"])})
    assert text == "done" and asked == [A, B] and took < 1


def test_the_first_may_still_win(monkeypatch):
    assert run(monkeypatch, {A: (0.1, ["mine"]), B: (1, ["other"])})[0] == "mine"


def test_a_busy_model_is_replaced_at_once(monkeypatch):
    assert run(monkeypatch, {A: (0, ProviderError("busy", status=503)), B: (0, ["ok"])})[0] == "ok"


def test_a_bad_key_is_not_tried_twice(monkeypatch):
    with pytest.raises(ProviderError):
        run(monkeypatch, {A: (0, ProviderError("key", status=403)), B: (0, ["ok"])})


def test_both_failing_says_why(monkeypatch):
    with pytest.raises(ProviderError):
        run(monkeypatch, {A: (0, ProviderError("busy", status=503)), B: (0, ProviderError("busy", status=503))})
