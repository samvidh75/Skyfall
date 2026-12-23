# Troubleshooting

Start with one disposable document, one normal Chrome window and one Bossmouse process. Disable Live before changing inputs or restarting.

| Symptom | Check | Recovery |
| --- | --- | --- |
| Speech is ignored | Check microphone input, model availability and the Live indicator. | Type the same request. If it succeeds, retry with push-to-talk and compare the final transcript. |
| Canva becomes “Canvas” or another name | Check the recognized words and the selected tab. | Try “Switch to the Canva tab.” After a misheard switch, use “I meant the Canva tab.” Short or unfamiliar names can still fail. |
| The wrong app is identified | Check which window is physically under the panel and whether screen access is enabled. | Bring one window forward, reopen the panel and ask again. Include the app name if the view is ambiguous. |
| Live does not say “Watching your screen” | Check that a Google model is selected, that Watch the screen during Live is on in Settings → Privacy, and whether the Gemini key is at its limit. | Restart Live. Questions about the screen still work from single pictures. |
| The wrong Chrome tab stays visible | Check for duplicate tab titles, another Chrome profile or a modal dialog. | Say the full tab title. Verify the active address before editing or closing anything. |
| Editor cannot set dimensions | Check sign-in, selected site, pixel units and visibility of both fields. | Open Custom size or New from the editor home page. Clear any blocking modal yourself. Inspect the fields before retrying. |
| A queue stops | Look for an unanswered question, missing target or unverified native action. | Check completed work and submit only the remaining items. |
| A model reports a quota error | Use “Check Gemini status” and inspect the provider dashboard. | Bossmouse waits out short limits by itself. A used-up daily quota resets at midnight Pacific time. Slow responses alone cannot establish quota exhaustion. |
| A quote or headline looks stale | Compare ticker, exchange, session, source date and timestamp. | Request a specific listing. Check the provider directly before relying on the result. |
| A build fails | Check the Swift and Python versions, disk space, dependency downloads and signing identity. | Record the first error. Do not regenerate a signing identity or disable signature checks as a first response. |

## Report a reproducible problem

Give the app version, macOS version, input mode, exact sanitized words, expected result, observed result and approximate time with timezone. Separate the time until the first response from the time until the action was verified. Include a sanitized screenshot only when it adds evidence. Never post API keys, private audio, account details or raw diagnostic archives.
