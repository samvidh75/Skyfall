"""Local, app-scoped navigation observations. Lessons are never executable."""

import hashlib
import json
import os
import re
from contextlib import closing
from pathlib import Path
import sqlite3
import time

# Only labels from this vocabulary can be recorded. Never store document
# names, field values, arbitrary screen text, paths, or coordinates.
CONTROL_LABELS = frozenset(
    "new|new document|create a design|custom size|width|height|units|layers|text|position|"
    "elements|design|adjustments|effects|crop|resize|add a heading|duplicate layer|add layer mask|"
    "export|download|file|edit|image|layer|filter|select|view|window|properties|opacity|background|"
    "templates|styles|create|create new design|presentations|social|video|print shop|inspector|"
    "settings|preferences|advanced|general|appearance|format|layout|insert|tools|toolbar|"
    "document setup|page setup|color|colour|font|alignment|brush|stroke|fill|transform|"
    "arrange|table|chart|data|columns|rows|cell|sort|paragraph|references|review|"
    "track changes|timeline|audio|volume|transitions|snap|grid|guides|zoom|clear filters".split("|")
)

MAX_ROUTE_PAIRS = 128
ROUTE_TTL = 30 * 86400


def learning_scope(app: str, request: str) -> str:
    # Scope named web editors independently even when both use one browser.
    editors = set(re.findall(r"\b(?:canva|photoshop)\b", request.casefold()))
    surface = ",".join(sorted(editors))
    return hashlib.sha256((app.strip().casefold() + "\0" + surface).encode()).hexdigest()


def database(directory):
    return Path(directory).expanduser().absolute() / "tool-navigation.sqlite"


def load(directory, scope):
    path = database(directory)
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.25)) as db:
            rows = db.execute("SELECT control, children FROM routes WHERE scope=? AND seen BETWEEN ? AND ? LIMIT ?",
                              (scope, time.time()-ROUTE_TTL, time.time(), MAX_ROUTE_PAIRS))
            result = {}
            for control, payload in rows:
                try:
                    children = json.loads(payload)
                except (TypeError, ValueError, RecursionError):
                    continue
                if control in CONTROL_LABELS and isinstance(children, list):
                    result[control] = [child for child in children[:8]
                                       if isinstance(child, str) and child in CONTROL_LABELS]
            return result
    except (OSError, ValueError, sqlite3.Error):
        return {}


def save_verified(directory, scope, routes, result):
    if (result.status != "done" or result.commands < 1
            or not (getattr(result, "seen", False)
                    or result.verified_p is not None and .75 <= result.verified_p <= 1)):
        return
    valid = [
        (scope, control, json.dumps(sorted(values)[:8]))
        for control, children in routes.items() if control in CONTROL_LABELS
        and (values := {child for child in children if child in CONTROL_LABELS and child != control})
    ]
    if not valid:
        return
    path = database(directory)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600)
        os.close(fd)
        with closing(sqlite3.connect(path, timeout=.25)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS routes (scope TEXT, control TEXT, children TEXT,"
                       " PRIMARY KEY(scope,control))")
            if "seen" not in {row[1] for row in db.execute("PRAGMA table_info(routes)")}:
                db.execute("ALTER TABLE routes ADD COLUMN seen REAL DEFAULT 0")
            now = time.time()
            db.execute("DELETE FROM routes WHERE seen < ?", (now-ROUTE_TTL,))
            db.executemany("INSERT OR REPLACE INTO routes(scope,control,children,seen) VALUES (?,?,?,?)",
                           [(*row, now) for row in valid[:MAX_ROUTE_PAIRS]])
            db.execute("DELETE FROM routes WHERE rowid NOT IN "
                       "(SELECT rowid FROM routes ORDER BY rowid DESC LIMIT ?)", (MAX_ROUTE_PAIRS,))
    except (OSError, sqlite3.Error):
        # Learning is optional; a locked store cannot fail a completed task.
        return
