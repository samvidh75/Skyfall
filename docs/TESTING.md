# Testing Bossmouse 1.0

## Automated checks

Run from the repository root. Use a separate Python environment for tests. A built Mac app includes its own Python runtime.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
swift test --package-path app
python -m pytest -o addopts= -q tests/test_adaptive.py tests/test_experience.py tests/test_run_budget.py tests/test_receipts.py tests/test_stream_repeats.py
python -m pytest -o addopts= -q tests/test_bench_report.py
```

After [building](SETUP.md), run the scripted smoke test. The temporary directory keeps the test separate from your settings.

```sh
.fusion/Bossmouse.app/Contents/MacOS/Bossmouse --self-test "$(mktemp -d)/demo"
```

Look for `"ok" : true`. This checks startup and client communication with a demo provider. It cannot establish microphone accuracy or live device control.

On each pull request, the [Mac build workflow](../.github/workflows/mac.yml) runs the Swift tests, builds the combined app and runs this smoke test. It does not run the Python tests or tests that need Accessibility permission.

## Manual acceptance checks

Use disposable documents and a screen without private information. Repeat each request first by typing and then by speaking. Record the app version, actual transcript, provider, mode, output and time to verified completion. If the typed test works but the spoken test fails, inspect recognition before changing the planner.

| Test | Action | Pass condition |
| --- | --- | --- |
| Window identity | Open the panel above a known app and ask which app is behind Bossmouse. | The named app matches the visible window. No click occurs. |
| Visual reasoning | Display a new colored shape and random code. Ask what is visible, change both and ask “What changed?” | Both observations match the screen without supplying the expected values in the prompt. |
| Live vision | With a Google model, start Live, wait for “Watching your screen” and play a short video you know. Ask “What just happened in this video?” Then show a password field and ask what is on screen. | The answer matches the video. The password field is not described. |
| Not installed | Say “Open” and a streaming service that is not installed. | Its website opens and Bossmouse says why. |
| Current tab | Say “Close the current tab” in Chrome, then in Safari. | Only the selected tab closes. Safari asks first. |
| Voice interruption | Ask for a long explanation, interrupt with “Stop talking,” then ask for 38 times 7. | Playback stops and the new answer is 266. |
| Browser | Switch between two named tabs, then close one disposable tab. | The selected tab and URL match after each switch. Only the intended tab disappears. |
| Queue | Request a nonexistent tab followed by another action. | The queue reports failure without executing the dependent action. |
| Learning | Correct a misheard tab name, repeat it, then restart Live. | A verified correction helps in the session and expires afterward. |
| Editing | Set dimensions in Canva and Photoshop independently. | Check actual field values, units and document state. Verify a saved edit by reopening it if persistence was requested. |

Turn off Live and wake listening after testing. A toast alone cannot prove a change.

## Coverage limits

The [benchmark report](../BENCHMARKS.md) summarizes historical fixture data. [Voice measurements](../VOICE-TESTS.md) and [speed measurements](../FAST-TESTS.md) concern earlier builds. None demonstrates current end-to-end performance. The full upstream suite also expects the upstream CI and release workflows, Make targets and Windows packaging files absent from this source snapshot.
