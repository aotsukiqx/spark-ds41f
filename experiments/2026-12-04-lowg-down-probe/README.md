# The down GEMM at low G: cold, and after gate/up (2026-12-04)

Status: **run once, nothing measured.** The first window (2026-12-04) stopped at its first point:
its `bits` line flagged three pools and the script then crashed in the subtraction branch of
`derived()` (`runs/report.md`). Both were faults of the bundle's glue, repaired in the second
revision (the section "The first window's stop, read offline"). A third revision puts a
breaker on every SwiGLU-to-down edge. Every number below is arithmetic
from the source or a quotation of a record.

## Question

The routed experts' grouped GEMM (`moe_grouped_fp8_fp4_gemm`) streams every live expert's weights once a
layer. Its reviewer measured it at 91-96 % of GB10's read rate from G = 96 up, and the down GEMM at
75-163 GB/s for G = 6-36 ([the review](https://github.com/christopherowen/spark-ds41f/pull/1354#issuecomment-7408941587)).
Does the state gate/up leaves behind change the down GEMM's time? If it does not, the room is each
CTA's pipeline fill and drain (direction A); if it does, weights left in L2 pay, and a prefetch of the
live experts' down weights (direction C) is worth building.

## One variable

Nothing in the image changes. The image is production's, `spark-ds41f:1201`
(`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`), and the bundle mounts one
script over it. The arms differ only in what runs before the down GEMM. No vLLM file is patched, so
this record has no `vllm/` series and `upstreams.lock.json` is the repository's, unchanged
(`receipts/upstreams.lock.sha256`).

## Arms, points, states

- **(a)** `down` alone on cold weights: the review's quantity.
- **(b)** gate/up, the routed SwiGLU (`moe_swiglu_cast`), then the stock `down`.

Points: G in {6, 12, 24, 36, 48, 96} for 16 rows a group (lockstep's layout) and for 2 rows a group
(rows a point = G x rows a group / 6). G = 6, 12, 24 and 36 are the review's band; 48 and 96 bound the
band it did not report. Each point runs with the next window's fill **off** and **on**, and twice: two
independent `kernel-local` runs give the spread the criterion uses.

The live down set is G x 1.47 MB (an expert's FC2 bytes at TP4 rank shapes: 5120 x 576 E2M1, the scale
codes, the row bases): 8.8 MB at 6, 17.6 MB at 12, 23.5 MB at 16. The criterion is applied at
G <= 16, where it fits GB10's 24 MiB L2.

### The next window's fill

Production issues L2 prefetch windows on one side stream a layer (`vllm/models/deepseek_v4_1/l2_prefetch.py`:
WO, COMP, FFN, NEXT; 12 MB for FFN and NEXT at TP4). **On**, the bundle fills a cold 12 MB buffer by
the image's own kernel and plan table on a side stream while the chain runs. **Off**, nothing is
filled. Every chain ends with a plain read of that buffer: near the cold read's time means the
window's lines did not survive the chain.

Which of production's windows overlaps the routed chain, and for how long, is not established here:
the bundle forces the overlap, so "on" is the worst case, not production's schedule.

## Gaps

- **Arm (c) is not in this bundle** (ruling of 2026-12-04: a prefetch arm only if it can be built from
  the image's kernels and mechanisms and confirmed without a GPU; it could not be confirmed). The
  reply's (c) is a prefetch of the live experts' down slabs issued in gate/up's epilogue: a kernel
  change, which cannot enter a production window unverified. What a later (c) needs:
  1. the gate/up GEMM's CTAs, each holding one (expert, N-block) tile, issue `cp.async.bulk.prefetch.L2`
     (or TMA prefetch tiles) for their expert's rows of the down GEMM's `tiles` and `tails` in the
     layout `MoeExpertsV41Plan.prepare_weights` makes (an expert's tiles are consecutive rows of the
     first dimension: `e * n_blocks * k_full` up), with an evict policy that keeps them until `down`
     reads them while the GEMM's own weights stay `evict_first`;
  2. a budget rule: the live set `G x 1.47 MB` against the L2, so nothing is issued where it cannot
     fit (G > 16), and a share of the L2 left to the window in flight;
  3. the stock kernels' outputs bit-equal to today's (the prefetch is a cache hint, so they must be);
  4. then this bundle's (a), (b) and a (c) arm on the same points, with the fill on and off.
  A host-built stand-in exists (the image's plan table pointed at the pool's down weights, filled on
  the side stream when gate/up starts: Python only). It was drafted and run under the mock below, and
  then taken out of the bundle: it fills from one paced thread rather than from the GEMM's CTAs,
  adds a wait the epilogue variant would not have, and cannot know the live experts on the device.
  It measures an upper bound of nothing the reply described.
- **No DRAM read counter** in the image (the reply's "where the image has a counter for it"): the GB/s
  are bytes over time.
- **No overlap schedule**: which production window, if any, is filling while gate/up and down run.

## How to run

On the head of spark-eb1a (`spark-eb1a`), from the relayed checkout, with the serving container stopped
(`kernel-local` refuses beside it and takes `/tmp/spark-lab-gpu.lock`). The whole window, with the
hold, the stop, the relay, the restore and the rollback, is [window-brief.md](window-brief.md).

```sh
# the command, without running it (prints the docker run; rc 0)
python3 scripts/lab.py kernel-local experiments/2026-12-04-lowg-down-probe/bundles/lowg-down --dry-run
# the probe, twice; each run its own process and output directory, outside the checkout
python3 scripts/lab.py kernel-local experiments/2026-12-04-lowg-down-probe/bundles/lowg-down --out ~/rt1204/run1
python3 scripts/lab.py kernel-local experiments/2026-12-04-lowg-down-probe/bundles/lowg-down --out ~/rt1204/run2
# the criterion over the two runs
python3 experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/judge.py ~/rt1204/run1/output.txt ~/rt1204/run2/output.txt
```

Shorter, by the brief's pre-authorized deviation: add to `candidate.json`'s `argv`
`"--groups", "6,12,24,36"` (the 16-row band first) or `"--series", "16"`.

Results land in the `--out` directory: `output.txt` (one JSON line a record: `setup`, `bits` a point,
`point` a point, `done`) and `verdict.json` (`node`, `image` id, `exit`, `seconds`, `inputs_sha256`).
Expected: 12 `point` lines, every `bits` line `"differs_at": []`, the last line
{"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}`, every `bits` line's
`max_abs_diff` 0.0 throughout, rc 0. The first run compiles the TileLang kernels into
`~/.cache/spark-lab/compile`; the second is warm (the first window compiled them in about ten
seconds). Each point is four graphs a state by events, five by subtraction, 24 calls each, seven
replays. The `setup` line's `timing` says which: `events`, or `replay` with the probe's error as
`timing_reason`.

Exit status: 0 complete; 1 a down output differs between the arms (stop the window); 3 the image's L2
prefetch kernel did not compile in the lab container, so (a) and (b) were measured with the fill off
only (restore and report; the criterion still reads on the off state).

## How to read

A `point` line holds, for each state, each graph's replay time a launch (`replay_us`) and the spans
timed by events recorded inside the graph (median and minimum of seven replays), and `derived`:

| key | meaning |
| --- | --- |
| `down_a_us`, `down_b_us` | the down GEMM's time a launch in (a) and (b) |
| `down_a_gbs`, `down_b_gbs` | G x FC2 bytes over that time |
| `gu_b_us` | gate/up with the SwiGLU in (b) |
| `read_cold_us`, `read_cold_gbs` | the closing read of the 12 MB stand-in with the fill off: this node's plain read today |
| `read_b_us` | the same read after (b)'s chain with the fill on: near `read_cold` means the window's lines were evicted |

`timing` in the `setup` line is `events` or `replay`, decided by one probe: whether an event
records inside a captured graph (`replay` carries the error as `timing_reason`). By events,
`method` is `events`. By subtraction, `method` is `subtraction` and each reading is the
difference of two graphs' replay times: A less R is (a)'s down, B less B0 (b)'s, B0 less R
gate/up with the SwiGLU, B less B1 the read after (b) (`B1`, (b)'s chain without the closing
read, is captured by subtraction only), and R is the breaker and the cold read (the breaker
cancels in every difference but that one). Both timings give the same keys.

Three limits of the readings:

- The event between the SwiGLU and `down` makes their programmatic (PDL) edge a full dependency, so
  each arm's `down` pays its launch in the open. Both arms pay it alike, so they compare; the absolute
  `down_*_us` are not production's exposed time.
- In (a) the down GEMM follows another down GEMM; in (b) it follows the SwiGLU. A difference beyond
  the spread is theirs together: the L2's state, and whatever else a preceding kernel leaves.
- A breaker stands on every SwiGLU-to-down edge: one small torch kernel without the programmatic
  launch attribute, reading the first bytes of the SwiGLU's output into a scratch word. It turns
  the programmatic edge into a full dependency, so (b)'s down no longer reads as its exposed time
  behind the SwiGLU's epilogue, the confound of the second revision. Both arms carry it (A and R
  before the down) and it cancels in every difference but the cold read, which holds one breaker
  launch a call. Whether it cuts the overlap is a window's reading: `down_b_us` against the same
  point without it, recorded with no threshold. A difference under the noise still comes out
  negative (its GB/s is then absurd).
  The window takes that reading as a control round ([window-brief.md](window-brief.md), 4.6): the
  second revision's bundle (`cae77d473`, no breaker), taken from the commit and run once beside this
  one, at G = 6 and G = 36 with 16 rows. This bundle's `down_b_us` less the control's is the overlap
  the breaker cuts; and if (b) without the breaker is also clearly faster than (a), the overlap
  contributes little to (b)'s gain over (a).

## Criterion

`judge.py` applies it to two runs. The **spread** of a reading is the larger of its two runs'
difference and 2 % of its mean (`FLOOR`): two runs cannot call a smaller difference real. A difference
within the spread is `=`; beyond it, clearly faster or slower. All at G <= 16, both series, each state
of the fill on its own (eight comparisons at most):

- `(b) = (a)` in every comparison: the L2's state does not change `down`'s time; the room is the
  pipeline's fill and drain. **Direction A takes it, and (c) is not set up.**
- `(b)` clearly faster than `(a)` in at least half the comparisons: weights left in L2 pay.
  **(c)'s prefetch is worth building.**
- Anything between is `mixed`: read the table.

G = 24, 36, 48 and 96 are printed and not judged: the down set is 1.4 to 8 times the L2 there. Each
row also says whether `(b)` reads under 85 % of the cold read's rate (the review's regime).

## Quality and safety gates

- **Bits.** Before any timing, every pool's down output is compared with the stock chain's, down
  alone and with the fill in flight. The gate is the routes' rows (`order >= 0`), compared as
  16-bit patterns; a difference ends the window (exit 1). The kernels store no other row and the
  layout is sized for the worst case, so the rest of `y` is memory no kernel wrote: a difference
  there is reported (`non_route_differs_at`) and not gated. The `bits` line carries, per call and
  chain, the largest absolute difference over the routes' rows (0.0 when equal) and, on a
  difference, its first differing element.
- **The window.** One node, the head. Production is stopped and restored by the brief; the rollback
  is `site/on-main` at `dcebc4d5b` with `spark-ds41f:1129`. No request goes to production.
- **Not a risk item:** cooling. The firmware is responsible for it; there is no temperature gate,
  wait or abort anywhere in this record, and `kernel-local` cools nothing.

## What was checked here, without a GPU

[receipts/](receipts/):

- `kernel-local-dry-run.txt`: `scripts/lab.py kernel-local <bundle> --dry-run` prints the `docker run`
  against `spark-ds41f:1201` with `VLLM_L2_PREFETCH_GRID=2` and `VLLM_L2_PREFETCH_KERNELS=tilelang`, rc 0
  (offline: the bundle names its `source_root`, so no docker is asked).
- `py_compile.txt`: both scripts, rc 0.
- `doctor-offline.txt`: `bin/spark --cluster-config experiments/2026-12-04-lowg-down-probe/tp4-switched.json
  doctor`, `configuration OK with 8 warnings`, rc 0, with the site's git-ignored `config/site.json`
  and `config/nodes-switched.local.json` copied in (the warnings are the site's known drift from the
  qualified profile, production's own).
- `mock/`: `run.sh` runs the bundle's `main` end to end on this Mac, twice with events and twice
  without (`LOWG_MOCK_EVENTS=off`: an event raises `AcceleratorError` inside a captured graph, as
  the first window's stack did): real torch tensors on CPU, fake graphs, events and streams, a
  fake plan and kernels that store the routes' rows of the used tiles only, a layout sized like
  the deployed one, the workspace holding random bytes, and the real plan-table code
  reconstructed from the production patch chain (`glm5next/nvidia/l2_prefetch.py`). Four points,
  both states: exit 0, every `max_abs_diff` 0.0, the same nine `derived` keys in both timings,
  the breaker a graph node like the kernels and every captured graph's kernel order checked (one
  breaker on each SwiGLU-to-down edge, in (a)'s graphs too), and the judge over each pair and
  over one run of each (`run.txt`). The same mock over the first
  revision's bundle flags the pools and, without events, crashes with `KeyError: 'read_us'`: the
  first window, both of them. It proves nothing about CUDA or the real kernels.

## The first window's stop, read offline

`runs/run1/output.txt` (the head, 28 s): the probe found that an event does not record inside a
captured graph (`AcceleratorError`, line 64), so the timing was by subtraction; the first point's
`bits` line was `"differs_at": [0, 1, 2]` (line 71); `derived()` then read `read_us`, which the
subtraction branch does not produce (`KeyError`, line 82). Read from the deployed source
(`tilelang/moe.py` of the production patch chain):

1. `[0, 1, 2]` are the first three pools, not three chains: a call is listed once, at its first
   differing chain, and there are two chains a call (`down` alone, then the chain with the fill
   in flight). Which chain differed, and by how much, was not recorded.
2. The gate compared the whole of `y`, 1,536 rows at this point, of which the kernels write 96.
   `workspace_specs` sizes the layout by `layout_tiles` = `min(routes, cdiv(routes, 16) + 384)`:
   96 tiles for 96 routes, 6 of them used. An unused tile's CTAs return at `expert < 0`, and
   "only real rows are stored; padding rows of the layout stay untouched". The other 1,440 rows
   are what `torch.empty` handed out.
3. `torch.equal` on floats is not a comparison of bits: a NaN pattern is unequal to itself. A NaN
   pattern among the unwritten rows flags the call although every row a kernel wrote is equal.
4. The reference chain is the stock path, call for call (`MoeExpertsV41Plan.run_routed`: the
   kernels of the call's tile height, the same workspace, the same argument order); the shapes,
   the transpose and the scale words are the stock ones. No fault of the reference was found.

Under the mock, with the workspace holding random bytes and the kernels writing the routes' rows
only, the first revision's bundle flags pools (`receipts/mock/run.txt`); the second revision's
gate, the routes' rows compared as 16-bit patterns, passes. The likeliest reading of the window is
a false alarm of the gate on memory no kernel wrote. Not established offline: why three pools and
not twenty-four (the garbage of three allocations), and whether a route row differed at all. If
one did, the kernel's output depends on its launch context (the programmatic edge), a finding of
its own. The `bits` line now says which: the first differing element's row, route and patterns.

## Only a window can verify

1. Verified by the first window: the image's L2 prefetch kernel compiles and launches in the lab
   container, and the declared-call path (`prepare.declare`) works there.
2. Answered no by the first window: an event does not record inside a captured graph on torch
   `2.13.0+cu130`, so the readings come by subtraction.
3. Partly: four graphs capture and replay with the fill off. Open: the same with the fill on, and
   `B1` (subtraction only), which the first window never reached.
4. **The first line to read in the second window: the `bits` line of the first point.**
   `differs_at: []` with every `max_abs_diff` 0.0 settles the stock kernels' down output. A
   `differs` entry on a route row is a finding about the kernel, not the plumbing; one with
   `outside_routes` only is a stray write.
5. That the subtraction's readings are usable: `down_b_us` positive and of `down_a_us`'s size,
   `read_b_us` positive and of the cold read's size. A negative or absurd value means the
   difference is under the graph time's noise.
   And whether the breaker cut the overlap: `down_b_us` against the same point without it,
   recorded with no threshold. The first window left no point reading (it stopped at its first
   point), so the number without the breaker does not exist yet: comparing needs a run of the
   second revision's bundle (`cae77d473`) beside it.
6. The control round: the second revision's bundle without the breaker (`cae77d473`), unedited and
   outside the checkout, run once (the brief's 4.6). Its `down_b_us` at G = 6 and G = 36, 16 rows,
   beside this bundle's is how much overlap the breaker cuts. A control only: its failure, any of
   them, stops nothing.
7. Every number: down's time in the two arms in both states, the cost of the fill to the chain,
   the two repeats' spread.
8. Production's own overlap: which window, if any, fills while gate/up and down run (a profiled
   boot).

## Source this was read from

The deployed files, reconstructed from the production patch chain (`upstreams.lock.json` at
`3b6d47277`: local-inference-lab/vllm `19f2c20e` with `experiments/2026-11-30-sched-yield/vllm/series`,
746 patches), on the base of the kernel-lab bundle of `experiments/2026-11-17-c1-floor-now`:

- `vllm/models/deepseek_v4_1/tilelang/moe.py`: `MoeExpertsV41Plan` (`tile_height`, `_kernels_for`,
  `workspace_specs`, `prepare_weights`, `run_routed` and its three kernel calls), `grouped_fp8_fp4_gemm`
  (TMA weight tiles under the `evict_first` policy by default). Production at TP4 builds the plan
  without expert slots (`VLLM_DS41_EXPERT_SLOTS` is set for `tp2-direct` and `tp1` only).
- `vllm/models/deepseek_v4_1/l2_prefetch.py` and `vllm/models/glm5next/nvidia/l2_prefetch.py`: the
  windows, `VLLM_L2_PREFETCH_GRID` (read at import), `make_plan`, `L2Prefetcher.issue`.
- `vllm/models/glm5next/nvidia/tilelang/l2_prefetch.py`: the kernel and `compile_launcher`.
- `vllm/models/deepseek_v4_1/tilelang/prepare.py`: `declare`.
