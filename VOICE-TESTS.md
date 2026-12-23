# Historical voice tests for Bossmouse 0.14.0

The microphone remains push-to-talk. This release keeps the selected Parakeet v3 engine and uses the installed Canary model to check some noisy English commands. It downloads nothing during recognition. The selected planner can still receive task text and its usual context. Apple on-device fallback has a short vocabulary hint. No new audio service or account was connected.

## What changed

- Local speech can pass the old silence gate at very low levels when several frames have correlated samples and energy variation. Remote transcription keeps the previous silence gate.
- The local decoder reduces stationary noise and low rumble, filters before downsampling and boosts low peaks. Extra work for a second opinion is limited to certain English requests lasting 0.4 to 12 seconds. The extra model consumes memory and can delay replies.
- Speech cleanup recognizes hesitations, repeated command words, selected name variants, explicit app corrections and spoken arithmetic. It skips recognized negation and dictation. This is bounded correction and a planner hint, not a newly trained acoustic model.
- A conflict can produce “Unclear speech. Please repeat.” A blank second result on noisy arithmetic triggers a comparison with the unfiltered waveform. A mismatched result is withheld. Identical mistakes or missing words can still slip through.
- Each microphone hold has a separate identifier. Stop synchronizes with the audio callback before flushing its last chunk. This change was compiled and unit tested as part of the client. No human microphone recording was used for the benchmark.

## Before and after

Both packaged runtimes processed identical 24 kHz mono recordings via Session.listen, including the silence gate, recognition, transcript cleanup and interruption parsing. Task execution was intercepted. The metric is a normalized command match, not word error rate or successful execution. It ignores punctuation, case, optional polite prefixes, equivalent number forms and a redundant “instead of Stickies” suffix. A repeat request counts as a miss.

| Condition | 0.13.0 | 0.14.0 | Median processing time for 0.14.0 |
|---|---:|---:|---:|
| Clean | 40/46 | 44/46 | 103 ms |
| Very quiet | 0/46 | 43/46 | 100 ms |
| Muffled with hiss and hum | 14/46 | 22/46 | 141 ms |

Apple synthetic voices Aman, Daniel, Karen and Samantha read seven development phrases each. Rishi, Moira and Tessa read six different phrases each. The latter set helped identify errors in the final tuning and is not an independent validation sample. Very quiet audio was scaled to a peak of 38 out of 32,768. The stress condition used a 12-sample moving average, seeded Gaussian noise at 24% of the filtered signal standard deviation and a 95 Hz hum at 40%. These are artificial conditions. The results do not estimate accuracy for a particular person, medical condition, headset, language or accent.

The noisy condition is still the weakest. Twelve of 46 samples produced no command and twelve produced a different normalized command. One test that initially interpreted 72 as 73 now requests repetition and dispatches nothing. Synthetic silence, constant offset, faint random noise and a low-level steady tone also dispatched nothing. No live user recording, online planner performance or comparison with ChatGPT was tested.
