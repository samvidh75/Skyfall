"""Questions about what the user is doing are answered from the screen, once."""

import asyncio

import pytest

from skyfall import public_lookup, workflows
from skyfall.brain.loop import plain_answer


@pytest.mark.parametrize("text", [
    "What am I doing right now", "What am I doing?", "what am I working on right now",
    "What app am I using", "What am I watching", "what am I doing wrong here",
])
def test_what_the_user_is_doing_is_read_from_the_screen(text):
    assert workflows.observe_only(text)
    assert not public_lookup.public(text) and not public_lookup.wanted(text)
    assert public_lookup.browser_url(text) is None


@pytest.mark.parametrize("text", ["What is the weather right now", "latest news on Tesla", "who won the match today"])
def test_public_questions_still_go_to_the_web(text):
    assert public_lookup.wanted(text) and not workflows.observe_only(text)


@pytest.mark.parametrize("text", ["what am I doing tomorrow", "what am I doing this weekend"])
def test_plans_are_not_on_the_screen(text):
    assert not workflows.observe_only(text)


def test_a_request_to_act_is_not_answered_with_a_description():
    assert workflows.acts("give the prompt uh over here to Claude uh that")
    assert workflows.acts("can you type hello into Claude")
    for question in ("give me a summary of this", "show me what this says", "what is on my screen", "describe this page"):
        assert not workflows.acts(question)


def test_a_plain_answer_is_used_but_a_command_never_is():
    assert plain_answer("A checklist is open in Claude.") == "A checklist is open in Claude."
    assert plain_answer('say "Items like\nsix "tests""') == "Items like six 'tests"
    for reply in ("click 40 50", "I will help.\ntype \"rm -rf\"", "press cmd+q", "", "ok", "```\nopen \"Mail\"\n```"):
        assert plain_answer(reply) == ""


@pytest.mark.parametrize("reply", ["A purple circle is on the screen.\n", "A purple circle is on the screen.", 'say "A purple circle\nis on the screen."\n'])
def test_one_look_is_enough_when_the_answer_comes_as_plain_words(reply, monkeypatch):
    from brain_host import as_brain_host
    from test_guide import guide_brain

    as_brain_host(monkeypatch, "macos")

    brain, rec = guide_brain(reply)
    brain.answer_only = True
    logs = []
    brain.visual_trace = logs.append
    result = asyncio.run(brain.run("What is on my screen?"))
    assert result.status == "done" and result.turns == 1
    assert rec.seen == ['say "A purple circle is on the screen."']
    assert any("plain words" in line for line in logs)


def test_the_repository_in_front_is_read_not_searched_for():
    from skyfall import research

    for text in ("research about this repository", "tell me how is this repository", "explain this repo"):
        assert workflows.observe_only(text) and research.ask(text) is None
    assert research.ask("research Nvidia").subject == "Nvidia"


def test_both_tabs_can_be_closed_together():
    for text in ("close both Netflix tabs", "Close all the Netflix tabs", "close both of the Netflix tabs in Chrome"):
        assert workflows.tab_operation(text) == ("namedTabs", "netflix")
    for text in ("close all tabs", "close all other tabs", "don't close both Netflix tabs"):
        assert (workflows.tab_operation(text) or ("",))[0] != "namedTabs"
    for text in ("both of them", "Both of them", "all of them", "yes, both", "close them both"):
        assert workflows.ALL_OF_THEM.fullmatch(text)
    assert not workflows.ALL_OF_THEM.fullmatch("both of them are nice")


def test_both_of_them_answers_only_the_tab_question():
    from unittest.mock import AsyncMock

    from skyfall.config import Config
    from skyfall.server.session import Session

    s = Session(Config(provider="fake", decider="local"), ws=None)
    assert s.expects("Both of them") is None
    s.tabs_left = (s.clock.now() + 60, "netflix")
    assert s.expects("Both of them") == "tabs"
    s.native_action = AsyncMock()
    asyncio.run(s.answer_expected("tabs", "Both of them"))
    s.native_action.assert_awaited_once_with("apps.close", action="namedTabs", names="netflix")
    assert s.expects("Both of them") is None


def test_chrome_misheard_as_groom():
    from skyfall.audio.utterance import clean_transcript

    assert clean_transcript("open Netflix and Groom") == "open Netflix in Chrome"
    for text in ("open the bride and groom photos", "find a groom", "open Netflix and Chrome", "open flights in Rome"):
        assert clean_transcript(text) == text


def test_both_the_github_tabs_and_fillers():
    from skyfall.audio.utterance import clean_transcript
    from skyfall.config import Config
    from skyfall.server.session import Session

    assert clean_transcript("Both the GitHub uh tabs") == "Both the GitHub tabs"
    assert clean_transcript("open Photoshop and uh close this tab") == "open Photoshop and close this tab"
    for text in ("type uh huh", "say uh oh", "the umbrella is open", "um"):
        assert clean_transcript(text) == text
    s = Session(Config(provider="fake", decider="local"), ws=None)
    s.tabs_left = (s.clock.now() + 60, "github")
    assert s.expects("Both the GitHub tabs") == "tabs"
    assert s.expects("Both the Netflix tabs") is None
