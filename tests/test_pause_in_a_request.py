"""People stop in the middle of a request. What they say next belongs to it."""

import types

import pytest

from skyfall.audio.handsfree import HandsFree


def hands(before, gap=2.0, busy=False, acted=False):
    s = types.SimpleNamespace(turn_busy=lambda: busy, planning=types.SimpleNamespace(_acted=acted))
    h = HandsFree(s)
    h.said = (before, 100.0)
    return lambda text: h.going_on(text, 100.0 + gap)


@pytest.mark.parametrize("before,after,whole", [
    ("Open YouTube", "in Safari", "Open YouTube in Safari"),
    ("Find a flight", "from Delhi to Mumbai", "Find a flight from Delhi to Mumbai"),
    ("Open the settings and", "Turn on dark mode", "Open the settings and turn on dark mode"),
    ("Search for red shoes", "I mean blue shoes", "Search for red shoes, I mean blue shoes"),
    ("Can you", "Open Notes", "Can you open Notes"),
    ("Search for red shoes.", "Sorry, blue shoes", "Search for red shoes sorry, blue shoes"),
])
def test_goes_on(before, after, whole):
    assert hands(before)(after) == whole


@pytest.mark.parametrize("before,after", [
    ("Open YouTube", "Open Notes"),
    ("Open YouTube", "And play lofi music"),
    ("Open YouTube", "stop"),
    ("Open YouTube", "What is on my screen"),
    ("Close this tab", "in the other window"),
    ("Send the email", "to Dana"),
])
def test_is_a_request_of_its_own(before, after):
    assert hands(before)(after) is None


def test_too_late_to_belong_to_it():
    assert hands("Open YouTube", gap=4.5)("in Safari") is None


def test_what_must_not_happen_twice():
    assert hands("Send the email", busy=True, acted=True)("to Dana") is None
    assert hands("Send the email", busy=True, acted=False)("to Dana") == "Send the email to Dana"
