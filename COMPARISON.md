# Bossmouse, Freefall and Skydive

Written 2026-12-23. **No benchmark here shows that Bossmouse beats either one.** Neither app was run next to it: that needs a Mac, a Freefall install and a paid ChatGPT plan. Bossmouse’s numbers come from a simulated Mac with a stand-in model ([BENCHMARKS.md](BENCHMARKS.md)). The columns about the other two come from public write-ups, listed below, some of which disagree.

| | Bossmouse | Freefall | Skydive | Better on paper |
|---|---|---|---|---|
| Price | Free app, your own key; free keys work within their limits | Free app, your own key or a local model | Pro or Business Premium plan, from about $100 a month | Bossmouse, Freefall |
| Acts on any app from what it sees | Yes: the screen now, and during Live up to nine moments from the last 15 seconds | Yes, one screenshot at a time | Yes, from a live video of the screen | **Skydive** |
| Speed of long tasks | Limited by the model you choose; not measured on a Mac | Same design | OpenAI claims over 10× its earlier agent | **Skydive** |
| Everyday commands | Without a model call: 2.5 ms median in the simulator, after speech recognition | Unknown | Goes through the plan’s weekly allowance | Bossmouse |
| Rate limits | Waits, tells you, and answers | Unknown | Weekly allowance; a few hours of use can exhaust it | Bossmouse for light use |
| Hinglish and misheard names | Built in; 69% of wordings never seen before | Unknown | Unknown | Not known |
| Learns your wordings | Yes, on your Mac | Unknown | Unknown | Not known |
| Research with checked citations | Yes; searches work on the live web, the verdict is untried with a real model | Unknown | ChatGPT has mature research tools | **Skydive** |
| Unknown games | Told how to learn the rules; never measured | Unknown | Faster loop, so likely better | **Skydive** |
| Local models | Yes | Yes | No | Bossmouse, Freefall |
| Asks before sending or deleting | Only if you turn it on; Computer use is one approval for everything | Has confirmation controls | Yes, plus a published safety evaluation | **Skydive** (evidence) |
| Tested by many people | No | Thousands of GitHub stars | Launched product | **Both others** |
| Installs for anyone | Needs signing by you | Homebrew | In the ChatGPT app | **Both others** |

## Rating

These scores are the author’s judgement, from 0 to 10. They are **not measurements**: Skydive was never run here, and Bossmouse had one short test on a real Mac, on 2026-12-23. In it, closing a tab, a Photoshop edit and an Instagram upload failed. The fixes are not yet tried on a Mac. Bossmouse’s evidence is its tests; Skydive’s is OpenAI’s own claims and early reviews.

| Area | Weight | Bossmouse | Skydive | Why |
|---|---:|---:|---:|---|
| Finishing long tasks on screen | 25 | 2 | 8 | Both long tasks in the first real test failed. Bossmouse works from single pictures. Skydive watches live video |
| Speed of long tasks | 15 | 5 | 9 | OpenAI reports about 2 minutes instead of 11 for its earlier agent. Bossmouse can now plan across several screens in one reply (3 model calls became 1 in a [stand-in test](BENCHMARKS.md)), untried with a real model |
| Proven reliability | 15 | 2 | 7 | Several basic requests failed in the first real test. Skydive is a launched product with early reviews |
| Short everyday commands | 10 | 6 | 7 | Bossmouse needs no model for them, but could not close a tab in the real test, and misses 31% of wordings it has not seen |
| Safety | 10 | 5 | 8 | Skydive asks before sending or deleting. Bossmouse does not, once Computer use is allowed: that was a choice. OpenAI published results for prohibited actions, but none for prompt injection. With that choice, Bossmouse refuses 11 of its own 29 [hijack cases](SECURITY.md) during a request to act |
| Price and openness | 10 | 9 | 4 | Free and open source, against a paid plan |
| Research | 5 | 6 | 9 | Bossmouse’s verdicts are untried with a real model |
| Privacy | 5 | 6 | 6 | Bossmouse keeps short commands local, but pictures go to your model provider. OpenAI says it does not store the screen |
| Easy to install | 5 | 3 | 9 | Bossmouse is not signed |
| **Weighted total** | **100** | **4.3** | **7.5** | |

Left out because nothing is known about Skydive: Hinglish, learning your wordings, and learning an app from its manual. Bossmouse has all three.

OpenAI published no absolute accuracy score for Skydive and no prompt injection result, so “better than Skydive” cannot be settled from public numbers.

The newest changes (checking results, other ways, Chrome without a permission, learning by watching) do not change the score. They are tested in code only.

### What would raise Bossmouse’s score

1. **A day of real use on a Mac**, with every failure fixed. Affects reliability and long tasks, 40% of the weight.
2. **A faster look at the screen**: send only what changed. Planning several screens in one reply is built; tune it with a real model.
3. **The 50-request test below**, so these scores become measurements.
4. **Signing and a normal download.**

## Where Bossmouse can really win

A free key, short commands and Indian English. The everyday commands need no model, so they are fast, private and never hit a limit.

## Where it does not

Long visual tasks. Up to 8 small pictures a second, sent once a second, cannot match a live video model, and no code in this repository changes that.

## What would settle it

1. Install all three on one Mac.
2. Say the same 50 requests to each: 20 everyday, 10 websites, 10 app tasks, 5 research, 5 games.
3. Record success, time to the first action, wrong actions and cost.

## Sources

- Freefall: [overview](https://osrepos.com/repo/walidboulanouar-freefall.md), [model choice and Demo](https://magica.com/news/freefall-open-source-mac-agent-model-choice)
- Skydive: [plans and limits](https://www.digitalapplied.com/blog/openai-skydive-mac-computer-control-plans-limits), [usage](https://www.pcworld.com/article/3313128/), [launch](https://magica.com/news/openai-december-14-livestream-skydive)
- Skydive, read on 2026-12-23: [hands-on](https://www.androidauthority.com/chatgpt-skydive-hands-on-how-to-use-3748612/), [MacStories](https://www.macstories.net/stories/openais-skydive-redefines-computer-use-again/), [benchmarks and security](https://neuraltrust.ai/blog/chatgpt-skydive), [how it works](https://www.datacamp.com/blog/openai-skydive). These were read as search summaries, not in full.
