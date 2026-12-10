# LongBench v2, every question the site's context holds, on production spark-ds41f:1201: the full-set reference

Date: 2026-12-05, 02:08 to 07:44 CST. Production `spark-ds41f:1201` on spark-eb1a, served at
`http://192.168.2.23:8000/v1` as `deepseek-v4.1-flash` (`max_model_len` 716,800, engine
`0.29.1rc1.dev187+gaf1c01499`, the identity the 12-01 run recorded; the image tag itself is not visible over
HTTP). The API process had started at 22:41 the evening before and served no request until this run's first
probe. The [12-01 run](../2026-12-01-quality-eval-1201/README.md) answered LongBench v2's frozen pilot of 12
questions (9/12); this answers the dataset's whole set as far as the context holds it, **462 of the 503
questions: 300 right (64.9%)**, over HTTP only, one request at a time, under 0.3 requests per second, with
`/metrics` watched throughout.

**This is the site's first run of the full set: the numbers are a reference for later builds, not a
comparison.** The only other figures are the same production's pilot of 12 on 12-01 and upstream `1107`'s
pilot (tp4-ring); they stand beside the twelve pilot questions below.

## Results

| LongBench v2 | Questions | `1201`, this run | `1201` on 12-01 | upstream `1107`, tp4-ring |
| --- | --- | --- | --- | --- |
| Every question the context holds | 462 | **300/462 (64.9%)**: 446 `complete`, 13 `truncated`, 1 `incomplete`, 2 `unparsed-final` | pilot only | pilot only |
| The 12-01 pilot | 12 | **9/12** (75%), the same twelve answers as on 12-01 | 9/12 | 8/12 |
| The frozen held-out set | 45 | 26/45 (57.8%), 43 `complete` | not run | not run |
| The other questions | 405 | 265/405 (65.4%), 391 `complete` | not run | not run |

Of the 462: 300 right, 146 completed and wrong, and 16 without a completed answer. The 16: 13 cut by the
65,536-token allowance (`truncated`: 83K to 420K prompt tokens, 241 to 506 s each, 4,305 s in all), 1 stopped
by the server's repetition detector at 264 tokens (`671b3d9f`, `incomplete`: the model began to echo the
prompt's JSON), and 2 whose final content names no choice (`unparsed-final`: "none of the above" on
`6704a442` and `66ec3644`). None is a serving fault: every request ended 200. Over 462 questions the binomial
standard error of 64.9 % is 2.2 points.

| By domain | Questions | Right | Accuracy | Not completed |
| --- | --- | --- | --- | --- |
| Single-Document QA | 173 | 111 | 64.2 % | 7 |
| Multi-Document QA | 123 | 77 | 62.6 % | 0 |
| Long In-context Learning | 72 | 50 | 69.4 % | 4 |
| Long-dialogue History Understanding | 39 | 25 | 64.1 % | 2 |
| Long Structured Data Understanding | 29 | 19 | 65.5 % | 2 |
| Code Repository Understanding | 26 | 18 | 69.2 % | 1 |

| By | Questions | Right | Accuracy | Not completed |
| --- | --- | --- | --- | --- |
| Difficulty: easy | 179 | 134 | 74.9 % | 7 |
| Difficulty: hard | 283 | 166 | 58.7 % | 9 |
| Length class: short | 180 | 118 | 65.6 % | 3 |
| Length class: medium | 215 | 135 | 62.8 % | 11 |
| Length class: long | 67 | 47 | 70.1 % | 2 |
| Prompt 8K-64K | 190 | 123 | 64.7 % | 2 |
| Prompt 64K-128K | 126 | 75 | 59.5 % | 11 |
| Prompt 128K-256K | 91 | 63 | 69.2 % | 1 |
| Prompt 256K-384K | 31 | 20 | 64.5 % | 1 |
| Prompt 384K-512K | 17 | 13 | 76.5 % | 1 |
| Prompt 512K-651K | 7 | 6 | 85.7 % | 0 |

### The twelve pilot questions

The answer is the same letter as the 12-01 run's on all twelve, so the streaming mode moved none. `1107`
differs on one question (`6719185c`), which is the difference between its 8/12 and 9/12.

| id | Domain | Difficulty | Prompt tokens | Expected | `1107` | 12-01 | This run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 66f61d7d | Multi-Document QA | easy | 256,245 | D | D | D | D |
| 66eefe85 | Multi-Document QA | hard | 29,220 | A | A | A | A |
| 6725e2fe | Single-Document QA | hard | 32,898 | D | D | D | D |
| 66ed2c87 | Long Structured Data Understanding | easy | 16,369 | A | D | D | D |
| 67095b87 | Single-Document QA | hard | 210,993 | D | B | B | B |
| 66f39ac5 | Code Repository Understanding | easy | 99,799 | B | D | D | D |
| 6719185c | Long-dialogue History Understanding | hard | 119,736 | B | A | B | B |
| 6708a096 | Code Repository Understanding | easy | 25,957 | D | D | D | D |
| 66f3a311 | Long Structured Data Understanding | hard | 185,411 | B | B | B | B |
| 66f6a14d | Long In-context Learning | easy | 34,248 | D | D | D | D |
| 67041f08 | Long In-context Learning | easy | 232,041 | C | C | C | C |
| 671b080a | Long-dialogue History Understanding | hard | 39,061 | B | B | B | B |

All twelve are `complete` in all three runs; `66f3a311` again produced 39,698 tokens in 292 s.

## What each request looked like

| | 462 requests |
| --- | --- |
| Request time (send to last byte) | p50 22.9 s, p90 96.1, p99 334.1, max 506.4 (mean 43.3; 3.5 s at the least) |
| Time to first token | server p50 9.68 s, p90 28.52, p99 60.15, max 69.55; on the client's clock p50 9.69, p90 28.74, p99 60.17, max 69.57 (the first SSE event arrives with the first token) |
| Prefill | 9,349 tokens/s on average (p50 9,573; 7,921 to 9,823) |
| Decode | p50 107 output tokens/s, mean 111.4 (81 to 283); 3.59 accepted drafts per draft iteration |
| Output | 1,973,549 completion tokens, 1,968,510 of them reasoning: p50 778.5, p90 9,223; among the 446 completed answers p50 744.5, max 39,698 |
| Prompt | 56,131,094 tokens: the in-scope prompts plus the chat template's 30 on every request; nothing read from the prefix cache (a fresh `cache_salt` per request) |

| Prompt tokens | n | First token p50 / p90 / max (s) | Request p50 / p90 / max (s) | Output tokens p50 / p90 / max |
| --- | --- | --- | --- | --- |
| 8K-64K | 190 | 2.9 / 5.7 / 6.8 | 10.2 / 47.2 / 144.9 | 686 / 5,060 / 17,751 |
| 64K-128K | 126 | 10.6 / 13.0 / 13.6 | 25.9 / 196.2 / 473.3 | 1,730 / 21,352 / 65,536 |
| 128K-256K | 91 | 18.0 / 23.6 / 27.0 | 25.7 / 71.6 / 292.6 | 598 / 5,345 / 65,536 |
| 256K-384K | 31 | 32.2 / 38.2 / 39.3 | 43.1 / 90.0 / 314.5 | 836 / 6,101 / 65,536 |
| 384K-512K | 17 | 46.5 / 52.4 / 55.2 | 54.0 / 101.1 / 506.4 | 289 / 6,334 / 65,536 |
| 512K-651K | 7 | 62.7 / 66.8 / 69.6 | 81.7 / 91.5 / 99.6 | 2,068 / 3,357 / 3,505 |

The server's timing per request is exact, not a histogram quantile: `/metrics` was read just before and just
after each request, and exactly one request completed in between on all 462 (`server.attribution` `own` in
every receipt).

## What production saw

`sample_metrics.py` polled `/metrics` every 5 s from 01:43:18 to 07:44:23 CST (4,329 polls, 0 failures);
`watch.py` supervised all 22 segments and stopped none; the slow-down rule stayed at 3.5 s throughout (its log
holds the start line only). Baseline 01:58:44 to 02:08:39, the ten minutes before the launch: 120 polls, no
request, running and waiting 0 throughout.

| | |
| --- | --- |
| Window | 02:08:41 to 07:43:59 CST: 5 h 35 min 17 s in 22 segments, no pause (the 21 gaps between segments are 1 to 6 s each) |
| Requests, counted three ways | the runner: 462 attempts, 462 finished receipts, no question asked twice; the proxy: 462 inference POSTs forwarded, all 200 (and the one probe before the first segment); the API: 462 requests completed between the read before the first segment and the read after the last, 448 `stop`, 13 `length`, 1 `repetition`, 0 `abort`, 0 `error`, and each of the 22 segments accounted exactly its own requests |
| Rate | 0.0229 requests/s at the API over 20,103 s (82.6 an hour), under the 0.3 cap; the 3.5 s floor bound once (the first question, 2.5 s behind the probe); the least gap between two requests 3.52 s |
| Queue | `num_requests_running` never above 1 and `num_requests_waiting` never above 0 in the window's 4,019 polls; in the 3,973 polls taken while a request was in flight, no other request was ever running or waiting |
| Preemptions, errors | 0 and 0 in the window and since the API's start; no 4xx, no 5xx |
| KV cache | peak 12.4 % |
| Since the API's start (`metrics-final.txt`) | 464 requests: the 462 of this run and the two 16-token probes (449 `stop`, 14 `length`, 1 `repetition`); 0 preemptions; 464 inference POSTs, all `2xx`; 56,131,170 prompt tokens, 1,973,580 output tokens |

**No request other than this run's reached the API:** nothing paused the run (`events.jsonl` has no line),
the same API process served every segment, and the counters moved only by this run's requests. No GPU
temperature was read (no node was reached; the owner's call, as on 12-01).

## Timeline (CST)

| | |
| --- | --- |
| 01:30:22 | Read-only probe: `/health` 200, `/version` `0.29.1rc1.dev187+gaf1c01499`, `/v1/models` lists `deepseek-v4.1-flash` with `max_model_len` 716,800, `/metrics` 75 KB with every request counter at 0 |
| 01:31 to 01:36 | The pinned `data.json` downloaded (465,490,535 bytes, sha256 `15d61c22…`); the request file built: 462 of 503 in scope |
| 01:48 to 02:00 | The runner smoked against a scripted loopback API through the proxy, four runs while the smoke itself was debugged; the last, kept in `runs/smoke-01/`, passed 20 of 20 checks |
| 01:43:18 | Sampler started |
| 01:57:15 | One 16-token streaming request, sent direct: 200, the stream's shape read (reasoning and final content as separate deltas, usage in the last chunk) |
| 02:08:40 | Baseline clean; the pacing proxy and the slow-down rule started; the same 16-token request through the proxy |
| 02:08:41 to 07:43:59 | The 22 segments, below |
| 07:44:03 | Final `/metrics` read; sampler stopped at 07:44:23 |

| Segment | Start to end | Wall | Requests | Right | Mean first token | Exit |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 02:08:41 to 02:21:33 | 771 s | 21 | 12 | 16.6 s | 0 |
| 2 | 02:21:34 to 02:36:52 | 918 s | 21 | 12 | 13.7 s | 0 |
| 3 | 02:36:58 to 02:55:19 | 1,102 s | 21 | 14 | 13.9 s | 0 |
| 4 | 02:55:22 to 03:14:36 | 1,154 s | 21 | 14 | 10.5 s | 0 |
| 5 | 03:14:41 to 03:25:53 | 672 s | 21 | 14 | 12.5 s | 0 |
| 6 | 03:25:54 to 03:37:50 | 716 s | 21 | 14 | 19.4 s | 0 |
| 7 | 03:37:51 to 03:52:46 | 894 s | 21 | 17 | 16.2 s | 0 |
| 8 | 03:52:50 to 04:11:50 | 1,140 s | 21 | 10 | 15.1 s | 0 |
| 9 | 04:11:54 to 04:41:58 | 1,804 s | 21 | 11 | 16.5 s | 0 |
| 10 | 04:42:00 to 05:04:40 | 1,360 s | 21 | 12 | 12.7 s | 0 |
| 11 | 05:04:45 to 05:13:39 | 534 s | 21 | 16 | 10.6 s | 0 |
| 12 | 05:13:43 to 05:27:04 | 802 s | 21 | 11 | 9.4 s | 0 |
| 13 | 05:27:06 to 05:39:54 | 769 s | 21 | 16 | 14.7 s | 0 |
| 14 | 05:39:58 to 05:58:18 | 1,100 s | 21 | 12 | 9.0 s | 0 |
| 15 | 05:58:23 to 06:06:38 | 495 s | 21 | 17 | 8.0 s | 0 |
| 16 | 06:06:40 to 06:24:50 | 1,091 s | 21 | 14 | 9.3 s | 0 |
| 17 | 06:24:53 to 06:37:40 | 767 s | 21 | 11 | 10.5 s | 0 |
| 18 | 06:37:46 to 06:49:54 | 728 s | 21 | 16 | 12.6 s | 0 |
| 19 | 06:49:58 to 07:02:07 | 729 s | 21 | 13 | 13.7 s | 0 |
| 20 | 07:02:11 to 07:11:41 | 571 s | 21 | 13 | 10.4 s | 0 |
| 21 | 07:11:43 to 07:31:41 | 1,198 s | 21 | 15 | 14.8 s | 0 |
| 22 | 07:31:41 to 07:43:59 | 737 s | 21 | 16 | 12.9 s | 10 (the last) |

Every exit is 0 until the last segment's 10 (`run_full.py`: the set is done).

## Scope

"Full" here is every question of the pinned dataset (`zai-org/LongBench-v2@ac35867b`, `data.json` sha256
`15d61c22…`, 503 questions; the 0-shot prompt and the extractor of `THUDM/LongBench@2e00731f`, which `1107`
and 12-01 used) whose prompt this site's context holds untruncated: the catalog's token count of the rendered
prompt, the chat template's 30 tokens and the protocol's 65,536 max tokens within `max_model_len` 716,800,
that is prompts up to 651,234 tokens.

| | Questions | Prompt tokens |
| --- | --- | --- |
| In scope | **462** | 10,250 to 622,977; 56.1M in all |
| Out of scope (all of the dataset's `long` class) | 41 | 664,215 to 4,643,808: 24 Code Repository Understanding, 9 Long In-context Learning, 4 Long Structured Data Understanding, 2 Single-Document QA, 2 Multi-Document QA |

The 41 cannot run without truncating the prompt or cutting the max tokens below the protocol's, so they were
not run; `selection-full.json` lists each with its token count (`out_of_scope`). The set holds the 12 pilot
and the 45 held-out questions of the frozen selection, their prompts byte-identical to the 12-01 request
files: `build_full.py` checks all 503 rendered prompts against the catalog's hashes and those 57 against the
frozen files. The order is the dataset's own.

In scope by domain: Single-Document QA 173, Multi-Document QA 123, Long In-context Learning 72, Long-dialogue
History Understanding 39, Long Structured Data Understanding 29, Code Repository Understanding 26. By
difficulty: 283 hard, 179 easy. By the dataset's length class: 180 short, 215 medium, 67 long. By prompt
tokens: 190 under 64K, 126 from 64K to 128K, 91 from 128K to 256K, 31 from 256K to 384K, 17 from 384K to 512K,
7 above 512K.

## How it ran

The same request as the committed client (`experiments/2026-11-05-answer-quality/evaluate.py`) that produced
`1107`'s and 12-01's pilot receipts: T 0, seed 0, thinking on, `reasoning_effort` high, 65,536 max tokens,
1,800 s timeout, a fresh `cache_salt` per request (cold prefix cache); the same official extractor on the
final content, the same statuses. Two differences, both for the length of the run: the request is sent with
`stream: true` and `stream_options.include_usage`, so the first token's time is on the client's clock (the
graded text is the same final content, which the server streams apart from the reasoning), and it goes
through `pace_proxy.py` (inference POSTs at least 3.5 s apart at the API) with `traffic_watch.py`'s slow-down
rule armed. `run_full.py` asks the questions in segments of 21, one at a time, each segment under `watch.py`
(a queue for three polls, or a preemption, stops it), and appends a receipt to `results/requests.jsonl` the
moment each request ends. Before the first question one 16-token request went through the proxy and its
stream was kept (`results/probe/`).

## Decisions and deviations from the 12-01 method

- **"Full" is the 462 the context holds.** The other 41 run 664K to 4.6M prompt tokens and exceed 716,800
  with the protocol's 65,536 max tokens; the selection protocol does not truncate, so they are listed, not
  run.
- **Streaming, for the first token's time.** The committed client reads each answer as one JSON body, which
  carries no first-token time. The server streams reasoning and final content as separate deltas, so the
  graded text is the same; the twelve pilot questions came out with the 12-01 run's letters (above).
- **Through the pacing proxy.** The questions take seconds to minutes each, so the 3.5 s floor bound once.
- **In segments of 21.** Each segment starts from an idle API, reads `/metrics` before and after every
  request, and checks at its end that the API accounted exactly its own requests. A stop would have lost only
  the request in flight and a resume would have skipped the finished questions; neither was needed.
- **The dataset's own order**, so an interrupted prefix would not have been sorted by length or domain.
- **The chat template's 30 tokens**, measured on the 12-01 receipts and found again on every receipt here
  (`usage.prompt_tokens` minus `prompt_tokens_untemplated`).
- **The request file stays out of Git.** It is 233 MB; `selection-full.json` names it by sha256, and
  `build_full.py` rebuilds it from the pinned `data.json`.
- No GPU temperature was read (no node was reached; the owner's call, as on 12-01). The 55 prompts over
  262K tokens prefill one at a time, 28 to 70 s each.

## Files

| | |
| --- | --- |
| `selection-full.json` | the scope: every question in scope with its domain, difficulty, length class, token count and prompt hash; the 41 out of scope; the request file's sha256 |
| `build_full.py` | renders the pinned dataset and writes the request file (out of Git) and the record |
| `run_full.py` | the client: one segment, its pauses and exit codes |
| `run_all.sh` | the supervisor: input check, baseline, proxy, slow-down rule, probe, the segments under `watch.py` |
| `smoke.py`, `runs/smoke-01/summary.json` | the runner against a scripted loopback API through the proxy, before production: 20 checks |
| `summarize_full.py`, `results/summary.json` | the summariser and everything above |
| `results/requests.jsonl` | one line per request: the grade, the final content, the usage, the client's and the server's timing, what `/metrics` did around it |
| `results/phases.jsonl`, `results/segments/` | one line per segment with its counters; the raw `/metrics` before and after each |
| `results/events.jsonl` | every pause with its reason; no pause occurred, so the file was never written |
| `results/metrics.jsonl`, `results/baseline.json`, `results/metrics-final.txt` | the sampler's every poll; the baseline window; the last raw `/metrics` |
| `results/proxy.jsonl`, `results/traffic.log` | every request the proxy forwarded; the slow-down rule's log |
| `results/chain.log`, `results/driver.log` | the supervisor's log; the runner's and `watch.py`'s transcript |
| `results/probe/` | `/health`, `/version`, `/v1/models` and the raw `/metrics` at 01:30; the two 16-token probes' streams, one direct and one through the proxy |
| `results/private/` | every response with its reasoning; stays local, git-ignored |

Every receipt stays as written, including the misses; nothing was rerun.
