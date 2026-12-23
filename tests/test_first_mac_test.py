"""What went wrong in the first test on a real Mac, one case each."""

import brain_host
import pytest

from skyfall import heard, workflows
from skyfall.brain.loop import edits_picture
from skyfall.server.session import CALLED, CONTINUE, NO, SHOW_IT, YES
from skyfall.spoken import understand


@pytest.mark.parametrize("text", [
    "open the screenshot", "Open the screenshot that you took", "show me the last screenshot", "can you open the screenshot you just took",
    "where is the screenshot", "screenshot dikhao",
])
def test_open_the_screenshot_opens_it(text):
    said = understand(text)
    assert said and said.control == "show_screenshot"


@pytest.mark.parametrize("text", ["take a screenshot", "screenshot this page", "save a screenshot"])
def test_taking_one_still_takes_one(text):
    assert understand(text).control == "screenshot"


@pytest.mark.parametrize("text", [
    "I do not have access to your screen, files, or previous interactions, so I cannot open it.",
    "I'm sorry, but I can't see your screen.",
    "As a text model, I am unable to open files on your computer.",
    "I don't have the ability to control your browser.",
])
def test_a_reply_that_cannot_look_is_not_an_answer(text):
    assert workflows.blind(text)


@pytest.mark.parametrize("text", [
    "You cannot access a file after it is deleted from the disk.", "Cats can see well in the dark.",
    "I do not have a favourite colour.", "Press F12 to open the screen settings.",
])
def test_an_ordinary_answer_stays(text):
    assert not workflows.blind(text)


@pytest.mark.parametrize("text", ["remove the background of the product", "crop this", "undo that", "Resize the image to 1080 by 1080"])
def test_an_edit_is_work_not_a_question(text):
    assert workflows.acts_on_computer(text)


@pytest.mark.parametrize("wrong,right", [("Edvidia", "NVIDIA"), ("Envidia", "NVIDIA"), ("in vidia", "NVIDIA"), ("Tessla", "Tesla"),
                                         ("Mikrosoft", "Microsoft"), ("Netflicks", "Netflix")])
def test_misheard_names(wrong, right):
    assert heard.near(wrong) == right


@pytest.mark.parametrize("name", ["Tesla", "Ford", "Micron", "Evidence", "Nintendo", "Videocon", "Applied Materials", "cat"])
def test_other_real_names_are_left_alone(name):
    assert heard.near(name) is None


def test_picture_edits_need_to_be_seen():
    assert edits_picture("use photoshop to remove the background of the product")
    assert not edits_picture("open netflix")


def test_short_replies():
    for t in ("yes", "yes please", "use it", "go ahead", "haan"):
        assert YES.fullmatch(t), t
    for t in ("yesterday was fun", "yes but the other video"):
        assert not YES.fullmatch(t), t
    assert NO.fullmatch("no") and CONTINUE.fullmatch("continue") and CONTINUE.fullmatch("please continue with it")
    assert not CONTINUE.fullmatch("continue playing") and SHOW_IT.fullmatch("open it")
    assert CALLED.fullmatch("the video called beach day")["name"] == "beach day"
    assert CALLED.fullmatch("no, use the one called reel.mp4")["name"] == "reel.mp4"


# ------------------------------------------------- the same conversation again
def talk(monkeypatch, tmp_path, lines, plan, files=()):
    """Say `lines` one after another to the shipped brain."""
    import asyncio
    import os
    import time

    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    for name, days in files:
        f = home / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * 10)
        os.utime(f, (time.time() - days * 86400,) * 2)

    async def go():
        async with Simulation() as sim:
            sim.google.plan = plan
            async with sim.client() as mac:
                out = [await sim.say(mac, line, timeout=15) for line in lines]
                return out, mac, sim.google.prompts
    return asyncio.run(go())


def test_buy_milk_needs_no_approval(monkeypatch, tmp_path):
    steps = iter(['open "Notes"', "press cmd+n", 'type "buy milk"', 'say "Done."\ndone "note made"'])
    _, mac, _ = talk(monkeypatch, tmp_path, ["Open Notes, make a new note and write buy milk"], lambda p, n: next(steps, 'done "ok"') if n else "DESKTOP x")
    assert mac.asked_ok == [] and mac.desktop.typed == ['"buy milk"']


def test_open_it_after_a_screenshot(monkeypatch, tmp_path):
    out, mac, _ = talk(monkeypatch, tmp_path, ["take a screenshot", "open it"], lambda p, n: "ANSWER no")
    assert mac.desktop.shots == 1 and mac.desktop.shown == 1 and sum(r.asked for r in out) == 0


def test_yes_uses_the_old_video_and_does_the_upload(monkeypatch, tmp_path):
    out, _, prompts = talk(monkeypatch, tmp_path, ["Open Instagram, upload the video I just created", "yes"],
                           lambda p, n: 'say "ok"\ndone "ok"' if n else "DESKTOP x", [("Movies/reel.mp4", 12)])
    assert any("Shall I use it?" in s for s in out[0].said) and out[0].asked == 0
    assert out[1].asked and any("reel.mp4" in p and "upload the video" in p for p, _ in prompts)


def test_a_new_name_after_no_file(monkeypatch, tmp_path):
    out, _, prompts = talk(monkeypatch, tmp_path, ["Upload the video called holiday to Instagram", "beach day"],
                           lambda p, n: 'say "ok"\ndone "ok"' if n else "DESKTOP x", [("Movies/beach day.mov", 40)])
    assert any("What is it called?" in s for s in out[0].said)
    assert any("beach day.mov" in p for p, _ in prompts)


def test_a_reply_without_a_screen_becomes_work(monkeypatch, tmp_path):
    blind = "I do not have access to your screen, files, or previous interactions."
    out, _, prompts = talk(monkeypatch, tmp_path, ["Bossmouse, explain photosynthesis"], lambda p, n: 'say "It is on the page."\ndone "ok"' if n else blind)
    assert not any("do not have access" in s for s in out[0].said) and any(n for _, n in prompts)


def test_remove_the_background_acts_in_the_open_app(monkeypatch, tmp_path):
    out, _, prompts = talk(monkeypatch, tmp_path, ["Remove the background of the product"],
                           lambda p, n: 'say "I could not find the button."' if n else "ANSWER use an online tool like remove.bg")
    assert not any("remove.bg" in s for s in out[0].said) and any(n and "This changes a picture" in p for p, n in prompts)


def test_continue_goes_on_with_the_last_task(monkeypatch, tmp_path):
    out, _, prompts = talk(monkeypatch, tmp_path, ["Remove the background of the product", "continue"], lambda p, n: 'say "Stopped."' if n else "ANSWER what?")
    assert out[1].asked and "Remove the background of the product" in prompts[-1][0] and "continue this earlier task" in prompts[-1][0]
