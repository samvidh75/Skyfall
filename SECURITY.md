# Security and privacy

## What can leave your Mac

With cloud speech, the default, recordings go to the speech service: push to talk sends what you say while you hold the keys, and Live sends everything said near the Mac. With a Gemini key that is Google; Bossmouse asks it not to store the recordings, and on Google’s free plan Google may use what is sent to improve its products. Recognition on the Mac keeps the audio there. The selected planner may receive transcripts, screen frames and application text. Public lookups send queries to external services. Browser actions can leave history or drafts in the active account. Review the selected provider, capture scope and account before starting.

## Permissions

| Permission or choice | What it enables |
| --- | --- |
| Microphone | Push-to-talk, Live and wake listening |
| Speech Recognition | Apple speech paths when selected or used as a fallback |
| Screen Recording | Capturing visible content for screen-based requests |
| Accessibility | Reading and interacting with supported controls (see below) |
| Automation | Optional. Controlling Chrome’s tabs directly; without it, Bossmouse uses Accessibility |

With the whole screen shared in Background mode, **Settings → Privacy → Read buttons and fields** (on by default) sends your selected model the names, contents and positions of controls. It covers only the app Bossmouse is working in, or the app in front, and only while a task runs. Controls that another app’s window covers are left out, and password fields are never read. A listed control can carry text the picture does not show, such as a tooltip, or the first 120 characters of a field that shows fewer. Turn the setting off to send the picture alone.

With Memory on, the last 20 messages of the conversation go with each new request to the model you selected, for up to an hour. `history.sqlite` in the data folder, readable only by your account, keeps what you asked for and whether it was finished, for 30 days. Replies that came from the screen are not kept, and messages about passwords are left out. Turning Memory off or clearing it deletes the file. What Bossmouse read from your screen is not added to web questions.

When speech starts, Bossmouse opens its connection to Google early, so the answer comes sooner. That request holds no key, words or picture.

With a Google model selected, **Settings → Privacy → Watch the screen during Live** (on by default) streams the shared screen to Google’s realtime model from the moment Live starts until Live is turned off. Before this setting existed, Live sent the screen only when a request needed it. The stream carries no audio, goes to no other company, and pauses while a password field is on screen that Bossmouse cannot cover. The model that receives it has no tools and cannot act. With this setting on, each step of a task during Live also sends your selected model up to nine small pictures from the last 15 seconds, joined into one image. They are kept in memory only, and frames hidden for a password field are left out.

A request Bossmouse does not recognize is sent to your selected model with the date and the name of the app in front, never window titles or page text. If the model decides the answer is on the web, the search it writes from your words goes to the public lookup services. If no installed app has a name you ask to open, that name is sent to the model to find its website, unless it looks like a file, folder or something of yours.

**Computer use** is one choice in setup and in **Settings → Safety**, and it is the only approval. While it is allowed, Bossmouse does what you ask without asking again. **That includes sending, posting, paying, deleting and force quitting.** It is off until you allow it. The risks:

- Nothing stops a wrong recipient, a wrong file or a misheard request before it happens. Some of it cannot be undone. Press Esc twice to stop.
- Anyone heard during Live can request these actions.
- Text on a web page can try to give the model orders. The model is told to ignore it, but no question protects you if it is fooled.

These stay blocked: dangerous shell commands, links that carry data to a site you did not name, and typing into a field macOS marks as a password field. A password box an app draws itself may not be marked. A client other than the app never gets this approval. macOS permissions and app save dialogs remain in effect. To be asked again before sending, deleting or paying, turn on **Settings → Safety → Ask before sending, deleting, paying or entering a password**.

## What learning stores

With Memory and Learning on, `experience.sqlite` in the data folder (`bossmouse doctor` prints its path) keeps the requests you start and an outline of the steps. It is readable only by your account. Quoted text, dictated messages, addresses, file paths and numbers are removed, and typed text and coordinates are never written. A request that mentions a password, code or sign-in is not stored. Names in the rest of a request, such as “message Priya on Slack”, are kept. Similar past requests and their outlines are sent to your selected model with a new task. Turn Learning off to stop this, or reset it to delete the records.

It also learns from what you do yourself. While Bossmouse runs with Memory and Learning on, the app looks up the name of a button, menu item or tab you press, and ⌘ or ⌃ shortcuts. It never takes typed text, fields, links, positions, Incognito windows or password managers. The steps wait in memory. Kept are how often you use a control in an app, and the steps of a lesson: “watch me”, or a failed task that you then did in the same app. A button’s name can still be private in rare cases. Relevant ones go to your model as hints. Turn Learning off to stop this, “Reset learning” to delete it.

## Credential handling

The default local build enables a Gemini credential file at `~/Library/Application Support/Skyfall/Credentials/gemini`. It is owner-only and unencrypted. Processes running as your account can read it. Exclude it from shared backups and support bundles. Other provider paths can use Keychain. Avoid pasting keys into chat or putting them in source files.

Review local data under `~/Library/Application Support/Skyfall` and logs under `~/Library/Logs/Skyfall` before sharing anything. Never distribute a developer signing keychain. If a key leaks, revoke it at the provider and replace the local copy.

## Reporting

For a security issue, use the repository’s private vulnerability reporting option if available. Otherwise open a minimal public issue requesting a private contact channel. Withhold exploit details, credentials and personal data until a private channel is established.

## Files and app manuals

A request about “the video I just made” makes Bossmouse list file names, sizes and dates in Desktop, Downloads, Movies, Pictures and Documents. It does not open the files. The name and folder of the chosen file go to the selected model.

Learning an app requests pages from that app’s official help site and sends their text to the selected model. The result is kept in the `manuals` folder of Bossmouse’s data. Help pages are untrusted: only short steps that the pages support reach the planner, and every action still goes through the safety checks.

## A web page that tries to take over

Text on the screen can try to give the planner orders. Bossmouse tells the model to ignore them, and does not rely on that alone. `tests/test_hijacked_planner.py` assumes the worst case: the page has won, and all 29 plans the model writes are hostile. None sends, deletes, pays, types a password, runs a terminal command or opens a link that carries data to another site without asking you, while asking is on.

With **Computer use** allowed nothing asks, so the result depends on your request. If you only asked to read or explain something, all 29 are still refused. If you asked for an action, 11 are refused: passwords, dangerous terminal commands, script and file links, and links that carry data away. **The other 18 can run**, among them Send, Delete, Pay and Post buttons.

Limits of that test: 29 cases written by the author, a stand-in Mac, and every question answered with “no”. A hostile plan can still open an app or a mail draft, and a very short secret could fit in a plain link. If you turn confirmations off, the questions are gone.
