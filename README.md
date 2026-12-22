# Skyfall

Skyfall is a macOS menu bar assistant for voice commands, screen questions and desktop tasks. This repository contains the **0.27.51 source preview** for Apple silicon. The Python planner uses its own version number.

## Start here

- [Build and use the Mac app](#build-the-mac-app)
- [Workflows](WORKFLOWS.md)
- [Speech tests](VOICE-TESTS.md)
- [MIT license](LICENSE)

Use a separate test document when trying editor actions. Website controls, model availability and speech recognition vary. Some actions require you to sign in or finish a step manually. Keep Live off around unintended speakers.

## What changed

Skyfall checks the window behind its panel for app identity questions. Screen questions can use the latest frame and a recent answer. With Memory and Learning enabled, a correction such as “I meant the Canva tab” after a switch request can teach a temporary speech alias once the replacement switch is verified. This expires when Live stops. Explicitly remembered tab names are local preferences. Neither feature trains model weights.

## Build the Mac app

The combined build targets macOS 14 or later on Apple silicon. Use Xcode command line tools with Swift, Python 3.13 and the environment described below. Review [the build script](build-fusion.sh) before running it. It fetches dependencies and uses local code signing. No API key is included. Configure your own provider in the app.

```sh
PY=python3.13 bash build-fusion.sh
```

The app is built at `.fusion/Skyfall.app`. The repository is a source preview. Upstream CI, benchmark reports and Windows packaging are incomplete in this snapshot.

## Earlier preview notes


In Background mode, enable **Hey Skyfall** in the menu. The mic stays on and Skyfall transcribes speech locally while waiting. Say “Hey Skyfall” alone or before your first command. Anyone nearby can activate Live. After activation, commands and screen context may go to the selected planner. Turn off Live (or Hey Skyfall while waiting) to close the mic. Relaunching starts with the mic off.

Try “Write a Python function that sorts a list and draft an email about lunch and calculate 15 plus 27”. One request can contain four independent outputs. Skyfall admits up to 24 read jobs per session, with three cloud and four local slots. Stop cancels waiting work too. Desktop actions remain serialized. Say “resume audit example.com” to continue a saved audit within 24 hours at its original limit. Include “with PageSpeed” to request the external measurement again. Local calculations remain available when a key is missing. Reminders accept a weekday and explicit AM or PM. Repeat a reminder with “daily”, “every weekday” or “every Monday” before the time. Keep Skyfall running. Use Keep on individual drafts to save them in local preferences.

In Background mode, try “Write a Python function to validate a date”. Standalone code drafts use your selected Gemini or OpenAI model. Review and save locally. Drafts are never executed automatically. Requests involving your project use the desktop planner. Up to four independent draft or calculation requests can share the read-only queue. Use macOS AutoFill for passwords.

A Mac application for Apple silicon on macOS 14 or newer. This is a separate development build with the Skyfall bundle ID. Quit any other copy before testing. The local preview keeps existing preferences and uses the local Gemini file described below. Release builds use Keychain. Back up your existing app before changing versions. Keep the same local signing identity for future builds.

## New in 0.17.0

See [Workflows](WORKFLOWS.md) for editable drafts, Gmail search, local scheduling, app-specific planner instructions, tests and limits.

## New in 0.16.12

- Local Live understands follow-ups such as “then open Dictionary” and “next video.” Corrections and queue handling use the same command check. The built-in media path only records verified playback, and excludes previously played video IDs on follow-ups.
- Press the talk shortcut during a Live reply to silence it. With default input and supported macOS voice processing, “stop” can interrupt during playback. Other overlapping speech is filtered to avoid executing Skyfall’s own audio. With a selected device or unavailable processing, the shortcut remains available.
- Where Chrome automation is already permitted, the YouTube route tracks a tab Skyfall created and checks its URL before reuse. Other cases fall back to Launch Services. Browser playback and focus behavior require device testing.
- Site audits record queue_ms separately from ms. The score still measures HTML and metadata coverage only.
- check-engine.sh includes the Live and speech suites. Local preview verification requires two separate process acknowledgments for an isolated test credential. Public release builds omit the local file option. Builds reject stale bundled Python sources.

## New in 0.16.11

In this local desktop build, save Gemini once under Settings → Models. Skyfall uses an unencrypted, owner-only file at `~/Library/Application Support/Skyfall/Credentials/gemini`. Software running under the same account can read it. Keep it out of shared backups and source archives. Deleting the app alone leaves this file in place. To migrate an older Skyfall key, choose Import saved Gemini key from Keychain in Models. The one-time copy leaves the original intact. Normal startup never prompts for the old key. Other providers still use Keychain.

## New in 0.16.10

Unlock reads one saved account. Account discovery runs without prompts. No automatic copying or writing of older keys takes place during unlock. Only explicit Save changes the stored credential. macOS manages the authorization dialogs.

## New in 0.16.9

The idle strip is gone. Hold Control–Option–K to see a click-through mic. Release to hide it. The menu-bar icon turns into a green dot during Live. Click it to show controls. The panel closes after a successful submission or Live toggle, on Escape, or when focus leaves it.

## New in 0.16.8

Live keeps up to four waiting desktop commands for 30 seconds each. Explicit corrections replace pending actions. Stop clears them. Known services including Netflix can open their official websites in Chrome if no local app resolves. Single-app sharing still restricts execution.

## New in 0.16.7

Gemini uses one login Keychain item named Skyfall Gemini under ai.skyfall.desktop. New saves target this item. If an older key needs approval, turn Live off and choose Unlock & remember. After macOS approves, Skyfall stores the key in its own item and preserves the original. A denied read never falls back to an older key. The planner and Gemini replies share the same session credential. macOS still controls access.

## New in 0.16.6

In Background mode turn on Live for continuous, local speech recognition. The panel shows the last accepted command and whether fresh screen frames are arriving. The planner receives screen context when needed for a command. While replies play, the app suppresses mic input to avoid hearing itself. Nearby voices can trigger actions. Turn off Live to end listening. Stop clears tasks too. A disconnect ends Live.

## New in 0.16.5

Models opens on the selected provider’s key. After a successful Keychain save, Skyfall reuses the submitted value in memory for that session without an immediate second read. Sleep and quit clear the session cache. macOS may still require approval on a later launch.

## New in 0.16.4

Ask “What speech model are you using?” or “What is my talk shortcut?” The bundled planner routes recognized settings requests to the Mac app before consulting a model. In Background or Drive, try “Mute spoken replies”, “Use the Mac voice” or “Use a Gemini voice”. Google speech requires a configured Gemini provider, consent and key access. Existing explicit preferences take precedence over the Sulafat default.

## New in 0.16.3

Multiple calculations are read aloud and displayed with each expression paired with its result.

## New in 0.16.2

For the original Skyfall voice, choose Gemini (Google) and Sulafat under Voice, enable spoken replies and play a test reply. Google receives the reply text for speech synthesis. The Gemini provider needs an unlocked key and accepted sharing settings. If synthesis fails, read the reply in the panel and check the status under Voice. Skyfall keeps your chosen voice and skips the system voice. Hold Control + Option + K to give a new instruction.

Direct YouTube playback requests in Background mode can resolve a video and open it in Chrome without a mouse click. A search match alone cannot confirm playback.

The notch distinguishes a locked model key from an active connection. Unlock is an explicit Keychain request, and a successful read is reused in memory until app exit, sleep, key changes or session cleanup. A saved entry alone does not prove access. In Background mode with Gemini selected, type “Test Gemini connection” for a check against the selected Google model. The probe sends a fixed instruction with no images or task history. A loaded key alone does not prove the model responded.

Calculations and time checks can run alongside a desktop task and one background website check. The stop control cancels all lanes. Commands that send input to applications still run one at a time. The Now panel filters out tasks from previous app sessions.

For playback checks, name a browser explicitly in the request or leave the relevant player in front. The client samples accessibility controls without taking focus. Exact confirmation requires a matching YouTube page title, a pause button and advancing seek position. Unavailable controls, ads, different titles and ambiguous players can prevent confirmation.

## New in 0.15.0

In Background mode, choose an installed local model under Voice and switch on Live in the notch panel. Continuous listening lasts until stopped or disconnected. The microphone is off on launch. Stop with the square in the notch. Any nearby speaker can trigger tasks. Audio is decoded locally. The selected planner may receive commands and screen context under the existing sharing settings. This uses ongoing screen capture and task-time planning, not continuous cloud video reasoning. Use short commands under 15 seconds. A pause of 440 ms can split a sentence. An early YouTube homepage open can occur before a later correction. Playback still needs the planner and browser.

Try “Audit example.com 100 pages with PageSpeed” in Background mode. Use the exact public domain. The default is 100 pages and the ceiling is 3,000. A single audit may run for up to 30 minutes alongside other work. It reads robots.txt, up to 20 sitemap files and same-host HTTPS links, without JavaScript, query strings, login or browser state. Up to four requests run together with at most eight starts per second, subject to robots rules. A busy server stops the crawl. Requesting PageSpeed explicitly shares the homepage URL with Google for a single mobile measurement. Missing data stays unavailable. JSON reports live under ~/Library/Application Support/Skyfall/Reports and include URL paths. Delete those files when no longer needed. The score covers sampled HTTP and HTML checks only. It does not evaluate listing eligibility, governance, accessibility or company value.

## Local speed and voice changes

See [voice recognition changes and benchmark limits](VOICE-TESTS.md) for 0.14.0.

Explicit single Google and YouTube searches in macOS Background mode can use a direct search URL. Requests to play a video, perform multiple steps or use a specific browser stay with the planner. The on-device voice buffers each reply in memory and queues subsequent lines in order. Pressing the talk shortcut cancels queued speech. System voices without buffer support fall back to direct speech.

## Planner mode

This is the default. Follow the first launch steps and select Demo for a simulated dry run, or select Gemini for real requests. Review the selected recipients before enabling capture. Background mode can act in supported apps via Accessibility. Drive can move the pointer and type. Keep confirmations enabled. Use a test workspace without private information when trying a new model.

* Hold Control–Option–K to speak. Release any key to stop recording and submit the request. Click the menu-bar icon for controls or right-click it to cancel tasks. Escape twice is the emergency stop when the input monitor is available.
* Right-click the menu-bar icon for settings. The cloud Live microphone remains disabled. The ordinary planner can capture screen frames and sends requests and context to the selected model. Quit to end all sessions.
* Planner data may include task records, notes and history. Check history settings before using private material. The app uses Skyfall storage and the bundled Python runtime. No separate Freefall install, account or service is required.

## Changes in 0.12.4

The black and mint notch expands into one matching panel. Click the up arrow or press Escape to collapse it. History holds previous tasks. Hold Control–Option–K for microphone input as before.

## Changes in 0.12.3

Automatic Keychain lookups suppress authentication UI for both login Keychain and LocalAuthentication. Only an explicit unlock can request an interactive read. The application reuses that approved model credential in memory across reconnects. The reuse cache clears on sleep, user session deactivation, key changes and quit. No Mac password is stored. macOS may still require authorization after a new launch or when access changes.

## Changes in 0.12.2

* Push-to-talk keeps up to two additional released recordings in memory during transcription. Stop clears them. A supported correction such as “Actually, open Chess instead” can interrupt an active task. Already executed actions remain in effect. Ordinary follow-ups can still hit the planner's busy state.
* In macOS Background mode without a single-app target, try “Open Clock and Dictionary in the background.” The local parser accepts up to four listed apps, including Chrome, Calculator, Stickies and Chess. It sends the full list through the normal gated executor. A combined request containing additional instructions uses the normal planner.
* Automatic model key reads request no authentication UI. If the model key is locked, open Settings → Models, choose the active key and select Unlock for Skyfall. This is a user-initiated Keychain read. macOS controls whether authorization persists.
* The package verifier now tests actual imported Python bytecode on a two-app transcript without executing desktop actions. The speech queue tests simulate overlapping recordings, cancellation and a correction.

## Build and test

Use the root build script for this integration. The app and Native subtrees are components. Their individual build scripts do not produce the combined app. The app uses a Python planner derived from version 0.3.0, a Swift host and the Skyfall native client. It includes Freefall code from https://github.com/walidboulanouar/freefall/tree/67d375713405aab12cea4bc5eadab121d822af71 under the MIT license in LICENSE. Upstream benchmarks do not measure Skyfall.

Run on a Mac with Swift 6, Python 3.11+, a preconfigured Skyfall local signing identity and network access for the pinned runtime, wheels and WebRTC. The build never installs the app. Use an absolute BUILD path to override .fusion. Do not redistribute this local build as a notarized release.

```sh
bash build-fusion.sh
.fusion/Skyfall.app/Contents/MacOS/Skyfall --self-test "$PWD/.fusion/demo"
swift test --package-path app
swift test --package-path Native
# Use an isolated environment with the Python development dependencies
bash check-engine.sh
```

The self-test uses a scripted provider, blank frames, throwaway settings and no desktop actions. It exercises the client, process handshake and bundled planner. It cannot measure real speech recognition, provider latency or background compatibility with specific apps.

## Earlier 0.12.0 verification record

The local preview passed 702 Swift planner/client tests and 35 native core tests. The selected Python suites passed 2,118 cases and skipped ten translated quick-start documentation checks. Following removal of the CLI updater entry, 21 targeted Python tests were rerun successfully. Swift emitted concurrency and deprecated API warnings.

The archived build passed deep signature verification after extraction. The 0.11.2 and 0.12.0 app signatures satisfy each other's designated requirements. The isolated five-step Demo completed and held the consent gate. The bundled interpreter resolved the planner, decision, voice, capture, memory, safety, action and session modules without importing an external Freefall installation. Run BUILD=/absolute/build/path bash verify-preview.sh to repeat the local archive test.

REA identified both Mach-O executables as arm64. The optional Swift analysis provider was unavailable. The code was integrated from the pinned MIT source, without relying on decompilation. No production signing, Live speech, account access, real browser automation or macOS permission retention was tested for this build.

## Projects in 0.25.0

In Background mode with no app restriction, try “Start project Orbit calculate 125 times 24 in parallel with build and test multiply in Python then create a Canva square titled Orbit in parallel with create a Photoshop banner titled Orbit”.

Use a new single-word name. Say “show project Orbit” for the saved output count or “resume project Orbit” after a stop or restart. A stage waits for all its peers. Stages order work and do not automatically send earlier files to the model. Up to four tasks per stage and twelve stages per project. One project runs at a time, up to one hour per run. Stop cancels waiting work. Skyfall must be open. The original request and outputs persist in the Mac account under ~/Library/Application Support/Skyfall/Projects. Avoid confidential information.

Supported steps include calculations, writing drafts, Python drafts and local SVG templates in square, story and banner sizes. Import the SVG into a design tool for editing. No automatic upload. The specific “build and test add/subtract/multiply in Python” commands rebuild a simple arithmetic function from validated operands and operators, compile it and check five integer examples. Other Python drafts get syntax checks when the response contains supported fenced Python. Skyfall does not run arbitrary generated scripts.
