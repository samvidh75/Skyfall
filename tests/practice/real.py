"""The hidden tasks with the real Gemini, one after the other (`./practice --score`).

Each finished task is kept in `.practice/`, so a run that was stopped, by you or
by the day's limit, goes on where it was. A task the limit cut is "not tested",
never a failure. The wording is by a helper that had not seen the brain.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from practice import machine
from practice.run import Missing, one, score

ROOT = Path(__file__).resolve().parents[2]
TASKS = Path(__file__).with_name("hidden") / "set-2.json"
MOST_REPLIES = 14  # for one task, as in the stand-in scores
APART = 4.2  # seconds between two requests: the free tier allows 15 a minute


class Refused(Exception):
    """The real model gave no answer: the task is not tested."""


async def play(task, ask, apart=APART) -> dict:
    n, last, refused = 0, 0.0, None

    async def model(prompt, images):
        nonlocal n, last, refused
        n += 1
        if n > MOST_REPLIES or refused:
            raise Missing
        await asyncio.sleep(max(0.0, last + apart - time.monotonic()))
        last = time.monotonic()
        reply = await ask(prompt, images)
        if isinstance(reply, tuple):
            refused = f"{reply[0]}: {reply[1].get('message', '')}"
            raise Missing
        return reply

    out = await one(task, model, 900)
    if refused:
        raise Refused(refused)
    if out["left"] == "waiting":
        out.update(ok=False, false_done=False, left="", why="too many turns")
    return out


def chosen(each: int) -> list[dict]:
    """The first `each` tasks of every level, in the order of the file."""
    out, seen = [], {}
    for t in json.loads(TASKS.read_text()):
        seen[t["level"]] = seen.get(t["level"], 0) + 1
        if seen[t["level"]] <= each:
            out.append(t)
    return out


def main(ask, model: str, each: int, apart=APART, home: Path | None = None) -> str:
    version = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "unknown"
    home = home or ROOT / ".practice" / f"{version}-{model}"
    home.mkdir(parents=True, exist_ok=True)
    tasks, stopped = chosen(each), ""
    for i, t in enumerate(tasks, 1):
        file = home / f"{t['level']}-{t['seed']}.json"
        if file.exists():
            continue
        task = machine.make(t["seed"], t["level"])
        task.said = list(t["said"])
        try:
            with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
                out = asyncio.run(play(task, ask, apart))
        except Refused as e:
            stopped = str(e)
            break
        file.write_text(json.dumps(out))
        print(f"{i} of {len(tasks)}: level {t['level']}, {'right' if out['ok'] else 'FALSE DONE' if out['false_done'] else 'wrong'}, {out['calls'] + out['looks']} AI calls", file=sys.stderr, flush=True)
    results = [json.loads(f.read_text()) for t in tasks if (f := home / f"{t['level']}-{t['seed']}.json").exists()]
    if not results:
        print(f"Nothing was tested: {stopped}")
        return ""
    note = f"Version {version}. {len(results)} hidden tasks tested, {len(tasks) - len(results)} not tested. A task was cut off after {MOST_REPLIES} AI replies."
    page = score(results, f"Practice score with {model}", note, "**The real Gemini on made-up apps.** Real apps are not part of this score.")
    (home / "score.md").write_text(page)
    print(page + (f"\nStopped early: {stopped}\nRun the same command later to go on.\n" if stopped else ""))
    return page
