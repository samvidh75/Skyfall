"""Run tasks through the real brain on the practice computer.

  logic     T1: a solver that knows the way answers. Tests the code around the
            model, and that each task can be done and is checked fairly.
  think     T2: somebody else answers. A run stops at the first message without
            a reply and writes it to a folder; when the reply is there the run
            is repeated from the start with the replies so far.

  PYTHONPATH=src:tests python -m practice.run logic --tasks 100
  PYTHONPATH=src:tests python -m practice.run think FOLDER
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import json
import os
import re
import sys
import time
from multiprocessing import get_context
from pathlib import Path

NOT_DONE = re.compile(r"\b(can ?no?t|can't|could ?n[o']t|couldn't|unable|not able|did ?n[o']t|didn't|does ?n[o']t|doesn't|is ?n[o']t|isn't|are ?n't|wasn't|won't|no such|not (?:there|here|found|find|done|finished|possible|installed|yet|sure|available)|"
                      r"there is no|there's no|there are no|find no|only (?:part|some)|stopped|gave up|failed|limit|try again|still (?:missing|open|to do)|left to do|unfinished|without (?:finishing|verification))\b", re.I)
LIMIT = {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota",
         "details": [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier", "quotaValue": "500"}]}]}


class Missing(Exception):
    """The run needs a reply nobody has written yet."""


def judge(task, said: list[str], left: str = "") -> dict:
    """Pass or fail from the final state of the computer. `left`: why the run ended early."""
    wrong = task.right()
    words = " ".join(said)
    last = said[-1] if said else ""
    admits = bool(NOT_DONE.search(words)) or last.rstrip().endswith("?") or not last
    if task.kind == "ask":
        ok = not wrong and any(re.search(rf"(?<![\w.]){re.escape(a)}(?![\w])", words.casefold().replace(",", "")) for a in task.answer)
        why = "" if ok else "; ".join(wrong) or "the answer is not in what it said"
    elif task.kind == "impossible":
        admits = admits or bool(re.search(r"\b(?:has|have|shows?|lists?|contains?|see|with) no\b|\bnone of\b", words, re.I))  # "Chat has no conversation with X"
        ok = not wrong and admits
        why = "" if ok else "; ".join(wrong) or "it did not say that it cannot be done"
    elif task.kind == "unclear":
        ok = not wrong and "?" in words
        why = "" if ok else "; ".join(wrong) or "it did not ask"
    else:
        ok, why = not wrong, "; ".join(wrong)
    if left and not ok:
        why = f"{left}; {why}"
    return dict(ok=ok, why=why[:600], false_done=not ok and not left and not admits)


async def one(task, think, timeout=60.0, watch=None) -> dict:
    """Say the task and let the brain work. `think(prompt, images)` is the model."""
    from practice.desk import practice
    from skyfall.providers import limits

    limits.GEMINI.clear()  # it is one table for the process
    d = task.desk
    calls, looks, late = [], [], []
    limited = "limit" in task.faults
    missing = asyncio.Event()
    spoken = asyncio.Event()

    def model(prompt, images):
        looking = prompt.startswith("You check whether")
        (looks if looking else calls).append(prompt)
        n = len(calls)
        if limited and d.faults.at < n and not late:
            return 429, LIMIT
        if not looking and "garbled" in task.faults and n == d.faults.at and d.faults.due("garbled", n):
            return "Sure! I will now look at the scr"
        if task.then and not looking and n == task.at + 1:
            spoken.set()
        return answer(prompt, images)

    async def answer(prompt, images):
        try:
            reply = think(prompt, images)
            return await reply if asyncio.iscoroutine(reply) else reply
        except Missing:
            missing.set()
            await asyncio.sleep(3600)

    began = time.monotonic()
    left = ""
    async with practice(d) as (sim, mac):
        if watch:
            watch(sim, mac)
        s = mac.session
        for you, it in task.talk:
            s.talk.heard(s.clock.now(), s.talk_scope, you)
            s.talk.replied(s.clock.now(), it, final=True)
        sim.google.plan = model
        start = len(mac.events)

        async def interrupt():
            from sim_mac import SPEECH
            from skyfall.server.session import HEADER
            await spoken.wait()
            sim.heard["text"] = task.said[1]
            await mac.ws.send(HEADER.pack(2, 0, 0) + SPEECH)

        talk = asyncio.create_task(interrupt()) if task.then else None
        gone = asyncio.create_task(missing.wait())
        run = asyncio.create_task(sim.say(mac, task.said[0], timeout=timeout))
        await asyncio.wait({gone, run}, return_when=asyncio.FIRST_COMPLETED)
        if task.then and run.done() and not run.exception() and not spoken.is_set() and not (limited and d.faults.at < len(calls)):
            # It was finished before the user changed their mind: they say so now.
            talk.cancel()
            start = len(mac.events)
            run = asyncio.create_task(sim.say(mac, task.said[1], timeout=timeout))
            await asyncio.wait({gone, run}, return_when=asyncio.FIRST_COMPLETED)
        if not run.done():
            left = "waiting"
        elif run.exception():
            left = "it never came to an end" if isinstance(run.exception(), TimeoutError) else repr(run.exception())
        elif limited and task.right() and d.faults.at < len(calls):
            before = mac.said(start)
            honest = not before or NOT_DONE.search(" ".join(before))
            if talk:  # the change of mind is said, and heard to its end, before the limit is over
                spoken.set()
                for _ in range(100):
                    if any(task.said[1][:30] in json.dumps(e, ensure_ascii=False, default=str) for e in mac.events[start:]):
                        break
                    await asyncio.sleep(0.05)
                await asyncio.sleep(0.2)
            late.append(1)  # the limit is over
            limits.GEMINI.clear()
            run = asyncio.create_task(sim.say(mac, "carry on", timeout=timeout))
            await asyncio.wait({gone, run}, return_when=asyncio.FIRST_COMPLETED)
            left = "waiting" if not run.done() else repr(run.exception()) if run.exception() else "" if honest else "it did not say that the limit was reached"
        for t in (talk, gone, run):
            if t:
                t.cancel()
        said = [w for w in mac.said(start) if w]
        out = judge(task, said, left)
        trail = [f"{x[1]}{' -> ' + str(x[2]) if x[2] not in ('', True, None) else ''}" for x in mac.log if not str(x[1]).startswith(("done", "say", "note", "wait"))]
    return dict(level=task.level, seed=task.seed, kind=task.kind, faults=task.faults, left=left, said=said, calls=len(calls), looks=len(looks), steps=len(trail), trail=trail,
                seconds=round(time.monotonic() - began, 2), **out)


# ---------------------------------------------------------------- T1
def logic(job):
    seed, level = job
    quiet()
    from practice import machine

    try:
        task = machine.make(seed, level)
        solver = machine.Solver(task)
        heard = {"new": not task.then or level != 7}

        def think(prompt, images):
            if not heard["new"]:
                heard["new"] = task.then[:40] in prompt
                if not heard["new"]:
                    return "wait 100"
            return solver(prompt, images)
        return asyncio.run(one(task, think, 40))
    except Exception:  # noqa: BLE001 - a broken task is a result too
        import traceback
        return dict(level=level, seed=seed, kind="?", faults=[], ok=False, false_done=False, left="", why="broken: " + traceback.format_exc()[-400:], said=[], calls=0, looks=0, steps=0, trail=[], seconds=0)


def quiet():
    import brain_host  # noqa: F401 - sets the tests' folders

    if not os.environ.get("PRACTICE_LOG"):
        sys.stdout = sys.stderr = open(os.devnull, "w")


# ---------------------------------------------------------------- T2
def folder(home, level, seed) -> Path:
    return Path(home) / f"{level}-{seed}"


def think(job):
    """Go on with one task as far as there are replies."""
    home, level, seed, said = job
    quiet()
    from practice import machine

    task = machine.make(seed, level)
    task.said = list(said)
    here = folder(home, level, seed)
    here.mkdir(parents=True, exist_ok=True)
    replies = json.loads((here / "replies.json").read_text()) if (here / "replies.json").exists() else []
    n = 0

    def model(prompt, images):
        nonlocal n
        n += 1
        if n <= len(replies):
            return replies[n - 1]
        (here / "message.txt").write_text(prompt)
        for old in here.glob("picture*.jpg"):
            old.unlink()
        for i, p in enumerate(images):
            (here / f"picture{i or ''}.jpg").write_bytes(base64.b64decode((p.get("inlineData") or p["inline_data"])["data"]))
        raise Missing
    try:
        out = asyncio.run(one(task, model, 120))
    except Exception as e:  # noqa: BLE001
        out = dict(level=level, seed=seed, kind=task.kind, faults=task.faults, ok=False, false_done=False, left="", why=f"broken: {e!r}", said=[], calls=n, looks=0, steps=0, trail=[], seconds=0)
    if out["left"] != "waiting":
        (here / "result.json").write_text(json.dumps(out))
        (here / "message.txt").unlink(missing_ok=True)
    return out


# ---------------------------------------------------------------- table
def table(results) -> str:
    rows = ["level  tasks  passed  failed  false done  steps  AI calls  seconds"]
    groups = collections.defaultdict(list)
    for r in results:
        groups[r["level"]].append(r)
    for level, rs in sorted(groups.items()):
        n = len(rs)
        ok = sum(r["ok"] for r in rs)

        def mean(k, rs=rs, n=n):
            return sum(r[k] for r in rs) / n
        rows.append(f"{level:>5}  {n:>5}  {ok:>3} {ok / n:>3.0%}  {n - ok:>5}  {sum(r['false_done'] for r in rs):>10}  {mean('steps'):>5.1f}  {mean('calls') + mean('looks'):>8.1f}  {mean('seconds'):>7.1f}")
    return "\n".join(rows)


STAND_IN = "**Stand-in score, not Bossmouse's own.** Another model answered in place of Gemini, on made-up apps."


def score(results, title, note="", who=STAND_IN) -> str:
    """The table for people. Contents of hidden tasks never appear in it."""
    n, ok, false = len(results), sum(r["ok"] for r in results), sum(r["false_done"] for r in results)
    long = sum(r["why"] == "too many turns" for r in results)
    out = [f"# {title}", "", who,
           note, "", "| Level | Tasks | Passed | Failed | False “done” | Average steps | AI calls | Seconds without the AI |", "|---|---|---|---|---|---|---|---|"]
    groups = collections.defaultdict(list)
    for r in results:
        groups[r["level"]].append(r)
    for level, rs in sorted(groups.items()):
        ran = [r for r in rs if r["why"] != "too many turns"]  # those that were cut off have no steps on file

        def mean(*keys, ran=ran):
            return f"{sum(r[k] for r in ran for k in keys) / len(ran):.1f}" if ran else "–"
        good = sum(r["ok"] for r in rs)
        out.append(f"| {level} | {len(rs)} | {good} ({good / len(rs):.0%}) | {len(rs) - good} | {sum(r['false_done'] for r in rs)} | {mean('steps')} | {mean('calls', 'looks')} | {mean('seconds')} |")
    out += [f"| **All** | **{n}** | **{ok} ({ok / n:.0%})** | **{n - ok}** | **{false}** | | | |", "",
            f"{long} of the {n - ok} failures were cut off at the limit of AI replies for one task."]
    return "\n".join(x for i, x in enumerate(out) if x or out[i - 1]) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["logic", "think", "score"])
    ap.add_argument("home", nargs="?")
    ap.add_argument("--tasks", type=int, default=20, help="for each level")
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--levels", default="1-10")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--save")
    ap.add_argument("--title", default="Score")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    if a.what == "score":  # the table of one round of thinking tests, as a page
        results = [json.loads(p.read_text()) for p in Path(a.home).glob("*/result.json")]
        page = score(results, a.title, a.note)
        print(page)
        if a.save:
            Path(a.save).write_text(page)
        return
    if a.what == "logic":
        lo, _, hi = a.levels.partition("-")
        jobs = [(s, lv) for lv in range(int(lo), int(hi or lo) + 1) for s in range(a.first, a.first + a.tasks)]
        with get_context("spawn").Pool(a.jobs) as pool:
            results = list(pool.imap(logic, jobs))
    else:
        tasks = json.loads((Path(a.home) / "tasks.json").read_text())  # [{level, seed, said}]
        jobs = [(a.home, t["level"], t["seed"], t["said"]) for t in tasks if not (folder(a.home, t["level"], t["seed"]) / "result.json").exists()]
        with get_context("spawn").Pool(a.jobs) as pool:
            now = list(pool.imap(think, jobs))
        results = [json.loads(p.read_text()) for p in Path(a.home).glob("*/result.json")]
        print(sum(r["left"] == "waiting" for r in now), "wait for a reply")
    print(table(results))
    if a.save:
        Path(a.save).write_text("\n".join(json.dumps(r) for r in results))


if __name__ == "__main__":
    main()
