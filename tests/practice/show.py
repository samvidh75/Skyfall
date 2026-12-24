"""Type any request and watch every layer decide, on the practice computer only.

    ./practice "make it darker and play the longest video"
    ./practice --seed 12 --front Mail            another computer, another app in front
    ./practice --then "no, the other one" "..."  say something while it works
    ./practice --task 7 4                        a made-up task of level 7 with its own check
    ./practice --score                           the score table: 30 hidden tasks with the real Gemini (--each N for more)

Nothing here can reach a real app: the brain is connected to a made-up desk.
The model is the real Gemini. Its key comes from GEMINI_API_KEY, or is asked
for without being shown, and is neither kept nor printed.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import getpass
import os
import sys
import time
from contextlib import redirect_stderr, redirect_stdout

MODEL = "gemini-3.1-flash-lite"
EVENTS = {  # what the brain logs, by layer
    "heard_during_run": ("L1 input", lambda f: "you said something while it works"),
    "press_not_repeated": ("L8 recover", lambda f: "the same press again was stopped: it was delivered before"),
    "sent_again": ("L8 recover", lambda f: "cause: the app missed the press. It is sent once more"),
    "repeat_skipped": ("L8 recover", lambda f: "the same way failed twice: closed for this task"),
    "another_route": ("L8 recover", lambda f: f"another way is needed (number {f.get('n')})"),
    "done_check": ("L7 check", lambda f: f"“done” refused: {f.get('reason')}"),
    "done_look": ("L7 check", lambda f: f"looked at the finished screen: {f.get('answer')}"),
    "turn_retry": ("L8 recover", lambda f: "the reply could not be used, the same turn again"),
    "held_back": ("L9 finish", lambda f: "a claim without proof was not said aloud"),
}


async def gemini(key: str, model: str, prompt: str, images) -> str:
    import httpx

    parts = [{"text": prompt}, *images]
    async with httpx.AsyncClient(timeout=60) as web:
        for wait in (4, 12, 30, 0):
            r = await web.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                               headers={"x-goog-api-key": key}, json={"contents": [{"role": "user", "parts": parts}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 3000}})
            if r.status_code not in (429, 503) or not wait:
                break
            await asyncio.sleep(wait)
    if r.status_code != 200:
        error = (r.json().get("error") or {}) if r.headers.get("content-type", "").startswith("application/json") else {}
        return r.status_code, {"code": r.status_code, "message": str(error.get("message", "no answer"))[:200], "status": error.get("status", "")}
    return "".join(p.get("text", "") for c in r.json().get("candidates", []) for p in c.get("content", {}).get("parts", []))


async def run(words: str, then: str, desk, think, out, right=None) -> dict:
    """Say `words` to the brain on `desk` and tell `out` what each layer does."""
    from practice import machine
    from practice.desk import practice
    from skyfall.brain.loop import Brain
    from skyfall.providers import limits

    limits.GEMINI.clear()
    began, calls, shown = time.monotonic(), 0, {"board": 0, "log": 0, "state": machine.real(copy.deepcopy(desk.state()))}
    brains: list = []

    def tell(layer, text):
        for i, line in enumerate(str(text).split("\n")):
            out(f"{layer if not i else '':<14} {line}")

    def catch_up(mac):
        """What was understood, done and changed since the last look."""
        board = brains[-1].board if brains else None
        for layer, text in (board.log[shown["board"]:] if board else []):
            tell(layer, text)
        shown["board"] = len(board.log) if board else 0
        for entry in mac.log[shown["log"]:]:
            line, wrong = str(entry[1]), entry[2]
            if not line.startswith(("say", "note", "done")):
                tell("L6 act", line + (f"   -> {wrong}" if wrong not in ("", True, None) else ""))
        shown["log"] = len(mac.log)
        now = machine.real(copy.deepcopy(desk.state()))
        for d in machine.differences(now, shown["state"])[:8]:
            tell("   changed", d.replace("should be ", "now ").replace(", is ", ", before "))
        shown["state"] = now

    old = Brain._log

    def log(self, type_, **f):
        if self not in brains:
            brains.append(self)
            shown["board"] = 0
        if type_ in EVENTS:
            layer, say = EVENTS[type_]
            tell(layer, say(f))
        return old(self, type_, **f)

    Brain._log = log
    said: list[str] = []
    try:
        async with practice(desk) as (sim, mac):
            interrupt = None

            async def model(prompt, images):
                nonlocal calls, interrupt
                catch_up(mac)
                calls += 1
                looking = prompt.startswith("You check whether")
                table = prompt.count("\n#")
                tell("L2 see" if not looking else "L7 check", f"{desk.where or desk.front}: {table} controls by name, {len(images)} picture(s)" if not looking
                     else "asks: does the finished screen show every part?")
                if then and calls == 2 and interrupt is None:
                    interrupt = asyncio.create_task(speak())
                t = time.monotonic()
                reply = think(prompt, images)
                reply = await reply if asyncio.iscoroutine(reply) else reply
                tell("AI call", f"number {calls}, {time.monotonic() - t:.1f} s" + (f": error {reply[0]}, {reply[1]['message'][:120]}" if isinstance(reply, tuple) else ""))
                if isinstance(reply, str):
                    tell("L5 choose" if not looking else "L7 check", reply.strip())
                return reply

            async def speak():
                from sim_mac import SPEECH
                from skyfall.server.session import HEADER
                tell("L1 input", f"you, while it works: {then}")
                sim.heard["text"] = then
                await mac.ws.send(HEADER.pack(2, 0, 0) + SPEECH)

            sim.google.plan = model
            start = len(mac.events)
            tell("L1 input", f"you: {words}")
            await sim.say(mac, words, timeout=600)
            if interrupt:
                await interrupt
            catch_up(mac)
            said = [w for w in mac.said(start) if w]
            board = brains[-1].board if brains else None
            for p in board.parts if board else []:
                tell("L9 finish", f"[{'x' if p.proof else ' '}] {p.text}" + (f"   proof: {p.proof}" if p.proof else "   no proof"))
            tell("L9 finish", "Bossmouse says: " + (" / ".join(said) or "nothing"))
            if right:
                wrong = right()
                tell("RESULT", "right" if not wrong else "wrong: " + "; ".join(wrong)[:600])
            tell("RESULT", f"{calls} AI calls, {time.monotonic() - began:.0f} s")
    finally:
        Brain._log = old
    return dict(calls=calls, said=said)


def main():
    ap = argparse.ArgumentParser(prog="practice", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("request", nargs="*", help="what you would say")
    ap.add_argument("--then", default="", help="what you say while it works")
    ap.add_argument("--seed", type=int, default=1, help="which practice computer")
    ap.add_argument("--front", default="", help="the app in front, for example Mail, Music, 'Google Chrome'")
    ap.add_argument("--task", nargs=2, type=int, metavar=("LEVEL", "SEED"), help="a made-up task with its own check")
    ap.add_argument("--solver", action="store_true", help="with --task: no AI, the built-in solver answers")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--score", action="store_true", help="give the real Gemini the hidden tasks and print the score table")
    ap.add_argument("--each", type=int, default=3, help="with --score: tasks for each level")
    ap.add_argument("--apps", action="store_true", help="list the apps of this practice computer")
    a = ap.parse_args()

    import brain_host  # noqa: F401 - keeps the brain's files in a folder of its own
    from practice import machine

    if a.score:
        from practice import real

        key = os.environ.get("GEMINI_API_KEY") or getpass.getpass("Gemini API key (not shown, not kept): ")
        real.main(lambda prompt, images: gemini(key, a.model, prompt, images), a.model, a.each)
        return
    level, seed = a.task or (8, a.seed)
    task = machine.make(seed, level, trouble=bool(a.task))
    desk = task.desk
    if a.front:
        desk.open(a.front)
    if a.apps:
        print("\n".join(desk.apps))
        return
    words = " ".join(a.request) or (task.want if a.task else "") or input("What should it do? ")
    then = a.then or (task.then if a.task else "")
    if a.solver and a.task:
        think = machine.Solver(task)
    else:
        key = os.environ.get("GEMINI_API_KEY") or getpass.getpass("Gemini API key (not shown, not kept): ")

        def think(prompt, images):
            return gemini(key, a.model, prompt, images)
    screen = sys.stdout

    def out(line):
        print(line, file=screen, flush=True)

    out(f"Practice computer {seed}, {desk.where or desk.front} in front. Your real apps are not touched.")
    with open(os.devnull, "w") as quiet, redirect_stdout(quiet), redirect_stderr(quiet):
        asyncio.run(run(words, then, desk, think, out, task.right if a.task and not a.request else None))


if __name__ == "__main__":
    main()
