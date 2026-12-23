# Decisions

Choices made without asking, and why. Newest first. Each can be reversed on its own.

| Date | Decision | Why |
|---|---|---|
| 2026-12-23 | “Open Photoshop and close this tab” closes the tab first, then opens. Replaces “is not run as two quick commands”. | You asked for it, and in that order “this tab” is still the one you meant. |
| 2026-12-23 | Live waits 1.3 s of silence, 2.6 s after an unfinished sentence, and takes requests up to two minutes. Complete short commands still end after 0.4 s. | Requests were cut at every breath and thrown away after 15 s. |
| 2026-12-23 | A GitHub tab is recognised by the shape of its title, and closed only once its address or title confirms it. | GitHub pages do not say “GitHub” in their title. |
| 2026-12-23 | The invisible window macOS’s Screenshot tool leaves behind is ignored; every other app’s window above still holds pictures back. | It hid every button from the model. Only Apple’s exact program is exempt, so password hiding stays as strict. |
| 2026-12-23 | Logo and colours: a champagne-gold pointer with mouse ears on ink. No face, no crown. | You asked for premium; the first drawing looked like a sticker. |
| 2026-12-23 | A new copy of Bossmouse removes the old copy’s Screen Recording and Accessibility entries once, if macOS refuses it. It does not turn anything on. | The old switch looked on and did nothing. Removing it needs no password; turning it on stays yours. |
| 2026-12-23 | “Hey Bossmouse” is removed, in the app and the planner. | You asked for it. |
| 2026-12-23 | Bossmouse does not click macOS’s own permission questions or switches for itself. Chrome is controlled through Accessibility instead. | Those questions exist so that only a person can answer them; an app that answers its own is what malware does. This way Chrome needs no answer. |
| 2026-12-23 | A result that should be visible but was not seen is reported as “I can’t see that it worked”. Replaces “unsure counts as done” for uploads, edits, files and messages. | You were told something was uploaded when it was not. It costs one or two more model requests for such a task. |
| 2026-12-23 | “No is not an answer” ends at passwords, sign-ins, CAPTCHAs, paywalls, permissions and safety refusals, and after four other ways. | Going around those would harm you. A task that never stops would use up your free key. |
| 2026-12-23 | Learning from your actions is part of Memory and Learning, which are on by default. Only names of controls and ⌘ or ⌃ shortcuts are taken. | You asked for it. Typed text would include passwords and private messages. |
| 2026-12-23 | Requests are now kept on disk for 30 days. Replaces “in memory only”. What was read from the screen is not kept. | You asked that it remembers earlier work. Turning Memory off or clearing it deletes them. |
| 2026-12-23 | Several moments go into one image, instead of more images or more keys. | It keeps to Google’s limit of one image a second. The large picture stays on top, because small pictures cannot be read or clicked. |
| 2026-12-23 | “Close my tab” asks for Live only when the tab cannot be identified. | The tab in front is known without a camera. Asking every time would be slower. |
| 2026-12-23 | Tasks during Live get the earlier moments as one picture, not a video file. | It works with every model that sees pictures, and one second between frames is Google’s own limit. |
| 2026-12-23 | Computer use, allowed once in setup, is the only approval. Sending, posting, paying, deleting and force quitting no longer ask. | You asked for it twice after the first Mac test. It replaces the two older rows about confirmation and force quit. Passwords stay out, and Settings can turn asking back on. |
| 2026-12-23 | Bossmouse learns apps only from a fixed list of official help sites, not from search results. | Text from any website could carry instructions. Search engines also ignored the filter for official sites. |
| 2026-12-23 | It saves the whole list of help pages but reads only the pages a task needs. | All of Photoshop’s help does not fit in one model request, and a free key could not pay for it. |
| 2026-12-23 | Live acts on “print this” without “Bossmouse”, but not on “pay my electricity bill”. | People say the second one to each other, and it costs money. |
| 2026-12-23 | Checking “done” costs up to two extra model requests per longer task, none for short ones. | A false “done” is worse than a few seconds. Without an OpenAI key nothing looked at the result before. |
| 2026-12-23 | The talk shortcut stays fixed at ⌃⌥K. | Settings shows it as fixed, so this looks intended. |
| 2026-12-23 | A plan written ahead may name controls and press keys, but not click at coordinates. | The model has not seen the new screen. If the control does not appear, the rest is dropped. |
| 2026-12-23 | A planned link with a query to a site you did not name asks first. Google, YouTube, Amazon and a few others are exempt. | Opening such a link is enough to leak what is on the screen. |
| 2026-12-23 | The Mac app build and the Swift tests share one job at GitHub. | Runs were cancelled several times for lack of Apple silicon machines; one is easier to get than two. Intel Macs were tried: SwiftUI drawing crashes there without a graphics chip. |
| 2026-12-23 | Posting always asks first, also when you said “upload”. | A public post cannot be fully taken back. |
| 2026-12-23 | Created your cloud environment “skyfall”, which allows Google News, Bing and Yahoo Finance. | Needed to test research on the live web. The approval went through. |
| 2026-12-23 | Mac tests run one at a time. | 786 at once starved each other: tests timed out that wait for the main thread. None is skipped. |
| 2026-12-23 | Two older tests were changed: one because “close this tab” now works in Photoshop, one because “switch to Safari” no longer needs the planner. | You asked for the new behavior. |
| 2026-12-23 | The last 20 messages are kept for an hour, in memory only. | You asked for 10 to 20. Older turns cost time and rarely matter. |
| 2026-12-23 | “It” becomes the app only when nothing else in the request could be meant. | “Make a folder and put the file in it” is about the folder. |
| 2026-12-23 | With Computer use allowed, Background clicks move your real pointer and apps opened by a task come to the front. Replaces “Opens by the planner stay behind”. | A click that does nothing is worse than a pointer that moves. Turn Computer use off to get the old way. |
| 2026-12-23 | A short task that visibly changed the screen counts as a success for learning, until you say “that didn’t work”. | The offline checker cannot see, so otherwise nothing is ever learned with only a Gemini key. |
| 2026-12-23 | No “Did you mean…?” question for speech that almost matches a command. | Tried and measured: it would have rescued 4 of 82 misses and interrupted ordinary talk 3 times. |
| 2026-12-23 | Games are played move by move from a new picture each time. No claim about fast games. | One look takes a second or more with a free key. Bossmouse says when a game is too fast. |
| 2026-12-23 | Research shows a number only when a cited source contains it, and never claims high confidence about a share price. | A made-up figure about money is the worst failure here. |
| 2026-12-23 | Research reads the web in the background and does not open pages in Chrome. | It is faster and does not take over your browser. The report links its sources. |
| 2026-12-23 | “Open X” said by you brings X to the front, also in Background mode. Opens by the planner stay behind. | You asked to see it. |
| 2026-12-23 | Deleting words with files, mail, photos and the like never count as “close”. | The matcher once read “delete the selected file” as “close this tab”. The old tests caught it. |
| 2026-12-23 | A question waits up to 75 s for a rate limit and says so once. | Free keys allow few requests per minute. Before, the question was refused and forgotten. |
| 2026-12-22 | “Close this tab” sends Cmd+W in every app but Chrome, where the exact tab is closed. | You asked for it to work in Photoshop. The app asks about unsaved work, as it does for you. |
| 2026-12-22 | Force quit always asks first. No setting turns that off. | Unsaved work is lost. |
| 2026-12-22 | A new wording is used after it worked once; for closing and quitting, twice. “No, not that” forgets it. | A wrong guess costs most when it closes something. |
| 2026-12-22 | Speech that is not understood and does not start with “Bossmouse” starts nothing and goes to no planner. With cloud speech, the sound itself does go to the speech service (changed 2026-12-23). | The microphone hears other people. |
| 2026-12-22 | No extra model call checks whether a finished task really is finished. | It would double the requests of a free key. The screen check on the Mac stays. |
| 2026-12-22 | No stored passwords, no sending, buying or trading without confirmation. | “No restrictions” is taken to mean abilities, not removing the question before something that cannot be undone. |
| 2026-12-22 | No paid services, accounts or cloud were set up. | They need your name and money. |
| 2026-12-23 | Cloud speech (gemini-transcribe-1, your Gemini key) is recommended; Parakeet is the only download offered. Google is asked not to store recordings. | You asked for accuracy without a download. On Google’s free plan, Google may use what is sent to improve its products. |
| 2026-12-23 | Its “smart” mode is off; fillers and repeats are removed on the Mac. | It also obeys spoken edits: “make it shorter” would change your words instead of reaching Bossmouse. |
| 2026-12-23 | Websites open behind the app you are using; videos and “show me” come to the front. | Full-screen Chrome swiped your screen away. |
| 2026-12-23 | Research reads pages directly instead of opening tabs. | It is quicker, and leaves nothing to close. |
| 2026-12-23 | Clicks go to one window through macOS calls that are not public (method from Cua Driver, MIT). Replaces “Background clicks move your real pointer”. | It took your Mac over. The old way can be turned on with the hidden setting `usesRealMouse`. A macOS update can break these calls; then the public way is used. |
| 2026-12-23 | One model call reads every request that is not a plain command; one more looks at the screen after a press. Replaces “No extra model call checks whether a finished task really is finished”. | It said “Clicked” when it had not. A free key runs out of requests sooner. |
| 2026-12-23 | “Close all the tabs” closes them without asking. | You said it plainly, and Chrome can reopen them. |
| 2026-12-24 | For a covered window, the list of controls is the evidence that a press worked, not the picture. | Chrome draws no new pictures there, so every press looked as if it had failed. |
| 2026-12-24 | A drop-down in a covered window is set with typed letters and never opened. (Method from Cua Driver, MIT.) | Opening it brings all of Chrome in front of your work. |
| 2026-12-24 | Nothing is taken out of OpenAI’s closed app. Parts come only from open projects whose licence allows it, with their notice. | The rest would be someone else’s code. |
