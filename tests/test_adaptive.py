import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import pytest
from test_fast15 import session
from skyfall import adaptive, workflows, tool_learning


@pytest.mark.parametrize("text",[
    "What am I looking at?", "What is wrong here?", "Which button should I click on this form?",
    "What does this warning mean?", "Compare these designs", "Describe this dashboard",
    "How do I fix this error?", "What does this mean?", "Where should I click?",
])
def test_visual_intent(text):
    async def run():
        s = session()
        s.local = False
        s.require_key = Mock()
        b = SimpleNamespace(cfg=SimpleNamespace(guide=True),hints=[],private_hints=[])
        s.brain = Mock(return_value=b)
        s.plan = AsyncMock()
        try:
            await s.listen(b"",transcript=text)
            assert s.job
            await s.job
            assert s.brain.call_args.kwargs["observe"] is True
        finally:
            await s.close()
    asyncio.run(run())


def test_learning(tmp_path):
    assert adaptive.command("remember tab name sea enn means cnn")==("teach",("sea enn","cnn"))
    assert not adaptive.command("remember tab name close google means cnn")
    adaptive.update(tmp_path,"teach",("sea enn","cnn"))
    _, aliases, _ = adaptive.update(tmp_path,"load")
    assert adaptive.rewrite("Switch to the sea enn tab",aliases)=="Switch to the cnn tab"
    for q in ["close sea enn tab","do not switch to sea enn tab","send sea enn tab"]:
        assert adaptive.rewrite(q,aliases)==q
    for i in range(2):
        score,_,_=adaptive.update(tmp_path,"vote",1)
        assert adaptive.style(score,"What is gravity?")==("" if not i else "detailed")
    assert adaptive.style(score,"Explain in 10 words")==""
    assert adaptive.update(tmp_path,"clear")== (0,{},0)
    assert adaptive.update(tmp_path,"load")== (0,{},0)


def test_scope():
    assert adaptive.scope({"frontmost_bundle":"com.google.Chrome"},"make this blue") is None
    assert adaptive.scope({"frontmost_bundle":"com.google.Chrome"},"in Canva") != adaptive.scope({"frontmost_bundle":"com.google.Chrome"},"in Photoshop")
    assert not workflows.observe_only("Describe this app and click the first button")
    assert not workflows.needs_desktop("How do bridges work?")


def test_profile_session(tmp_path,monkeypatch):
    async def run():
        s = session()
        s.local = False
        s.cfg.data_dir=str(tmp_path)
        answer=AsyncMock(return_value="A complete explanation.")
        monkeypatch.setattr(workflows,"answer",answer)
        monkeypatch.setattr("skyfall.server.session.get_provider",Mock())
        try:
            await s.receive(json.dumps({"type":"conversation.memory","data":{"enabled":True,"learning":True}}))
            await s.start("Remember tab name sea enn means cnn",user=True)
            assert s.profile[1]=={"sea enn":"cnn"}
            for text in ["Explain waves","Elaborate more","Tell me more","Explain light"]:
                await s.direct_answer(text,None)
            assert answer.call_args.kwargs.get("preference")=="detailed"
            await s.receive(json.dumps({"type":"conversation.memory","data":{"enabled":False}}))
            assert not s.learning and not s.profile[1]
            assert tool_learning.database(tmp_path).exists()
        finally:
            await s.close()
    asyncio.run(run())


def test_explicit_overrides():
    assert not adaptive.style(-3, "Go deeper")
    assert not adaptive.style(3, "Be brief")
    assert workflows.observe_only("What is the large code on this page and what color is the circle?")


def test_behind_panel_typed_fallback():
    async def run():
        s = session()
        s.local = False
        s.require_key = Mock()
        s.state = {"frontmost_app":"Finder"}
        b = SimpleNamespace(cfg=SimpleNamespace(guide=True),hints=[],private_hints=[])
        s.brain = Mock(return_value=b)
        s.plan = AsyncMock()
        s.queue_read = Mock()
        try:
            prompt = "What application is visible behind Bossmouse? Answer only; do not click anything."
            await s.receive(json.dumps({"type":"input.text.append","data":{"text":prompt}}))
            s.queue_read.assert_not_called()
            assert s.brain.call_args.kwargs["observe"] is True
            await s.job
        finally:
            await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("query", ["Close the tab", "Close this tab", "Close the tab I'm on",
    "Close this browser tab please", "Dismiss the tab I am using", "Close the visible tab"])
def test_speech_selection_does_not_turn_into_a_title(query):
    from skyfall.audio.handsfree import spoken_request
    async def run():
        s = session()
        s.local = False
        s.capabilities.add("visible.close")
        s.native_action = AsyncMock()
        try:
            await s.listen(b"",transcript=spoken_request(query))
            s.native_action.assert_awaited_once_with("apps.close",action="frontTab",names="foreground")
        finally:
            await s.close()
    asyncio.run(run())


def test_visual_continuity():
    async def run():
        s = session()
        s.recall_enabled = True
        s.local = False
        s.state = {"frontmost_bundle":"org.editor"}
        s.require_key = Mock()
        b = SimpleNamespace(cfg=SimpleNamespace(guide=True),hints=[],private_hints=[])
        s.brain = Mock(return_value=b)
        s.plan = AsyncMock()
        try:
            s.remember_reply("What color is this circle?","Purple")
            s.visual_turn = (s.last_reply,"org.editor","What color is this circle?")
            assert not s.visual_followup("Open Calculator")
            await s.start("What changed?",user=True)
            await s.job
            assert s.brain.call_args.kwargs["observe"]
            assert any("circle" in h for h in b.private_hints)
            s.state["frontmost_bundle"]="org.other"
            assert not s.visual_followup("Explain that")
            assert not s.visual_followup("What changed?")
        finally:
            await s.close()
    asyncio.run(run())


def test_learning_scope_and_expiry(tmp_path,monkeypatch):
    assert adaptive.command("When I say sea enn, I mean cnn tab")==("teach",("sea enn","cnn"))
    assert not adaptive.command("When I say close, I mean cnn tab")
    scope="editor"
    result=SimpleNamespace(status="done",commands=1,verified_p=.93)
    tool_learning.save_verified(tmp_path,scope,{"file":["new"]},result)
    assert tool_learning.load(tmp_path,scope)=={"file":["new"]}
    future=tool_learning.time.time()+tool_learning.ROUTE_TTL+1
    monkeypatch.setattr(tool_learning.time,"time",lambda:future)
    assert not tool_learning.load(tmp_path,scope)


def test_create_requires_an_explicit_single_editor():
    for q in ("Create a blank 960 by 540 design in Canva", "In Canva make a new canvas 960 x 540 pixels"):
        assert workflows.canvas_size(q)==dict(app="canva",width="960",height="540",intent="create")
    assert workflows.canvas_size("Create a 600 by 900 document in Adobe Photoshop")["intent"]=="create"
    for q in ("Create 400 by 500","In Canva create 400 by 500 in Photoshop",
              "Create 400 by 500 in Canva and publish","Don't create 400 by 500 in Canva"):
        assert not workflows.canvas_size(q)


@pytest.mark.parametrize("verified", [True, False])
def test_corrected_focus_requires_receipt_and_expires(verified):
    async def run():
        s = session()
        s.local = False
        s.learning = s.recall_enabled = True
        s.capabilities.add("native.result")
        await s.live_start("local:stream")
        async def request(key, kind, timeout, **data):
            return data["names"] == "canva" and verified
        s.request = request
        try:
            await s.listen(b"", transcript="Switch to the canvas tab")
            await asyncio.gather(*tuple(s.read_jobs))
            await s.listen(b"", transcript="No, I meant the Canva tab")
            await asyncio.gather(*tuple(s.read_jobs))
            assert s.session_aliases == ({"canvas": "canva"} if verified else {})
            assert not s.profile[1]
            await s.live_stop()
            assert not s.session_aliases
        finally:
            await s.close()
    asyncio.run(run())


def test_visual_focus_and_utterance_scope():
    from skyfall.audio.handsfree import spoken_request
    for text in ["Can you see this toolbar?", "Describe the selected layer", "What is visible right now?"]:
        assert workflows.observe_only(text)
    assert not workflows.observe_only("Describe this panel then click save")
    assert not adaptive.corrected_tab("I meant close the other tab")
    assert spoken_request("switch, switch to um the Canva tab") == "switch to the Canva tab"
    assert adaptive.rewrite("Go back to the canvas tab", {"canvas":"canva"}) == "Go back to the canva tab"


def test_news_prefers_newer_and_deduplicates_across_days(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from email.utils import format_datetime
    from skyfall import public_lookup

    def item(title, hours):
        date = format_datetime(datetime.now(timezone.utc)-timedelta(hours=hours))
        return f'<item><source url="https://news.example"/><pubDate>{date}</pubDate><title>{title}</title></item>'

    xml = "<rss>" + item("SpaceX launch", 50) + item("SpaceX update", 1) + item("SpaceX update", 30) + "</rss>"
    monkeypatch.setattr(public_lookup, "fetch", AsyncMock(return_value=xml.encode()))
    hits = asyncio.run(public_lookup.snippets(None, "Latest news about SpaceX"))
    assert len(hits) == 2 and "SpaceX update" in hits[0][1]


def test_canva_spoken_size_only():
    from skyfall.audio.handsfree import spoken_request
    size = spoken_request("In Canvas set the size to 960 by 540.")
    assert workflows.canvas_size(size) == {"app":"canva","width":"960","height":"540"}
    for text in ["Close the Canvas tab", "Do not set the Canvas size to 960 by 540", "Write Canvas set size to 960 by 540"]:
        assert not workflows.canvas_size(spoken_request(text))
