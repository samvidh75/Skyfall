# Summary

State on 2026-12-23. **Nothing has been tried by hand on a Mac or with a real Gemini key.** The brain was tested on a simulated Mac. What only you can do is in [NEEDS_SAM.md](NEEDS_SAM.md).

## What changed

- **Everyday commands your way.** Closing and switching tabs, opening and quitting apps, sound, windows, media and screenshots, in English or Hinglish, without a model call. Two to four in one breath run in order.
- **“Close this tab” knows where it is.** The exact tab in Chrome, the document in front in Photoshop and other apps.
- **“Open Netflix” without the app** opens the website. Twenty Indian services were added.
- **Learns apps from their official help.** “I want you to use Photoshop” saves the list of all help pages and learns the essentials. Each task then reads its own pages first.
- **“Upload the video I just created.”** Finds the file, picks it in the upload dialog and asks before posting.
- **Research.** “What will happen to NVIDIA?” gives the price, a verdict and a report with numbered sources. Reasons without support in a source are dropped.
- **Rate limits.** Questions wait and are answered instead of being refused.
- **Learning.** A new wording is remembered after it worked. “No, not that” forgets it.
- **Unknown games.** The planner is told to read the rules and make one move per new picture. Whether it plays well is unknown.
- Earlier in this branch: long tasks, button reading, live vision, the reasoning step. See the [changelog](CHANGELOG.md).

## Numbers

| Test, on a simulated Mac with a stand-in model | Before | Now |
|---|---:|---:|
| Everyday phrases used for tuning | 13% (172/1314) | 99.6% (1309/1314) |
| **Phrases never used for tuning** | not measured | **69% (228/332)** |
| Ordinary talk that wrongly caused an action | 1 of 51 | 0 of 166 |
| Ten commands in five seconds | not measured | all ten, no model request |
| Ten questions at a limit of 3 per 2 s | 8 of 10 answered | 10 of 10 |

The 69% is the honest one: it is closest to what you will see. Details: [BENCHMARKS.md](BENCHMARKS.md).

Full Python suite: 6,000 passed, 27 failed, 22 errors, 44 skipped. Of these, 26 failures and all 22 errors also happen without these changes, because files are missing from this snapshot or the tests need a Mac. The other one, `test_gate_backtracking`, measures time; see the open issues.

## Open issues

- On GitHub’s Mac the client and its tests compile. In the first full run of 786 tests, 3 tests failed on timeouts or timing, probably because all ran at once. They now run one at a time; see the [pull request](https://github.com/samvidh75/Skyfall/pull/1) for the result. The full app build with the newest code is still waiting for a free Mac.
- Skyfall read the real help of Photoshop (847 pages listed), Blender, iMovie, Figma, Premiere Pro and Illustrator. How well a real model uses it is unknown. The other help sites in the list were not opened.
- Uploading to Instagram was tested only up to the plan. The file dialog in Background mode is the riskiest step.
- Research finds real reports: 24 from 17 sites, plus the price, for NVIDIA in about a second. The verdict itself was tested only with a stand-in model.
- “Reliance” finds the American Reliance (RS). Say “Reliance Industries”.
- `test_gate_backtracking` fails since the test machine restarted. It allows 10 ms per pattern, and this branch does not change those patterns.
- Pause and play are the same key.
- What comes next is ranked in [PLAN.md](PLAN.md). Skyfall is not shown to beat Freefall or Skydive: [COMPARISON.md](COMPARISON.md).

## Test it on your Mac

Allow about 30 minutes. Use a spare Chrome window and nothing unsaved.

1. Get the branch.

   ```bash
   git clone -b claude/bold-archimedes-uoyz7t https://github.com/samvidh75/Skyfall.git skyfall-test
   ```

2. Build the app. You need an Apple silicon Mac, Swift 6 and Python 3.13; see [Setup](docs/SETUP.md).

   ```bash
   cd skyfall-test
   ```

   Only the first time on this Mac, create the local signing identity. If it says “Existing identity”, that is fine.

   ```bash
   bash Native/scripts/local-signing.sh init
   ```

   ```bash
   PY=python3.13 bash build-fusion.sh
   ```

3. Quit any older Skyfall, then open this one. Grant Microphone, Accessibility and Screen Recording, add your Gemini key in Settings and choose **Background**.

   ```bash
   open .fusion/Skyfall.app
   ```

4. Turn on **Live** and say each line. Note what happens and how long it takes.

   | Say | Expect |
   |---|---|
   | “Open Netflix” | The website, in Chrome |
   | “Ye tab band karo” | Only that tab closes |
   | “Close this tab”, with a test image open in Photoshop | That document closes, or Photoshop asks to save |
   | “Lower the sound and take a screenshot” | Both, in that order |
   | “Open Calculator” | It comes to the front |
   | “Force quit Calculator” | It asks first |
   | “What do you think will happen to NVIDIA?” | A short verdict, then a report with sources |
   | “I want you to use Photoshop” | It reads the help, then says what it learned |
   | “Use Photoshop to remove the background”, on a test photo | The right menus, on a copy |
   | “Open Instagram, upload the video I just created”, signed in | The right file name, then a question before posting |
   | “Play this game”, with a simple puzzle open | One move at a time |
   | Five questions, quickly | All answered, maybe after a wait |
   | “Stop”, during an answer | Silence at once |

5. For anything that goes wrong, write down the exact words you said and the text from Settings → About → **Copy a report**. Real misses are worth more than any test here.
