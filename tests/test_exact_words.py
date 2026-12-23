"""What the owner said on 22 December 2026 and what went wrong, one case each.

These drive the shipped brain with a simulated Mac: they show the route a
sentence takes, not that Chrome or a microphone did it.
"""

import asyncio
import json

import brain_host
import httpx
import pytest

from skyfall import research, spoken, workflows
from skyfall.audio import stt
from skyfall.audio.utterance import clean_transcript
from skyfall.config import Config


def talk(monkeypatch, lines, plan=lambda p, n: "ANSWER no", front="Google Chrome", memory=False):
    from sim_mac import Simulation

    brain_host.as_brain_host(monkeypatch, "macos")

    async def go():
        async with Simulation() as sim:
            sim.google.plan = plan
            async with sim.client(front) as mac:
                mac.session.recall_enabled = memory
                out = [await sim.say(mac, line, timeout=20) for line in lines]
                return out, mac.desktop, sim.google.prompts
    return asyncio.run(go())


def test_fast_forward_and_back(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["I want you to fast forward the trailer", "rewind 30 seconds"])
    assert mac.seeks == [10, -30] and not any(r.asked for r in out)


def test_another_tab_with_the_same_page(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["Open another tab exactly the same URL"])
    assert [t for t in mac.tabs if t[0] == "BBC News"] == [("BBC News", "bbc.com")] * 2 and not out[0].asked


def test_a_wrong_lesson_does_not_replace_a_plain_wording():
    line = "Open another tab exactly the same URL"
    assert spoken.understand(line, {spoken.core(line): "new tab"}).control == "duplicate_tab"


def test_two_github_tabs(monkeypatch):
    _, mac, _ = talk(monkeypatch, ["open two GitHub tabs"])
    assert len([u for u in mac.urls if "github" in u]) == 2


def test_canva_not_gamma(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["open gamma", "I said Canva, not Gamma"])
    assert "gamma" in mac.urls[0] and "canva" in mac.urls[1] and not any(r.asked for r in out)


def test_a_tab_that_is_not_there_closes_nothing(monkeypatch):
    """"Close the Gama tab" ended with the planner closing Photoshop's tab."""
    out, mac, prompts = talk(monkeypatch, ["Close the Gama tab"], lambda p, n: "press cmd+w\ndone \"closed\"" if n else "ANSWER no")
    assert len(mac.tabs) == 4 and "cmd+w" not in mac.keys and not any(n for _, n in prompts)


@pytest.mark.parametrize("line,query,pictures", [
    ("Open the Chrome. In the Chrome tab I want you to search for rose flower", "rose+flower", False),
    ("open Chrome and search for flowers", "flowers", False),
    ("I want you to give me rose flower images", "rose+flower", True),
    ("show me pictures of the Taj Mahal", "the+taj+mahal", True),
])
def test_searches(monkeypatch, line, query, pictures):
    out, mac, _ = talk(monkeypatch, [line])
    assert len(mac.urls) == 1 and "google.com/search" in mac.urls[0] and query in mac.urls[0]
    assert ("udm=2" in mac.urls[0]) is pictures and not out[0].asked


@pytest.mark.parametrize("line", ["show me my photos", "find images in this folder", "remove the background of this image", "show me the images on my desktop"])
def test_the_users_own_pictures_are_no_web_search(line):
    assert spoken.understand(line) is None


def test_a_website_opens_behind_the_app_in_use(monkeypatch):
    out, mac, _ = talk(monkeypatch, ["open canva in chrome"], front="Notes")
    assert mac.behind == [True] and any("behind your window" in s for s in out[0].said)
    out, mac, _ = talk(monkeypatch, ["show me canva in chrome"], front="Notes")
    assert not any(mac.behind)
    out, mac, _ = talk(monkeypatch, ["open canva in chrome"])
    assert mac.behind == [False]


def test_a_trailer_needs_no_planner(monkeypatch):
    out, mac, prompts = talk(monkeypatch, ["play King Trailer"])
    assert mac.videos and not any(n for _, n in prompts)


@pytest.mark.parametrize("line", ["tell me the best AI right now", "what is the best laptop for students", "ChatGPT vs Claude"])
def test_the_best_of_something_is_researched(line):
    assert research.ask(line)


@pytest.mark.parametrize("line", ["what is the best way to close this", "tell me a joke", "find the best photo in my folder", "open the best western website",
                                  "what's the capital of France"])
def test_other_questions_are_not(line):
    assert research.ask(line) is None


def test_a_prompt_for_claude_uses_the_conversation(monkeypatch):
    _, mac, prompts = talk(monkeypatch, ["what is a closure in JavaScript", "give me a prompt for Claude about all of this"],
                           lambda p, n: "A closure keeps variables of the function around it.", memory=True)
    assert "Earlier conversation" in prompts[-1][0] and "closure" in prompts[-1][0] and not mac.typed


@pytest.mark.parametrize("said,clean", [
    ("Um, so open the the tab", "So open the tab"), ("very very very very good", "very good"),
    ("I want I want you to to open Canva", "I want you to open Canva"), ("no no no", "no no no"),
    ("call five five five one", "call five five five one"), ("uh-huh", "uh-huh"), ("I had had enough", "I had had enough"),
])
def test_fillers_and_repeats(said, clean):
    assert clean_transcript(said) == clean


def test_the_speech_model_request(monkeypatch):
    seen = []

    def handler(request):
        seen.append((str(request.url), json.loads(request.content)))
        return httpx.Response(200, json={"steps": [{"content": [{"type": "text", "text": "Open Canva"}]}]})

    monkeypatch.setattr(stt, "client", lambda base="": httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-gemini-key-1234")
    cfg = Config(stt="gemini:" + stt.GEMINI_SPEECH)
    assert stt.hosted_ready(cfg) and asyncio.run(stt.make_stt(cfg.stt, cfg).transcribe(b"\0\0" * 1600, 16000)) == "Open Canva"
    url, body = seen[0]
    config = body["generation_config"]["transcription_config"]
    assert url.endswith("/interactions") and body["store"] is False and "synthetic" not in url
    assert "Canva" in config["custom_vocabulary"] and config["language_codes"][0].startswith("en-")


def test_no_hosted_speech_without_a_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert not stt.hosted_ready(Config(stt="gemini:" + stt.GEMINI_SPEECH))


def test_writing_a_prompt_and_putting_it_somewhere():
    assert workflows.writing("write a prompt for Claude about the errors in Photoshop") == "prompt"
    assert workflows.writing("write a prompt for Claude and paste it") is None
