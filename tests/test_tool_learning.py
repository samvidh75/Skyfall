from types import SimpleNamespace

import pytest

from skyfall.brain.loop import observe_design
from skyfall.tool_learning import database, learning_scope, load, save_verified
from skyfall.workflows import learn_tools, needs_desktop


def test_navigation_is_learned_from_a_new_frame_and_reused_only_in_scope(tmp_path):
    scope = learning_scope("Chrome", "Edit in Canva")
    routes = {}
    observed = {}
    def table(seq, *labels):
        return SimpleNamespace(frame_seq=seq, elements={i: {"title": label} for i, label in enumerate(labels)})

    pending = ("custom size", 3, {"custom size"})
    observe_design(routes, pending, table(3, "width"), observed)
    assert not observed
    observe_design(routes, pending, table(4, "width", "height", "Quarterly customer list"), observed)
    assert observed == {"custom size": ["height", "width"]}
    save_verified(tmp_path, scope, observed, SimpleNamespace(status="done", commands=1, verified_p=.91))
    recalled = load(tmp_path, scope)
    assert recalled == observed
    assert database(tmp_path).stat().st_mode & 0o777 == 0o600
    assert not observe_design(recalled, None, table(5, "Layers"))
    assert "custom size revealed height, width" in observe_design(recalled, None, table(6, "Custom size"))
    assert load(tmp_path, learning_scope("Chrome", "Edit in Photoshop")) == {}
    assert load(tmp_path, learning_scope("Finder", "Edit in Canva")) == {}


@pytest.mark.parametrize("status,commands,confidence", [
    ("done", 0, .9), ("done", 1, None), ("done", 2, .6), ("unverified", 2, .9),
    ("asked", 1, .9), ("stopped", 1, .9),
])
def test_unverified_or_incomplete_work_does_not_create_lessons(tmp_path, status, commands, confidence):
    save_verified(tmp_path, "scope", {"custom size": ["width"]},
                  SimpleNamespace(status=status, commands=commands, verified_p=confidence))
    assert not database(tmp_path).exists()


def test_learn_this_tool_enters_observation_and_excludes_compound_requests():
    assert learn_tools("Please learn how to use this app.")
    assert needs_desktop("Learn this tool")
    assert not learn_tools("Learn this app and delete the document")


def test_inspect_request_constructs_a_read_only_brain(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from test_fast15 import session

    async def run():
        s = session()
        s.local = False
        s.require_key = Mock()
        s.capture_mode = "app"
        s.target_app = "Example Editor"
        brain = SimpleNamespace(cfg=SimpleNamespace(guide=True), hints=[], private_hints=[])
        s.brain = Mock(return_value=brain)
        s.plan = AsyncMock()
        try:
            await s.start("Learn this app", user=True)
            await s.job
            assert s.brain.call_args.kwargs["observe"] is True
            assert "Map the visible tool controls" in " ".join(brain.hints)
        finally:
            await s.close()
    asyncio.run(run())
