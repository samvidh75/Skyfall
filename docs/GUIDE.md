# Using Skyfall

## Choose how Skyfall works

| Mode | Behavior |
| --- | --- |
| Dry-run | Preview a plan without executing clicks. Your chosen provider may still receive screen context. |
| Background | Use supported app and browser controls while leaving your pointer available. A requested switch can change focus. |
| Drive | Allow foreground clicks and typing when enabled. Keep the target visible and avoid typing during the action. |
| Guide | Ask for an explanation or visual guidance and perform the steps yourself. |

Use the menu bar icon or the default **Shift + Command + Space** shortcut to open the panel. Check Settings if another app uses that shortcut.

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

A learned route is a suggestion. The current screen decides, and safety checks and confirmations still apply.

## Long tasks

In Background mode Skyfall reads the buttons and fields on show in the app it is working in, so it can press them directly instead of aiming at the picture. Controls behind another app’s window are not read. Keep the app Skyfall is using at least partly visible for the best results. **Settings → Privacy → Read buttons and fields** turns this off.

A Background or Drive task can go on past its first 6 or 10 turns while it makes progress, up to 40 turns and 15 minutes. It stops soon after progress ends. Longer tasks use more of your provider’s quota. Set `long_tasks = false` to turn this off, or `max_turns` and `max_seconds` to set limits that are never exceeded.

## Rate limits

Free Gemini keys allow a limited number of requests per minute and per day. When a limit is hit during a task, Skyfall switches to its other small Gemini model or waits as long as Google asks, shows “Model limit” with the seconds, then goes on with the same step. It waits up to 90 seconds at a time and 5 minutes per task, and Stop works during a wait. A daily limit cannot be waited out: Skyfall says so, and it resets at midnight Pacific time. A `max_seconds` you set yourself is not extended.

## Editor tasks

For Canva, open the custom size form in Chrome. For Photoshop on the web, open New and select pixel units. “Set the size” prepares fields. “Create a blank 960 by 540 design in Canva” also requests submission. Check the editor, dimensions and save state before relying on the result. Account access, site changes or inaccessible controls can prevent completion.
