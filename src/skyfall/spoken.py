"""How people really ask for the everyday commands, turned into one wording.

    understand("ye tab band karo")          -> Said("close this tab")
    understand("could you kill spotify")    -> Said("quit spotify")
    understand("awaaz badhao")              -> Said("volume up", control="volume_up")

The rest of Bossmouse knows one plain wording for each command ("close this tab",
"open netflix", "next tab"). This module maps the many ways to say it, in
English, Hinglish and as recognizers mishear it, to that wording. It runs
before any model call and never guesses: the *whole* request has to match, a
loose verb ("start", "kill", "get me") counts only with an app or website
Bossmouse knows, and "don't", quoted text and anything longer return None and go
where they went before.

`control` names an action of the app itself (event `system.control`): volume,
media keys, the front window, a screenshot.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import concepts
from .audio.refine import LITERAL, NEGATIVE
from .instant import _MAC_APPS
from .reason import SITES, named_site


@dataclass(frozen=True)
class Said:
    text: str
    control: str = ""  # an action for `system.control`
    value: str = ""  # its app name or number


# ---------------------------------------------------------------- the words
_LEAD = re.compile(
    r"^(?:(?:(?:hey|hi|ok|okay) (?:sky ?fall|boss ?mouse)|sky ?fall|boss ?mouse|hey|ok|okay|alright|so|um+|uh+|erm+|hmm+|now|just|please|kindly|quickly|"
    r"(?:can|could|would|will) you|i(?:['’]d| would) like (?:you )?to|i (?:want|need) (?:you )?to|go ahead and|if you can|if possible|let['’]?s|let us|"
    r"zara|jara|bhai|yaar|arre|are bhai|abhi|jaldi|jaldi se)[, .!]+)+", re.I)
_TRAIL = re.compile(
    r"(?:[, ]+(?:please|now|right now|right away|immediately|for me|thanks|thank you|thank you very much|ok|okay|quickly|real quick|"
    r"if you can|will you|would you|buddy|yaar|bhai|na|jaldi|jaldi se|abhi|sky ?fall))+$", re.I)

# "karo", "kar do", "kar dijiye": do it. Never "kar diya" or "karta" (telling).
_DO = r"(?:karo|kro|kar ?do|krdo|kar ?de|kar ?dena|kar ?dijiye|kar ?dijie|kijiye|karna|kar)"
_ON = r"(?:pe|par|per|mein|me|pr)"
_THIS = r"(?:ye|yeh|is|iss|isko|ise|current)"
_THAT = r"(?:wo|woh|vo|us|usko)"
_SOUND = r"(?:awaa?z|aawaa?z|avaa?z|sound|volume|audio)"

# App and website names as people and recognizers write them.
_HEARD = {
    "net flix": "netflix", "netflicks": "netflix", "net flicks": "netflix", "you tube": "youtube", "u tube": "youtube", "yt": "youtube",
    "g mail": "gmail", "git hub": "github", "can va": "canva", "gama": "gamma", "gamma app": "gamma", "photo shop": "photoshop", "adobe photoshop": "photoshop",
    "calculater": "calculator", "calculate her": "calculator", "calculator app": "calculator", "calc": "calculator",
    "crome": "chrome", "chrom": "chrome", "google crome": "google chrome", "spotty fy": "spotify", "spot ify": "spotify",
    "spotifi": "spotify", "what's app": "whatsapp", "whats app": "whatsapp", "what sapp": "whatsapp", "insta": "instagram",
    "vs code": "visual studio code", "vscode": "visual studio code", "power point": "powerpoint", "face time": "facetime",
}
_APPS = frozenset(_MAC_APPS) | {
    "finder", "terminal", "mail", "messages", "facetime", "system settings", "settings", "app store", "xcode", "photoshop", "illustrator",
    "word", "excel", "powerpoint", "microsoft word", "microsoft excel", "microsoft powerpoint", "outlook", "teams", "microsoft teams",
    "slack", "zoom", "discord", "whatsapp", "telegram", "notion", "figma", "visual studio code", "firefox", "brave", "arc", "vlc",
    "obs", "steam", "keynote", "pages", "numbers", "imovie", "garageband", "final cut pro", "logic pro", "blender", "premiere pro",
    "after effects", "lightroom", "voice memos", "activity monitor", "contacts", "home", "podcasts", "tv", "shortcuts", "cursor",
}
# Real words that are also app names: only with "app" or a plain open/close.
_WORDS = frozenset({"home", "pages", "numbers", "word", "teams", "settings", "clock", "tv", "arc", "notes", "mail", "messages", "contacts",
                    "weather", "maps", "photos", "books", "music", "preview", "chess", "dictionary", "cursor", "steam"})


def name(raw: str, *, loose: bool = False) -> str | None:
    """The app or website `raw` names, or None. `loose`: the verb was one that
    people also use for other things, so a plain word is not enough."""
    s = re.sub(r"\s+", " ", raw.strip(" .,'\"").casefold())
    s = re.sub(r"^(?:the|my|a) ", "", s)
    app = re.search(r" (?:app|application|program|website|site)$", s)
    s = s[: app.start()] if app else s
    s = _HEARD.get(s, s)
    if s in _APPS:
        return None if loose and s in _WORDS and not app else s
    return s if 3 <= len(s) <= 30 and named_site(s) else None


# ----------------------------------------------------- Hinglish, verb last
def _object(s: str) -> str:
    """"is tab ko" -> "this tab", "youtube wala tab" -> "youtube tab"."""
    s = re.sub(rf"^{_THIS}\b", "this", s.strip())
    s = re.sub(rf"^{_THAT}\b", "that", s)
    s = re.sub(r"\b(?:ko|ka|ki|ke|wala|wale|wali)\b", " ", s)
    s = re.sub(r"^(?:ek )?(?:naya|nayi|naye|aur ek|aur)\b|^ek (?:new|aur)\b", "new", s)
    s = re.sub(r"^(?:agla|agle|agli)\b", "next", s)
    s = re.sub(r"^(?:pichla|pichle|pichli)\b", "previous", s)
    s = re.sub(r"^(?:last |abhi )?band (?:kiya|ki|kiye)(?: hua| hui| hue)?\b", "closed", s)
    return " ".join(s.split())


_HINGLISH = [(re.compile("^(?:" + rx + ")$"), out) for rx, out in (
    (rf"(?:thod[ai] )?{_SOUND} (?:ko )?(?:thod[ai] )?(?:badha ?o|badha ?do|badhaiye|tez {_DO}|jyada {_DO}|zyada {_DO}|up {_DO}|increase {_DO})", "volume up"),
    (rf"(?:thod[ai] )?{_SOUND} (?:ko )?(?:thod[ai] )?(?:kam|dheer[ei]|dheema|down|decrease|low) {_DO}", "volume down"),
    (rf"{_SOUND} (?:ko )?(?:band|bandh|mute|off) {_DO}|mute {_DO}|chup {_DO}", "mute"),
    (rf"(?:music|gaan[ae]|gan[ae]|song|video) (?:ko )?(?:band|bandh|stop) {_DO}", "pause"),
    (rf"{_SOUND} (?:ko )?(?:chalu|wapas|on|unmute) {_DO}|unmute {_DO}", "unmute"),
    (r"(?:sabse|bilkul|ekdam) (?:upar|uper) (?:jao|chalo|karo|le chalo)|page (?:ke|k) (?:top|upar|shuru) (?:pe|par|mein|me) (?:jao|chalo)", "scroll to the top"),
    (r"(?:sabse|bilkul|ekdam) (?:neeche|niche) (?:jao|chalo|karo|le chalo)|page (?:ke|k) (?:end|bottom|neeche|aakhir) (?:pe|par|mein|me) (?:jao|chalo)", "scroll to the bottom"),
    (rf"(?:page (?:ko )?)?(?:thoda |aur |thoda aur )?(?:neeche|niche)(?: (?:scroll )?{_DO}| jao| chalo)?|scroll (?:down |neeche |niche )?{_DO}", "scroll down"),
    (rf"(?:page (?:ko )?)?(?:thoda |aur |thoda aur )?(?:upar|uper)(?: (?:scroll )?{_DO}| jao| chalo)?|scroll (?:up|upar) {_DO}", "scroll up"),
    (rf"(?:peeche|piche|pichhe|wapas|back) (?:jao|chalo|{_DO})|(?:pichla|pichle) page(?: {_ON} (?:jao|chalo)| dikhao| kholo)?", "go back"),
    (rf"(?:aage|forward) (?:jao|chalo|{_DO})", "go forward"),
    (rf"(?:(?:page|{_THIS}|{_THIS} page|{_THIS} tab)(?: ko)? )?(?:refresh|reload) {_DO}", "reload"),
    (r"(?:ek )?(?:(?:screen|page) (?:ka|ki) )?screen ?shot (?:lo|le lo|lena|le|lijiye|le lijiye|nikalo|khicho|kheecho)", "take a screenshot"),
    (rf"(?:(?:ye |is )?(?:video|gaana|gana|song|music|movie) (?:ko )?)?(?:pause {_DO}|roko|rok do)", "pause"),
    (rf"(?:(?:ye |is )?(?:video|gaana|gana|song|music|movie) (?:ko )?)?(?:(?:resume|play|chalu|start) {_DO}|(?:phir|fir) se chalao|wapas chalao)", "resume"),
    (rf"(?:agla|agle|next) (?:gaana|gana|song|video) (?:chalao|lagao|bajao|{_DO}|play {_DO})", "next song"),
    (rf"(?P<o>.+?) (?:ko )?minimi[sz]e {_DO}", "minimize {o}"),
    (rf"minimi[sz]e {_DO}", "minimize this"),
    (rf"(?P<o>.+?) (?:ko )?(?:hide {_DO}|chhupao|chupao|chhupa do|chupa do)", "hide {o}"),
    (rf"(?:(?:{_THIS}|window|app)(?: ko)? )?full ?screen (?:{_DO}|mein {_DO})", "full screen"),
    (rf"(?P<o>.+?) (?:ko )?(?:phir|fir|dobara|wapas|vapas) (?:se )?(?:kholo|khol do|lao|le aao|open {_DO})", "reopen {o}"),
    (rf"(?P<o>.+?) (?:ko )?(?:force quit|zabardasti band) {_DO}", "force quit {o}"),
    (rf"(?P<o>.+?) (?:ko )?(?:(?:band|bandh|close|shut|kill|exit) {_DO}|hata ?o|hata do|nikalo)", "close {o}"),
    (rf"(?P<o>.+?) (?:ko )?quit {_DO}", "quit {o}"),
    (rf"(?P<o>.+?) (?:kholo|khol do|khol de|kholna|kholiye|khol dijiye|(?:open|chalu|start|launch|on) {_DO}|chalao|chala do|lagao|laga do)", "open {o}"),
    (r"(?:mujhe|mujhko|hame|humein) (?P<o>.+?) (?:dekhna|dekhni|kholna|chalana|use karna|chahiye)(?: hai)?", "watch {o}"),
    (rf"(?P<o>.+?) {_ON} (?:jao|chalo|le chalo|switch {_DO})", "go to {o}"),
    (r"(?P<o>.+?) (?:dikhao|dikha do|dikhaiye)", "show {o}"),
    (r"(?P<o>(?:agla|agle|agli|pichla|pichle|pichli) (?:tab|tap))", "{o}"),
)]


def _from_hinglish(s: str) -> str:
    for rx, out in _HINGLISH:
        if m := rx.match(s):
            return out.format(o=_object(m["o"])) if "{o}" in out else out
    return s


# ---------------------------------------------------------------- English
_T = r"(?:tab|tap|tub)"
_CLOSE = r"(?:close out of|close out|closed|clothes|clothe|close|shut|kill|get rid of|remove|dismiss|exit|quit|delete)"
_QUIT = r"(?:quit out of|exit out of|close out of|close down|shut down|get out of|get rid of|turn off|quit|exit|kill|end|terminate|shut|stop|remove)"
_HERE = r"(?:this|that|the|my|this one|the current|the active|my current|current|active|the open|the selected)"
_PAGE = r"(?:page|web ?page|website|web ?site|site|document|file)"
_SHOW = r"(?:switch(?: back| over)? to|switch tab to|go(?: back| over)? to|open|show(?: me)?|bring up|take me(?: back)? to|jump to|find|move to|change to|focus(?: on)?|select|i want|let me see|pull up|return to|(?:hop|flip|skip|head|slide|get me|put me)(?: back)?(?: over)? (?:to|on)|where['’]?s|where is|get)"
_BIT = r"(?: (?:a (?:little|bit|little bit)|more|further|some more|again))?"
_WIN = r"(?:this|that|it|the window|this window|the current window|current window|window|my window|this app|the app|the current app|this application|this program)"
_MEDIA = r"(?:it|this|that|the (?:video|music|song|movie|film|playback|audio|track)|video|music|song|playback)"
_SND = r"(?:the |my )?(?:volume|sound|audio)"

_OPEN_AGAIN = r"(?:open(?: up)?|make|create|give me|get me|i (?:want|need)|start)"
_EXACT = [(re.compile("^(?:" + rx + ")$"), out) for rx, out in (
    # Tabs
    (rf"{_CLOSE} (?:{_HERE} )?(?:one )?(?:browser |chrome )?{_T}(?: in front| at the front| out)?", "close this tab"),
    (rf"{_CLOSE} (?:the |this |that )?{_T} (?:that['’]?s|that is|which is) (?:open|in front|active|showing)", "close this tab"),
    (rf"{_CLOSE} (?:the |this |my )?{_T} (?:that )?i(?:'m| am) (?:on|in|using|looking at|viewing)", "close this tab"),
    (rf"{_CLOSE} (?:{_HERE} )?{_PAGE}", "close this tab"),
    (rf"(?:i do(?:n['’]?t| not) (?:need|want)|i(?:['’]m| am) (?:done|finished) with) (?:this|that|the) (?:{_T}|{_PAGE})(?: anymore| any more)?", "close this tab"),
    (rf"{_T} (?:close|band)", "close this tab"),
    (rf"(?:i (?:need|want) |give me |get me |make |create |start |launch |add |open(?: up)? )?(?:me )?(?:(?:a |an |one |ek )?(?:new|fresh|blank|empty|another|extra|more)|another|one more) (?:browser |chrome )?{_T}(?: in (?:google )?chrome)?", "new tab"),
    (rf"add (?:a )?{_T}", "new tab"),
    (rf"(?:re-?open|restore|recover|bring back|undo closing|open|put back|get back) (?:the |my |that |this )?(?:last |recently |most recently |just |previously |most recent )*closed {_T}", "reopen the closed tab"),
    (rf"(?:re-?open|restore|recover|bring back|put back|get back) (?:the |my |that |this )?(?:last |previous )?{_T}", "reopen the closed tab"),
    (rf"(?:get|put|bring|open) that {_T} (?:back|again)", "reopen the closed tab"),
    (rf"(?:open|bring back|restore|re-?open) (?:the |that )?{_T} (?:that )?i (?:just |accidentally |last )?closed", "reopen the closed tab"),
    (rf"(?:undo (?:the )?(?:close|closed|closing)(?: (?:the |that )?{_T})?)", "reopen the closed tab"),
    (rf"i (?:closed (?:that|the|this|my) {_T} by (?:mistake|accident)|accidentally closed (?:that|the|this|my) {_T}|did(?:n['’]?t| not) mean to close (?:that|the|this|my) {_T})", "reopen the closed tab"),
    (rf"(?:(?:go|move|jump|switch|tab|skip)(?: over)? to |show(?: me)? |open )?(?:the )?next {_T}(?: over)?|switch {_T}s?|change (?:the )?{_T}s?", "next tab"),
    (rf"(?:go )?(?:one |right one )?{_T} (?:to the right|right|over)|go (?:right one|one) {_T}(?: over| right| to the right)?|(?:the )?{_T} after(?: this(?: one)?)?", "next tab"),
    (rf"(?:(?:go(?: back)?|move|jump|switch|tab|skip)(?: back)? to |show(?: me)? |open )?(?:the )?(?:previous|prior|preceding) {_T}", "previous tab"),
    (rf"(?:go )?(?:back )?(?:one |left one )?{_T} (?:to the left|left|back)|go (?:left|back) one {_T}|(?:the )?{_T} before(?: this(?: one)?)?", "previous tab"),
    # The page
    (r"(?:scroll|go|move)(?: the page)?(?: back)? down(?: (?:the|this) page)?|scroll down (?:the|this) page|scroll|scroll (?:lower|further|further down|more|on)|(?:go|move) (?:lower|further down)|keep scrolling|(?:go|move) down (?:the|this) page", "scroll down"),
    (r"(?:scroll|go|move)(?: the page)? down a (?:little|bit|little bit)", "scroll down a bit"),
    (r"scroll down (?:some )?more", "scroll down more"),
    (r"(?:scroll|go|move)(?: the page)?(?: back)? up(?: (?:the|this) page)?|scroll (?:higher|further up)|(?:go|move) (?:higher|further up)", "scroll up"),
    (r"page down", "scroll down"),
    (r"page up", "scroll up"),
    (r"(?:scroll|go|move)(?: the page)? up a (?:little|bit|little bit)", "scroll up a bit"),
    (r"scroll up (?:some )?more", "scroll up more"),
    (r"(?:(?:scroll|go|jump|move|take me)(?: back)?(?: up)?(?: to)? |back to )?(?:the )?(?:very )?(?:top|beginning|start) of (?:the|this) page|(?:(?:scroll|go|jump|move|take me)(?: back)?(?: up)? to |back to )(?:the )?(?:very )?top|(?:scroll |go )?all the way (?:back )?up", "scroll to the top"),
    (r"(?:(?:scroll|go|jump|move|take me)(?: down)?(?: to)? )?(?:the )?(?:very )?(?:bottom|end) of (?:the|this) page|(?:scroll|go|jump|move|take me)(?: down)? to (?:the )?(?:very )?bottom|(?:scroll |go )?all the way down", "scroll to the bottom"),
    (r"(?:go |navigate |take me |page )?back(?: (?:a|one) page)?|(?:(?:go(?: back)?|return|take me(?: back)?) to )?(?:the )?(?:previous|last|prior) page|(?:hit|click|press|go) (?:the )?back(?: button)?", "go back"),
    (r"(?:go |navigate )forward(?: (?:a|one) page)?|(?:go to )?the next page over|(?:hit|click|press) (?:the )?forward(?: button)?", "go forward"),
    (rf"(?:hit |click |press )?(?:reload|refresh)(?: (?:it|this|that|{_HERE} (?:page|{_T}|site|website)|page|{_T}))?|load (?:it|(?:the|this) page) again", "reload"),
)]

_CONTROLS = [(re.compile("^(?:" + rx + ")$"), out, action) for rx, out, action in (
    (rf"(?:duplicate|copy|clone|double) (?:{_HERE} )?(?:browser |chrome )?(?:{_T}|{_PAGE})|{_OPEN_AGAIN} (?:{_HERE} )?(?:same |exact same )(?:{_T}|{_PAGE}|url|link|address)(?: again)?(?: in (?:a |another )?(?:new )?{_T})?|"
     rf"{_OPEN_AGAIN} (?:a |an )?(?:another|new|second|one more|other) {_T},? (?:with |of |for |to |on |at |having )?(?:the )?(?:exact(?:ly)? |very )?(?:the )?same(?: exact)? (?:url|link|address|{_PAGE}|{_T}|thing)(?: (?:of|as|for) .{{1,40}})?|"
     rf"{_OPEN_AGAIN} (?:this|the same|the current) (?:{_PAGE}|url|link) (?:again|in (?:a |another )(?:new )?{_T})", "duplicate this tab", "duplicate_tab"),
    (r"(?:restart|relaunch|re-?open)(?: the)? (?:google )?chrome(?: (?:again|so (?:that )?you can see(?: it| the page)?))?|(?:quit|close) (?:the )?chrome and (?:re-?open|open|restart) (?:it|chrome)(?: again)?", "restart Chrome", "reopen_chrome"),
    (rf"{_SND} (?:up|higher)|(?:turn|crank|bump|push|bring|put) (?:up {_SND}|{_SND} up|it up)|(?:increase|raise|boost|up) {_SND}{_BIT}|(?:make (?:it|{_SND}) )?(?:a (?:bit|little) |much )?louder|more (?:volume|sound)|i can(?:['’]?t|not) hear (?:it|this|that|anything)|{_SND} up{_BIT}|turn {_SND} up{_BIT}", "volume up", "volume_up"),
    (rf"{_SND} (?:down|lower)|(?:turn|bring|put) (?:down {_SND}|{_SND} down|it down)|(?:decrease|lower|reduce|drop|down) {_SND}{_BIT}|(?:make (?:it|{_SND}) )?(?:a (?:bit|little) |much )?(?:quieter|softer)|less (?:volume|sound)|(?:it['’]?s|it is|that['’]?s|this is) too loud|{_SND} down{_BIT}|turn {_SND} down{_BIT}", "volume down", "volume_down"),
    (rf"mute(?: (?:it|this|that|(?:my |the )?(?:mac|computer|laptop)|{_SND}))?|turn off {_SND}|turn {_SND} off|silence(?: (?:it|this|{_SND}|the computer))?|(?:kill|cut) {_SND}|no sound", "mute", "mute"),
    (rf"un ?mute(?: (?:it|this|that|(?:my |the )?(?:mac|computer|laptop)|{_SND}))?|turn (?:on {_SND}|{_SND}(?: back)? on)", "unmute", "unmute"),
    (rf"(?:turn (?:it|{_SND}) (?:all the way )?up (?:to )?|put (?:it|{_SND}) (?:at|to|on) |set {_SND} to )?(?:max|maximum|full)(?: volume)?(?<=volume)|(?:set|turn|put) {_SND} (?:all the way up|(?:to|at|on) (?:max|maximum|full))", "volume 100", "volume_set"),
    (rf"(?:pause|hold|freeze)(?: {_MEDIA})?|hit pause|press pause|stop the (?:video|music|song|movie|film)|stop playing", "pause", "pause"),
    (rf"(?:resume|unpause)(?: {_MEDIA}| playing)?|play {_MEDIA}|play|(?:hit|press) play|(?:continue|keep|start|carry on) playing(?: again)?|continue {_MEDIA}", "resume", "resume"),
    (r"(?:(?:play|go to|skip to) )?(?:the )?next (?:song|track)|skip (?:this |the )?(?:song|track)|skip (?:it|this)", "next song", "next_track"),
    (r"(?:(?:play|go(?: back)? to) )?(?:the )?(?:previous|last) (?:song|track)", "previous song", "previous_track"),
    (rf"minimi[sz]e(?: {_WIN})?|put (?:this|the|that) (?:window )?away|(?:send|drop|shrink|move|put) (?:this|that|it|(?:this|the) window)(?: down)? (?:in)?to the dock", "minimize this window", "minimize"),
    (rf"hide(?: {_WIN})?|get {_WIN} out of (?:the|my) way", "hide this app", "hide"),
    (rf"(?:(?:go|enter|make {_WIN}|put {_WIN} in|take {_WIN}|open {_WIN} in|turn on|switch to|expand to|view|show {_WIN} in|use)(?: into)? )?full ?-?screen(?: {_WIN})?(?: mode)?", "full screen", "full_screen"),
    (r"(?:exit|leave|get out of|close|turn off|end) (?:the )?full ?-?screen(?: mode)?", "exit full screen", "exit_full_screen"),
    (r"(?:(?:take|grab|snap|get|capture|save|make) (?:me )?(?:a |the |another )?)?screen ?-?shot(?: (?:this|it|the screen|my screen|of (?:this|the screen|my screen)))?|(?:capture|snap) (?:the |my |this )?screen|screen capture|take a (?:picture|photo|pic) of (?:the|my|this) screen", "take a screenshot", "screenshot"),
    (r"(?:open|show|display|view|see|pull up|bring up|let me see|let['’]?s see|where(?: is|['’]?s))(?: me)? (?:the |my |that |this )?(?:last |latest |new |newest |recent )?screen ?-?shot"
     r"(?: (?:(?:that |which )?(?:you|i)(?: have|['’]?ve)? (?:just )?(?:took|taken|captured|saved|made)|you just took|from (?:the |my )?desktop|again))?|screen ?shot (?:kholo|dikhao|khol do|dikha do)",
     "open the screenshot", "show_screenshot"),
    (r"(?:increase|raise|turn up) (?:the )?(?:screen )?brightness|(?:screen )?brightness up|turn (?:the )?brightness up|(?:make (?:the screen|it) )?brighter", "brightness up", "brightness_up"),
    (r"(?:decrease|lower|reduce|turn down|dim) (?:the )?(?:screen )?brightness|(?:screen )?brightness down|turn (?:the )?brightness down|(?:make (?:the screen|it) )?dimmer|dim (?:the|my) screen", "brightness down", "brightness_down"),
    (r"lock (?:the |my )?(?:screen|mac|computer|laptop)", "lock the screen", "lock_screen"),
    (r"show (?:me )?(?:the |my )?desktop|clear (?:the|my) desktop view|minimi[sz]e everything|hide everything", "show the desktop", "show_desktop"),
    (r"(?:show |open )?mission control|show (?:me )?all (?:my |the )?(?:open )?windows", "mission control", "mission_control"),
)]

# "Don't" and "no" inside these are part of the command, not a refusal.
_NEGATED_OK = re.compile(
    rf"^(?:i do(?:n['’]?t| not) (?:need|want) (?:this|that|the) .*(?:{_T}|{_PAGE})(?: anymore| any more)?|"
    rf"i did(?:n['’]?t| not) mean to close (?:that|the|this|my) {_T}|i can(?:['’]?t|not) hear (?:it|this|that|anything)|no sound|"
    r"stop [\w ]{2,24} app|stop the (?:video|music|song|movie|film)|stop playing)$")

_QUERY = r"(?P<q>[^\s].{0,140}?)"
_GOOGLE = [re.compile("^(?:" + rx + ")$") for rx in (
    rf"(?:hit|ask|check) (?:up )?google (?:for|about) {_QUERY}",
    rf"(?:throw|put|type|punch|run) {_QUERY} (?:into|in|through) google",
    rf"{_QUERY} ke liye google {_DO}",
    rf"google {_ON} (?:dhundo|dhoondo|khojo|dekho|search {_DO}) {_QUERY.replace('?P<q>', '?P<r2>')}|google {_ON} {_QUERY} (?:dekho|dikhao|dhoondho)|{_QUERY.replace('?P<q>', '?P<r>')} google {_ON} (?:dekho|dikhao)",
    rf"google (?:search )?(?:up |it )?(?:for )?(?!{_ON} |karo |{_DO} |chrome$|drive$|docs$|sheets$|maps$|calendar$|mail$|photos$|meet$|slides$|search$){_QUERY}",
    rf"(?:do|run|make) a (?:google|web|chrome) search (?:for|on) {_QUERY}",
    rf"(?:search|look|find|check)(?: up| me)?(?: for)? {_QUERY} (?:on|in|using|with|from) (?:google|chrome|google chrome)",
    rf"(?:search|look up|check)(?: on| in)? (?:google|chrome) for {_QUERY}",
    rf"open (?:google|chrome) and (?:search|look)(?: for| up)? {_QUERY}",
    rf"(?:web|google|chrome) search (?:for )?{_QUERY}",
    rf"google {_ON} {_QUERY} (?:search {_DO}|dhund[oh]o?|dhoond[oh]o?|khojo|dekho)",
    rf"{_QUERY} (?:google {_ON} )?(?:search {_DO}|dhundo|dhoondo|khojo) google {_ON}",
    rf"{_QUERY} google {_ON} (?:search {_DO}|dhundo|dhoondo|khojo)",
    rf"google {_DO} {_QUERY}",
    rf"{_QUERY} google {_DO}",
)]
_YT = r"(?:you ?tube|yt)"
_PUT = r"(?:chalao|chala do|lagao|laga do|bajao|baja do|play " + _DO + r"|chalu " + _DO + r"|sunao)"
_YOUTUBE = [re.compile("^(?:" + rx + ")$") for rx in (
    rf"(?:play|start playing|start|stream|open|put on|throw on|watch|hear|listen to|put|get)(?: me)?(?: (?:the|that|this) (?:song|video))? {_QUERY}(?: playing)? (?:on|in|from|using|via) {_YT}",
    rf"{_YT} (?:kholo|khol do|open karo) (?:aur|and) {_QUERY} {_PUT}",
    rf"(?:open|go to|launch) {_YT} and (?:then )?(?:play|start|put on|watch)(?: the (?:song|video))? {_QUERY}",
    rf"(?:search|look up)(?: on)? {_YT} for {_QUERY} and (?:then )?play (?:it|that)",
    rf"(?:find|search|search for|look up) {_QUERY} on {_YT} and (?:then )?play (?:it|that)",
    rf"{_YT} (?:and )?play {_QUERY}",
    rf"{_YT} {_ON} {_QUERY} {_PUT}",
    rf"{_QUERY} {_PUT} {_YT} {_ON}",
    rf"{_QUERY} {_YT} {_ON} {_PUT}",
)]
_VAGUE = re.compile(r"^(?:it|this|that|them|something|anything|a video|a song|music|the same|the above|that one|this one)$")

_NAMED_TAB = re.compile(rf"^(?:the |my )?(?P<n>[\w][\w .+&’'-]{{1,60}}?) (?:one )?{_T}$")
_ORDINAL = re.compile(r"\b(?:next|previous|last|first|second|third|fourth|fifth|new|another|other|all|every|both|these|those|closed|this|that|current|active|open|\d+(?:st|nd|rd|th))\b|^\d+$")


# Without a verb, "quarterly plan tab" is a request; "how do I close a tab" is not.
_TALK = re.compile(r"\b(?:how|what|why|when|where|who|which|is|are|was|were|do|does|did|i|he|she|we|they|you|it|to|a|an|told|close[sd]?|of|kya|jab|tab)\b|(?:\w+ ){4}")


def _tab_name(s: str) -> str | None:
    m = _NAMED_TAB.match(s) or re.match(rf"^(?:the |my )?{_T} (?:with|for|about|named|called|titled) (?P<n>[\w][\w .+&’'-]{{1,60}})$", s)
    if not m or _ORDINAL.search(m["n"]) or m["n"] in {"the", "a", "my", "browser", "chrome", "one"}:
        return None
    words = re.sub(r" (?:in|on) (?:google )?chrome$", "", m["n"]).removesuffix("'s").split()
    while words and concepts.known(words[0]) == "":
        words.pop(0)  # "mujhe quarterly plan": the title starts later
    n = " ".join(words)
    if not n or all(concepts.known(w) is not None for w in words):
        return None  # "the present tab", "ek tab" name no tab
    return _HEARD.get(n, n)


def core(text: str) -> str:
    """`text` in lower case without the fillers around it."""
    s = re.sub(r"[\u2600-\u27bf\U0001f000-\U0001faff\ufe0f]", " ", text.replace("’", "'"))  # no emoji
    s = " ".join(s.casefold().split()).strip(" .!?,")
    return _TRAIL.sub("", _LEAD.sub("", s)).strip(" .!?,")


def lesson(text: str, command: str) -> tuple[str, str] | None:
    """What to remember when `text` turned out to mean `command`. The name of
    an app, a tab or a title becomes "{}", so "throw on netflix" teaches
    "throw on spotify" too."""
    s, c = core(text), command.casefold()
    if not 1 < len(s.split()) <= 9 or not s.isprintable() or re.search(r"\d{3}|[@/\\{}]", s):
        return None
    m = (re.match(r"^(?:switch to|close) the (.+) tab$", c) or re.match(r"^play (.+) on youtube$", c)
         or re.match(r"^search google for (.+)$", c) or re.match(r"^(?:open|close|quit|hide|minimize) (?!this )(.+)$", c))
    if m is None:
        return s, c
    for name_ in (m[1], *(k for k, v in _HEARD.items() if v == m[1])):
        if re.search(rf"(?<!\w){re.escape(name_)}(?!\w)", s):
            s = re.sub(rf"(?<!\w){re.escape(name_)}(?!\w)", "{}", s, count=1)
            return (s, c[: m.start(1)] + "{}" + c[m.end(1) :]) if s != "{}" else None
    return None


def _learned(s: str, wordings: dict[str, str]) -> Said | None:
    if command := wordings.get(s):
        return understand(command)
    for wording, command in wordings.items():
        if "{}" not in wording:
            continue
        if m := re.fullmatch(re.escape(wording).replace(r"\{\}", r"([\w][\w .&'+-]{0,60})"), s):
            if re.match(r"(?:open|close|quit|hide|minimize) \{\}$", command) and not name(m[1]):
                continue  # "throw on a jacket": only apps and websites it knows
            return understand(command.format(m[1]))
    return None


_OTHER_WORK = re.compile(r"^(?:send|post|type|press|edit|click|upload|download|export|save|schedule|move|change|write|buy|pay|order|book|submit|reply|email|call)\b")


def nearly(text: str) -> bool:
    """Mostly words of everyday commands: worth asking a model which one."""
    if _DELETES.search(core(text)) or _OTHER_WORK.match(core(text)):
        return False
    words = core(text).split()
    known = [concepts.known(w.strip(",.!?;")) for w in words]
    return 0 < len(words) <= 9 and any(known) and sum(k is not None for k in known) * 2 >= len(words)


# Deleting is not closing: a file, a picture or a mail goes to the planner,
# which asks first. Only "delete this tab" is about a tab.
_DELETES = re.compile(r"\b(?:delete|erase|remove|trash|discard|scrap|throw(?: away| out)?|get rid of|clear|bin|hata ?do|hatao|mita ?do|mitao|uninstall)\b")
_THINGS = re.compile(r"\b(?:files?|documents?|docs?|photos?|pictures?|images?|folders?|emails?|mails?|messages?|chats?|notes?|text|items?|"
                     r"selection|selected|history|account|project|layers?|lines?|rows?|slides?|songs?|playlists?|videos?|pages?)\b")


_CHROME = r"(?:the |my )?(?:google )?chrome(?: browser)?"
_VIA_CHROME = [re.compile("^(?:" + rx + ")$") for rx in (
    rf"(?:use|open|launch|go to|switch to) {_CHROME}(?: and(?: then)?| to|,(?: and)?) (?P<do>.+)",
    rf"(?:in|on|from|using|with) {_CHROME},? (?P<do>.+)",
    rf"(?P<do>(?:open|go to|launch|visit|show me) .+) (?:in|on|using|with|via|through|from) {_CHROME}",
    r"chrome (?:mein|me|pe|par|se|use karo aur|use karke|khol ?kar|kholo aur) (?P<do>.+)",
)]


def _via_chrome(text: str, wordings: dict[str, str] | None) -> Said | None:
    """"Use Chrome to open Netflix": the command in it, done in Chrome. An app
    of the Mac or anything longer is not one, and goes to the planner."""
    from .workflows import independent_site  # imports this module's users

    if not isinstance(text, str) or len(text) > 220 or re.search(r'["“”`\n]', text) or NEGATIVE.search(text):
        return None
    m = next((m for rx in _VIA_CHROME if (m := rx.match(core(text)))), None)
    said = _understand(m["do"], wordings) if m else None
    if said is None and m and (q := re.match(r"^(?:search|look)(?: up)?(?: for)? (?!for |up |my |the |this )(.{2,120})$", m["do"])):
        return Said(f"search google for {q[1]}")
    if said is None or said.control:
        return None
    if said.text == "close this tab":
        return Said("close this chrome tab")
    if site := re.match(r"^open (.+)$", said.text):
        if independent_site(said.text):
            return Said(f"open {site[1]} in chrome")
        return said if named_site(site[1]) else None
    return said if re.match(r"^(?:close the .+ tab|switch to the .+ tab|search google for|play .+ on youtube$|new tab|next tab|previous tab|reopen|go back|reload|refresh)", said.text) else None


_NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split())} | {
    "a": 1, "an": 1, "twenty": 20, "thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "ninety": 90, "half a": 0.5, "a few": 5, "a couple of": 2}
_AMOUNT = r"(?P<n>\d{1,3}|half a|a few|a couple of|" + "|".join(sorted((k for k in _NUMBERS if " " not in k), key=len, reverse=True)) + r")[ -]?(?P<u>s|secs?|seconds?|m|mins?|minutes?)"
_FILM = r"(?:the |this |that |my )?(?:youtube |netflix |current )?(?:video|movie|film|trailer|song|music|clip|episode|show|it|playback)"
_AHEAD = r"(?:fast[ -]?forward|forward|skip(?: ahead| forward| forwards)?|jump(?: ahead| forward)|go (?:ahead|forward)|move (?:ahead|forward)|seek forward|scrub forward)"
_BACK = r"(?:rewind|skip back(?:wards?)?|jump back(?:wards?)?|go back|move back(?:wards?)?|seek back(?:wards?)?|scrub back(?:wards?)?|fast[ -]?backward)"
_SEEK = re.compile(rf"^(?:(?P<ahead>{_AHEAD})|(?P<back>{_BACK}))(?P<film>(?: (?:in |on |of )?{_FILM})?)$")
_BY = re.compile(rf"(?: (?:by|for))? {_AMOUNT}\b")


_NUMBER = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
                                      "eighteen nineteen".split())} | {w: 10 * i for i, w in enumerate("twenty thirty forty fifty".split(), 2)} | {"a": 1, "an": 1}
_CLOCK = r"(?:(?P<ch>\d{1,2}):)?(?P<cm>\d{1,3})[:.](?P<cs>[0-5]\d)"
_SPAN = (r"(?:(?P<h>\d{1,2}) ?(?:hours?|hrs?)(?: and)? ?)?(?:(?P<m>\d{1,3}) ?(?:minutes?|mins?|m)(?: and)?(?: ?(?P<bare>\d{1,2})(?! ?\w))? ?)?"
         r"(?:(?P<s>\d{1,4}) ?(?:seconds?|secs?|s))?")
_MOMENT = re.compile(r"\b(?:from|at|to|till|until|minute)(?: the| about| around)? (?:" + _CLOCK + "|" + _SPAN + r")(?= |$)(?: mark| point)?(?: (?:of|in|on|into)(?= ))?")
_FROM_START = re.compile(r"\b(?:from (?:the )?(?:very )?(?:beginning|start|top)|start (?:it |this |that )?over)\b")
_MOVES = re.compile(r"\b(?:play|start|begin|resume|continue|restart|go|take|jump|skip|move|set|put|bring|seek|forward|rewind|fast|scrub|change|turn|open|watch|get)\b")
# A length of time that is about something else than a video.
_NOT_VIDEO = re.compile(r"\b(?:timer|alarm|remind\w*|meeting|event|call|appointment|stopwatch|countdown|schedule|calendar|clock|volume|brightness|zoom|"
                        r"sleep|wake|every|am|pm|o ?clock|tomorrow|today|tonight|send|email|message|type|write)\b")
_AROUND = frozenset("play playing start started starting begin resume continue restart go take jump skip move set put bring seek forward rewind fast scrub change turn "
                    "open opened watch get it its this that the a an you i we me my to from at on in of and so just please can could would will want need like "
                    "wanna gonna now then again back ahead over up down video videos trailer movie film clip song youtube player playback one which "
                    "have has had been is was are for with directly straight right exactly only time timestamp position mark point see showing "
                    "said told ok okay yeah hey no not".split())


def _digits(s: str) -> str:
    """"one minute twenty five" as "1 minute 25"."""
    out: list[str] = []
    for w in s.replace("-", " ").split():
        n = _NUMBER.get(w) if w not in ("a", "an") else None
        if n is None:
            out.append(w)
        elif out and n < 10 and w != "zero" and out[-1] in ("20", "30", "40", "50"):
            out[-1] = str(int(out[-1]) + n)
        else:
            out.append(str(n))
    return re.sub(r"\b(?:a|an) (?=minute|hour|second)", "1 ", re.sub(r"\b(\d+) and (?:a )?half minutes?", r"\1 minutes 30 seconds", " ".join(out)))


def moment(text: str) -> tuple[int, str] | None:
    """The point in a video the user wants to go to, in seconds, and the other
    telling words, such as the video's name: "play the Dune trailer from 1:10"
    is (70, "dune"). None: not such a request."""
    s = _digits(re.sub(r"[^\w:. ]+", " ", core(text))).strip(" .")
    s = " ".join(re.sub(r"\.(?!\d)", " ", s).split())
    if not _MOVES.search(s) or _NOT_VIDEO.search(s):
        return None
    if m := _FROM_START.search(s):
        at = 0
    else:
        m = next((m for m in _MOMENT.finditer(s) if m["cm"] or m["h"] or m["m"] or m["s"]), None)
        if m is None:
            return None
        at = (int(m["ch"] or 0) * 3600 + int(m["cm"]) * 60 + int(m["cs"]) if m["cm"] else
              int(m["h"] or 0) * 3600 + int(m["m"] or 0) * 60 + int(m["bare"] or m["s"] or 0))
    rest = [w for w in (s[:m.start()] + " " + s[m.end():]).split() if w not in _AROUND]
    return (at, " ".join(rest)) if at <= 86_400 else None


def _seek(s: str) -> Said | None:
    """"Fast forward the trailer", "rewind 30 seconds"."""
    by = _BY.search(s)
    rest = " ".join((s[:by.start()] + s[by.end():]).split()) if by else s
    if not (m := _SEEK.match(rest)):
        return None
    verb = m["ahead"] or m["back"]
    # "Go back", "skip it" and "forward the video" mean something else.
    if not by and not re.match(r"fast|rewind|(?:skip|jump|seek|scrub) (?:ahead|forward|back)", verb):
        return None
    amount = (_NUMBERS[by["n"]] if by["n"] in _NUMBERS else int(by["n"])) if by else 10
    seconds = max(1, min(900, round(amount * (60 if by and by["u"][0] == "m" else 1))))
    return Said(f"{'fast forward' if m['ahead'] else 'rewind'} {seconds} seconds", "seek", str(seconds if m["ahead"] else -seconds))


_PICTURES = r"(?:images?|pictures?|photos?|photographs?|pics?|wallpapers?)"
_WANT = r"(?:give|show|get|find|bring|fetch)(?: me)?|search(?: up)?(?: for)?|look(?: up)?(?: for)?|i (?:want|need)(?: to see)?|google"
_MINE = re.compile(r"\b(?:my|our|his|her|their|this|that|these|those|desktop|folder|file|files|downloads|gallery|album|screen|generate|create|edit|remove|background|finder)\b")
_IMAGES = [re.compile("^(?:" + rx + ")$") for rx in (
    rf"(?:{_WANT}) (?:some |a few |a |an )?(?P<q>[\w][\w '&.-]{{1,80}}?) {_PICTURES}(?: (?:on|in|from) (?:google|chrome|google images|the internet|the web))?",
    rf"(?:{_WANT}) (?:some |a few |a |an )?{_PICTURES} (?:of|for) (?:a |an |some )?(?P<q>[\w][\w '&.-]{{1,80}}?)(?: (?:on|in|from) (?:google|chrome|google images|the internet|the web))?",
    r"(?:search |open )?google images (?:for |of )?(?P<q>[\w][\w '&.-]{1,80})",
)]
_OPEN_CHROME = re.compile(rf"^(?:please )?(?:open|use|go to|switch to|launch)(?: up)? {_CHROME}(?: tab| window| browser)?(?:[.,;]| and| then)+ *", re.I)
_IN_CHROME = re.compile(rf"^(?:and |then )*(?:(?:in|on) (?:the |a |that )?(?:new )?(?:google )?chrome(?: browser)?(?: tab| window)?[, ]+)?(?:i (?:want|need) (?:you )?to |can you |could you |please )?"
                        r"(?:search|look|google)(?: up)?(?: for)? (?P<q>[\w][\w '&.,+#-]{1,120})$", re.I)
# Without "on YouTube": only what is always a video.
_CLIP = re.compile(r"^(?:play|watch|start|put on|show me|stream) (?:me )?(?:the |a |an )?(?P<q>[\w][\w '&.:-]{1,90} (?:trailer|teaser|music video|official video|podcast|episode|highlights|gameplay|lofi|remix))$")


def _look_for(text: str) -> Said | None:
    """A plain web or picture search, however it was put."""
    s = core(text)
    # "Open Chrome. In the Chrome tab I want you to search for rose flower."
    if (m := _OPEN_CHROME.match(s)) and (q := _IN_CHROME.match(s[m.end():])):
        words = q["q"].strip(" .,")
        if (p := re.fullmatch(rf"(.+?) {_PICTURES}", words)) and not _MINE.search(words):
            return Said(f"search google images for {p[1]}")
        return None if _VAGUE.match(words) else Said(f"search google for {words}")
    for rx in _IMAGES:
        if (m := rx.match(s)) and not _MINE.search(m["q"]) and not _VAGUE.match(m["q"]):
            return Said(f"search google images for {m['q'].strip()}")
    if re.match(r"^(?:play|open|show|put on|start|watch)(?: me)? (?:a|any|some|one)(?: random| good)? (?:youtube )?videos?(?: (?:on|from|in) youtube)?$", s):
        return Said("open youtube in chrome")
    if (m := _CLIP.match(s)) and not re.search(r"\b(?:netflix|spotify|prime|hotstar|this|that|next|previous|another|vlc)\b", s):
        return Said(f"play {m['q']} on youtube")
    return None


def correction(text: str) -> tuple[str, str] | None:
    """"I said Canva, not Gamma": (the right one, the wrong one or "")."""
    s = core(text)
    for rx in (r"^(?:no,? )?(?:i (?:said|meant|wanted|asked for|told you)(?: to)?(?: open)? |open |it(?:'s| is) )?(?P<r>[\w][\w .-]{1,30}?),? (?:and )?not (?P<w>[\w][\w .-]{1,30})$",
               r"^(?:no,? )?not (?P<w>[\w][\w .-]{1,30}?),? (?:but )?(?:i (?:said|meant|want) |open )?(?P<r>[\w][\w .-]{1,30})$",
               r"^(?:no,? )?i (?:said|meant)(?: to)?(?: open)? (?P<r>[\w][\w .-]{1,30})$"):
        if m := re.match(rx, s):
            right, wrong = name(m["r"]), m.groupdict().get("w") or ""
            if right and (not wrong or name(wrong) or len(wrong.split()) == 1):
                return right, _HEARD.get(wrong, wrong)
    return None


def _many(text: str) -> list[str] | None:
    """"Open two GitHub tabs"."""
    m = re.match(rf"^{_OPEN_AGAIN} (?:me )?(?P<n>two|three|four|five|2|3|4|5) (?:new |more |different |separate )?(?P<s>[\w][\w .-]{{0,30}}? )?(?:tabs|taps|tubs|windows)(?: (?:of|for|with|to) (?P<o>[\w][\w .-]{{1,30}}))?(?: in (?:google )?chrome)?$", core(text))
    if not m:
        return None
    n = int(m["n"]) if m["n"].isdigit() else _NUMBERS[m["n"]]
    site = (m["s"] or m["o"] or "").strip()
    if site in ("", "chrome", "browser", "empty", "blank"):
        return ["new tab"] * n
    site = name(site)
    from .workflows import independent_site

    line = f"open {site} in a new tab"
    return [line] * n if site and independent_site(line) else None


def understand(text: str, wordings: dict[str, str] | None = None) -> Said | None:
    """The plain wording of an everyday command, or None: not one of these.
    `wordings`: what this person taught it (adaptive.wordings)."""
    if isinstance(text, str) and len(text) <= 220 and text.isprintable() and not re.search(r'["“”`]', text) and not NEGATIVE.search(text):
        if said := _seek(core(text)) or _look_for(text):
            return said
        if (to := moment(text)) and not to[1]:
            return Said(f"skip to {to[0]} seconds", "seek_to", str(to[0]))
    if said := _via_chrome(text, wordings):
        return said
    said = _understand(text, wordings)
    if said is None or not said.text.isascii() and said.text == text:
        return said
    own = _own_case(said.text, text)
    return Said(own, said.control, said.value) if own != said.text else said


_AND = re.compile(r"\s*(?:,|;|\.|\b(?:and|then|after that|aur|phir)\b)[\s,]*(?:(?:and|then|after that|also|aur|phir)\b[\s,]*)*", re.I)
_FRONT = re.compile(r"^(?:open|switch|play|search|new tab|next tab|previous tab|reopen|go back)\b", re.I)
_THIS = re.compile(r"^(?:close|quit|hide|minimize) this\b|^force quit", re.I)


def several(text: str, wordings: dict[str, str] | None = None) -> list[str] | None:
    """Two to four everyday commands said in one breath, in order: "lower the
    sound and close the tab". None unless every part is one of them.

    "Open Netflix and close this tab": "this" is what was in front while
    speaking, so it is closed before anything new comes to the front."""
    if isinstance(text, str) and len(text) <= 120 and not NEGATIVE.search(text) and (many := _many(text)):
        return many
    if understand(text, wordings) or not isinstance(text, str) or len(text) > 220 or NEGATIVE.search(text) or LITERAL.search(text):
        return None
    parts = [p for p in _AND.split(core(text)) if p and p.strip()]
    if not 2 <= len(parts) <= 4:
        return None
    own = [text[at : at + len(p)] if (at := text.casefold().find(p)) >= 0 else p for p in parts]
    said = [understand(p, wordings) for p in own]
    if not all(said):
        return None
    out = [x.text for x in said]
    late = [i for i, x in enumerate(out) if _THIS.match(x) and any(map(_FRONT.match, out[:i]))]
    if late:
        if len(late) > 1 or len(out) != 2 or not re.match(r"close this", out[1], re.I):
            return None
        out.reverse()
    return out


def _own_case(out: str, text: str) -> str:
    """Names keep the capitals they were written with."""
    plain = " ".join(text.split()).strip(" .!?,")
    if plain.casefold() == out:
        return plain
    if m := re.search(r"^(?:switch to the|close the) (.+) tab$|^(?:open|quit|close|force quit|hide|minimize) (?!this )(.+)$", out):
        name_ = m[1] or m[2]
        at = plain.casefold().find(name_)
        if at >= 0 and len(plain.casefold()) == len(plain):
            return out.replace(name_, plain[at : at + len(name_)], 1)
    return out


def _understand(text: str, wordings: dict[str, str] | None = None) -> Said | None:
    if not isinstance(text, str) or len(text) > 220 or not text.isprintable() or re.search(r'["“”`\n]', text):
        return None
    s = core(text)
    if not s:
        return None
    if re.match(r"(?:never|do(?:n't| not))\b", s) and not _NEGATED_OK.match(s):
        return None  # before the searches: "never google that"
    # A wrong lesson never replaces a wording that is plain already.
    built_in = any(rx.match(s) for rx, *_ in (*_EXACT, *_CONTROLS))
    if not built_in and wordings and (said := _learned(s, wordings)):
        return said
    if re.match(r"(?:the )?tv\b", s) or (_DELETES.search(s) and _THINGS.search(s) and not re.search(rf"\b{_T}$", s)) or re.match(r"google class [ac]\b|.*\b(?:next|another|previous) (?:video|movie)\b", s):
        return None
    for table, make in ((_YOUTUBE, "play {} on youtube"), (_GOOGLE, "search google for {}")):
        for rx in table:
            if m := rx.match(s):
                return _query(m, text, make)
    if NEGATIVE.search(s) and not _NEGATED_OK.match(s):
        return None
    s = _from_hinglish(s)
    if m := re.match(rf"^(?:set |turn |put |make )?{_SND}(?: ko)?(?: up| down)?(?: to| at| on)? (\d{{1,3}})(?: ?%| percent)?(?: (?:{_DO}|pe {_DO}|par {_DO}))?$", s):
        level = min(100, int(m[1]))
        return Said(f"volume {level}", "volume_set", str(level))
    for rx, out, action in _CONTROLS:
        if rx.match(s):
            return Said(out, action, "100" if action == "volume_set" else "")
    for rx, out in _EXACT:
        if rx.match(s):
            return Said(out)
    if m := re.match(r"^(hide|minimi[sz]e) (.+)$", s):
        if app := name(m[2]):
            return Said(f"{'hide' if m[1] == 'hide' else 'minimize'} {app}", "hide" if m[1] == "hide" else "minimize", _MAC_APPS.get(app, app))
    # A tab by its title.
    if (m := re.match(rf"^(?:{_CLOSE}|i do(?:n't| not) need) (.+)$", s)) and (label := _tab_name(m[1])):
        return Said(f"close the {label} tab")
    if (m := re.match(rf"^{_SHOW} (.+)$", s)) and (label := _tab_name(m[1])):
        return Said(f"switch to the {label} tab")
    if (m := re.match(r"^switch tab to (.+)$", s)) and re.fullmatch(r"[\w .+&'-]{2,60}", m[1]) and not _ORDINAL.search(m[1]):
        return Said(f"switch to the {m[1]} tab")
    if LITERAL.search(s):
        return None
    if said := _app(s) or _by_ideas(s) or _tab_by_ideas(s):
        return said
    if (label := _tab_name(s)) and not _TALK.search(label):
        return Said(f"switch to the {label} tab")  # "quarterly plan tab"
    return None


def _tab_by_ideas(s: str) -> Said | None:
    """"Ditch the budget tab": known words, then a title, then "tab"."""
    m = re.match(rf"^(.+?) {_T}(?: (.+))?$", s)
    if not m:
        return None
    words = m[1].split()
    for i in range(1, len(words)):  # the longest known start leaves the title
        cut = len(words) - i
        if (head := concepts.ideas(" ".join(words[:cut]))) is not None and head[0]:
            title = " ".join(words[cut:])
            break
    else:
        cut, title, head = 0, m[1], ([], "")
    label = _tab_name(re.sub(r"^(?:the|my|that|this) ", "", title) + " tab")
    if not label or _TALK.search(label):
        return None
    out = concepts.command(" ".join(words[:cut]) + " {} tab " + (m[2] or ""))
    return Said(out.format(label)) if out and "tab" in out else None


_NAMES = sorted((n for n in {*_APPS, *_HEARD, *SITES} if len(n) > 2 and n not in _WORDS and n not in {"max", "medium", "google"}), key=len, reverse=True)
_NAMES_RX = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(n) for n in _NAMES) + r")(?![\w-])")
_WORDING = {out: action for _, out, action in _CONTROLS}


def _by_ideas(s: str) -> Said | None:
    """No wording matched: what do its words add up to?"""
    found = _NAMES_RX.search(s)
    app = _HEARD.get(found[0], found[0]) if found else ""
    out = concepts.command(s[: found.start()] + "{}" + s[found.end() :] if found else s)
    if out is None:
        return None
    if "{}" in out:
        verb = out.split()[0]
        if verb in ("hide", "minimize"):
            return Said(out.format(app), verb, _MAC_APPS.get(app, app))
        return Said(out.format(app))
    return Said(out, _WORDING.get(out, ""))


def _query(m, text, make) -> Said | None:
    q = (m["q"] or m.groupdict().get("r") or m.groupdict().get("r2") or "").strip(" .,!?")
    q = re.sub(r"^(?:the )?song | (?:song|gaana|gana)$", "", q) if "youtube" in make else q
    if _VAGUE.match(q) or re.search(r"\b(?:password|passcode|api key|clipboard|and then|then)\b", q):
        return None
    at = text.casefold().find(q)  # as it was written: names keep their capitals
    return Said(make.format(text[at : at + len(q)] if at >= 0 else q))


_THIS_APP = r"(?:this|that|the|the current|current|my current|the active|the open)?\s?(?:app|application|program)"


def _app(s: str) -> Said | None:
    if re.match(rf"^(?:close|{_QUIT}) {_THIS_APP}(?: down)?$|^quit(?: this| it)?$|^exit$", s):
        return Said("quit this app")
    if m := re.match(r"^(?:force (?:quit|close|stop)|forcefully (?:quit|close)) (.+)$", s):
        app = name(m[1])
        return Said(f"force quit {app}", "force_quit", _MAC_APPS.get(app, app)) if app else None
    if m := re.match(r"^(?:i(?:'m| am) (?:done|finished) with|make) (.+?)(?: quit| close)?$", s):
        if (app := name(m[1], loose=True)) and (s.startswith("i") or s.endswith((" quit", " close"))):
            return Said(f"quit {app}")
        return None
    if m := re.match(r"^(close|clothes) (.+)$", s):
        if app := name(m[2]):
            return Said(f"{'quit' if re.search(r' (?:app|application|program)$', s) else 'close'} {app}")
    if (m := re.match(rf"^{_QUIT} (.+?)(?: down)?$", s)) and (app := name(m[1], loose=True)):
        return Said(f"quit {app}")
    if (m := re.match(r"^(?:open(?: up)?|launch|start(?: up)?|run|load|bring up|pull up|fire up|boot up|switch to|go(?: back)? to|take me to|show me|visit)(?: the| my)? (.+)$", s)) and (
            app := name(m[1], loose=not re.match(r"open|launch", s))):
        return Said(f"open {app}")
    if (m := re.match(r"^(?:get me|give me|i need|i want|use|watch|turn on|put on|show) (.+)$|^(?:put|turn|get|bring|pull) (.+?) (?:on|up)$|^(.+) please$", s)) and (
            app := name(m[1] or m[2] or m[3], loose=True)):
        return Said(f"open {app}")
    return None
