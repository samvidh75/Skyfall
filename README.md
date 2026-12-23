<p align="center">
  <img src="docs/assets/skyfall.png" alt="Skyfall logo" width="128" height="128">
</p>

<h1 align="center">Skyfall 1.0</h1>
<p align="center"><strong>Control your Mac by voice or text. Ask questions about what’s on screen.</strong></p>
<p align="center">
  <a href="docs/SETUP.md"><strong>Build on macOS</strong></a> ·
  <a href="docs/GUIDE.md">User guide</a> ·
  <a href="SECURITY.md">Privacy</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

Skyfall is an open-source AI assistant that lives in your Mac’s menu bar. Switch Chrome tabs, control volume, or open apps with local commands in English or Hinglish. Connect a model such as Gemini for screen questions and web research.

> “Switch to the Canva tab and calculate 29 times 31.”

With Canva open in Chrome and browser control enabled, try that in **Background** mode. Check that the Canva tab becomes active and the answer is **899**.

## Try Skyfall without an API key

**Apple silicon · macOS 14+ · Build from source**

You’ll need Swift 6, Xcode command line tools, Python 3.13, Git and OpenSSL. The latest changes are on `main`. The [1.0 source archive](https://github.com/samvidh75/Skyfall/releases/tag/v1.0.0) is older. There’s no prebuilt installer.

1. Follow the [Mac setup guide](docs/SETUP.md) to build, sign and open Skyfall.
2. Choose **Demo** during setup. On the practice screen, click **Show me** to watch Skyfall search a sample directory without touching your apps.
3. To try your own commands, choose a provider in **Settings → Models** and review [what gets shared](SECURITY.md). For voice input, finish downloading a speech model in **Settings → Voice**.

<p align="center">
  <img src="docs/assets/practice.png" width="540" alt="Skyfall practice directory with a Show me button and a five-step dry run that clicked nothing">
</p>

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

Anyone near the microphone can issue commands. Local speech recognition keeps audio processing on the Mac, but your selected provider can receive transcripts, screenshots and application text. With a Google model, Live streams the screen to Google while it is on unless you turn that off in Settings → Privacy. Review [privacy and permissions](SECURITY.md) before sharing the screen. The default developer build stores the Gemini key in an unencrypted local file.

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

## Help improve Skyfall

If Skyfall saved you time, **star this repository** so you can find it again. If a command failed, [report it](https://github.com/samvidh75/Skyfall/issues/new) with a sample command, your macOS version, the mode and what happened. Leave out API keys and private screen content.

Developers can start with the [Swift client and Python planner architecture](docs/ARCHITECTURE.md) or [add a regression test](CONTRIBUTING.md) for a command that failed.

## Credits and license

Skyfall is available under the [MIT license](LICENSE). See the [third-party notices](Native/Resources/Notices) for bundled components.
