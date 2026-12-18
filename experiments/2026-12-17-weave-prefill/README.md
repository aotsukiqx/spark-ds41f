# Candidate image `spark-ds41f:weave-prefill-1`: prefill chunks beside decode streams paced by a time budget (item 104, offline preparation)

The owner ruled on 2026-12-17: learn from MiaAI-Lab's v1.4 (`--weave-rows 1088 --weave-ms 76`: smaller
chunks while decoders run, yield by milliseconds), rebuild the image, open a candidate window. Production
under the 2026-12-16 burst (four prompts of 170K-322K tokens within about 130 s) held each decoding stream
to 2.9-6.0 tok/s against about 100 solo; the cause, settled in item 104, is 0873's prefill chunk sitting
between decode steps. This directory is the offline half: the patch, its tests, the lock, the arms and the
window brief. Nothing here has run on a node.

## Design

### What the budget measures, and where its number comes from

The budget bounds **one prefill chunk's compute time beside decode streams**: the milliseconds the four
decoding streams wait for one mixed step (a chunk plus their decode rows). Every iteration advances each
stream one step of about 2.3 tokens (the burst replay's Prometheus samples: 9.3-9.4 generated tokens per
iteration at 4 streams, under prefill and solo alike), so a stream's rate is 2.33 tokens divided by the
iteration time, and the mixed step is the long iteration.

The budget is spent at a **cost per token**, `SPARK_DS41F_PREFILL_S_PER_TOK`, default 1/9500 s. That rate
is the site's own accounting, read from the 2026-12-16 burst replay, not a guess:

- The engine's 10-second line (`vllm/v1/metrics/loggers.py:272-273`) reports prompt tokens at request
  completion: `Avg prompt throughput: 17008.3 tokens/s` in the window where the first prompt's 170,087
  tokens finished (`run-1217/base8192/engine.log`), 26,196.8 for 261,996, 32,181.1 for 321,825, 26,697.2
  for 267,014. Those are "a prompt's tokens over the 10 s window it ended in", not a step rate.
- The four prompts' walls (`run-1217/base8192/requests.jsonl`): 28.1 + 54.6 + 88.3 + 105.7 = 276.7 s for
  1,020,922 tokens, with the four decode streams riding every step and 40 decode tokens at each prompt's
  end. The first prompt alone (no other prompt prefilling beside it, 8,192 tier): 170,087 tokens in 28.1 s
  = 6,042 tok/s of wall, about 6,500 tok/s once its 40 decode steps are taken out at 50 ms each.
- The prefill suite's 32K / 131K / 262K rows read 9,201 / 9,668 / 9,574 tok/s on 1017 and 9,322 / 9,789 /
  9,756 on 1214 (`experiments/2026-12-15-ds1214-qualification`, item 104's handoff): the solo rate.

So beside decode streams a prompt prefills at 6,000-6,500 tok/s, solo at 9,500. The patch's default is the
**solo** rate (1/9500): it under-charges a mixed step by about a third, and that is the conservative
direction for the decoding streams only if the share is read as a ceiling on tokens, which it is (a share
is a token count, fixed at start-up). The window measures what the streams actually get; the handoff's
8,192 → 860 ms, 1,088 → 114 ms, 2,048 → 215 ms are this rate's arithmetic, and the site measured 712-1,153 ms
per mixed step in production at the 8,192 tier, i.e. closer to 6,000-7,000 tok/s under load. A budget set
from the solo rate therefore buys fewer tokens than its milliseconds suggest under load; the two arms
(`300` and `450` ms) sit on either side of one and two grid cells so the window reads which share each
buys in practice from the start-up line and the engine log.

**What the budget is not:** 0751's stall estimator (`_PREFILL_STEP_FIXED_S = 0.1517`,
`_PREFILL_STEP_MARGINAL_S_PER_TOK = 1.969e-4`, `_PREFILL_STEP_ATTN_S_PER_TOK2 = 2.044e-9`,
`scheduler.py:182-184`) is fitted on TP3's 6,096-token chunks: it reads an 8,192-token chunk as 1,833 ms
against the 862 measured and a 2,048 as 559 against 215, and it grows with context (1,034 ms for 1,088
tokens at 300K). It feeds the K=2 interleave's accumulator, not this budget. The budget's clock is a
constant per token, which is what the site's logs can support: the 10-second line has no per-step timing,
and Prometheus at 1 s samples cannot resolve one mixed step from its neighbours.

**Mia-Lab's 76 ms is not this site's number.** Their engine is C++/CUDA with its own CED replay (about 75 ms
on top of each chunk, their CHANGELOG); 76 ms is their replay's cost, and their rows are not our tokens.
Our replay is bounded in rows (below), and our budget is in tokens at our rate.

### The 2,048 grid stays; the smallest share beside decodes is one cell, 2,048 (about 215 ms)

The grid is what makes a chunk boundary absolute: `_aligned_prefill_chunk` (`scheduler.py:1227`) ends every
chunk at a multiple of the active threshold counted from the prompt's start, prefix-cache hits included
(0063's rationale: "a prefix-cache hit of 1536 tokens: the first chunk ends at 8096, as in a cold run").
0873 kept that invariant on its tier (patch line 14: a "positive multiple of the 2,048-token grid"; line 72:
"a cached prefix keeping the grid absolute"), so a prompt that ran under one tier continues under another
without a transition chunk, and a follow-up turn on a cached prefix prefills at the boundaries a cold run
would.

A time budget could in principle cut anywhere. It does not: the share is `floor(affordable / 2048) * 2048`,
floored at one cell (`scheduler.py:1204-1206`). So:

| budget (ms) | affordable at 1/9500 s | share (tokens) | about |
| --- | --- | --- | --- |
| 1,000 | 9,500 | 8,192 (= the tier, nothing changes) | 862 ms |
| 432 | 4,104 | 4,096 | 431 ms |
| 431 | 4,094 | 2,048 | 215 ms |
| 300 | 2,850 | 2,048 | 215 ms |
| 1 .. 215 | 9 .. 2,042 | 2,048 | 215 ms |

Below 2,048 the share would have to leave the grid, and the invariant would go with it: a turn whose
cached prefix ended mid-cell would prefill to a different boundary than a cold prompt, and 0751's
temperature-0 determinism record (which ran beside decode streams in its c8, c16, staggered and mixed
runs) could move. The window therefore measures the floor (2,048) and one cell up (4,096) against the
8,192 control; 1,088 is not reachable on this grid, and the design says so rather than breaking the grid
for it. If the floor is not enough, the next step is a grid of 1,024 (which 1,088 is not on either) or an
alignment that tolerates mid-cell boundaries, and that is a separate experiment.

### The last chunk is not split again

Mia-Lab splits a final CED chunk over 512 rows so that "chunk + about 75 ms of CED replay" stays under
about 170 ms. Here the CED decoder's replay is bounded in rows, not in the chunk's share:
`vllm/models/deepseek_v4_1/ced.py:20` sets `CED_WINDOW = 128`; `replay_rows` (`ced.py:160-163`) anchors
the floor at the prompt's end less 128 and keeps `min(limit, CED_WINDOW)` rows on the last chunk; every
chunk before it keeps one row (`ced.py:136`: "A chunk that ends at or before the floor keeps one row").
So the last chunk costs its share plus at most 128 rows, about 13 ms at the site's rate, whatever the share:
with a 2,048 share the last step is about 228 ms, with 4,096 about 444 ms. The budget already bounds the
share, the replay is a constant the budget can absorb, and there is no Mia-Lab-shaped tail to cut.

### Relation to 0751 and 0873

- **0751** (`experiments/2026-10-26-spark-ds41f-candidate/1107/vllm/0751-*.patch`) gated the 2,048 grid to
  contexts from 256K (patch lines 348, 396) and added the K=2 decode interleave once the accumulated stall
  reached 1.0 s.
- **0873** took the 256K gate away: the tier at every context below 512K, read once from
  `SPARK_DS41F_PREFILL_CHUNK_TIER` (production sets 8,192), with the admission of shorts under the tier.
- **0877 (this patch)** sits after both and lowers what 0873 resolved: `_context_aware_chunk_threshold`
  returns `_weave_share(min(threshold, tier))` on the decode-paced path (`scheduler.py:1180-1183`). The
  ceiling is still the tier; the floor is the grid. The stall interleave, the admission of shorts
  (`_prefill_fits_one_chunk`, `_short_inflight_prefills`) and the yield limit are untouched. From 512K the
  tier is 2,048 (one cell) and the budget changes nothing. Without decode peers, with the option off, or
  with the variable unset, the threshold is 0873's, step for step.

Neither 0751 nor 0873 is edited: both are in production and their patch files are records.

### The variables

| variable | default | read | meaning |
| --- | --- | --- | --- |
| `SPARK_DS41F_PREFILL_WEAVE_MS` | unset | once, `Scheduler.__init__` | the budget of one chunk's compute in ms; unset or empty = no budget |
| `SPARK_DS41F_PREFILL_S_PER_TOK` | 1/9500 | once, same | the cost per token the budget is spent at |

Invalid values (0, negative, non-integer, a non-positive cost) are one warning naming the value and no
budget, never an error at boot. The start-up line, when a budget is set, names the budget, the cost, the
grid and the smallest share: `prefill weave beside decode streams: 300-ms budget at 0.000105 s/token,
shares on the 2048-token grid, the smallest 2048 tokens (SPARK_DS41F_PREFILL_WEAVE_MS=300)`.

## What is in the directory

| File | What it is |
| --- | --- |
| `vllm/0877-…patch`, `vllm/series` | The patch (`sched: prefill chunks beside decode streams paced by a time budget`, 22,400 bytes, sha256 `5aa05739…`), and the series: `include ../../2026-12-16-copy31-image/vllm/series` plus the patch (749 patches). |
| `upstreams.lock.json` | The copy31 release's lock with the vLLM series of the candidate. Against `releases/spark-ds41f-1214-copy31/upstreams.lock.json` exactly seven leaves differ: `sources.vllm` `patch_series`, `patch_count` (749), `patch_head` (`98a6e4a419a1afef8fd363f14a3f78d3b0feb79a`), `expected_tree` (`f4b945316108bc601f7be3885cf9759305a6832c`), and `captured_at`, `updated_at`, `source_manifest`. `generated_from_baseline` stays `2026-12-16-spark-ds41f-1214-copy31`: the arms extend `config/cluster.json`, which promotes that baseline, and `cluster start` runs the doctor, which refuses a lock naming another. |
| `source.json` | The copy31 source manifest (`manifests/sources/2026-12-16-spark-ds41f-1214-copy31-source.json`) with this experiment's series, `candidate`, `base`, `added_patches`; `build prepare --lock` wrote the head, tree, count and fingerprint (`872b2c9c…`). |
| `tp4-switched.json` | The candidate arm: `config/cluster.json` + shape `tp4-switched-eb1a`, image `spark-ds41f:weave-prefill-1`, `expected_labels` tree `f4b94531…`, this lock, no variable. Its render differs from production's in the image name only. |
| `tp4-switched-weave2048.json` | The candidate plus `SPARK_DS41F_PREFILL_WEAVE_MS=300`: the floor share. Its render differs from the candidate's in that variable (with its `--env`) only. |
| `tp4-switched-weave4096.json` | The candidate plus `SPARK_DS41F_PREFILL_WEAVE_MS=450`: two cells. Same, in the value only. |
| `burst-replay/replay.py` | The burst replay (6,281 bytes when the coordinator wrote it; this copy is byte-identical): four decoders at 6,000 tokens each, four long prompts from the 8th second 10 s apart, `/metrics` sampled every second, the engine log pulled at the end. Its arm check reads `SPARK_DS41F_PREFILL_CHUNK_TIER` and `VLLM_SERVER_DEV_MODE` from the container; `scripts/replay.sh` wraps it for this window's arms (which are told apart by `SPARK_DS41F_PREFILL_WEAVE_MS`). |
| `burst-replay/prompts/p1.txt` … `p4.txt`, `manifest.json` | The four prompts (170,044 / 261,953 / 321,782 / 266,971 tokens per the manifest; sha256 `76282b34…`, `d8a4ecc8…`, `fe8f7a36…`, `bfeef8ef…`), 5.17 MB in all: in the repository because the window worker has no other way to reach them. |
| `burst-replay/prefill_window.py` | The reading script (2,237 bytes, byte-identical): the per-stream decode rate over the seconds a prefill was running (`num_requests_running > 4`), the worst 10 s, the waiting share, from the Prometheus samples. |
| `scripts/burst_read.py` | The reading from the **engine's own 10-second line**, which the owner ruled the record (`Avg generation throughput` over the windows with `Running > 4`), with the Prometheus reading beside it as the reference. |
| `scripts/` | The gates and helpers the brief calls, and `brief_check.py`, the offline checker. |
| `window-brief.md` | The window brief. |

## Verified offline (this Mac, 2026-12-17)

- `build prepare --only vllm` on the copy31 release (00:02:49Z-00:03:59Z): `.work/build/vllm-19f2c20ed4d6-69cd9941`, `vllm: prepared
  27b970e7f23a (tree a3fc638f0867)`, 748 commits, clean. The 38 tests of `test_aligned_prefill_chunks.py` and `test_prefill_yield.py` pass on it
  (38 passed, 00:05:35Z).
- `build prepare --lock --only vllm` on the candidate arm (00:22:47Z-00:25:07Z): `locked build identifiers in … source.json,
  … upstreams.lock.json, … tp4-switched.json`; `vllm: prepared 98a6e4a419a1 (tree f4b945316108)`, 749 commits over the base, clean,
  `git diff --check` rc 0. The lock's `expected_tree` is the prepared tree's `HEAD^{tree}`.
- On the official tree: **52 passed** (00:25:17Z-00:25:36Z): the 38 unchanged, 14 new. Fifteen mutations of `scheduler.py` each fail at
  least one new test (listed in the patch's Tests paragraph; `.work/mutate.sh` ran them, then was deleted).
- `scripts/release_tests.py check` on the official tree: `235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0
  problems`; 175 gate files (0877 adds no test file, so `config/release-tests.json` is untouched).
- `bin/spark doctor` offline (refuse stubs first on PATH): candidate `configuration OK`; the two weave arms OK with one `qualified config
  drift` warning each (the one variable).
- Renders (`render spark-eb1a`, token Counters): candidate against `config/cluster.json --shape tp4-switched-eb1a` (production: its
  profile label on the nodes is `config/cluster.json`, the site shape `tp4-switched`, the environment `tp4-switched-eb1a`) differs in
  the image name only; `weave2048` against the candidate in `--env SPARK_DS41F_PREFILL_WEAVE_MS=300` only; `weave4096` in
  `--env SPARK_DS41F_PREFILL_WEAVE_MS=450` only. Note: rendering `config/cluster.json` without `--shape` gives `tp4-ring`, the default
  shape, and is **not** production; the first comparison made that mistake and read 22 differing tokens.
- `scripts/brief_check.py`: every check passed, with the refuse stubs first on PATH (their log: 0 lines): static (55 blocks and
  their heredoc bodies), the stop gate's six cases, the boot gate's thirteen, the replay's arm check's seven, the relay against a
  placeholder fork (the nine literal hashes equal `git show` at the branch tip), the gate scripts on the 12-16 and 12-15 receipts
  (the burst reading reproduces 8.1 / 5.6 on `run-1217/base8192`; the burst gate stops the 4,096 tier on prompts at +25.9 % and
  fails the 2,048 at +59.7 %), every closing check with an all-success and a one-failure input (10 of 10), and the facts (the lock's
  seven leaves, the series' 749, the patch's sha256, 847 frozen files byte-identical to `site/on-main`, the four prompts' sha256 and
  token counts, the three renders, the 29 reused blocks each a verbatim block of the 12-16 brief at `79bcacbfc`, the timetable's
  21 rows, no identifier of the 12-16 window left in the brief).
- The two-input discipline found one real gate defect: `boot-gate.sh` passed a weave arm on which a node carried another budget
  value (it counted the matching lines, not the wrong ones). Fixed in `a3e48ac43c`: four weave lines in all, every one the value,
  none when unset. The mutations' missing targets found two more: the prepare gate's and the image-labels gate's ABORT messages
  named the 12-16 window's tree while their checks compared this candidate's (`d827cfa933`).
- `scripts/mutations.py`: eighteen mutations of the brief and its scripts (sudo added, the boot gate's Engram direction inverted,
  dev mode no longer required off, the stop gate failing open and its poll loop removed, a hash digit, the tree digit, the image rc
  gate weakened, the prepare gate's tree check removed, the burst gate's prompt band widened tenfold, the replay's arm check
  removed, a timetable row, a receipt renamed, the engine-line ruling removed, the lock naming another baseline, a frozen file
  touched, a reused block edited, `--apply` added to `doctor --live`); each must make the checker exit 1. The script restores
  the whole tree after each (a path-scoped restore once left a frozen file dirty and ate an uncommitted edit beside it).

## What can only be verified in the window

- The build on the head and the image label `local.spark-ds41f.vllm.tree` = `f4b94531…` on four nodes with one image id.
- Every boot's `reused=True` × 8 with `written_bytes=0` (the weights do not change).
- The candidate's default boot behaving as production: the start-up line without `prefill weave`, the tier 8,192, and the burst replay's
  readings within the day's noise of the control's (section 6.2 of the brief).
- What each budget buys in practice: the start-up line's share, and the engine's 10-second lines under the burst.
- The determinism record on this image (two boots, `det_record.py --one` against the 12-15 record), for the candidate and for the floor arm.
- The c1 tool-call proxy on the candidate and the floor arm against the control (the single-stream figure the brief reports).
- That the burst replay's four decoders and four prompts complete as they did on 2026-12-16 (4/4 and 4/4, no errors).
