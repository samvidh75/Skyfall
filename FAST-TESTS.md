# Historical measurements for Bossmouse 0.15

These measurements are from one Mac. They do not predict performance on a particular website or person's speech.

| Test | Observed result | Scope |
| --- | --- | --- |
| Parsing the example domain and 3,000 URL budget 5,000 times | Median 3.33 μs, p95 3.50 μs | Parser alone, no model or network |
| 3,000 generated HTML responses | 170 ms, four concurrent requests | In-memory responses with network pacing disabled, one 404 and one disallowed path |
| example.com | 200, one page checked | Real HTTPS with pinned address and robots.txt check |
| Voice replay | Four of four sent an early open and then a Dune 3 playback request | Synthetic speech and real bundled Parakeet, task execution intercepted |
| Regression checks | 712 Swift and 551 Python passed | Selected Python suites, 11 documentation checks skipped |

The live replay used macOS speech at 170 words per minute, fed as 20 ms chunks in real time. Timings are seconds from the start of the file. The first request includes speech model startup.

| Voice | Recording duration | Open request | Play request |
| --- | ---: | ---: | ---: |
| Aman | 2.532 | 1.826 | 3.018 |
| Daniel | 3.086 | 1.126 | 3.435 |
| Karen | 2.970 | 1.139 | 3.302 |
| Samantha | 3.023 | 1.144 | 3.368 |

One transcript contained “June 3 movie trailer.” The final route applies a narrow trailer correction. The same phrase was used for tuning and retesting. These results do not measure general recognition accuracy. Run benchmarks/live_replay15.py with the bundled Python and a downloaded Parakeet v3 model to repeat. Run tests/test_fast15.py with pytest for the synthetic crawl, task dispatch and stop checks.

No production site was bulk crawled. No live PageSpeed quota, browser autoplay, hardware mic or room noise test was included. A real 3,000-page crawl has a minimum pacing time of about 6 minutes 15 seconds, plus network and site limits. A technical sample score measures response and HTML signals and cannot support an NSE compliance conclusion.
