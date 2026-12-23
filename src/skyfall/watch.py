"""Learn from what the user does.

The app reports the named controls the user presses and the shortcuts they
use, never typed text, positions, fields or anything in a private window. Two
things come of it:

- When Bossmouse could not finish a task and the user then does it, or the user
  says "watch me", the steps they took become the route for that request
  (experience.py), so the next time Bossmouse does it their way.
- What the user presses often in an app is told to the planner as their habit.

Steps wait in memory. Only finished lessons and counts are stored, in
`experience.sqlite`, and "Reset learning" removes them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .experience import _CONTROLS, _label, MAX_STEPS, Trail, app_name

AFTER_S = 5 * 60.0  # what the user does this soon after a failed task may be the task
QUIET_S = 25.0  # no step for this long: they are finished
SHOW_S = 15 * 60.0  # "watch me" ends by itself
MIN_STEPS = 2
_KEYS = re.compile(r"(?:(?:cmd|control|option|shift)\+){1,4}[a-z0-9=\-\[\];',./`\\]|(?:(?:cmd|control|option|shift)\+){0,4}(?:f\d{1,2}|return|delete|tab|space|escape|up|down|left|right)")
_NOT_LEARNED = re.compile(r"1password|bitwarden|lastpass|dashlane|keepass|keychain|passwords|proton pass|enpass", re.I)
_EVERYDAY = {"press cmd+tab", "press cmd+c", "press cmd+v", "press cmd+x", "press cmd+z", "press cmd+a", "press cmd+space", "press cmd+q", "press cmd+w"}

_WATCH = re.compile(
    r"(?:ok |okay |hey |now |please )*(?:watch(?: and learn)?(?: what| how| as| while)?(?: me| i)(?: do(?: it| this| that)?)?|let me show you|i(?:['’]ll| will) show you|learn (?:this |it )?from me|"
    r"see how i(?: do(?: it| this| that)?)?)(?:[:,]? (?:how to|how i|how you|while i|when i|as i)? ?(?P<task>.{3,120}))?", re.I)
_SHOWN = re.compile(
    r"(?:ok |okay |now |and |there |so )*(?:(?:i['’]?m |i am |that['’]?s |all )?(?:done|finished)|that['’]?s (?:it|how(?: you do it| it['’]?s done| i do it|(?: you| i| we| to) .{2,80})?|all)|"
    r"(?:did you )?(?:got it|see|learn(?:ed)?(?: it| that)?)|stop watching)", re.I)
_BARE = {"do", "do it", "do this", "do that", "it", "this", "that"}


def watch_request(text: str) -> str | None:
    """"Watch me export a PNG": the task shown; "" when it is not named."""
    m = _WATCH.fullmatch(" ".join(text.split()).strip(" .!?"))
    if not m:
        return None
    task = (m["task"] or "").strip()
    return "" if task.lower() in _BARE else task


def shown(text: str) -> bool:
    return bool(_SHOWN.fullmatch(" ".join(text.split()).strip(" .!?")))


def step(data: dict) -> tuple[str, str] | None:
    """(app, step) from one report of the app, or None when it is not kept."""
    app, keys, role, name = (data.get(k) for k in ("app", "keys", "role", "name"))
    app = _label({"title": app_name(app)}) if isinstance(app, str) else None
    if not app or _NOT_LEARNED.search(app):
        return None
    if isinstance(keys, str):
        return (app, "press " + keys) if len(keys) <= 40 and _KEYS.fullmatch(keys) else None
    if not isinstance(role, str) or role not in _CONTROLS or not isinstance(name, str):
        return None
    label = _label({"title": name})
    return (app, f'press the "{label}" {_CONTROLS[role]}') if label else None


@dataclass
class Lesson:
    request: str
    at: float
    asked: bool = False  # the user said "watch me"
    apps: frozenset[str] = frozenset()  # where the failed task was; empty: anywhere
    steps: list[tuple[str, str]] = field(default_factory=list)
    last: float = 0.0


class Watch:
    def __init__(self) -> None:
        self.lesson: Lesson | None = None
        self.counts: dict[tuple[str, str], int] = {}

    def clear(self) -> None:
        self.lesson = None
        self.counts.clear()

    def begin(self, now: float, request: str, *, asked: bool = False, apps: frozenset[str] = frozenset()) -> None:
        self.lesson = Lesson(request, now, asked, frozenset(app_name(a).casefold() for a in apps if a), last=now)

    def saw(self, now: float, data: dict) -> bool:
        """One action of the user. True when it was kept."""
        if (found := step(data)) is None:
            return False
        if found[1] not in _EVERYDAY:
            self.counts[found] = self.counts.get(found, 0) + 1
        lesson = self.lesson
        if lesson is None or self.over(now) or (lesson.apps and found[0].casefold() not in lesson.apps):
            return True
        if len(lesson.steps) < MAX_STEPS and (not lesson.steps or lesson.steps[-1] != found):
            lesson.steps.append(found)
        lesson.last = now
        return True

    def over(self, now: float) -> bool:
        """The user has stopped working on it."""
        lesson = self.lesson
        if lesson is None:
            return False
        if lesson.asked:
            return now - lesson.at > SHOW_S
        return now - lesson.at > AFTER_S or bool(lesson.steps) and now - lesson.last > QUIET_S

    def finish(self) -> tuple[str, Trail, bool] | None:
        """(request, steps, asked) of the lesson, or None when it shows nothing."""
        lesson, self.lesson = self.lesson, None
        if lesson is None or not lesson.request or len(lesson.steps) < (1 if lesson.asked else MIN_STEPS):
            return None
        trail, app = Trail(), None
        for where, what in lesson.steps:
            if where != app and len(trail.steps) < MAX_STEPS:
                trail.steps.append(f'open "{where}"')
                app = where
            if len(trail.steps) < MAX_STEPS:
                trail.steps.append(what)
        return lesson.request, trail, lesson.asked

    def take(self) -> dict[tuple[str, str], int]:
        """The counts since the last call, to be stored."""
        out, self.counts = self.counts, {}
        return out
