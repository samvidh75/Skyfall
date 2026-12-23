"""The understanding step: a plan in fixed steps, each with one executor."""

import asyncio

import brain_host
import pytest

from skyfall import mac_facts, mind
from skyfall.mind import parse


@pytest.mark.parametrize("raw,text,plan", [
    ("DO volume 30", "set the volume to thirty percent", [("DO", "volume 30")]),
    ("DO skip to 1:10", "play the video at one minute ten seconds", [("DO", "skip to 70")]),
    ("DO Zoom In.", "I can't read this", [("DO", "zoom in")]),
    ("PLAY stand-up comedy highlights", "put on something funny", [("PLAY", "stand-up comedy highlights")]),
    ("DO volume down\nDO new tab", "turn it down and give me a new tab", [("DO", "volume down"), ("DO", "new tab")]),
    ("SITE https://evil.example/", "open my bank", [("APP", "")]),
    ("DO quit Safari", "close the thing", [("APP", "")]),  # a name the user never said
    ("DO format the disk", "clean up", [("APP", "")]),
    ("MAC storage", "how full is my disk", [("MAC", "storage")]),
    ("MAC passwords", "show my passwords", [("APP", "")]),
    ("IGNORE", "pass the salt", [("IGNORE", "")]),
    ("DO open spotify\nAPP Spotify: search lofi\nAPP press play", "open spotify and play lofi",
     [("DO", "open spotify"), ("APP", "Spotify: search lofi; then press play")]),
    ("ANSWER Ulaanbaatar is\nthe capital.", "capital of Mongolia", [("ANSWER", "Ulaanbaatar is the capital.")]),
])
def test_plans(raw, text, plan):
    assert [(s.kind, s.value) for s in parse(raw, text)] == plan


def test_no_plan_is_no_guess():
    assert parse("Sure, I can help!", "x") is None and parse("", "x") is None
    assert len(parse("\n".join(["DO scroll down"] * 20), "scroll down a lot")) == mind.MAX_STEPS


def talk(monkeypatch, lines, plan, front="Google Chrome", stt=None, memory=False):
    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            sim.google.plan = plan
            if stt:
                sim.cfg.stt = stt
            async with sim.client(front) as mac:
                mac.session.recall_enabled = memory
                out = [await sim.say(mac, line, timeout=20) for line in lines]
                return out, mac.desktop, sim.google.prompts
    return asyncio.run(go())


def test_several_steps_in_order(monkeypatch):
    out, mac, prompts = talk(monkeypatch, ["it's too noisy in here, get me my notes instead"], lambda p, n: "DO volume 10\nDO open Notes")
    assert mac.volume == 10 and mac.front == "Notes" and len(prompts) == 1


def test_a_failed_step_stops_the_rest(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["ditch the budget thing and then open my notes please, thanks"], lambda p, n: "DO close the budget tab\nDO open Notes")
    assert mac.front != "Notes" and len(mac.tabs) == 4


def test_the_planner_gets_the_users_words_and_what_is_done(monkeypatch):
    seen = []

    def plan(p, n):
        if n:
            seen.append(p)
            return 'done "ok"'
        return "DO volume 20\nAPP Notes: type the shopping list"
    talk(monkeypatch, ["quieter please and jot down my shopping list"], plan)
    assert "jot down my shopping list" in seen[0] and "Already done, do not repeat: do volume 20" in seen[0]


def test_the_conversation_reaches_it(monkeypatch):
    seen = []

    def plan(p, n):
        seen.append(p)
        return "ANSWER fine"
    talk(monkeypatch, ["what is a good name for a cat", "no, for a dog"], plan, memory=True)
    assert "what is a good name for a cat" in seen[-1] and seen[-1].rstrip().endswith("no, for a dog")


def test_words_for_someone_else_do_nothing(monkeypatch):
    out, mac, prompts = talk(monkeypatch, ["dinner is ready come down"], lambda p, n: "IGNORE", stt="gemini:gemini-transcribe-1")
    assert not any(n for _, n in prompts) and not mac.urls and not mac.keys
    assert "open microphone" in prompts[0][0]


def test_without_a_model_the_rules_still_work(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["open Chrome and tell me the weather in Paris then scroll down"], lambda p, n: "nonsense")
    assert out[0].events  # it went on, no silence


def test_exact_commands_need_no_model(monkeypatch):
    out, mac, prompts = talk(monkeypatch, ["scroll down", "volume 30", "close this tab", "what's 18 percent of 2450"], lambda p, n: "ANSWER no")
    assert not prompts and mac.volume == 30


def test_mac_facts_add_helpers_up():
    ps = "50.0 1.0 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome\n 30.5 2.0 /Applications/Google Chrome.app/Contents/Frameworks/x Helper.app/y\n 5 9.0 /usr/bin/python3\nbad line"
    assert mac_facts.busiest(ps, 0) == [("Google Chrome", 80.5), ("python3", 5.0)]
    assert "GB" in mac_facts.storage()
