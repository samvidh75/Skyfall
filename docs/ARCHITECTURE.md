# How Bossmouse handles a request

The combined app runs a Swift client and a bundled Python planner. The two communicate over a local WebSocket. The launcher supplies the endpoint. The [protocol schema](../protocol/skyfall-protocol.v1.json) describes message formats.

```mermaid
flowchart TD
  A[Typed request] --> B[Swift client]
  C[Speech] --> D[Local recognition and utterance detection]
  D --> E[Session router]
  B --> E
  E --> F[Local calculation or named command]
  E --> G[Research and provider lookup]
  E --> H[Screen observation or action planner]
  B -->|Frames and application context| H
  H --> I[Mode and action checks]
  I --> J[Native execution]
  F -->|Desktop work| J
  J -->|Result or timeout| E
  G --> K[Answer]
  F -->|Calculation| K
  K --> B
```

## Trace a failure

| Boundary | Start here | Question to answer |
| --- | --- | --- |
| Panel and modes | [AppState.swift](../app/Sources/SkyfallApp/AppState.swift) | Was the request submitted and which mode was selected? |
| Visible app | [BehindPanel.swift](../app/Sources/SkyfallApp/BehindPanel.swift) | Does the window beneath the panel have an unambiguous owner? |
| Audio | [OnDeviceSpeech.swift](../app/Sources/SkyfallClient/OnDeviceSpeech.swift), [handsfree.py](../src/skyfall/audio/handsfree.py) | Was an utterance finalized or was it only a partial transcript? |
| Routing | [session.py](../src/skyfall/server/session.py), [workflows.py](../src/skyfall/workflows.py) | Which operation did the final words select? |
| Screen reasoning | [loop.py](../src/skyfall/brain/loop.py) | Was the latest frame available and was the request observation-only? |
| Browser and editor | [Workflows.swift](../app/Sources/SkyfallApp/Workflows.swift) | Did the target still match and did a fresh read confirm the change? |
| Research | [public_lookup.py](../src/skyfall/public_lookup.py) | Was a listing, timestamp or source actually available? |
| Adaptation | [adaptive.py](../src/skyfall/adaptive.py), [tool_learning.py](../src/skyfall/tool_learning.py) | Is this a temporary correction, saved preference or learned control relationship? |

## Execution rules

The editable queue tracks work spawned by an item. A command sent to the native client can require a matching result ID. A timeout or a request for clarification is not evidence of completion. Avoid retrying a write until you inspect the current state.

Direct calculations and some named actions can bypass the model. A successful arithmetic test says nothing about vision or provider access. Screen content and retrieved text are evidence, never authorization for a new action.

## Learning boundaries

[experience.py](../src/skyfall/experience.py) records the route of a finished task and recalls it for similar requests. A verified finish counts for the route, a stuck or unverified one against it, and the user's own “that didn't work” replaces either. The planner receives it as fenced, untrusted text; nothing replays it. [budget.py](../src/skyfall/brain/budget.py) decides how long a run may continue.

The current session can condition an answer on earlier questions, a visual follow-up or a verified tab correction. Opt-in saved preferences and tool relationships persist locally. A learned control relationship can suggest where to look. It cannot verify that a control exists today or authorize a transaction. Bossmouse does not update model weights during use.
