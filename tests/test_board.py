"""The brain's board: goal, parts and proof."""

from skyfall.brain.board import Board
from skyfall.commands import Command, parse_line


def board(*lines):
    b = Board()
    for line in lines:
        cmd = parse_line(line)
        assert isinstance(cmd, Command) and cmd.verb == "use", cmd
        b.take(cmd.args["tool"], cmd.args["text"])
    return b


def test_a_new_plan_keeps_what_was_proven():
    b = board('goal "tidy"', 'plan "mail moved | note written"', 'proof 1 "it is in Archive"', 'plan "note written | mail moved | alarm set"')
    assert b.left() == ["1. note written", "3. alarm set"]
    assert b.report() == "Done: mail moved. Not done: note written; alarm set."


def test_new_words_make_the_goal_old_until_a_new_one_is_written():
    b = board('goal "a"')
    b.heard("no, b")
    assert b.stale and "BEFORE the user's last words" in b.lines()
    b.take("goal", "b")
    assert not b.stale


def test_proof_needs_a_part_and_words():
    b = board('plan "one | two"')
    assert b.take("proof", "3: seen") and b.take("proof", "1:") and b.take("proof", "seen")
    assert not b.take("proof", "2: the list shows it") and b.left() == ["1. one"]


def test_a_noted_fact_that_fails_is_trusted_less_then_forgotten(tmp_path):
    from skyfall.app_notes import AppNotes

    notes = AppNotes(tmp_path / "k.json")
    notes.add("Mail", "Archive is under More")
    notes.add("Mail", "Labels are on the left")
    assert notes.doubt("mail", "something else") is None
    assert notes.doubt("mail", "archive is under more.") == "trusted less now"
    assert notes.for_app("Mail")[1][0].startswith("(was wrong once)")
    assert notes.doubt("Mail", "Archive is under More") == "forgotten"
    assert notes.for_app("Mail")[1] == ["Labels are on the left"]


def test_a_plan_copied_back_with_its_marks_keeps_its_proof():
    b = Board()
    b.take("plan", "total read | total in the note")
    b.take("proof", '1 "the sheet shows 3043"')
    b.take("plan", "1. total read [proven: the sheet shows 3043] | 2. total in the note [OPEN]")
    assert [p.text for p in b.parts] == ["total read", "total in the note"] and b.left() == ["2. total in the note"]
    b.take("plan", "total read | something new [proven: I say so]")  # a mark is no proof
    assert b.left() == ["2. something new"]


def test_what_was_proven_before_a_break_stays_proven_and_the_request_is_kept():
    old = Board()
    old.take("goal", "Theo muted and the note written")
    old.take("plan", "Theo muted | note written")
    old.take("proof", "1 the bell is crossed out")
    b = Board(before=old, asked="mute theo and write the note")
    assert "mute theo and write the note" in b.earlier() and "crossed out" in b.earlier()
    b.take("plan", "Theo muted | note written")
    assert b.left() == ["2. note written"] and b.parts[0].proof == "before the break: the bell is crossed out"
    b.take("plan", "something else")  # another request takes nothing over
    assert b.left() == ["1. something else"] and Board().earlier() == ""
