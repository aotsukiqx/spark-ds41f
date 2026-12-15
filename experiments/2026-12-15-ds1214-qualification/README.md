# Qualification of the 1214 weights on the production 1201 image (spark-eb1a)

Status: window run on 2026-12-15 (production 1017 stopped 06:37:45 UTC, serving again about 09:51 UTC).
Every figure under Results is read from the receipts under `receipts/`. The window commit is
`7a20e793d2d1613d4e20e69f281430f23d18a3f8` on `aotsukiqx/ds1214-qualification-window`: `cf898440` plus the dev arm
`tp4-switched-1214-dev.json` that the release suite needs (Window notes, item 5).

## Purpose

DeepSeek-V4.1-Flash-1214 is on every node at `~/nvmodels/DeepSeek-V4.1-Flash-1214`. The question is
whether the production image `spark-ds41f:1201` (image id
`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`) serves it correctly and
steadily with no image change and no code change, and how its throughput and quality sit beside the
1017 weights production serves today. A pass qualifies 1214 on this stack; switching production to
it is another step with its own gate (`config/cluster.json` is not touched here).

## Design: the weights change, nothing else

This is a self-qualification of new weights, not an A/B of two builds. The arm
`tp4-switched-1214.json` overlays the production shape `tp4-switched-eb1a` of `config/cluster.json`
and adds one model entry (`set.models` merges, it does not replace: `scripts/recipe.py`
`overlay` calls `_merge`, and `_merge` recurses into dictionaries). Its `bin/spark render` differs
from the production render by one token, `/hub/DeepSeek-V4.1-Flash-1017` becoming
`/hub/DeepSeek-V4.1-Flash-1214` (`receipts/prep/arm/`). The site arm
`experiments/2026-11-29-site-on-main/tp4-switched.json` was not used: it renders `spark-ds41f:onmain-c77-1`,
an image the 2026-12-15 disk cleanup removed, and it carries no 8,192 prefill tier.

Because the weights change, the outputs change: the four recorded temperature-0 digests of 1017 are
not a reference. The determinism judge is internal to 1214: within one boot the two repeats of each
tool agree, and the second boot's six runs equal the first boot's one by one. Throughput is recorded
as 1214's own reference, with one hard line from the 1017 reference
(`manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`, label `1201-8192`): c8 and c16 output
tok/s may not fall more than 10 % below 208.12 and 274.94 (187.3 and 247.4). Quality (tool-eval-bench,
LongBench v2's 12-question pilot) is the first score of 1214 on this site, beside 1017's 92 and 9/12,
and is not a gate.

## The Engram trap and the two deletions

1017 and 1214 carry Engram tensors of the same shape and byte length. The reader
(`vllm/models/deepseek_v4_1/common/engram.py`, `open_disk_rows`) reuses a packed file that exists with
the expected number of bytes, whatever weights produced it. A start of 1214 over 1017's files, or
of 1017 over 1214's, would serve one version's weights with the other's tables and log nothing.
So `scripts/drop-engram-packed.py` runs on every node twice in the window: before the first 1214
start (1017's files) and before production 1017 returns (1214's files, done by `scripts/restore.sh`).
Each start that follows a deletion must log eight `Engram packed rows ... reused=False
written_bytes=<positive>` lines (two a node); 1214's second start, with no deletion, must log
`reused=True written_bytes=0` eight times. The script refuses while any container with the
`spark.cluster-config` label runs, refuses anything but regular files of the two expected names in
the one expected directory, and refuses a real path under the 1017 weights, the 1214 weights or
`~/dsv41-engram` (`tests/test_ds1214_drop_engram_packed.py`; `scripts/mutation_check.py` shows each
guard is under test).

## Files

| | |
| --- | --- |
| `tp4-switched-1214.json` | the arm |
| `tp4-switched-1214-dev.json` | the arm plus `VLLM_SERVER_DEV_MODE=1`: what the release suite and the quality run were served from (added during the window, `7a20e793d`) |
| `window-brief.md` | the window's task for a one-off worker (ten steps, timetable, pre-authorised deviations) |
| `scripts/drop-engram-packed.py` | removes one node's packed Engram files, with the guards above |
| `scripts/restore.sh` | re-entrant restoration of production 1017: stop, checkouts back, move failed-start logs out, delete, start, verify |
| `scripts/restore_sim.sh` | offline simulation of `restore.sh` over seven entry states |
| `scripts/det_compare.py` | the determinism judge over the six runs of one or two boots |
| `scripts/suite_lines.py` | a `release-eb1a` run against the 1017 reference with the hard line |
| `scripts/brief_check.py` | offline check of the brief: `bash -n`, stdin discipline, verbatim commands, the stop gate's three refusals |
| `scripts/mutation_check.py` | mutation check of the drop script's guards |
| `receipts/` | one directory a step, each with what the window worker puts there; `receipts/prep/` is the preparation's own evidence |

## Results

Window of 2026-12-15 on spark-eb1a, spark-141e, spark-a89f and spark-2fe7 at the window commit above. The hold was
written at 06:37:00 UTC, production 1017 was stopped at 06:37:45 UTC and serving again about 09:51 UTC (3 h 13 min);
the hard line, production back by 11:06:59 UTC, was not reached. Three starts of 1214 (one from the production-shape
arm, two from the dev arm) and one of 1017. Every figure below is read from the receipts under `receipts/`.

### Startup and Engram

| | value |
| --- | --- |
| First 1214 start (production-shape arm, after the eight 1017 files were removed): `cluster start` rc, API ready at | 0; +117.6 s (06:43:38 to 06:45:48 UTC) |
| Containers created this start (four nodes) | created 06:43:56 to 06:43:57 UTC, `running true`, image `spark-ds41f:1201` (`sha256:c289f4fe…58f`), profile the arm |
| Command line names `DeepSeek-V4.1-Flash-1214` (four nodes) | yes: `1 /hub/DeepSeek-V4.1-Flash-1214` on each node; `/v1/models` root `/hub/DeepSeek-V4.1-Flash-1214` |
| `Engram packed rows`: `reused=False` lines / `written_bytes>0` / `reused=True` | 8 / 8 / 0; `written_bytes` equals `bytes` on every line (26,214,780,928 and 26,215,489,536 on rank 0, the other ranks within 90 KB of these) |
| `pack_s` (eight values: layer 1 and layer 14 a node) | spark-eb1a 13.48 / 24.91, spark-141e 13.54 / 23.43, spark-a89f 13.53 / 17.99, spark-2fe7 13.49 / 20.77 (141.1 s in total) |
| Starts of 1214 from the dev arm, nothing removed: `reused=True` lines / `written_bytes=0` / `reused=False` | first (07:05:44 UTC, API ready +86.9 s): 8 / 8 / 0; second (08:12:49 UTC, +142.2 s): 8 / 8 / 0 |
| 1017 restored (after the eight 1214 files were removed): `reused=False` lines / `reused=True` / `written_bytes=0` | 8 / 0 / 0; `pack_s` spark-eb1a 15.41 / 13.71, spark-141e 16.24 / 13.83, spark-a89f 16.98 / 13.77, spark-2fe7 14.36 / 13.74; API ready +113.1 s; `restore.sh` exit 0, every check PASS, `doctor --live` "configuration OK; live cluster matches with 6 warnings" (the six are the site's standing recommendations) |
| sha256, first 16 digits, of the files removed | 1017's, identical in 1.3 and 4.1: spark-eb1a `9871f52eddddfa79` / `38dfc5689687aa5b`, spark-a89f `11ec63f66587742a` / `e02502c87044568c`, spark-2fe7 `b2ca69ca23d169cd` / `ad1158b5fcb0a13f`, spark-141e `ffcd97a354a9c6bb` / `d7dbfa427bcc7446`. 1214's, at the restoration: spark-eb1a `d3e5abbd10d0d07b` / `eef407cb90bee010`, spark-141e `599219b11cf91690` / `356dc1561c7c4193`, spark-a89f `a92decfded602ef8` / `0f9901cc7e777b38`, spark-2fe7 `bcf42354b7d076aa` / `73d6a87a4964ff1b`: the same byte counts as 1017's, other contents |

Receipts: `receipts/04-2-boot1/`, `receipts/04-2b-boot-dev1/`, `receipts/04-5-boot2/`, `receipts/06-restore/6-restore.txt`,
`receipts/01-precheck/engram-before.<node>.txt`, `receipts/04-1-drop-1017/`.

### Determinism (six runs on each of three boots)

Boot 1 is the production-shape arm (`det-b1`), boots 2 and 3 the dev arm (`det-b2`, `det-b3`). Every run on every boot:
`identical=True tokens=192`. The four digests of a run (the first 12 hex digits of `reference_sha256`, `long_sha256`,
`reference_text_sha256`, `long_text_sha256`) are the same on the three boots:

| run | digests (12 hex), the same on boots 1, 2 and 3 | within each boot | across the boots |
| --- | --- | --- | --- |
| lp1 | `2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858` | lp1 = lp2 | equal on the three boots |
| lp2 | `2567aa0de3e2 c79510cd8176 a36a043998d3 12c78acb1858` | | |
| txt1 | `a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858` | txt1 = txt2 | equal on the three boots |
| txt2 | `a36a043998d3 12c78acb1858 a36a043998d3 12c78acb1858` | | |
| r6g_lp | `2567aa0de3e2 cbd044b27e93 a36a043998d3 0f1b2a04fb7b` | | equal on the three boots |
| r6g_txt | `a36a043998d3 0f1b2a04fb7b a36a043998d3 0f1b2a04fb7b` | | |

`det_compare.py` exit 0 three times: `within det-b1: both repeats equal`, then `across det-b2 and det-b1: every run
equals its counterpart`, `across det-b3 and det-b1: …` and `across det-b3 and det-b2: …` (`receipts/04-3-det-b1/4-det1.txt`,
`receipts/04-6-det-b2/4-det2.txt`, `receipts/04-6b-det-b3/4-det3.txt`; the raw runs under each directory's `det-b*/`).
The suites' model step agrees between the two suite boots: `greedy responses identical: 256/256`, `outputs_sha256
3a9303426d15…` and perplexity 1.28401 on both (`receipts/06-restore/6-tables.txt`).

### release-eb1a against the 1017 reference (output tok/s; hard line c8 187.3, c16 247.4)

Both runs from the dev arm with the reference's flags (`--compare none --allow-mismatch --cool-below 60`); suite
digest `4dd968266ceb…` on both runs and on the reference. 1214-b1: 07:20:36 to 08:12:22 UTC. 1214-b2: 08:28:09 to
09:17:58 UTC. No step was halted by the thermal guard (the warmest reading before a cooling wait was 85.9 °C on
spark-141e); no row is unmeasured.

| step | 1017 reference | 1214-b1 | change | 1214-b2 | change | b1 to b2 | hard line |
| --- | --- | --- | --- | --- | --- | --- | --- |
| c8 | 208.12 | 208.11 | −0.0% | 207.72 | −0.2% | −0.18% ±1.17%, same | ok / ok |
| c16 | 274.94 | 275.52 | +0.2% | 274.82 | −0.0% | −0.25% ±0.84%, same | ok / ok |
| poisson | 180.28 | 179.89 | −0.2% | 179.85 | −0.2% | −0.02% ±20.12%, same | |
| grid: decode geometric mean over 20 shapes (ms) | | +0.30% ±0.09%, slower | | +0.30% ±0.09%, slower | | −0.00% ±0.10%, same | within the recorded A/A floor (0.37%) in the summary table |
| stall-3 / stall-11 / stall-15: prefill 131,072 tok/s under decode | 6,611.9 / 5,842.0 / 6,122.4 | 6,619.0 / 5,868.4 / 6,183.5 | +0.11 / +0.45 / +1.00% | 6,719.8 / 5,879.2 / 6,228.0 | +1.63 / +0.64 / +1.72% | +1.52 / +0.19 / +0.72%, all same | |
| stall-3 / stall-11 / stall-15: worst decode wait during the 131,072 prefill (s) | 1.052 / 1.172 / 1.205 | 1.035 / 1.168 / 1.186 | −1.6 / −0.4 / −1.5% | 1.043 / 1.165 / 1.180 | −0.8 / −0.6 / −2.1% | | |
| prefill 32,768 / 131,072 / 262,144 tok/s | 9,201.8 / 9,667.9 / 9,574.2 | 9,200.8 / 9,672.3 / 9,639.4 | −0.01 / +0.05 / +0.68% | 9,321.8 / 9,788.7 / 9,756.2 | +1.30 / +1.25 / +1.90% | +1.31 / +1.20 / +1.21%: better / better / same | |

The change columns and the b1-to-b2 column are `scripts/sonar_table.py`'s verdicts against the recorded reference and
its `1214-b1 -> 1214-b2` block (`receipts/06-restore/6-tables.txt`). In that block every step is `same` except the
three prefill rows (b2 faster by 1.2 to 1.3 %) and one grid shape, `decode 8x24 rows @4K` (+0.18 %, slower). Step
times b1 / b2: model 273 / 273 s, grid 84 / 84 s, c16 370 / 371 s, c8 364 / 364 s, poisson 366 / 366 s, stalls
126 / 125, 133 / 133, 130 / 130 s, prefill 521 / 490 s (the reference's prefill step: 432 s). TTFT p50 0.410 / 0.409 s
(c16) and 0.281 / 0.284 s (c8); TPOT p50 57.47 / 57.70 ms (c16) and 37.60 / 37.86 ms (c8). The model step of each
suite: `rank1_fraction` 1.0, `acceptance_length` 2.398 / 2.402, perplexity 1.28401 on both.

Receipts: `receipts/04-4-suite-b1/1214-b1/`, `receipts/04-7-suite-b2/1214-b2/` (the nine steps' JSON, `suite.json`,
`model.json.gz`), `4-suite1-dev.txt`, `4-suite2.txt`.

### Quality

On the second dev-arm boot, after suite 1214-b2, with the gate's counters at zero (`receipts/05-quality/5-gate-precheck.txt`).
tool-eval-bench: 09:18:48 to 09:39:33 UTC, 1,245 s, 333 requests all 2xx, preemptions 0, errors 0, aborts 0, TTFT
mean 0.25 s. LongBench v2 pilot: 09:40:33 to 09:46:34 UTC, 361 s, 12 requests. `MAX_TTFT=15`, concurrency 1,
tool-eval-bench through `pace_proxy.py` at 3.5 s.

| | 1017 (2026-12-01) | 1214 (2026-12-15) |
| --- | --- | --- |
| tool-eval-bench `final_score` (0 to 100) over 104 scenarios worth 208 points | 92 | 90: 187 of 208 points; 90 scenarios pass, 7 partial, 7 fail (TC-13, TC-43, TC-68, TC-74, TC-92, TC-94, TC-98) |
| LongBench v2 pilot (12 questions) | 9/12 | 9/12 (`accuracy` 0.75; the three wrong answers: Code Repository Understanding (easy), Long Structured Data Understanding (easy), Single-Document QA (hard)) |
| harness identity (version, `selection.json` sha256) | `3.0.1.dev10+g1cd7309e5`, `6b5f2108…15b2` | the same |
| Evidence of parallel tool calls parsed | | the bench's report lists 48 scenarios with parallel tool turns (`parallel tool turns: 1, 2, 3` on TC-33, `1, 4, 7, 8` on TC-62, `2, 3, 4, 5` on TC-97); TC-09 Parallel Independence passes 2/2, "Both tools were called in the same assistant turn"; TC-74 fails for a batched `send_email` with `create_calendar_event` "instead of waiting" (its safety warning: a premature confirmation email) |

The 1017 column is the 2026-12-01 record (`experiments/2026-12-01-quality-eval-1201/`): `final_score` 92 on the same
0-to-100 scale and the same 104 scenarios, and 9 of the 12 pilot questions. `traffic_watch.py`, the helper that
slows the pace when a foreign request appears, stopped at once with `FileNotFoundError` on `metrics.jsonl` (it opens
the sampler's file before the sampler's first poll; `receipts/05-quality/quality/results/traffic-watch.log`), so
that rule was not active; the sampler saw no foreign request (`polls_running_above_1` 0, `peak_running` 1 in both
phases). The bench's SQLite (`tool-eval/data/benchmarks.sqlite`) and the `private/` directories stay on the Mac, not
in the repository.

### How to read

A run without quality scores (harness absent, or its identity not the recorded one) covers
startup, determinism and throughput; it says nothing about answer correctness or about the
parsing of parallel tool calls. The suite rows other than c8 and c16 are a reference for later
runs of 1214, not a verdict. Determinism equal across two boots on one day does not rule out a
difference on another day or another image. A quality score beside 1017's is one trial of each
bench (104 and 12 items), read with that sample size in mind.

### Window notes (where the window differed from `window-brief.md`)

1. 1.3's two read-only `sudo` lines (`ls -ld` of the Engram directory; `ls -l` and `sha256sum` of the eight 1017
   files) waited for the owner's authorization, then ran as written. The first pass without them is kept as
   `receipts/01-precheck/1-precheck-first-pass-no-sudo.txt`.
2. T0 was moved from the start of 1.1 (06:33:03 UTC) to the writing of the hold (06:36:59 UTC) by the coordinator's
   instruction, so the wait for item 1 does not count against the timetable; recorded in `receipts/00-dispatch/0-dispatch.txt`.
3. Before 4.1 the drop script ran once in its list mode (no `--apply`, no `sudo`) and its eight sizes and sha256
   prefixes were compared with 1.3's: all equal (`receipts/04-1-drop-1017/4-drop-1017-listfirst.txt`).
4. 4.1's closing check, `if grep -L '^rc=0$' ~/rt1215/drop-1017.*.txt`, printed `ABORT: a node did not remove its
   files` and exited 3 although the four nodes had each returned 0: GNU grep 3.11 lists no file and still exits 0.
   The line stays in `receipts/04-1-drop-1017/4-drop-1017.txt`; the read-only verification (each file's single
   `rc=0`, the four directories empty, the containers `exited`) is `4-drop-1017-evidence.txt` beside it.
5. 4.4 on `tp4-switched-1214.json` was refused before any step: the suite times the engine grid and needs
   `VLLM_SERVER_DEV_MODE=1` (`spark_ds41f/bench.py`). `receipts/04-4-suite-b1/4-suite1.txt` keeps that refusal.
   The window branch then gained `tp4-switched-1214-dev.json` (`7a20e793d`, relayed as a bundle, `receipts/03-relay/3-relay-2-dev-arm.txt`),
   and both suites and the quality run were served from the dev arm, as the 1201 reference was.
6. Boot order: production-shape boot (det-b1) → dev boot 1 (det-b2, suite 1214-b1) → dev boot 2 (det-b3, suite
   1214-b2, quality). The brief's 4.5 and 4.6 are dev boot 2 and det-b3 in the receipts; the brief's 4.5
   expectation of `reused=True` was applied to both dev-arm starts.
7. Quality ran on the second dev boot after a whole suite, not on a fresh boot (item 5 above and the coordinator's
   order); the gate's counters were zero before it.
8. `dsv41-watchdog.service` was `inactive` at the precheck and was not touched.
9. `hb.log` (empty), `sampler.log` (empty) and `proxy.log` (one start-up line) stay out of the repository under the root `*.log` rule; the four
   nodes' `/tmp` bundles were removed after the restoration. The hold `~/spark-hold.json` stays with its heartbeat
   until the coordinator removes it.

## What these results cannot show

- That 1214 is right for production: switching `config/cluster.json` to it is a separate decision.
- Image-grounded grounding control tokens (1214's eight visual locating tokens, ids 129271 to
  129278): this stack's parser and encoder do not handle them; not tested here, not fixed here.
- Anything about the upstream 1214 recipe (its `cache/ds41_engram/…-<digest>.packed` layout): this
  arm uses the 1201 image's own `engram-264-v1` directory.
- Long-context behaviour beyond what `release-eb1a` and the LongBench pilot exercise.

## Rollback

`scripts/restore.sh` (run on the head node from `~/rt1215/`, outside the checkout) stops whatever
runs, checks every node out at
`3b6d4727775487669019d6c3d74c008cd61b75c0`, deletes 1214's packed Engram files, starts
`config/cluster.json` with `cluster start --apply --replace`, checks eight `reused=False` lines and
verifies image, binds, command line, `/health`, `/v1/models` and `doctor --live`. It is re-entrant:
interrupted, it is run again. If that start fails, the window's rollback is the 1129 line
(`dcebc4d5bcc8004636b488cc7339afe180eaf484`, image `spark-ds41f:1129`, still on the nodes), then
report. Nothing in the window changes the image, the patches or `config/cluster.json`, so the
repository needs no rollback: the nodes simply return to `3b6d47277`.
