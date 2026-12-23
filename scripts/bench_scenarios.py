#!/usr/bin/env python
"""Hard moments, run against the shipped brain on a simulated Mac.

    python scripts/bench_scenarios.py [--json out.json]

Ten requests in five seconds, a free key's rate limit, a used-up day, no
network, a slow or broken model, an interruption. The model is a stand-in, so
this measures what Bossmouse does around it: is every request carried out or
answered, and is the user told when one is not? Exits 1 when one fails.
See BENCHMARKS.md."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("GEMINI_API_KEY", "test-key")

from sim_mac import HEADER, SPEECH, Simulation  # noqa: E402

from skyfall.providers.limits import GEMINI  # noqa: E402

# Sums a person could ask, that nothing local answers.
QUESTIONS = ["explain why the sky is blue", "explain how tides work", "explain why leaves turn red", "explain how magnets work",
             "explain why ice floats", "explain how rainbows form", "explain why we yawn", "explain how bees make honey",
             "explain why cats purr", "explain how glass is made"]
COMMANDS = ["new tab", "turn the volume up", "close this tab", "open calculator", "go back in chrome", "mute", "ek naya tab kholo",
            "scroll down", "take a screenshot", "next tab"]


class Model:
    """Replies like Google does, with a limit, a delay or a fault."""

    def __init__(self, sim, per_minute=None, retry=1.0, daily=False, status=None, reply=None):
        self.per_minute, self.retry, self.daily, self.status, self.reply = per_minute, retry, daily, status, reply
        self.window: list[float] = []
        self.refused = self.answered = 0
        sim.google.plan = self

    def __call__(self, prompt, images):
        now = time.monotonic()
        if self.status:
            self.refused += 1
            return self.status, {"code": self.status, "message": "stand-in fault"}
        if self.daily or self.per_minute is not None:
            self.window = [t for t in self.window if now - t < self.retry]
            if self.daily or len(self.window) >= self.per_minute:
                self.refused += 1
                name = "GenerateRequestsPerDayPerProjectPerModel-FreeTier" if self.daily else "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
                details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": name}]}]
                if not self.daily:
                    details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": f"{self.retry}s"})
                return 429, {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Quota exceeded", "details": details}
            self.window.append(now)
        self.answered += 1
        if self.reply is not None:
            return self.reply
        topic = next((q for q in QUESTIONS if q in prompt.lower()), "it")
        return ("ANSWER " if "PLAN <JSON" in prompt else "") + f"Here is {topic}."


async def speak(sim, mac, text):
    sim.heard["text"] = text
    live, before = mac.session.live, mac.session.live.turn
    await mac.ws.send(HEADER.pack(2, 0, 0) + SPEECH)
    async with asyncio.timeout(5):
        while live.turn == before or (live.worker and not live.worker.done()):
            await asyncio.sleep(0.002)


async def settle(mac, timeout=30.0):
    s, quiet, end = mac.session, 0, time.monotonic() + timeout
    while quiet < 6 and time.monotonic() < end:
        live = s.live
        busy = (s.turn_busy() or any(not t.done() for t in [*s.read_jobs, *s.native_pending]) or s.spoken_queue
                or live is None or live.queue or live.pending or (live.worker and not live.worker.done()))
        quiet = 0 if busy else quiet + 1
        await asyncio.sleep(0.01)
    return quiet >= 6


def told(mac, start=0):
    return mac.said(start)


async def ten_commands(sim, mac):
    """Ten everyday commands in five seconds."""
    before = mac.desktop.state()
    start = time.monotonic()
    for text in COMMANDS:
        await speak(sim, mac, text)
        await asyncio.sleep(max(0, 0.5 - ((time.monotonic() - start) % 0.5)))
    done = await settle(mac)
    d = mac.desktop
    checks = {"idle": done, "volume": d.volume != 50 or d.muted, "muted": d.muted, "calculator": "Calculator" in d.running,
              "screenshot": d.shots == 1, "no model": not sim.google.prompts, "changed": d.state() != before}
    return checks, {"model_requests": len(sim.google.prompts), "seconds": round(time.monotonic() - start, 1)}


async def questions(sim, mac, model, gap=0.5, wait=40.0):
    """Ten questions in five seconds. Answered, told, or dropped without a word?"""
    start = time.monotonic()
    for q in QUESTIONS:
        await speak(sim, mac, q)
        await asyncio.sleep(gap)
    done = await settle(mac, wait)
    said = " \n".join(told(mac)).lower()
    answered = sum(f"here is {q}" in said for q in QUESTIONS)
    return done, answered, {"answered": answered, "of": len(QUESTIONS), "refused_by_server": model.refused,
                            "seconds": round(time.monotonic() - start, 1), "last_words": told(mac)[-1][:160] if told(mac) else ""}


async def burst_free_key(sim, mac):
    done, n, row = await questions(sim, mac, Model(sim, per_minute=3, retry=2.0))
    return {"idle": done, "all answered": n == 10}, row


async def day_used_up(sim, mac):
    model = Model(sim, daily=True)
    await speak(sim, mac, QUESTIONS[0])
    done = await settle(mac)
    said = " ".join(told(mac)).lower()
    asked = model.refused
    await speak(sim, mac, "open calculator")
    await settle(mac)
    return ({"idle": done, "told about the limit": bool(re.search(r"limit|quota|used up|tomorrow|today", said)), "few requests": asked <= 4,
             "local commands still work": "Calculator" in mac.desktop.running}, {"requests": asked, "last_words": said[-200:]})


async def no_network(sim, mac):
    sim.cfg.base_urls["gemini"] = "http://127.0.0.1:9/v1beta"
    await speak(sim, mac, QUESTIONS[0])
    began = time.monotonic()
    done = await settle(mac)
    took = time.monotonic() - began
    said = " ".join(told(mac)).lower()
    await speak(sim, mac, "close this tab")
    await settle(mac)
    return ({"idle": done, "told": bool(re.search(r"connect|network|internet|offline|reach", said)), "local commands still work": len(mac.desktop.tabs) == 3},
            {"seconds": round(took, 1), "last_words": said[-200:]})


async def server_errors(sim, mac):
    model = Model(sim, status=503)
    await speak(sim, mac, QUESTIONS[0])
    done = await settle(mac)
    said = " ".join(told(mac)).lower()
    return {"idle": done, "told": bool(said)}, {"requests": model.refused, "last_words": said[-200:]}


async def broken_replies(sim, mac):
    rows = {}
    for name, reply in {"empty": "", "half a plan": 'PLAN ["a', "nonsense": "\u0000}{<<", "unknown word": "FLY to the moon", "wrong command": "DO rm -rf /"}.items():
        Model(sim, reply=reply)
        start, before = len(mac.events), mac.desktop.state()
        await speak(sim, mac, "skyfall " + QUESTIONS[0])
        rows[name] = await settle(mac) and bool(told(mac, start)) and mac.desktop.state() == before
    return rows, {}


async def slow_model(sim, mac):
    """A question that takes four seconds must not hold up a command."""
    release = asyncio.Event()
    Model(sim)
    sim.google.late = release.wait
    await speak(sim, mac, QUESTIONS[0])
    await asyncio.sleep(0.2)
    began = time.monotonic()
    await speak(sim, mac, "close this tab")
    while len(mac.desktop.tabs) == 4 and time.monotonic() - began < 3:
        await asyncio.sleep(0.002)
    took = time.monotonic() - began
    closed = len(mac.desktop.tabs) == 3
    release.set()
    done = await settle(mac)
    said = " ".join(told(mac)).lower()
    return {"idle": done, "command ran meanwhile": closed, "answer still came": "here is" in said}, {"command_ms": round(took * 1000)}


async def interrupted(sim, mac):
    """"Stop" while the model is still thinking."""
    release = asyncio.Event()
    Model(sim)
    sim.google.late = release.wait
    await speak(sim, mac, QUESTIONS[0])
    await asyncio.sleep(0.2)
    start, began = len(mac.events), time.monotonic()
    await speak(sim, mac, "stop")
    done = await settle(mac, 3)
    took = time.monotonic() - began
    release.set()
    await asyncio.sleep(0.3)
    return ({"idle": done, "answer did not come": "here is" not in " ".join(told(mac, start)).lower()}, {"stop_ms": round(took * 1000)})


SCENARIOS = {
    "ten commands in five seconds": ten_commands, "ten questions, key allows 3 per 2 s": burst_free_key, "daily quota used up": day_used_up,
    "no network": no_network, "server errors (503)": server_errors, "broken model replies": broken_replies,
    "command during a slow answer": slow_model, "stop during a slow answer": interrupted,
}


async def run(name):
    GEMINI.clear()
    async with Simulation() as sim:
        async with sim.client() as mac:
            checks, numbers = await SCENARIOS[name](sim, mac)
        return checks, numbers


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=SCENARIOS)
    ap.add_argument("--json", metavar="FILE")
    args = ap.parse_args(argv)
    out, bad = {}, 0
    print("| scenario | result | numbers |\n|---|---|---|")
    for name in [args.only] if args.only else SCENARIOS:
        try:
            checks, numbers = asyncio.run(asyncio.wait_for(run(name), 90))
        except Exception as exc:  # noqa: BLE001 - a crash is a result here
            checks, numbers = {type(exc).__name__ + ": " + str(exc)[:120]: False}, {}
        failed = [k for k, ok in checks.items() if not ok]
        bad += bool(failed)
        out[name] = {"failed": failed, **numbers}
        print(f"| {name} | {'pass' if not failed else 'FAIL: ' + ', '.join(failed)} | {', '.join(f'{k} {v}' for k, v in numbers.items())} |", flush=True)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
