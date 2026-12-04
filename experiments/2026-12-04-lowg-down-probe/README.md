# The down GEMM at low G: cold, and after gate/up (2026-12-04)

Status: **measured in two windows on 2026-12-04; `judge.py` says `mixed`, and read from the whole
table direction C is closed and direction A is not set up** (the section "Results"). The first
window stopped at its first point and left no reading: its `bits` line flagged three pools and the
script then crashed in the subtraction branch of `derived()`, faults of the bundle's glue
([runs/report.md](runs/report.md); the section "The first window's stop, read offline"). The second
window measured two runs of the third revision's bundle, which puts a breaker on every
SwiGLU-to-down edge, and the control round ([runs/window2/report.md](runs/window2/report.md)).
Nothing in the image changes. Every number below is arithmetic from the source or a quotation of a
record; under "Results" each is a window's reading, with the file it is in.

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

The live down set is G x 1.53 MB: 1,525,760 bytes an expert, its FC2 bytes at TP4 rank shapes, 5120 x
576 E2M1 with the scale codes and the row bases (`FC2_BYTES` in `lowg_down.py`; the `fc2_mb` of every
receipt), so 9.15 MB at 6, 18.31 MB at 12, 24.41 MB at 16. The criterion is applied at G <= 16,
where it fits GB10's 24 MiB L2 (25,165,824 bytes): 753,664 bytes (0.75 MB) are left at 16. As first
written the set was G x 1.47 MB, the E2M1 payload without the scale codes and the row bases.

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
  2. a budget rule: the live set `G x 1.53 MB` against the L2, so nothing is issued where it cannot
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

G = 24, 36, 48 and 96 are printed and not judged: the down set is 1.5 to 5.8 times the L2 there (36.62
MB at 24, 146.47 MB at 96). Each row also says whether `(b)` reads under 85 % of the cold read's rate
(the review's regime).

## Quality and safety gates

- **Bits.** Before any timing, every pool's down output is compared with the stock chain's, down
  alone and with the fill in flight. The gate is the routes' rows (`order >= 0`), compared as
  16-bit patterns; a difference ends the window (exit 1). The kernels store no other row and the
  layout is sized for the worst case, so the rest of `y` is memory no kernel wrote: a difference
  there is reported (`non_route_differs_at`) and not gated. The `bits` line carries, per call and
  chain, the largest absolute difference over the routes' rows (0.0 when equal) and, on a
  difference, its first differing element.
- **The window.** One node, the head. Production is stopped and restored by the brief: both windows
  restored `site/on-main` at `3b6d47277` with `spark-ds41f:1201` (`runs/report.md` and
  `runs/window2/report.md`, "Restore evidence"). `site/on-main` at `dcebc4d5b` with `spark-ds41f:1129`
  is the rollback for a failed start of 1201 (`window-brief.md`, 6.3); neither window took it. No
  request goes to production.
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

## Results (two windows, 2026-12-04)

`judge.py` says **`mixed`**: (b) differs from (a) beyond the spread in some points only
(`runs/window2/5-judge.txt`, line 84). Read from the whole table, on this site: **direction C is
closed, and direction A is not set up** (below). The receipts of both windows are under `runs/`;
the two reports say "not committed" because they were written before this commit.

- **The first window** (the first revision's bundle, `89b8473f4`) left no reading: run 1 exited 1
  after 28.3 s, at its first point's `bits` line, and production was down 4 min 44 s
  (`runs/report.md`: "Outcome", "Timeline" and "What run 1 said").
- **The second window** (this bundle at `90771bb02`) measured run 1 (41.6 s), run 2 (39.5 s) and
  the control round (39.1 s), each `exit` 0 with 12 points; production was down 8 min 54 s and is
  back on `spark-ds41f:1201`, four nodes at `3b6d47277` (`runs/window2/report.md`: "Outcome" and
  "Timeline"; `runs/window2/run1/verdict.json`, `run2/verdict.json`, `ctl1/verdict.json`). In all
  three runs every `bits` line is `"differs_at": []` and every `done` line
  `{"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}` (`runs/window2/report.md`,
  "What the runs said", items 2 and 4).

The eight comparisons the criterion judges, at G <= 16 (`runs/window2/5-judge.txt`, lines 4-7 and
16-19; the whole table of 24 is there and in `runs/window2/report.md`, "`judge.py` over run 1 and
run 2"). Microseconds a launch are the mean of run 1 and run 2; the GB/s are run 1's. `faster` and
`slow` are beyond the two runs' spread, `=` within it.

| series | G | rows | state | `down_a_us` | `down_b_us` | (b) against (a) | difference | `down_a_gbs` | `down_b_gbs` | line |
| --- | --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- |
| 2 | 6 | 2 | off | 40.13 | 39.80 | `=` | +0.8 % | 227.0 | 230.5 | 4 |
| 2 | 6 | 2 | on | 37.76 | 40.20 | `=` | -6.5 % | 234.3 | 227.8 | 5 |
| 2 | 12 | 4 | off | 76.95 | 78.74 | `slow` | -2.3 % | 239.1 | 230.8 | 6 |
| 2 | 12 | 4 | on | 84.49 | 96.61 | `=` | -14.3 % | 236.4 | 235.4 | 7 |
| 16 | 6 | 16 | off | 55.10 | 57.41 | `slow` | -4.2 % | 166.7 | 158.2 | 16 |
| 16 | 6 | 16 | on | 43.92 | 49.32 | `slow` | -12.3 % | 209.3 | 186.1 | 17 |
| 16 | 12 | 32 | off | 110.57 | 106.76 | `faster` | +3.4 % | 165.8 | 173.1 | 18 |
| 16 | 12 | 32 | on | 106.61 | 102.07 | `faster` | +4.3 % | 172.4 | 179.9 | 19 |

### Direction C is closed

**1. (a) against (b) has no consistent direction where the criterion judges.** Of the eight
comparisons at G <= 16, (b) is clearly faster in 2, clearly slower in 3 and `=` in 3
(`runs/window2/5-judge.txt`, lines 31-33: `"comparisons": 8`, `"clearly_faster": 2`,
`"clearly_slower": 3`). The sign turns with the point: slower at G 6 with 16 rows in both states
(-4.2 % and -12.3 %, lines 16-17) and at G 12 with 2 rows and the fill off (-2.3 %, line 6);
faster at G 12 with 16 rows in both states (+3.4 % and +4.3 %, lines 18-19); `=` in the other
three (lines 4, 5 and 7). The largest difference beyond the spread is 5.40 µs (`down_b_us` less
`down_a_us` at 16 rows, G 6, fill on: 49.32 against 43.92, line 17), and at three points of the
same two runs the runs differ from each other by more: `down_b_us` ±18.83 µs on 96.61 µs and
`down_a_us` ±7.05 µs on 84.49 µs at 2 rows, G 12, fill on, and `down_a_us` ±20.63 µs on 646.41 µs
at 2 rows, G 96, fill on (`runs/window2/report.md`, "Readings", the rows `2 | 12 | 4 | on` and
`2 | 96 | 32 | on`). The control round adds one movement that is not the arm's: (a) at 16 rows,
G 6, fill on reads 43.92 ±0.18 µs here and 57.14 µs in the control, 13.22 µs (23.1 %), while (b)
reads 49.32 and 49.33 µs (`runs/window2/report.md`, "The control round (4.6)", the rows
`G 6 | on`). So the L2's state that gate/up leaves behind does not move `down`'s time in one
direction.

**2. The room C needs is not there in the shape the review describes.** The review reads `down` at
75-163 GB/s for G = 6-36 ("Question"). Here, in the `a GB/s` and `b GB/s` columns of
`runs/window2/5-judge.txt`:

- with 2 rows a group, `down` reads 227.0-241.3 GB/s at every point from G 6 to G 96 (lines 4-15):
  94-100 % of the review's ceiling of 240.6 GB/s, with no prefetch;
- with 16 rows a group, 158.2-209.3 GB/s over G = 6-36 (lines 16-23): 66-87 % of the ceiling, its
  lowest reading 158.2 GB/s being (b) at G 6 with the fill off (line 16).

Nothing here reads under 158 GB/s. With 16 rows a group `down` is 13-34 % under the ceiling at
every G (196.7-204.2 GB/s at G 96, lines 26-27), and reading 1 says the L2's state does not move
its time in one direction. **C is closed on this site.** It closes on (a) against (b) and on these
rates; arm (c), the prefetch itself, was never built ("Gaps").

### Direction A: not set up, closed within a bound

Direction A pays a down CTA's pipeline fill and drain once over several column blocks, so what it
can recover is part of the time a launch spends over the weight floor (the plan this probe serves,
`christopherowen/spark-ds41f` #1354, "Direction A"). The table bounds that time:

- with 2 rows a group, close to none at any G: 94-100 % of the ceiling (direction C, reading 2);
- with 16 rows a group, tens of microseconds a launch. At G 6 with the fill off `down` reads
  55.10 µs in (a) and 57.41 µs in (b), against 38.0 µs for 9.15 MB at 240.6 GB/s: 17.1 and 19.4 µs
  over (`runs/window2/5-judge.txt`, line 16; `fc2_mb` 9.15 in `runs/window2/run1/output.txt`,
  line 11). At G 24 with the fill off, 216.44 and 206.47 µs against 152.2 µs for 36.62 MB: 64.2
  and 54.3 µs over (line 20; `fc2_mb` 36.62, line 15 of the same `output.txt`).

That is lockstep's shape, 16 rows a group. Production does not run it, as far as the archived
records say: its step read 102-135 ms at 6-9 streams (`TODO.md`, the site backlog: 851 requests of
2026-11-30), where the one-prompt load at 16 streams reads 70 ms over a window and 47 ms in
lockstep (the same section). So production's 36-54 rows are different tokens and its `G` is not
held under 36. [INFERENCE: from step lengths; no counter has read a production step's `G` or its
rows a group, and the archive bounds that `G` from above only (the plan, #1354, "Where this site's
production falls").] The nearer shape is the series with few rows a group, and there `down` is
within 6 % of the ceiling at every G. **A is not set up:** on the production path this record
leaves it nothing it can point to, and in the shape where it has room the room is tens of
microseconds a launch. It reopens on a reading that finds a production step in the 16-row shape
below the ceiling, or on a lockstep load worth a window of its own.

### The control round: the breaker isolates (b)'s `down`, and grounds nothing

The second revision's bundle (`cae77d473`, no breaker) ran once beside this one, at G 6 and G 36
with 16 rows (`runs/window2/4-ctl.txt`, lines 37-38). This bundle's `down_b_us` less the control's
is **+8.43 µs (+17.2 %) at G 6 with the fill off**, and about nothing at the other three readings:
-0.01 µs at G 6 with the fill on, +0.05 and +2.06 µs at G 36 with the fill off and on
(`runs/window2/report.md`, "The control round (4.6)", its table). Without the breaker (b) reads
faster than (a) at G 6 in both states (+8.4 % off, +13.7 % on); with it, slower in both (-4.2 %,
-12.3 %). At G 36 the two bundles agree. The sign flip at G 6 with the fill on is (a)'s doing,
not (b)'s: 43.92 µs here against the control's 57.14 µs, while (b) reads 49.32 and 49.33 µs; one
control run cannot say whether that is the `on` state's run-to-run variation or the breaker's
(the same section, "Read with care").

So the breaker does at one of the four readings what it was put in for: it cuts the overlap behind
the SwiGLU's epilogue, and the (a)-against-(b) table above is of an isolated `down`. It is a
control: it is in no verdict, and it is a ground for neither direction.

### What the results do not say

- **Nothing against the review's numbers.** Its stack is `spark-ds41f:1126`, its A/B live on
  `tp4-ring` and its sweep offline on one GB10 node; this record is `spark-ds41f:1201` on the head
  of `tp4-switched-eb1a`, in a lab container with serving stopped, timed by the subtraction of
  captured graphs' replay times, with a breaker that makes each arm's `down` pay its launch in the
  open. The limits under "How to read" stand: the arms compare with each other, and the absolute
  times are not production's. Every comparison here is inside one session, (a) against (b), two
  runs of one bundle on one node. The review's 240.6 GB/s is quoted as the reference rate and was
  not measured here; the judge's "ceiling" label compares (b) with 85 % of this node's plain read
  of a 12 MB stand-in, 185.7-201.5 GB/s (`bundles/lowg-down/judge.py`, `UNDER_CEILING`; the
  `read GB/s` column). That 75-163 GB/s did not recur under these conditions does not make it
  wrong under theirs.
- **`G` is aligned at the kernel level only**, the live expert groups a GEMM serves. The review
  ties its bands to concurrency; that pairing is not applied here (the plan, #1354, "`G` here and
  `G` in the comment").
- **(c) was never run**, so C's closure is by (a) against (b) and the rates, not by a prefetch that
  lost.
- **Outside the judged band the table has a pattern this record does not explain:** with 16 rows,
  (b) reads 2.0-4.6 % faster than (a) at G 24 in both states, at G 36 with the fill off and at G 48
  with the fill off (`runs/window2/5-judge.txt`, lines 20, 21, 22 and 24). In (a) `down` follows
  another down GEMM and in (b) the SwiGLU, so a difference there is the L2's state and whatever
  else the preceding kernel leaves ("How to read"); separating them would be another bundle's
  reading.
- **Production's regime is an inference** from step lengths, as marked under direction A.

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

Items 3 to 7 are answered by the second window, each reading under "Results"
(`runs/window2/report.md`); item 8 is open.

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
