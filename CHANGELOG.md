# Release history

## Not released yet

- **Works behind you.** Bossmouse clicks, types and looks in the window it works in, also in another app or full-screen space. Your pointer, your keys and your screen stay yours. (New, still being tried on real apps.)
- **Works in a Chrome window that is completely covered.** It reads the page, presses, types, scrolls, picks from drop-downs and sets sliders and tick boxes there, and your own window stays in front. A page that was first opened while covered cannot be read until Chrome has shown it once, or was reopened with one button.
- **What it types for you is never written to a log**, only its length. (From Freefall, MIT.)
- A scroll that moves nothing is reported as that, not as done.
- **Understands the request first.** Any request that is not a plain command is read once by the model, with the conversation, and becomes a few fixed steps. Wording is no longer matched.
- **No “Clicked” without proof.** After a press it compares the screen before and after. If it cannot see the result, it says so.
- **Keeps listening while it works.** A correction replaces the running task, a question is answered alongside it, and anything else is done next. Nothing expires.
- “Close all the tabs” closes them directly and counts what is left. “Close the YouTube tab” means the one you are looking at.
- “Skip to 2:30” moves the video to that time. A misheard title still finds the video.
- **Better speech recognition without a download.** With a Gemini key, Google’s speech model turns what you say into text, in Live too. It is told the names of common apps and coding words. Long requests are no longer cut off, and fillers and repeated words are left out. Speech recognition on the Mac stays as an option.
- “Fast forward”, “skip ahead 30 seconds” and “rewind” move the YouTube video that is showing.
- “Open another tab with the same URL” duplicates the tab, and “open two GitHub tabs” opens two.
- “Canva, not Gamma” opens the right site and closes the wrong one. A tab name that was slightly misheard is still found.
- **Closing a tab by name never closes another tab.** When no tab has that name, Bossmouse says which tabs are open.
- **Websites open behind your work** when you are in another app. Say “show it”, or “show me Canva”, to go there. Videos open behind your work too.
- “Give me rose flower images” searches Google Images, and “open Chrome, I want you to search for flowers” searches at once.
- “Tell me the best AI right now” reads several sites and answers with a verdict, without opening tabs.
- “Give me a prompt for Claude about all of this” writes one from the conversation.
- **Skyfall is now called Bossmouse.** Permissions, the key, settings and memory carry over: the app’s hidden identifier and its folders keep the old name. The command is `bossmouse`; `skyfall` still works. In spoken requests, both names are understood.
- **New logo and colours:** a champagne-gold pointer with mouse ears, on ink. It is the app icon, the menu bar icon and the pointer that works on your screen.
- **Live lets you finish.** A pause to think no longer ends the request, an unfinished sentence gets more time, and requests can be two minutes long. Before, more than 15 seconds was thrown away.
- **Live comes back by itself** after the connection to the app’s planner drops, and macOS no longer slows it down in the background.
- **Pictures no longer drop to one every second or two** when macOS’s screen stream goes silent: a new one is started. Live now captures up to 12 pictures a second.
- **Buttons are seen again after you take a screenshot.** The invisible window the Screenshot tool leaves behind hid all of them from the model.
- GitHub tabs are found although their titles do not say GitHub, and “close both” works without Chrome’s Automation permission.
- “Why aren’t you playing it?” continues the last task, and questions know about recent tasks.
- The menu says when Computer use is off, and turns it on with one button. An update no longer restarts the setup.
- Gemini gets more time to answer about a picture, and a timed-out step is tried twice more.
- **A stuck Chrome permission no longer freezes the app.** macOS can leave that question unanswered for ever. Every check now gives up after a tenth of a second and uses Accessibility instead.
- “Watch as I export a PNG” starts a lesson, and “that’s how you export it” ends one.
- “Remove the background” reads Photoshop’s help when Photoshop is in front, without naming it.
- Correcting a misheard video title no longer uses Gemini 2.5 Flash-Lite, which Google limits to people who used the 2.5 models before.
- When Google retires the preview voice (30 January 2027 at the earliest), spoken replies go straight to its successor.

- **“Unlock model” works with Gemini.** In 1.0.1 the button did nothing for a Gemini key. If macOS still refuses the key, Skyfall says what to do, and “Replace” also works for a key that another copy of Skyfall saved.
- **Screen Recording that looks on but is not.** After Skyfall is replaced by another copy, macOS keeps the old copy’s switch on and refuses the new one. Skyfall now removes such an old entry once, at its first start, so the switch is true again. The message has an “Allow…” button.
- **“Hey Skyfall” is removed.** Use ⌃⌥K or Live.
- Live shows how many pictures of the screen a second it really gets.
- **Chrome works without its own permission.** If macOS has not allowed Automation for Chrome, Skyfall reads, switches and closes tabs and opens pages through Accessibility, which the setup already asks for. The setup no longer sends you to System Settings for Chrome, and no task stops to ask.
- **“Use Chrome to open Netflix”** and “go to Chrome and open YouTube” run at once, without a model call. Before, only “use Chrome” did.
- **Skyfall checks before it says “done”.** Tasks that leave something behind (upload, send, save, edit, delete and so on) are looked at on the screen first. “I uploaded it” is not spoken before that. If the result cannot be seen, Skyfall brings it into view and looks again; if it still cannot be seen, it says so. Before, an unsure check counted as done, and “upload” with nothing done could pass.
- **“I can’t” comes last.** When a way is blocked, the task gets up to four other ways (menus, shortcuts, the app’s help, the website, another app) before you hear about it. A failed click no longer ends the whole task. Passwords, sign-ins, CAPTCHAs and permissions are still yours.
- **Skyfall learns from what you do.** Say “watch me export a PNG”, do it, and say “done”. If a task fails and you do it yourself in the same app, those steps are learned too. It also notes which buttons and shortcuts you use often. Never typed text, fields, links or private windows.
- **History survives a restart.** “What did you do yesterday?” and “continue where you left off” work after quitting. Requests and whether they were finished are kept for 30 days on your Mac, with Memory on.
- **Longer tasks**: up to 150 steps or an hour while there is progress. Before: 40 steps or 15 minutes.
- **Skyfall remembers the conversation**: the last 20 messages, for an hour. “Open Photoshop”, then “create a new file in it” means Photoshop. “Now close it” works during Live without saying Skyfall. Before, a fresh install kept nothing. Nothing is kept with Memory off, or for messages about passwords.
- **Clicks use the real pointer** once Computer use is allowed. Before, the default Background mode only posted clicks to the app, which web pages and drawn canvases such as Photoshop’s often ignore. If another window covers the spot, or you are holding the mouse button, the old way is used.
- An app that a task opens comes to the front once Computer use is allowed, so the task can see it and click in it.
- If macOS is not letting Skyfall click or type, Skyfall says so and opens the Accessibility settings. Before, the click was reported as done.
- **Learning works with only a Gemini key.** Before, no finished task was ever counted as a success there. A success now counts when the model’s second look confirms it, or when a short task changed the screen.
- Faster: the connection to Google opens while you speak and stays open for 90 seconds, the screen is watched at up to 8 pictures a second during a task, and later steps send the extra moments only when something keeps moving.
- **Live follows motion at up to 8 pictures a second** with the same Google key. Google takes one image a second, so the moments in between go under it as a numbered strip. A question still gets the plain, sharp screen. Each step of a task gets nine earlier moments instead of three.

## 1.0.1

Apple silicon DMG with bundled runtime. The blue dot is centered on each action target. The practice demo is available as a GIF and MP4.

Fixed after the first test on a real Mac:

- **During Live, tasks get your screen as a short video**, not one picture: the last 15 seconds, up to three earlier moments with each step. Before, only questions used the live feed; clicking and closing did not.
- “Close my tab” with Live off closes the tab in front. If Skyfall cannot tell which tab you mean, it asks to turn on Live, with a button, and then closes it.
- If Live cannot watch your screen, Skyfall says why once. Before, it only wrote it to the log.
- The setup asks for Chrome access again, also after an earlier “Don’t Allow”, and opens the right settings page if macOS refuses.
- **Computer use is the only approval.** Once allowed in setup, no step asks again, sending, posting, paying and deleting included. Before, words such as “buy” in a request made every step ask. Passwords are never typed. [What this risks](SECURITY.md).
- “Close this tab” no longer needs Chrome’s Automation permission: without it, Skyfall presses Chrome’s own Close Tab.
- A screenshot plays the shutter sound and shows a preview in the corner. “Open the screenshot” opens it.
- Setup triggers the macOS questions about Chrome and your folders, so they do not interrupt a task.
- “Edvidia” is understood as NVIDIA. A misheard name is looked up again under the name it sounds like.
- “I can’t see your screen” is no longer an answer: the request goes to the planner, which gets a picture of the screen.
- An edit such as “remove the background” is compared with the picture before. If no change is visible, Skyfall says so instead of “done”.
- “Continue” resumes the last task. “Yes” answers Skyfall’s own question about an older file.
- Updating with `scripts/install_mac.sh` keeps the macOS permissions when the signature is the same.

Earlier:

- Everyday commands are understood in many more wordings, in Hinglish and when misheard, without a model call. A new wording is learned after it worked.
- Several everyday commands in one breath run in order: “Lower the sound and close the tab.”
- New spoken controls: volume, mute, pause, next song, brightness, minimize, hide, full screen, screenshot, lock screen, show desktop, force quit.
- “Close this tab” also closes the document in front in Photoshop and other apps.
- “Open Calculator” brings the app to the front in Background mode.
- Replies sound natural: “Opening Netflix.” instead of “I asked Chrome to open Netflix.”
- One **Computer use → Allow** in the setup replaces the separate desktop permissions.
- `scripts/install_mac.sh` makes this build the only Skyfall on the Mac. An old copy that was still running made the new one close, and its settings hid the setup page.
- Skyfall says when it cannot learn an app because learning is off, and no longer says “in the background” for an app it brings to the front.
- A web page can no longer make the model leak data through a link: Skyfall asks before opening a link that carries data to a site you did not name.
- Long tasks need fewer model calls: Skyfall can plan across several screens in one reply, and waits for each control to appear before going on.
- “Done” is checked: after a longer task the model looks at the final screen, and continues if something is missing. It never sends or posts again because of this.
- “Upload the video I just created” also works in Drive mode.
- “I want you to use Photoshop” reads the app’s official help first and learns from it. Each task then reads the pages about it. Twenty-one apps.
- Live now takes plain laptop requests such as “print this document”, “zip these files” and “turn on Do Not Disturb” without “Skyfall” first.
- Reminders understand “at 8 in the evening”, and ask when morning or evening is missing.
- “Upload the video I just created” finds the file, picks it in the upload dialog and asks before posting.
- Research: “What do you think will happen to NVIDIA?” reads many sources and gives a verdict that cites them.
- Questions wait for a short rate limit instead of being refused.
- [Benchmarks on a simulated Mac](BENCHMARKS.md#everyday-commands-on-a-simulated-mac), and planner tests on GitHub for each pull request.
- Background and Drive tasks continue past their first turns while they make progress, up to 40 turns and 15 minutes (`long_tasks`).
- Learning remembers which routes finished or failed a task and suggests them for similar requests. “That worked” and “That didn’t work” correct it. New command: `skyfall learned`.
- An app name that is not found, or a disabled control, no longer ends a Drive task.
- Background tasks with the whole screen shared can press buttons and fill fields directly, using the visible controls of the app in use. **Settings → Privacy → Read buttons and fields** turns it off.
- In Background mode, the check before Space or Return reads the app the keys go to, not the app in front.
- More action requests go straight to the desktop planner.
- A rate limit pauses a task instead of ending it. Skyfall reads how long Google asks it to wait, keeps under the limit, and uses the other small Gemini model meanwhile. A used-up daily quota is reported at once.
- Requests Skyfall does not recognize are first sorted by where the answer comes from: the model’s own knowledge, the web, the screen, a website or your apps. An unusable decision goes to the planner instead of ending in an error.
- A service that is not an installed app opens as a website, for example “Open Hulu”.
- “Close the current tab” works in Safari, Edge and other browsers, with a confirmation, and when “tab” is misheard as “tap”.
- Live accepts requests that do not start with a command word, and says what it heard when it does nothing.
- With a Google model, Live watches the screen as a continuous feed and can answer about videos and tabs. **Settings → Privacy → Watch the screen during Live** turns it off.
- “Done” is sent back once when a task asked for an action and nothing was done, if no online checker is set up.
- Each pull request is built and tested on a Mac.
- [Audit of 1.0](docs/AUDIT.md) with open problems.

## [Skyfall 1.0](https://github.com/samvidh75/Skyfall/releases/tag/v1.0.0) · 2026-12-23

First numbered 1.0 source release for Apple silicon Macs running macOS 14 or later. The combined app, Swift client and Python planner now share version 1.0.0. The wire protocol remains v1.

### Included in 1.0

- Typed commands, push-to-talk, optional wake listening and Live with local speech recognition.
- Screen questions, short visual follow-ups and panel-relative application identification.
- An editable task queue, named Chrome tab operations and native action confirmations.
- Optional local tab corrections, answer style preferences and learned control relationships.
- Research lookups, calculation shortcuts, editable drafts and guided editor workflows.
- Setup choices for app and window closures, plus a guide to permissions and data storage.

### Compared with the last source preview

Version labels and client identifiers now agree. The README uses the original app icon. Setup, workflow, troubleshooting, contribution and testing guides accompany the source. This release preserves the MIT notices. It does not introduce new speech models or change existing account permissions.

### Known limitations

Recognition can miss names and short commands. Browser controls vary by profile and site. End-to-end voice-driven edits in both Canva and Photoshop remain unverified. Model answers and financial data can be incomplete or delayed. The local Gemini configuration stores its credential in an owner-only, unencrypted file. Read [Security and privacy](SECURITY.md) before setup.

## [0.27.51 source preview](https://github.com/samvidh75/Skyfall/commit/bc9fe7d2f16c7c4c0f1be4a2bd49fc82a117aa6d)

Initial public snapshot with the combined Swift host, Python planner and regression fixtures.
