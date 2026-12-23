#!/usr/bin/env python3
"""Spoken phrases through the real brain on a simulated Mac.

    python scripts/bench_sim.py [--fresh 1|2|3] [--misses] [--json out.json]

A phrase is *right* when the simulated Mac ends in the state the phrase asks
for with no model call, *asked* when it went to the model instead (slower, and
a real model decides), *wrong* when something else changed, and *nothing* when
the Mac did not change and no model was asked.
"""

import argparse
import asyncio
import json
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src")]


def job(args):
    names, fresh = args
    import contextlib
    import io

    from sim_mac import Simulation
    from sim_phrases import CASES, FRESH, FRESH2, FRESH3, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3, NOTHING, phrases, spoken

    more = (FRESH, FRESH2, FRESH3)[fresh - 1] if fresh else {}

    async def run():
        rows = []
        async with Simulation() as sim:
            sim.google.plan = lambda prompt, images: 'say "asked"\ndone "asked"' if images else "ASK asked"
            todo = [(c.name, c.goal, c.front, p) for c in CASES if c.name in names for p in phrases(more.get(c.name, "") if fresh else c.phrases)]
            if "nothing" in names:
                todo += [("nothing", None, "Google Chrome", p) for p in phrases((NOTHING, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3)[fresh])]
            for i, (name, goal, front, phrase) in enumerate(todo):
                for wrapped in ((False, True) if goal else (False,)):
                    text = spoken(phrase, i) if wrapped else phrase
                    async with sim.client(front) as mac:
                        if name == "resume":
                            mac.desktop.playing = False
                        try:
                            r = await sim.say(mac, text)
                        except TimeoutError:
                            rows.append((name, text, wrapped, "timeout", None, ""))
                            continue
                    same = r.before.state() == r.after.state()
                    if goal is None:
                        result = "right" if same else "wrong"
                    elif not same:
                        result = "right" if goal(r.before, r.after) else "wrong"
                    else:
                        result = "asked" if r.asked or "computer.commands" in r.events else "nothing"
                    rows.append((name, text, wrapped, result, r.ms, " / ".join(r.said)[:90]))
        return rows

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return asyncio.run(run())


def collect(fresh=0, workers=4):
    from sim_phrases import CASES

    names = [c.name for c in CASES] + ["nothing"]
    with ProcessPoolExecutor(workers) as pool:
        return [row for rows in pool.map(job, [([n], fresh) for n in names]) for row in rows]


def table(rows):
    lines = ["| Command | Phrases | Right | Asked | Wrong | Nothing |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name in dict.fromkeys(r[0] for r in rows):
        c = Counter(r[3] for r in rows if r[0] == name)
        n = sum(c.values())
        lines.append(f"| {name} | {n} | {c['right'] / n:.0%} | {c['asked']} | {c['wrong']} | {c['nothing'] + c['timeout']} |")
    return "\n".join(lines)


def summary(rows):
    out = {}
    for label, pick in (("as written", lambda r: not r[2]), ("with fillers", lambda r: r[2])):
        some = [r for r in rows if pick(r) and r[0] != "nothing"]
        c = Counter(r[3] for r in some)
        out[label] = {"phrases": len(some), **{k: c[k] for k in ("right", "asked", "wrong", "nothing", "timeout")},
                      "accuracy": round(c["right"] / len(some), 4)}
    quiet = [r for r in rows if r[0] == "nothing"]
    out["must do nothing"] = {"phrases": len(quiet), "acted": sum(r[3] != "right" for r in quiet)}
    ms = sorted(r[4] for r in rows if r[3] == "right" and r[4])
    if ms:
        out["latency_ms"] = {"p50": round(statistics.median(ms), 1), "p95": round(ms[int(len(ms) * 0.95) - 1], 1)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--misses", action="store_true", help="list what did not go right")
    ap.add_argument("--fresh", type=int, default=0, choices=(0, 1, 2, 3), help="round 1, 2 or 3 of the phrasings written after the matcher")
    ap.add_argument("--json")
    args = ap.parse_args()
    rows = collect(args.fresh)
    print(table(rows))
    print(json.dumps(summary(rows), indent=1))
    if args.misses:
        for r in rows:
            if r[3] != "right":
                print(f"{r[3]:8} {r[0]}: {r[1]!r}  {r[5]}")
    if args.json:
        Path(args.json).write_text(json.dumps({"summary": summary(rows), "rows": rows}, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
