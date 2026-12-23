"""How long a run may go on.

A fixed turn limit has to be small, because a run that goes nowhere costs
money and time; but a small one also cuts off a long task that is going well.
So the limits the mode sets (`max_turns`, `max_seconds`) are what a run gets
for free, and past them it continues only while it makes progress, up to
`turn_limit` and `second_limit`.

Progress is judged without a model: a line ran, the screen changed, and the
turn is not one the run has already done several times. The last part also
catches loops the repeat guard cannot see (A, B, A, B, ...).
"""

from __future__ import annotations

from collections import Counter

# Past the free turns, a run stops after this many turns without progress.
PATIENCE = 3
# The same lines may count as progress this often in one run: paging down a
# list or a wizard's Next is progress, a cycle between two screens is not.
SAME_TURN_COUNTS = 3


class RunBudget:
    """turn_limit / second_limit of 0: never go past max_turns / max_seconds."""

    def __init__(
        self, max_turns: int, max_seconds: float, *, turn_limit: int = 0, second_limit: float = 0.0, start: float = 0.0
    ):
        self.max_turns = max_turns
        self.max_seconds = max_seconds
        self.turn_limit = max(max_turns, turn_limit)
        self._second_limit = second_limit
        self._end = start + max(max_seconds, second_limit)
        self.deadline = start + max_seconds
        self._noted = 0
        self._last_progress = 0
        self._seen: Counter[tuple[str, ...]] = Counter()

    def note(self, turn: int, now: float, actions: list[str], *, ran: bool, moved: bool) -> bool:
        """Judge a finished turn, once. True when it made progress."""
        if turn <= self._noted:
            return False
        self._noted = turn
        key = tuple(actions)
        self._seen[key] += 1
        if not (key and ran and moved and self._seen[key] <= SAME_TURN_COUNTS):
            return False
        self._last_progress = turn
        self.deadline = max(self.deadline, min(self._end, now + self.max_seconds))
        return True

    def renew(self, now: float) -> None:
        """The run goes another way: a few turns to show that it gets somewhere."""
        self._last_progress = self._noted + 1
        self.deadline = max(self.deadline, min(self._end, now + self.max_seconds))

    @property
    def may_wait(self) -> bool:
        """Whether time spent waiting for the model may move the limits. Not
        when the user set them: those are never exceeded."""
        return self._second_limit > 0

    def hold(self, seconds: float) -> None:
        """Time spent waiting for the model's rate limit is not the run's."""
        self._end += seconds
        self.deadline += seconds

    def turns_left(self, turn: int) -> bool:
        """May another turn follow turn number `turn`?"""
        if turn < self.max_turns:
            return True
        return turn < self.turn_limit and self._last_progress > 0 and turn - self._last_progress < PATIENCE

    def shown_limit(self, turn: int) -> int:
        """The limit the planner is told: the free turns, then the hard one."""
        return self.max_turns if turn <= self.max_turns else self.turn_limit
