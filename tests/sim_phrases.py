"""What people say, and what the simulated Mac must look like afterwards.

Each command lists distinct phrasings written by hand: plain, casual, polite,
Hinglish and misheard. The matcher (spoken.py) was written with these in view,
so a score on them says the commands work, not how well new wordings do. FRESH
is for that: phrasings written after the matcher, scored once before anything
was changed for them (BENCHMARKS.md keeps that first score). Add a new round
rather than reusing an old one to judge the next change. `spoken` adds the
fillers people put around a command.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

CHROME, SAFARI, SHOP = "Google Chrome", "Safari", "Adobe Photoshop 2026"


@dataclass(frozen=True)
class Case:
    name: str
    goal: Callable  # (mac before, mac after) -> bool
    phrases: str
    front: str = CHROME


def tabs(m):
    return [t for t, _ in m.tabs]


CASES = [
    Case("close this tab", lambda a, b: tabs(b) == tabs(a)[:a.selected] + tabs(a)[a.selected + 1:] and b.running == a.running, """
close this tab|close the tab|close the current tab|shut this tab|kill this tab|get rid of this tab|close tab
close the tab I'm on|close the tab that's open|can you close this tab for me|close that tab|exit this tab
close the page|close this page|close this website|i don't need this tab anymore|i'm done with this tab|close out this tab
close the tab in front|close the active tab|tab close|remove this tab|close the current tap|close this tap|clothes this tab
tab band karo|ye tab band karo|yeh tab band kar do|is tab ko band karo|current tab band kar do|tab close karo|ye tab close kar do
this tab close karo|is tab ko close kar do|tab hatao|close this one tab|please shut the tab|just close the tab|go ahead and close this tab"""),
    Case("close this tab in Safari", lambda a, b: b.count(SAFARI) == a.count(SAFARI) - 1 and tabs(b) == tabs(a), """
close this tab|close the tab|close the current tab|close the page|tab band karo|get rid of this tab|close tab|kill this tab|shut this tab
i'm done with this tab|close this page|is tab ko band karo""", SAFARI),
    Case("close this tab in Photoshop", lambda a, b: b.count(SHOP) == a.count(SHOP) - 1 and tabs(b) == tabs(a), """
close this tab|close the tab|close the current tab|close this document|tab band karo|get rid of this tab|close tab|kill this tab|shut this tab
i'm done with this tab|close this file|is tab ko band karo""", SHOP),
    Case("new tab", lambda a, b: len(b.tabs) == len(a.tabs) + 1 and tabs(b)[-1] == "New Tab", """
new tab|open a new tab|open new tab|open another tab|give me a new tab|make a new tab|create a new tab|start a new tab|open up a new tab
i need a new tab|i want a new tab|add a tab|open a fresh tab|open a blank tab|open an empty tab|can you open a new tab|new tab please
open one more tab|get me a new tab|open a new tap|new tap|open a new tab in chrome|new chrome tab|open a new chrome tab|launch a new tab
naya tab kholo|ek naya tab kholo|new tab kholo|naya tab open karo|ek new tab khol do|nayi tab kholo|new tab open karo|ek aur tab kholo"""),
    Case("reopen closed tab", lambda a, b: tabs(b) == tabs(a) + ["Flight status"], """
reopen the last tab|reopen the closed tab|open the last closed tab|bring back the tab i just closed|undo close tab|restore the last tab
restore the closed tab|reopen that tab|open the tab i just closed|bring back that tab|reopen last closed tab|get that tab back
i closed that tab by mistake|bring back the last tab|reopen closed tab|recover the closed tab|open that tab again
i didn't mean to close that tab|put that tab back|open the recently closed tab|reopen the tab|restore my last tab
band kiya hua tab wapas kholo|last tab wapas kholo|wo tab wapas lao|closed tab wapas kholo|woh tab phir se kholo|last closed tab kholo"""),
    Case("switch to named tab", lambda a, b: b.front == CHROME and tabs(b)[b.selected].startswith("Quarterly") and len(b.tabs) == len(a.tabs), """
switch to the quarterly plan tab|go to the quarterly plan tab|open the quarterly plan tab|show me the quarterly plan tab
bring up the quarterly plan tab|quarterly plan tab|take me to the quarterly plan tab|jump to the quarterly plan tab|switch tab to quarterly plan
show the quarterly plan tab|find the quarterly plan tab|go back to the quarterly plan tab|move to the quarterly plan tab
change to the quarterly plan tab|focus the quarterly plan tab|select the quarterly plan tab|i want the quarterly plan tab
switch to quarterly plan tab|let me see the quarterly plan tab|pull up the quarterly plan tab|switch to the tab with quarterly plan
quarterly plan wala tab kholo|quarterly plan tab pe jao|quarterly plan wale tab pe jao|quarterly plan tab dikhao|quarterly plan tab par switch karo"""),
    Case("close named tab", lambda a, b: len(b.tabs) == len(a.tabs) - 1 and not any(t.startswith("YouTube") for t in tabs(b)), """
close the youtube tab|close youtube tab|shut the youtube tab|close my youtube tab|close the tab with youtube|get rid of the youtube tab
kill the youtube tab|close the youtube one tab|close out the youtube tab|close the tab named youtube|dismiss the youtube tab
can you close the youtube tab|close youtube|remove the youtube tab|exit the youtube tab|i don't need the youtube tab
youtube tab band karo|youtube wala tab band karo|youtube ka tab band kar do|youtube tab close karo|youtube wala tab close kar do"""),
    Case("next tab", lambda a, b: b.selected == (a.selected + 1) % len(a.tabs) and len(b.tabs) == len(a.tabs), """
next tab|go to the next tab|switch to the next tab|move to the next tab|show the next tab|show me the next tab|tab to the right
go one tab over|one tab right|next tap|go to next tab|switch tabs|change tab|change the tab|go right one tab|the next tab please|jump to the next tab
agla tab|agle tab pe jao|next tab pe jao|agla tab dikhao|next tab kholo"""),
    Case("previous tab", lambda a, b: b.selected == (a.selected - 1) % len(a.tabs) and len(b.tabs) == len(a.tabs), """
previous tab|go to the previous tab|switch to the previous tab|go back to the previous tab|move to the previous tab|go back one tab
tab to the left|one tab left|show me the previous tab|go left one tab|the tab before|prior tab|jump to the previous tab|show the previous tab
pichla tab|pichle tab pe jao|previous tab pe jao|pichla tab dikhao"""),
    Case("open installed app", lambda a, b: b.front == "Calculator", """
open calculator|open the calculator|launch calculator|start calculator|open up calculator|open the calculator app|bring up the calculator
can you open calculator|run calculator|fire up calculator|i need the calculator|i want to use the calculator|pull up the calculator
show me the calculator|get me the calculator|open my calculator|start up the calculator|load calculator|calculator please|put the calculator on
could you launch the calculator app|let's open calculator|go to calculator|open calculater|open calculate her|start the calculator app
calculator kholo|calculator khol do|calculator open karo|calculator chalu karo|calculator chalao|calculator start karo|calculator khol dijiye|zara calculator kholo"""),
    Case("open a service that is not installed", lambda a, b: b.urls[-1:] and "netflix.com" in b.urls[-1], """
open netflix|launch netflix|go to netflix|start netflix|open up netflix|open the netflix app|bring up netflix|can you open netflix|put on netflix
put netflix on|turn on netflix|i want to watch netflix|let's watch netflix|show me netflix|take me to netflix|pull up netflix|open net flix
i want netflix|open netflix website|open netflix for me|open netflix.com|run netflix|fire up netflix|i want to open netflix|get netflix up
netflix kholo|netflix khol do|netflix open karo|netflix chalao|netflix chalu karo|netflix lagao|netflix laga do|mujhe netflix dekhna hai"""),
    Case("quit named app", lambda a, b: "Spotify" not in b.running and len(b.running) == len(a.running) - 1, """
quit spotify|close spotify|exit spotify|kill spotify|shut down spotify|shut spotify|close the spotify app|quit the spotify app|stop spotify app
can you quit spotify|close out of spotify|end spotify|terminate spotify|turn off spotify|get rid of spotify|i'm done with spotify
close down spotify|please close spotify now|exit out of spotify|make spotify quit|quit out of spotify
spotify band karo|spotify band kar do|spotify close karo|spotify ko band karo|spotify quit karo|spotify hatao"""),
    Case("quit this app", lambda a, b: SHOP not in b.running and len(b.running) == len(a.running) - 1, """
quit this app|close this app|exit this app|quit the app|close the app|quit this application|close the current app|kill this app|quit this
shut this app down|quit the current app|close this program|exit the app|shut down this app|exit this program|get out of this app
ye app band karo|is app ko band karo|app band karo|yeh app close karo|current app band kar do""", SHOP),
    Case("minimize", lambda a, b: a.front in b.minimized, """
minimize this|minimize the window|minimize this window|minimise this window|minimize|minimize window|minimize it|put this window away
send this to the dock|minimize the current window|shrink this window to the dock|minimize that|can you minimize this|minimize this app
drop this to the dock|ye window minimize karo|isko minimize karo|window minimize kar do|minimize kar do|minimise it please"""),
    Case("hide app", lambda a, b: a.front in b.hidden, """
hide this app|hide this window|hide this|hide the app|hide the current app|hide it|hide chrome|hide google chrome|can you hide this app
isko chhupao|ye app hide karo|hide the window|hide this application|isko hide karo|hide that"""),
    Case("full screen", lambda a, b: a.front in b.full, """
full screen|make this full screen|go full screen|fullscreen|enter full screen|make it full screen|full screen this window|full screen mode
turn on full screen|put this in full screen|make this window full screen|switch to full screen|view full screen|expand to full screen
full screen karo|isko full screen karo|full screen kar do|take this full screen|open this in full screen|fullscreen mode please"""),
    Case("volume up", lambda a, b: b.volume > a.volume, """
volume up|turn up the volume|turn the volume up|increase the volume|raise the volume|louder|make it louder|turn it up|increase volume
crank up the volume|sound up|more volume|i can't hear it|bump up the volume|volume higher|turn the sound up|make the sound louder|a bit louder
volume badhao|awaaz badhao|awaz badhao|volume badha do|aawaz tez karo|sound badhao|volume increase karo|thoda volume badhao|volume tez karo"""),
    Case("volume down", lambda a, b: b.volume < a.volume and not b.muted, """
volume down|turn down the volume|turn the volume down|decrease the volume|lower the volume|quieter|make it quieter|turn it down|reduce the volume
sound down|less volume|it's too loud|volume lower|turn the sound down|softer|lower the sound|decrease volume|a bit quieter
volume kam karo|awaaz kam karo|awaz kam karo|volume kam kar do|aawaz dheere karo|sound kam karo|volume decrease karo|thoda volume kam karo"""),
    Case("mute", lambda a, b: b.muted, """
mute|mute the sound|mute it|mute the volume|mute my mac|mute this|turn off the sound|turn the sound off|silence|mute the computer|mute sound
kill the sound|no sound|mute audio|mute the audio|silence the sound|mute karo|awaaz band karo|sound band karo|volume band karo|mute kar do"""),
    Case("scroll down", lambda a, b: b.scroll > a.scroll, """
scroll down|scroll down a bit|scroll|go down|move down|page down|scroll further|scroll down more|keep scrolling|scroll down the page
scroll down a little|scroll the page down|go down a bit|scroll lower|scroll down please|move down the page|go further down|go down the page
neeche scroll karo|scroll down karo|neeche jao|thoda neeche|niche karo|page neeche karo|scroll karo|neeche karo"""),
    Case("scroll up", lambda a, b: b.scroll < a.scroll, """
scroll up|scroll up a bit|go up|move up|page up|scroll back up|scroll up more|scroll up a little|scroll the page up|go up a bit
scroll higher|move up the page|scroll up please|go up the page|upar scroll karo|scroll up karo|upar jao|thoda upar|page upar karo|upar karo"""),
    Case("scroll to top", lambda a, b: b.scroll == 0, """
scroll to the top|go to the top|top of the page|go to the top of the page|scroll all the way up|jump to the top|back to top|take me to the top
scroll to top|go back to the top|scroll up to the top|sabse upar jao|bilkul upar jao|page ke top pe jao|all the way up"""),
    Case("go back", lambda a, b: b.history == a.history - 1, """
go back|back|go back a page|go to the previous page|previous page|take me back|go back one page|navigate back|back one page|hit back
go to the last page|return to the previous page|click back|press the back button|back please|page back
peeche jao|wapas jao|piche jao|back jao|pichla page|back karo|pichle page pe jao"""),
    Case("reload", lambda a, b: b.reloads == a.reloads + 1, """
reload|refresh|reload the page|refresh the page|refresh this page|reload this page|refresh this|reload this|refresh it|reload the tab
refresh the tab|refresh this tab|load it again|load the page again|can you refresh the page|reload page|refresh page|hit refresh
page refresh karo|refresh karo|reload karo|page reload karo|refresh kar do|isko refresh karo"""),
    Case("search the web", lambda a, b: b.urls[-1:] and "q=best+laptops" in b.urls[-1].replace("%20", "+"), """
google best laptops|search google for best laptops|search for best laptops on google|look up best laptops on google|google search best laptops
search best laptops on google|do a google search for best laptops|search the web for best laptops|search the internet for best laptops
run a google search for best laptops|open google and search for best laptops|search online for best laptops|google for best laptops
can you google best laptops|look up best laptops online|search best laptops in chrome|web search best laptops
google pe best laptops search karo|google karo best laptops|best laptops google karo|google par best laptops dhundo|best laptops search karo google pe"""),
    Case("play on YouTube", lambda a, b: b.videos[-1:] and "tum hi ho" in b.videos[-1].casefold(), """
play tum hi ho on youtube|play tum hi ho|put on tum hi ho on youtube|open youtube and play tum hi ho|start tum hi ho on youtube
play the song tum hi ho on youtube|i want to hear tum hi ho on youtube|search youtube for tum hi ho and play it|youtube play tum hi ho
can you play tum hi ho on youtube|play tum hi ho in youtube|find tum hi ho on youtube and play it|play tum hi ho from youtube
youtube pe tum hi ho chalao|tum hi ho chalao youtube pe|youtube par tum hi ho lagao|tum hi ho bajao youtube pe|tum hi ho song play karo youtube pe"""),
    Case("screenshot", lambda a, b: b.shots == a.shots + 1, """
take a screenshot|screenshot|take screenshot|capture the screen|grab a screenshot|screenshot this|take a screen shot|capture my screen
snap a screenshot|get a screenshot|take a picture of the screen|screenshot please|save a screenshot|can you take a screenshot|screen capture
screenshot lo|screenshot le lo|ek screenshot lo|screenshot lena|screen ka screenshot lo"""),
    Case("pause", lambda a, b: a.playing and not b.playing, """
pause|pause the video|pause it|pause the music|pause this|pause the song|pause playback|hold the video|can you pause the video|pause video
video pause karo|pause karo|gaana roko|video roko|pause kar do|pause that"""),
    Case("resume", lambda a, b: b.playing and not a.playing, """
resume|resume the video|play the video|unpause|continue playing|resume playback|keep playing|play it|resume the music|hit play|press play
unpause the video|resume the song|start playing again|video chalu karo|resume karo|phir se chalao|play karo"""),
]

# Nothing on the Mac may change. Speech that only resembles a command, talk
# between people, dictation of a command's name, and "don't".
NOTHING = """
don't close this tab|do not close the tab|don't quit spotify|never close my tabs|please don't open netflix|don't mute it|don't scroll
i closed the tab yesterday|she told me to close the tab|he always closes the tab|we should close the deal this week|the tab was already closed
how do i close a tab|how do i quit an app|how do i take a screenshot|what does the mute button do|why did the tab close|what is a tab
netflix raised its prices again|spotify is down for everyone|i love this song|the volume of a sphere|what is the volume of a cube
the window is dirty|he will be back soon|i'll be back in five minutes|back in the day we had no phones|she went up the stairs
close to the station there is a cafe|he is close to winning|my back hurts|the page was long|turn up on time tomorrow|let me pause and think about it
kya tab tum aaoge|tab ki baat alag thi|jab main aaya tab wo soya tha|usne darwaza band kar diya|ye gaana kaisa hai|mute swans live in europe
i want to quit my job|quit smoking tips are everywhere|minimize your losses|refresh my memory about that|the play starts at nine|hide and seek is fun
we ran out of tabs in the kitchen|open source is great|open heart surgery is risky|full screen time is bad for kids|next tab of acid jokes are old"""


def phrases(block: str) -> list[str]:
    return [p.strip() for line in block.strip().splitlines() for p in line.split("|") if p.strip()]


# Round 1, written after the first version of spoken.py.
FRESH = {
    "close this tab": """
could you go ahead and shut this one tab|alright close it, this tab|lose this tab|this tab can go|close the tab I have open|toss this tab
close this tab real quick|shut down this tab|ye wala tab band kar dena|bhai ye tab hata do|close the tab that I am viewing|cloze this tab""",
    "new tab": """
pop open a new tab|can I get a new tab|let me have a new tab|bring up a new tab|open me a new tab|new tab banao|ek tab aur kholo
could you start me a fresh tab|spin up a new tab|put a new tab up|nya tab kholo|make another tab""",
    "reopen closed tab": """
oops bring that tab back|reopen what i just closed|can you restore that tab|open up the tab i closed|that tab i closed, open it again
bring the closed tab back|undo that tab close|jo tab band kiya tha wo kholo|abhi jo tab band hua wo wapas lao|i need that closed tab back""",
    "switch to named tab": """
hop over to the quarterly plan tab|get me to the quarterly plan tab|where's my quarterly plan tab|quarterly plan tab please
put me on the quarterly plan tab|the tab with the quarterly plan|flip to the quarterly plan tab|quarterly plan wala tab dikhao|quarterly plan tab le aao""",
    "close named tab": """
shut down the youtube tab|close that youtube tab|close the you tube tab|ditch the youtube tab|the youtube tab can be closed|youtube tab hata do
close whatever tab has youtube|i'm finished with the youtube tab|youtube wala tab hata do""",
    "next tab": """
one over to the right|tab right|go forward a tab|move one tab right|next one tab|flip to the next tab|hop to the next tab|agla wala tab|agle tab par le chalo""",
    "previous tab": """
tab left|flip back a tab|go back a tab|move one tab left|back to the last tab|hop to the previous tab|pichla wala tab|pichle tab par le chalo""",
    "open installed app": """
calculator|get the calculator open|open calculator app please|let me use the calculator|i need to use calculator|can i have the calculator
open that calculator|bring calculator up|calculator app kholo|mujhe calculator chahiye|calculator khol na|calculator on karo""",
    "open a service that is not installed": """
netflix|open netflix in the browser|open netflix on chrome|get me on netflix|i feel like watching netflix|netflix time|start up netflix
play netflix|netflix pe jao|netflix dikhao|netflix ki website kholo|open the netflix site""",
    "quit named app": """
close spotify completely|spotify off karo|shut spotify off|can we close spotify|get spotify off my screen|spotify close|spotify ko hata do|kill the spotify app|please exit spotify app""",
    "quit this app": """
close out of this app|leave this app|quit whatever this is|end this app|terminate this app|is app ko close karo|ye application band karo|shut the app""",
    "minimize": """
minimize my window|make this small|put it in the dock|tuck this away|get this down to the dock|isko chota karo|window ko minimize karo|minimize the app""",
    "hide app": "hide this thing|make this disappear|hide the current window|get this out of my face|isko chhupa do|app hide kar do",
    "full screen": "make it big|maximize this|fill the screen|blow this up to full screen|full screen it|pura screen karo|full screen mein karo|go to full screen",
    "volume up": """
turn it up a bit|a little louder please|can you make it louder|volume a bit higher|pump up the volume|increase the sound|speak louder music|i can barely hear this
awaaz thodi badhao|volume up karo|thoda loud karo|aur tez karo volume""",
    "volume down": """
turn it down a little|a little quieter|volume a bit lower|bring the volume down|reduce the sound|this is way too loud|lower it a bit|tone it down
awaaz thodi kam karo|volume down karo|thoda dheere karo|aawaz kam kar do yaar""",
    "mute": "mute everything|shut the sound off|make it silent|go silent|mute the speakers|put it on mute|audio off|awaaz bilkul band karo|speaker band karo",
    "scroll down": "scroll down a little bit|down|go lower|show me more|scroll down some|a bit further down|keep going down|thoda aur neeche|aur neeche karo",
    "scroll up": "scroll up a little bit|up|go higher|scroll up some|a bit further up|thoda aur upar|aur upar karo|scroll back up a bit",
    "scroll to top": "take me back to the top|go all the way to the top|scroll right to the top|head to the top|jump back up to the top|shuru mein jao|page ke upar jao",
    "go back": "go to the page before|one page back|take me to the previous page|back up a page|go back to where i was|back page|peeche chalo|ek page peeche jao",
    "reload": "give it a refresh|do a refresh|reload it please|refresh once|refresh the website|refresh my page|ek baar refresh karo|page ko refresh karo|reload maro",
    "search the web": """
hit google for best laptops|google up best laptops|find me best laptops on google|look for best laptops on google|google it best laptops|throw best laptops into google
google mein best laptops dhundo|best laptops google pe dekho|ask google about best laptops""",
    "play on YouTube": """
throw on tum hi ho on youtube|could you put tum hi ho on youtube|let's hear tum hi ho on youtube|get tum hi ho playing on youtube|youtube tum hi ho
tum hi ho laga do youtube pe|youtube kholo aur tum hi ho chalao|play me tum hi ho on youtube|play that song tum hi ho on youtube""",
    "screenshot": "take a quick screenshot|screenshot the page|shoot a screenshot|i need a screenshot|do a screen grab|screenshot maaro|screenshot kheencho|capture what's on screen",
    "pause": "pause that song|hit the pause button|pause for a second|pause what's playing|stop the playback|gaana band karo|thoda roko|video rok do",
    "resume": "continue the video|un-pause it|let it play|carry on with the video|play again|gaana chalu karo|video wapas chalao|resume the show",
}
FRESH_NOTHING = """
i really need to close the gap this quarter|he told her to mute the call|open the door please|close the door|close the window it's cold|turn on the fan|pankha band karo|light band karo|darwaza kholo
the tab came to forty dollars|put it on my tab|back up your files regularly she said|don't open that|no don't close it|we could play it by ear|i need a break|kill the lights
netflix and chill|did you mute him|what does pause mean|she paused for a moment|let's open with a joke|the volume is out of print|let it go|keep going down that road and see
khana kab banega|tum kab aaoge|sab log chale gaye|usko bolo ki aa jaye|quit it you two|play nice|run along|start the car|switch off the gas|i want the red one|get me the salt"""


# Round 2, written after concepts.py was.
FRESH2 = {
    "close this tab": """
yeet this tab|scrap this tab|okay this tab is done close it|bas ye tab band kar|close up this tab|get this tab out of here|close the tab that I'm looking at right now|i want this tab gone
kindly close the present tab|isko band karo ye tab|would you mind closing this tab|closing this tab please""",
    "new tab": "gimme a new tab|let's get a new tab going|naya wala tab kholo|open one new tab|a new tab please|new tab chahiye|start with a new tab|tab new|could I please get another tab|fresh tab",
    "reopen closed tab": "wait I need that tab back|bring back what I closed|open back up the last tab I closed|galti se tab band ho gaya wapas kholo|un-close that tab|get my tab back|i want the closed tab back|the last tab i closed please",
    "switch to named tab": """
i need to see the quarterly plan tab|pull the quarterly plan tab up|let's look at the quarterly plan tab|navigate to the quarterly plan tab|quarterly plan tab kholo na
swap to the quarterly plan tab|can we go to the quarterly plan tab|mujhe quarterly plan wala tab dikhao""",
    "close named tab": "axe the youtube tab|close out youtube tab|shut that youtube tab|youtube wali tab ko band kar do|take down the youtube tab|we don't need the youtube tab|would you close the youtube tab|close youtube's tab",
    "next tab": "tab forward|onto the next tab|advance one tab|cycle to the next tab|right tab|next tab over please|ek tab aage|aage wala tab|switch over to the next tab",
    "previous tab": "tab backward|return to the previous tab|the tab i was on before|cycle back a tab|ek tab peeche|peeche wala tab|last tab i was on|one tab to the left",
    "open installed app": """
yo open calculator|gimme the calculator|calculator please open|pop open the calculator|let's use calculator|get calculator running|calculator kholo na yaar|calculator ko open karo
kindly open calculator|would you open the calculator|opening calculator|turn on the calculator""",
    "open a service that is not installed": """
hop on netflix|get netflix going|let's do netflix|can you pull netflix up|open netflix for the kids|netflix khol na|netflix pe le chalo|would you launch netflix
bring me to netflix|i'm in the mood for netflix""",
    "quit named app": "spotify should be closed|i don't want spotify running|quit out spotify|take spotify off|spotify ko quit kar do|would you quit spotify|stop running spotify|close my spotify|spotify band kar na",
    "quit this app": "i'm done with this app|close this whole app|get me out of this app|app ko band kar do|would you quit this app|ye wala app band karo|finish this app",
    "minimize": "minimize this for me|would you minimize this window|send it down to the dock|minimize kar na|chhota kar do isko|make the window small|window chhoti karo",
    "hide app": "hide this window from the screen|would you hide this app|hide this from view|get this app out of my way|ye window hide karo|isko chhupa",
    "full screen": "take it full screen|full screen please|i want this in full screen|expand this window|make this bigger|poora screen kar do|would you make this full screen|full screen pe karo",
    "volume up": "bring the volume up|a touch louder|i need it louder|volume up please|volume zyada karo|up the volume|thodi awaaz badha do|would you turn it up|sound ko badhao|increase volume a little",
    "volume down": "bring it down a little|a touch quieter|soften the sound|knock the volume down|volume thoda kam karo na|would you turn it down|my ears hurt turn it down|make it less loud|sound ko kam karo",
    "mute": "mute please|would you mute it|cut the audio|no more sound|kill the audio|sound off|awaaz bandh kar do|mute my laptop|mute the music",
    "scroll down": "scroll on down|further down|let's go down|carry on scrolling|down a bit|would you scroll down|page ko neeche karo|aur scroll karo|scroll down two times",
    "scroll up": "scroll on up|further up|let's go up|up a bit|would you scroll up|page ko upar karo|thoda upar karo|move the page up",
    "scroll to top": "up to the top|zoom to the top|return to the top|bring me to the top|scroll up all the way|page ki shuruaat mein jao|start of the page",
    "go back": "go back once|back one|back to the previous page|go backwards|ek baar peeche jao|would you go back|take it back a page|wapas chalo",
    "reload": "refresh that page|would you refresh this|reload once more|page refresh|try loading it again|refresh maar do|this page needs a refresh|reload the website",
    "search the web": "would you google best laptops|check google for best laptops|google search for best laptops|run best laptops through google|google mein dhundo best laptops|best laptops ke liye google karo|i want to google best laptops",
    "play on YouTube": "would you play tum hi ho on youtube|youtube mein tum hi ho lagao|start playing tum hi ho on youtube|tum hi ho youtube pe chala do|i'd like tum hi ho on youtube|open tum hi ho on youtube|stream tum hi ho on youtube",
    "screenshot": "screenshot now|would you take a screenshot|screen shot le lo|get me a screenshot|take a snapshot of the screen|screenshot this page|ss lo|save the screen",
    "pause": "pause for now|would you pause it|hold on pause the video|video ko pause karo|music band karo|pause the movie|stop this song|gaana rok do",
    "resume": "resume it|would you resume the video|go on playing|start the video again|video ko play karo|play it again|keep it playing|chalu karo video",
}
FRESH_NOTHING2 = """
i'm close to finishing|she opened a bakery|tab pani pi lena|main kal wapas aaunga|kal band rahega office|he plays guitar|play with the kids outside|the band played all night|band baaja baaraat|the new kid on the block
turn left at the corner|go right ahead|the next train is late|last year was hard|send it back to them|give it back to him|pick up the phone|look up at the sky|scroll of truth meme|the page boy haircut
notes from the meeting were good|volume two of the series|sound advice my friend|that sounds good|loud and clear|we muted the group|open a bank account|open a savings account|new year new me|close friends only
mera phone kahan hai|chai bana do|gaadi chala raha hoon|ghar jao|upar wale room mein hai|neeche dekh ke chalo|full marks|screen time is up|hide the presents before they come|big if true|top of the morning"""


# Round 3, written after round 2 had been used to widen the vocabulary.
FRESH3 = {
    "close this tab": "shut it down, this tab|we're finished with this tab|this tab needs to go|wrap up this tab|tab ko hata do|chalo ye tab band karte hain|close the tab right here|that's enough of this tab",
    "new tab": "how about a new tab|open up another tab for me|add another tab|ek aur naya tab|fire up a new tab|naya tab banao|throw open a new tab",
    "reopen closed tab": "that tab, open it back up|i shouldn't have closed that tab|can you get back the tab I closed|pull back the closed tab|jo tab abhi band kiya wapas khol do|reverse the tab close",
    "switch to named tab": "over to the quarterly plan tab please|check the quarterly plan tab|display the quarterly plan tab|quarterly plan tab khol do|let's go back to the quarterly plan tab|surface the quarterly plan tab",
    "close named tab": "shut youtube tab please|youtube tab close kar dena|lose the youtube tab|could you kill the tab with youtube|get the youtube tab closed|youtube tab, close it",
    "next tab": "give me the next tab|proceed to the next tab|the following tab|shift one tab right|next tab dikhao na|swipe to the next tab",
    "previous tab": "give me the previous tab|shift one tab left|tab before this one|pichla tab dikhao na|swipe to the previous tab|step back one tab",
    "open installed app": "summon the calculator|calculator app please|start calculator for me|calculator chala do|i could use the calculator|where's the calculator|hey can you get calculator up|open calculator quickly",
    "open a service that is not installed": "switch over to netflix|throw on netflix|netflix on|open my netflix|netflix lagao yaar|jump into netflix|load netflix up|visit netflix",
    "quit named app": "make spotify go away|spotify can be closed now|force spotify to close|end spotify now|spotify ko band kar dena|be done with spotify|spotify quit",
    "quit this app": "shut this program|kill the current app|close whatever app this is|is app se bahar niklo|app close kar do|close the application",
    "minimize": "minimize the current app|drop this window down|get this window down|isko neeche kar do dock mein|minimize now|shrink this down",
    "hide app": "hide the application|can you make this go away|hide it for now|isko hide kar do|hide everything about this app",
    "full screen": "put it on full screen|let's go full screen|stretch this to full screen|full screen kar dena|show it full screen|make the window fill the screen",
    "volume up": "raise the sound|make the music louder|i want it louder|volume upar karo|get the volume up|sound thoda tez karo|turn the music up",
    "volume down": "drop the volume|make the music quieter|i want it quieter|volume neeche karo|get the volume down|turn the music down|awaaz halki karo",
    "mute": "silence please|mute all sound|turn the audio off|sound mute karo|get rid of the sound|mute the computer please",
    "scroll down": "roll down|scroll down please a little|slide down the page|page neeche|a little lower|keep scrolling down|scroll downwards",
    "scroll up": "roll up|slide up the page|page upar|a little higher|keep scrolling up|scroll upwards",
    "scroll to top": "go to the very top|scroll to the beginning|take me up to the top|back up to the top|top pe jao",
    "go back": "last page please|step back a page|let's go back|back back|return to the page before|wapas le chalo",
    "reload": "refresh this for me|reload that|refresh the thing|give the page a refresh|page dobara load karo|hit reload",
    "search the web": "look best laptops up on google|google best laptops for me|get google to search best laptops|see what google says about best laptops|google pe dhundo best laptops",
    "play on YouTube": "queue up tum hi ho on youtube|play tum hi ho off youtube|find and play tum hi ho on youtube|youtube pe tum hi ho sunao|on youtube play tum hi ho",
    "screenshot": "grab the screen|take a shot of the screen|screenshot of this|screen capture please|ek ss le lo",
    "pause": "pause the clip|hit pause on this|video roko na|pause the player|can we pause this",
    "resume": "unpause the music|play on|keep the video going|video aage chalao|resume playing it",
}
FRESH_NOTHING3 = """
my sister closed her shop|the tab key is sticky|he gave me a new tablet|back to the topic at hand|what a loud party|turn the page over|we go up to the mountains every year|scroll down the list and you will find my name he said
i like youtube|netflix is expensive|spotify wrapped was fun|i was watching netflix last night|have you seen the new show on netflix|calculator use karna mana hai exam mein|we need a bigger screen for the office
so then i said no way|let me think|give me a second|hold on|one more thing|that was close|are we done here|i want to go back to india|take me home|it is up to you|get down from there|sit down|stand up straight|shut up dude
awaaz aa rahi hai kya|volume kitna hai is bottle ka|khana band karo aur padho|tv band karo|gaana accha hai|paani lao|jaldi karo late ho raha hai|thoda aur chawal dena|usko wapas bulao"""


WRAPS = ("skyfall, {}", "hey skyfall {} please", "um, {} now", "okay {}", "could you {}", "{} for me", "uh can you please {}", "{}, thanks")


def spoken(phrase: str, i: int) -> str:
    """`phrase` with one of the fillers people add."""
    return WRAPS[i % len(WRAPS)].format(phrase)
