"""A run closed the user's whole Chrome window: every close button was called "Close"."""
from types import SimpleNamespace as NS

import pytest

from skyfall.brain import loop
from skyfall.commands import parse_line


def closes(task, name="", line="click 5 5"):
    me = NS(task=task, _pressed_name=lambda cmd: (name, ""))
    return loop.Brain._closes_other(me, parse_line(line))


@pytest.mark.parametrize("task,name", [
    ("close the Netflix tab", "Close tab: Netflix - Home"),
    ("close all the tabs", "Close tab: Inbox"),
    ("close both of them", "Close tab: GitHub"),
    ("close this tab", "Close tab: Inbox"),
    ("close the window", "Close window"),
    ("close the Second page tab", "Close tab: Second page"),
    ("close the pop-up", "Close"),
])
def test_what_was_asked_is_closed(task, name):
    assert closes(task, name) == ""


@pytest.mark.parametrize("task,name", [
    ("close the Second page tab", "Close window"),
    ("close the Second page tab", "Close tab: Inbox (3)"),
    ("close the Netflix tab", "Close tab: My bank"),
    ("play the first video", "Close tab: YouTube"),
    ("play the first video", "Close window"),
])
def test_anything_else_stays_open(task, name):
    assert closes(task, name)



@pytest.mark.parametrize("task,name,refused", [
    ("open my newest email", "Delete", True),
    ("draft a reply to Dana, don't act on it yet", "Send", False),  # a reply is asked for: the gate asks the user about sending
    ("find the price of this phone", "Buy now", True),
    ("turn on dark mode", "Log out", True),
    ("turn on dark mode", "Quit Slack", True),
    ("delete the second message", "Delete", False),
    ("ask ChatGPT for a poem", "Send message", False),
    ("open the Posts tab", "Posts", False),
    ("open the newest post", "Post by Dana", False),
    ("cut out the product", "Remove background", False),
    ("sign out of this account", "Sign out", False),
    ("order a pizza", "Place order", False),
])
def test_what_cannot_be_taken_back_was_asked_for(task, name, refused):
    me = NS(task=task, _pressed_name=lambda cmd: (name, ""))
    assert bool(loop.Brain._unasked(me, parse_line("click 5 5"))) is refused


def test_nothing_closed_is_not_called_closed():
    me = NS(_acted=False, _pressed=False, _look=None, cfg=NS(dry_run=False, guide=False))
    assert "didn’t find it open" in loop.Brain._honest(me, "Closed the Second page tab.")
    me._acted = True
    assert loop.Brain._honest(me, "Closed the Second page tab.") == "Closed the Second page tab."
