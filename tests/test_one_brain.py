"""The one brain: every request reaches the model as it was said, with the
conversation and the screen; the model picks general actions."""

import asyncio
import json

import brain_host
import pytest
from sim_mac import CHROME, Simulation

from skyfall.commands import Command, parse_line
from skyfall.server.tools import moment, pair


@pytest.fixture(autouse=True)
def on_a_mac(monkeypatch):
    brain_host.as_brain_host(monkeypatch, "macos")


def test_a_tool_and_a_question_are_actions():
    use = parse_line('use tab "close: Inbox"')
    assert (use.verb, use.args) == ("use", {"tool": "tab", "text": "close: Inbox"})
    ask = parse_line('ask "Which of the two?"')
    assert isinstance(ask, Command) and ask.verb == "say" and ask.args["ask"] and ask.raw == 'say "Which of the two?"'
    assert parse_line("Use the search field to find it") is None


def test_values():
    assert pair("close: Q3: plan") == ("close", "Q3: plan")
    assert [moment(v) for v in ("1:10", "1:02:03", "+30", "-15", "soon", "+0")] == [("at", 70), ("at", 3723), ("by", 30), ("by", -15), None, None]


def run(plan, *said, **options):
    async def go():
        async with Simulation() as sim:
            sim.cfg.one_brain = True
            seen = []

            def answer(prompt, images):
                seen.append((prompt, len(images)))
                return plan(len(seen), prompt)

            sim.google.plan = answer
            async with sim.client(CHROME) as mac:
                await mac.send("conversation.memory", enabled=True)
                out = [await sim.say(mac, text, timeout=20) for text in said]
                return seen, out, mac

    return asyncio.run(go())


@pytest.mark.parametrize("words", ["the noisy news thing can go now", "close this tab"])
def test_any_wording_reaches_the_model_with_the_screen(words):
    seen, out, mac = run(lambda n, p: 'use tab "close: BBC News"\ndone "Closed BBC News."', words)
    assert len(seen) == 1 and f"Task: {words}" in seen[0][0] and seen[0][1] >= 1
    assert "Apps with windows" in seen[0][0] or "Now:" in seen[0][0]
    assert [t for t, _ in mac.desktop.tabs].count("BBC News") == 0
    assert "Closed BBC News." in out[0].said


def test_a_follow_up_sees_the_conversation():
    seen, out, _ = run(lambda n, p: 'answer "Ulaanbaatar."\ndone "Ulaanbaatar."' if n == 1 else 'answer "About 1.6 million."\ndone "About 1.6 million."',
                       "what's the capital of Mongolia", "and how many live there")
    assert "what's the capital of Mongolia" in seen[-1][0] and "Ulaanbaatar" in seen[-1][0]


def test_a_question_before_anything_was_tried_is_thought_over_once():
    seen, out, _ = run(lambda n, p: 'ask "Which tab do you mean?"' if n == 1 else 'use tab "switch: Inbox"\ndone "Here is Gmail."', "bring the mail one up")
    assert "Not asked yet" in seen[1][0] and out[0].said == ["Here is Gmail."]


def test_a_question_ends_the_turn_and_one_word_answers_it():
    seen, out, mac = run(lambda n, p: 'ask "Gmail or the news?"' if n <= 2 else 'use tab "switch: Inbox"\ndone "Here is Gmail."',
                         "bring that one up", "Gmail")
    assert len(seen) == 3 and "Gmail or the news?" in " ".join(out[0].said)
    assert mac.desktop.selected == 0


def test_done_needs_proof_for_every_part():
    looks = []

    def look(text):
        looks.append(text)
        return "MISSING: the video tab is still open" if len(looks) == 1 else "DONE"

    def plan(n, p):
        if n == 1:
            return 'goal "Only the news is left open"\nplan "mail tab closed | video tab closed"\nuse tab "close: Inbox"\ndone "All closed."'
        return 'proof 1 "no mail tab in the strip"\nuse tab "close: YouTube"\ndone "Both are closed."'

    async def go():
        async with Simulation() as sim:
            sim.cfg.one_brain, n = True, []

            def think(p, i):
                n.append(p)
                return plan(len(n), p)
            sim.google.plan, sim.google.look = think, look
            async with sim.client(CHROME) as mac:
                await sim.say(mac, "shut the mail and the video", timeout=20)
                return n, [t for t, _ in mac.desktop.tabs], mac.said()
    prompts, tabs, said = asyncio.run(go())
    assert "1. mail tab closed [OPEN]" in prompts[1] and "Your goal: Only the news is left open" in prompts[1]
    assert "proven: no mail tab" in looks[1] and "YouTube" not in tabs and said == ["Both are closed."]


def test_a_failed_tool_is_told_and_another_way_is_tried():
    seen, out, mac = run(lambda n, p: 'use tab "close: Wikipedia"\ndone "Closed it."' if n == 1 else 'use tab "close: YouTube"\ndone "Closed YouTube."',
                         "get rid of the wiki one")
    assert "FAILED" in seen[1][0] and "Closed it." not in " ".join(out[0].said) and "Closed YouTube." in out[0].said


def test_instant_controls_need_no_model():
    seen, out, mac = run(lambda n, p: 'done "x"', "volume up")
    assert not seen and mac.desktop.volume == 60


def test_words_not_meant_for_it_start_nothing():
    seen, out, mac = run(lambda n, p: 'done "not for me"', "so I told her we should leave at nine")
    assert len(seen) == 1 and not out[0].said


def test_new_words_replace_the_running_plan():
    async def go():
        async with Simulation() as sim:
            sim.cfg.one_brain = True
            prompts, gate = [], asyncio.Event()

            async def late():
                if len(prompts) == 0:
                    prompts.append("first")
                    await gate.wait()

            sim.google.late = late
            sim.google.plan = lambda p, i: 'use tab "close: Inbox"\ndone "Closed Gmail."' if "then said" not in p else 'goal "The YouTube tab is closed, the mail tab stays"\nuse tab "close: YouTube"\ndone "Closed YouTube."'
            async with sim.client(CHROME) as mac:
                s = mac.session
                await s.start("close the mail tab", user=True)
                async with asyncio.timeout(10):
                    while not prompts:
                        await asyncio.sleep(0.01)
                await s.start("wait, no, I meant the video one", user=True)
                gate.set()
                async with asyncio.timeout(20):
                    while s.turn_busy():
                        await asyncio.sleep(0.01)
                return [t for t, _ in mac.desktop.tabs], mac.said()

    tabs, said = asyncio.run(go())
    assert "YouTube" not in tabs and "Inbox - Gmail" in tabs and "Closed YouTube." in said, (tabs, said)


def test_the_older_chain_stands_in_when_it_is_off():
    async def go():
        async with Simulation() as sim:
            sim.cfg.one_brain = False
            async with sim.client(CHROME) as mac:
                await sim.say(mac, "close this tab")
                return len(mac.desktop.tabs)

    assert asyncio.run(go()) == 3


def test_learned_facts_are_about_the_app(tmp_path):
    from skyfall.server.tools import Tools

    class S:
        class cfg:
            data_dir = str(tmp_path)
        learns_routes = staticmethod(lambda: True)

    async def go():
        t = Tools(S)
        assert (await t.run("learned", "Preview: rotate is in the Tools menu, cmd+r")).ok
        assert (await t.run("learned", "Preview: my password is hunter2")).text == "not kept"
        assert not (await t.run("nonsense", "x")).ok
        return t.knows("Preview"), t.knows("Notes")

    known, other = asyncio.run(go())
    assert "Tools menu" in known and "hunter2" not in known and other == ""
    assert "rotate" in json.dumps(json.loads((tmp_path / "app_knowledge.json").read_text()))


def test_words_said_in_a_row_all_reach_it():
    async def go():
        async with Simulation() as sim:
            seen = []
            sim.google.plan = lambda p, i: seen.append(p) or 'done "All done."'
            async with sim.client(CHROME) as mac:
                await mac.send("conversation.memory", enabled=True)
                asked = ["mute", "note the milk", "and the eggs", "bread as well", "read me the title"]
                for text in asked:
                    await mac.session.start(text, user=True)
                    await asyncio.sleep(0.01)
                async with asyncio.timeout(20):
                    while mac.session.turn_busy() or (mac.session.next_words and not mac.session.next_words.done()):
                        await asyncio.sleep(0.01)
                return " ".join(seen), mac.desktop.muted

    prompts, muted = asyncio.run(go())
    assert muted and all(t in prompts for t in ("note the milk", "and the eggs", "bread as well", "read me the title"))


def test_a_lesson_starts_from_any_wording_and_ends_with_done():
    async def go():
        async with Simulation() as sim:
            sim.google.plan = lambda p, i: 'use watch "export a PNG"\nsay "Show me, then say done."\ndone "I am watching."'
            async with sim.client(CHROME) as mac:
                s = mac.session
                await mac.send("conversation.memory", enabled=True, learning=True)
                await sim.say(mac, "let me teach you how I get my pictures out", timeout=20)
                lesson = s.watch.lesson
                before = len(sim.google.prompts)
                await s.start("done", user=True)
                return lesson, s.watch.lesson, len(sim.google.prompts) - before

    lesson, after, asked = asyncio.run(go())
    assert lesson is not None and lesson.asked and lesson.request == "export a PNG" and asked == 0
    assert after is None or not after.asked


def test_with_memory_off_it_still_understands_but_keeps_nothing():
    async def go():
        async with Simulation() as sim:
            seen = []
            sim.google.plan = lambda p, i: seen.append(p) or 'answer "Blue."\ndone "Blue."'
            async with sim.client(CHROME) as mac:
                await sim.say(mac, "which colour suits a boat", timeout=20)
                await sim.say(mac, "why is that then", timeout=20)
                return seen

    seen = asyncio.run(go())
    assert len(seen) == 2 and "which colour suits a boat" not in seen[1]


def test_it_goes_to_the_app_the_work_is_in():
    seen, out, mac = run(lambda n, p: 'use window "Notes"' if n == 1 else 'done "Notes is there."', "sort the thing I jotted down")
    assert [d.get("value") for _, k, d in mac.events if k == "system.control" and d.get("action") == "work_in"][:2] == [CHROME, "Notes"]


def test_the_speech_model_gets_the_names_on_the_screen():
    async def go():
        async with Simulation() as sim:
            sim.cfg.stt = "gemini:gemini-transcribe-1"
            async with sim.client(CHROME) as mac:
                s = mac.session
                s.sight.lines = [("Zorvex Analytics", 0, 0, 9, 9), ("pat@example.com", 0, 0, 9, 9), ("Card 4111 1111", 0, 0, 9, 9),
                                 ("My password is here", 0, 0, 9, 9), ("the quick brown fox jumps over", 0, 0, 9, 9)]
                s.sight.at = s.clock.now()
                return s.speech_model().names

    assert asyncio.run(go()) == ["Google Chrome", "Zorvex Analytics"]


def test_held_lines_that_do_not_fit_make_it_look_again():
    seen, out, mac = run(lambda n, p: 'use tab "switch: Inbox"\nexpect "Close tab"\npress #"Close tab"' if n == 1 else 'done "Here is the mail."', "show me the mail")
    assert len(seen) >= 2 and "limit" not in " ".join(out[0].said) and out[0].said[-1] == "Here is the mail."


def test_an_empty_reply_is_asked_for_again_and_is_not_called_a_limit():
    seen, out, _ = run(lambda n, p: "" if n == 1 else 'use tab "switch: Inbox"\ndone "Here is the mail."', "show me the mail")
    assert out[0].said == ["Here is the mail."]
    seen, out, _ = run(lambda n, p: "", "show me the mail")
    assert "limit" not in " ".join(out[0].said) and "did not answer" in " ".join(out[0].said)


def test_a_question_about_one_part_waits_for_the_other_parts():
    replies = {
        1: 'goal "the inbox is in front and the news is closed"\nplan "inbox in front | news closed"\nuse tab "switch: Inbox"',
        2: 'ask "Which news do you mean?"',
        3: 'use tab "close: BBC News"\nproof 1 "Inbox is in front"\nproof 2 "BBC News is gone"\ndone "The inbox is open and BBC News is closed."',
    }
    seen, out, mac = run(lambda n, p: replies.get(n, 'done "The inbox is open and BBC News is closed."'), "show my mail and close the news")
    assert "Not asked yet" in seen[2][0] and "news closed" in seen[2][0]
    assert "Which news do you mean?" not in out[0].said and [t for t, _ in mac.desktop.tabs].count("BBC News") == 0


def test_a_question_that_is_still_needed_is_asked():
    seen, out, _ = run(lambda n, p: 'plan "inbox in front | news closed"\nuse tab "switch: Inbox"' if n == 1 else 'ask "Which news do you mean?"', "show my mail and close the news")
    assert out[0].said[-1] == "Which news do you mean?" and len(seen) == 3
