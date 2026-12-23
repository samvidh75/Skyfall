"""What the user asked for and whether it was finished, kept across restarts.

`history.sqlite`, owner-only, on this computer, only while Memory is on. A
request with a password or other secret is never kept, and neither is
anything read from the screen: such a request is kept with its outcome only.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

FILE_NAME = "history.sqlite"
MAX_ROWS = 1000
TTL_S = 30 * 86400
RESUME_S = 2 * 86400  # an unfinished task can be continued this long

_ASKED = re.compile(
    r"(?:(?:so |hey |ok |and )*)(?:what (?:all )?(?:did|have) (?:you|we|i)(?: been)? (?:do|done|doing|did|ask(?:ed)?(?: you)?(?: to do| for)?|work(?:ed|ing)? on|finish(?:ed)?|get done)|"
    r"(?:show|tell|give|list)(?: me)? (?:my |the |our |your )?(?:task |request )?history(?: of tasks)?|what was (?:the|my|your) (?:last|previous) (?:task|thing(?: i asked(?: you)?(?: for| to do)?)?|request))"
    r"(?: (?:for me|on my (?:mac|laptop|computer)|so far))*(?: (?P<when>today|yesterday|this week|last week|so far today|this morning|before|earlier|last time))?", re.I)
RESUME = re.compile(
    r"(?:please )?(?:continue|resume|finish|go on with|carry on with|pick up|complete)(?: with| doing| on)? (?:what|where|the|my|that|your|yesterday['’]?s)\b"
    r"(?: (?:you|we|i|were|was|left|off|doing|working|on|last|previous|unfinished|earlier|task|job|work|thing|from|yesterday|today|before|asked|did not|didn['’]t|finish))*", re.I)


@dataclass(frozen=True)
class Row:
    at: float
    said: str
    reply: str
    done: bool | None


def question(text: str) -> str | None:
    """"What did you do yesterday?": the time it asks about, else None."""
    m = _ASKED.fullmatch(" ".join(text.split()).strip(" .!?"))
    return (m["when"] or "any").lower() if m else None


class History:
    def __init__(self, data_dir: str | Path):
        self.path = Path(data_dir).expanduser().absolute() / FILE_NAME

    def _run(self, work, default, create=False):
        try:
            if self.path.is_symlink() or not (create or self.path.is_file()):
                return default
            if create:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600))
            with closing(sqlite3.connect(self.path, timeout=0.25)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS log (id TEXT PRIMARY KEY, at REAL NOT NULL, said TEXT NOT NULL, "
                           "reply TEXT NOT NULL, done INTEGER)")
                return work(db)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            return default

    def save(self, key: str, at: float, said: str, reply: str, done: bool | None) -> bool:
        def work(db):
            db.execute("INSERT INTO log VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET reply=excluded.reply, done=excluded.done",
                       (key, at, said[:400], reply[:600], done))
            db.execute("DELETE FROM log WHERE at<? OR id NOT IN (SELECT id FROM log ORDER BY at DESC LIMIT ?)",
                       (time.time() - TTL_S, MAX_ROWS))
            return True

        return self._run(work, False, create=True)

    def rows(self, since: float = 0.0, until: float = 1e12, limit: int = 50) -> list[Row]:
        """Oldest first."""
        def work(db):
            found = db.execute("SELECT at, said, reply, done FROM log WHERE at>=? AND at<? ORDER BY at DESC LIMIT ?",
                               (max(since, time.time() - TTL_S), until, limit)).fetchall()
            return [Row(a, s, r, None if d is None else bool(d)) for a, s, r, d in reversed(found)]

        return self._run(work, [])

    def clear(self) -> bool:
        try:
            self.path.unlink(missing_ok=True)
            return True
        except OSError:
            return False

    def unfinished(self) -> Row | None:
        """The newest task, when it did not get done."""
        tasks = [r for r in self.rows(time.time() - RESUME_S) if r.done is not None]
        return tasks[-1] if tasks and not tasks[-1].done else None

    def tell(self, when: str, now: datetime | None = None) -> str:
        """The answer to `question`, from this computer only."""
        now = now or datetime.now()
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        since, until, name = {
            "yesterday": (day - timedelta(days=1), day, "Yesterday"),
            "today": (day, now, "Today"), "so far today": (day, now, "Today"), "this morning": (day, now, "Today"),
            "this week": (day - timedelta(days=now.weekday()), now, "This week"),
            "last week": (day - timedelta(days=now.weekday() + 7), day - timedelta(days=now.weekday()), "Last week"),
        }.get(when, (now - timedelta(days=30), now, "Lately"))
        rows = [r for r in self.rows(since.timestamp(), until.timestamp() + 1, 200) if question(r.said) is None]
        if not rows:
            return f"{name}: nothing I remember."
        shown = rows[-8:]
        state = {True: " (done)", False: " (not finished)", None: ""}
        more = f", the last {len(shown)} of them" if len(rows) > len(shown) else ""
        return f"{name} you asked for {len(rows)} thing{'s' * (len(rows) != 1)}{more}: " + "; ".join(
            r.said[:80].rstrip(" .!?") + state[r.done] for r in shown) + "."
