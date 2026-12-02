# vLLM 0873, prefill chunks of 4,096 beside decode streams, screened on the 1129 stack (2026-11-30)

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commits `2c673b4b4` and
> `43f40cdc9`) and re-homed here unchanged except for this note. It ran on the spark-eb1a site's
> production of 2026-11-30 (`spark-ds41f:1129`, the site's image of candidate-77's stack with its
> own collective cap), whose frozen recipe and `release-eb1a` suite are that fork's
> (`releases/spark-ds41f-1129/`, `config/suites/release-eb1a.json` there); the six-step screening
> suite is kept here as `sched-yield-screen.json`, the 11-29 record it compares against under
> `../2026-12-01-sched-yield-qual/reference-1129/`. `0873` is
> `../2026-11-30-sched-yield/vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch`.

**Verdict: do.** With the patch's `scheduler.py` bind-mounted over production 1129's, the
worst decode wait beside a 131K prefill falls from 1.81-2.03 s to 0.70-0.82 s (both boots,
against both boots of the 11-29 record: -58 to -62 %), the decode step p90 from 1.78-1.85 s
to 0.60-0.65 s, and a short request's time to first token beside that prefill from 1.3-2.3 s
to 0.6-0.94 s. Solo prefill (-0.3 to +0.3 %), c8 (the same against the record and against
the unpatched production container the same afternoon) and c16 (275.2-275.3 against 275.7
tok/s on that container) do not move. The cost is the long prefill itself beside decode
streams: 131K at 4,361-5,220 tok/s against 6,907-7,506 (-30 to -41 %; 17-19 s becomes
25-30 s beside 3-15 streams), and under a stream of short turns the long prompt's first
token comes 6-19 s later, while the short turns beside it wait half as long for theirs (at
most 2.06 -> 0.97 s) and decode 1.8x faster. The patch changes scheduling only; the image
arm can enter the promotion gates (release tests in the image, the determinism gate,
`release-eb1a` on two boots) with these costs named.

Window: the owner's maintenance window of 2026-11-30, 13:32-15:40 UTC on spark-eb1a, under
the head's `~/spark-hold.json` (kept, heartbeat refreshed; the window stays the owner's).
Everything ran from the head's checkout; scripts, logs and raw runs were in `~/rt1130b/`
there and are copied here under `receipts/`.

## Variable

- **Base**: production, image `spark-ds41f:1129` (the build named `onmain-c77-1`), the
  frozen recipe `releases/spark-ds41f-1129/cluster.json` on `tp4-switched-eb1a`:
  `--max-num-batched-tokens 16384`, `--max-parallel-prefills 1`, `--prefill-yield short
  --prefill-yield-limit-s 10`, `--long-prefill-token-threshold 16288`.
- **Candidate**: the same image with the patched `vllm/v1/core/sched/scheduler.py`
  bind-mounted read-only at `/opt/spark-ds41f/candidate/vllm/vllm/v1/core/sched/scheduler.py`.
  The file is `experiments/2026-11-30-sched-yield/screen/scheduler.py` of
  `aotsukiqx/sched-yield` (patch commit `c294c02d24`, branch tip `808d8e8102`), sha256
  `5a185b1a647ef7717fdd7d0634a23d150e466353e1992f3e08038c302cd0e448`: the vLLM tree
  `ffdd36ee3515`, production's `e7ee039308cc` plus
  [0873](../2026-11-30-sched-yield/vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch).
- **Arm**: `experiments/2026-11-30-sched-yield/screen-1129.json` (the author's; it extends
  the frozen recipe and names the shape). `bin/spark ... render spark-141e` differs from
  production's render by one argument, the `--volume` of that file
  (`receipts/logs/render-*.txt`). The preflight accepted it as it stands
  (`receipts/logs/plan-screen-1129.txt`: `preflight: clean`), so the dev-arm fallback was
  not needed. The arm does not set `VLLM_SERVER_DEV_MODE`; the 11-29 record ran with it.
  In this tree it registers the dev API routers, allows the lazy profiler setup and sets
  `log_error_stack`; nothing of it is on the engine's step.
- **Intended variable**: the scheduler's prefill chunk threshold beside decode streams
  (16,288 below 256K -> 4,096 below 512K when `--prefill-yield short` and a decode is
  runnable), with the two admission rules the patch needs under it. No kernel, numerics or
  sampling change.

## Nodes

Four nodes, one commit each time, `git status --porcelain` empty (`receipts/nodes/`).

| when (UTC)             | commit       | spark-eb1a | spark-141e | spark-a89f | spark-2fe7 | evidence |
|------------------------|--------------|------------|------------|------------|------------|----------|
| 13:20, before anything | `dcebc4d5b`  | clean      | clean      | clean      | clean      | the dispatch's read-only check |
| 13:51, after the relay | `808d8e810`  | clean      | clean      | clean      | clean      | `relay_all.sh` output |
| 14:00, boot 1          | `808d8e810`  | clean, sha | clean, sha | clean, sha | clean, sha | `mount-check-b1.txt` |
| 14:37, boot 2          | `808d8e810`  | clean, sha | clean, sha | clean, sha | clean, sha | `mount-check-b2.txt` |
| 15:23, restore           | `dcebc4d5b`  | clean      | clean      | clean      | clean      | `nodes-back.txt` |

"sha" is the overlay's sha256 `5a185b1a...` read on the node's own copy of the file. The
relay was a bundle of `dcebc4d5b..aotsukiqx/sched-yield` (89,182 bytes, sha256
`aca84da1e0e5b2e9a10313359e39fbc7865d0d496cffb56bb8095986f22f0f8b`), fetched on the head
first, then handed to the three workers (`receipts/scripts/relay_all.sh`).

## 1. The mount took (13:54:28Z, boot A)

`docker exec spark-ds41f sha256sum /opt/spark-ds41f/candidate/vllm/vllm/v1/core/sched/scheduler.py`
on the head, the one `docker exec` of the task, printed `5a185b1a647ef...` (the expected
sha256). `docker inspect` showed the bind on all four nodes
(`/home/colin/nvmodels/spark-ds41f/experiments/2026-11-30-sched-yield/screen/scheduler.py:...:ro`),
the image `spark-ds41f:1129` and the label `experiments/2026-11-30-sched-yield/screen-1129.json`
(`receipts/nodes/mount-check-proof.txt`; the same on boots 1 and 2 without `docker exec`).

## 2. Behaviour changed (stall-11 on the production container, then on the arm)

**The histogram's buckets do not carry chunk sizes in this build.** The dispatch expected
about 32 iterations of 4,096 tokens against about 8 of 16,384 in the increments of
`vllm:iteration_tokens_total`. The increments show something else: a prefill chunk step
produces no output, so it is not observed at all, and the document is observed once, with
its prompt tokens (one observation of about 130,500 in `+Inf` for each of the three documents,
on both arms); a decode step is observed with about 31 tokens for 11 streams, and each probe
with about 580 (`receipts/hist/*-delta.txt`). The expected signature cannot appear. What the
counter does show is the chunk steps as silences, and the stall step's own distribution
shows them as decode waits; both are below.

The one-step suite `receipts/proof-stall11.json` (release-eb1a v4's stall-11, verbatim) ran
on the production container at 13:33 (before it was stopped) and on the arm at 13:54, each
between two snapshots of the histogram and beside a 0.2 s sample of the iteration counter
(`receipts/scripts/proof.sh`, `hist.py`, `sample.py`; `receipts/hist/`).

| stall-11, 131K beside 11 streams       | production 1129 | arm (boot A) | change |
|----------------------------------------|-----------------|--------------|--------|
| silent stretch before the counter moves, a repeat | 8 of 1.6-1.7 s | 32 of 0.4-0.6 s | the chunk steps |
| document's prefill, repeat 1 (first stretch to its first token) | 18.5 s | 28.5 s | +54 % |
| engine iterations counted in a prefill window | 31 / 32 / 38 | 99 / 98 / 109 | |
| worst decode wait (s), repeats | 1.953 / 1.993 / 1.862 | 0.772 / 1.262 / 0.867 | -50 % |
| decode step p90 during the prefill (s) | 1.835 / 1.848 / 1.845 | 0.647 / 0.644 / 0.648 | -65 % |
| decode step p99 during the prefill (s) | 1.857 / 1.855 / 1.861 | 0.710 / 0.702 / 0.786 | -61 % |
| decode step mean during the prefill (s) | 0.641 / 0.628 / 0.596 | 0.310 / 0.308 / 0.307 | -50 % |
| share of decode steps a chunk held     | 0.484 / 0.464 / 0.452 | 0.391 / 0.382 / 0.380 | -18 % |
| prefill 131,072 tok/s under decode     | 6,982 / 6,824 / 6,648 | 4,366 / 4,370 / 4,152 | -37 % |
| short request TTFT p50 (s)             | 1.506 / 1.063 / 1.189 | 0.890 / 0.959 / 0.771 | -30 % |
| short request TTFT max (s)             | 2.307 / 2.163 / 2.118 | 0.981 / 0.993 / 0.939 | -56 % |

The production run is also a same-day A/A against the 11-29 record for this step: by the
table's comparison (`receipts/tables/table-proof-ref-production.txt`, reference ->
production) the two agree on every row (prefill under decode 6,818 against 6,907 tok/s, -1.3
% +- 5.2 %; p90 1.843 against 1.832 s). `table-proof-ref-arm.txt` and
`table-proof-production-arm.txt` are the arm against the record and against production.

## 3. Two boots against the 11-29 record

**Suite.** `bench --suite` cannot select steps and Sonar's `sonar table` refuses two
run of different suites, so the dispatch's subset is a suite of its own,
[sched-yield-screen.json](sched-yield-screen.json) (digest `39165827266c`): six of
release-eb1a v4's nine steps copied verbatim and in its order (c16, c8, stall-3, stall-11,
stall-15, prefill), and the table is `receipts/scripts/by_id_table.py`: `scripts/
sonar_table.py` with Sonar's `suite.compare` paired by step id instead of by position, a
pair whose step definitions differ refused, everything else Sonar's. On the 11-29 receipts
it prints exactly what `sonar_table.py` prints (388 lines, `cmp` clean;
`receipts/tables/table-1129-sonar_table.txt` and `-by_id_table.txt`). Runs:
`bin/spark --cluster-config experiments/2026-11-30-sched-yield/screen-1129.json bench
--suite ~/rt1130b/suites/sched-yield-screen.json --compare none --allow-mismatch
--cool-below 60 --label sched-yield-b<N> --output results/private/suites/sched-yield/sched-yield-b<N>`,
boot 1 from a fresh boot at 13:59 (suite 14:00:36-14:33:29Z, rc 0), boot 2 from a fresh
boot at 14:36 (ready 14:37:57; suite 14:37:59-15:10:47Z, rc 0; all six steps exit 0 on
both). Reference: the 11-29 record
`manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched` (boot 1) with its repeat
`experiments/2026-11-29-site-on-main/receipts/suites/cand-again/release` (boot 2), both
measured on the dev arm of the same image with `--cool-below 60`.

The verdict block of `receipts/tables/table-screen.txt`, each change the mean over both
boots of each:

```
metric                                 change    ±95%   repeat   floor  margin  verdict
c16: decode tok/s, paired              +4.18%   0.32%   +0.02%   0.30%   0.44%  better (both boots of each, reference repeat -0.07%; window tok/s +4.20% ±1.04%)
c16: output tok/s                      +4.24%   1.04%   +0.04%       -   1.08%  better (both boots of each, reference repeat -0.06%)
c8: decode tok/s, paired               +0.13%   0.49%   +0.03%   0.28%   0.56%  same (both boots of each, reference repeat -0.02%; window tok/s +0.31% ±1.32%)
c8: output tok/s                       +0.16%   1.32%   -0.15%       -   1.42%  same (both boots of each, reference repeat +0.14%)
stall-3: prefill 131,072 tok/s under decode  -30.41%   3.90%   -0.07%       -   4.00%  worse (both boots of each, reference repeat -0.20%)
stall-11: prefill 131,072 tok/s under decode  -36.91%   2.20%   +0.20%       -   2.39%  worse (both boots of each, reference repeat +0.34%)
stall-15: prefill 131,072 tok/s under decode  -40.78%   1.56%   -0.26%       -   1.71%  worse (both boots of each, reference repeat +0.14%)
prefill: prefill 32,768 tok/s          -0.11%   0.65%   -0.42%       -   0.86%  same (both boots of each, reference repeat +0.09%)
prefill: prefill 131,072 tok/s         -0.00%   0.42%   -0.31%       -   0.65%  same (both boots of each, reference repeat +0.33%)
prefill: prefill 262,144 tok/s         -0.13%   0.18%   -0.18%       -   0.36%  same (both boots of each, reference repeat +0.29%)
```

Every row the dispatch named, each boot against the record's boot of its own number
(`ref-1129 -> sched-yield-b1`, `-> sched-yield-b2`; "again" is the record's second boot;
the change and its 95 % interval are the pair's):

| row | 11-29: boot 1 / again | b1 (change) | b2 (change) | b1 -> b2 |
|-----|-----------------------|-------------|-------------|----------|
| stall-3 worst decode wait (s) | 1.827 / 1.813 | 0.708 (-61.3 % ±10.2) | 0.696 (-61.9 % ±9.9) | -1.6 % ±28 |
| stall-3 decode step p90 (s) | 1.782 / 1.784 | 0.598 (-66.5 % ±0.4) | 0.599 (-66.4 % ±0.4) | +0.2 % ±0.8 |
| stall-3 decode step mean (s) | 0.577 / 0.572 | 0.251 (-56.5 % ±10.2) | 0.253 (-56.2 % ±10.3) | +0.8 % ±3.2 |
| stall-3 share of decode steps a chunk held | 0.609 / 0.591 | 0.384 (-36.9 % ±27) | 0.388 (-36.3 % ±27) | +0.8 % ±5.7 |
| stall-3 prefill 131,072 tok/s under decode | 7,506 / 7,491 | 5,220 (-30.5 % ±1.3) | 5,217 (-30.5 % ±3.6) | -0.1 % ±5.2 |
| stall-3 short request TTFT p50 / max (s) | 1.435 / 2.207 | 0.639 / 0.902 | 0.673 / 0.936 | |
| stall-11 worst decode wait (s) | 1.977 / 2.032 | 0.786 (-60.3 % ±2.8) | 0.794 (-59.8 % ±2.5) | +1.1 % ±4.5 |
| stall-11 decode step p90 (s) | 1.832 / 1.826 | 0.638 (-65.2 % ±0.3) | 0.640 (-65.1 % ±0.3) | +0.3 % ±0.6 |
| stall-11 decode step mean (s) | 0.626 / 0.633 | 0.306 (-51.2 % ±4.1) | 0.306 (-51.1 % ±4.2) | +0.1 % ±2.0 |
| stall-11 share of decode steps a chunk held | 0.465 / 0.470 | 0.384 (-17.4 % ±2.5) | 0.383 (-17.7 % ±2.0) | -0.3 % ±3.0 |
| stall-11 prefill 131,072 tok/s under decode | 6,907 / 6,931 | 4,361 (-36.9 % ±2.1) | 4,369 (-36.7 % ±2.2) | +0.2 % ±2.2 |
| stall-11 short request TTFT p50 / max (s) | 1.318 / 2.310 | 0.835 / 0.907 | 0.798 / 0.847 | |
| stall-15 worst decode wait (s) | 1.968 / 1.979 | 0.819 (-58.4 % ±2.5) | 0.807 (-59.0 % ±2.6) | -1.4 % ±5.1 |
| stall-15 decode step p90 (s) | 1.821 / 1.822 | 0.646 (-64.5 % ±0.8) | 0.648 (-64.4 % ±0.8) | +0.3 % ±1.1 |
| stall-15 decode step mean (s) | 0.688 / 0.689 | 0.317 (-53.9 % ±3.3) | 0.319 (-53.7 % ±3.1) | +0.5 % ±3.6 |
| stall-15 share of decode steps a chunk held | 0.358 / 0.358 | 0.352 (-1.5 % ±4.2) | 0.354 (-1.1 % ±3.6) | +0.4 % ±2.1 |
| stall-15 prefill 131,072 tok/s under decode | 7,476 / 7,486 | 4,436 (-40.7 % ±1.6) | 4,425 (-40.8 % ±1.5) | -0.3 % ±2.8 |
| prefill 32,768 tok/s (solo) | 9,255 / 9,263 | 9,269 (+0.15 % ±0.56) | 9,230 (-0.27 % ±0.65) | -0.4 % ±0.7 |
| prefill 131,072 tok/s (solo) | 9,697 / 9,729 | 9,728 (+0.32 % ±0.42) | 9,698 (+0.01 % ±0.35) | -0.3 % ±0.4 |
| prefill 262,144 tok/s (solo) | 9,669 / 9,698 | 9,680 (+0.11 % ±0.17) | 9,663 (-0.07 % ±0.16) | -0.2 % ±0.2 |
| c16 output tok/s | 264.2 / 264.0 | 275.25 (+4.20 % ±1.04) | 275.34 (+4.23 % ±0.96) | +0.04 % ±1.2 |
| c8 output tok/s | 207.3 / 207.6 | 207.93 (+0.31 % ±1.32) | 207.61 (+0.16 % ±1.29) | -0.2 % ±1.2 |

The record against its own second boot (`ref-1129 -> ref-1129-again`) is "same" on all of
these rows, and so is `sched-yield-b1 -> sched-yield-b2`.

### The dispatch's bars

| bar | result |
|-----|--------|
| stall-3/11/15 worst decode wait down, against both 11-29 boots and the repeat | met: 1.81-2.03 s -> 0.70-0.82 s (-58 to -62 %, every interval within ±10.2 %), boot against boot the same within ±5 % |
| solo prefill 32K / 131K / 262K not below -3 % | met: -0.11 / -0.00 / -0.13 %, each "same" |
| c8, c16 output tok/s not below -2 % | met: c8 +0.16 % (same); c16 +4.24 %, the record's day rather than the patch (the unpatched production container reads the same 275 tok/s; see below) |
| "prefill under decode" and "share of decode steps a chunk held": record | recorded: prefill under decode -30.4 / -36.9 / -40.8 % (3 / 11 / 15 streams; below the author's -25 %, a cost); share held -36.9 / -17.4 % and -1.5 % (same): it fell, where the author expected a rise |

### c16's +4 % is not the scheduler

c16 reads 275.25 / 275.34 tok/s on the two boots against 264.16 / 264.01 on the record's
(+4.2 %, the paired decode row +4.2 % ± 0.3, beyond the 0.43 % floor). The rows-a-step
block of the table says where it comes from: 7.75 engine steps a second against 7.43, with
the same 35.5 tokens and 47.3 rows a step and the same acceptance by position. It is the
decode step (129 ms against 135 ms), not the schedule: c16's prompts are a few dozen
tokens and prefill in one step with or without the patch, and nothing in 0873 runs on a
decode-only step. The control settles it: after the restore the unpatched production
container ran c16 and c8 (`receipts/c-only.json`, 15:25-15:39Z) and read 275.66 tok/s at
c16, 7.76 steps a second (`receipts/tables/table-control-ref-production.txt`: the record
-> production +4.35 % ± 1.0), and 205.57 at c8 (-0.8 % ± 1.7). Against it the arm is the
same on both rows (`receipts/tables/table-control-production-arm.txt`: c16 output -0.15 %
± 1.19, paired -0.05 % ± 0.02; c8 output +1.15 % ± 1.65): the record's c16 was the slow
one that day, and the patch does not move c16.

## 4. The costs

**The long prefill beside decode streams.** 131,072 tokens prefill at 5,217-5,220 /
4,361-4,369 / 4,425-4,436 tok/s beside 3 / 11 / 15 streams, against 7,491-7,506 / 6,907-6,931
/ 7,476-7,486 on the record: -30.5 / -36.9 / -40.8 %, the document's prefill 25.0 / 29.9 /
29.4 s against 17.4 / 18.9 / 17.5 s. The author's estimate was about -25 %; the
dispatch's bar names anything below it a cost, and this is the cost. The patch paces every
multi-chunk prompt this way whenever a decode is runnable, so on a busy server a long turn
costs 35-40 % more prefill time. The share of decode steps a chunk held fell (0.609 -> 0.384
beside 3 streams, 0.465 -> 0.384 beside 11, 0.358 -> 0.353 beside 15), where the author
expected it to rise: with 4,096-token chunks two decode steps follow every chunk instead of
every full one.

**A long prompt under a stream of short turns** (`receipts/tables/probe-table.txt`;
`receipts/scripts/probe_chain.sh`, `probe_ttft.py`, `probe_table.py`). Three cold 131K
prompts one after another, each with `max_tokens` 1, while short turns (the suite's prompt
set, 256 or 128 output tokens) arrive as a Poisson stream for 120 s; every node below 60 C
first; one run a cell, so these are single draws, not intervals.

| short stream | | production 1129, 13:39-13:51 | arm, boot 2, 15:11-15:22 |
|---|---|---|---|
| 0.35 req/s x 128 tokens (light: 45 tok/s asked) | long prompt TTFT, three in turn | 16.3 / 17.3 / 17.5 s | 23.6 / 23.6 / 27.3 s |
| | short TTFT when sent beside a long prompt: p50 / max (n) | 1.21 / 2.06 s (18) | 0.62 / 0.97 s (34) |
| | a short turn's TPOT beside a long prompt: p50 / p90 | 193 / 267 ms | 107 / 134 ms |
| 0.7 req/s x 256 tokens (the suite's poisson rate; 179 tok/s asked, about the site's capacity) | long prompt TTFT | 17.9 / 31.1 / 38.8 s | 28.5 / 49.6 / 46.7 s |
| | short TTFT beside a long prompt: p50 / p90 / max (n) | 7.74 / 17.5 / 20.1 s (64) | 7.89 / 10.4 / 10.9 s (82) |
| | short TTFT sent otherwise: p50 / max (n) | 0.37 / 11.5 s (28) | 0.21 / 0.28 s (10) |
| 1.4 req/s x 256 tokens (over capacity: short turns queue) | long prompt TTFT | 17.4 / 53.2 / 80.1 s | 30.1 / 72.4 / 120.6 s |
| | short TTFT beside a long prompt: p50 / max (n) | 47.8 / 89.0 s (175) | 53.9 / 89.4 s (175) |

Beside a long prompt the short turns wait half as long for their first token (light
stream: at most 2.06 -> 0.97 s) and decode 1.8x faster; the long prompt's own first token
comes 6-10 s later on the light stream, 8-19 s later at the suite's rate and 13-40 s later
over capacity, where both arms' short turns queue anyway. The long prompt's wait grows
with the short rate as it does without the patch and stays bounded: at the suite's rate
its three prompts took 28-50 s for 32 chunks, under 1.6 s a chunk, so no chunk waited
anywhere near the 10 s yield limit [INFERENCE: from the TTFTs; the probe did not sample
the engine's steps]. The dispatch's question, whether a stream of short turns makes the
long prefill trip the 10 s limit again and again, reads no at these rates; the price is
the stall rows' own, +55 % on the long prompt's prefill at the suite's rate.

**Heat.** The stall steps run four times the chunk steps. Every step began below 60 C on
every node (`--cool-below 60`, 20-85 s of waiting a step); spark-141e, the node without
fan control, read 84.8 / 84.9 C after boot 1's and boot 2's stall-11 and 84.3 C after
stall-15 (`receipts/logs/suite-b1.log.txt`, `suite-b2.log.txt`), against a thermal
slowdown limit about 5 C above the 79 C that stopped the 11-29 run without cooling. The
bench's guard did not trip.

## Deviations from the dispatch

- The step-2 premise: the histogram's buckets do not carry chunk sizes in this build
  (section 2); the proof is the counter's silences and the stall distribution instead.
- The table: `servebench_suite_table.py` does not exist on this branch (`scripts/
  sonar_table.py` is its name here), and it refuses two runs of different suites; the
  by-id variant stands in, validated against the stock output.
- Before production was stopped, three measurements ran against the production container
  (the holder's window, 0 requests running, no other bench): the stall-11 proof and the
  long-prompt TTFT probe at 0.7 and 1.4 requests a second and, light, at 0.35. They are
  the same-day baseline for sections 2 and 4; nothing else touched production before
  `cluster stop` at 13:51.
- The long-prompt TTFT probe (`receipts/scripts/probe_ttft.py`, `probe_chain.sh`) is new:
  two of Sonar's commands beside each other, as the dispatch's "record" of a long prompt's
  TTFT under short turns.
- Boots: `cluster stop --apply --remove --parallel` of the arm, then `cluster start
  --replace --apply --unqualified-shape` (nothing left to replace, so no backup
  containers); the dispatch said `--replace` alone.
- The nodes sat at `808d8e810`, the branch tip (it adds a suite file and a TODO entry to
  `c294c02d24`), not at `c294c02d24` itself.
- The stall steps heat more than the reference's: spark-141e read 84.8 C after boot 1's
  stall-11 and 84.3 C after stall-15 (every step still began below 60 C on every node).
- After the restore, c16 and c8 ran once more on the production container (15:25-15:39Z,
  13 minutes) as the control for c16's +4 % against the record; production stayed up
  throughout, idle (0 running) before and after.

## Restoration

`restore.sh b2` (`receipts/scripts/restore.sh`, 15:22:55-15:24:41Z):

- the arm's containers stopped and removed with the arm's profile (`cluster stop --apply
  --remove --parallel`, rc 0; `receipts/rc/stop-b2.txt`);
- every node `git checkout --detach dcebc4d5b`: `dcebc4d5b dirty=0` on all four
  (`receipts/nodes/nodes-back.txt`);
- `cluster start --replace --apply` from `config/cluster.json`: rc 0, API ready at +85 s
  (15:24:29Z; `receipts/rc/start-production.txt`);
- `doctor --live` against `config/cluster.json`: rc 0, "configuration OK; live cluster
  matches with 6 warnings" (`receipts/rc/doctor-production.txt`,
  `receipts/logs/doctor-production.log.txt`); the warnings are the site's standing
  recommendations (64 KB-page kernel, memory-saver, wireless off, fan control, idle
  desktop services, weight-shard defragmentation), no error;
- `/health` 200 and `/v1/models` 200; `docker ps` on all four nodes `spark-ds41f
  spark-ds41f:1129 Up`, labelled `config/cluster.json`, each node at `dcebc4d5b` and clean
  (`receipts/nodes/restore-health.txt`, `restore-docker-ps.txt`);
- the hold kept: heartbeat refreshed, its rule and current line say production is back
  since 15:24 UTC and the window is the owner's to close (`receipts/nodes/hold-final.json`).

The service was left up; after the restore, and before the receipt, the unpatched
production container ran c16 and c8 once (`receipts/c-only.json`, 15:25:23-15:39:10Z,
rc 0; `receipts/runs/sched-yield-base/prod-c/`), the control of section 3, with the
hold's current line saying so. The hold's last state is `receipts/nodes/hold-final.json`.

## Files

- `sched-yield-screen.json`, `receipts/proof-stall11.json`, `receipts/c-only.json`: the suites.
- `receipts/scripts/`: what ran on the head, in this order: `hold.sh` (the hold's heartbeat,
  note and current line), `relay.sh`/`relay_all.sh` (the bundle), `run_step.sh` (a detached
  step with its rc file), `proof.sh`, `hist.py`, `sample.py`, `series_steps.py` (the
  histogram, its sample and the silences), `boot_suite.sh` (a boot, its mount check and the
  suite), `probe_chain.sh`, `probe_ttft.py`, `probe_table.py` (the TTFT probe),
  `cool_wait.sh`, `by_id_table.py`, `restore.sh`, `status.sh`.
- `receipts/rc/`: every step's start, end and exit code. `receipts/logs/`: the bench,
  start, stop, restore and probe logs (`.log.txt`; the repository ignores `*.log`) and the
  renders; `receipts/tables/`: the tables (the 11-29 validation, the two boots, the proof,
  the control, the probe).
- `receipts/hist/`: the snapshots, samples and increments of the proof runs.
- `receipts/probe/`: the TTFT probe's runs (the summary, the run's per-request table, the
  prefill's samples).
- `receipts/nodes/`: the pre-state, the mount checks, the nodes after the restore, the
  restored service's health and `docker ps`.
- `receipts/runs/`: each suite run's `suite.json`, `conditions.json` and step results
  (the production proof, the arm's proof, boots 1 and 2, the production control).
  The arm's container logs (four a boot) stay in `~/rt1130b/logs/` on the head.
