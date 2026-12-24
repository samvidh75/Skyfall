# Bossmouse Brain V2: where it stands, 24 December 2026

It is **not solved**. The new brain did a little better than the old one in real apps, but not by enough to call it a win, and it said "done" wrongly more often.

## Real exam (Bossmouse itself, real apps)

25 safe requests, each run on the old version (07247bb) and the new one (9f66ea9), taking turns to go first. The app was set to gemini-3.1-flash-lite. A marker that did not know which version was which graded them.

| | Old | New |
|---|---|---|
| Passed | 8 of 25 | 11 of 25 |
| Partly | 4 | 3 |
| Failed | 13 | 11 |
| Said done when it was not | 6 | 7 |

Request by request: new better on 6, old better on 3, the same on 16. A difference this small could easily be luck.

Weak points of this exam: the apps were not reset between the two runs (leftover text, tabs, history), one helper did the marking and nobody checked it, and each request ran once.

## Practice scores (stand-in model, made-up apps)

Another model answered in place of Gemini, so these are not Bossmouse's own scores.

| Level | First (old brain) | Latest (new brain, 85387ae) |
|---|---|---|
| 1 one clear action | 5 of 5 | 3 of 3 |
| 2 unusual words | 5 of 5 | 3 of 3 |
| 3 find on screen | 4 of 5 | 3 of 3 |
| 4 two or three steps | 2 of 5 | 2 of 3 |
| 5 depends on context | 3 of 5 | 3 of 3 |
| 6 several apps | 4 of 5 | 3 of 3 |
| 7 change of mind | 2 of 5 | 1 of 3 |
| 8 unknown app | 5 of 5 | 1 of 3 |
| 9 long job with rules | 1 of 5 | 2 of 3 |
| 10 everything together | 1 of 5 | 1 of 3 |
| All | 32 of 50 (64%) | 22 of 30 (73%) |
| Said done when it was not | 2 | 1 |

The two columns use different tasks, and 3 tasks per level is too few to judge a level. Level 8 got worse and was not gone back to. Practice was much easier than the real exam (73% against 44%), so practice results do not carry over to real use.

The logic tests (scripted replies, no AI) pass almost everything. They test the recovery code, not the thinking.

## Three biggest weaknesses

1. **False "done".** 7 of 25 real requests. This is worse than failing.
2. **Real apps.** Most real misses were acting in the wrong place, not seeing something, or misunderstanding. None of the 4 multi-step requests passed on either version.
3. **Long jobs.** The brain often does one action per AI reply. 5 of the 8 latest practice failures ran out of the 14 replies the test allows.

## Not proven

- Any practice score with real Gemini (`./practice --score` has never run with a working key).
- Fixes made after the latest practice score (carrying on after the AI limit, words in brackets, a second "Confirm") on new hidden tasks.
- The menu tool and table typing in a real Mac app. No voice tests.
- Not built: hidden practice apps written by a helper, and a clear log of "correcting / adding / asking / new".

## Five examples from practice (stand-in model)

1. Very easy, passed (1 AI reply): "In Corners, my yellow piece would be much happier living one square further to the right."
2. Easy, passed (5 replies): "Ugh, whatever, just stick the priciest laptop on Bazaar, a new one, on my wishlist already!"
3. Medium, passed (6 replies): "Type 'Can we meet at 5' to Hannah in Chat, leaving it unsent, and after that type 'Happy birthday' to Omar, also without sending it."
4. Hard, passed (5 replies): "Play 'Fix a flat tyre' on VideoTube" then "No no, not the tyre one, play 'Bread for beginners' and start it from minute 8."
5. Extremely hard, **failed and said done**: compare all new laptops on Bazaar at 50000 or less, write them in an empty sheet as a table, cheapest first, and put the best rated in the cart without ordering. It also closed a tab it should have left open. Another wording of the same kind of job passed.
