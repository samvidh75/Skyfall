"""Learning with only a Gemini key: the offline checker cannot see, so it always
answers 0.5 and no finished task ever counted. Evidence comes from the model's
second look, or from the screen that changed on a short task."""

import asyncio
import io
import time

import brain_host
import httpx
import pytest
from PIL import Image
from sim_mac import HEADER, Mac, Simulation

from skyfall.brain.loop import RunResult
from skyfall.experience import START, Experience, outcome
from skyfall.providers import _http


@pytest.mark.parametrize("p, seen, worked", [(0.5, True, True), (0.5, False, None), (0.9, False, True)])
def test_what_counts_as_worked(p, seen, worked):
    assert outcome(RunResult("done", verified_p=p, commands=2, seen=seen)) is worked


@pytest.mark.parametrize("changes, learned", [(True, True), (False, False)])
def test_a_finished_task_teaches_the_next_one(monkeypatch, tmp_path, changes, learned):
    brain_host.as_brain_host(monkeypatch, "macos")

    async def frame(self):
        self.seq += 1
        shade = 20 * self.seq % 256 if changes else 0
        jpeg = io.BytesIO()
        Image.new("RGB", (640, 400), (shade, 90, 90)).save(jpeg, "JPEG")
        await self.ws.send(HEADER.pack(1, time.monotonic() % 1000, self.seq) + jpeg.getvalue())
        await self.send("media.frame.meta", seq=self.seq, display=0)

    monkeypatch.setattr(Mac, "frame", frame)

    async def go():
        async with Simulation() as sim:
            sim.cfg.data_dir, sim.cfg.decider = str(tmp_path), "local"
            sim.google.plan = lambda p, images: 'press cmd+n\ndone "Made it."' if images else "DESKTOP Make a poster in Photoshop"
            sim.google.look = lambda p: "DONE" if changes else "UNSURE"
            async with sim.client() as mac:
                await mac.send("memory.set", text="")  # a fresh install: Memory is on, nothing is saved
                await mac.send("conversation.memory", enabled=True, learning=True)
                await asyncio.sleep(0.05)
                await sim.say(mac, "make a summer poster in Photoshop", timeout=15)
                await sim.say(mac, "make a winter poster in Photoshop", timeout=15)
                return [p for p, images in sim.google.prompts if images]

    prompts = asyncio.run(go())
    assert START not in prompts[0]
    assert (START in prompts[-1] and "worked 1 of 1" in prompts[-1]) is learned
    assert bool(Experience(tmp_path).routes()) is learned


def test_the_connection_opens_while_the_user_speaks_and_stays_open(monkeypatch):
    seen = []

    async def go():
        monkeypatch.setattr(_http, "_clients", {})
        base = "https://example.invalid/v1beta"
        c = _http.client(base)
        assert c._transport._pool._keepalive_expiry == _http.KEEP_OPEN_S > 60
        c._transport = httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(404))
        c._mounts = {}
        await _http.preconnect(base)
        c._transport = httpx.MockTransport(lambda r: (_ for _ in ()).throw(httpx.ConnectError("offline")))
        await _http.preconnect(base)  # never an error of its own
        await c.aclose()

    asyncio.run(go())
    [request] = seen
    assert str(request.url) == "https://example.invalid" and request.method == "HEAD" and not request.content
    assert "x-goog-api-key" not in request.headers and "key" not in str(request.url)
