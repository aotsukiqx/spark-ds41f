# The down GEMM at low G: cold, and after gate/up (2026-12-04)

Status: **prepared, not run.** A kernel-lab bundle and a window brief for a probe proposed in the
review thread of spark-ds41f#1354 (the reply of 2026-12-04). Nothing here is measured; every number
below is arithmetic from the source or a quotation of a record.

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
`{"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}`, rc 0. The first run compiles the
TileLang kernels into `~/.cache/spark-lab/compile`; the second is warm. Each point is four graphs a
state, 24 calls each, seven replays.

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

`method` is `events` when the event spans exist. Without them (`events: false` in the `setup` line)
the readings are differences of two graphs that differ in one kernel, and `read_b_us` is absent.

Two limits of the readings:

- The event between the SwiGLU and `down` makes their programmatic (PDL) edge a full dependency, so
  each arm's `down` pays its launch in the open. Both arms pay it alike, so they compare; the absolute
  `down_*_us` are not production's exposed time.
- In (a) the down GEMM follows another down GEMM; in (b) it follows the SwiGLU. A difference beyond
  the spread is theirs together: the L2's state, and whatever else a preceding kernel leaves.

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

- **Bits.** Before any timing, every pool's `down` output is compared with the stock chain's, down
  alone and with the fill in flight, `torch.equal` a call; a difference ends the window (exit 1). The
  stock kernels on the same inputs are expected to agree; the check guards the plumbing.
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
- `mock/`: `run_mock.py` runs the bundle's `main` end to end on this Mac with real torch tensors on
  CPU, fake graphs, events and streams, a fake plan and kernels, and the real plan-table code
  reconstructed from the production patch chain (`glm5next/nvidia/l2_prefetch.py`). Four points, both
  states, the four graphs a state: exit 0, every bits check equal, 408 prefetch launches, each a valid
  `[ptr, bytes]` table. It found and fixed two faults in the bundle's glue (an event mark before the
  timer was armed; a zero reading). `judge.txt` is the judge over two mock runs. It proves nothing
  about CUDA or the real kernels.

## Only a window can verify

1. That the image's L2 prefetch kernel compiles and launches in the lab container, and that the
   declared-call path (`prepare.declare`) works there (else exit 3: the fill off only).
2. That an event records inside a captured graph on this torch, so the spans exist (else subtraction).
3. That the fork of a side stream inside `torch.cuda.graph` captures beside the MoE kernels' PDL
   edges, and that the graphs replay.
4. That the stock kernels' down output is bit-equal down alone and in the chain, on the GPU.
5. Every number: down's time in the two arms in both states, the cost of the fill to the chain, the
   eviction reading, the two repeats' spread, and the first run's compile time.
6. Production's own overlap: which window, if any, fills while gate/up and down run (a profiled boot).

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
