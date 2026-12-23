"""The conversation of this session: what the user said and what came of it.

Every request is understood with the last messages in view, so "create a new
file in it" after "open Photoshop" means Photoshop. With Memory on, requests
and their outcome are also kept on this computer (history.py), so a restart
does not end the conversation. Gone when Memory is off or cleared.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from .reason import SITES
from .spoken import understand
from .workflows import PRIVATE, SENSITIVE, acts_on_computer, clean

MESSAGES = 20
KEEP_S = 60 * 60  # an hour without use: a new conversation
ACTIVE_S = 90.0  # a reply this soon is meant for Bossmouse, without its name

_FILLER = re.compile(r"^(?:(?:and then|and|then|now|ok|okay|also|next|alright|so|aur|ab|phir)\b[, ]*)+", re.I)
_OPEN = re.compile(
    r"^(?:open(?: up)?|launch|start|go to|switch to|bring up|use|learn)\s+(?:the |my )?(?P<name>[\w][\w .&'+-]{0,50}?)"
    r"(?P<site> (?:in|on|using) (?:google )?(?:chrome|safari|the browser))?(?: (?:app|application|website|site))?"
    r"(?: (?:for me|please|now))*$", re.I)
_WITHIN = re.compile(r"\b(?:in|on|inside|into) (?:the |my )?(?:adobe )?(?P<name>[A-Z][\w+-]*(?: [A-Z0-9][\w+-]*){0,2}|photoshop|canva|gmail|chrome|youtube|notes|excel|word|powerpoint|figma|instagram)\b")
_NOT_A_NAME = re.compile(r"^(?:it|this|that|there|them|here|the|a|an|my|new|another|last|next|previous|first|file|folder|tab|window|"
                         r"live|page|settings|link|app|document|project|video|photo|image|song|recording|timer|screenshot)\b", re.I)
_IN_IT = re.compile(r"\b(?:in|on|into|inside|within) (?:it|there|that app|that one|the same app|the same one|the app)(?=$|[\s,.!?])|\bthere(?=[.!?]*$)", re.I)
_TO_IT = re.compile(r"^(?P<verb>close|quit|exit|hide|minimi[sz]e|maximi[sz]e|switch to|go to|go back to|open) (?:it|that app|that one|the app)(?: again| now| please)*$", re.I)
_BEFORE_IT = re.compile(r"\b(?:and|then)\b|[,;]", re.I)
_BACK = re.compile(r"\b(?:it|its|that|this|those|these|them|there|he|she|him|his|her|they|their|one|same|again|another|instead|previous|earlier|above|"
                   r"usko|usme|usmein|isko|isme|ismein|wahan|yeh|woh|uska)\b", re.I)
_FAILED = re.compile(r"did not run|couldn.t|could not|didn.t|not finished|can.t\b", re.I)


@dataclass
class Turn:
    at: float
    scope: tuple
    said: str
    reply: str = ""
    user: bool = True
    private: bool = False  # the reply can hold what was on the screen
    subject: str = ""  # the app or site this message was about
    site: bool = False
    closed: bool = False
    done: bool | None = None  # a task: was it finished
    key: str = field(default_factory=lambda: uuid.uuid4().hex)  # its row in the history


def refers(text: str) -> bool:
    """The words need an earlier message to make sense."""
    return bool(_BACK.search(text))


class Talk:
    def __init__(self) -> None:
        self.turns: list[Turn] = []
        self.open: Turn | None = None  # the message being worked on

    def clear(self) -> None:
        self.turns.clear()
        self.open = None

    def restore(self, now: float, scope: tuple, rows: list) -> None:
        """Go on after a restart. `rows`: (seconds ago, said, reply, done)."""
        if self.turns:
            return
        for ago, said, reply, done in rows:
            if ago <= KEEP_S:
                self.heard(now - ago, scope, said)
                if self.open:
                    self.open.reply, self.open.done = reply or ("" if done is None else "done" if done else "not finished"), done
        self.open = None

    def recent(self, now: float, scope: tuple) -> list[Turn]:
        """Another account, model company, mode or shared app is another conversation."""
        if self.turns and now - self.turns[-1].at > KEEP_S:
            self.turns.clear()
        self.turns = [t for t in self.turns if t.scope == scope][-MESSAGES:]
        if self.open not in self.turns:
            self.open = None
        return self.turns

    def heard(self, now: float, scope: tuple, text: str, user: bool = True) -> None:
        self.recent(now, scope)
        self.open = None
        if PRIVATE.search(text) or SENSITIVE.search(text):
            return
        line = _FILLER.sub("", clean(text)).strip(" .!?")
        turn = Turn(now, scope, text[:400], user=user)
        if m := _OPEN.fullmatch(line):
            if not _NOT_A_NAME.match(m["name"]):
                turn.subject, turn.site = m["name"], bool(m["site"]) or m["name"].lower() in SITES
        elif (m := _WITHIN.search(text)) and not _NOT_A_NAME.match(m["name"]):
            turn.subject, turn.site = m["name"], m["name"].lower() in SITES
        turn.closed = bool(re.match(r"(?:close|quit|exit)\b", line, re.I))
        self.turns = [*self.turns, turn][-MESSAGES:]
        self.open = turn

    def replied(self, now: float, text: str, private: bool = False, final: bool = False) -> None:
        """What Bossmouse said to the open message. The last word counts."""
        turn = self.open
        if turn is None or not text:
            return
        if PRIVATE.search(text) or SENSITIVE.search(text):
            text = "(kept out of the conversation)"
        turn.reply, turn.at = " ".join(text.split())[:600], now
        turn.private = turn.private or private
        if _FAILED.search(turn.reply) and _OPEN.fullmatch(_FILLER.sub("", clean(turn.said)).strip(" .!?")):
            turn.subject = ""  # it is not open
        if final:
            self.open = None

    def rows(self, now: float, scope: tuple) -> list[tuple[str, str, bool]]:
        """(said, reply, from the user) before the open message, for the planner."""
        return [(t.said, t.reply or "done", t.user) for t in self.recent(now, scope) if t is not self.open]

    def lines(self, now: float, scope: tuple) -> str:
        """The same for a step that may search the web: nothing read from the
        screen, because words from here could end up in a search."""
        out = []
        for t in self.recent(now, scope):
            if t is not self.open:
                reply = "(finished; what was on the screen is left out)" if t.private else t.reply[:300] or "done"
                out.append(f"{'User' if t.user else 'Another app'}: {t.said}\nBossmouse: {reply}")
        return "\n".join(out)

    def subject(self, now: float, scope: tuple) -> Turn | None:
        for t in reversed(self.recent(now, scope)):
            if t is self.open:
                continue
            if t.closed:
                return None  # what was open last is gone: do not guess
            if t.subject and t.user:
                return t
        return None

    def resolve(self, now: float, scope: tuple, text: str, front: str = "") -> str:
        """`text` with "in it" and "close it" naming the app or site they mean.
        Unchanged when that is not clear; the planner still sees everything."""
        turn = self.subject(now, scope)
        site = turn is not None and turn.site and turn.subject.lower() not in front.lower()  # else its app is in front
        line = _FILLER.sub("", clean(text)) if self.turns else text
        if not line:
            return text
        if turn is None:
            return text
        end = line.strip(" .!?")
        if m := _TO_IT.fullmatch(end):
            since = self.turns[self.turns.index(turn) + 1:]
            quiet = all(t is self.open or ((u := understand(t.said)) and u.control) for t in since)
            if quiet and (not site or m["verb"].lower() in ("switch to", "go to", "go back to", "open")):
                return f"{m['verb']} {turn.subject}"
            if quiet and site and m["verb"].lower() == "close":
                return f"close the {turn.subject} tab"
            return end
        if (m := _IN_IT.search(line)) and not _BEFORE_IT.search(line[:m.start()]) and not re.match(r"(?:what|who|why|how|is|are)\b", line, re.I):
            return line[:m.start()] + f"{'on' if site else 'in'} {turn.subject}" + line[m.end():]
        return text

    def follows(self, now: float, scope: tuple, text: str) -> bool:
        """Said within a running conversation and only clear from it: an
        answer to Bossmouse's question, or more work on the same thing."""
        turns = self.recent(now, scope)
        if not turns or now - turns[-1].at > ACTIVE_S:
            return False
        words = len(text.split())
        if turns[-1].reply.endswith("?") and words <= 15:
            return True
        line = _FILLER.sub("", clean(text))
        if not refers(line) or words > 25:
            return False
        return self.resolve(now, scope, text) != text or bool(_TO_IT.fullmatch(line.strip(" .!?"))) or acts_on_computer(line)
