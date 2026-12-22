<p align="center">
  <img src="docs/assets/skyfall.png" alt="Skyfall logo" width="128" height="128">
</p>

<h1 align="center">Skyfall 1.0</h1>
<p align="center">Ask about the screen in front of you. Give your Mac a task by voice or text.</p>
<p align="center">
  <a href="https://github.com/samvidh75/Skyfall/releases/tag/v1.0.0">Source release</a> ·
  <a href="docs/SETUP.md">Installation</a> ·
  <a href="docs/GUIDE.md">User guide</a> ·
  <a href="LICENSE">MIT license</a>
</p>

Skyfall is a menu bar assistant for Apple silicon Macs running macOS 14 or later. It combines a Swift desktop client, local speech recognition and a Python planner. Connect a supported model such as Gemini to ask questions about a screen, plan tasks or research a topic.

**Version 1.0 is a source release.** Build it on a Mac using the [setup instructions](docs/SETUP.md). No API keys, signed installer or speech model weights are included.

## Try a first session

1. Choose **Background** and open a Chrome window with two test tabs.
2. Type “Switch to the Canva tab and calculate 29 times 31.” Check that Canva is selected and the answer is **899**.
3. Ask “What application is visible behind Skyfall? Answer only.” Compare the answer with the window underneath the panel.
4. Turn on **Live**, ask a question, then turn Live off. Check the microphone indicator.

## What you can do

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

## Credits and license

Skyfall builds on [Freefall](https://github.com/walidboulanouar/freefall/tree/67d375713405aab12cea4bc5eadab121d822af71). The [MIT license](LICENSE) preserves attribution to both contributor groups. See the [third-party notices](Native/Resources/Notices) for bundled components.
