"""The hard moments of scripts/bench_scenarios.py, as tests, and the accuracy
the everyday commands must keep (scripts/bench_sim.py)."""

import asyncio
import importlib.util
from pathlib import Path

import brain_host
import pytest
from sim_phrases import CASES, FRESH, FRESH2, FRESH3, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3, NOTHING, phrases

from skyfall.spoken import understand

_spec = importlib.util.spec_from_file_location("bench_scenarios", Path(__file__).parents[1] / "scripts" / "bench_scenarios.py")
bench_scenarios = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench_scenarios)


@pytest.mark.parametrize("name", bench_scenarios.SCENARIOS)
def test_scenario(name, monkeypatch, tmp_path):
    brain_host.as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("SKYFALL_DATA_DIR", str(tmp_path))
    checks, numbers = asyncio.run(asyncio.wait_for(bench_scenarios.run(name), 60))
    assert all(checks.values()), (checks, numbers)


@pytest.mark.parametrize("said, floor", [
    ([p for c in CASES for p in phrases(c.phrases)], 0.95),
    ([p for v in FRESH.values() for p in phrases(v)], 0.88),
    ([p for v in FRESH2.values() for p in phrases(v)], 0.88),
    ([p for v in FRESH3.values() for p in phrases(v)], 0.60),
], ids=["cases", "round 1", "round 2", "round 3"])
def test_everyday_wordings_stay_understood(said, floor):
    known = sum(understand(p) is not None for p in said)
    assert known / len(said) >= floor


def test_ordinary_talk_is_left_alone():
    talk = [p for text in (NOTHING, FRESH_NOTHING, FRESH_NOTHING2, FRESH_NOTHING3) for p in phrases(text)]
    assert [p for p in talk if understand(p)] == []
