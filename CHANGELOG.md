# Release history

## [Skyfall 1.0](https://github.com/samvidh75/Skyfall/releases/tag/v1.0.0) · 2026-12-23

First numbered 1.0 source release for Apple silicon Macs running macOS 14 or later. The combined app, Swift client and Python planner now share version 1.0.0. The wire protocol remains v1.

### Included in 1.0

- Typed commands, push-to-talk, optional wake listening and Live with local speech recognition.
- Screen questions, short visual follow-ups and panel-relative application identification.
- An editable task queue, named Chrome tab operations and native action confirmations.
- Optional local tab corrections, answer style preferences and learned control relationships.
- Research lookups, calculation shortcuts, editable drafts and guided editor workflows.
- Setup choices for app and window closures, plus a guide to permissions and data storage.

### Compared with the last source preview

Version labels and client identifiers now agree. The README uses the original app icon. Setup, workflow, troubleshooting, contribution and testing guides accompany the source. This release preserves the MIT notices. It does not introduce new speech models or change existing account permissions.

### Known limitations

Recognition can miss names and short commands. Browser controls vary by profile and site. End-to-end voice-driven edits in both Canva and Photoshop remain unverified. Model answers and financial data can be incomplete or delayed. The local Gemini configuration stores its credential in an owner-only, unencrypted file. Read [Security and privacy](SECURITY.md) before setup.

## [0.27.51 source preview](https://github.com/samvidh75/Skyfall/commit/bc9fe7d2f16c7c4c0f1be4a2bd49fc82a117aa6d)

Initial public snapshot with the combined Swift host, Python planner and regression fixtures.
