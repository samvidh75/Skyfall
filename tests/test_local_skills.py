import asyncio
import threading
import pytest
from skyfall import skills_local as sk
from skyfall.elements import ElementTable
from test_server import client, send, until


@pytest.mark.parametrize(
    "text,want",
    [
        ("Calculate 3.4 plus 1.5", "4.9"),
        ("What is 18 percent of 200?", "36"),
        ("Calculate 1 divided by 3", "approximately 0.33333333"),
        ("Calculate -3 × 4", "-12"),
        ("Calculate 2 + 3 and calculate 10 minus 8", "2 plus 3 is 5, and 10 minus 8 is 2."),
        ("Calculate 125 times 24 and calculate 15 plus 27", "125 times 24 is 3000, and 15 plus 27 is 42."),
        ("Calculate 125 x 24 and 15+27", "125 times 24 is 3000, and 15 plus 27 is 42."),
        ("Calculate 8÷2 and 2*2 and 8÷2", "8 divided by 2 is 4, 2 times 2 is 4, and 8 divided by 2 is 4."),
        ("Calculate 20%50 and 1/3", "20 percent of 50 is 10, and 1 divided by 3 is approximately 0.33333333."),
    ],
)
def test_math(text, want):
    assert asyncio.run(sk.answers(sk.local_jobs(text))) == want


@pytest.mark.parametrize(
    "text",
    [
        "Calculate 1/0",
        "Calculate 1+1 then email",
        "Calculate 1 + 1 and send money",
        "time in nowhere",
        "open Maps",
        "calculate 9**9",
        "calculate 9+1\nquit",
    ],
)
def test_whole_request(text):
    assert not sk.local_jobs(text)


def test_parallel(monkeypatch):
    barrier = threading.Barrier(2, timeout=2)

    def solve(j):
        barrier.wait()
        return j[0]

    monkeypatch.setattr(sk, "solve", solve)
    assert (
        asyncio.run(sk.answers(sk.local_jobs("Time in London and time in Mumbai and time in London")))
        == "london; mumbai; london"
    )


def test_zones():
    assert "Tokyo" in asyncio.run(sk.answers(sk.local_jobs("Time in Tokyo")))


def test_speech():
    assert sk.correct("Open Crome and Dictionery") == "Open Chrome and Dictionary"
    assert (
        sk.correct("Play summer rayna India's got lay tent on YT") == "Play Samay Raina India’s Got Latent on YouTube"
    )
    for t in ["Type Crome", "Do not open Crome", "Open Crome and post", "play https://example.com/yt", "Open file.txt"]:
        assert sk.correct(t) == t


def test_context():
    memory = "Recent tasks (newest first): Play another one | Play jazz on YouTube | open Chrome"
    assert "jazz" in sk.followup("Play another one", memory)
    assert not sk.followup("Play another one", "")
    assert not sk.followup("Send another one", memory)


def test_evidence():
    p = sk.Playback()

    def feed(seq, value, button="Pause"):
        p.observe(
            ElementTable(
                str(seq),
                seq,
                1,
                1,
                {1: dict(role="AXSlider", title="Seek", value=value), 2: dict(role="AXButton", title=button)},
                t=seq,
            )
        )
        return p.confirmed

    assert not feed(1, 10)
    assert not feed(2, 10)
    assert feed(3, 11)
    assert not feed(4, 12, "Play")
    assert not feed(5, 13)
    assert not feed(6, 140)
    assert "couldn't verify playback" in sk.playback_report("Now playing jazz", False)


def test_local_socket(monkeypatch):
    from brain_host import as_brain_host
    as_brain_host(monkeypatch, "macos")
    async def run():
        async with client("background", platform="macos") as (ws, s):
            await send(ws, "input.text.append", text="Calculate 12 times 5 and calculate 3+6")
            assert (await until(ws, "calculation.preview"))["text"] == "12 times 5 is 60, and 3 plus 6 is 9."

    asyncio.run(run())


def test_correction_socket(monkeypatch):
    from brain_host import as_brain_host
    from test_server import ack
    as_brain_host(monkeypatch,"macos")
    async def run():
        async with client("background",platform="macos") as (ws,s):
            await send(ws,"input.text.append",text="Open Crome and Dictionery",spoken=True)
            for app in ("Google Chrome","Dictionary"):
                c=(await until(ws,"computer.commands"))["cmds"][0]
                assert c["line"]==f'open "{app}"'
                await ack(ws,c)
            await until(ws,"computer.label.updated",label="Listening")
    asyncio.run(run())


def test_unverified_player_report(monkeypatch):
    from brain_host import as_brain_host
    from test_background_recovery import planner
    from test_server import ack

    as_brain_host(monkeypatch, "macos")
    seen = []
    planner(monkeypatch, [['say "Now playing jazz"']], seen)

    async def run():
        async with client("background", platform="macos") as (ws, s):
            s.cfg.provider = "openrouter:test/planner"
            await send(ws, "memory.set", text="Recent tasks (newest first): Play jazz on YouTube")
            await send(ws, "input.text.append", text="Play another one")
            assert "couldn't verify playback" in (await until(ws, "say"))["text"]
            cmd = (await until(ws, "computer.commands"))["cmds"][0]
            assert "Now playing jazz" not in cmd["line"]
            await ack(ws, cmd)
            assert "Possible previous media request" in str(seen)
    asyncio.run(run())
