# Draft depths 2 and 3 screened on the 1129 image (spark-eb1a, 2026-12-01)

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commit `bfa73a9f5`) and
> re-homed here unchanged except for this note. It ran on the spark-eb1a site's production image
> (`spark-ds41f:1129`, the site's image of candidate-77's stack) with the patch's `confidence.py`
> bind-mounted (`../2026-12-01-draft-depth/`); the arms extend that fork's site arm
> (`experiments/2026-11-29-site-on-main/` there) and resolve there. The profile it cites is
> `../2026-12-01-profile/` (another request, on this repository's main once merged); its scripts
> are that record's `receipts/scripts/`.

**Question.** Is a DSpark draft depth below 5 worth building into the image? Depths 2 and 3
could not start until vLLM 0874 made the confidence head declare its calibrate kernel at the
configured depth (`experiments/2026-12-01-draft-depth/`); the same README's break-even: at
`c16 k=16` the speculative path costs 62 ms a step, depth 3 keeps 93.9 % of the tokens a step
and depth 2 86.0 %, so depth 3 pays if draft iterations are at least 33 % of that 62 ms and
depth 2 if they are 49 %.

**Answer.** **Neither depth is worth the image on this workload.** Both boot and serve on the
1129 image with vLLM 0874's `confidence.py` bind-mounted (no `KernelNotPreparedError`, the
engine's startup warm-up completed on every boot), and both move every point the wrong way, the
same in both boots: depth 3 reads 129.96 ms at `c16 k=16` (-2.1 %) for 263.9 tok/s (-2.2 %),
85.4 ms at `c8 k=8` (-3.9 to -4.0 %) for 204.2-204.5 tok/s (-2.5 to -2.6 %) and 25.9 ms at `c1`
(-6.1 %) for 86.2-86.3 tok/s (-0.9 to -1.0 %, inside the control's own two boots' 85.8-87.1);
depth 2 reads 122.3-122.5 ms (-7.7 to -7.9 %) for 255.8-256.1 tok/s (-5.1 to -5.2 %),
81.9-82.0 ms (-7.8 to -7.9 %) for 198.0-198.4 tok/s (-5.4 to -5.6 %) and 24.4 ms (-11.5 to
-11.6 %) for 83.2-83.3 tok/s (-4.3 to -4.4 %). No point meets its break-even step (depth 3:
124.6 / 83.5 / 24.5 ms; depth 2: 114.1 / 76.5 / 22.4): acceptance per position is what the
README expected, so a stream loses 4.4 % (depth 3) to 12.4 % (depth 2) of its tokens a step at
`c16 k=16`, and the step loses less. The saving tracks the rows the drafter sends to the target
(1.1 ms a verified row at c16, 1.3 at c8, the profile's own per-row cost of the MoE grouped
GEMM, `experiments/2026-12-01-profile/`), not the drafter's iterations, which cost the step
nothing measurable at c16 and c8; adaptive verification trims those rows only from 2.29 to 2.05
to 1.70 a draft when the depth goes 5 → 3 → 2. The patch does what it claims and is harmless at
depth 5 by its tests; the depth stays 5.

## Variable

- **Base**: the site's dev arm `experiments/2026-11-29-site-on-main/tp4-switched-dev.json`
  (image `spark-ds41f:onmain-c77-1`, the 1129 digest `sha256:e77f2d146d5c`;
  `VLLM_SERVER_DEV_MODE=1`; depth 5).
- **Arms**: `experiments/2026-12-01-draft-depth/d2.json` and `d3.json` at commit `068b1ebcf`
  (`site/on-main`): the dev arm with `screen/confidence.py` (vLLM 0874's file, sha256
  `16e13453e17fcce5b5e251abc625b050ea0ac6d173ee0360ffdbb046da723f41`) bind-mounted read-only
  over the image's `/opt/spark-ds41f/candidate/vllm/vllm/models/deepseek_v4_1/tilelang/confidence.py`
  and `num_speculative_tokens` 2 or 3 inside `--speculative-config`. Two variables against 1129
  as served, both meant (without the mount a depth other than 5 raises
  `KernelNotPreparedError` at the first draft). Adaptive verification and every other key stay
  the dev arm's.
- **Rendered on the head** after the relay, all four nodes at `068b1ebcf dirty=0`
  (`receipts/relay-depth.txt`): `d2.json` and `d3.json` for `spark-eb1a` are byte-identical to
  the Mac's renders of the same commit (sha256 `c1cf71db…` and `966bf5bd…`, 273 tokens), and
  differ from the dev arm's render in exactly two places: the `--volume` of the overlay and the
  depth key (`5` → `2`, `5` → `3`) inside the one `--speculative-config` value.
- **Controls**: the 11-30 runs of the dev arm on the same image (`experiments/2026-11-30-step-scaling/README.md`,
  `receipts/runs/a-k16.json`, `b-ctx0.json`) and the 11-29 single-stream `c1`
  (`manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched-single-stream/c1.json`), not rerun.
- **Runs per boot** through the pinned Sonar (`scripts/sonar_run.py`'s module, the 11-30 scan's
  arguments: closed loop, temperature 0, 256 output tokens, fresh salt per request, thinking
  off): `c16 k=16` (`~/rt1130/runs/k16.jsonl`, sha256 checked against the recorded file),
  warm-up 30 s, window 180 s; `c8 k=8` (`k8.jsonl`); `single-stream c1`, the suite step's own
  arguments (the default prompt set of 256, warm-up 60 s, window 300 s). Before every run the
  suite's cooling wait below 60 C (not an abort condition in this window: at a 600 s timeout the
  run starts anyway and the readings are recorded; every run here cooled within 0-60 s) and
  `MemAvailable` at least 6 GiB on every node (21.6-23.0 GiB throughout). The GPU temperature was
  sampled every 10 s during every run; the hottest GPU read 70 C (`spark-141e`, the `k16` runs
  of depth 3), 14 C from its slowdown limit. No request failed, none foreign, no preemption.

## The mount took, and the arms boot

| boot | stop rc | start rc | API ready | container's depth | `docker exec spark-ds41f sha256sum` of the mounted file | binds on the four nodes | container log, four nodes |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| `d2-b1` | (none running) | 0 | +115.4 s (new warm index) | 2 | `16e13453e17f…` = the overlay | the overlay `:ro` on all four; overlay sha256 on each node's copy `16e13453e17f…` | `KernelNotPreparedError` 0, `Traceback` 0, `ERROR` 0; `TileLang warm index: 0 fast-loaded, 324 compiled/missed` (323 at depth 5), `Application startup complete` |
| `d2-b2` | 0 | 0 | +75.8 s (warm) | 2 | — (binds inspected) | the overlay `:ro` on all four; overlay sha256 on each node's copy `16e13453e17f…` | `KernelNotPreparedError` 0, `Traceback` 0, `ERROR` 0 |
| `d3-b1` | 0 | 0 | +104.2 s (2 + 17 kernels compiled for the depth) | 3 | `16e13453e17f…` = the overlay | the overlay `:ro` on all four; overlay sha256 on each node's copy `16e13453e17f…` | `KernelNotPreparedError` 0, `Traceback` 0, `ERROR` 0; `TileLang warm index: 323 fast-loaded, 2 compiled/missed` then `156 fast-loaded, 17 compiled/missed` (index `deadd088353bb40d`, the same as depth 2's: its digest hashes the patched file), `Application startup complete` |
| `d3-b2` | 0 | 0 | +74.3 s (warm) | 3 | — (binds inspected) | the overlay `:ro` on all four; overlay sha256 on each node's copy `16e13453e17f…` | `KernelNotPreparedError` 0, `Traceback` 0, `ERROR` 0 |

`receipts/depth/<boot>.boot.rc`, `.mount-check.txt`, `.logscan.txt`, `.start.log.txt`,
`.env.txt`, `.cmd.json`; the one `docker exec` of each depth is its first boot's sha256 (the
container's command and environment were inspected, not exec'd, on the second). The engine's
startup warm-up, which at depth 1 died at its first draft, completed on every boot here
(`Application startup complete`, API 200); the first runs' counters then show the drafter
working at the depth (draft tokens per draft 1.7-1.8 at depth 2 and 2.0-2.2 at depth 3, below).

## Runs

Step ms is 1000 / engine steps per second over the window (the interval over the 10 sub-windows); tokens per
stream per step = output tokens a step / streams; verified rows per draft is Sonar's `draft_tokens_per_draft`
(the rows adaptive verification sends to the target per draft, the depth's ceiling 5, 3 or 2); survival is the
acceptance at positions 0-2. `receipts/table.txt` has the same rows with TTFT and the engine's counters.

| Depth | Boot | Run | Step ms (±95 %) | Step vs 5 | Output tok/s | Tok/s vs 5 | Tok/stream/step | Accepted per draft | Verified rows per draft | Survival, positions 0-2 | Break-even step | Max GPU C |
| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: |
| 5 (control) | 11-30/29 | `k16` | 132.74 (±0.5 %) | | 270 | | 2.239 | 1.47 | 2.29 | 0.716/0.399/0.189 | | |
| 5 (control) | 11-30/29 | `k8` | 88.89 (±0.3 %) | | 210 | | 2.331 | 1.51 | 2.44 | 0.714/0.416/0.204 | | |
| 5 (control) | 11-30/29 | `c1` | 27.58 (±1.2 %) | | 87 | | 2.402 | 1.45 | 2.60 | 0.678/0.389/0.207 | | |
| 2 | 1 | `k16` | 122.53 (±0.5 %) | -10.2 ms (-7.7 %) | 256.1 | -5.1 % | 1.961 | 1.06 | 1.70 | 0.690/0.371/0.000 | ≤ 114.1 ms: not met | 69 |
| 2 | 1 | `k8` | 82.0 (±0.3 %) | -6.9 ms (-7.8 %) | 197.9 | -5.6 % | 2.029 | 1.08 | 1.78 | 0.682/0.401/0.000 | ≤ 76.5 ms: not met | 68 |
| 2 | 1 | `c1` | 24.39 (±0.6 %) | -3.2 ms (-11.6 %) | 83.3 | -4.3 % | 2.032 | 1.07 | 1.73 | 0.681/0.384/0.000 | ≤ 22.4 ms: not met | 68 |
| 2 | 2 | `k16` | 122.28 (±0.5 %) | -10.5 ms (-7.9 %) | 255.8 | -5.2 % | 1.955 | 1.06 | 1.69 | 0.689/0.369/0.000 | ≤ 114.1 ms: not met | 70 |
| 2 | 2 | `k8` | 81.89 (±0.3 %) | -7.0 ms (-7.9 %) | 198.4 | -5.4 % | 2.031 | 1.09 | 1.78 | 0.685/0.402/0.000 | ≤ 76.5 ms: not met | 68 |
| 2 | 2 | `c1` | 24.41 (±0.6 %) | -3.2 ms (-11.5 %) | 83.2 | -4.4 % | 2.033 | 1.07 | 1.73 | 0.681/0.385/0.000 | ≤ 22.4 ms: not met | 68 |
| 3 | 1 | `k16` | 129.96 (±0.5 %) | -2.8 ms (-2.1 %) | 263.9 | -2.2 % | 2.144 | 1.27 | 2.05 | 0.693/0.388/0.192 | ≤ 124.6 ms: not met | 70 |
| 3 | 1 | `k8` | 85.35 (±0.3 %) | -3.5 ms (-4.0 %) | 204.2 | -2.6 % | 2.180 | 1.30 | 2.10 | 0.694/0.408/0.199 | ≤ 83.5 ms: not met | 69 |
| 3 | 1 | `c1` | 25.9 (±0.7 %) | -1.7 ms (-6.1 %) | 86.2 | -1.0 % | 2.234 | 1.28 | 2.18 | 0.682/0.393/0.204 | ≤ 24.5 ms: not met | 68 |
| 3 | 2 | `k16` | 129.96 (±0.4 %) | -2.8 ms (-2.1 %) | 263.9 | -2.2 % | 2.144 | 1.27 | 2.05 | 0.693/0.388/0.192 | ≤ 124.6 ms: not met | 70 |
| 3 | 2 | `k8` | 85.43 (±0.2 %) | -3.5 ms (-3.9 %) | 204.4 | -2.5 % | 2.183 | 1.30 | 2.10 | 0.692/0.410/0.199 | ≤ 83.5 ms: not met | 68 |
| 3 | 2 | `c1` | 25.89 (±0.8 %) | -1.7 ms (-6.1 %) | 86.3 | -0.9 % | 2.235 | 1.28 | 2.18 | 0.682/0.393/0.204 | ≤ 24.5 ms: not met | 68 |

## Reading

1. **Both depths boot and serve** (above); the first boot of a depth compiled its calibrate kernel
   (`324 compiled/missed` at depth 2; `2 compiled/missed` at depth 3) and the TileLangKernels set
   again (`173`, `17`), +115 s and +104 s against +76 s warm.
2. **Every point moves the wrong way, the same in both boots.** The two boots of a depth agree
   within 0.3 ms and 0.5 tok/s at every point (depth 3's `k16` reads 129.96 ms and 263.9 tok/s
   twice). Against depth 5 the step falls 2.1 % (depth 3) and 7.7-7.9 % (depth 2) at `c16 k=16`,
   3.9-4.0 % and 7.8-7.9 % at `c8 k=8`, 6.1 % and 11.5-11.6 % at `c1`; the output falls 2.2 % and
   5.1-5.2 % at c16, 2.5-2.6 % and 5.4-5.6 % at c8, 0.9-1.0 % and 4.3-4.4 % at c1. The README's
   break-even steps (the step a depth may not exceed to keep depth 5's throughput: 124.6 / 83.5 /
   24.5 ms at depth 3, 114.1 / 76.5 / 22.4 at depth 2) are not met at any point; depth 3's `c1`
   lands inside the control's own two boots (87.1 and 85.8 tok/s) and nowhere else.
3. **Acceptance per position is the README's own**, so the tokens lost a step are the model's, not
   a surprise: survival at positions 0/1/2 reads 0.69/0.39/0.19-0.20 at depth 3 and 0.68-0.69/0.37-0.40
   at depth 2 against the README's 0.715/0.385/0.191 and the control's 0.68-0.72/0.39-0.42/0.19-0.21.
   A stream's tokens a step fall 2.24 → 2.14 → 1.96 at `c16 k=16` (-4.4 %, -12.4 %; the README
   expected 2.10 and 1.93 from its survival), 2.33 → 2.18 → 2.03 at `c8 k=8`, 2.40 → 2.23 → 2.03 at
   `c1`; accepted per draft 1.47 → 1.27 → 1.06; verified rows per draft 2.29 → 2.05 → 1.70 at c16
   (2.44 → 2.10 → 1.78 at c8, 2.60 → 2.18 → 1.73 at c1): adaptive verification trims the rows a
   little as the depth falls, nothing like proportionally.
4. **The step saves less than the tokens lose, and the saving tracks the verified rows, not the
   drafter's iterations.** At `c16 k=16` the step saves 2.8 ms (depth 3) and 10.2-10.5 ms (depth
   2) while the rows a step sends to the target fall by 3.8 and 9.5 (16 streams x 0.24 and 0.60
   rows a draft): 1.08 ms a row at depth 2, against the profile's 1.05 ms a row at `c16 k=16`
   (`experiments/2026-12-01-profile/`, where the step is the MoE grouped GEMM answering the
   step's rows and their token diversity and the drafter's own kernels are 0.3-0.6 ms a step);
   the depth-3 point reads 0.73 ms a row, less, inside the control's own 128-133 ms run-to-run
   range. At `c8 k=8` both depths read 1.3 ms a row (5.3 and 2.7 rows, 7.0 and 3.5 ms; the
   profile: 1.37). So a drafter iteration costs the step nothing measurable at c16 and c8; under
   the README's model (iterations 4.6 → 2.8 → 1.8) the savings put them at f = 0.11 and 0.27 of
   the speculative path's 62 ms, where the README needs 0.33 and 0.49. At `c1`, where the step
   is launch-bound (about 1,500 launches in 27.6 ms), the iterations do cost: 1.7 ms (depth 3)
   and 3.2 ms (depth 2) saved, against the 1.7 and 3.8 ms the lost tokens need.
5. **Verdict.** Depth stays 5 on this workload. The screen's hard condition (`c1` not lower) fails
   at depth 2 (83.2-83.3 against 85.8-87.1 tok/s) and is not met at depth 3 either (86.2 and
   86.3 against 87.1); the c16/c8 verdicts are `worse` at both depths in both boots. vLLM 0874
   itself does what it claims (the registry follows the configured depth; depth 5 declares the same
   two calls as before, by its tests) and is what let this screen run without an image; it may enter
   the series for that, with no depth change. A lever the numbers point at instead: the grouped
   GEMM's cost per verified row (1.4 ms a row at 16 diverse streams is 80 % of the step), which a
   shallower draft does not reach because adaptive verification already trims the rows.

## What this does not say

- Two boots and one run a point per depth; the controls are one run a point from 11-30 (c16, c8)
  and two from 11-29 (c1: 87.1 and 85.8 tok/s on its two boots). The flat part of the c16 k=16
  step moves 128-133 ms from run to run on 11-30; the depth-2 step (122.5 ms, two boots) is
  below that whole range, so the sign of its step change is settled, its size to about ±5 ms.
- The drafter's iteration count was not measured: `vllm:spec_decode_num_drafts_total` counts
  one draft per request per step in this build (16-17 a step at c16 whatever the depth), not
  iterations. The share f is computed under the README's model of the iterations (4.6, 2.8, 1.8
  a step), and the profile's own reading of where the step goes
  (`experiments/2026-12-01-profile/`: the grouped GEMM's time follows the step's token
  diversity and row count, the drafter's own kernels are 0.3-0.6 ms a step) says why the model
  over-pays a shallower depth: the rows the drafter adds to the verification pass cost more
  than its iterations.
- Output text under depths 2 and 3 was not compared with depth 5's (greedy block verification;
  the client records no text). The determinism gate of a release is not run here; the screen
  judges speed only.
- Copy drafts (`copy_drafts.max_drafts` 16) refill saved DSpark rows on text with copy hits;
  the prompts here are the default set's short texts.

## Window and restore

Owner's maintenance window of 2026-12-01, window B, after the profile phase
(`experiments/2026-12-01-profile/`), 23:01-00:17 UTC, under the head's `~/spark-hold.json`
(kept, heartbeat refreshed; the window stays the owner's to close).
Commit `068b1ebcf` went to the four nodes by bundle `ad1bfecd0..site/on-main` (30,247 bytes,
sha256 `c3e517dd…`), head first, every node `068b1ebcf dirty=0` before every boot
(`receipts/depth/*.boot.rc`). The profiled arm's containers were stopped and removed at
23:01:08Z after its traces were copied out of the cache directory; the four boots and their runs
took 23:01:37Z-00:11:29Z (`receipts/chain-depth.log.txt`).

**Restore (00:11:29-00:17:29Z).** `restore_final.sh` kept the d3 containers' logs, stopped and
removed them (`stop rc=0`, 00:11:37Z), put the four nodes back at `dcebc4d5b` (`dirty=0` on all
four, `receipts/restore/nodes-back.txt`) and then refused at its own nodes-back check (rc 95):
the check greps for the commit's first eight characters followed by ` dirty=0`, and
`git rev-parse --short` prints nine for this commit (`dcebc4d5b`), so the pattern never matched.
The prepared `restore.sh` carries the same line (fixed there in this commit). Production stayed
down four minutes while the worker read the records and ran the remaining steps through
`receipts/scripts/restore_tail.sh` (which re-reads the nodes and matches the short SHA git
prints): `cluster start --apply --replace` from `config/cluster.json` rc 0 at 00:17:17Z (API
ready at +72.9 s); `doctor --live` rc 0, `configuration OK; live cluster matches with 6
warnings` (the site's known recommendations); `/health` 200, `/v1/models` 200; on all four nodes
`spark-ds41f | spark-ds41f:1129 | config/cluster.json`, image `sha256:e77f2d146d5c`, started
00:16:05Z, the command's `num_speculative_tokens` 5, no `--profiler-config`, no
`VLLM_SERVER_DEV_MODE` or `VLLM_DS41_LSA`, the two binds of the production recipe itself
(`/hub:ro`, `/cache:rw`) and no overlay; no leftover `sonar`, `bin/spark` or window process on
any node; `vllm:num_requests_running` 0 (`receipts/restore/`). The hold is kept, its heartbeat
and note refreshed and its rule now saying production is up and the window stays for the owner
and window A (`receipts/hold/`).

Deviations: the restore's refusal above (production down 00:11:37-00:16:05Z instead of the
scripted 20 s); nothing else in the screen's own steps. The scripts are in
`experiments/2026-12-01-profile/receipts/scripts/` (`depth_phase.sh`, `boot_arm.sh`,
`depth_runs.py`, `chain_depth.sh`, `restore_final.sh`, `restore_tail.sh`, `depth_table.py`);
the chain ran the boots and runs of `d2-b2`, `d3-b1` and `d3-b2` and the restore unattended
after `d2-b1`'s runs, stopping at the first failure (`receipts/chain-depth.log.txt`).

Raw outputs on the head, `~/rt1201b/depth/` (copied here under `receipts/depth/`): each boot's
`boot.rc`, `start.log`, `stop.log`, `mount-check.txt`, `logscan.txt`, `env.txt`, `cmd.json`,
the container logs of the four nodes; `results-<boot>.json` (every run's numbers, temperatures,
memory, the engine's spec-decode counter deltas), `runs/` (every Sonar result and log), `rc.txt`,
`d<depth>-b<n>.runs.log`. The restore's records are in `receipts/restore/`.
