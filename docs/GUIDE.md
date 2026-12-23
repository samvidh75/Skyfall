# Using Skyfall

## Choose how Skyfall works

| Mode | Behavior |
| --- | --- |
| Dry-run | Preview a plan without executing clicks. Your chosen provider may still receive screen context. |
| Background | Use app and browser controls. With Computer use allowed, clicks and drags move your real pointer and opened apps come to the front. Without it, your pointer stays free, but some web pages and canvases ignore the clicks. |
| Drive | Allow foreground clicks and typing when enabled. Keep the target visible and avoid typing during the action. |
| Guide | Ask for an explanation or visual guidance and perform the steps yourself. |

Use the menu bar icon or the default **Shift + Command + Space** shortcut to open the panel. Check Settings if another app uses that shortcut.

## Where an answer comes from

Commands Skyfall knows, such as closing a tab, run at once. For anything else, one short model call first decides where the answer or action comes from:

| Source | Example |
| --- | --- |
| What the model knows | “Write a haiku about rain” |
| The web | “Who won the match last night?” |
| Your screen | “Is this spelled right?” |
| A website | “Put on Netflix” |
| Your apps and files | “Add milk to my shopping list” |

If no installed app has the name you say, Skyfall opens the service’s website and tells you so. It only opens an address that matches the name you said. It asks a question when a missing choice would change the result.

During Live, a request can start with ordinary words such as “I need…” or “Is this…”. If Skyfall is not sure you were talking to it, it shows what it heard and does nothing. Start with “Skyfall” to be sure.

## Everyday commands in your own words

Closing and switching tabs, opening and quitting apps, scrolling, sound, windows and screenshots work without a model call, however you word them. English, Hinglish and common mishearings are understood.

| You can say | What happens |
| --- | --- |
| “Close this tab”, “ye tab band karo” | Closes the selected Chrome tab, or the document in front in Safari, Photoshop and other apps |
| “Put on Netflix” | Opens the app, or the website when there is no app |
| “Turn it up a bit”, “set the volume to 40” | Changes the sound |
| “Pause”, “next song” | Presses the media key. Pause and play are the same key, so “pause” can start music when nothing plays |
| “Minimize this”, “full screen”, “hide Spotify” | Changes the window |
| “Take a screenshot” | Saves it where your screenshots go. It is not sent anywhere |
| “Force quit Spotify” | Quits at once when Computer use is allowed. Unsaved work is lost |

Two to four of these in one breath run in order: “Lower the sound and close the tab”. If one fails, the rest is not done.

Deleting is never treated as closing: “Delete this file” goes to the planner. It asks first only when Computer use is not allowed.

If a wording is new, the model works out which command you mean. With Memory and Learning on, Skyfall remembers it once it worked, and the next time needs no model. Closing something has to work twice. Say “No, not that” right after a wrong action to forget the wording. “Reset learning” forgets all of them.

## Teach it an app

“I want you to use Photoshop” or “Learn Blender” makes Skyfall open the app’s official help site first. It saves the list of all help pages and learns the essentials. When you then ask for something, such as “Use Photoshop to remove the background”, it reads the pages about that task before it starts. It asks the site for pages only; your request is not sent there.

- It knows the help sites of Photoshop, Illustrator, Premiere Pro, After Effects, InDesign, Lightroom, Acrobat, iMovie, Final Cut Pro, Logic Pro, GarageBand, Keynote, Apple Pages, Apple Numbers, Blender, Figma, Canva, GIMP, Audacity, OBS and VS Code.
- A step is kept only if its menus and shortcuts are in the official pages.
- Learning needs Memory and Learning on. It uses one model request for the essentials and one for each new kind of task. “Reset learning” deletes what was learned.

## Files you just made

“Open Instagram and upload the video I just created” finds the newest video in Desktop, Downloads, Movies, Pictures or Documents and says its name. It works the same with “my latest screenshot”, “the PDF I just downloaded” or “the video called beach day”. If the newest one is more than two days old, Skyfall names it and asks whether to use it. Say “yes” or another name.

Sign in to the website yourself first. With Computer use allowed, Skyfall also presses the button that posts or sends. Otherwise it asks first. The file’s name and folder go to your model provider. Videos inside the Photos app are not found; export them first.

## Research

“What do you think will happen to NVIDIA?”, “Should I buy Tesla shares?” or “Research heat pumps versus gas boilers” starts a wider search. Skyfall reads up to 24 recent reports and pages, then gives a short verdict with a confidence. The full report has the reasons on both sides and numbered sources.

- A reason without a source, or with a number its source does not contain, is left out. Skyfall says so when no verdict is supported.
- The sources can still be wrong. For a share price the confidence is never high, and it is not financial advice.
- With Memory on, the newest 50 reports are kept in the `reports` folder of Skyfall’s data on your Mac. “Reset learning” does not delete them.
- The search words go to Google News and Bing, and the text of the reports goes to your model provider.

## Rate limits

A free key allows only a few requests a minute. A question that hits the limit waits up to about a minute and is then answered; Skyfall says so once. Everyday commands do not use the key. When the day’s quota is used up, Skyfall tells you at once.

## Speak or type

- **One request** — hold **Control + Option + K**, speak, then release. You can also type in the panel.
- **Live** — turn it on once. Pause briefly between requests and turn it off when finished. A new voice can interrupt playback. Use “Stop” to cancel a task and check whether any earlier actions already occurred.
- **Hey Skyfall** — when enabled, the microphone listens locally for the wake phrase. Nearby voices can activate it. Turn off wake listening as well as Live to stop capture.
- **Emergency stop** — press Escape twice when the input monitor is available. You can also use Stop in the app.

## Work through a queue

In Live, enter one task per line in the queue. Check the running item before editing pending items. For dependent work, order the requests explicitly.

```text
Switch to the Canva tab
In Canva set the size to 960 by 540
Calculate 29 times 31
```

Start with Canva’s Custom size dialog open in pixels. A missing confirmation, failure or question can stop the queue and clear pending items. Inspect the last completed action before resubmitting. Stopping does not undo completed edits.

## Ask about the screen

Bring the target window forward. Ask “Which option is selected in this panel?” Change one selection and ask “What changed?” Recent visual context is short-lived and tied to the app. Name the target again after switching windows or tabs. A question about the app behind Skyfall can be answered locally from window order.

### While Live is on

With a Google model, Live streams the screen to Google for as long as it is on, up to one picture a second when something changes. Skyfall can then answer about what is on screen and what just happened, including in a video: “What did they just show?” It knows the selected tab and the other tabs you can see. The status line under Live says “Watching your screen” while the stream runs.

- Your voice is not part of the stream. Nothing is streamed before “Hey Skyfall” is heard or after Live is turned off. Password fields are covered in the pictures, and when one cannot be covered the stream pauses.
- Text that is too small for the stream is read from a full-size picture instead.
- The stream can only describe. Actions still go through the usual checks.
- If you describe a tab in other words, Skyfall can find it and bring it up. With Computer use allowed it closes that tab when you asked for that; otherwise it waits for “Close this tab”.
- Tasks use it too: each step gets the last seconds of the screen, so “close the one I just opened” makes sense.
- With Live off, Skyfall asks to turn it on when it cannot tell what you mean. Say “yes” or press **Turn on Live**, and it goes on.
- Google accepts one image a second. When things move, Skyfall captures up to 8 pictures a second and puts the ones in between into that image as a small strip. The strip shows motion, not small text, and arrives up to a second late, so fast games are still hard.
- Turn it off in **Settings → Privacy → Watch the screen during Live**. With that off, or with another company’s model, Skyfall looks at the screen only when you ask.

The stream uses your Gemini key and counts toward its limits.

## Teach a correction

Enable Memory and Learning in Settings. After a misheard tab switch, say “I meant the Canva tab” within 30 seconds. Skyfall can reuse the correction for speech in that session if the switch is verified. It does not use this correction for closing tabs. Stopping Live clears temporary aliases.

| Request | Effect |
| --- | --- |
| “When I say sea enn, I mean CNN tab.” | Save a local tab alias. |
| “Show learned preferences.” | Review saved aliases, answer style and learned control count. |
| “Forget tab name sea enn.” | Remove the saved alias. |
| “Forget my answer style.” | Reset the preference inferred from repeated requests for shorter or longer answers. |

Use the learning reset in Settings to clear saved adaptations. Turning learning off stops their use. These preferences affect inference without training model weights.

## Learn from finished tasks

With Memory and Learning on, Skyfall remembers how a task you started went. If it finished and the screen confirmed it, the route is suggested for similar requests. If it got stuck, the planner is told to try another way. Routes that work more often are preferred, and unused ones expire after 90 days.

Within five minutes of a task you can correct the result: say “That worked” or “That didn’t work”. “Show learned preferences” includes the number of learned routes, and “Reset learning” removes them. From a terminal, `skyfall learned` lists them and `skyfall learned forget 3` removes one. `skyfall run --live` learns only with `learning = true` in your config file.

Skyfall also learns from you. Say “Watch me export a PNG in Photoshop”, do it, then say “Done”. If a task fails and you do it yourself in the same app within five minutes, those steps are learned without asking.

A learned route is a suggestion. The current screen decides, and safety checks and confirmations still apply.

## Long tasks

In Background mode Skyfall reads the buttons and fields on show in the app it is working in, so it can press them directly instead of aiming at the picture. Controls behind another app’s window are not read. Keep the app Skyfall is using at least partly visible for the best results. **Settings → Privacy → Read buttons and fields** turns this off.

A Background or Drive task can go on past its first 6 or 10 turns while it makes progress, up to 40 turns and 15 minutes. It stops soon after progress ends. Longer tasks use more of your provider’s quota. Set `long_tasks = false` to turn this off, or `max_turns` and `max_seconds` to set limits that are never exceeded.

## Rate limits

Free Gemini keys allow a limited number of requests per minute and per day. When a limit is hit during a task, Skyfall switches to its other small Gemini model or waits as long as Google asks, shows “Model limit” with the seconds, then goes on with the same step. It waits up to 90 seconds at a time and 5 minutes per task, and Stop works during a wait. A daily limit cannot be waited out: Skyfall says so, and it resets at midnight Pacific time. A `max_seconds` you set yourself is not extended.

## Editor tasks

For Canva, open the custom size form in Chrome. For Photoshop on the web, open New and select pixel units. “Set the size” prepares fields. “Create a blank 960 by 540 design in Canva” also requests submission. Check the editor, dimensions and save state before relying on the result. Account access, site changes or inaccessible controls can prevent completion.

## Go on after a break

With Memory on, “What did you do yesterday?” lists what you asked for and what was finished. “Continue where you left off” takes up the last unfinished task, up to two days later and after a restart. It looks at what is already done and never sends, posts or pays twice.
