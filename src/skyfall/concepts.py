"""Commands from the words in them, for wordings no pattern lists.

spoken.py knows exact wordings; people always find another. Here every word
stands for an idea ("ditch", "shut", "hatao" -> CLOSE; "tab" -> TAB) and the
*set* of ideas picks the command, whatever the order. Two things keep it from
acting on ordinary talk: one word that stands for nothing known ends it ("he",
"yesterday", "door"), and only the combinations below mean something.
"""

from __future__ import annotations

import re

# Longest first. "" is a word that adds nothing.
_PHRASES = {
    "": "would you mind|do you mind|for the kids|for a bit|for a sec|two times|three times|from the screen|my ears hurt|i was on|we were on|could we|can i|could i|may i|let me|let us|let's|real quick|on my screen|on screen|in the browser|in my browser|"
        "that is|which is|right now|once more please|one time|kar do|kar de|kar dena|kar dijiye|kar dijie|what is|what's|this one|that one|i am|i'm|you know|mute out",
    "CLOSE": "get rid of|off my screen|out of here|get me out of|no longer need|should be closed|needs to close|take down|is done|done with|finished with|do not need|don't need|do not want|don't want|can go|can be closed|can close|have had enough of|shut down|"
             "close out of|close out|close down|kill off|out of|band kar|khatam kar",
    "CLOSED": "just closed|i closed|closed just now|band kiya hua|band kiya tha|band kiya|band kar diya tha|band hua hai|band hua|band ho gaya|"
              "accidentally closed|closed by mistake|closed by accident",
    "RESTORE": "un close|un-close|open back up|galti se|by mistake|by accident|get back|put back|wapas la|wapas le aao|wapas lao|phir se khol|phir se kholo|open again|undo closing",
    "WANT": "feel like|in the mood for|want to|need to|would like to|would like|mann hai|dekhna hai|chahiye|time for",
    "NOTHEAR": "can barely hear|can hardly hear|barely hear|hardly hear|can not hear|cannot hear|can't hear|sunai nahi de raha|sunai nahi deta",
    "TOP": "very top|all the way to the top|all the way up to the top|all the way up|sabse upar|bilkul upar|shuru mein|shuru me|ke upar|ke top",
    "BOTTOM": "very bottom|all the way to the bottom|all the way down to the bottom|all the way down|sabse neeche|sabse niche|bilkul neeche|bilkul niche|ke end|ke neeche",
    "CUT": "less loud",
    "PREVPAGE": "where i was|where we were|page before",
    "BEFORE": "before this",
    "SHOT": "snapshot of screen|snapshot of the screen|picture of the screen|screen shot|screen grab|screen capture|screen cap",
    "FULL": "full screen|fullscreen|pura screen|puri screen|poora screen|poori screen|whole screen|entire screen",
    "UNPAUSE": "un pause|un-pause",
    "HIDE": "from view|make hide|make chhupa|make chupa|out of my face|out of my way|out of the way|out of sight|go away|make disappear",
    "SHRINK": "make small|make smaller|make chota|make chhota|make choti|make chhoti|chota kar|chhota kar|chhoti kar|tuck away|put away",
    "GROW": "make big|make bigger|make bada|bada kar",
    "SILENT": "shut up|chup kar",
    "MEDIA": "what is playing|what's playing|whatever is playing|whatever's playing",
    "TOOLOUD": "too loud|way too loud|so loud|bahut tez|bahut loud",
}
_WORDS = {
    "": "ek a an the this that these it my me us we you i for please to of at just one is are be so and then with by from as now here am will present mujhe mujhko hame whole would could can "
        "ok okay alright well oh oops hey uh um hmm maybe actually kindly quickly quick simply only there's have got has thing stuff whatever "
        "karo kar karna kardo karde kro do de dena dijiye dijie na yaar bhai zara jara ye yeh is isko iss ise wo woh vo us usko jo ko ka ki ke tha hai hua wala wale wali "
        "pe par per pr mein me abhi thanks thank maro maaro mar maar let somehow completely totally bilkul fully entirely instead time second moment whatever which ho jao ja gone running completely yo wait try would touch twice bas main raha rahe",
    "TAB": "tab tabs tap tub",
    "PAGE": "page pages webpage website site",
    "DOC": "document file",
    "APP": "app application program software",
    "WINDOW": "window",
    "SCREEN": "screen",
    "DOCK": "dock",
    "CLOSE": "close closing clothes cloze shut kill yeet scrap axe chuck nix finish lose toss ditch remove dismiss exit drop dump band bandh hatao hata hatana nikalo end terminate quit leave zap",
    "CLOSED": "closed",
    "RESTORE": "reopen re-open restore recover unclose",
    "UNDO": "undo",
    "OPEN": "open opening launch launching start fire boot run load kholo khol kholna kholiye chalu spin pop",
    "NEW": "new naya nya nya nayi fresh blank empty another extra additional",
    "MORE": "more aur zyada jyada some further",
    "GET": "get gimme getting give bring grab make create add put pull bana banao lao la le",
    "GO": "go going move swap cycle advance onto zoom jump hop flip switch skip head take step slide tab-over navigate chalo chal change return keep",
    "SHOW": "show see look dikhana dikhao dikha dekho view find where's select focus",
    "WANT": "want need needs watch watching use using dekhna",
    "NEXT": "next agla agle agli following after",
    "PREV": "previous prior pichla pichle pichli before last earlier",
    "RIGHT": "right",
    "LEFT": "left",
    "FORWARD": "forward aage",
    "BACK": "back backward backwards wapas vapas peeche piche pichhe backwards again phir fir dobara",
    "UP": "up upar uper higher upward upwards",
    "DOWN": "down neeche niche lower downward downwards",
    "BIT": "bit little tiny thoda thodi thode tad slightly notch",
    "OVER": "over",
    "SCROLL": "scroll scrolling",
    "TOP": "top beginning shuru shuruaat",
    "BOTTOM": "bottom",
    "REFRESH": "refresh reload refreshed reloading refreshing",
    "ONCE": "once twice baar",
    "SOUND": "volume sound audio speaker speakers awaaz awaz aawaz aavaz avaz noise",
    "LOUD": "louder loud tez",
    "RAISE": "increase raise boost crank pump bump badhao badha badhaiye badhana amplify",
    "CUT": "soften knock decrease reduce lower-it kam ghatao ghata dheere dheema dheemi tone quieter softer soft less",
    "TURN": "turn",
    "OFF": "off",
    "ON": "on",
    "IN": "in into",
    "MUTE": "mute",
    "SILENT": "silent silence quiet",
    "UNMUTE": "unmute",
    "ALL": "everything all",
    "SHOT": "ss snapshot screenshot screengrab screenshots",
    "TAKE": "snap shoot capture save lo lena kheencho khicho khincho",
    "PAUSE": "pause paused roko rok ruko",
    "STOP": "stop",
    "UNPAUSE": "unpause resume",
    "CONTINUE": "continue carry",
    "PLAY": "play playing chalao chala bajao baja",
    "MEDIA": "music video song movie film show gaana gana playback track clip",
    "BUTTON": "button hit press",
    "SHRINK": "minimize minimise shrink",
    "GROW": "maximize maximise enlarge expand",
    "HIDE": "hide chhupao chupao chhupa chupa",
    "FILL": "fill blow",
    "BIG": "big bigger large bada",
    "SMALL": "small smaller chota chhota chhoti",
}
_IDEA: dict[str, str] = {w: idea for idea, block in _WORDS.items() for w in block.split()}
_MULTI = sorted(((p, idea) for idea, block in _PHRASES.items() for p in block.split("|")), key=lambda x: -len(x[0]))
_MULTI_RX = re.compile(r"\b(?:" + "|".join(re.escape(p) for p, _ in _MULTI) + r")\b")
_MULTI_IDEA = dict(_MULTI)


def known(word: str) -> str | None:
    """The idea of one word, "" for a filler, None for a word not known here."""
    return _IDEA.get(word)


# (needed, one of these too, may also be there) -> command. First match wins.
_T = {"TAB"}
_ANY: set[str] = set()
_MOVE = {"GO", "OPEN", "SHOW", "OVER", "GET", "WANT", "TURN", "ON", "SCROLL"}
_WAYS = {"ON", "GO", "SCROLL", "BIT", "MORE", "PAGE", "SHOW", "BACK", "ONCE", "RIGHT", "OVER"}
_VOL = {"WANT", "BIT", "MORE", "TURN", "GET", "SOUND", "ONCE", "GO", "PLAY", "MEDIA"}
_RULES = (
    ({"TAB", "CLOSED"}, {"OPEN", "RESTORE", "BACK", "GET", "WANT", "SHOW", "UNDO"}, {"PREV", "GO"}, "reopen the closed tab"),
    ({"TAB", "CLOSED", "PREV"}, _ANY, {"UP"}, "reopen the closed tab"),
    ({"CLOSED"}, {"RESTORE"}, {"PREV", "BACK", "OPEN"}, "reopen the closed tab"),
    ({"TAB", "RESTORE"}, _ANY, {"PREV", "BACK", "OPEN", "WANT", "GO", "PAGE"}, "reopen the closed tab"),
    ({"TAB", "UNDO", "CLOSE"}, _ANY, _ANY, "reopen the closed tab"),
    ({"TAB", "BACK", "GET"}, _ANY, {"PREV", "WANT", "OPEN"}, "reopen the closed tab"),
    ({"TAB", "BACK", "WANT"}, _ANY, {"PREV"}, "reopen the closed tab"),
    ({"TAB", "BACK", "OPEN"}, _ANY, {"PREV"}, "reopen the closed tab"),
    ({"TAB", "NEW"}, _ANY, {"OPEN", "GET", "WANT", "UP", "ON", "MORE", "SHOW", "GO"}, "new tab"),
    ({"TAB", "MORE"}, {"OPEN", "GET", "WANT"}, _ANY, "new tab"),
    ({"TAB", "NEXT"}, _ANY, _MOVE, "next tab"),
    ({"TAB", "RIGHT"}, _ANY, _MOVE, "next tab"),
    ({"TAB", "FORWARD"}, _ANY, _MOVE, "next tab"),
    ({"TAB", "PREV"}, _ANY, _MOVE | {"BACK"}, "previous tab"),
    ({"TAB", "LEFT"}, _ANY, _MOVE, "previous tab"),
    ({"TAB", "BACK"}, _ANY, {"OVER", "GO", "ONCE"}, "previous tab"),
    ({"TAB", "CLOSE"}, _ANY, {"WINDOW", "OPEN", "SHOW", "WANT", "PAGE", "ON"}, "close this tab"),
    ({"TAB", "CLOSED", "OPEN"}, _ANY, {"UP", "BACK"}, "reopen the closed tab"),
    ({"PAGE", "CLOSE"}, _ANY, {"OPEN"}, "close this tab"),
    ({"DOC", "CLOSE"}, _ANY, _ANY, "close this tab"),
    ({"APP", "CLOSE"}, _ANY, {"OPEN", "OFF", "WANT"}, "quit this app"),
    ({"WINDOW", "CLOSE"}, _ANY, _ANY, "close this window"),
    # the page
    ({"TOP"}, {"GO", "SCROLL", "PAGE", "BACK", "GET", "UP"}, {"UP", "RIGHT", "ALL", "OVER"}, "scroll to the top"),
    ({"BOTTOM"}, {"GO", "SCROLL", "PAGE", "GET"}, {"DOWN", "RIGHT", "ALL"}, "scroll to the bottom"),
    ({"PREVPAGE"}, {"GO", "BACK", "GET"}, _ANY, "go back"),
    ({"PAGE", "PREV"}, _ANY, {"GO", "SHOW", "BACK", "OPEN", "GET"}, "go back"),
    ({"PAGE", "BACK"}, _ANY, {"GO", "UP", "GET", "ONCE"}, "go back"),
    ({"BACK", "ONCE"}, _ANY, {"GO"}, "go back"),
    ({"PAGE", "FORWARD"}, _ANY, {"GO"}, "go forward"),
    ({"BACK", "GO"}, _ANY, {"BUTTON", "ONCE", "BIT"}, "go back"),
    ({"BACK", "BUTTON"}, _ANY, {"GO"}, "go back"),
    ({"REFRESH"}, _ANY, {"PAGE", "TAB", "ONCE", "GET", "BUTTON", "BACK", "SHOW", "WANT"}, "reload"),
    # sound, before scrolling: "turn it up"
    ({"TOOLOUD"}, _ANY, {"SOUND", "MEDIA"}, "volume down"),
    ({"NOTHEAR"}, _ANY, {"SOUND", "MEDIA"}, "volume up"),
    ({"SOUND", "UP"}, _ANY, _VOL | {"RAISE", "LOUD"}, "volume up"),
    ({"SOUND", "DOWN"}, _ANY, _VOL | {"CUT"}, "volume down"),
    ({"TURN", "UP"}, _ANY, {"BIT", "MORE", "SOUND", "MEDIA"}, "volume up"),
    ({"TURN", "DOWN"}, _ANY, {"BIT", "MORE", "SOUND", "MEDIA"}, "volume down"),
    ({"SOUND", "RAISE"}, _ANY, _VOL | {"UP", "LOUD"}, "volume up"),
    ({"SOUND", "CUT"}, _ANY, _VOL | {"DOWN"}, "volume down"),
    ({"LOUD"}, _ANY, _VOL | {"UP", "RAISE"}, "volume up"),
    ({"CUT"}, _ANY, _VOL | {"DOWN"}, "volume down"),
    ({"DOWN", "GET"}, _ANY, {"BIT", "MORE"}, "volume down"),
    ({"UP", "GET"}, _ANY, {"BIT", "MORE"}, "volume up"),
    ({"MUTE"}, _ANY, {"SOUND", "ALL", "ON", "GET", "TURN", "APP", "MEDIA"}, "mute"),
    ({"SILENT"}, {"GET", "GO", "SOUND", "TURN"}, {"ALL"}, "mute"),
    ({"SOUND", "OFF"}, _ANY, {"TURN", "CLOSE", "GET", "ALL"}, "mute"),
    ({"SOUND", "CLOSE"}, _ANY, {"ALL", "OFF"}, "mute"),
    ({"UNMUTE"}, _ANY, {"SOUND", "ALL", "MEDIA"}, "unmute"),
    ({"SOUND", "ON"}, {"TURN", "BACK"}, {"TURN", "BACK"}, "unmute"),
    # windows, before scrolling: "put it down in the dock"
    ({"DOCK"}, {"GET", "GO", "HIDE", "SHRINK", "CLOSE"}, {"DOWN", "IN", "WINDOW", "APP"}, "minimize this window"),
    ({"SHRINK"}, _ANY, {"WINDOW", "APP", "GET", "DOWN", "SCREEN"}, "minimize this window"),
    ({"SOUND", "MORE", "OFF"}, _ANY, _ANY, "mute"),
    ({"SMALL"}, {"GET", "WINDOW"}, {"WINDOW", "SCREEN"}, "minimize this window"),
    ({"HIDE"}, _ANY, {"WINDOW", "APP", "GET", "SCREEN"}, "hide this app"),
    ({"CLOSE", "FULL"}, _ANY, {"OFF"}, "exit full screen"),
    ({"FULL"}, _ANY, {"GO", "GET", "IN", "ON", "TURN", "WINDOW", "APP", "MEDIA", "UP", "FILL", "GROW", "WANT", "OPEN", "SHOW"}, "full screen"),
    ({"GROW"}, _ANY, {"WINDOW", "APP", "SCREEN", "MEDIA"}, "full screen"),
    ({"FILL", "SCREEN"}, _ANY, {"UP"}, "full screen"),
    ({"BIG", "GET"}, _ANY, {"WINDOW", "SCREEN", "MEDIA"}, "full screen"),
    ({"SHOT"}, _ANY, {"TAKE", "GET", "GO", "WANT", "PAGE", "SCREEN", "WINDOW", "NEW", "BIT", "SHOW"}, "take a screenshot"),
    ({"TAKE", "SCREEN"}, _ANY, {"ON", "PAGE"}, "take a screenshot"),
    # media
    ({"PAUSE"}, _ANY, {"MEDIA", "BUTTON", "SOUND", "BIT", "PLAY"}, "pause"),
    ({"STOP", "MEDIA"}, _ANY, {"PLAY", "SOUND"}, "pause"),
    ({"MEDIA", "CLOSE"}, _ANY, {"PLAY", "OFF"}, "pause"),
    ({"MEDIA", "LOUD"}, _ANY, {"GET", "PLAY", "BIT"}, "volume up"),
    ({"UNPAUSE"}, _ANY, {"MEDIA", "PLAY", "SOUND", "BACK", "BUTTON"}, "resume"),
    ({"CONTINUE", "MEDIA"}, _ANY, {"ON", "PLAY"}, "resume"),
    ({"CONTINUE", "PLAY"}, _ANY, {"ON", "SOUND"}, "resume"),
    ({"PLAY"}, _ANY, {"MEDIA", "BACK", "BUTTON"}, "resume"),
    ({"GO", "PLAY"}, _ANY, {"ON"}, "resume"),
    ({"MEDIA", "OPEN"}, _ANY, {"BACK"}, "resume"),
    ({"PLAY", "BUTTON"}, _ANY, {"MEDIA"}, "resume"),
    ({"MEDIA", "NEXT"}, _ANY, {"PLAY", "GO", "SHOW"}, "next song"),
    ({"SOUND", "NEXT"}, _ANY, {"PLAY", "GO"}, "next song"),
    ({"MEDIA", "PREV"}, _ANY, {"PLAY", "GO", "BACK"}, "previous song"),
    # scrolling
    ({"DOWN"}, {"GO", "SCROLL", "MORE", "PAGE", "BIT"}, _WAYS, "scroll down"),
    ({"CONTINUE", "SCROLL"}, _ANY, {"DOWN", "ON"}, "scroll down"),
    ({"UP"}, {"GO", "SCROLL", "MORE", "PAGE", "BIT"}, _WAYS, "scroll up"),
    ({"SCROLL"}, _ANY, {"MORE", "GO", "BIT", "PAGE"}, "scroll down"),
)


# "make this smaller", "isko chota karo": the thing may stand in between.
_SHAPES = re.compile(r"\bmake (?:this|that|it|the window|this window) (?P<a>small|smaller|big|bigger|disappear|silent)\b|\b(?P<b>(?:chh?ot[ai]|bada|chh?up[ao]|hide)) kar\b")


def ideas(s: str) -> tuple[list[str], str] | None:
    """The ideas in `s`, in order, and the name of an app or tab when "{}"
    stands for one. None when a word stands for nothing known."""
    out: list[str] = []
    s = _SHAPES.sub(lambda m: f"make {m['a'] or m['b']}", re.sub(r"[,;:]", " ", s))

    def multi(m):
        out_idea = _MULTI_IDEA[m[0]]
        return f" \x00{out_idea} " if out_idea else " "

    for word in _MULTI_RX.sub(multi, s).split():
        if word.startswith("\x00"):
            out.append(word[1:])
        elif word == "{}":
            out.append("NAME")
        elif (idea := _IDEA.get(word.strip(",.!?;"))) is None:
            return None
        elif idea:
            out.append(idea)
    return out, s


def command(s: str) -> str | None:
    """The command `s` means, in its plain wording, or None. `s` is lower case;
    an app name in it was replaced by "{}", which the answer then holds."""
    if (found := ideas(s)) is None or not found[0] or len(found[0]) > 7:
        return None
    have = set(found[0])
    if "NAME" in have:
        return _named(have - {"NAME"}, found[0])
    for need, one, may, wording in _RULES:
        if need <= have and (not one or have & one) and have - need <= one | may:
            return wording
    return None


_OPENERS = {"OPEN", "GET", "GO", "SHOW", "WANT", "ON", "PLAY", "PAGE", "APP", "UP", "IN", "BACK", "TURN"}
_CLOSERS = {"CLOSE", "OFF", "APP", "WINDOW", "GET", "TURN", "STOP", "DOWN", "ALL", "PLAY"}


def _named(rest: set[str], order: list[str]) -> str | None:
    if order.count("NAME") != 1:
        return None
    if "TAB" in rest:
        rest = rest - {"TAB"}
        if "CLOSE" in rest and rest <= {"CLOSE", "OFF", "DOWN", "WANT"}:
            return "close the {} tab"
        return "switch to the {} tab" if rest <= {"GO", "SHOW", "OPEN", "GET", "WANT", "OVER", "BACK", "ON", "UP"} else None
    if rest & {"CLOSE", "OFF"} and rest <= _CLOSERS:
        return "close {}" if "CLOSE" in rest and "APP" not in rest else "quit {}"
    if "HIDE" in rest and rest <= {"HIDE", "APP", "WINDOW"}:
        return "hide {}"
    if "SHRINK" in rest and rest <= {"SHRINK", "APP", "WINDOW"}:
        return "minimize {}"
    return "open {}" if rest <= _OPENERS else None
