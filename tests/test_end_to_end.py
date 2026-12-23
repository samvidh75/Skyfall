"""The shipped brain from the client's socket to Google's wire format.

Only three things are stand-ins: Google (fake_google.py), the local speech
recognizer, and the Mac client, which says what each command did.
"""

import asyncio
import json
import time
from contextlib import asynccontextmanager
from io import BytesIO

import pytest
from brain_host import as_brain_host
from fake_google import fake_google
from PIL import Image, ImageDraw
from ws_test_server import APP_OWNER_TOKEN, owner_fields, socket_dir, ws_connection

from skyfall.cli import serve_notes
from skyfall.config import Config
from skyfall.server import Hub
from skyfall.server.session import HEADER, Session

DECIDES = "You decide how a computer assistant handles one request"
SPEECH = b"\x00\x10" * 480 * 15 + bytes(960 * 32)


class Mac:
    """The client's side of one session."""

    def __init__(self, ws, hub, google):
        self.ws, self.hub, self.google = ws, hub, google
        self.events: list[tuple[str, dict]] = []
        self.missing: set[str] = set()  # names `open` finds no app for
        self.acks = True
        self.heard = ""
        self.seq = 0
        self.began = time.monotonic()

    async def send(self, kind, **data):
        await self.ws.send(json.dumps({"type": kind, "data": data}))

    async def read(self):
        async for raw in self.ws:
            event = json.loads(raw)
            kind, data = event["type"], event["data"]
            self.events.append((kind, data))
            if kind == "computer.commands" and self.acks:
                for c in data["cmds"]:
                    lost = any(f'"{name}"' in c["line"] for name in self.missing)
                    result = {"cmd_id": c["cmd_id"], "at": 1, "ok": not lost, "error": "open_not_found" if lost else ""}
                    await self.send("computer.command.results", results=[result])
            if kind == "confirm.request":
                await self.send("confirm.reply", confirm_id=data["confirm_id"], approved=True)

    async def show(self, words, color="white"):
        """The screen changes to a page with these words."""
        self.seq += 1
        image = Image.new("RGB", (1280, 800), color)
        ImageDraw.Draw(image).text((100, 100), words, fill="black", font_size=90)
        out = BytesIO()
        image.save(out, "JPEG")
        await self.ws.send(HEADER.pack(1, time.monotonic() - self.began, self.seq) + out.getvalue())
        await self.send("media.frame.meta", seq=self.seq, display=0)

    async def say(self, words):
        """Speak; returns where this request's events start."""
        self.heard, start = words, len(self.events)
        await self.ws.send(HEADER.pack(2, 0, 0) + SPEECH)
        return start

    async def until(self, kind, start=0, **fields):
        async with asyncio.timeout(8):
            while True:
                for k, d in self.events[start:]:
                    if k == kind and all(d.get(f) == v for f, v in fields.items()):
                        return d
                await asyncio.sleep(0.02)

    def lines(self, start=0):
        return [c["line"] for k, d in self.events[start:] if k == "computer.commands" for c in d["cmds"]]


@asynccontextmanager
async def mac(monkeypatch, *, vision=True, app="Google Chrome", bundle="com.google.Chrome"):
    as_brain_host(monkeypatch, "macos")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    box = []

    async def transcribe(self, pcm):
        return box[0].heard

    monkeypatch.setattr(Session, "transcribe", transcribe)
    async with fake_google() as google:
        cfg = Config(provider="gemini:gemini-3.1-flash-lite", stt="parakeet:v3")
        cfg.base_urls["gemini"] = google.base_url
        serve_notes(cfg)  # as `bossmouse serve`: no OpenAI key, so the offline checker
        assert cfg.decider == "local"
        hub = Hub(cfg, owner_token=APP_OWNER_TOKEN)
        with socket_dir() as tmp:
            async with ws_connection(hub.websocket, tmp + "/ws") as ws:
                me = Mac(ws, hub, google)
                box.append(me)
                reader = asyncio.create_task(me.read())
                try:
                    await me.send(
                        "session.create",
                        mode="background",
                        modes=["dry-run", "background", "drive"],
                        platform="macos",
                        capabilities=["visible.close"],
                        **owner_fields(),
                    )
                    await me.until("session.created")
                    await me.send("client.state", frontmost_app=app, frontmost_bundle=bundle)
                    await me.show("Inbox")
                    await me.send("live.start", provider="local:stream", vision=vision)
                    await me.until("live.state", on=True)
                    if vision:
                        await me.until("live.vision", watching=True)
                    yield me
                finally:
                    reader.cancel()


def test_live_sees_the_screen_as_it_is_now(monkeypatch):
    async def run():
        async with mac(monkeypatch) as me:
            google = me.google
            google.see = lambda question, frames: f"Picture {len(frames)}."
            await me.show("Goal!", "yellow")
            at = await me.say("What just happened in this video")
            assert (await me.until("answer.preview", at))["text"] == "Picture 2."
            # The feed answered: no screenshot went to the planner, and no sound or tool to the feed.
            assert google.prompts == [] and me.lines(at) == []
            assert "tools" not in google.setups[0]
            assert not any("audio" in m.get("realtimeInput", {}) for m in google.live_messages)
            await me.send("live.stop")
            await me.until("live.vision", at, watching=False)
            seen = len(google.frames)
            await me.show("After Live", "red")
            await asyncio.sleep(0.3)
            assert len(google.frames) == seen

    asyncio.run(run())


def test_the_feed_comes_back_after_the_connection_drops(monkeypatch):
    async def run():
        async with mac(monkeypatch) as me:
            me.google.see = lambda question, frames: "Still here."
            await me.google.sockets[-1].close()
            async with asyncio.timeout(8):
                while len(me.google.sockets) < 2 or not next(iter(me.hub.sessions)).eyes.ready:
                    await asyncio.sleep(0.05)
            at = await me.say("What is on my screen")
            assert (await me.until("answer.preview", at))["text"] == "Still here."

    asyncio.run(run())


def test_a_hidden_screen_is_never_streamed(monkeypatch):
    async def run():
        async with mac(monkeypatch) as me:
            def colors():
                """The page color of each picture that reached Google."""
                pages = [Image.open(BytesIO(jpeg)).convert("RGB").getpixel((5, 5)) for jpeg in me.google.frames]
                return ["blue" if r < 100 else "yellow" if b < 100 else "white" for r, g, b in pages]

            async with asyncio.timeout(4):
                while not colors():
                    await asyncio.sleep(0.02)
            await me.send("client.state", frontmost_app="Safari", frames_held="password")
            await me.show("Secret", "blue")
            await asyncio.sleep(1.3)
            assert colors() == ["white"]
            await me.send("client.state", frontmost_app="Safari")
            await me.show("Open again", "yellow")
            async with asyncio.timeout(4):
                while colors() == ["white"]:
                    await asyncio.sleep(0.05)
            assert colors() == ["white", "yellow"]

    asyncio.run(run())


def test_what_the_feed_cannot_read_goes_to_the_planner_with_a_full_picture(monkeypatch):
    async def run():
        async with mac(monkeypatch) as me:
            me.google.see = lambda question, frames: "LOOK"
            me.google.plan = lambda prompt, images: 'say "The total is 42."\ndone "ok"'
            at = await me.say("Read the small text on my screen")
            assert (await me.until("say", at))["text"] == "The total is 42."
            assert [n for _, n in me.google.prompts] == [1]

    asyncio.run(run())


def test_the_screen_is_answered_about_while_a_task_runs(monkeypatch):
    async def run():
        async with mac(monkeypatch) as me:
            me.google.see = lambda question, frames: "A chart."
            me.google.plan = lambda prompt, images: "click 10 10\n"
            me.acks = False  # the click stays under way
            at = await me.say("Rename the newest file on my desktop to report")
            await me.until("computer.commands", at)
            at = await me.say("What is on my screen")
            assert (await me.until("answer.preview", at))["text"] == "A chart."
            at = await me.say("Stop")
            await me.until("speech.cancel", at)

    asyncio.run(run())


def test_each_request_takes_the_route_the_model_reasoned(monkeypatch):
    async def run():
        async with mac(monkeypatch, vision=False) as me:
            google = me.google

            google.plan = lambda prompt, images: "SITE https://www.netflix.com/" if DECIDES in prompt else ""
            at = await me.say("I want to watch something on Netflix")
            await me.until("task.updated", at, state="done")
            assert me.lines(at) == ['open "https://www.netflix.com/"']

            # The model says it cannot look: the planner looks instead.
            google.plan = lambda prompt, images: (
                "ANSWER I can't access your email." if DECIDES in prompt else 'say "It is AB12."\ndone "ok"')
            at = await me.say("Find my flight confirmation")
            assert (await me.until("say", at))["text"] == "It is AB12."
            assert google.prompts[-1][1] == 1

    asyncio.run(run())


def test_a_service_that_is_not_installed_opens_in_the_browser(monkeypatch):
    async def run():
        async with mac(monkeypatch, vision=False) as me:
            me.missing = {"Hulu", "Mubi"}
            at = await me.say("Open Hulu")
            assert "isn’t installed" in (await me.until("say", at))["text"]
            assert me.lines(at) == ['open "Hulu"', 'open "https://www.hulu.com/"']
            await me.until("task.updated", at, state="done")
            me.google.plan = lambda prompt, images: "https://mubi.com/"
            at = await me.say("Open Mubi")
            await me.until("say", at)
            assert me.lines(at) == ['open "Mubi"', 'open "https://mubi.com/"']

    asyncio.run(run())


@pytest.mark.parametrize("app, bundle", [("Google Chrome", "com.google.Chrome"), ("Safari", "com.apple.Safari")])
def test_close_the_current_tab(monkeypatch, app, bundle):
    async def run():
        async with mac(monkeypatch, vision=False, app=app, bundle=bundle) as me:
            at = await me.say("Close the current tap")
            if app == "Safari":
                await me.until("confirm.request", at, summary="press cmd+w")
                await me.until("task.updated", at, state="done")
                assert me.lines(at) == ["press cmd+w"]
            else:
                assert (await me.until("apps.close", at))["action"] == "frontTab"
            assert me.google.prompts == []

    asyncio.run(run())


def test_a_rate_limited_task_waits_as_long_as_google_says_and_finishes(monkeypatch):
    async def run():
        async with mac(monkeypatch, vision=False) as me:
            me.google.plan = lambda prompt, images: "Lima."
            for country in ("Peru", "Chile", "Cuba"):  # requests a guessed limit would count
                at = await me.say("What is the capital of " + country)
                await me.until("answer.preview", at)
            asked = []

            def plan(prompt, images):
                asked.append(time.monotonic())
                if len(asked) == 1:
                    retry = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "1.2s"}
                    return 429, {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "Slow down.", "details": [retry]}
                return 'click 10 10\ndone "Renamed."'

            me.google.plan = plan
            at = await me.say("Rename the newest file on my desktop to report")
            await me.until("computer.commands", at)
            assert 1.1 <= asked[1] - asked[0] < 3
            assert any("Model limit" in (d.get("detail") or "") for k, d in me.events[at:] if k == "computer.label.updated")

    asyncio.run(run())


def test_done_without_doing_anything_is_not_believed(monkeypatch):
    async def run():
        async with mac(monkeypatch, vision=False) as me:
            replies = iter(['done "Renamed."'])
            me.google.plan = lambda prompt, images: next(replies, 'say "I cannot find that file."')
            at = await me.say("Rename the newest file on my desktop to report")
            said = (await me.until("error", at))["message"]  # only after other ways were tried
            assert said.startswith("I tried several ways") and "I cannot find that file." in said
            assert "you have not done anything yet" in me.google.prompts[1][0]
            assert sum("That route is blocked" in p for p, _ in me.google.prompts) >= 2

    asyncio.run(run())


def look_again(monkeypatch, *plans, looks, request="Rename the newest file on my desktop to report"):
    """A two-turn task; the model's answers to "is it finished?" are `looks`."""

    async def run():
        async with mac(monkeypatch, vision=False) as me:
            replies, verdicts, seen = iter(plans), iter(looks), []

            def plan(prompt, images):
                if "You check whether a computer task is finished" in prompt:
                    seen.append(images)
                    verdict = next(verdicts)
                    if isinstance(verdict, Exception):
                        raise verdict
                    return verdict
                return next(replies)

            me.google.plan = plan
            at = await me.say(request)
            clicks = 0
            while not (ended := [d for k, d in me.events[at:] if k == "task.updated" and d["state"] in ("done", "failed", "stopped")]):
                if (now := sum(line.startswith("click") for line in me.lines(at))) > clicks:
                    clicks = now
                    await asyncio.sleep(0.1)
                    await me.show(f"step {now}", ("red", "green", "blue")[now % 3])  # the screen reacts to a click
                await asyncio.sleep(0.01)
            return ended[-1], seen, [p for p, _ in me.google.prompts]

    return asyncio.run(asyncio.wait_for(run(), 60))


TWO_TURNS = ("click 10 10", 'click 20 20\ndone "Renamed."')


def test_a_wrong_done_is_caught_by_looking_at_the_screen(monkeypatch):
    task, seen, prompts = look_again(monkeypatch, *TWO_TURNS, 'click 30 30\ndone "Renamed."', looks=["MISSING: the file is still called draft", "DONE"])
    assert task["state"] == "done" and len(seen) == 2 and all(seen)  # each look had the picture
    assert any("the file is still called draft" in p and "a second time" in p for p in prompts)


def test_a_result_missing_twice_is_not_called_done(monkeypatch):
    task, seen, _ = look_again(monkeypatch, *TWO_TURNS, 'click 30 30\ndone "Renamed."', looks=["MISSING: still draft", "MISSING: still draft"])
    assert task["state"] != "done" and len(seen) == 2


def test_a_result_that_was_seen_ends_the_task(monkeypatch):
    task, seen, _ = look_again(monkeypatch, *TWO_TURNS, looks=["DONE"])
    assert task["state"] == "done" and len(seen) == 1


@pytest.mark.parametrize("verdict", ["UNSURE", "I think it went well", ""])
def test_a_file_nobody_saw_renamed_is_shown_or_not_called_done(monkeypatch, verdict):
    show = 'click 30 30\ndone "Renamed."'
    task, seen, prompts = look_again(monkeypatch, *TWO_TURNS, show, looks=[verdict, "DONE"])
    assert task["state"] == "done" and len(seen) == 2 and any("Bring the result into view" in p for p in prompts)
    task, seen, _ = look_again(monkeypatch, *TWO_TURNS, show, looks=[verdict, verdict])
    assert task["state"] != "done" and len(seen) == 2


def test_a_task_that_leaves_nothing_behind_needs_no_proof(monkeypatch):
    task, seen, _ = look_again(monkeypatch, *TWO_TURNS, looks=["UNSURE"], request="Click the two buttons on the left side of this window")
    assert task["state"] == "done" and len(seen) == 1


EDIT = "Remove the background of the product"


def test_a_picture_edit_is_compared_with_how_it_looked_before(monkeypatch):
    """The first Mac test: "Removed the background" over an unchanged picture."""
    task, seen, prompts = look_again(monkeypatch, 'click 10 10\ndone "Removed the background."', 'click 20 20\ndone "Removed the background."',
                                     looks=["MISSING: the picture looks the same", "MISSING: the picture looks the same"], request=EDIT)
    assert task["state"] != "done" and [len(x) for x in seen] == [2, 2]  # before and after, although the first run was one turn
    assert any("Compare the picture being edited" in p for p in prompts)


def test_a_picture_edit_nobody_could_see_is_not_called_done(monkeypatch):
    task, _, _ = look_again(monkeypatch, 'click 10 10\ndone "Removed the background."', 'click 20 20\ndone "Removed the background."',
                            looks=["UNSURE", "UNSURE"], request=EDIT)
    assert task["state"] != "done"


def test_a_picture_edit_that_shows_is_done(monkeypatch):
    task, _, _ = look_again(monkeypatch, 'click 10 10\ndone "Removed the background."', looks=["DONE"], request=EDIT)
    assert task["state"] == "done"
