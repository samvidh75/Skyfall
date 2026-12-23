import asyncio
from pathlib import Path
import pytest
from skyfall import projects, workflows
from skyfall.audio.refine import refine
from skyfall.server.session import Session
from skyfall.config import Config


def test_numbers():
    assert workflows.refine_batch("draft an email about Thursday and calculate fifteen plus twenty seven", refine).endswith("calculate 15 plus 27")


def test_job(tmp_path,monkeypatch):
    monkeypatch.setattr(Path,"home",lambda:tmp_path)
    async def run():
        s=Session(Config(stt="parakeet:v3"))
        s.owner,s.local,s.platform,s.mode=True,False,"macos","background"
        s.modes.add(s.mode)
        events=[]
        async def emit(event, **d):
            events.append(d.get("text",""))
        s.emit=emit
        await s.start("start project demo calculate 9 times 8 in parallel with create a Canva square called Sea then create a Photoshop story titled Salt",user=True)
        await s.project_job
        assert "3 outputs" in events[-1],events
        out=next(tmp_path.rglob("demo"))
        assert (out/"1-1-calculation.txt").read_text()=="72"
        art=out/"1-2-design.svg"
        assert b"Sea" in art.read_bytes()
        before=art.stat().st_mtime_ns
        last=out/"2-1-design.svg"
        last.unlink()
        await s.start("resume project demo",user=True)
        await s.project_job
        assert last.exists() and art.stat().st_mtime_ns==before
        art.write_text("user edit")
        await s.start("resume project demo",user=True)
        await s.project_job
        assert "paused" in events[-1] and art.read_text()=="user edit"
        await s.start("show project demo",user=True)
        await s.project_job
        assert "2/3 outputs verified" in events[-1]
        await s.close()
    asyncio.run(run())


@pytest.mark.parametrize("text",["send email to Sam","calculate 5 plus 2 then delete files","write a Python function for my API key"])
def test_invalid(text):
    with pytest.raises(ValueError):
        projects.parse(text)


def test_checked():
    def check(expr):
        return projects.checked_function("```python\ndef f(x,y):\n    return "+expr+"\n```","subtract")
    assert "a - b" in check("x-y")
    for expr in ["x+y","y-x","x-x","print(x)","x**y"]:
        with pytest.raises(ValueError):
            check(expr)


def test_spoken_workshop():
    text = "Uh draft an email about Thursday's workshop and calculate 125 times 24."
    parts = workflows.drafts(workflows.refine_batch(text, refine))
    assert [kind for kind, _ in parts] == ["email", "local"]
    assert parts[1][1] == (("125","times","24"),)
    negative = "Uh don't draft an email about Thursday"
    assert workflows.refine_batch(negative, refine) == negative


def test_generated_harness():
    code = "```python\ndef multiply(a,b):\n    return a*b\nif __name__ == '__main__':\n    assert multiply(2,3)==6\n```"
    assert projects.checked_function(code,"multiply")=="def multiply(a, b):\n    return a * b\n"


def test_natural_commands():
    from skyfall.audio.handsfree import spoken_request
    assert spoken_request("Hey, Bossmouse. Can you please calculate fifteen plus twenty seven") == "calculate 15 plus 27"
    assert spoken_request("Bossmouse, I want you to draft an email about Thursday") == "draft an email about Thursday"
    assert spoken_request("please don't open Calculator") == "don't open Calculator"


def test_workspace_resume_patching_and_concurrency(tmp_path,monkeypatch):
    import json
    from test_fast15 import session
    monkeypatch.setattr(Path,"home",lambda:tmp_path)
    root=tmp_path/"Library/Application Support/Skyfall/Projects"
    inbox=root/"Inbox"
    inbox.mkdir(parents=True)
    source=inbox/"note.txt"
    source.write_text("x"*140000+"first")
    async def run():
        s=session()
        s.local=False
        await s.start('start project sample attach note.txt then patch output 1-1 replace "first" with "updated"',user=True)
        await s.start("start project maths "+" then ".join(["calculate 8 times 7"]*14),user=True)
        assert len(s.project_jobs)==2
        await asyncio.gather(*s.project_jobs)
        await s.close()
        root1=root/"sample"
        out=root1/"2-1-patch.txt"
        assert out.read_text().endswith("updated") and source.read_text().endswith("first")
        state=json.loads((root1/"project.json").read_bytes())
        assert state["complete"] and state["revision"]==3 and len(state["blocks"]["1-1-attachment.txt"])==3
        source.unlink()
        (root1/"1-1-attachment.txt").unlink()
        out.unlink()
        s=session()
        s.local=False
        await s.start("resume project sample",user=True)
        await s.project_job
        assert out.read_text().endswith("updated")
        await s.start("repeat project maths as encore",user=True)
        await s.project_job
        assert (root/"encore"/"14-1-calculation.txt").read_text()=="56"
        await s.close()
    asyncio.run(run())


def test_blocks_refuse_corruption_and_traversal(tmp_path):
    import hashlib
    data=b"aaa"
    keys=projects.archive(tmp_path,data)
    (tmp_path/".blocks"/keys[0]).write_bytes(b"bad")
    for parts in [keys,["../note.txt"]]:
        with pytest.raises(ValueError):
            projects.restore(tmp_path,parts,hashlib.sha256(data).hexdigest())
    for q in ["attach ../note.txt",'patch output 1-1 replace "a" with "b"']:
        with pytest.raises(ValueError):
            projects.parse(q)


def test_exact_frame_match_and_verifier_scope():
    from test_replan_ax import _brain,_frame
    from skyfall.brain.loop import completion_checks
    b,_=_brain()
    assert asyncio.run(b._app_state(_frame(1)))
    assert not asyncio.run(b._app_state(_frame(0)))
    assert not asyncio.run(b._app_state(_frame(2)))
    for word,expected in [("upload","attachment"),("Photoshop","layer"),("Canva","canvas"),("play","playback"),("download","transfer")]:
        assert expected in completion_checks(word)


def test_new_command_routes_and_latency():
    from test_fast15 import session
    from skyfall.audio import handsfree
    from unittest.mock import AsyncMock
    import time
    async def run():
        s=session()
        s.local=False
        for q,kind,action in [("Inspect this page","browser.inspect","inspect"),("Check this form","browser.inspect","validate"),("Focus field 3","browser.inspect","focus"),("Create drawing canvas called draft","canvas.manage","create"),("Switch to canvas main","canvas.manage","switch"),("List drawing canvases","canvas.manage","list")]:
            await s.start(q,user=True)
            assert s.emit.await_args.args[0]==kind and s.emit.await_args.kwargs["action"]==action
        del s.emit
        token=handsfree.utterance_timing.set([time.monotonic()-.1,time.monotonic(),False])
        await s.emit("calculation.preview",text="private")
        await s.emit("say",text="another")
        assert s.last_latency[0]>=99 and s.last_latency[2]=="calculation.preview"
        handsfree.utterance_timing.reset(token)
        await s.close()
    asyncio.run(run())


def test_project_question_has_isolated_context(tmp_path,monkeypatch):
    from test_fast15 import session
    from unittest.mock import AsyncMock,Mock
    async def run():
        s=session()
        s.local=False
        s.require_key=Mock()
        monkeypatch.setattr(projects,"get_provider",lambda *args:"provider")
        answer=AsyncMock(return_value="The axis points at the pole.")
        monkeypatch.setattr(workflows,"answer",answer)
        await projects.run(s,projects.COMMAND.fullmatch("start project sky explain why sundials need latitude"),tmp_path)
        answer.assert_awaited_once_with("provider","explain why sundials need latitude",None)
        assert (tmp_path/"sky"/"1-1-answer.txt").read_text()=="The axis points at the pole."
        await s.close()
    asyncio.run(run())


def test_screen_target_changed_during_verification():
    from test_brain import make
    from skyfall.types import DisplayGeometry,Frame
    from types import SimpleNamespace
    async def run():
        b,*_=make([])
        b.task="Export this in Photoshop"
        async def judge(*args,text,images):
            assert "layer" in text and "filename" in text
            b.ring.push(Frame(b"next",1280,831,b.clock.now(),display=DisplayGeometry(2,0,0,1280,831,1.0)))
            return [SimpleNamespace(probability=.99,backend="test",latency_ms=1)]
        b._decide=judge
        assert await b._verify_done("Exported") is None
    asyncio.run(run())
