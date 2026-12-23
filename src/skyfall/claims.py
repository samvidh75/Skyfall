"""What Bossmouse may say about its own work.

A model says "I uploaded the video" as easily as it says anything else. So
words like these are held back until something other than the model's own word
shows them, and "I can't" is held back until other routes were tried.
"""

from __future__ import annotations

import re

_LEAD = (
    r"^(?:\W*(?:ok(?:ay)?|alright|all right|great|perfect|sure|yes|and|now|then|finally|also|please|can you|could you|"
    r"just|skyfall|boss ?mouse|i want you to|i need you to|go ahead and)\b[\s,.!]*)*"
)
_LASTING = (
    r"upload|attach|post|share|send|publish|submit|download|export|save|delete|remove|erase|create|make|build|add|insert|"
    r"edit|crop|resize|rotate|blur|replace|rename|move|copy|install|book|order|buy|pay|reply|forward|schedule|fill|apply|"
    r"change|set up|sign up|register|convert|merge|compress|design|draw|write|compose|draft|update|unsubscribe|archive|import|print"
)
# "upload it", "open Photoshop and remove the background": the user expects something to be there afterwards.
_WANTS = re.compile(_LEAD + rf"(?:{_LASTING})\b|\b(?:and|then|to|,)\s+(?:then |also |please )?(?:{_LASTING})\b", re.I)
_QUESTION = re.compile(r"^\W*(?:what|who|whom|whose|when|where|why|how|which|is|are|was|were|did|does|do you|has|have you|should|would)\b", re.I)

_DID = (
    r"uploaded|attached|posted|shared|sent|published|submitted|downloaded|exported|saved|deleted|removed|erased|created|made|"
    r"built|added|inserted|edited|cropped|resized|rotated|blurred|replaced|renamed|moved|copied|installed|booked|ordered|"
    r"bought|paid|replied|forwarded|scheduled|filled|applied|changed|updated|converted|merged|compressed|designed|drawn|"
    r"written|finished|completed|done|clicked|pressed|tapped|selected|opened|started|played|typed|switched|archived|imported|printed|set up|signed up|unsubscribed"
)
_CLAIM = re.compile(
    rf"\b(?:i|we)(?:['’]ve| have)?(?: (?:now|just|already|successfully|also))* (?:{_DID})\b|"
    rf"\b(?:is|are|was|were|has been|have been|it['’]s)(?: (?:now|just|already|successfully|all))* (?:{_DID}|live|gone|online)\b|"
    rf"^\W*(?:all )?(?:done|finished|completed?|clicked|pressed|tapped|selected|opened|started|uploaded|posted|sent|saved|removed|deleted|shared|published|created|exported|downloaded)\b"
    rf"(?!\s+(?:by|when|if)\b)",
    re.I,
)
_NOT_YET = re.compile(r"\?|n['’]t\b|\b(?:not|cannot|never|no longer|once|when|if|before|after|until|unable|failed|will|going to|about to)\b", re.I)

_CANNOT = re.compile(
    r"\b(?:i|we|skyfall|boss ?mouse)(?:['’]m| am| was)? ?(?:can['’]?t|cannot|can not|could ?n['’]?t|could not|not able to|unable to|was ?n['’]t able to|"
    r"do ?n['’]t know how|do not know how|failed to|did ?n['’]t manage)\b|"
    r"\b(?:is|was)(?: ?n['’]t| not) (?:possible|supported|available|working)\b|\bimpossible\b|"
    r"\b(?:no|not a) way to\b|\bgiv(?:e|ing) up\b|\bcould not be (?:completed|done|found)\b",
    re.I,
)
# Only the person can get past these: another route would be a way around them.
_PERSON = re.compile(
    r"\b(?:pass(?:word|code|key)|sign(?:ed)?[ -]?in|log(?:ged)?[ -]?in|account|captcha|robot|verif(?:y|ication) (?:code|your|it|that you)|"
    r"one.time code|two.factor|2fa|touch id|face id|card (?:number|details)|payment|subscri(?:be|ption)|paid plan|permission|"
    r"access(?:ibility)?|admin(?:istrator)?|allow|approve|not allowed|blocked by|offline|internet|connection|unsafe|illegal|private)\b",
    re.I,
)

ROUTES = (
    "the app's menu bar and its Help search",
    "a keyboard shortcut",
    "the right-click menu, the toolbar or a panel that is closed now",
    "what the app's own help says about it",
    "the same service in the browser, or its app instead of its website",
    "another app or website that gives the same result",
)


def lasting(task: str) -> bool:
    """The task leaves something behind that can be looked at: a post, a file, an edit."""
    return bool(_WANTS.search(task)) and not _QUESTION.match(task)


def claims(text: str) -> bool:
    """The words say that something was done."""
    return any(_CLAIM.search(part) and not _NOT_YET.search(part) for part in re.split(r"(?<=[.!;])\s+", text))


def gives_up(text: str) -> bool:
    """The words say it cannot be done, for a reason another route could get past."""
    return bool(_CANNOT.search(text)) and not _PERSON.search(text) and not text.rstrip().endswith("?")


def another_route(why: str, tried: int, help_text: str = "") -> str:
    """What the planner is told when a route is blocked."""
    first = ROUTES[(tried * 2) % len(ROUTES):] + ROUTES[: (tried * 2) % len(ROUTES)]
    return (
        f"That route is blocked: {' '.join(why.split())[:300]!r}. This is not the end of the task. Do not write the same actions again and "
        "do not tell the user it cannot be done yet. Look at the newest screenshot, work out why it did not work, then take a different "
        "route. In this order: " + "; ".join(first) + ". Never repeat a send, post, upload, payment or deletion that may already "
        "have happened: check first. Never work around a password, a sign-in, a CAPTCHA, a paywall, a permission or a safety refusal: "
        "for those, use say to tell the user exactly what you need." + (f"\n{help_text}" if help_text else "")
    )


SHOW_IT = (
    "You wrote done, but the result cannot be seen on the screen, so nobody knows whether it is true. Do not do the task again. Bring the "
    "result into view: the finished document, the sent or posted item, the file in its folder, the page after a reload. If it is there, "
    "write done and name what shows it. If it is not there, do only the missing part, but never send, post, upload, pay or "
    "delete a second time: say what you found instead."
)
