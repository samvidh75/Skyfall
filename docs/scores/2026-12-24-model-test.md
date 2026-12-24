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
