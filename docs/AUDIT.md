# Bossmouse 1.0 audit

Scope: the Python planner (`src/skyfall`, about 35,000 lines) by reading and running it, and the parts of the Swift client that talk to it by reading only. Nothing here was run on a Mac.

## Verdict

The base is stronger than its behaviour suggests. The safety gate, credential scrubbing, stop handling and recovery from model errors are careful and well tested. The assistant felt weak for four reasons that sat above that base: it stopped long tasks early, it learned almost nothing, it gave up on harmless refusals, and it aims by pixels in its default mode.

## Findings

| # | Finding | Where | State |
| --- | --- | --- | --- |
| 1 | Every task ended after 6 turns (10 in Drive) or 120 seconds, even while it was going well. | `config.py`, `brain/loop.py` | Fixed: a run continues while it makes progress, up to 40 turns and 15 minutes. |
| 2 | The repeat guard only saw the same turn twice in a row, not a loop between two screens. | `brain/loop.py` | Fixed for the extended part of a run. |
| 3 | A long run forgot its own plan: 12 commands and 5 notes were shown. | `brain/prompt.py` | Improved: the planner is asked to note a plan, 10 notes are shown, and dropped commands are counted. |
| 4 | Learning covered a fixed list of control names and, in browsers, only Canva and Photoshop. Nothing was learned from failures. | `tool_learning.py` | Added: `experience.py` learns routes from any app's tasks, good and bad. |
| 5 | In Drive, a misheard app name ended the whole task. | `server/dispatch.py` | Fixed for the two refusals that happen before any input is sent. |
| 6 | "Rename…", "reply to…" and similar requests first went to a text-only model call that could answer instead of act. | `workflows.py` | Fixed for common action phrases. |
| 7 | **Accessibility elements reach the planner only when one app is shared (Private mode).** In the default whole-screen Background mode it clicks by coordinates. This is probably the largest remaining cause of missed clicks. | `ClientSession.refreshElements`, `Session.brain` | Built: during a Background task the planner gets the visible controls of the app in use. **Not yet compiled or run on a Mac.** Settings → Privacy turns it off. |
| 7b | In Background mode, the check before Space or Return read the front app's focus, even when the keys were going to an app behind it. | `ClientSession.publishState` | Fixed: it reads the app the keys go to. Same Mac caveat. |
| 8 | No CI in this repository, so nothing compiles the Swift code or runs the tests on a change. | `.github/workflows/mac.yml` | Added: a Mac builds the app, runs its self-test and runs the Swift tests on each pull request. The Python suite is not in it (see 9). |
| 9 | 27 tests fail and 22 error in a clean Linux container. Most look for files this snapshot leaves out: workflows, Linux and Windows packaging, website pages. 8 expect `bossmouse update`, which the command line no longer has. Two depend on the container (running as root, network proxy). | `tests/` | Open |
| 10 | Update checks point at `disabled/unpublished`, so the app cannot find a new version. | `update.py` | Open |
| 11 | The Gemini key is stored unencrypted in the default build. | `LocalGemini.swift` | Open; disclosed in [SECURITY.md](../SECURITY.md) |
| 12 | `Session.start` is about 530 lines of ordered pattern matching. A new phrase can change what an older one does. | `server/session.py` | Open. Split it into a table of routes before adding many more phrases. |
| 13 | mypy reports 148 type errors (report-only by design). | `pyproject.toml` | Open |
| 14 | A Gemini rate limit (429) ended a task after one retry of at most 5 seconds. Requests were not paced, and the backup model was only used for 5xx errors. | `providers/limits.py`, `providers/gemini.py`, `brain/loop.py` | Fixed: the wait Google names is read and kept, requests stay under a known limit, the other small Gemini model stands in, and a task waits up to 5 minutes in all. Tested with recorded error formats, not against a real quota. |
| 15 | Live was blind between tasks. The app always used local speech, and the model got a single picture when a task started. The streaming agent in `live/agent.py` was never reached. | `AppState.setLive`, `live/eyes.py` | Added: the screen streams to the planner’s company while Live is on (Google only). Tested with a scripted model, **not yet with a real key or on a Mac**. |
| 16 | An unrecognized request had only two ends, a text answer or the planner, and an odd model reply became an error. Speech without a known first word was dropped without a message. | `reason.py`, `workflows.py`, `audio/handsfree.py` | Fixed. How often the decision is right has not been measured with a real model. |
| 17 | Opening a service that is not an installed app ended with “no app by that name”, except for a few built-in names. | `server/session.py` | Fixed. |
| 18 | Without an OpenAI key the final “is it done?” check is offline. It cannot look at the screen and always agreed, so a model that did nothing and said “Renamed” was believed. | `decide/local.py`, `brain/loop.py` | Partly fixed: “done” is sent back once when nothing was done. In longer tasks the planner’s own model now looks at the last screenshot and names what is missing; the task then continues once, and a second “missing” ends it as not verified. Tested with a stand-in model. |
| 19 | No test ran the parts together. | `tests/test_end_to_end.py` | Added: the real brain, from the client socket to Google's wire formats, against a stand-in server. |

| 20 | In Drive, “upload the video I just created” vanished: the file search used a queue that takes Background requests only. | `server/session.py` | Fixed, with a test. |
| 21 | Onboarding told VoiceOver users to change the talk shortcut in Settings, which has no such control. A notice about a moved shortcut could never appear. | `OnboardingVoiceStep.swift`, `AppState.swift` | Fixed. Found through a compiler warning on the GitHub Mac. |
| 22 | 24 places in the planner ignore any error without a log line. Most are clean-up steps. | `except Exception: pass` across `src/skyfall` | Open. Add a log line where a user would notice the failure. |
| 23 | Eight checks of the Chrome permission could wait for ever, most on the main thread. | `AppClose.swift`, `ChromeMediaTab.swift` | Fixed: one bounded check in `ChromePermission.swift` |
| 24 | Video title correction used Gemini 2.5 Flash-Lite, which new keys may not reach. A failure was silent. | `Native/Sources/Skyfall/Service.swift` | Fixed: 3.5 Flash-Lite. Not tried with a real key |
| 25 | The default planner model, Gemini 3.1 Flash-Lite, may shut down from 7 May 2027. In `model_picks.json` it passed 8 of 12 safety checks; the other two models passed all 12. | `BrainLaunch.swift` | Open: measure 3.5 Flash-Lite before switching |
| 26 | Pillow 13.0.0 has CVE-2026-137940 (ImageMath). No fixed version is on PyPI yet. The planner does not use ImageMath. | `pyproject.toml` | Open: update when a fix is out |

## Suggested order

1. Try the control reading (7) and live vision (15) on a Mac with several apps, including Chrome and an Electron app.
2. Remove or restore the tests for missing files (9), so a red result means something.
3. Split `Session.start` (12).
