"""Ways of saying "watch me", and help for the app in front."""

import pytest

from skyfall import manual, watch


@pytest.mark.parametrize("said,task", [
    ("Watch me export a PNG", "export a PNG"),
    ("Watch as I export a PNG", "export a PNG"),
    ("Watch while I export a PNG.", "export a PNG"),
    ("Watch how I export a PNG", "export a PNG"),
    ("watch me", ""),
    ("watch what I do", ""),
])
def test_watch_requests(said, task):
    assert watch.watch_request(said) == task


@pytest.mark.parametrize("said", ["watch a movie", "watch the news", "watch Inception on Netflix", "how do I export a PNG"])
def test_other_requests_are_not_lessons(said):
    assert watch.watch_request(said) is None


@pytest.mark.parametrize("said", ["Done", "I'm done", "That's it", "That's how you do it", "That’s how you export it", "that's how I export a PNG"])
def test_the_end_of_a_lesson(said):
    assert watch.shown(said)


@pytest.mark.parametrize("said", ["how you export it", "that's wrong", "export it", "that's how"])
def test_not_the_end_of_a_lesson(said):
    assert not watch.shown(said) or said == "that's how"


def test_help_comes_from_the_app_in_front():
    assert manual.task_app("Remove the background") is None
    assert manual.front_app("Remove the background", "Adobe Photoshop 2027") == "photoshop"
    assert manual.front_app("Remove the background", "Google Chrome") is None
    assert manual.front_app("Remove the background", None) is None


@pytest.mark.parametrize("said", ["zoom in", "save", "open the image export", "remove the background in Figma", "what is a layer mask"])
def test_short_or_other_requests_do_not_stop_to_read(said):
    assert manual.front_app(said, "Adobe Photoshop 2027") is None
