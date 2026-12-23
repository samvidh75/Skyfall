"""Rate limits: what a 429 says, and which model may be asked when.

Google counts requests and tokens per project and model, per minute and per
day. A 429 usually carries the wait in its body (`RetryInfo.retryDelay`) and
the limit that was hit (`QuotaFailure`), rarely in a Retry-After header, and
sometimes says nothing at all. This module reads what is there and remembers
it, so the next request waits for its turn instead of failing.

Nothing here sleeps. Callers ask `ready_in` and decide: a task waits (and says
so), an answer tries the other model.
"""

from __future__ import annotations

import json
import math
import re
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MINUTE = 60.0
# Waits when the server names none: doubling from the first to the last.
FIRST_WAIT_S = 1.0
WAITS_S = (FIRST_WAIT_S, 5.0, 15.0, 30.0, 60.0)
# One wait is never longer than this, and a run never waits longer in all.
MAX_WAIT_S = 90.0
MAX_TOTAL_WAIT_S = 300.0
# A limit worked out from a 429 that did not name it is only a guess.
GUESS_S = 600.0
UNNAMED_REST_S = 8.0


@dataclass(frozen=True)
class Quota:
    """What one 429 said. `per_minute` is the request limit it named."""

    retry_after: float | None = None
    daily: bool = False
    per_minute: int | None = None


def seconds(value: Any) -> float | None:
    """A protobuf duration ("31s", "1.5s") or a number, in seconds."""
    m = re.fullmatch(r"\s*(\d{1,7}(?:\.\d+)?)s?\s*", str(value)) if isinstance(value, (str, int, float)) else None
    if m is None or isinstance(value, bool):
        return None
    s = float(m.group(1))
    return s if math.isfinite(s) else None


def parse(error: Any) -> Quota:
    """The quota details of a Google error object, or an empty Quota."""
    details = error.get("details") if isinstance(error, dict) else None
    delay, daily, per_minute, named = None, False, None, []
    for item in details if isinstance(details, list) else []:
        if not isinstance(item, dict):
            continue
        if "retryDelay" in item:
            delay = seconds(item["retryDelay"])
        violations = item.get("violations")
        for v in violations if isinstance(violations, list) else []:
            if not isinstance(v, dict):
                continue
            quota = str(v.get("quotaId") or "")
            where = v.get("quotaDimensions")
            named.append(re.sub(r"[^\w=. -]", "", f"{quota}={v.get('quotaValue')} {where.get('model') if isinstance(where, dict) else ''}")[:120])
            if "PerDay" in quota:
                daily = True
            elif "PerMinute" in quota and "Requests" in quota:
                value = seconds(v.get("quotaValue"))
                per_minute = int(value) if value and value >= 1 else per_minute
    if named:  # which limit it was, for the log: names and numbers only
        print(f"Model limit reached: {'; '.join(named[:4])}, wait {delay}", file=sys.stderr, flush=True)
    return Quota(delay, daily, per_minute)


def parse_body(body: bytes) -> Quota:
    try:
        data = json.loads(body)
    except ValueError:
        return Quota()
    if isinstance(data, list) and data:
        data = data[0]
    return parse(data.get("error") if isinstance(data, dict) else None)


def until_reset(now: datetime | None = None) -> float:
    """Seconds to the next midnight Pacific, when Google's daily quotas reset."""
    try:
        zone: Any = ZoneInfo("America/Los_Angeles")
    except (ZoneInfoNotFoundError, OSError):
        zone = timezone(timedelta(hours=-8))  # no zone data: at most an hour late
    local = (now or datetime.now(timezone.utc)).astimezone(zone)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1.0, midnight.timestamp() - local.timestamp())


@dataclass
class _Model:
    sent: deque[float] = field(default_factory=lambda: deque(maxlen=4000))
    resume: float = 0.0
    daily: bool = False
    per_minute: int | None = None
    guess_until: float = math.inf
    unnamed: int = 0  # refusals in a row that named no wait


class Limits:
    """Per model: when it was asked, and when it may be asked again."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._models: dict[str, _Model] = {}

    def clear(self) -> None:
        self._models.clear()

    def _get(self, model: str) -> _Model:
        return self._models.setdefault(model, _Model())

    def sent(self, model: str) -> None:
        self._get(model).sent.append(self.clock())

    def refused(self, model: str, quota: Quota) -> None:
        """A 429 from this model."""
        m, now = self._get(model), self.clock()
        if quota.daily:
            m.daily, m.resume = True, now + until_reset()
            return
        # Without a named wait the model still gets a rest, longer each time:
        # two limited models must not be asked in turns without end.
        rest = quota.retry_after
        if rest is None:
            rest = min(MINUTE, UNNAMED_REST_S * 2**m.unnamed)
            m.unnamed += 1
        m.resume = max(m.resume, now + rest)
        if quota.per_minute:
            m.per_minute, m.guess_until = quota.per_minute, math.inf
        elif m.per_minute is None and quota.retry_after is None:
            # Nothing named at all: what got through in the last minute is the
            # best guess. A named wait is exact, and may be for a token limit.
            passed = sum(now - t < MINUTE for t in m.sent) - 1
            if passed >= 2:
                m.per_minute, m.guess_until = passed, now + GUESS_S

    def answered(self, model: str) -> None:
        self._get(model).unnamed = 0

    def ready_in(self, model: str) -> float:
        """Seconds until this model may be asked again; 0 when it may be now."""
        m, now = self._models.get(model), self.clock()
        if m is None:
            return 0.0
        if now >= m.resume:
            m.daily = False
        if now >= m.guess_until:
            m.per_minute, m.guess_until = None, math.inf
        wait = m.resume - now
        if m.per_minute:
            recent = [t for t in m.sent if now - t < MINUTE]
            if len(recent) >= m.per_minute:
                wait = max(wait, recent[-m.per_minute] + MINUTE - now)
        return max(0.0, wait)

    def used_up_today(self, model: str) -> bool:
        return self.ready_in(model) > 0 and self._models[model].daily


# One table for the process: every session shares the same key and quota.
GEMINI = Limits()


def wait_for(attempt: int, retry_after: float | None) -> float | None:
    """How long to wait before asking again after refusal number `attempt`
    (from 0), or None when it is not worth waiting."""
    if retry_after is not None:
        return retry_after if retry_after <= MAX_WAIT_S else None
    return WAITS_S[attempt] if attempt < len(WAITS_S) else None
