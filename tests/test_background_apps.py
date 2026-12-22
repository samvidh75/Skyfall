import pytest
from skyfall import instant


@pytest.mark.parametrize("text, names", [
    ("Open Clock and Dictionary in the background.", ["Clock", "Dictionary"]),
    ("open calculator and then Stickies", ["Calculator", "Stickies"]),
    ("Launch Chrome, Text Edit, and Notes!", ["Google Chrome","TextEdit","Notes"]),
    ("Open Clock then open Clock", ["Clock"]),
])
def test_background_launch(text, names):
    intent = instant.background_apps(text)
    assert intent.apps == tuple(names)
    assert instant.plan(intent, 100, 100) == [f'open "{name}"' for name in names]


@pytest.mark.parametrize("text", ["Don't open Clock", "open Clock and email Joe", "Open Clock then delete Notes",
                                  "Open Clock\nopen Chess", "Open /tmp/Chess", "Open Clock and Calculator and Maps and Notes and Chess",
                                  "Open Notes in the foreground", "open Clock and not Chess", "open Clock and then"])
def test_never_run_part_of_unrecognized_request(text):
    assert instant.background_apps(text) is None
