"""What the brain has understood, what is left of it and what proves each part.

The model writes it in the same reply as its actions (`goal`, `plan`,
`proof`), so it costs no request. It is shown back every turn, and the code
holds the model to it: "done" needs proof for every part, and a correction by
the user needs a new goal first. Nothing here reads the user's words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

NAMES = ("goal", "plan", "proof")
MAX_PARTS, MAX_TEXT = 30, 240
_MARK = re.compile(r"\s*\[(?:proven\b.*|open)\]\s*$", re.I | re.S)  # the board's own marks, copied back with the plan


@dataclass
class Part:
    text: str
    proof: str = ""


@dataclass
class Board:
    goal: str = ""
    parts: list[Part] = field(default_factory=list)
    stale: bool = False  # the user said something new and no goal was written since
    sent_back: int = 0  # "done" refused since the last progress
    log: list[tuple[str, str]] = field(default_factory=list)  # (layer, what), for the person who reads along
    before: Board | None = None  # of an earlier request that was cut short; `asked` is that request
    asked: str = ""

    def take(self, name: str, text: str) -> str:
        """Take one line of the model's in. What is wrong with it, or ""."""
        text = " ".join(text.split())
        if not text:
            return f"{name} needs words"
        if name == "goal":
            self.goal, self.stale, self.sent_back = text[:600], False, 0
            self.log.append(("L3 understood", self.goal))
        elif name == "plan":
            done = {_key(p.text): f"before the break: {p.proof.removeprefix('before the break: ')}" for p in self.before.proven()} if self.before else {}
            done |= {_key(p.text): p.proof for p in self.parts}
            new = [re.sub(r"^\s*(?:\d+[.):]\s*|[-•]\s*)", "", _MARK.sub("", p)).strip()[:MAX_TEXT] for p in text.split("|")]
            self.parts = [Part(p, done.get(_key(p), "")) for p in new if p][:MAX_PARTS]
            self.stale, self.sent_back = False, 0
            self.log.append(("L4 plan", " | ".join(p.text for p in self.parts)))
        else:
            m = re.match(r"#?(\d+)\s*[:.)-]?\s*(.*)$", text, re.S)
            if not m or not 1 <= int(m[1]) <= len(self.parts):
                return f"proof needs the number of a part, 1 to {len(self.parts)}" if self.parts else "there is no plan to give proof for"
            if not m[2]:
                return "proof needs what on the screen shows it"
            part = self.parts[int(m[1]) - 1]
            if not part.proof:
                self.sent_back = 0
            part.proof = m[2][:MAX_TEXT]
            self.log.append(("L7 proof", f"{part.text}: {part.proof}"))
        return ""

    def left(self) -> list[str]:
        return [f"{i}. {p.text}" for i, p in enumerate(self.parts, 1) if not p.proof]

    def proven(self) -> list[Part]:
        return [p for p in self.parts if p.proof]

    def heard(self, said: str) -> None:
        self.stale = True
        self.log.append(("L1 input", f"said while working: {said}"))

    def all_seen(self) -> None:
        """A look at the finished screen confirmed the whole task."""
        for p in self.parts:
            p.proof = p.proof or "seen on the finished screen"

    def lines(self) -> str:
        """The board as the model reads it back."""
        out = []
        if self.goal:
            out.append(f"Your goal: {self.goal}")
        if self.parts:
            out.append("Your plan: " + " | ".join(f"{i}. {p.text} [{'proven: ' + p.proof if p.proof else 'OPEN'}]" for i, p in enumerate(self.parts, 1)))
        if self.stale:
            out.append("This goal is from BEFORE the user's last words. Write a new goal line now, and a new plan if it has several parts.")
        return "\n".join(out)

    def earlier(self) -> str:
        """The request that was cut short, as far as it got, or ""."""
        if self.before is None or not self.asked:
            return ""
        return f"{self.asked[:1200]!r}" + (f"\n{self.before.lines()}" if self.before.goal or self.before.parts else "")

    def report(self) -> str:
        """For the user when the task ends early: what is done and what not."""
        got, left = [p.text for p in self.proven()], [p.text for p in self.parts if not p.proof]
        if not left:
            return ""
        return (f"Done: {'; '.join(got)}. " if got else "") + f"Not done: {'; '.join(left)}."


def _key(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))
