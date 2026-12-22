# Security and privacy

## What can leave your Mac

Local recognition processes voice on the Mac. The selected planner may receive transcripts, screen frames and application text. Public lookups send queries to external services. Browser actions can leave history or drafts in the active account. Review the selected provider, capture scope and account before starting.

## Permissions

| Permission or choice | What it enables |
| --- | --- |
| Microphone | Push-to-talk, Live and wake listening |
| Speech Recognition | Apple speech paths when selected or used as a fallback |
| Screen Recording | Capturing visible content for screen-based requests |
| Accessibility | Reading and interacting with supported controls |
| Automation | Controlling compatible apps such as Chrome when macOS allows it |

Setup and **Settings → Safety** have independent preferences for quitting one app, closing one identified window and quitting two to five named apps. Leaving a preference off retains confirmation. Enabling it also allows anyone heard during Live to request that action. macOS permissions and app save dialogs remain in effect.

## Credential handling

The default local build enables a Gemini credential file at `~/Library/Application Support/Skyfall/Credentials/gemini`. It is owner-only and unencrypted. Processes running as your account can read it. Exclude it from shared backups and support bundles. Other provider paths can use Keychain. Avoid pasting keys into chat or putting them in source files.

Review local data under `~/Library/Application Support/Skyfall` and logs under `~/Library/Logs/Skyfall` before sharing anything. Never distribute a developer signing keychain. If a key leaks, revoke it at the provider and replace the local copy.

## Reporting

For a security issue, use the repository’s private vulnerability reporting option if available. Otherwise open a minimal public issue requesting a private contact channel. Withhold exploit details, credentials and personal data until a private channel is established.
