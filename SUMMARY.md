# Summary

State on 2026-12-23. **First test on a real Mac:** the install, the setup, “Open Netflix” and writing a note worked. Closing a tab, opening a screenshot, removing a background in Photoshop and uploading to Instagram failed. The code for each is changed, but the changes were tested only on a simulated Mac. What only you can do is in [NEEDS_SAM.md](NEEDS_SAM.md).

## What changed

- **Everyday commands your way.** Closing and switching tabs, opening and quitting apps, sound, windows, media and screenshots, in English or Hinglish, without a model call. Two to four in one breath run in order.
- **“Close this tab” knows where it is.** The exact tab in Chrome, the document in front in Photoshop and other apps.
- **“Open Netflix” without the app** opens the website. Twenty Indian services were added.
- **Learns apps from their official help.** “I want you to use Photoshop” saves the list of all help pages and learns the essentials. Each task then reads its own pages first.
- **“Upload the video I just created.”** Finds the file, picks it in the upload dialog and posts it.
- **Research.** “What will happen to NVIDIA?” gives the price, a verdict and a report with numbered sources. Reasons without support in a source are dropped.
- **Rate limits.** Questions wait and are answered instead of being refused.
- **Learning.** A new wording is remembered after it worked. “No, not that” forgets it.
- **Unknown games.** The planner is told to read the rules and make one move per new picture. Whether it plays well is unknown.
- **Checks before it claims.** An upload, edit or message is reported as done only after the screen was looked at. Blocked tasks get four other ways first.
- **Chrome without an extra permission**, and “use Chrome to open Netflix” without a model call.
- **Learns by watching you**, and remembers earlier work for 30 days, also after a restart.
- Also new: long tasks, button reading, live vision, the reasoning step. See the [changelog](CHANGELOG.md).

## Numbers

| Test, on a simulated Mac with a stand-in model | Before | Now |
|---|---:|---:|
| Everyday phrases used for tuning | 13% (172/1314) | 99.6% (1309/1314) |
| **Phrases never used for tuning** | not measured | **69% (228/332)** |
| Ordinary talk that wrongly caused an action | 1 of 51 | 0 of 166 |
| Ten commands in five seconds | not measured | all ten, no model request |
| Ten questions at a limit of 3 per 2 s | 8 of 10 answered | 10 of 10 |

The 69% is the honest one: it is closest to what you will see. Details: [BENCHMARKS.md](BENCHMARKS.md).

Full Python suite: 6,275 passed, 26 failed, 22 errors, 44 skipped. All of these failures and errors also happen without the newest changes, because files are missing from this snapshot, the tests need a Mac, or (`test_gate_backtracking`) they measure time.

## Open issues

- On GitHub’s Mac the full app builds, passes its self-test, and all 786 Swift tests passed on 2026-12-23 (commit `1015062`). Newer commits: see [Actions](https://github.com/samvidh75/Bossmouse/actions).
- Bossmouse read the real help of Photoshop (847 pages listed), Blender, iMovie, Figma, Premiere Pro and Illustrator. How well a real model uses it is unknown. The other help sites in the list were not opened.
- Uploading to Instagram was tested only up to the plan. The file dialog is the riskiest step.
- Reading and pressing Chrome’s tabs through Accessibility, and learning from your clicks, were never tried on a real Mac.
- The check before “done” is a model looking at a picture. It can be wrong.
- Real pointer clicks, apps coming to the front and the missing-permission message were tested only in code. No real app was clicked.
- Research finds real reports: 24 from 17 sites, plus the price, for NVIDIA in about a second. The verdict itself was tested only with a stand-in model.
- “Reliance” finds the American Reliance (RS). Say “Reliance Industries”.
- `test_gate_backtracking` fails since the test machine restarted. It allows 10 ms per pattern, and this work did not change those patterns.
- Pause and play are the same key.
- What comes next is ranked in [PLAN.md](PLAN.md). Bossmouse is not shown to beat Freefall or Skydive: [COMPARISON.md](COMPARISON.md).

## Test it on your Mac

Allow about 30 minutes. Use a spare Chrome window and nothing unsaved.

1. Get the code.

   ```bash
   git clone https://github.com/samvidh75/Bossmouse.git skyfall-test
   ```

2. Build and install it. You need an Apple silicon Mac, Swift 6 and Python 3.13; see [Setup](docs/SETUP.md). This moves every older Bossmouse to the Trash after one question, installs the new one in Applications and shows the setup page again.

   ```bash
   bash skyfall-test/scripts/install_mac.sh
   ```

3. In the setup, grant Microphone, Accessibility and Screen Recording, allow **Computer use**, add your Gemini key and choose **Background**.

4. Turn on **Live** and say each line. Note what happens and how long it takes.

   | Say | Expect |
   |---|---|
   | “Open Netflix” | The website, in Chrome |
   | “Ye tab band karo” | Only that tab closes |
   | “Close this tab”, with a test image open in Photoshop | That document closes, or Photoshop asks to save |
   | “Lower the sound and take a screenshot” | Both, in that order |
   | “Open Calculator” | It comes to the front |
   | “Open Photoshop”, then “Create a new file in it” | A new document in Photoshop, without a question |
   | “Now close it”, without saying Bossmouse | Photoshop closes, or asks to save |
   | “Click the first video”, with YouTube open | Your pointer moves there and the video opens |
   | “Force quit Calculator” | It quits at once |
   | “What do you think will happen to NVIDIA?” | A short verdict, then a report with sources |
   | “I want you to use Photoshop” | It reads the help, then says what it learned |
   | “Use Photoshop to remove the background”, on a test photo | The right menus, on a copy |
   | “Open Instagram, upload the video I just created”, signed in | The right file name, then the post, without a question |
   | “Play this game”, with a simple puzzle open | One move at a time |
   | Five questions, quickly | All answered, maybe after a wait |
   | “Stop”, during an answer | Silence at once |

5. For anything that goes wrong, write down the exact words you said and the text from Settings → About → **Copy a report**. Real misses are worth more than any test here.
