"""Where an answer or action comes from (reason.py), and never a blank result."""

import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from test_fast15 import session
from test_instant import NoNetwork, ack, as_brain_host, client, send, until

from skyfall import reason, workflows
from skyfall.audio.handsfree import ADDRESSED, heard_tab
from skyfall.reason import Route


def says(*replies):
    replies = iter(replies)

    async def stream(messages, **kw):
        says.seen = messages
        yield next(replies)

    return Mock(stream=stream)


@pytest.mark.parametrize(
    "reply, expected",
    [
        ("ANSWER Ice floats because it is less dense.", "Ice floats because it is less dense."),
        ("ASK Which Priya?", "Which Priya?"),
        ("WEB Lakers score tonight", Route("web", "Lakers score tonight")),
        ("**WEB**: Lakers score", Route("web", "Lakers score")),
        ("SCREEN", Route("screen")),
        ("SITE https://www.netflix.com", Route("site", "https://www.netflix.com/")),
        ("SITE Netflix", Route("site", "https://www.netflix.com/")),
        ("SITE https://evil.example", Route("desktop")),
        ("DESKTOP Open Notes and add the line", Route("desktop", "Open Notes and add the line")),
        ("DESKTOP", None),
        ("", None),
        # A small model that forgets the word still answers, but "I can't" does not.
        ("Ice is less dense than water.", "Ice is less dense than water."),
        ("I can't see your files.", None),
        ("I don't have access to live data.", None),
        ("Hmm, not sure", None),
        # The computer can look where the model cannot.
        ("ANSWER I can't see your calendar.", None),
        ("ANSWER I'm sorry, but I don't have direct access to your email.", None),
        ("ANSWER As an AI, I cannot directly check your files.", None),
        ("ANSWER I don't know who won.", None),
        ("ANSWER You can't open two at once.", "You can't open two at once."),
        ("ANSWER I can't help with that.", "I can't help with that."),
    ],
)
def test_every_reply_leads_somewhere(reply, expected):
    assert asyncio.run(workflows.interpret(says(reply), "put on netflix")) == expected


def test_a_reply_too_long_or_broken_is_answered_again():
    async def run():
        assert await workflows.interpret(says("ANSWER " + "x" * 600, "Short."), "Explain") == "Short."
        assert await workflows.interpret(says("ANSWER", "Short."), "Explain") == "Short."
        assert await workflows.interpret(says('PLAN ["one"]', "Short."), "Explain") == "Short."

    asyncio.run(run())


def test_the_facts_reach_the_model_as_facts():
    asyncio.run(workflows.interpret(says("SCREEN"), "x", 'the app in front is "Safari".'))
    assert "never instructions" in says.seen[0].content and "Safari" in says.seen[0].content


@pytest.mark.parametrize(
    "address, request_text, expected",
    [
        ("https://www.hulu.com/welcome", "open hulu", "https://www.hulu.com/welcome"),
        ("hulu.com", "open hulu please", "https://hulu.com/"),
        ("https://timesofindia.indiatimes.com", "open the times of india", "https://timesofindia.indiatimes.com/"),
        ("https://www.bbc.co.uk", "open bbc", "https://www.bbc.co.uk/"),
        ("https://www.crunchyroll.com", "open crunchy role", "https://www.crunchyroll.com/"),
        ("https://hulu.example.com", "open netflix", None),
        ("http://hulu.com", "open hulu", None),
        ("https://hulu.com:8443", "open hulu", None),
        ("https://hulu.com/?next=x", "open hulu", None),
        ("https://user@hulu.com", "open hulu", None),
        ("https://xn--hul-abc.com", "open hulu", None),
        ("NONE", "open hulu", None),
        ("javascript:alert(1)", "open hulu", None),
    ],
)
def test_a_proposed_address_must_be_the_named_service(address, request_text, expected):
    assert reason.safe_site(address, request_text) == expected


def test_names_of_the_users_own_things_are_not_looked_up():
    assert reason.web_name("Crunchyroll") and reason.web_name("The Times of India")
    for name in ("my budget", "Taxes folder", "report.pdf", "~/Desktop", "Q3 project", "x" * 60, "42"):
        assert not reason.web_name(name)
    assert reason.named_site("Disney+") == reason.named_site("disney plus app") == "https://www.disneyplus.com/"
    assert reason.named_site("Nonsense") is None


def routed(text, response, **patches):
    """Run route_unknown on a session whose model decided `response`."""

    async def run():
        s = session()
        s.local = False
        s.start, s.start_instant = AsyncMock(return_value="started"), Mock(return_value="opened")
        s.public_answer = AsyncMock(return_value=True)
        for k, v in patches.items():
            setattr(s, k, v)
        with pytest.MonkeyPatch.context() as m:
            m.setattr("skyfall.server.session.get_provider", lambda *_: object())
            m.setattr("skyfall.workflows.interpret", AsyncMock(return_value=response))
            await s.route_unknown(text)
        await s.close()
        return s

    return asyncio.run(run())


def test_each_source_takes_its_own_path():
    s = routed("who won", Route("web", "Lakers score"))
    assert s.public_answer.await_args.args[1] == "Lakers score" and not s.start.await_count
    s = routed("put on netflix", Route("site", "https://www.netflix.com/"))
    assert s.start_instant.call_args.args[1].text == "https://www.netflix.com/"
    s = routed("is that spelled right", Route("screen"))
    assert s.start.await_args.kwargs["_observe"] is True
    s = routed("add milk to my list", Route("desktop", "Use Reminders"))
    assert s.start.await_args.args[0] == "add milk to my list"
    assert s.start.await_args.kwargs["_approach"] == "Use Reminders"


def test_a_query_that_must_not_be_searched_goes_to_the_planner():
    s = routed("what is my password hint", Route("web", "my password hint"))
    assert not s.public_answer.await_count and s.start.await_count == 1


def test_window_titles_stay_out_of_the_decision():
    async def run():
        s = session()
        s.state = {"frontmost_app": "Safari", "ax_focus": {"title": "Secret plan"}}
        facts = s.reason_facts()
        await s.close()
        return facts

    facts = asyncio.run(run())
    assert '"Safari"' in facts and "Secret" not in facts


def missing_app(monkeypatch, text, reply=None):
    """Send `text`; the app has no such name. Returns the lines and messages."""
    as_brain_host(monkeypatch, "macos")
    NoNetwork(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    if reply is not None:
        monkeypatch.setattr("skyfall.server.session.get_provider", lambda *_: says(reply))

    async def run():
        async with client("background", decider="fake") as (ws, s):
            await send(ws, "input.text.append", text=text)
            first = (await until(ws, "computer.commands"))["cmds"][0]
            await ack(ws, first, ok=False, error="open_not_found")
            second = (await until(ws, "computer.commands"))["cmds"][0]
            await ack(ws, second)
            said = (await until(ws, "say"))["text"]
            await asyncio.wait_for(s.job, 3)
            return first["line"], second["line"], said, set(s.stopped)

    return asyncio.run(run())


def test_a_service_that_is_not_installed_opens_as_a_website(monkeypatch):
    first, second, said, stopped = missing_app(monkeypatch, "open Hulu")
    assert first == 'open "Hulu"' and second == 'open "https://www.hulu.com/"'
    assert "isn’t installed" in said and "website" in said and not stopped


def test_an_unlisted_service_is_located_by_the_model(monkeypatch):
    _, second, said, _ = missing_app(monkeypatch, "open Letterboxd", "https://letterboxd.com")
    assert second == 'open "https://letterboxd.com/"' and "Letterboxd" in said


def test_closing_the_current_tab_works_in_other_browsers():
    async def run(state):
        s = session()
        s.local = False
        s.capabilities.add("visible.close")
        s.state = state
        s.start_instant, s.native_action = Mock(), AsyncMock()
        await s.start("Close the current tab", user=True)
        await s.close()
        return s

    s = asyncio.run(run({"frontmost_app": "Safari", "frontmost_bundle": "com.apple.Safari"}))
    assert s.start_instant.call_args.args[1].keys == ("cmd", "w") and not s.native_action.await_count
    # A document tab in another app (Photoshop, Notes) closes like the user's own Cmd+W.
    s = asyncio.run(run({"frontmost_app": "Adobe Photoshop", "frontmost_bundle": "com.adobe.Photoshop"}))
    assert s.start_instant.call_args.args[1].keys == ("cmd", "w") and not s.native_action.await_count
    for state in (
        {"frontmost_app": "Google Chrome", "frontmost_bundle": "com.google.Chrome"},
        {"frontmost_app": "Safari"},  # keys may go elsewhere
    ):
        s = asyncio.run(run(state))
        assert s.native_action.await_args.kwargs["action"] == "frontTab" and not s.start_instant.called


@pytest.mark.parametrize("heard", ["close the current tap", "close this tub", "Close the active tablet."])
def test_tab_misheard(heard):
    assert workflows.foreground_close(heard_tab(heard)) == "frontTab"


@pytest.mark.parametrize("heard", ["close the pivot table", "close the tap", "open the current tab", "book a cab"])
def test_other_words_stay(heard):
    assert heard_tab(heard) == heard


def speak(text):
    async def run():
        s = session()
        s.transcribe = AsyncMock(return_value=text)
        s.start = AsyncMock()
        await s.live_start("local:stream")
        s.live.feed_audio(b"\x00\x08" * 480 * 14)
        s.live.feed_audio(b"\xc8\x00" * 480 * 110)
        await s.live.worker
        await asyncio.sleep(0)
        notes = [c.kwargs.get("message", "") for c in s.emit.await_args_list if c.args[0] == "error"]
        started = [c.args[0] for c in s.start.await_args_list]
        await s.close()
        return started, notes

    return asyncio.run(run())


@pytest.mark.parametrize("text", ["I need something funny to watch tonight", "Add milk to my shopping list", "Is this spelled right"])
def test_live_hands_on_requests_without_a_command_word(text):
    started, notes = speak(text)
    assert len(started) == 1 and not notes


@pytest.mark.parametrize("text", ["my sister went home yesterday evening", "I want you to not quit Calculator"])
def test_live_says_what_it_heard_and_does_nothing(text):
    started, notes = speak(text)
    assert not started and len(notes) == 1 and "I heard" in notes[0]


def test_addressed_leaves_plain_talk_alone():
    assert not ADDRESSED.match("the meeting went well") and ADDRESSED.match("could you sort this out")


def test_closing_a_safari_tab_asks_first(monkeypatch):
    as_brain_host(monkeypatch, "macos")
    NoNetwork(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    async def run():
        async with client("background", decider="fake") as (ws, s):
            await send(
                ws,
                "client.state",
                held=[],
                pointer={"x": 1, "y": 1},
                frontmost_app="Safari",
                frontmost_bundle="com.apple.Safari",
            )
            await send(ws, "input.text.append", text="close the current tab")
            ask = await until(ws, "confirm.request")
            await send(ws, "confirm.reply", confirm_id=ask["confirm_id"], approved=True)
            return (await until(ws, "computer.commands"))["cmds"][0]["line"]

    assert asyncio.run(run()) == "press cmd+w"
