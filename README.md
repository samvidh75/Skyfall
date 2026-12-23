<p align="center">
  <img src="docs/assets/bossmouse.png" alt="Bossmouse logo" width="104" height="104">
</p>

<h1 align="center">Bossmouse</h1>
<p align="center"><strong>The mouse that’s in charge.</strong> An open-source alternative to OpenAI Skydive for macOS.<br>
Tell Bossmouse what you need. Follow the little gold mouse as it works on your screen.</p>

<p align="center">
  <a href="https://github.com/samvidh75/Bossmouse/raw/v1.0.1/docs/assets/Skyfall-demo.mp4"><img src="docs/assets/skyfall.gif" width="640" alt="Bossmouse practice demo. The blue dot selects the search field, types Jev and finds Jev Lindqvist."></a><br>
  <sub>Built-in practice demo · <a href="https://github.com/samvidh75/Bossmouse/raw/v1.0.1/docs/assets/Skyfall-demo.mp4">Download the full practice demo (MP4)</a></sub>
</p>

<p align="center">
  <a href="https://github.com/samvidh75/Bossmouse/releases/download/v1.0.1/Skyfall-macOS.dmg"><img src="https://img.shields.io/badge/Download_for_Mac-1.0.1-155DFB?style=for-the-badge&amp;logo=apple&amp;logoColor=white" alt="Download Bossmouse 1.0.1 for Mac (DMG)"></a><br>
  <sub>Apple silicon · macOS 14 or later · Ad-hoc signed, not notarized</sub>
</p>

<p align="center">
  <a href="#install">Install</a> · <a href="docs/GUIDE.md">User guide</a> ·
  <a href="SECURITY.md">Privacy</a> · <a href="docs/SETUP.md">Build from source</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

Bossmouse is a voice and screen agent that lives in your Mac’s menu bar. Speak or type in English or Hinglish to switch Chrome tabs, open apps, or ask about the window in front of you. Choose OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter or a local model through Ollama. Screen questions need a vision-capable model.

## Install

Version 1.0.1 was released before the app was renamed, so that download still says **Skyfall**. [Build from source](docs/SETUP.md) to get Bossmouse.

1. [Download Skyfall-macOS.dmg](https://github.com/samvidh75/Bossmouse/releases/download/v1.0.1/Skyfall-macOS.dmg) and [SHA256SUMS](https://github.com/samvidh75/Bossmouse/releases/download/v1.0.1/SHA256SUMS) to Downloads. Verify them in Terminal with `cd ~/Downloads && shasum -a 256 -c SHA256SUMS`. Continue only if Skyfall-macOS.dmg passes.
2. Open the disk image, drag **Skyfall** to **Applications**, then open it from there. The app includes its Python runtime.
3. This build has no Apple Developer ID or notarization. If macOS blocks the first launch, review [Apple’s first-open guidance](https://support.apple.com/en-us/102445). Only if you trust this download, use **System Settings → Privacy & Security → Open Anyway**. Your Mac may request permissions again after an update.

<details>
<summary>Download, verify and open the disk image in Terminal</summary>

```sh
(cd "$(mktemp -d)" && curl -fL -o Skyfall-macOS.dmg https://github.com/samvidh75/Bossmouse/releases/download/v1.0.1/Skyfall-macOS.dmg && echo '8af4e2877aba091b7fc2dc606b31694d5cb7bb07762978609104f5d578ff3bd7  Skyfall-macOS.dmg' | shasum -a 256 -c - && open Skyfall-macOS.dmg)
```

Drag Skyfall to Applications and follow the first-open instructions above.

</details>

## Try Bossmouse without an API key

Choose **Demo** during setup, then **Show me** on the practice screen. The sample directory runs inside Bossmouse and leaves your apps untouched. The animation above uses rendered stages of that exercise.

To use your own apps, choose a provider under **Settings → Models**. Voice input needs no download: with a Gemini key, Google turns your speech into text. To keep your voice on the Mac, download a speech model under **Settings → Voice**. Review [what gets shared](SECURITY.md) before enabling computer use. Once allowed, Bossmouse can take actions including sending and deleting without another prompt.

> “Switch to the Canva tab and calculate 29 times 31.”

With Canva open in Chrome and browser control enabled, try that in **Background** mode. Check that the Canva tab becomes active and the answer is **899**.

## Try it on your Mac

Open the panel with **Shift + Command + Space**. Choose **Guide** for instructions, **Dry-run** to preview a plan, **Background** for supported app controls, or **Drive** for foreground clicks and typing.

| Task | Example | What to check |
| --- | --- | --- |
| Understand a screen | “Describe the selected layer.” | Compare the answer with the visible selection. |
| Follow a change | “What changed?” | Keep the same app active between questions. |
| Control Chrome | “Close this tab.” | Use a disposable tab and check that only that tab disappears. |
| Prepare a design | “In Canva set the size to 960 by 540.” | Open Custom size in Chrome and choose pixels first. |
| Correct a name | “I meant the Canva tab.” | With learning enabled, a verified correction can guide later switches in this session. |
| Look up information | “What is the latest news about SpaceX?” | Inspect the source and date. Results can be incomplete. |

## Before you enable Live

Anyone near the microphone can issue commands. With cloud speech, the default, Live sends everything said near the Mac to your speech service. Speech recognition on the Mac keeps the audio there, but your selected provider can receive transcripts, screenshots and application text. With a Google model, Live streams the screen to Google while it is on unless you turn that off in Settings → Privacy. Review [privacy and permissions](SECURITY.md) before sharing the screen. The default developer build stores the Gemini key in an unencrypted local file.

## Documentation

| Read this | For |
| --- | --- |
| [Setup](docs/SETUP.md) | Building, signing, first launch, upgrades and removal |
| [User guide](docs/GUIDE.md) | Modes, voice controls, editing a queue and teaching preferences |
| [Workflow examples](WORKFLOWS.md) | Drafts, Gmail, scheduling and supported actions |
| [Audit](docs/AUDIT.md) | What works, what is weak and what to fix next |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Speech errors, incorrect windows, browser actions and provider failures |
| [Architecture](docs/ARCHITECTURE.md) · [Protocol](protocol/README.md) | How requests, screen context and action results travel through the app |
| [Contributing](CONTRIBUTING.md) · [Testing](docs/TESTING.md) | Development, automated checks and manual acceptance tests |
| [Release history](CHANGELOG.md) | Version 1.0 changes and known limitations |

## Help improve Bossmouse

If Bossmouse saved you time, **star this repository** so you can find it again. If a command failed, [report it](https://github.com/samvidh75/Bossmouse/issues/new) with a sample command, your macOS version, the mode and what happened. Leave out API keys and private screen content.

Developers can start with the [Swift client and Python planner architecture](docs/ARCHITECTURE.md) or [add a regression test](CONTRIBUTING.md) for a command that failed.

## Credits and license

Bossmouse is available under the [MIT license](LICENSE). It is built on [Freefall](https://github.com/walidboulanouar/freefall), and it clicks behind your window with the method of [Cua Driver](https://github.com/trycua/cua). See the [third-party notices](Native/Resources/Notices) for bundled components.
