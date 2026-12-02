# Decode step against distinct prompts and context (spark-eb1a, 2026-11-30)

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commits `e0362f95e` and
> `ab25de94a`) and re-homed here unchanged except for this note. The arm it ran extends that
> fork's site arm (`experiments/2026-11-29-site-on-main/` there), which is not part of this
> repository; `spark-ds41f:1129` is the site's image of candidate-77's stack. The reading of this
> scan with the two that follow it, and the way to repeat it, is
> `experiments/2026-12-02-token-diversity-cost/README.md`.

**Question.** Does the decode step grow with the number of distinct prompts
in the batch, or with each stream's context?

**Answer.** With the number of distinct prompts, and it saturates: at 16
streams the step goes from about 70 ms when every stream writes the same text
to about 128-133 ms once 4 or more prompts are in flight, and stays there
to 256. Per-stream context adds a smaller, flat amount: at 8 streams the step
is 89 ms with no context and 101-102 ms with 32K or 131K tokens per stream,
the same at both depths.

## Setup

- Image `spark-ds41f:1129` (`sha256:e77f2d146d5c`), the dev arm
  `experiments/2026-11-29-site-on-main/tp4-switched-dev.json`
  (`VLLM_SERVER_DEV_MODE=1`, verified in the container's environment), shape
  `tp4-switched-eb1a`, one boot (API ready at +79.8 s).
- Every node's checkout was at `dcebc4d5b` and clean before each start (the
  commit production was switched from on 11-29). The local worktree is at
  `ed11efbf1`; the two differ in four documentation files only
  (`TODO.md`, `docs/current-state.md`, the 11-29 experiment README,
  `scripts/render_docs.py`). No node checkout was moved.
- Client: the pinned Sonar (`d430736`) through `sonar run --mode closed`,
  `temperature 0`, `ignore_eos`, 256 output tokens, fresh cache salt per
  request, `chat_template_kwargs {"thinking": false}`, default prompt set.
  Runs A and B: warm-up 30 s, window 180 s in 10 sub-windows. Run C: the
  release suite's `c16` step with its own arguments (warm-up 60 s, window
  300 s), run through the raw client because `bench --suite` cannot select
  one step.
- Distinct prompts: `--prompts` with a JSONL of the first k prompts of the
  default 256 (`receipts/runs/k*.jsonl`); the closed loop deals them round
  robin over the streams, so at most k distinct texts are in flight.
  Context: `--context N`, Sonar's per-stream document (Python standard
  library source, one per stream, a different seed each, primed once under
  the stream's salt before the window). Each stream has its own document;
  there is no shared fill prefix. At 131,072 the documents measured
  130,054-131,943 tokens and primed in 13.3-13.6 s each.
- Before every run each node's GPU was below 60 C. No request failed, none
  was foreign, no preemption.

## Results

Step ms is 1000 / engine steps per second over the window (the interval is
Sonar's over the 10 sub-windows). Tokens per step are output tokens.
Accepted / verified are per draft. TTFT is p50 / p99 in ms.

| Run | Streams | k | Context | Step ms | Tok/step | Tok/stream/step | Output tok/s | Per-stream tok/s | TTFT p50/p99 ms | Accepted / verified | Requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `a-k1` | 16 | 1 | 0 | 69.7 ±14.0% | 38.4 | 2.40 | 549 ±11.6% | 36.5 | 296 / 384 | 1.55 / 2.50 | 480 |
| `a-k2` | 16 | 2 | 0 | 115.0 ±1.2% | 34.4 | 2.15 | 299 ±1.2% | 19.7 | 368 / 413 | 1.36 / 2.27 | 270 |
| `a-k4` | 16 | 4 | 0 | 127.5 ±0.3% | 37.0 | 2.31 | 290 ±0.4% | 19.8 | 407 / 453 | 1.59 / 2.40 | 254 |
| `a-k8` | 16 | 8 | 0 | 130.1 ±0.3% | 36.8 | 2.30 | 283 ±0.5% | 18.9 | 406 / 461 | 1.54 / 2.32 | 243 |
| `a-k16` | 16 | 16 | 0 | 132.7 ±0.5% | 35.8 | 2.24 | 270 ±0.4% | 18.3 | 419 / 485 | 1.47 / 2.28 | 228 |
| `a-k32` | 16 | 32 | 0 | 131.8 ±1.2% | 36.3 | 2.27 | 275 ±0.8% | 18.6 | 412 / 486 | 1.53 / 2.34 | 233 |
| `a-k64` | 16 | 64 | 0 | 129.7 ±1.3% | 35.5 | 2.22 | 274 ±1.4% | 18.6 | 411 / 470 | 1.46 / 2.28 | 234 |
| `a-k256` | 16 | 256 | 0 | 128.4 ±1.8% | 35.5 | 2.22 | 276 ±0.6% | 18.7 | 408 / 466 | 1.44 / 2.25 | 236 |
| `c-c16` (release `c16` step) | 16 | 256 | 0 | 128.5 ±1.2% | 35.5 | 2.22 | 276 ±0.9% | 18.7 | 409 / 469 | 1.44 / 2.25 | 396 |
| `b-ctx0` | 8 | 8 | 0 | 88.9 ±0.3% | 18.6 | 2.33 | 210 ±0.5% | 27.8 | 286 / 331 | 1.52 / 2.44 | 175 |
| `b-ctx32768` | 8 | 8 | 32,768 | 102.4 ±1.2% | 18.7 | 2.33 | 182 ±1.4% | 25.0 | 547 / 946 | 1.51 / 2.44 | 152 |
| `b-ctx131072` | 8 | 8 | 131,072 | 100.8 ±1.5% | 18.5 | 2.32 | 184 ±2.2% | 25.2 | 451 / 735 | 1.50 / 2.39 | 153 |

- **Distinct prompts.** Of the 60 ms between one text and many, 45 ms is
  there at two prompts and all of it at four; from 4 to 256 the step is flat
  (128-133 ms, within the runs' intervals). Acceptance does not explain it:
  tokens per stream per step are 2.15-2.40 in every run.
- **Context.** With 8 streams and 8 prompts, 32K and 131K per stream add
  12-14 ms (89 to 101-102 ms) and the two depths cost the same. The prefix
  cache held the documents (hit rate 99.3% and 99.8%); TTFT p99 rose from
  0.33 s to 0.75-0.95 s, which is the question's prefill queued behind
  `--max-parallel-prefills 1`.
- **Control.** `c-c16` reads 276 tok/s and a 128.5 ms step, against the
  release's 264 tok/s and 135 ms on 11-29 (two boots): +4.4%.
- **`a-k1` is not the matrix's c16.** Its interval is wide (14%) because the
  16 streams write the same text at drifting offsets (sub-window step rates
  21.1, 16.8, then 12.3-15.7 steps/s), not in lockstep as in the matrix's
  burst (47 ms). Its first sub-window, 758 tok/s and 47 ms, is the lockstep
  part.

## What this does not say

- Why a second distinct text costs 45 ms and the 252nd nothing is not
  measured here. A per-step cost that depends on the union of what the
  batch routes to would look like this; so would other things.
- One boot, one run per point. The flat part's spread (128-133 ms) is the
  run-to-run noise to expect.
- Context was measured at 8 streams and one prompt set only, to 131K; the
  production fleet runs 100-130K per stream, so the point at 131K is the
  relevant one.

## Window and restore

Owner's maintenance window. The worker wrote `~/spark-hold.json` on the head
at 10:52:24 UTC on the coordinator's instruction, stopped production from
`config/cluster.json` (`stop rc=0`, 10:52:31 UTC), started the dev arm
(`start rc=0`, 10:54:12 UTC), ran the scan 10:55 to 12:18 UTC, stopped the
dev arm (`stop rc=0`, 12:19:05 UTC), and started production from
`config/cluster.json` (`start rc=0`, 12:20:36 UTC; API ready at +77.8 s).

- `doctor --live` against `config/cluster.json`: `configuration OK; live
  cluster matches with 6 warnings` (the site's known recommendations,
  `receipts/doctor-prod.log`).
- `/health` 200; `docker ps` on all four nodes: `spark-ds41f |
  Up About a minute | spark-ds41f:1129`; container image
  `sha256:e77f2d146d5c…`, started 12:19:25 UTC from `config/cluster.json`.
- The hold file was left in place for the owner to remove; its heartbeat
  (12:20:48 UTC) and note were updated (`receipts/spark-hold.after.json`).

One fault in the run: the first pass of the scan stopped after the eight A
runs because the runner treated the prompt set name `default` as a file
path; the fixed runner then ran C and B. Nothing was measured twice. Raw
outputs: `receipts/runs/` (result JSON, log, `rc.txt` with each run's
start, end and exit code); scripts: `receipts/scan.py`, `receipts/table.py`,
`receipts/restore.sh`. The same files stay in `~/rt1130/` on the head.
