# Contributing to Bossmouse

Start with the [build guide](docs/SETUP.md) and [request flow](docs/ARCHITECTURE.md). Use a branch based on main. Keep changes focused and add a test that reproduces the failure before correcting it.

1. Describe the request and expected outcome. Use synthetic fixtures and disposable documents.
2. Add a regression at the relevant layer. For desktop actions include stale targets, cancellation and missing confirmations.
3. Run the relevant [checks](docs/TESTING.md). Record unavailable dependencies and skipped tests.
4. Update documentation for changed commands, settings and permissions.
5. Review the staged diff for private data, signing materials and unrelated generated files.

In the pull request, identify what changed, how it was tested, what remains unverified and any new data sent to providers. Distinguish actual microphone input from synthetic audio or text. Keep attribution and applicable third-party notices intact.
