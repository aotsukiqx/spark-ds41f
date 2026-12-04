# Torch profile of the decode step's growth (spark-eb1a, 2026-12-01)

**Question.** Two amounts the 2026-11-30 scans measured on the 1129 dev arm had no kernel-level
attribution. At 16 streams the decode step grows by 63 ms from one prompt (69.7 ms) to 16
(132.7 ms); 41 ms of it remains without a drafter (`experiments/2026-11-30-step-attribution`). At 8
streams a per-stream context of 32K adds 13 ms (88.9 to 102.4 ms), the same at 131K
(`experiments/2026-11-30-step-scaling`). Which kernel families carry the 63 ms, and which path
carries the 13 ms?

**Answer.**

1. **The 63 ms is one kernel: the target's MoE grouped GEMM** (`moe_grouped_fp8_fp4_gemm_kernel`,
   86 launches a step, one per MoE layer per GEMM). Between the steady 16-stream decode steps of
   `c16-k1` and `c16-k16` the step grows by 45.6 ms and the grouped GEMM by 46.4 ms (54.7 to
   101.1 ms a step) at the same launch count; every other family moves by less than 0.6 ms and
   the GPU idle within 0.1 ms a step. The grouped GEMM's time follows how many different tokens the
   step carries, not how many: in one trace of the one-prompt load, at sixteen streams and the
   same 96 scheduled tokens, it takes 18.4 ms a step while the sixteen streams write the same
   token (lockstep, 47.3 ms steps), 45.4 ms once they write the same text at different positions
   (81.4 ms), and 101.1 ms with sixteen different prompts (130.5 ms). The drafter's own kernels
   (`drafter (dspark)`, `speculative verification`) are 0.3-0.6 ms a step in every one of these;
   the grouped GEMM carries the target's 41 ms, and the drafter's extra 22 ms of prompt
   sensitivity is the same kernel answering 96 rows instead of 16 [INFERENCE: the launch counts
   say the grouped GEMM is the target's; no drafter-less trace was taken].
2. **The 13 ms is not in the decode step; it is the restart prefill over the cached document.**
   The steady 8-stream decode step costs 88.5 ms at 32K per stream against 87.9 ms at no context
   (+0.6 ms: attention +0.3 ms owned and +1.2 summed over the family, indexer score and top-k
   +0.1 ms, grouped GEMM -1.4 ms). What the context costs is the step that schedules a
   stream's restart: 94-241 ms of GPU work at 32K against 85-118 ms at no context, one per
   restart (eight per 110 steps), and today a host stall beside them: one restart step of
   2,367 ms with 2,212 ms of GPU idle. This is why the day's `c8-ctx32K` control did not
   reproduce the recorded run (205.95 against 102.4 ms, TTFT p50 1.87 s against 0.55 s); the
   recorded 13 ms is the amortised restart cost of a day without the stall [INFERENCE].

The step is GPU-bound in every trace (idle 0.01-0.3 % of the steady steps); the lever is the
grouped GEMM's dependence on token diversity (expert groups touched per layer), not host time,
not attention, not the drafter.

## Setup

- Window B of the owner's maintenance window of 2026-12-01 (22:22-00:17 UTC; all times UTC).
  Hold `~/spark-hold.json` on the head written by the worker (`receipts/step0/hold.txt`), the
  production service stopped from `config/cluster.json` at 22:22:29 (`stop rc=0`, four nodes
  at `dcebc4d5b`, `vllm:num_requests_running` 0 before the stop; `receipts/step0/`).
- Commit `ad1bfecd0` (`site/on-main`, `experiments/2026-12-01-profile-prep`) on the four nodes by
  bundle `dcebc4d5b..site/on-main` (682,186 bytes, sha256 `d4500bcc…`), head first; every node
  printed `ad1bfecd0 dirty=0` (`receipts/relay.txt`).
- **Render check on the head** (`receipts/render-check-head.sha.txt`, `receipts/renders/`): the
  profiled arm `experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json` and the dev
  arm it extends rendered for all four nodes from the head's checkout are byte-identical to the
  Mac's `experiments/2026-12-01-profile-prep/receipts/renders/` (8 files, `cmp`); head sha256
  `3db7d279…` (273 tokens) against the dev arm's `8daf8def…` (271). The head lacks
  `config/nodes.json`, so `render_check.py` itself refuses there; the renders were compared
  directly.
- **The profiled arm booted** (`receipts/boot/`): `cluster start --replace --apply
  --unqualified-shape` rc 0 at 22:24:42Z, API ready at +81.0 s; `/v1/models` 200; image
  `spark-ds41f:onmain-c77-1` (`sha256:e77f2d146d5c`, the 1129 digest), `VLLM_SERVER_DEV_MODE=1`,
  no `VLLM_DS41_LSA`, the container's command carrying `--profiler-config` with the six keys of
  the README (with_stack false).
- Four rounds through `experiments/2026-12-01-profile-prep/scripts/rounds.py` (the prepared
  driver, unmodified) from 22:25:21Z to 22:53:54Z: per round cooling below 60 C, MemAvailable at
  least 6 GiB on every node, a 15 s warm-up, the 2026-11-30 scan's own Sonar call as an
  unprofiled control (warm-up 30 s, window 180 s), then the same call with `--duration 20`
  under the torch profiler (`/start_profile` once the load decoded steadily and the 30 s
  warm-up was over, `/stop_profile` when the run returned), traces filed under
  `cache/profiles/step-attr/<round>/` on every node. Every round rc 0; no request failed; lowest
  MemAvailable while profiling 17.11 GiB (floor 4); the hottest thermal zone after a round 61 C.
- A fifth round for the lockstep phase (below): `rounds.py`'s `one_round` through
  `receipts/scripts/k1lockstep.py`, the client asked for 1,024 output tokens per request so
  that every stream's first request (sixteen copies of one prompt generating the same text in
  the same steps) lasts about 430 steps and falls inside the profiler's window; profiler from
  7.1 s for 35 s. Two instances of it ran (deviation 3): instance A's trace is the one read.
- **Reading**: rank 0's trace on the head, copied to the Mac; `analyze_trace.py` with two
  additions made in this window (`experiments/2026-12-01-profile-prep/scripts/analyze_trace.py`):
  `--min-requests N` keeps, under `--decode-only`, the decode steps of at least N generation
  requests, so that the run's ramp-down (streams finishing, fewer requests a step) is left out of
  the steady step; and four family rules for the twelve kernel names the 1129 image adds
  (`kernel-families.json`: `speculative verification`, `drafter (dspark)` for the Markov head and
  draft budget, `sampling (logit bias)`, `scheduler/metadata` for `prepare_prefill_inputs_kernel`;
  assigned from the 1107-era tree's `v1/worker/gpu/spec_decode/*.py` and `sample/logit_bias.py`
  [the 1129 tree itself was not read]). `steps_by_span.py` and `step_kinds.py` (new, beside it)
  split one trace's steps by their own length and by kind. The offline checks still pass
  (`sample_trace.py --check`: PASS; the 2026-09 pair: Σ kernel Δ -10.75 + idle Δ +7.40 = -3.34
  against the window Δ -3.34 ms per step, as `receipts/verify-analyze-diff.txt`).
- Format verified on the first trace (`receipts/analysis/inspect-c16-k1.txt`): `traceEvents`,
  `ph X`, `cat kernel`, step annotations `execute_context_<reqs>(<tokens>)_generation_<reqs>
  (<tokens>)`; 205 steps, 309,621 kernels, 107 names, 12 in `other` before the rules above.

## The gate: the controls against the recorded runs

| Round | Control step ms (this boot) | Recorded 2026-11-30 | Output tok/s | Recorded | Profiled run, step ms (window) | Steps in rank 0's trace | Steady steps read (requests) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `c16-k1` | 71.12 ±14.1 % | 69.7 ±14.0 % | 544.2 | 549 | 90.5 ±8.7 % (20 s) | 205 | 165 (16) |
| `c16-k16` | 133.33 ±1.0 % | 132.7 ±0.5 % | 268.3 | 270 | 136.99 ±5.3 % (20 s) | 223 | 79 (16) |
| `c8-ctx0` | 89.15 ±0.4 % | 88.9 ±0.3 % | 208.6 | 210 | 91.32 ±7.1 % (20 s) | 281 | 142 (8) |
| `c8-ctx32K` | **205.95 ±5.5 %** | 102.4 ±1.2 % | **91.7** | 182 | 139.86 ±35.6 % (20 s) | 190 | 75 (8) |

Three controls reproduce the recorded runs within their intervals; the k1-against-k16 gap is
62.2 ms here against 63.0 recorded. The `c8-ctx32K` control does not: its restarts took
TTFT p50 1.87 s / p99 3.62 s against 0.55 / 0.95 s on 2026-11-30, so its 8 streams spent half
the window waiting for a restart (`receipts/analysis/kinds-c8-ctx32K.txt`: of the 15.8 s trace
42 % is full-8 decode, 15 % one restart step of 2.37 s, 8.6 % single-stream decode), and its
engine step rate halved while the tokens per step stayed 18.9 (the control's of 2026-11-30:
18.7). The context pair therefore answers a different question than the README's gate; what
the trace still settles is the steady decode step's own dependence on context (table 3) and
where the rest of the time goes (table 4). The profiled run of every round reads a few per cent
above its control at 16 streams (137.0 against 133.3) and the k1 round reads its drift phase
(below), not the 71 ms average.

The profiled run's trace is longer than Sonar's 20 s window (the profiler runs until the client
returns): its last steps are the run's ramp-down, which is why the steady steps are read with
`--min-requests`. The analyser's whole-trace tables are kept beside the steady ones
(`receipts/analysis/*-whole.txt`, `diff-*-whole` not used for the verdicts).

## Table 1: `c16-k1` against `c16-k16`, steady 16-stream decode steps

`analyze_trace.py --diff … --decode-only --min-requests 16` (`receipts/analysis/diff-c16-k1-vs-k16-steady16.txt`).
Owned ms per step: each instant to the running kernel that started first, so the families add
up to the busy time. A = 165 steps of `c16-k1` (84.93 ms), B = 79 steps of `c16-k16` (130.52 ms).

| Δ ms/step | k1 owned | k16 owned | Δ launches | k1 sum | k16 sum | family |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
 | **+46.407** | 54.689 | 101.096 | +0.1 | 55.362 | 101.467 | **MoE grouped GEMM** |
 | +0.129 | 4.045 | 4.174 | +0.2 | 11.462 | 11.474 | L2 prefetch |
 | +0.059 | 0.197 | 0.256 | +0.1 | 0.629 | 0.750 | MoE dispatch/combine |
 | -0.005 | 0.534 | 0.530 | +0.2 | 3.706 | 3.605 | attention |
 | -0.016 | 0.258 | 0.242 | 0.0 | 0.267 | 0.251 | drafter (dspark) |
 | -0.035 | 0.368 | 0.333 | +0.1 | 0.368 | 0.333 | speculative verification |
 | -0.041 | 12.282 | 12.241 | +2.1 | 13.698 | 13.658 | collectives |
 | -0.235 | 0.639 | 0.404 | +0.1 | 1.561 | 1.216 | MoE activation/other |
 | -0.248 | 2.921 | 2.673 | +0.3 | 9.204 | 11.153 | mhc |
 | -0.512 | 6.040 | 5.528 | +0.5 | 11.855 | 11.407 | dense GEMM |
 | | | | | | | all other 12 families: each within 0.04 (MoE routing +0.031, engram -0.008) |
| window +45.590 | 84.932 | 130.522 | +4.2 launches | | | idle -0.074 / +0.018 |

Check: Σ kernel Δ +45.50 + idle Δ +0.09 = +45.59 against the window Δ +45.59 ms per step. The
one kernel: `moe_grouped_fp8_fp4_gemm_kernel` 54.689 → 101.096 ms a step at 85.9 → 86.0 launches
a step (0.64 → 1.18 ms a launch); no other kernel moves by more than 0.35 ms
(`gemm_mxfp8_kernel` -0.35, `mhc_project_streams_kernel` -0.20). `vocabulary head`
2.685 → 2.685 at 6 launches (one target, about five drafter iterations); `oneshot_allreduce_kernel`
9.95 → 9.99 at 88 launches.

## Table 2: lockstep against drift, inside one trace of the one-prompt load

The `c16-k1` control's wide interval (±14 %) is two kinds of step: the first request of a run
is lockstep (sixteen streams on the same token of the same text; its first sub-window read 767
tok/s, 49 ms on 2026-11-30 and 776 tok/s, 45.87 ms in round 5's 10 s control), the later ones
drift apart as the streams restart at different steps (twelve to sixteen steps/s, 63-85 ms).
The 767 tok/s and 49 ms are round 1's own control on this boot
(`receipts/rounds/runs/c16-k1-control.json`, started 22:25:44 UTC: `summary.output_tps.batches[0]`
767.11, `summary.server_batches.steps_per_s[0]` 20.39, so 49 ms); the 2026-11-30 scan's `a-k1` read
758 tok/s and 47 ms in the first sub-window of its own run on that day's boot
(`experiments/2026-11-30-step-scaling/receipts/runs/a-k1.json`), so the two records quote two runs
of the same load, not one reading.
Round 1's profiled window fell wholly in the drift phase (84.9 ms a steady step), which is why
table 1's k1 side is the drift step. Round 5 (`--max-tokens 1024`, instance A, rank 0 trace
`rank0.1796079347879563395`, 709 steps) holds both: `steps_by_span.py --min-requests 16 --buckets 55,70`
(`receipts/analysis/c16-k1-lockstep-A-by-span.txt`), 685 steps of 16 requests:

| steps | own length ms | MoE grouped GEMM | collectives | dense GEMM | mhc | L2 prefetch | vocabulary head | attention | drafter + verification | launches |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 201 (< 55 ms, lockstep) | 47.3 | **18.43** | 10.92 | 6.39 | 2.41 | 3.64 | 2.64 | 1.12 | 0.50 | 1,517 |
| 188 (55-70 ms) | 63.1 | 30.99 | 12.35 | 6.81 | 3.07 | 3.99 | 2.71 | 1.19 | 0.64 | 1,516 |
| 296 (≥ 70 ms, drift) | 81.4 | **45.38** | 13.96 | 7.83 | 3.64 | 4.17 | 2.74 | 1.42 | 0.78 | 1,512 |
| Δ drift − lockstep | +34.1 | **+26.95** | +3.05 | +1.44 | +1.24 | +0.53 | +0.10 | +0.30 | +0.28 | |

`drafter + verification` is the bucket's `speculative verification` plus `drafter (dspark)`, summed in
`receipts/analysis/c16-k1-lockstep-A-by-span.json` before rounding (0.279834 + 0.224704 = 0.5045 in
the lockstep row, 0.6383 and 0.7820 in the other two, +0.2775 for the Δ row); the text receipt's
three-decimal 0.280 + 0.225 is 0.505, where the 0.51 this table once printed came from.

Σ kernel Δ +34.14 against the span Δ +34.14 ms per step. Instance B's trace (3 lockstep steps,
558 drift steps at 84.7 ms, grouped GEMM 51.0) and round 1's (149 steps at 83.1 ms, 53.1) agree
with the drift row. Against `c16-k16`'s 101.1 ms the grouped GEMM therefore reads 18 → 45-55 →
101 ms a step for identical tokens, same text at different positions, and different prompts,
with every other family inside 3 ms over the whole range (`receipts/analysis/diff-c16-k16-vs-k1lockstepA-steady16.txt`
for the extremes: window Δ +83.1, grouped GEMM Δ +82.7 ms a step).

## Table 3: `c8-ctx0` against `c8-ctx32K`, steady 8-stream decode steps

`--decode-only --min-requests 8` (`receipts/analysis/diff-c8-ctx0-vs-ctx32K-steady8.txt`).
A = 142 steps (87.90 ms), B = 75 steps (88.48 ms).

| Δ ms/step | ctx0 owned | 32K owned | Δ launches | ctx0 sum | 32K sum | family |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
 | +0.882 | 7.953 | 8.835 | -2.3 | 9.084 | 9.863 | collectives |
 | +0.387 | 5.465 | 5.852 | -5.7 | 10.093 | 10.067 | dense GEMM |
 | +0.304 | 3.816 | 4.120 | -1.9 | 9.836 | 10.115 | L2 prefetch |
 | +0.281 | 0.423 | 0.705 | -1.9 | 3.094 | 4.256 | attention |
 | +0.095 | 0.001 | 0.096 | -0.1 | 0.121 | 0.227 | indexer top-k |
 | +0.080 | 0.034 | 0.113 | 0.0 | 0.205 | 0.288 | engram |
 | +0.019 | 0.000 | 0.020 | -0.1 | 0.149 | 0.441 | indexer score |
 | -0.160 | 2.414 | 2.254 | -0.5 | 2.414 | 2.255 | vocabulary head |
 | -1.428 | 65.935 | 64.506 | -1.3 | 66.175 | 64.752 | MoE grouped GEMM |
 | | | | | | | all other 13 families: each within 0.005 |
| window +0.589 | 87.895 | 88.484 | -24.5 launches | | | idle -0.145 / -0.015 |

Check: Σ kernel Δ +0.46 + idle Δ +0.13 = +0.59 against the window Δ +0.59 ms per step.
`sparse_mla_kernel` 0.233 → 0.481 ms a step at 43 launches; `indexer_topk_segment_kernel` 0 →
0.082 at 9 launches. The decode step does not carry the recorded 13 ms: at 32K per stream the
whole attention and indexer path adds about 1.2 ms (summed) to an 88 ms step, and the
grouped GEMM reads 1.4 ms lower (the two runs' acceptance differs by 1 %: 1.51 against 1.55
tokens a draft).

## Table 4: the restart steps (mixed steps) at no context and at 32K

`step_kinds.py --streams 8` (`receipts/analysis/kinds-c8-ctx0.txt`, `kinds-c8-ctx32K.txt`): the
steps by kind, with the kernel union inside each step's span (GPU busy) and the remainder
(GPU idle, the host):

| trace | mixed steps | span each (ms) | GPU busy | GPU idle | the rest of the window |
| --- | ---: | --- | --- | --- | --- |
| `c8-ctx0` (20.3 s) | 22 | 85-118 | 2.17 s of 2.18 s | 0.02 s | 62 % full-8 decode at 88.2 ms; 26 % the run's end (1-7 streams) |
| `c8-ctx32K` (15.8 s) | 15 | 94-241, one 2,367 | 2.57 s of 4.83 s | **2.27 s** (2.21 s in the one step) | 42 % full-8 decode at 88.8 ms; 8.6 % single-stream decode; 19 % 2-7 streams (streams waiting for a restart) |

A restart's prefill of 6 new tokens over no context is a 93-114 ms step; over a 32.9K cached
document the same 6 tokens take 144-172 ms, and 64-265 new tokens 94-241 ms. One restart step
(`execute_context_2(12)_generation_6(35)`, 12 new tokens) lasted 2,367 ms with 155 ms of
kernels: the GPU waited 2.2 s on the host. The host-side cause is not in a kernel trace
(with_stack is off); candidates are the 130 KB prompt's tokenisation, the prefix-cache
lookup of 257 blocks, and the drafter's history scan over the document, none measured. The
2026-11-30 run's 13 ms is consistent with the GPU part alone (eight restarts of +50-130 ms
every 110 steps is +4-9 ms a step) plus short stalls; today's control, with TTFT p50 1.87 s,
had the stall on most restarts.

## What this does not say

- Why the grouped GEMM's time follows token diversity. The measurement is the kernel's duration
  at a fixed launch count; that it is the number of expert groups with at least one token a
  layer (the weights read per group) is the reading consistent with 18 → 45 → 101 ms, not a
  measurement of the kernel's internals.
- What the drafter's 62 ms at `c16-k16` is made of beyond this: a drafter-less profile at the
  same load would split the grouped GEMM's 101 ms into its 16-row and 96-row parts.
- Why today's restarts over a 32K cached document stalled and 2026-11-30's did not: same image,
  same arguments, same documents (`prompts_sha256` equal); the engine log shows nothing but the
  stall's effect (`Running: 7-8`, `Waiting: 0-1`, prompt throughput 60-130 tok/s in the window,
  `receipts/rounds/runs/c8-ctx32K-control.log.txt`).
- One profiled window a round (20 s, 79-165 steady steps), rank 0 only; the other ranks' traces
  are on the head (`~/traces-1201-step-attr/`, 24 files with sha256 in `receipts/copy-traces.txt`).
- The lockstep phase is read from 201 steps of one trace whose client asked for 1,024 tokens a
  request; the 256-token controls' lockstep sub-windows were not profiled.

## Window and restore

Owner's maintenance window, window B; the head's `~/spark-hold.json` written by the worker at
22:22:20Z and kept (heartbeat refreshed by every script; the window is the owner's to close).
Profile phase 22:22-23:01 UTC; the draft-depth screen that followed is
`experiments/2026-12-01-draft-depth-screen/`, which also records the restore of production at
00:11-00:17 UTC: nodes back at `dcebc4d5b` and clean, `config/cluster.json` started (rc 0, API
ready at +72.9 s), `doctor --live` `configuration OK; live cluster matches with 6 warnings`,
`/health` 200, four nodes `spark-ds41f:1129` from `config/cluster.json` with the recipe's own
two binds and no overlay, no leftover process, the hold kept with a fresh heartbeat and note.
The prepared `restore.sh` refused at its nodes-back check (a grep for eight characters of a
nine-character short SHA) after putting the nodes back, so production stayed down four minutes
longer than the scripted 20 s; the line is fixed in this commit and the screen's README has the
record.

Deviations, each with its reason:

1. The prepared `boot.sh` refused to run with production already stopped: its `case "$running"`
   tested the empty reading while its own log line printed `unknown`. The copy on the head
   (`receipts/scripts/boot.sh`, one line changed: `case "${running:-unknown}"`) was used; the
   committed script is fixed the same way in this commit. Its trace-directory listing also
   wrote under `$B/boot.rc/traces/`, a file path, and silently produced nothing (`rounds.py`
   makes the directory itself); the committed script now writes it under `$B/traces/`.
2. The four profile rounds ran from copies of the prepared scripts with their output directory
   moved from `~/rt1201` to `~/rt1201b` (`rounds.py --out`; the shell copies differ in that
   path only, `receipts/scripts/window-copies.diff`); `rounds.py` itself unmodified.
3. Two instances of the lockstep round ran at once: the first launcher (`nohup setsid bash -c
   …`) survived where `pgrep` had shown none, and a second was started from
   `chain_lockstep.sh`. Instance A (22:53:55-22:57:03Z) ran its control and profiled run
   beside instance B's control; its trace's annotations carry 16 requests in every step read
   (685 of 709), its control read 776 tok/s at 16 streams, and instance B's profiled run
   (22:58:12-23:00:30Z) ran alone after A had finished (`receipts/k1lockstep/`). The two
   profiles are consistent with each other where they overlap (drift rows 45.4 and 51.0 ms of
   grouped GEMM).
4. `analyze_trace.py` gained `--min-requests`; the verdict tables use it. The README's
   whole-trace tables are kept beside them, not used for the verdicts.
5. The `c8-ctx32K` control did not reproduce the recorded run (above).

Not done: no drafter-less profile; no `with_stack` trace of the stall; ranks 1-3 unread.

Raw outputs on the head (`~/rt1201b/`, copied here under `receipts/` except the traces):
`rounds.json`, `rc.txt`, `rounds.log`, `runs/` (every Sonar result and log), `boot.rc`,
`boot.start.log`, `k1lockstep/`, `step0/`, `renders/`, `copy-traces.txt`. The traces themselves
stay on the head at `~/traces-1201-step-attr/<node>/<round>/rank*.<id>.pt.trace.json.gz`
(copied out of the checkout's cache directory before the next boot; sha256 of each in
`receipts/copy-traces.txt`); rank 0's six, the ones read, are
`spark-eb1a/c16-k1/rank0.1796077864139492916…` (round 1), `c16-k16/rank0.1796078323073658608…`,
`c8-ctx0/rank0.1796078731467758705…`, `c8-ctx32K/rank0.1796079196756916967…`,
`c16-k1/rank0.1796079347879563395…` (lockstep A) and `c16-k1/rank0.1796079567792411540…`
(lockstep B).
