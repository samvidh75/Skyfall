# Plan

What Bossmouse still lacks, most valuable first. Rank = impact × how often it comes up ÷ effort, each 1 to 5, judged by the author; it is an ordering aid, not a measurement. Done items stay here with the proof.

## Open

| Rank | Gap | Impact | Often | Effort | Next step |
|---:|---|---:|---:|---:|---|
| 25 | Never run by hand on a real Mac with a real Gemini key | 5 | 5 | 1 | Needs you: [NEEDS_SAM.md](NEEDS_SAM.md) |
| 8 | About 3 in 10 new wordings are not understood without the model | 4 | 4 | 2 | Collect real misses from use, not more invented ones |
| 8 | Long tasks are slow: one picture per step | 5 | 5 | 3 | Check on a Mac that the model writes `expect` plans; then send only the changed part of the screen |
| 6.7 | Research quality is checked for support, not for being right | 5 | 4 | 3 | Judge 20 real reports by hand |
| 6 | Uploads in Background mode depend on the file dialog accepting keys | 4 | 4 | 3 | Try Instagram and YouTube on a Mac |
| 5.3 | Everyday jobs with no fixed skill: tidy Downloads, fill forms, join calls, compare prices, invoices | 4 | 4 | 3 | Add one scenario each, then fix what fails |
| 5 | Unknown apps and games depend on the model reading the screen | 5 | 3 | 3 | Record real runs, then tune |
| 4 | Speech recognition of Indian English and Hinglish is unmeasured | 4 | 5 | 5 | Record 100 real phrases |
| 3 | Pause and play are one key: “pause” starts music when none plays | 2 | 3 | 2 | Read the now-playing state where macOS allows |
| 2 | Cloud sync, scheduled cloud tasks, shared skills | 3 | 2 | 3 | Needs accounts and hosting |

## Done in this round

| Gap | Proof |
|---|---|
| A hijacked model could leak data in a link | `tests/test_hijacked_planner.py` |
| Every new screen cost a model call | `tests/test_ahead.py`, `scripts/bench_ahead.py` |
| A wrong “done” was believed for everyone without an OpenAI key | `tests/test_end_to_end.py` |
| Everyday commands failed in most wordings | [BENCHMARKS.md](BENCHMARKS.md): 13% before; 69% on wordings never tuned on |
| “Close this tab” in Photoshop or Safari | `tests/test_spoken.py`, `tests/test_reason.py` |
| No volume, brightness, media, window or screenshot control | `SystemControlTests.swift`, simulator |
| Questions were dropped at a rate limit | `ten questions` in `scripts/bench_scenarios.py` |
| New wordings were never learned | `tests/test_spoken.py` |
| “What will happen to NVIDIA?” got a headline, not a verdict | `tests/test_research.py` |
| An app you asked for opened behind the window in front | needs a look on a Mac |
| No automated check of the planner on GitHub | `.github/workflows/python.yml` |
