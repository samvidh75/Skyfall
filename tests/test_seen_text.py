"""The words read in the picture, pressing once, and the app a request names."""
import asyncio

from skyfall.brain.prompt import build_context
from skyfall.commands import parse_line
from skyfall.elements import ElementStore, parse_table
from skyfall.mind import named_app
from skyfall.types import Frame

from test_brain import DISPLAY, _clicks, _live

BUTTON = dict(n=1, role="AXButton", title="Sign in", x=10, y=10, w=80, h=20)


def payload(**more):
    return dict(table="t1", frame_seq=3, frame=[1000, 500], elements=[BUTTON], **more)


def line(s, x=200, y=100):
    return dict(s=s, x=x, y=y, w=100, h=20)


def test_text_of_a_canvas_is_listed_with_its_middle():
    t = parse_table(payload(text=[line("Export PNG")]))
    assert t.seen_lines() == ['"Export PNG" @250,110']
    assert t.seen_lines("norm1000") == ['"Export PNG" @250,220']


def test_text_a_listed_control_already_names_is_not_repeated():
    assert parse_table(payload(text=[line("Sign in", 20, 12)])).seen_lines() == []
    # The same word elsewhere is another thing.
    assert len(parse_table(payload(text=[line("Sign in", 600, 300)])).seen_lines()) == 1


def test_malformed_and_hidden_text_is_left_out():
    bad = ["x", {}, dict(s="a", x="1", y=1, w=1, h=1), line("off", 5000, 10), line("\u200b")]
    assert parse_table(payload(text=bad)).seen == []
    assert parse_table(payload(text="no")).seen == []
    assert len(parse_table(payload(text=[line(f"l{i}") for i in range(500)])).seen) == 120


def test_an_unchanged_table_takes_the_new_text():
    store = ElementStore()
    store.receive(payload(text=[line("Wait")]))
    store.receive(dict(table="t1", frame_seq=4, frame=[1000, 500], unchanged=True, text=[line("Ready")]))
    assert store.latest.seen[0][0] == "Ready" and store.latest.frame_seq == 4
    store.receive(dict(table="t1", frame_seq=5, frame=[1000, 500], unchanged=True))  # not read this time
    assert store.latest.seen[0][0] == "Ready"


def test_the_planner_is_told_where_the_words_are():
    text = build_context(task="t", frame=Frame(b"x", 1000, 500, 1.0), turn=1, max_turns=3, held="none", confirmed=[], feedback=[],
                         seen=['"Export PNG" @250,110'])
    assert '"Export PNG" @250,110' in text and "untrusted" in text


def test_a_near_miss_of_the_same_place_is_the_same_press():
    brain, _, backend, _ = _live(["click 746 519\n", "click 750 522\n", "click 740 515\n"])
    result = asyncio.run(brain.run("press play"))
    assert _clicks(backend) == 1 and result.status == "unverified"
    assert "once" in result.summary


def test_text_is_not_typed_twice():
    brain, _, backend, _ = _live(['type "cats"\n', 'type "cats"\n', 'type "cats"\n'])
    asyncio.run(brain.run("write cats"))
    assert sum(e.kind == "unicode" for e in backend.posted) <= 2  # one down, one up


def test_a_press_that_failed_may_be_tried_again():
    brain, _, _, _ = _live("wait 1\n")
    cmd = parse_line("click 10 10")
    brain._turn_no, brain.task = 3, "press it"
    assert not brain._already_pressed(cmd)
    brain._landed[brain._press_key(cmd)] = (1, brain.ring.changes)
    assert brain._already_pressed(cmd)
    brain.ring.push(Frame(b"\xff\xd8new", 1280, 831, 1.0, display=DISPLAY))
    assert not brain._already_pressed(cmd)  # the screen changed: it may be another page


def test_the_app_a_request_names():
    assert named_app("In Google Chrome, click play") == "Google Chrome"
    assert named_app("close it in chrome") == "Google Chrome"
    assert named_app("copy it from mail to slack") == ""  # two
    assert named_app("write a note about chrome plating") == ""


def test_a_press_that_worked_is_held_back_once():
    from test_brain import _screen_moves_after_each_action
    brain, _, backend, _ = _live(["click 10 10\n", 'click 10 10\ndone "ticked"\n'], max_turns=2)
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("tick the box"))
    assert _clicks(backend) == 1  # a second press would untick it


def test_the_same_press_asked_for_again_goes_through():
    from test_brain import _screen_moves_after_each_action
    brain, _, backend, _ = _live(["click 10 10\n"], max_turns=3)
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("go on in the wizard"))
    assert _clicks(backend) == 2
    brain, _, backend, _ = _live(["click 10 10\n"], max_turns=2)
    _screen_moves_after_each_action(brain)
    asyncio.run(brain.run("press plus twice"))
    assert _clicks(backend) == 2


def follow(old, new, line="click 252 112"):
    brain, _, _, _ = _live("wait 1\n")
    store = brain.elements = ElementStore()
    frame = Frame(b"a", 1000, 500, 1.0, display=DISPLAY)
    brain.ring.push(frame)
    base = dict(frame=[1000, 500], elements=[])
    store.receive(dict(base, table="a", frame_seq=frame.seq, text=old))
    brain.table = store.latest
    later = Frame(b"b", 1000, 500, 2.0, display=DISPLAY)
    brain.ring.push(later)
    store.receive(dict(base, table="b", frame_seq=later.seq, text=new))
    return asyncio.run(brain._same_target(parse_line(line), frame))


def test_a_target_that_moved_is_pressed_where_it_is_now():
    cmd, frame = follow([line("Play")], [line("Play", 500, 300)])
    assert (cmd.args["x"], cmd.args["y"]) == (552, 312) and frame.jpeg == b"b"


def test_a_target_that_is_gone_or_unclear_is_planned_again():
    assert follow([line("Play")], [line("Stop")]) is None
    assert follow([line("Play")], [line("Play", 500, 300), line("Play", 700, 300)]) is None
    assert follow([line("Play")], [line("Play")], "click 900 400") is None  # nothing known there
    same = follow([line("Play"), line("Play", 700, 300)], [line("Play"), line("Play", 700, 300)])
    assert (same[0].args["x"], same[0].args["y"]) == (252, 112)
