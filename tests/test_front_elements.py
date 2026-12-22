"""Element tables in whole-screen Background mode (capability `ax.elements.front`)."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import pytest

from skyfall.config import Config
from skyfall.elements import FRONT_ELEMENTS, ElementStore
from skyfall.providers.fake import FakeProvider
from skyfall.server import Hub
from test_elements import FIELD, SEARCH, SEND, payload
from test_server import frame, send, until
from ws_test_server import socket_dir, ws_connection
from brain_host import as_brain_host


@pytest.fixture(autouse=True)
def _mac_brain(monkeypatch):
    as_brain_host(monkeypatch, "macos")


@asynccontextmanager
async def screen_client(monkeypatch=None, script=None, mode="background", capabilities=(FRONT_ELEMENTS,), **extra):
    planner = FakeProvider(script=script or ['done "ok"'])
    if monkeypatch is not None:
        monkeypatch.setattr("skyfall.server.session.get_provider", lambda *_: planner)
        monkeypatch.setattr("skyfall.server.session.scripted", lambda *_: False)
    hub = Hub(Config(provider="fake", decider="fake", stt="fake:search"))
    with socket_dir() as tmp:
        async with ws_connection(hub.websocket, tmp + "/ws") as ws:
            await send(ws, "session.create", mode=mode, modes=["dry-run", "background", "drive", "guide"],
                       capabilities=list(capabilities), **extra)
            await until(ws, "session.created")
            await ws.send(frame())
            await send(ws, "media.frame.meta", seq=17, display=7)
            s = next(iter(hub.sessions))
            await s.ring.wait_first()
            yield ws, s, planner


@pytest.mark.parametrize(
    "why, kwargs",
    [
        ("no capability", dict(capabilities=("ax.elements",))),
        ("dry-run", dict(mode="dry-run")),
        ("guide", dict(mode="guide")),
        ("app capture without an app", dict(capture="app")),
    ],
)
def test_tables_are_refused_outside_whole_screen_background(why, kwargs):
    async def run():
        async with screen_client(**kwargs) as (ws, s, _):
            await send(ws, "ax.elements", **payload(FIELD))
            assert await until(ws, "error"), why
            assert s.elements.latest is None
            assert s.element_store(planning=True) is None

    asyncio.run(run())


def test_only_a_planned_task_uses_the_table():
    async def run():
        async with screen_client() as (_, s, _p):
            assert s.element_store() is None  # `act`: works from the screenshot, as before
            assert s.element_store(planning=True, observe=True) is None  # a screen question
            assert s.element_store(planning=True) is s.elements and s.elements.awaited

    asyncio.run(run())


def test_the_planner_presses_a_listed_button_on_the_whole_screen(monkeypatch):
    async def run():
        script = ['press #2\ndone "searched"\n']
        async with screen_client(monkeypatch, script) as (ws, s, planner):
            await send(ws, "input.text.append", text="press the search button")
            # The client reads the controls once the task starts, so the first
            # table arrives after the request.
            await until(ws, "computer.label.updated", label="Thinking")
            await send(ws, "ax.elements", **payload(FIELD, SEARCH))
            c = (await until(ws, "computer.commands"))["cmds"][0]
            assert c["line"] == "press #2" and c["element"] == dict(table="t1", n=2) and c["mode"] == "background"
            await ws.send(frame(18, "red"))
            await send(ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)])
            msgs = planner.calls[0]["messages"]
            assert "press #N" in msgs[0].content and '#2 button "Search" @105,18' in msgs[1].content

    asyncio.run(run())


def test_a_listed_send_button_still_asks(monkeypatch):
    async def run():
        async with screen_client(monkeypatch, ["press #3\n"]) as (ws, s, _):
            await send(ws, "input.text.append", text="press the third button")
            await until(ws, "computer.label.updated", label="Thinking")
            await send(ws, "ax.elements", **payload(FIELD, SEARCH, SEND))
            q = await until(ws, "confirm.request")  # asserts no computer.commands went out first
            assert q["summary"] == 'press #3 (button "Send")'
            await send(ws, "confirm.reply", confirm_id=q["confirm_id"], approved=False)

    asyncio.run(run())


def test_a_table_from_an_earlier_task_is_not_shown(monkeypatch):
    async def run():
        async with screen_client(monkeypatch) as (ws, s, planner):
            await send(ws, "ax.elements", **payload(FIELD, SEARCH))
            await asyncio.sleep(0.05)
            await ws.send(frame(30, "red"))  # the screen moved on; no table for it
            await send(ws, "media.frame.meta", seq=30, display=7)
            await asyncio.sleep(0.05)
            await send(ws, "input.text.append", text="press the search button")
            await until(ws, "computer.commands")
            msgs = planner.calls[0]["messages"]
            assert "press #N" not in msgs[0].content and "#2 button" not in msgs[1].content

    asyncio.run(run())


def test_the_first_table_is_waited_for_only_when_one_is_coming():
    async def run():
        loop = asyncio.get_running_loop()
        store = ElementStore()
        t = loop.time()
        assert await store.wait_for(17, 128, 80, timeout=0.2) is None
        assert loop.time() - t < 0.1  # a client that sends none costs nothing
        store.awaited = True
        loop.call_later(0.02, store.receive, payload(FIELD))
        w, h = payload(FIELD)["frame"]
        assert await store.wait_for(payload(FIELD)["frame_seq"], w, h, timeout=1) is store.latest
        assert store.latest is not None

    asyncio.run(run())
