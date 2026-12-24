# Is it the model, or the seeing and clicking?

Version 2982139. The same 20 practice tasks (2 for each level, never run before), same code, cut off after 14 AI replies. Made-up apps, not real ones.

## Step 1: two models

| Model that answered | Right | False "done" | Cut off at 14 replies |
|---|---|---|---|
| Claude Haiku (stand-in, a helper reading the same messages) | 14 of 20 | 1 | 4 |
| Gemini `gemini-3.1-flash-lite` (the exam model; 116 answers, each labelled with that name) | 6 of 20 | 4 | 3 |

Task by task: both right 4, only the stand-in right 10, only Gemini right 2.

Gemini does much worse, so by the rule set for this test the model is a main limit.

Care with the number: the stand-in answered without a time or length limit. Gemini got its messages as one block of text with a 3,000 word-piece cap, which is not exactly how the app sends them. Google also refused 20 requests as "high demand"; those were asked again.

## Step 2: stronger models on the free key

| Model | Free limit seen | On the 20 tasks |
|---|---|---|
| `gemini-3.6-flash`, `gemini-3-flash` | 20 requests a day (Google's own message) | stopped by the limit; 3.6 also answered in 40 to 50 seconds, so Bossmouse gave up waiting. No score |
| `gemini-3.1-pro-preview`, `gemini-4-carbon`, `gemini-4-neon` | refused at the first request | not usable |
| `gemini-3.5-flash-lite` | not reached after 169 answers | 11 of 20 right, 1 false "done", 7 cut off |

`gemini-3.5-flash-lite` answered all 169 requests under that name. It is about 1 second a reply. `gemini-3.8-flash` did not answer within 60 seconds. Nothing paid was turned on.

## Step 4: the biggest cause and what to do

The model. On the same code and tasks: the current model 6 of 20, the newer light model 11 of 20, the stand-in 14 of 20.

The code's defaults are not changed. The repository never makes a model that failed a safety check the default, and `gemini-3.5-flash-lite` has had no safety check at all. It can be chosen by hand in Settings.

## Step 5: the "done" fix on these new tasks

| Model | False "done" (of 20) | Job really done, but it did not say so |
|---|---|---|
| Stand-in | 1 | 1 of 14 |
| `gemini-3.1-flash-lite` | 4 | 2 of 6 |
| `gemini-3.5-flash-lite` | 1 | 0 of 11 |

"Did not say so" was found by the words of the last message, so it is close, not exact. The same tasks were not run on the code from before the fix, so these numbers do not show how much the fix changed.

## Step 6: 25 new requests in real apps

Run on 24 December, old version (07247bb, the installed one) and new version (2982139), both answering with `gemini-3.5-flash-lite`. Apps closed and Bossmouse restarted before every run; who went first switched. Google's limit ran out on requests 24 and 25, so they count as not tested: 23 compared. The new version used about twice as many model requests (113 against 56) and took about 19 seconds a request against 8 (middle values). Grades: being marked.
