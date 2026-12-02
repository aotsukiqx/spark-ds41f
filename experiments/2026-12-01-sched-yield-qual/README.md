# vLLM 0873 through the promotion gates on spark-eb1a: the 4,096 tier against 8,192 (2026-12-01)

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commits `799031540` to
> `e1e7618ac`, and the reference in `3b6d47277`) and re-homed here unchanged except for this
> note. It ran on the spark-eb1a site: its image of the patch (`spark-ds41f:sched-yield-2`,
> built on the site's series, one collective cap more than this repository's; the patch itself is
> `../2026-11-30-sched-yield/vllm/0873-…patch`), its suites (`release-eb1a`, `release-eb1a-context`;
> copies under `suites/`, `single-stream` and `sampled` are this repository's) and the 11-29
> record of its 1129 production it compares against (copies under `reference-1129/`: `release`,
> `single-stream`, `sampled`). The 8,192 reference of section "The 8,192 reference" is copied
> under `reference-8192/`. On this repository's recipe the patch's arm is
> `../2026-11-30-sched-yield/tp4-switched.json`; the arms here extend that fork's site arm and
> resolve there. The site promoted the image at 8,192; that promotion is the site's and is not
> part of this request.

**Verdict: the image passes every gate that can pass, and the promotion is a choice between two prices for one
win.** Built as `spark-ds41f:sched-yield-2` (vLLM 0873 amended by one test's assertion, `scheduler.py` byte for
byte the screened file): release tests `12,100 passed, 356 skipped, 0 failed` (the 1129 gate's 12,082 plus the
patch's 18 tests); temperature-0 output bit-identical to 1129 on two boots (the gate's four hashes); against the
11-29 record the engine decode grid, `c8`, `poisson`, the solo prefill points, `single-stream c1` and the sampled
`c8` and `c1` are `same`, `c16 +4 %` is the day (the unpatched image read the same that afternoon), and the
long-context row is `same` (183.5 against 183.7 tok/s). Beside a 131K prefill the worst decode wait falls from
1.81-2.03 s to 0.72-0.96 s and the decode step p90 from 1.8 s to 0.60-0.64 s (`-65 %`), a short request's first
token beside it from 1.3-2.3 s to 0.6-0.9 s; the price, by design, is the long prefill itself under 3 / 11 / 15
decode streams, `-30.4` / `-36.8` / `-40.6 %` (the release suite's three `worse` rows). At 8,192 (one boot) the
same win is `-40 %` on the worst wait (1.06-1.18 s) and `-44 %` on the p90 for `-13` / `-16` / `-18 %` on the
long prefill. **Recommendation: promote the image and serve it at 8,192** (below).

Window: the owner's maintenance window of 2026-12-01 (window A), production stopped at 00:26:30 UTC and
restored at 07:28:54 UTC, under the head's `~/spark-hold.json` (taken over from window B's worker, kept,
heartbeat refreshed at every step; the window stays the owner's to close). Everything ran from the head's
checkout; scripts, logs and raw runs were in `~/rt1201a/` there and are copied here under `receipts/`.

## Variable

- **Base**: production `spark-ds41f:1129` (`sha256:e77f2d146d5c`, commit `dcebc4d5b`): vLLM 0001..0872 on
  local-inference-lab/vllm `19f2c20e`, patch head `b9240334`, tree `e7ee0393`.
- **Candidate**: the same stack with vLLM `0873`,
  [the patch](../2026-11-30-sched-yield/vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch),
  amended on 2026-12-01 (below): 746 patches, patch head `18dafa86d889`, tree `e57e1f2f4937`, image
  `spark-ds41f:sched-yield-2` (`sha256:c289f4feda3f`). The patch's first form (sha256 `348206094a7a`,
  head `35b1ad3d02b2`, tree `b9cad3fe7a7d`, image `spark-ds41f:sched-yield-1`, `sha256:bff39de438da`) is the
  one the screening of 2026-11-30 ran by bind mount; the two differ in `tests/v1/core/test_sink_draft_zero.py`
  alone (+2 and -1 lines), `scheduler.py` is byte for byte the screened file (`cmp` against
  `experiments/2026-11-30-sched-yield/screen/scheduler.py` on the amended tree: clean).
- **Arms** (`site/on-main` at `799031540` for the first gate, at `e819e841e` from the second build on):
  [tp4-switched-dev.json](tp4-switched-dev.json), the image arm
  (`experiments/2026-11-30-sched-yield/tp4-switched.json`) with `VLLM_SERVER_DEV_MODE=1` and
  `SPARK_DS41F_PREFILL_CHUNK_TIER` unset, so the 4,096 tier; [tp4-switched-dev-8192.json](tp4-switched-dev-8192.json),
  the same with `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`. Served as production 1129 is otherwise (node-local 1017
  weights, draft depth 5, 16 sequences with graphs to 96 rows, context 716,800, KV 10.5 GiB,
  `--prefill-yield short --prefill-yield-limit-s 10`).
- **Intended variable**: the scheduler's prefill chunk threshold beside decode streams (16,288 below 256K ->
  4,096 or 8,192 below 512K when `--prefill-yield short` and a decode is runnable). No kernel, numerics or
  sampling change; `experiments/2026-12-01-draft-depth/`'s 0874 is not in this image.

## Nodes

Four nodes, one commit each time, `git status --porcelain` empty (`receipts/nodes/`, `receipts/boots/*-rc`).

| when (UTC) | commit | why | evidence |
|---|---|---|---|
| 00:23, before anything | `dcebc4d5b` | production's | `receipts/nodes/` (the read-only check) |
| 00:26:44 | `799031540` | the dev arms, relayed by bundle (`dcebc4d5b..site/on-main`, sha256 `f698dd7aa3e5`) | `receipts/nodes/relay-1.txt` |
| 01:09:43 | `11451e9c3` | 0873 amended, the arm's tag `sched-yield-2` | `receipts/nodes/relay-2.txt` |
| 01:17:37 | `e819e841e` | the lock after `build prepare --lock` (made on the head, fetched to the Mac, relayed) | `receipts/nodes/relay-3.txt` |
| 07:27:25 | `dcebc4d5b` | the restore | `receipts/restore/nodes-back.txt` |

## Build (`receipts/build/`)

- `build prepare` at `799031540` (00:27-00:33 UTC; the CUDA debs, 23, downloaded and verified), then
  `build prepare --lock` (00:33:05-00:34:09): nothing rewritten, the author had locked the arm
  (`5ef4e7967`); the prepared tree `b9cad3fe7a7d`, 746 patches, patch head `35b1ad3d02b2`.
- `spark-ds41f:sched-yield-1`: `build image --apply` 00:34:50-00:44:20 (497 s), `sha256:bff39de438da`,
  lowest MemAvailable 81.6 GiB (the build's own guard), the GPU, TileLang and sparknet import smokes
  passed; `build distribute --apply` 00:44:20-00:50:35; the digest identical on the four nodes.
- After the amendment: `build prepare --lock` 01:09:41-01:17:04 rewrote the lock, `source.json` and the arm
  (vLLM patch head `18dafa86d889`, tree `e57e1f2f4937`, patchset sha256 `0858eb3442f1`; the other sources
  unchanged: NCCL `6af10aa730a6`, TileLang `16c9ce75cead`, TileKernels `cb2fa41c8af2`, sparknet
  `984254146ae2`), committed on the head as `e819e841e`.
- `spark-ds41f:sched-yield-2`: `build image --apply` 01:17:34-01:27:03 (519 s), `sha256:c289f4feda3f`, lowest
  MemAvailable 82.2 GiB, the three smokes passed; `build distribute --apply` 01:27:03-01:33:19; the digest
  `sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f` and the label
  `local.spark-ds41f.vllm.tree=e57e1f2f4937...` identical on the four nodes (`receipts/build/image-digest-nodes.txt`).

## Gate 1: release tests (`receipts/release-tests/`)

`release_tests.py check` on the prepared tree: `234 selected test files: gate 173, periodic 0, excluded 61; 0
problems`; `gate`: the 174 files of `config/release-tests.json`, the same set and deselect list as the 11-29
gate's manifest. Eighteen bundles of at most ten files (`release_tests.py bundle`), run in the image with the
docker command `lab.py kernel-local --dry-run` prints, three at a time on a node (head b00-b04, spark-141e
b05-b09, spark-a89f b10-b13, spark-2fe7 b14-b17).

**First run, `spark-ds41f:sched-yield-1` (00:51:05-01:05:49 UTC): 11,813 passed, 641 skipped, 2 failed, 0
errors, verdict fail.**

- The two failures are the patch's: `tests/v1/core/test_sink_draft_zero.py::test_sink_log_names_the_flagged_rows_position[False]`
  and `[True]` collect `scheduler.logger.info` from the Scheduler's construction and assert the list equals
  their own `Sink:` line; 0873's start-up line (`prefill chunks beside decode streams: ...`) now comes first
  (`AssertionError: assert ['prefill chu... 688 (row 1)'] == ['Sink: reque... 688 (row 1)']`). The author's CPU
  run of the neighbouring files could not see it (the device-less environment failed that file on "Failed to
  infer device type").
- 285 tests that passed on 11-29 skipped, `needs Hugging Face <stand-in> (offline)`: this window's bundles took
  `release_tests.py bundle`'s default model mount (the recipe's upstream hub cache,
  `DS41F_SNAPSHOT=/hub/models--deepseek-ai--DeepSeek-V4.1-Flash-1017/snapshots/1bae0e10...`, absent here), so
  `deepseek_models.py` found no checkpoint and the stand-in hub models stayed offline. The 11-29 gate's bundle
  hand-edited `candidate.json` to the site's node-local checkpoint (`~/nvmodels:/hub`,
  `DS41F_SNAPSHOT=/hub/DeepSeek-V4.1-Flash-1017`; `experiments/2026-11-29-site-on-main/bundles/release-tests/candidate.json`);
  the second run's bundles carry the same edit (`receipts/release-tests/cmds/b10.cmd`).

**The amendment.** 0873 now changes that test's assertion to read the `Sink:` line among the lines
(`assert [line for line in lines if line.startswith("Sink:")] == [...]`); the patch's message and diffstat say
so (commit `11451e9c3`). `scheduler.py` is unchanged, so the screening's evidence holds for the amended tree.

**Second run, `spark-ds41f:sched-yield-2`, with the site's mount (01:33:35-01:46:09 UTC): 12,100 passed, 356
skipped, 0 failed, 0 errors over 174 files and 18 JUnit reports, verdict pass.** That is the 11-29 gate's
12,082 / 356 / 0 plus the 18 tests 0873 adds (`test_aligned_prefill_chunks.py` 7 -> 8,
`test_prefill_yield.py` 13 -> 30); every other file's counts equal the 11-29 run's
(`receipts/release-tests/summary.json`, `per_file_differences`).

- One bundle failed under concurrency: b12 on spark-a89f, three pytest processes to the GPU,
  `tests/v1/test_outputs.py::test_sampling_mask_tensors_match_finite_support[20001]` (`assert [[], [], [], ...] ==
  [[], [], [154, 7461, ...], ...]`: a `to_cpu_nonblocking` mask read empty where the reference has kept tokens;
  the test passed in the first run's b12 and on 11-29, and touches the sampler, not the scheduler). The same
  ten files run alone on the same idle node (`1201b-b12r2`, 01:46:49-01:51:18, 255 s of tests): 863 passed,
  0 failed. The rerun is what the totals count, as on 11-29 (`b12-concurrent-failed.log`, `b12r2.log`,
  `xml/spark-a89f-1201b-b12-concurrent-failed-chunk000.xml.gz`).

## Gate 2: determinism and doctor

Boot 1 of the dev arm (`cand-boot1`, started 01:54:31 UTC, `/v1/models` answering by 01:56:00, so within
89 s): the image's scheduler ran, the
engine core logging once `prefill chunks beside decode streams: 4096-token tier below 512K on the 2048-token
grid, 2048 from 512K (SPARK_DS41F_PREFILL_CHUNK_TIER=unset, ...)` (`receipts/boots/cand-boot1-logscan.txt`);
the containers on the four nodes: image `spark-ds41f:sched-yield-2` at the build's digest, the recipe's two
binds (`/cache:rw`, `/hub:ro`) and no overlay, `VLLM_SERVER_DEV_MODE=1`, no tier variable
(`receipts/boots/cand-boot1-mount-check.txt`).

Temperature-0 outputs are identical in every run: `scripts/sonar_determinism.py` (the 11-29 tool) twice with
logprobs and twice with `--no-logprobs`, then `experiments/2026-10-12-r6g/token_determinism_text.py` once each
way (`--tokens 192 --long-lines 700 --wide`; 192 tokens over the seven scenarios), 0 token and 0 logprob
diffs, with the hashes `18d61961` / `d6568649` (logprobs: the eight prompts alone, the long prompt alone) and
`0a2dacdd` / `12fd8257` (text) in all six: the 11-29 gate's four, which are upstream's `1120` and `1126`, so
the output is bit for bit production 1129's (`receipts/suites/rc/cand/det-summary.txt`).
`doctor --live` against the arm: `configuration OK; live cluster matches with 6 warnings`, the site's standing
recommendations (`receipts/suites/logs/cand/doctor.log.txt`).

Boot 2 (`cand-boot2`, started 03:40:24 UTC, API ready at +74.4 s): the same start-up line, and the same six
identical runs with the same four hashes (`receipts/suites/rc/cand-again/det-summary.txt`); the outputs are
therefore identical across the two boots as well as within each.

## Gate 3: the release suites on two boots

The site's suites (`release-eb1a` v4, digest `4dd968266ceb`; `single-stream`; `sampled`), each with `--compare`
the 11-29 record (`manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched{,-single-stream,-sampled}`),
`--allow-mismatch --cool-below 60 --cool-timeout 900` as the record ran, on boot 1 (`cand`, 02:20:36-03:40:14
UTC: release 02:20:36-03:09:48, single-stream to 03:17:09, sampled to 03:40:14) and boot 2 (`cand-again`,
04:06:16-05:27:58, the release suite scoring boot 1's model text through `--corpus`). Every step exited 0 on
both boots (`receipts/suites/rc/`). The tables are `scripts/sonar_table.py`'s, both boots of each against the
record and its own repeat (`experiments/2026-11-29-site-on-main/receipts/suites/cand-again`, named with
`--reference-repeat`): `receipts/tables/`.

The release suite's 12 verdict rows: **2 `better`, 7 `same`, 3 `worse`**; single-stream `c1` `same` on both rows;
sampled `c16` `better`, `c8` and `c1` `same`. The three `worse` rows are the stall steps' prefill under decode,
which is the patch's trade, not a regression it did not choose: the same steps' worst decode wait fell 52-61 %.

```
metric                                 change    ±95%   repeat   floor  margin  verdict
grid: decode geometric mean (20)       +0.26%   0.10%   -0.15%   0.30%   0.32%  same (both boots of each, reference repeat -0.29%; recorded A/A floor)
c16: decode tok/s, paired              +4.05%   0.41%   +0.28%   0.30%   0.51%  better (both boots of each, reference repeat -0.07%; window tok/s +3.95% ±0.93%)
c16: output tok/s                      +4.07%   0.93%   +0.17%       -   1.02%  better (both boots of each, reference repeat -0.06%)
c8: decode tok/s, paired               -0.07%   0.56%   +0.36%   0.28%   0.63%  same (both boots of each, reference repeat -0.02%; window tok/s -0.56% ±1.61%)
c8: output tok/s                       -0.17%   1.61%   +0.93%       -   2.08%  same (both boots of each, reference repeat +0.14%)
poisson: output tok/s                  -0.08%  19.23%   +0.02%       -  19.26%  same (both boots of each, reference repeat +0.04%)
stall-3: prefill 131,072 tok/s under decode  -30.35%   3.95%   +0.42%       -   4.18%  worse (both boots of each, reference repeat -0.20%)
stall-11: prefill 131,072 tok/s under decode  -36.76%   2.13%   +0.14%       -   2.31%  worse (both boots of each, reference repeat +0.34%)
stall-15: prefill 131,072 tok/s under decode  -40.62%   1.46%  -0.15%       -   1.57%  worse (both boots of each, reference repeat +0.14%)
prefill: prefill 32,768 tok/s          -0.03%   0.59%   -0.33%       -   0.76%  same (both boots of each, reference repeat +0.09%)
prefill: prefill 131,072 tok/s         -0.00%   0.50%   -0.30%       -   0.72%  same (both boots of each, reference repeat +0.33%)
prefill: prefill 262,144 tok/s         -0.04%   0.43%   -0.31%       -   0.64%  same (both boots of each, reference repeat -0.18%)
```

(`receipts/tables/release-table.txt`; the single-stream and sampled verdict blocks are
`receipts/tables/single-stream-table.txt` and `sampled-table.txt`.)

| Measure | 11-29 record: boot 1 / again | candidate boot 1 | candidate boot 2 | Both boots against the record (±95%) |
| --- | ---: | ---: | ---: | --- |
| Release `c16`: decode tok/s, paired; output tok/s | 16.68; 264.2 / 16.68; 264.0 | 17.02; 274.6 | 17.07; 275.1 | `+4.05%` ±0.41%, `better`; output `+4.07%` ±0.93%, `better` |
| Release `c8`: paired; output | 26.1-26.2; 207.3 / 207.6 | 26.00; 206.1 | 26.36; 208.0 | `-0.07%` ±0.56%, `same`; output `-0.17%` ±1.61%, `same` |
| `poisson`: output tok/s | 180.4 | 180.2 | 180.3 | `-0.08%` ±19.23%, `same`; TTFT p99 6.09 -> 5.30 / 5.10 s, goodput 0.653 -> 0.673 / 0.677 req/s |
| Prefill 131K under 3 / 11 / 15 decode streams (tok/s) | 7,506 / 6,907 / 7,476 and 7,491 / 6,931 / 7,486 | 5,212 / 4,373 / 4,446 | 5,234 / 4,379 / 4,439 | `-30.35%` / `-36.76%` / `-40.62%`, all `worse` (the cost) |
| Worst decode wait during that prefill, 3 / 11 / 15 streams (s) | 1.83 / 1.98 / 1.97 and 1.81 / 2.03 / 1.98 | 0.720 / 0.781 / 0.813 (`-60.6` / `-60.5` / `-58.7 %`) | 0.837 / 0.955 / 0.814 (`-54.2` / `-51.7` / `-58.6 %`) | all `better` |
| Decode step p90 during that prefill, 3 / 11 / 15 (s) | 1.78 / 1.83 / 1.82 | 0.598 / 0.639 / 0.644 | 0.595 / 0.635 / 0.644 | `-65 %` |
| Decode step mean during that prefill, 3 / 11 / 15 (s) | 0.58 / 0.63 / 0.69 | 0.252 / 0.307 / 0.317 | 0.251 / 0.305 / 0.318 | `-51 to -57 %` |
| Share of decode steps a chunk held, 3 / 11 / 15 | 0.61 / 0.46 / 0.36 | 0.38 / 0.39 / 0.35 | 0.38 / 0.38 / 0.35 | `-38` / `-17` / `-1 %` |
| Short request TTFT p50 / max beside 3 / 11 streams (s) | 1.43 / 2.21 and 1.32 / 2.31 | 0.61 / 0.88 and 0.77 / 0.83 | 0.62 / 0.91 and 0.80 / 0.85 | `-58` / `-64 %` at most |
| Prefill 32K / 131K / 262K (tok/s) | 9,255 / 9,697 / 9,669 and 9,263 / 9,729 / 9,698 | 9,272 / 9,728 / 9,695 | 9,241 / 9,698 / 9,665 | `-0.03` / `-0.00` / `-0.04 %`, all `same` |
| Engine decode grid, geometric mean of 20 shapes (ms) | 19.609 / 19.570 | 19.657 | 19.610 | `+0.26%` ±0.10%, `same` (margin 0.32 %) |
| `single-stream` `c1`: paired; output tok/s | 87.1; 87.1 / 85.8 | 87.36; 86.8 | 87.03; 86.9 | `+0.01%` ±0.31%, `same`; output `+0.44%` ±3.28%, `same` |
| `sampled` `c16`: paired; output | 16.15; 259.2 / 259.3 | 16.76; 269.7 | 16.99; 268.9 | `+3.77%` ±0.85%, `better`; output `+3.87%` ±0.96%, `better` |
| `sampled` `c8`: paired; output | 25.87; 204.0 / 203.2 | 25.66; 204.9 | 25.40; 203.6 | `-0.04%` ±1.23%, `same`; output `+0.31%` ±1.57%, `same` |
| `sampled` `c1`: paired; output | 85.98; 86.1 / 86.0 | 84.70; 84.5 | 86.00; 85.7 | `-0.75%` ±0.65%, `same`; output `-1.12%` ±3.33%, `same` |
| Model step: acceptance length | 2.362 / 2.356 | 2.360 | 2.360 | boot 2 scored on boot 1's text: greedy responses identical 256/256, teacher-forced KL 0.000e+00 (`receipts/tables/release-table.txt`, `cand -> cand-again`) |
| Distinct prompts, `c16` / `c8` / `c4` (tok/s) | 263.9 / 202.5 / 157.7 and 265.1 / 202.5 / 156.5 | 276.5 / 206.6 / 158.1 | 277.0 / 206.0 / 158.5 | |
| Determinism gate, six runs a boot | its four hashes | identical, the same four | identical, the same four | |
| Lowest MemAvailable, head / workers (GiB), release suite (`conditions.json`) | 18.59 / 20.37-20.43 and 18.88 / 20.44-20.47 | 18.86 / 20.54-20.56 | 18.87 / 20.54 | `0.0 GiB` swap growth |
| Hottest GPU, release suite (`conditions.json`) | 80 / 77 C (`spark-141e`) | 77 C (`spark-141e`, 10 C of headroom) | 77 C (12 C of headroom) | `0 ms` in thermal slowdown on every node |
| Warm boot to API ready | +98 / +99 s | within 89 s | +74.4 s | |

- The candidate's two boots agree: `cand -> cand-again` grid `-0.15%`, `c16 +0.17%`, `c8 +0.93%`, solo prefill
  `-0.3 %`, prefill under decode within ±0.4 %, every row `same`; the stall steps' worst wait is the one row with
  a wide interval of its own (`+16 %` and `+22 %` at 3 and 11 streams, ±89-105 %: a maximum over three repeats).
- `c16`'s `+4 %` is the day, as on 2026-11-30: engine steps/s 7.43 -> 7.75 with the same 35.5 tokens and
  acceptance a step, and nothing in 0873 runs on a decode-only step. The same-day control below settles it.
- `c8`'s TPOT p99 reads `+3.94 %` (`52.47` against `50.48` ms, no interval) in boot 1 and `+0.2 %` in boot 2;
  the paired rows and both output rows are `same`.
- By `docs/release-benchmark.md`'s letter ("no metric slower than the previous release") the candidate fails on
  the three stall-prefill rows; they are the designed price of the three rows beside them.

## Same-day control: c16 and c8 on the 1129 dev arm

The production image's dev arm (`experiments/2026-11-29-site-on-main/tp4-switched-dev.json`, image
`spark-ds41f:onmain-c77-1` = the 1129 digest `sha256:e77f2d146d5c`), booted at 05:28:35 UTC (API ready at
+77.8 s), ran the 11-30 screen's two-step suite (`experiments/2026-11-30-sched-yield-screen/receipts/c-only.json`:
release-eb1a v4's `c16` and `c8`, verbatim; 05:30:08-05:45:20, rc 0; `receipts/suites/control-1129/`): **`c16`
274.76 tok/s (±0.85 %), 7.757 engine steps a second; `c8` 207.71 (±1.03 %)**.

| | 11-29 record: boot 1 / again | 1129 today (control) | candidate boot 1 / boot 2 |
|---|---:|---:|---:|
| `c16` output tok/s | 264.2 / 264.0 | 274.76 | 274.6 / 275.1 |
| `c8` output tok/s | 207.3 / 207.6 | 207.71 | 206.1 / 208.0 |

The record's `c16` was the slow one that day: the unpatched image reads `+4.0 %` against it today, the same as
the candidate's `+4.05 %`, and against the control the candidate is `same` (`receipts/tables/control-table.txt`,
the by-id table of the two candidate boots against the control: `c16` paired `+0.09%` ±0.32%, output `-0.06%`
±1.10%; `c8` paired `-0.08%` ±0.44%, output `-0.77%` ±1.60%; all `same`). Nothing in 0873 runs on a
decode-only step; `c16`'s prompts prefill in one step with or without the patch.

## The 8,192 tier

The same image with `SPARK_DS41F_PREFILL_CHUNK_TIER=8192` ([tp4-switched-dev-8192.json](tp4-switched-dev-8192.json);
the container's environment on the head: `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`, `VLLM_SERVER_DEV_MODE=1`),
one boot (`cand-8192-boot`, stopped the control at 05:45:30, started 05:45:31, API ready at +94.9 s; the engine
core's line: `prefill chunks beside decode streams: 8192-token tier below 512K on the 2048-token grid, 2048 from
512K (SPARK_DS41F_PREFILL_CHUNK_TIER=8192, ...)`, `receipts/boots/cand-8192-boot.logscan.txt`). The 11-30
screen's derived suite `sched-yield-screen` (`experiments/2026-11-30-sched-yield-screen/sched-yield-screen.json`,
digest `39165827266c`: release-eb1a v4's `c16`, `c8`, `stall-3/11/15` and `prefill` verbatim), `--compare none
--allow-mismatch --cool-below 60 --cool-timeout 900`, 05:47:19-06:21:48 UTC, every step exit 0
(`receipts/suites/sched-yield-qual-8192/`). One boot, so no interval of its own: read it against the 4,096 tier's
two boots' spread (`cand -> cand-again`, every row `same`).

| row | 11-29 record (1129): boot 1 / again | 8,192 tier (one boot) | 4,096 tier: boot 1 / boot 2 |
|---|---:|---:|---:|
| stall-3 worst decode wait (s) | 1.827 / 1.813 | 1.060 (`-42.0 %`) | 0.720 / 0.837 |
| stall-3 decode step p90 (s) | 1.782 / 1.784 | 0.997 | 0.598 / 0.595 |
| stall-3 decode step mean (s) | 0.577 / 0.572 | 0.377 | 0.252 / 0.251 |
| stall-3 prefill 131,072 tok/s under decode | 7,506 / 7,491 | 6,516 (`-13.2 %`) | 5,212 / 5,234 (`-30.6 %` / `-30.3 %`) |
| stall-3 short request TTFT p50 / max (s) | 1.435 / 2.207 | 0.905 / 1.334 | 0.606 / 0.875 |
| stall-11 worst decode wait (s) | 1.977 / 2.032 | 1.178 (`-40.4 %`) | 0.781 / 0.955 |
| stall-11 decode step p90 (s) | 1.832 / 1.826 | 1.033 | 0.639 / 0.635 |
| stall-11 decode step mean (s) | 0.626 / 0.633 | 0.430 | 0.307 / 0.305 |
| stall-11 prefill 131,072 tok/s under decode | 6,907 / 6,931 | 5,839 (`-15.5 %`) | 4,373 / 4,379 (`-36.7 %` / `-36.6 %`) |
| stall-11 short request TTFT p50 / max (s) | 1.318 / 2.310 | 0.805 / 1.000 | 0.767 / 0.834 |
| stall-15 worst decode wait (s) | 1.968 / 1.979 | 1.183 (`-39.9 %`) | 0.813 / 0.814 |
| stall-15 decode step p90 (s) | 1.821 / 1.822 | 1.037 | 0.644 / 0.644 |
| stall-15 decode step mean (s) | 0.688 / 0.689 | 0.449 | 0.317 / 0.318 |
| stall-15 prefill 131,072 tok/s under decode | 7,476 / 7,486 | 6,171 (`-17.5 %`) | 4,446 / 4,439 (`-40.5 %` / `-40.6 %`) |
| share of decode steps a chunk held, 3 / 11 / 15 | 0.61 / 0.46 / 0.36 | 0.41 / 0.41 / 0.35 | 0.38 / 0.39 / 0.35 |
| prefill 32,768 tok/s (solo) | 9,255 / 9,263 | 9,215 | 9,272 / 9,241 |
| prefill 131,072 tok/s (solo) | 9,697 / 9,729 | 9,681 | 9,728 / 9,698 |
| prefill 262,144 tok/s (solo) | 9,669 / 9,698 | 9,649 | 9,695 / 9,665 |
| c16 output tok/s | 264.2 / 264.0 | 275.54 | 274.6 / 275.1 |
| c8 output tok/s | 207.3 / 207.6 | 207.94 | 206.1 / 208.0 |
| hottest GPU, `conditions.json` | | 78 C (`spark-141e`, 0 ms in slowdown) | 77 C / 77 C |
| cooling line's hottest zone, `spark-141e` | | 86.9 C | 86.7 C / 87.0 C |
| lowest MemAvailable, head / workers (GiB) | | 18.94 / 20.61 | 18.86 / 20.5x |

The by-id tables (`receipts/tables/tier-table.txt`, the 8,192 boot as the reference and both 4,096 boots as the
candidate; `tier-vs-record-table.txt`, the record against the 8,192 boot): from 8,192 to 4,096 the decode waits fall
another 31-34 % at p90 38-40 % (`better`), the short request's TTFT beside a 3-stream prefill 33 %, beside 11
streams the same (`-4.8 %` ±27 %), and the long prefill itself loses a further `-20.01%` / `-25.11%` / `-27.95%`
(3 / 11 / 15 streams, all `worse`); `c16` (`-0.27%` ±0.28%), `c8` and the solo prefill points are `same`
(`+0.6` / `+0.5` / `+0.5 %`, within their intervals). Against the record the 8,192 tier keeps `-13.2` / `-15.5` /
`-17.5 %` of prefill under decode for a worst decode wait of 1.06-1.18 s (`-40 %`) and a p90 of 1.00-1.04 s
(`-44 %`); its 262K solo prefill reads `-0.21%` ±0.16% (`worse` by the table's letter, one boot, 0.2 %).
Both tiers move `c16` and `c8` by nothing: the tier acts only while a prefill shares the engine with decodes.

## The 8,192 reference

Production serves the image at the 8,192 tier (the shape's `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`), so the
release's `benchmark_reference` must be a `release-eb1a` run at that tier, not the 4,096 boots above. Recorded
2026-12-01 on the promotion branch (`aotsukiqx/promote-1201`), one boot, production stopped for it: the dev arm
`tp4-switched-dev-8192.json` on `site/on-main` `e1e7618ac`, image `spark-ds41f:1201` (`c289f4feda3f`) on all
four nodes with `SPARK_DS41F_PREFILL_CHUNK_TIER=8192` in every container's environment and the engine core's
`8192-token tier` line in the head's log (`docker logs`; the workers' logs carry no scheduler line, as on the
window's other boots); start 09:49:48 UTC, API ready +78.6 s; `bench --suite release-eb1a --compare none
--allow-mismatch --cool-below 60 --label 1201-8192`, 09:51:14-10:36:57 UTC, every step exit 0, suite digest
`4dd968266ceb`. The run is `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched/` (c16, c8, grid, poisson,
prefill, stall-3/11/15, conditions, suite); the single-stream and sampled records are the 4,096 boots' and stay
(the tier acts only while a prefill shares the engine with decodes, and neither suite has a prefill beside
decodes). Tables there: `release-table.txt` against the 11-29 record (its repeat boot as the reference repeat)
and `release-table-vs-4096.txt` against the 4,096 record's first boot. One boot, so the table prints no verdict
block; each row is one pair with its own ±95 %.

| row | 11-29 record (1129) | 8,192 reference | change ±95 % | 4,096 record (boot 1) | change ±95 % |
|---|---:|---:|---:|---:|---:|
| grid: decode geometric mean (20) | | | `-0.07%` 0.10% `same` | | `-0.26%` 0.09% `better` |
| c16: decode tok/s, paired | 16.683 | 16.965 | `+3.98%` 0.33% `better` | 17.166 | `+0.17%` 0.30% `same` |
| c16: output tok/s | 264.2 | 274.9 | `+4.08%` 0.87% `better` | 274.6 | `+0.13%` 1.04% `same` |
| c8: output tok/s | 207.3 | 208.1 | `+0.40%` 1.33% `same` | 206.1 | `+0.97%` 1.59% `same` |
| poisson: output tok/s | 180.4 | 180.3 | `-0.04%` 19.2% `same` | 180.2 | `+0.03%` 19.8% `same` |
| prefill 32,768 tok/s (solo) | 9,255 | 9,202 | `-0.58%` 1.00% `same` | 9,272 | `-0.75%` 1.00% `same` |
| prefill 131,072 tok/s (solo) | 9,697 | 9,668 | `-0.30%` 0.35% `same` | 9,728 | `-0.62%` 0.54% `worse` |
| prefill 262,144 tok/s (solo) | 9,669 | 9,574 | `-0.98%` 2.70% `same` | 9,695 | `-1.25%` 2.64% `same` |
| stall-3 worst decode wait (s) | 1.827 | 1.052 | `-42.4%` 5.1% `better` | 0.720 | `+46.1%` 37.7% `worse` |
| stall-3 decode step p90 (s) | 1.782 | 0.994 | `-44.2%` 0.43% `better` | 0.598 | `+66.3%` 0.81% `worse` |
| stall-3 prefill 131,072 tok/s under decode | 7,506 | 6,612 | `-11.9%` 1.74% `worse` | 5,212 | `+26.9%` 4.12% `better` |
| stall-3 short request TTFT p50 (s) | 1.435 | 0.906 | `-36.8%` 8.4% `better` | 0.606 | `+49.4%` 22.0% `worse` |
| stall-11 worst decode wait (s) | 1.977 | 1.172 | `-40.7%` 2.9% `better` | 0.781 | `+50.1%` 1.31% `worse` |
| stall-11 decode step p90 (s) | 1.832 | 1.037 | `-43.4%` 0.27% `better` | 0.639 | `+62.2%` 0.36% `worse` |
| stall-11 prefill 131,072 tok/s under decode | 6,907 | 5,842 | `-15.4%` 2.47% `worse` | 4,373 | `+33.6%` 3.70% `better` |
| stall-11 short request TTFT p50 / max (s) | 1.318 / 2.310 | 0.823 / 1.021 | `-37.6%` / `-55.8%` `better` | 0.767 / 0.834 | `+7.3%` `same` / `+22.4%` `worse` |
| stall-15 worst decode wait (s) | 1.968 | 1.205 | `-38.8%` 2.5% `better` | 0.813 | `+48.2%` 3.42% `worse` |
| stall-15 decode step p90 (s) | 1.821 | 1.035 | `-43.2%` 0.83% `better` | 0.644 | `+60.7%` 0.88% `worse` |
| stall-15 prefill 131,072 tok/s under decode | 7,476 | 6,122 | `-18.1%` 4.98% `worse` | 4,446 | `+37.7%` 8.29% `better` |
| hottest GPU / lowest MemAvailable, `conditions.json` | | 78 C (`spark-141e`, 0 ms in slowdown) / 18.91 GiB (head) | | 77 C / 18.86 GiB | |

Against the 11-29 record the `worse` rows are the three stall steps' prefill under decode (`-11.9` / `-15.4` /
`-18.1 %`, the designed cost, within the one-boot screen's `-13.2` / `-15.5` / `-17.5 %` ± its spread) and two
engine grid rows by the table's letter: `decode 8x24 rows @64K` and `@256K` at `+0.13%` ±0.11% each (20.078
against 20.053 ms and 20.075 against 20.049), while the grid's geometric mean is `-0.07%` ±0.10% `same`, 16 of
the 20 shapes `same`, and the 4,096 record read the same two rows `+0.36%` and `+0.10%` `worse` with four
more (`1x2` and `4x8` at 4K, `1x3` at 64K and 256K). Against the 4,096 record, the same image a few hours earlier, every
closed-loop row is `same` (`c16 +0.13%`, `c8 +0.97%`, `poisson +0.03%`), the grid mean reads `-0.26%` `better`
with two of its rows `worse` by 0.3-0.9 % (`16x32 @4K` +0.89% ±0.64%, `8x48 @4K` +0.33% ±0.26%) and two
`better` (`1x2`, `4x8` at 4K), and the stall rows move exactly as the tier says: decode waits, p90 and TTFT
`worse` by 22-66 % (the designed trade the other way), prefill under decode `better` by 27-38 %; the solo
131K point reads `-0.62%` ±0.54% (`worse` by the letter, with 32K and 262K `same` at `-0.75%` and `-1.25%`).
`c8`'s TTFT p99 reads 0.328 -> 0.341 s (`+4.1%`, no interval) and `poisson`'s TTFT p99 5.30 -> 4.84 s
(`better`, no interval); neither step touches a prefill beside decode, so both are the boot.

## The long-context row

`release-eb1a-context` (`config/suites/release-eb1a-context.json`, digest `6737296f9c62`: release-eb1a v4's steps
plus `c8-context-131k`, eight streams each on its own 131K document) has never run on this site, so it needs a
1129 run beside the candidate's. **It cannot run under the bench here**: the 1129 dev arm's run
(`ref-1129-context-boot`, 06:23:27 UTC) completed the model, grid, `c16` (272.03 tok/s) and `c8` (207.80) steps
and halted at `c8-context-131k` on the bench's thermal guard, `HALT: spark-141e: GPU at 80 C is within 5 C of
its thermal slowdown limit` (06:49:41; `receipts/suites/logs/rest/context-1129.log.txt`), the same guard that
stopped the 11-29 record's first run at its prefill ladder. The step primes eight 131K documents back to back
(about 1M prefill tokens) and takes `spark-141e` past 80 C from a warm node.

The owner's rule for that node is that the temperature is the firmware's: record it, do not abort for it. So
the step ran alone, verbatim (`release-eb1a-context`'s `c8-context-131k` definition in a one-step suite,
`receipts/scripts/context_step.sh`, `context_step_run.py` and `receipts/suites-defs/context-131k.json`), through Sonar's own suite client
(`python3 -m sonar suite`, no bench guard), every node below 60 C first, GPU temperature and `MemAvailable`
sampled every 10 s and the thermal slowdown counters of every node read before and after: on the 1129 dev arm
(`ref-1129-context-boot2`, 07:08:37) and on the candidate's dev arm (`cand-context-boot2`, 07:18:39, the 4,096
tier).

| `c8-context-131k` (8 streams at 131K) | 1129 | candidate, 4,096 |
|---|---:|---:|
| output tok/s (±95 %) | 183.50 (±1.33 %) | 183.68 (±1.65 %) |
| engine steps a second | 10.057 | 10.023 |
| TTFT p50 (s) | 0.459 | 0.461 |
| TPOT p50 (ms) | 42.5 | 42.2 |
| accepted per draft | 1.460 | 1.478 |
| prefix cache hit rate | 0.9978 | 0.9978 |
| GPU of `spark-141e`, highest 10 s sample (C) | 81 | 81 |
| thermal slowdown counters, change over the step (ms) | 0 on every node | 0 on every node |
| lowest `MemAvailable`, head / workers (GiB) | 19.16 / 20.59-20.63 | 19.14 / 20.60-20.62 |

The row is `same` (`+0.1 %`, within either interval): the streams' restart prefills over the cached documents
are single-chunk deltas, which the tier does not touch (`receipts/suites/sched-yield-qual-context-step/`,
`receipts/suites/logs/rest/context-step-*.log.txt`, `receipts/suites/rc/rest/thermal-*.txt`). The 8,192 tier
was not run on this row.

## Heat, memory, boots

- Every suite step and every prefill sample began below 60 C on every node (`--cool-below 60`: 38-40 passive
  cooling waits a boot's sequence, the longest 105.3 s; the fan curve is the firmware's). The bench's own watch
  (`conditions.json`): the GPU of `spark-141e`, the node without fan control, at most 77 C during the release
  suite on both boots (10 and 12 C of headroom), `0 ms` in thermal slowdown on every node, no step halted; the
  record's was 80 / 77 C. The cooling lines (each node's hottest thermal zone, read after a step) show
  `spark-141e` at 86.7 C (boot 1) and 87.0 C (boot 2), against 84.9 C in the 11-30 screen.
- Memory: the release suite's lowest `MemAvailable` 18.86 GiB on the head and 20.54-20.56 GiB on the workers
  (record: 18.59 / 20.37-20.47), the single-stream suite's 18.96 / 20.55, the sampled suite's 20.39 / 22.02;
  `0.0 GiB` swap growth; the guards (5 GiB at start, 3 GiB steady) never fired. The builds' lowest
  `MemAvailable` was 81.6 and 82.2 GiB (the build guard's own record).
- Boots: warm, the JIT cache of the checkout shared with 1129 (TileLang warm index fast-loaded, 0 compiled):
  the dev arm's two first boots +81.8 s and within 89 s, boot 2 +74.4 s, the 1129 dev arm +77.8 s.

## Deviations from the dispatch

1. `build prepare` ran once without `--lock` before it (00:27-00:33 UTC): taken for a plan, it prepared the
   inputs and changed nothing in the tree. `--lock` rewrote nothing at `799031540` (the author had locked the
   arm in `5ef4e7967`), so the first build needed no lock commit; after the amendment it rewrote the lock,
   `source.json` and the arm, committed on the head (`e819e841e`) and fetched to the Mac.
2. The candidate changed inside the window: 0873 was amended (a test's assertion; `scheduler.py` byte for byte
   the screened file) after the first release gate failed two tests, the image was rebuilt as
   `spark-ds41f:sched-yield-2`, and gates 1-3 and every measurement ran on that image. The patch's sha256,
   head and tree therefore differ from the ones the 11-30 screening names.
3. The first release gate's bundles took `release_tests.py bundle`'s default model mount (the recipe's upstream
   hub cache, absent here) instead of the site's node-local 1017 checkpoint the 11-29 gate's bundle hand-edited
   in: 285 tests that the 11-29 gate ran skipped (`needs Hugging Face ... (offline)`). A fault of this window's
   bundle; the second gate's bundles carry the 11-29 edit (`prepare_bundles.py`).
4. Release tests: eighteen bundles of at most ten files, three at a time on a node (11-29: fifteen, up to four
   a node), 13 minutes a run on the warm TileLang cache; the second run's b12 failed one test under
   concurrency and its rerun alone is counted (the 11-29 gate's precedent for the same node).
5. `--cool-timeout 900` went with `--allow-mismatch --cool-below 60`, as the 11-29 reference ran.
6. The dev arm booted twice before its first suite: `suites.sh` exited before its first step on the boot of
   01:52:43 (its redirect to `rc/summary.txt` came before the `mkdir`), the chain went on to a second boot
   (01:54:31), which became boot 1 (`cand`); the first served nothing (`receipts/boots/nosuites-cand-boot1.*`).
   The boot script was still writing when that boot's files were renamed, so its start log and the first half
   of its rc file were lost; its container logs, mount check and log scan are kept, and `/v1/models` answered
   at 01:56:00, 89 s after the start. Boot 2 is a fresh boot (`cand-boot2`, 03:40:24).
7. The determinism gate ran six times a boot (the 11-29 tool twice each way, `token_determinism_text.py` once
   each way) instead of twice; the distinct-prompt streams of the 11-29 protocol ran too (about 3 minutes a boot).
8. The same-day control and the tier arm ran on dev arms (the 1129 image's and the candidate's), never on the
   production container, which stayed stopped from 00:26:30 until the restore; no load was sent to it.
9. The memory watcher's memory column held the GPU temperature during the first build (a quoting fault in the
   watcher, fixed before the second build and the suites; that build's three CSVs were rewritten with the value
   in the temperature column); the builds' `MemAvailable` is the build guard's own.
10. The hold was taken over, not rewritten: `holder`, `rule`, `note` and `current` changed, `since` and
    `expected_end` kept; `rule` and `note` say production is up after the restore.
11. The long-context row could not run under the bench (its thermal guard halted `c8-context-131k` on
    `spark-141e` at 80 C, the 1129 arm's run 06:23-06:49 UTC; the candidate's arm was booted for the same suite
    and the run was not attempted again). The step ran alone through Sonar's suite client on both arms instead,
    the 1129 arm twice (06:23 and 07:08 UTC) and the candidate's twice (06:49 and 07:18; the first attempts at
    06:51 and 07:05 ran nothing: a hand-written cooling loop compared `"53,"` with 60 and a heredoc-fed Python
    process was redirected from `/dev/null`; both fixed in `receipts/scripts/context_step.sh`). The 8,192 tier
    did not run the row.

## Restoration

`restore.sh` (`receipts/scripts/restore.sh`, 07:27:17-07:29:09 UTC):

- the candidate dev arm's containers stopped and removed with the arm's profile (`cluster stop --apply --remove
  --parallel`, rc 0; their logs kept under `receipts/restore/logs/`), after `c8-context-131k`;
- every node `git checkout --detach dcebc4d5b`: `dcebc4d5b dirty=0` on all four (`receipts/restore/nodes-back.txt`);
- `cluster start --replace --apply` from `config/cluster.json`: rc 0, API ready at +87 s (07:28:54;
  `receipts/restore/rc/start-production.txt`, `logs/start-production.log.txt`);
- `doctor --live` against `config/cluster.json`: rc 0, `configuration OK; live cluster matches with 6 warnings`
  (`receipts/restore/logs/doctor-production.log.txt`): the site's standing recommendations, no error;
- `/health` 200 and `/v1/models` 200, `vllm:num_requests_running` 0 (`receipts/restore/restore-health.txt`);
- `docker ps` on all four nodes `spark-ds41f spark-ds41f:1129 Up`, labelled `config/cluster.json`, image
  `e77f2d146d5c`, the recipe's two binds (`/hub:ro`, `/cache:rw`), draft depth 5, no `VLLM_SERVER_DEV_MODE` and
  no tier variable, each node at `dcebc4d5b` and clean (`receipts/restore/restore-docker-ps.txt`); no
  `sonar`, `bin/spark`, `memwatch` or chain process left on any node (`receipts/nodes/nodes-final.txt`);
- the hold kept: holder, `since` and `expected_end` as taken over, heartbeat 07:29:09Z, its rule and note say
  production is up after window A and the window stays the owner's to close (`receipts/restore/hold-final.json`);
- `docker tag spark-ds41f:sched-yield-2 spark-ds41f:1201` on the four nodes, for the promotion if the owner
  takes it (`receipts/restore/docker-tag-1201.txt`); production was not touched by it.

## Recommendation

**Promote the image, served at the 8,192 tier.**

- The image is sound: the release tests pass, the output is bit-identical to 1129's, and nothing that a
  decode-only or solo-prefill step measures moves.
- `docs/release-benchmark.md`'s letter ("no metric slower than the previous release") fails on the three
  stall-prefill rows at either tier, because the patch trades the long prefill's speed for its decode
  neighbours'; at 8,192 it fails by `-13` / `-16` / `-18 %`, at 4,096 by `-30` / `-37` / `-41 %`.
- This site is prefill-heavy (on 1129, a prefill ran in about 65 % of the busy time and prompt tokens were
  3.3x the output tokens), so 30-41 % on every multi-chunk prompt (a 131K document 17-19 s -> 25-30 s beside
  decode streams; under a stream of short turns its first token 18-39 s -> 28-50 s on 2026-11-30) is a large
  price for the last 0.3-0.4 s of decode wait. 8,192 keeps the larger part of the win: worst decode wait
  1.9 -> 1.1 s (`-40 %`), decode step p90 1.8 -> 1.0 s (`-44 %`), a short request's first token beside a long
  prefill 1.3-1.4 -> 0.8-0.9 s, the decode step mean `-31` to `-35 %`, for about 3 s more per 131K prefill
  under decode.
- The tier is a launch parameter of the same image: a deployment that puts decode first serves 4,096 by
  leaving `SPARK_DS41F_PREFILL_CHUNK_TIER` unset (the image's default, the better-measured arm here: two boots,
  and the 11-30 screen's), one that puts the long prompt first serves 8,192 by setting it. The promotion
  commit (`aotsukiqx/promote-1201`) names 8,192 in the shape's environment; that one line is the choice.
- What the recommendation rests on that is thin: the 8,192 tier has one boot (its `c16`, `c8` and solo prefill
  agree with the 4,096 boots', its stall rows sit between the record's and the 4,096's, as the chunk
  arithmetic says); the long-context row ran by hand on each arm once; and the stall steps' worst wait is a
  maximum over three repeats (`+16 %` and `+22 %` between the 4,096 boots at 3 and 11 streams), so the decode
  wait at a tier is known to about ±0.1 s, not better.
- Not a reason to wait: heat. `spark-141e`'s GPU read at most 77-78 C in the bench's watch during the suites
  with `0 ms` in thermal slowdown, and 81 C during the by-hand context step on both images alike, with the
  slowdown counters unchanged.
