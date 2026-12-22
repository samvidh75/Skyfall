# Skyfall 0.17.0 · Workflows

Open Skyfall from the menu bar. Choose Background and use the plus menu beside the input, type a request or hold Control + Option + K. Review drafts and proposed times in the Skyfall panel. Live is optional.

## Try these requests

| Request | Expected result |
| --- | --- |
| Search Gmail for invoices | Launch the Gmail search in the browser. Check the signed-in account. This does not verify any matches. |
| Find emails from orders@example.com in Gmail | Search by sender. |
| Draft a professional email about rescheduling our review to Friday | The selected Gemini or OpenAI API model returns editable text. Skyfall opens Gmail Compose in Chrome using the default account, with no recipients. The compose URL includes the subject and body and can appear in browser history. Check for draft saving after editing. Nothing is sent. |
| Write a LinkedIn post about our new showroom | Edit the text and choose Copy and open. Paste in the correct account and review before publishing. |
| Open Canva | Prefer an installed app or open the web editor. |
| Schedule open Canva tomorrow at 9 AM | Review and click Schedule. Opens the website in your default browser when due under the conditions below. |
| Remind me in 20 minutes to check the design | Review and click Schedule. See the reminder in Skyfall when due. |
| In Photoshop, duplicate the active layer and mask the background. Keep the source intact. | The planner attempts the edit using visible controls and available permissions. |
| Find the last three invoices in Gmail, compare the amounts, then draft a reply without sending it | Requires the desktop planner, a signed-in mailbox and readable results. Check the thread and amounts before using the draft. |

## Limits and setup

- For AI work, choose your provider in Settings → Models. Save the matching API key there. This local preview uses an owner-only, unencrypted Gemini file and Keychain for OpenAI. The two API providers are alternatives. A ChatGPT subscription is separate.
- Standalone writing requests use text only in the draft call. Desktop planning can use screenshots and application text under Skyfall’s sharing settings. Draft cards remain in memory for the session. Copy puts text on the system clipboard.
- The app-specific instructions guide the existing desktop planner in Photoshop, Canva, email, social posting, calendars, spreadsheets and presentations. They are not direct Adobe or Canva API integrations. Tool availability, account access, visible controls and document state affect results. Open the correct document first. Work on a copy.
- The scheduling feature is local, one-shot and uses this Mac’s clock. Keep Skyfall running. Only explicitly confirmed “open” tasks for Canva, Photoshop, Outlook, LinkedIn, Instagram, Gmail, YouTube or Google Calendar can open sites automatically. Other tasks become reminders. Late or busy sessions can fall back to reminders. Review loads the request for you to edit and submit. Cancel or dismiss removes it from local preferences. Avoid private details in reminder titles.
- Draft and website shortcuts do not send or publish. Desktop workflows use the existing action safety checks and are instructed to request approval before submission. Verify the active account, destination and final content.

## Verification

The engine suite passed 2,233 tests with 10 skipped. The targeted workflow run passed 19 tests including the additional simulated Gemini and OpenAI transport check. These tests overlap. One existing flight timing test missed its deadline during the first expanded Swift run. All nine flight tests and the full 734-test Swift rerun passed without adjusting the threshold. The local package passed signing verification, the two-process dummy key check, and the dry-run demo. Four consecutive simulated voice turns also passed using the installed Python engine. Live provider calls, physical speech, private mailbox contents, real social posting and actual graphic edits were not tested.

## Answers and unfamiliar requests in Background mode

Local arithmetic can finish while a question is being answered. A direct question uses only text and can use the last answer for a short follow-up within three minutes. With Gemini, unrecognized requests that reach the secondary decision step can return a direct answer, ask for clarification, or hand the original request to the desktop planner. Commands generated as answer text are never executed. Some command patterns still go straight to the desktop planner.

## Working with design tools

Open Canva or Photoshop on the web in Chrome and select Custom size from the home page. Try “In Canva set the custom size to 1200 by 628 pixels” or “In Photoshop set the custom size to 900 by 600 pixels”. Use one request at a time. The helper checks the current page, edits width and height in pixel mode and leaves the form ready for review. It cannot verify an exported design from these fields. A partial failure can leave one value changed.

During desktop planning, when app notes are enabled, Skyfall can remember which recognized controls appeared after an element press in a named Canva or Photoshop task. This memory is limited to the session and contains only predefined control labels. Coordinate clicks, incomplete accessibility trees and unrecognized labels may provide no learning signal. The planner has to inspect the current screen again before acting.
