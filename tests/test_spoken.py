"""Everyday commands in people's own words (spoken.py, concepts.py), and the
wordings Bossmouse learns."""

import asyncio

import brain_host
import pytest
from sim_mac import Simulation
from sim_phrases import CHROME, SAFARI, SHOP

from skyfall import adaptive, reason
from skyfall.spoken import lesson, nearly, understand, several


@pytest.mark.parametrize("text, command, control", [
    ("close this tab", "close this tab", ""),
    ("ye tab band karo", "close this tab", ""),
    ("hey Bossmouse, could you kill Spotify please", "quit Spotify", ""),
    ("ditch the budget 2026 tab", "close the budget 2026 tab", ""),
    ("quarterly plan tab", "switch to the quarterly plan tab", ""),
    ("awaaz thodi badhao", "volume up", "volume_up"),
    ("set the volume to 40 percent", "volume 40", "volume_set"),
    ("volume 250", "volume 100", "volume_set"),
    ("i can't hear it", "volume up", "volume_up"),
    ("isko minimize karo", "minimize this window", "minimize"),
    ("force quit spotify", "force quit spotify", "force_quit"),
    ("put netflix on", "open netflix", ""),
    ("youtube pe tum hi ho chalao", "play tum hi ho on youtube", ""),
    ("google Best Laptops 2026", "search google for Best Laptops 2026", ""),
])
def test_one_wording(text, command, control):
    said = understand(text)
    assert (said.text, said.control) == (command, control)


@pytest.mark.parametrize("text", [
    "don't close this tab", "he closed the tab", "how do I close a tab", "close the door", "usne tab band kar diya", "i like youtube",
    "upar wale room mein hai", 'type "close this tab"', "delete my essay", "start the car", "kill the lights", "close the tab and email Anna",
    "send this", "buy it", "", "  ", "x" * 500, "close\nthis tab",
])
def test_not_a_command(text):
    assert understand(text) is None


def test_the_canonical_wording_means_itself():
    for text in ("close this tab", "new tab", "reopen the closed tab", "next tab", "previous tab", "open netflix", "quit spotify", "quit this app",
                 "minimize this window", "hide this app", "full screen", "scroll down", "scroll up", "scroll to the top", "scroll to the bottom",
                 "go back", "go forward", "reload", "volume up", "volume down", "mute", "unmute", "pause", "resume", "next song", "previous song",
                 "take a screenshot", "close the budget tab", "switch to the budget tab", "play tum hi ho on youtube", "exit full screen",
                 "search google for best laptops", "brightness up", "brightness down", "lock the screen", "show the desktop"):
        assert understand(text).text == text


def test_a_model_may_only_name_known_commands_with_the_users_words():
    assert reason.parse("DO close this tab", "this one is done for") == reason.Route("do", "close this tab")
    assert reason.parse("DO open netflix", "chuck netflix on the telly").value == "open netflix"
    for reply, request in (("DO rm -rf /", "tidy up"), ("DO quit spotify", "stop that noise"), ("DO force quit netflix", "kill netflix dead"),
                           ("DO close the payroll tab", "shut that thing")):
        assert reason.parse(reply, request) == reason.Route("desktop")


def test_a_lesson_keeps_names_out():
    assert lesson("Bossmouse, chuck Netflix on the telly", "open netflix") == ("chuck {} on the telly", "open {}")
    assert lesson("surface my budget tab", "switch to the budget tab") == ("surface my {} tab", "switch to the {} tab")
    assert lesson("wipe it", "close this tab") == ("wipe it", "close this tab")
    assert lesson("chuck it on", "open netflix") is None  # the name was not in it
    assert lesson("mail anna@example.com", "reload") is None
    taught = {"chuck {} on the telly": "open {}"}
    assert understand("chuck spotify on the telly", taught).text == "open spotify"
    assert understand("chuck a potato on the telly", taught) is None


def test_wordings_are_counted_kept_and_cleared(tmp_path):
    add = lambda command, need=1: adaptive.wordings(tmp_path, "add", "wipe it", command, need)  # noqa: E731
    assert add("close this tab", 2) == {}
    assert add("mute", 2) == {}  # another meaning starts over
    assert add("mute", 2) == {"wipe it": "mute"}
    assert adaptive.wordings(tmp_path, "load") == {"wipe it": "mute"}
    adaptive.update(tmp_path, "clear")
    assert adaptive.wordings(tmp_path, "load") == {}


def test_near_misses_are_worth_a_question():
    assert nearly("proceed to the next tab") and nearly("spotify ko thoda band")
    assert not nearly("what is the capital of france") and not nearly("")


def run(scenario):
    async def go():
        async with Simulation() as sim:
            await scenario(sim)

    asyncio.run(asyncio.wait_for(go(), 40))


async def learns(mac):
    await mac.send("conversation.memory", enabled=True, learning=True)
    while not mac.session.learning:
        await asyncio.sleep(0.002)


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA_DIR", str(tmp_path))
    brain_host.as_brain_host(monkeypatch, "macos")


def test_this_tab_is_the_one_in_front():
    async def scenario(sim):
        for front in (CHROME, SAFARI, SHOP):
            async with sim.client(front) as mac:
                r = await sim.say(mac, "close this tab")
                assert r.asked == 0
                assert len(r.before.tabs) - len(mac.desktop.tabs) == (front == CHROME)
                if front != CHROME:
                    assert mac.desktop.count(front) == r.before.count(front) - 1

    run(scenario)


def test_a_wording_the_model_explained_is_known_the_next_time(tmp_path):
    async def scenario(sim):
        sim.cfg.data_dir = str(tmp_path)
        sim.google.plan = lambda prompt, images: "DO open netflix"
        async with sim.client() as mac:
            await learns(mac)
            r = await sim.say(mac, "skyfall chuck netflix on the telly")
            assert r.asked == 1 and "netflix.com" in mac.desktop.urls[-1]
            r = await sim.say(mac, "chuck netflix on the telly")
            assert r.asked == 0 and len(mac.desktop.urls) == 2
        async with sim.client() as mac:  # and after a restart
            await learns(mac)
            r = await sim.say(mac, "chuck netflix on the telly")
            assert r.asked == 0 and "netflix.com" in mac.desktop.urls[-1]
            await sim.say(mac, "no not that")
            assert mac.session.wordings == {}

    run(scenario)


def test_closing_is_learned_the_second_time(tmp_path):
    async def scenario(sim):
        sim.cfg.data_dir = str(tmp_path)
        sim.google.plan = lambda prompt, images: "DO close this tab"
        async with sim.client() as mac:
            await learns(mac)
            asked = [(await sim.say(mac, "skyfall vanquish this tab")).asked for _ in range(3)]
            assert asked == [1, 1, 0] and len(mac.desktop.tabs) == 1

    run(scenario)


def test_saying_it_again_in_other_words_teaches_the_first_ones(tmp_path):
    async def scenario(sim):
        sim.cfg.data_dir = str(tmp_path)
        async with sim.client() as mac:
            await learns(mac)
            for _ in range(2):
                r = await sim.say(mac, "zip along rightish")
                assert r.before.state() == r.after.state()  # overheard speech stays here
                await sim.say(mac, "next tab")
            r = await sim.say(mac, "zip along rightish")
            assert r.asked == 0 and mac.desktop.selected == (r.before.selected + 1) % len(mac.desktop.tabs)

    run(scenario)


def test_nothing_is_learned_when_learning_is_off(tmp_path):
    async def scenario(sim):
        sim.cfg.data_dir = str(tmp_path)
        sim.google.plan = lambda prompt, images: "DO open netflix"
        async with sim.client() as mac:
            asked = [(await sim.say(mac, "skyfall chuck netflix on the telly")).asked for _ in range(2)]
            assert asked == [1, 1]
        assert not list(tmp_path.glob("*.sqlite"))

    run(scenario)


@pytest.mark.parametrize("text, want", [
    ("lower the sound and close the tab", ["volume down", "close this tab"]),
    ("Netflix chalao, Spotify ko band karo", ["open netflix", "close spotify"]),
    ("mute it, then go back and then take a screenshot", ["mute", "go back", "take a screenshot"]),
])
def test_several_in_one_breath(text, want):
    assert [x.casefold() for x in several(text)] == want


@pytest.mark.parametrize("text", [
    "open netflix and mute it and close this tab", "don't mute it and close the tab", "close the tab and tell me a joke", "salt and pepper", "close this tab",
    "he said mute it and close the tab", "never google that and close the tab", "",
])
def test_not_several(text):
    assert several(text) is None


def test_never_is_never_a_search():
    assert understand("never best laptops google karo") is None and understand("don't google best laptops") is None
    assert understand("close this tab 😀").text == "close this tab"
