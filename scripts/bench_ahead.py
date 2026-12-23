"""How much `expect` saves on a task across several screens (brain/ahead.py).

The real session, planner loop and safety gate, with a scripted planner that
answers after 1.2 s and a stand-in Notes app that shows its next screen 50 ms
after an action. It shows what a plan written ahead saves. It does not show how
often a real model writes one.

    PYTHONPATH=src:tests python scripts/bench_ahead.py
"""

import statistics

from _pytest.monkeypatch import MonkeyPatch
from brain_host import as_brain_host
from test_ahead import AHEAD, STEPS, run

RUNS, DELAY = 5, 1.2

if __name__ == "__main__":
    for name, script in (("one screen per reply", STEPS), ("planned ahead", [AHEAD])):
        took, calls = [], 0
        for _ in range(RUNS):
            with MonkeyPatch.context() as patch:
                as_brain_host(patch, "macos")
                _, prompts, _, state, seconds = run(patch, script, delay=DELAY)
            assert state == "done", state
            took.append(seconds)
            calls = len(prompts)
        print(f"{name}: {calls} model calls, median {statistics.median(took):.2f} s ({min(took):.2f} to {max(took):.2f}, {RUNS} runs)")
