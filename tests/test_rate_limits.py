"""Rate limits (providers/limits.py): a 429 delays a task, it does not end it.

Offline: a fake clock, fake providers and mock HTTP replies.
"""

import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from skyfall import workflows
from skyfall.brain.budget import RunBudget
from skyfall.decide.fake import FakeDecider
from skyfall.providers import _http
from skyfall.providers import gemini as g
from skyfall.providers.base import ProviderError, next_step
from skyfall.providers.limits import GEMINI, Limits, Quota, parse, parse_body, until_reset, wait_for
from test_brain import _clicks, _live
from test_unreadable_reply_retry import Planner

GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
LITE, OTHER = "gemini-3.1-flash-lite", "gemini-3.5-flash-lite"


def body(delay="31s", quota="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", value="15"):
    return {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "You exceeded your current quota",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [{"quotaId": quota, "quotaValue": value}],
                },
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
            ],
        }
    }


@pytest.fixture(autouse=True)
def never_busy(monkeypatch):
    monkeypatch.setattr(g.GeminiProvider, "_busy_until", {})


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def limited(retry_after=None, **kw):
    return ProviderError("HTTP 429 from api.example.com: rate limited", status=429, retry_after=retry_after, **kw)


# ------------------------------------------------------------- reading a 429
def test_the_wait_and_the_limit_are_read_from_the_body():
    assert parse_body(json.dumps(body()).encode()) == Quota(31.0, False, 15)
    assert parse(body("1.5s")["error"]).retry_after == 1.5
    assert parse(body(quota="GenerateRequestsPerDayPerProjectPerModel-FreeTier")["error"]).daily
    # A token limit is not a request limit.
    assert parse(body(quota="GenerateContentInputTokensPerModelPerMinute-FreeTier")["error"]).per_minute is None


@pytest.mark.parametrize(
    "raw",
    [b"", b"null", b"[]", b"3", b"{}", b'{"error": 1}', b'{"error": {"details": [1, {"violations": [2], "retryDelay": "soon"}]}}'],
)
def test_a_bare_or_broken_body_says_nothing(raw):
    assert parse_body(raw) == Quota()


def test_the_daily_quota_resets_at_midnight_pacific():
    pytest.importorskip("zoneinfo")
    assert until_reset(datetime(2026, 12, 22, 7, 0, tzinfo=timezone.utc)) == 3600  # 23:00 in winter
    assert until_reset(datetime(2026, 7, 1, 6, 0, tzinfo=timezone.utc)) == 3600  # 23:00 in summer


def test_waits_grow_and_a_long_one_is_not_worth_it():
    assert [wait_for(n, None) for n in range(6)] == [1, 5, 15, 30, 60, None]
    assert wait_for(0, 31) == 31 and wait_for(0, 3600) is None


def test_http_errors_carry_what_the_body_said():
    def handler(request):
        return httpx.Response(429, headers={"retry-after": "2"}, json=body())

    async def go():
        _http._clients.clear()
        c = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        _http._clients["https://x.example"] = (asyncio.get_running_loop(), c)
        try:
            with pytest.raises(ProviderError) as e:
                async for _ in _http.sse_json("https://x.example/v1", headers={}, payload={}):
                    pass
        finally:
            await c.aclose()
            _http._clients.clear()
        return e.value

    e = asyncio.run(go())
    assert (e.status, e.retry_after, e.per_minute, e.daily) == (429, 31, 15, False)
    assert "Try again in 31 s" in next_step(e)
    assert "midnight Pacific" in next_step(limited(daily=True))


# ------------------------------------------------------------------- pacing
def test_requests_are_spaced_to_the_limit_the_server_named():
    clock = Clock()
    limits = Limits(clock)
    for _ in range(3):
        limits.sent("m")
        clock.t += 1
    limits.refused("m", Quota(5.0, per_minute=3))
    assert limits.ready_in("m") == 57  # the first of the three leaves the minute then, not after 5 s
    assert limits.ready_in("other") == 0
    clock.t += 57
    assert limits.ready_in("m") == 0
    limits.sent("m")
    assert limits.ready_in("m") == pytest.approx(1)


def test_an_unnamed_limit_is_guessed_and_forgotten():
    clock = Clock()
    limits = Limits(clock)
    for _ in range(4):
        limits.sent("m")
    limits.refused("m", Quota())
    assert limits.ready_in("m") == 60  # three went through
    clock.t += 601
    for _ in range(10):
        limits.sent("m")
    assert limits.ready_in("m") == 0


def test_a_named_wait_is_not_stretched_by_a_guess():
    clock = Clock()
    limits = Limits(clock)
    for _ in range(6):
        limits.sent("m")
        clock.t += 2
    limits.refused("m", Quota(1.5))  # perhaps a token limit: requests are not the problem
    assert limits.ready_in("m") == 1.5
    clock.t += 1.5
    limits.sent("m")
    assert limits.ready_in("m") == 0


def test_a_model_that_names_no_wait_rests_longer_each_time():
    clock = Clock()
    limits = Limits(clock)
    rests = []
    for _ in range(5):
        limits.refused("m", Quota())
        rests.append(limits.ready_in("m"))
        clock.t += rests[-1]
    assert rests == [8, 16, 32, 60, 60]
    limits.answered("m")
    limits.refused("m", Quota())
    assert limits.ready_in("m") == 8


def test_a_used_up_day_is_not_a_short_wait():
    limits = Limits(Clock())
    limits.refused("m", Quota(20.0, daily=True))
    assert limits.used_up_today("m") and limits.ready_in("m") > 0
    assert not limits.used_up_today("other")


# -------------------------------------------------------------------- tasks
def run(*replies, provider=None, stop_after=None, **config):
    config = {"max_turns": 3, "turn_limit": 10, "second_limit": 900.0, **config}
    brain, _, backend, _ = _live("", decider=FakeDecider({"risk": 0, "step_done": 0.99}), early_done_threshold=None, **config)
    brain.provider = provider or Planner(*replies)
    waited, shown = [], []

    async def no_wait(s):
        waited.append(s)
        if stop_after and len(waited) >= stop_after:
            brain.killswitch.trigger("user")

    async def on_wait(s):
        shown.append(s)

    brain._blip_sleep, brain.on_wait = no_wait, on_wait
    return asyncio.run(brain.run("open the report")), brain, backend, waited, shown


def test_a_task_waits_as_long_as_the_server_asks_and_goes_on():
    result, brain, backend, waited, shown = run(limited(31), "click 100 200\n", 'done "ok"\n')
    assert result.status == "done", result.error
    assert sum(waited) == 31 and shown == [31, 0]
    assert _clicks(backend) == 1


def test_several_refusals_in_a_row_wait_longer_each_time():
    result, _, _, waited, shown = run(limited(), limited(), limited(), 'done "ok"\n')
    assert result.status == "done" and [s for s in shown if s] == [1, 5, 15]


def test_a_task_gives_up_when_the_limit_never_lifts():
    result, brain, backend, _, shown = run(*[limited()] * 12)
    assert result.status == "error" and _clicks(backend) == 0
    assert [s for s in shown if s] == [1, 5, 15, 30, 60]
    assert "after waiting 111 s" in result.error and "rate or quota limit" in result.error


def test_a_used_up_day_ends_the_task_at_once():
    result, _, _, waited, _ = run(limited(20, daily=True))
    assert waited == [] and result.status == "error" and "midnight Pacific" in result.error


def test_stop_is_obeyed_during_a_wait():
    result, brain, _, waited, _ = run(limited(60), 'done "never"\n', stop_after=2)
    assert result.status == "stopped" and len(waited) == 2 and len(brain.provider.calls) == 1


def test_time_limits_the_user_set_are_not_moved():
    result, _, _, waited, _ = run(limited(60), 'done "never"\n', second_limit=0.0, max_seconds=30.0)
    assert result.status == "error" and waited == []


def test_waiting_does_not_use_up_the_run():
    b = RunBudget(6, 120.0, turn_limit=40, second_limit=900.0)
    b.hold(31)
    assert b.deadline == 151 and b.may_wait
    assert not RunBudget(6, 120.0).may_wait


# --------------------------------------------------------------- Gemini models
def script(monkeypatch, plan):
    """GeminiProvider.stream from {model: [reply or error, ...]}; records the models asked."""
    asked = []

    async def events(url, **kw):
        model = url.rsplit("/", 1)[1].split(":")[0]
        asked.append(model)
        reply = plan[model].pop(0)
        if isinstance(reply, Exception):
            raise reply
        yield {"candidates": [{"content": {"parts": [{"text": reply}]}}]}

    monkeypatch.setattr(g, "sse_json", events)
    return asked


def test_a_task_goes_on_with_the_other_model_without_waiting(monkeypatch):
    asked = script(monkeypatch, {LITE: [limited(40)], OTHER: ["click 100 200\n", 'done "ok"\n']})
    result, _, backend, waited, _ = run(provider=g.GeminiProvider(LITE, "k", GOOGLE))
    assert result.status == "done", result.error
    assert asked == [LITE, OTHER, OTHER] and waited == [] and _clicks(backend) == 1


def test_the_chosen_model_comes_back_when_it_is_free(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(GEMINI, "clock", clock)
    asked = script(monkeypatch, {LITE: [limited(5), 'done "ok"\n'], OTHER: ["click 100 200\n"]})
    real = g.GeminiProvider.stream

    async def slow(self, *a, **kw):
        async for x in real(self, *a, **kw):
            yield x
        clock.t += 10

    monkeypatch.setattr(g.GeminiProvider, "stream", slow)
    result, *_ = run(provider=g.GeminiProvider(LITE, "k", GOOGLE))
    assert result.status == "done" and asked == [LITE, OTHER, LITE]


def test_both_models_limited_waits_for_the_sooner_one(monkeypatch):
    asked = script(monkeypatch, {LITE: [limited(40), 'done "ok"\n'], OTHER: [limited(12), 'done "ok"\n']})
    result, _, _, waited, shown = run(provider=g.GeminiProvider(LITE, "k", GOOGLE))
    assert asked[:2] == [LITE, OTHER]
    assert 11 < shown[0] <= 12


def test_two_models_that_name_no_wait_do_not_loop(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(GEMINI, "clock", clock)
    asked = script(monkeypatch, {LITE: [limited()] * 30, OTHER: [limited()] * 30})
    brain_result, _, _, waited, _ = run(provider=g.GeminiProvider(LITE, "k", GOOGLE))
    assert brain_result.status == "error" and len(asked) < 12


def test_a_stand_in_this_key_cannot_use_is_dropped(monkeypatch):
    asked = script(
        monkeypatch, {LITE: [limited(4), 'done "ok"\n'], OTHER: [ProviderError("HTTP 404 from g: no", status=404)]}
    )
    clock = Clock()
    monkeypatch.setattr(GEMINI, "clock", clock)
    result, brain, _, waited, _ = run(provider=g.GeminiProvider(LITE, "k", GOOGLE))
    assert asked == [LITE, OTHER, LITE] and sum(waited) == 4
    assert result.status == "done", result.error


def test_a_bigger_model_is_only_replaced_when_the_wait_is_long():
    big = g.GeminiProvider("gemini-3-pro", "k", GOOGLE)
    big._note_refusal(limited(5))
    assert big.stand_in() is None
    big._note_refusal(limited(45))
    assert big.stand_in().model == LITE
    assert g.GeminiProvider("gemini-3-pro", "k", "https://proxy.example/v1beta").stand_in() is None


def test_another_key_has_its_own_limit():
    g.GeminiProvider(LITE, "one", GOOGLE)._note_refusal(limited(50))
    assert g.GeminiProvider(LITE, "one", GOOGLE).ready_in() > 0
    assert g.GeminiProvider(LITE, "two", GOOGLE).ready_in() == 0


def test_answers_use_the_other_model_too(monkeypatch):
    asked = script(monkeypatch, {LITE: [limited(40)], OTHER: ["Mass attracts mass."] * 2})
    p = g.GeminiProvider(LITE, "k", GOOGLE)
    assert asyncio.run(workflows.answer(p, "What is gravity?", None)) == "Mass attracts mass."
    assert asyncio.run(workflows.answer(p, "What is gravity?", None)) == "Mass attracts mass."
    assert asked == [LITE, OTHER, OTHER], "the limited model is not asked again while it is limited"


def test_an_answer_says_how_long_when_every_model_is_limited(monkeypatch):
    asked = script(monkeypatch, {LITE: [limited(40)], OTHER: [limited(50)]})
    with pytest.raises(ProviderError) as e:
        asyncio.run(workflows.answer(g.GeminiProvider(LITE, "k", GOOGLE), "What is gravity?", None))
    assert asked == [LITE, OTHER] and "Try again in 50 s" in next_step(e.value)
