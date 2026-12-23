# Bossmouse 0.13.0 engineering audit

Local Apple silicon build • 21 December 2026

## Scope and findings

The starting build already had speech detection, selectable providers, app launching, screen capture, a safety gate, protected local memory and a serial executor. This release extends those paths. It retains the existing license notices. No competitor benchmark or private implementation was used.

| Area | Change and rationale | Boundary |
|---|---|---|
| Hybrid planning | Local recognition, app groups and direct searches now share a route with decimal arithmetic and known city times. Other requests go to the selected planner. [Gemini tool calling](https://ai.google.dev/gemini-api/docs/function-calling) informed the separation between planning and execution. | No silent provider switch. The desktop still requires its normal readiness and capture checks. |
| Correction | Command-specific spelling rules for Chrome, Calculator, Dictionary, YouTube and the Samay Raina example run before shortcut recognition. Corrections apply to typed and spoken commands in untargeted macOS Background mode. | Rules cover a finite vocabulary. The system does not learn personal names automatically. Apple's [contextualStrings](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/contextualstrings) is specific to its recognition path. Postprocessing also works with Parakeet. |
| Memory | When memory is enabled the existing local store preserves up to 12 task titles and 12 preferences. The planner now reserves space for recent tasks and gives a specific media hint for phrases like “play another one”. Tests reload the store from disk, clear it, and check that the hint reaches a simulated planner. | A prior request is a clue, never proof that an episode played. No permanent browser history or extra recording was added. |
| Scheduling | A [Python task group](https://docs.python.org/3/library/asyncio-task.html#task-groups) runs up to four independent calculations and time lookups in one request, coalesces duplicates and keeps answer order. A barrier test checks overlap. | The desktop input stream stays serialized. Separate arbitrary cloud requests do not run concurrently. |
| Vision | ScreenCaptureKit capture now checks two colour samples alongside luma on the existing 256 × 160 grid. A regression test covers red and green of equal brightness and skips a duplicate. The existing [frame change metadata](https://developer.apple.com/documentation/screencapturekit/scstreamframeinfo/dirtyrects) approach was considered. The sample grid also covers snapshots without stream metadata. | Continuous change detection during active capture, with existing privacy filters. No new idle recording. Small changes between samples can be missed. Accessibility tables remain limited to shared target apps. |
| Verification | Native launches check a live process and matching bundle path through [NSRunningApplication](https://developer.apple.com/documentation/appkit/nsrunningapplication). For recognized media requests the planner is asked to check the title and advancing time. Common success claims are qualified unless a recent pair of Accessibility observations shows progress and Pause. | A process can be running with no visible window. Playback evidence is heuristic and depends on accessible player controls. It cannot establish the requested title, distinguish ads, or catch every possible phrasing. [Chrome tab sound](https://developer.chrome.com/docs/extensions/reference/api/tabs) alone would also be insufficient. |
| Recovery | For selected known apps a failed directory lookup falls back to Launch Services. A failed or empty launch callback is checked against live processes. Existing bounded replanning after refused actions remains in place. | No blind duplicate clicks, repeated payment attempts or automatic retries after a safety denial. No general guarantee of recovery. |
| Distribution | The local build keeps the prior signing requirements. The separate Native/scripts/release-fusion.sh path checks for Developer ID, signs nested components, submits with notarytool, staples and checks the bundle per [Apple's notarization guide](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution). | Only the missing-identity branch and shell syntax were tested. There was no valid Developer ID Application identity. No upload or notarization was performed. A new signing identity may require fresh system approvals. |

## Measurements

The bundled Python 3.13 runtime ran Parakeet v3 on recorded test audio. Each row includes ten warmed repeats after the first pass. Timing ends at command construction or the calculated answer. The dispatch function was intercepted to avoid side effects. It excludes talking time, opening apps, rendering a browser, cloud inference and spoken output.

| Request | Warm median | Slowest warm run |
|---|---:|---:|
| Open Clock and Dictionary in the background | 86.63 ms | 123.52 ms |
| Search YouTube for jazz piano music | 77.79 ms | 98.17 ms |
| Calculate 125 times 24 | 102.13 ms | 184.14 ms |

The first run including model initialization took 963.82 ms. Small differences from previous runs do not establish an improvement across all tasks.

## Verification record

- 712 Swift tests passed. The targeted Python suite passed 625 tests with 12 skipped. An expanded local skill and background recovery run passed 40 tests, including 18 already covered.
- The packaged app passed extraction, signature verification, a bundled demo and app-pair routing checks. Both old and new signing requirements matched. The old version was retained for rollback.
- The installed build launched with the microphone off and Background selected. The readiness report subsequently showed Accessibility, microphone and screen access plus actual frames. During interactive testing the UI automation timed out. The last observed Models view showed the local service connected with Gemini selected. An earlier service log reported a missing Gemini key. No authenticated cloud call was verified.
- A simulated planner was used for the follow-up and incorrect playback claim regression. Real YouTube playback, multi-turn voice correction, simultaneous desktop jobs and end-to-end provider latency remain unverified. No claim of Skydive parity.
