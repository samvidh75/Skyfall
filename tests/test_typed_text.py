"""What is typed for the user is never written to a log."""
import io

import pytest

from skyfall import typed_text
from skyfall.clock import SessionClock
from skyfall.commands import parse_line
from skyfall.telemetry import Telemetry

SECRET = "Tr0ub4dor&3-horse"


@pytest.fixture(autouse=True)
def nothing_kept():
    typed_text.forget_all()
    yield
    typed_text.forget_all()


def test_a_parsed_type_line_is_kept_out_of_the_log(tmp_path):
    cmd = parse_line(f'type "{SECRET}"')
    log = Telemetry(tmp_path, SessionClock(), session_id="x")
    log.event("turn_done", text=cmd.raw, nested={"said": [f"I typed {SECRET}"]}, p=cmd)
    log.close()
    written = (tmp_path / "x.jsonl").read_text()
    assert SECRET not in written and "[typed 17 chars: text]" in written
    assert cmd.args["text"] == SECRET  # what is typed is unchanged


def test_the_console_passes_other_words_on():
    typed_text.remember(SECRET, "password")
    out = io.StringIO()
    print(f"done: {SECRET} was entered", "press #3", file=typed_text.ScrubbedStream(out))
    assert out.getvalue() == "done: [typed 17 chars: password] was entered press #3\n"
