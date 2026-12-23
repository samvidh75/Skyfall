"""One setting asked for and read back from the control itself needs no second model call."""
import asyncio
import time
from types import SimpleNamespace as NS

import pytest

from skyfall.brain import loop
from skyfall.commands import parse_line
from skyfall.elements import ElementTable


def el(role, title, value=""):
    return {"role": role, "title": title, "value": value, "x": 1, "y": 1, "w": 9, "h": 9}


def proved(task, line, before, after, did=1, fresh=True):
    old = ElementTable("t1", 1, 100, 100, before)
    now = ElementTable("t2", 2, 100, 100, after)
    now.read = time.monotonic() + (60 if fresh else -60)
    me = NS(task=task, _last_mutating_cmd=parse_line(line, elements=old), _did=["x"] * did,
            _needs_proof=lambda: False, elements=NS(latest=now))
    return asyncio.run(loop.Brain._reads_back(me))


VOLUME = {1: el("AXSlider", "Volume", "20")}
AGREE = {1: el("AXCheckBox", "I agree", "0")}


@pytest.mark.parametrize("task,line,before,after", [
    ("set the volume to 80", 'type #1 "80"', VOLUME, {5: el("AXSlider", "Volume", "80")}),
    ("tick the I agree box", "press #1", AGREE, {1: el("AXCheckBox", "I agree", "1")}),
    ("untick I agree", "press #1", {1: el("AXCheckBox", "I agree", "1")}, AGREE),
])
def test_proved(task, line, before, after):
    assert proved(task, line, before, after)


@pytest.mark.parametrize("task,line,before,after,more", [
    ("set the volume to 80", 'type #1 "80"', VOLUME, {1: el("AXSlider", "Volume", "79")}, {}),
    ("set the volume to 80", 'type #1 "8"', VOLUME, {1: el("AXSlider", "Volume", "8")}, {}),
    ("set the brightness to 80", 'type #1 "80"', VOLUME, {1: el("AXSlider", "Volume", "80")}, {}),
    ("tick the I agree box", "press #1", AGREE, AGREE, {}),
    ("set the volume to 80 and save", 'type #1 "80"', VOLUME, {1: el("AXSlider", "Volume", "80")}, {}),
    ("set the volume to 80", 'type #1 "80"', VOLUME, {1: el("AXSlider", "Volume", "80")}, {"did": 2}),
    ("set the volume to 80", 'type #1 "80"', VOLUME, {1: el("AXSlider", "Volume", "80")}, {"fresh": False}),
])
def test_everything_else_is_looked_at(task, line, before, after, more):
    assert not proved(task, line, before, after, **more)
