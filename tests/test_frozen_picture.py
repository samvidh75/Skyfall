"""Chrome behind another app does not draw: the elements are the evidence."""
import asyncio
import types

import pytest

from skyfall import spoken
from skyfall.brain import loop
from skyfall.elements import ElementStore, parse_table


def table(frozen=True, **over):
    els = [dict(n=1, role="checkbox", title="I agree", value="1", x=10, y=10, w=20, h=20),
           dict(n=2, role="slider", title="Volume", value="80", x=10, y=50, w=90, h=20)]
    return {"table": "t1", "frame_seq": 3, "frame": [1280, 800], "elements": els, "frozen": frozen, **over}


def test_the_list_says_ticked_and_values():
    t = parse_table(table())
    text = "\n".join(t.lines(states=True))
    assert t.frozen and '"I agree" (ticked)' in text and '= "80"' in text
    off = table()
    off["elements"][0]["value"] = "0"
    assert "(not ticked)" in "\n".join(parse_table(off).lines(states=True))


def test_an_unchanged_table_still_counts_as_read():
    store = ElementStore()
    store.receive(table())
    before = store.latest.read = store.latest.read - 5
    store.receive({"table": "t1", "frame_seq": 3, "frame": [1280, 800], "unchanged": True, "frozen": True})
    assert store.latest.read > before and store.latest.frozen
    store.receive({"table": "t1", "frame_seq": 4, "frame": [1280, 800], "unchanged": True})
    assert not store.latest.frozen


@pytest.mark.parametrize("frozen", [True, False])
def test_the_finish_check_reads_the_list_only_when_the_picture_is_old(frozen):
    store = ElementStore()
    store.receive(table(frozen))
    me = types.SimpleNamespace(elements=store, _did=['press #1 = "I agree"'], space="pixels")

    async def go():
        async def client():
            await asyncio.sleep(0.2)
            store.receive({"table": "t1", "frame_seq": 3, "frame": [1280, 800], "unchanged": True, "frozen": frozen})
        later = asyncio.create_task(client())
        text = await loop.Brain._behind_evidence(me)
        await later
        return text

    text = asyncio.run(go())
    assert ("(ticked)" in text and '= "I agree"' in text) if frozen else text == ""


@pytest.mark.parametrize("line", ["reopen chrome", "restart Chrome", "relaunch google chrome", "close chrome and open it again"])
def test_reopening_chrome_is_only_done_in_these_words(line):
    got = spoken.understand(line)
    assert getattr(got, "control", None) == "reopen_chrome"
    assert getattr(spoken.understand("open chrome"), "control", None) != "reopen_chrome"


def test_tabs_and_videos_are_browser_work_from_another_app():
    from skyfall import mind
    assert mind.browser_work("close the Netflix tab", "Claude") == "Google Chrome"
    assert mind.browser_work("click on the second video", "Notes") == "Google Chrome"
    assert mind.browser_work("close the Netflix tab", "Safari") == ""
    assert mind.browser_work("send the message", "Claude") == ""


def test_a_second_close_never_runs_on_another_thing():
    from skyfall.commands import Command, parse_line
    from skyfall.elements import ElementTable

    def brain(task, name="Close"):
        els = {4: dict(role="button", title=name, x=300, y=5, w=10, h=10)}
        me = object.__new__(loop.Brain)
        me.cfg = types.SimpleNamespace(dry_run=False, guide=False)
        me.table, me.task, me.ring = ElementTable("t", 1, 1280, 800, els), task, types.SimpleNamespace(changes=9)
        me._landed, me._asked_again, me._final, me._turn_no = {}, set(), {"close": 1}, 2
        return me

    line = parse_line("click 305 10")
    assert isinstance(line, Command)
    assert brain("close the Netflix tab")._already_pressed(line)
    assert not brain("close all Netflix tabs")._already_pressed(line)
    assert not brain("close the Netflix tab", "Play")._already_pressed(line)


@pytest.mark.parametrize("approved,asked_before,opened", [(True, False, True), (False, False, False), (None, False, False), (True, True, False)])
@pytest.mark.parametrize("blank", [True, False])
def test_chrome_is_reopened_only_when_the_user_approves(blank, approved, asked_before, opened):
    from skyfall.server.session import Session
    s = object.__new__(Session)
    s.draws_until = 0.0
    s.told_frozen, s.capabilities, s.stopping, sent = asked_before, ["native.result", "system.control"], False, []
    s.guard_tripped = lambda: False

    async def request(key, kind, timeout, **data):
        sent.append(data.get("action") or kind)
        return approved if kind == "confirm.request" else True

    async def nothing(*a, **k):
        return True

    s.request, s.label, s.work_in, s.emit = request, nothing, nothing, nothing
    store = ElementStore()
    store.receive(table(blank=blank))
    opened = opened and blank  # a page whose controls are listed needs no picture
    assert asyncio.run(Session.wake_browser(s, types.SimpleNamespace(elements=store))) is opened
    assert ("reopen_chrome" in sent) is opened and (blank and not asked_before or not sent)


def test_the_final_check_reads_the_settings_themselves():
    """A slider at 51 looked like "about 80" in the picture and was called done."""
    from skyfall.elements import ElementTable

    def el(role, title, value=""):
        return {"role": role, "title": title, "value": value, "x": 1, "y": 1, "w": 9, "h": 9}

    t = ElementTable("t1", 1, 100, 100, {1: el("AXSlider", "Volume", "51"), 2: el("AXButton", "Save"), 3: el("AXCheckBox", "I agree", "1"),
                                         4: el("AXPopUpButton", "Colour", "Blue")})
    said = t.settings()
    assert len(said) == 3 and any("51" in s for s in said) and any("ticked" in s for s in said) and any("Blue" in s for s in said)


def test_a_verdict_after_the_parts_is_read():
    """The checker writes a line for each part first; its verdict is the last line."""
    import re

    from skyfall.brain import loop

    src = __import__("inspect").getsource(loop.Brain._look_again)
    pattern = re.search(r'finditer\(r"(.+?)", reply, re\.M\)', src)[1]
    reply = "PART: scroll to the bottom = scroll\nPART: load more videos = NONE\nMISSING: the button was not pressed"
    assert [m[1] for m in re.finditer(pattern, reply, re.M)] == ["MISSING"]
    assert loop._SEVERAL.search("scroll to the bottom and load more videos") and not loop._SEVERAL.search("tick the box")


def test_a_playing_video_is_left_to_the_clients_own_check():
    """Its pixels always differ, so the brain refused every click on it."""
    from io import BytesIO
    from types import SimpleNamespace as NS

    from PIL import Image

    from skyfall.commands import parse_line
    from skyfall.server import dispatch

    def frame(colour, t, **meta):
        out = BytesIO()
        Image.new("RGB", (200, 200), colour).save(out, "JPEG")
        return NS(width=200, height=200, jpeg=out.getvalue(), t=t, meta={"display": 1, **meta})

    click = parse_line("click 100 100")
    assert dispatch.stale(click, frame("red", 0), frame("blue", 3), 3)
    assert not dispatch.stale(click, frame("red", 0), frame("blue", 3, changed_rect=[0, 0, 200, 200]), 3)


@pytest.mark.parametrize("listed_after", [None, 0.2])
def test_a_page_opened_behind_is_asked_about_only_when_it_stays_unlisted(monkeypatch, listed_after):
    monkeypatch.setattr(loop, "BLANK_S", 0.5)
    store, asked = ElementStore(), []
    store.receive(table(blank=True))

    async def on_blank():
        asked.append(1)

    me = types.SimpleNamespace(elements=store, on_blank=on_blank, cfg=types.SimpleNamespace(dry_run=False, guide=False),
                               _stopping=lambda: False, _log=lambda *a, **k: None)

    async def go():
        if listed_after:
            asyncio.get_running_loop().call_later(listed_after, lambda: store.receive(table()))
        await loop.Brain._page_listed(me)

    asyncio.run(go())
    assert bool(asked) is (listed_after is None)


@pytest.mark.parametrize("change", [True, False])
def test_behind_the_user_the_list_shows_whether_a_press_did_something(change):
    """No new picture comes from there: every press was called "no visible change"."""
    from skyfall.commands import parse_line
    store, waited = ElementStore(), []
    store.receive(table())
    store.receive({"table": "t1", "frame_seq": 3, "frame": [1280, 800], "unchanged": True, "frozen": True})
    assert store.behind_changes == 0

    async def wait_change_after(*a, **k):
        waited.append(1)

    me = object.__new__(loop.Brain)
    me.cfg = types.SimpleNamespace(dry_run=False, app_response_timeout_s=1.5)
    me.elements, me.feedback, me.ring = store, [], types.SimpleNamespace(wait_change_after=wait_change_after)
    me._last_dispatch_t = me._last_dispatch_client_t = me._last_posted_client_t = 1.0

    async def go():
        me._last_mutating_cmd = parse_line("click 20 20")
        me._behind_at_mutation = (store.behind_changes, loop.time.monotonic())
        at = asyncio.get_running_loop()
        for i in range(1, 6):
            again = {"table": "t1", "frame_seq": 3, "frame": [1280, 800], "unchanged": True, "frozen": True}
            at.call_later(i * 0.3, store.receive, table(table="t2") if change and i == 1 else again | ({"table": "t2"} if change else {}))
        return await me._settle()

    assert asyncio.run(go()) is (not change)
    assert bool(me.feedback) is (not change) and not waited
