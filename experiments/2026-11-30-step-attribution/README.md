# Step attribution by launch parameter (spark-eb1a, 2026-11-30)

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commits `27e6bf5c7` and
> `797debed0`) and re-homed here unchanged except for this note. The three arms extend that
> fork's site arm (`experiments/2026-11-29-site-on-main/` there), which is not part of this
> repository; `spark-ds41f:1129` is the site's image of candidate-77's stack. The reading of this
> scan with the two beside it, and the way to repeat it, is
> `experiments/2026-12-02-token-diversity-cost/README.md`.

**Question.** The step-scaling scan (`experiments/2026-11-30-step-scaling`)
left two amounts unattributed: at 16 streams the decode step grows by 63 ms
from one distinct prompt (69.7 ms) to 16 (132.7 ms), and at 8 streams a
per-stream context of 131K adds 13 ms (88.9 to 100.8 ms). Is each in the
target model's path or in the draft (speculative) path?

**Answer.** Most of the first is in the target model: with speculative
decoding removed the step is 29.2 ms at one prompt and 70.5 ms at 16, so 41
ms of the 63 remain without a drafter, and the speculative path adds 22 ms
more of prompt sensitivity on top of its own cost (40 ms per step at one
prompt, 62 ms at 16). The draft-depth arm did not boot (the engine's frozen
TileLang kernel registry has no depth-1 confidence kernel), so the
speculative part is not split further. With latent sparse attention on
(`VLLM_DS41_LSA=1`, its first boot since 1120) nothing measurable changed at
131K: the 8-stream step is 88.5 ms with no context and 101.0 ms at 131K per
stream (controls 88.9 and 100.8), and a solo 131K prefill reads 9,981 tok/s
(10,048 on 11-29). That 13 ms is not removed by it.

## Setup

- Image `spark-ds41f:1129` (`sha256:e77f2d146d5c`, tagged
  `spark-ds41f:onmain-c77-1` on the nodes), the dev arm
  `experiments/2026-11-29-site-on-main/tp4-switched-dev.json`
  (`VLLM_SERVER_DEV_MODE=1`), shape `tp4-switched`, one boot per variant.
- Three arms in this directory, each extending the dev arm with one variable
  (`receipts/render-check.txt`): `v1-nospec.json` removes
  `--speculative-config`; `v2-draft1.json` sets `num_speculative_tokens` to
  1; `v3-lsa.json` adds `VLLM_DS41_LSA=1` to the environment. The graph ladder
  (rows to 96) is the dev arm's in all three, so V1 captures graphs the
  engine fills to 16 rows. Each arm was rendered for the head and compared
  token by token with the dev arm's render: the docker prefix and the serve
  arguments differ in that one entry only, and the head node renders the
  same bytes (`receipts/renders/`).
- Node checkouts at `27e6bf5c73` (the arms' commit on `site/on-main`, on
  `dcebc4d5b`) and clean on all four nodes before every start.
- Client and prompts as in the scan: the pinned Sonar (`d430736`),
  `sonar run --mode closed`, temperature 0, 256 output tokens, fresh salt per
  request, the scan's own prompt files (`~/rt1130/runs/k1.jsonl`,
  `k16.jsonl`, `k8.jsonl`; the result records carry the same
  `prompts_sha256` as the controls), warm-up 30 s and a 180 s window. The
  scan's runs on the dev arm are the controls; nothing was re-run on it.
- Each node's GPU was below 60 C before every run. No request failed, none
  was foreign, no preemption.

## Results

Step ms is 1000 / engine steps per second over the window (interval over the
10 sub-windows). Tokens per step are output tokens. TTFT is p50 / p99 in ms.

| Variant (one boot each) | Run | Streams | k | Context | Step ms | Tok/step | Tok/stream/step | Output tok/s | TTFT p50/p99 ms | Control step ms | Control tok/s | Step against control | Tok/s against control |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V1 no speculation | `v1-k1` | 16 | 1 | 0 | 29.2 ±4.8% | 15.6 | 0.98 | 534 ±5.7% | 274 / 3,091 | 69.7 | 549 | −40.5 ms | −2.8% |
| V1 no speculation | `v1-k16` | 16 | 16 | 0 | 70.5 ±0.1% | 15.9 | 0.99 | 226 ±0.2% | 352 / 459 | 132.7 | 270 | −62.2 ms | −16.3% |
| V2 draft depth 1 | (no run; the boot failed) | | | | | | | | | | | | |
| V3 LSA on | `v3-ctx0` | 8 | 8 | 0 | 88.5 ±0.6% | 18.6 | 2.32 | 210 ±0.5% | 285 / 325 | 88.9 | 210 | −0.4 ms | +0.0% |
| V3 LSA on | `v3-ctx131072` | 8 | 8 | 131,072 | 101.0 ±1.8% | 18.6 | 2.33 | 184 ±1.9% | 467 / 727 | 100.8 | 184 | +0.2 ms | +0.2% |

- **V1, no speculation** (`v1-nospec.json`; API ready at +92.7 s; the
  container's command verified as the dev arm's without
  `--speculative-config`). Every step carries one token per stream. Against
  the dev arm's runs with the drafter (2.40 and 2.24 tokens per stream per
  step):
  - The one-prompt-to-16 growth is 41 ms without a drafter (29.2 to 70.5)
    against 63 ms with one. Two thirds of it is the target model's own
    response to distinct prompts; the drafter adds the other 22 ms.
  - The speculative path's own cost per step (dev arm minus V1) is 40.5 ms
    at one prompt and 62.2 ms at 16. At one prompt it buys nothing net (549
    against 534 tok/s); at 16 prompts it buys 20% (270 against 226).
  - Sixteen distinct prompts through the target alone (70.5 ms) cost what
    sixteen copies of one prompt cost through target and drafter together
    (69.7 ms).
  - `v1-k1`'s interval (4.8%) comes from its last sub-windows, where streams
    that finish their 256 tokens restart out of step (output 593 to 481
    tok/s; one sub-window at 12.8 tokens per step). Its step rate is steady
    (30.2-37.2 steps/s), where the control's `a-k1` swung 12.3-21.1. TTFT
    p99 of 3.1 s is a few of the 450 requests (p50 274 ms).
- **V2, draft depth 1** (`v2-draft1.json`): the engine refused it at warm-up
  and no run was made. The configuration was accepted (`core.py:146`,
  `num_spec_tokens=1`), the drafter loaded, 323 TileLang calls were prepared,
  and the first draft of the warm-up failed:

  ```
  tilelang.cache.kernel_cache.KernelNotPreparedError: TileLang kernel 'dspark_confidence_calibrate' was not prepared: the kernel cache is frozen (every declared kernel was prepared before memory profiling); requested as dspark_confidence_calibrate_kernel(5120, 256, 1)
  ```

  raised from `sample_tokens` → `speculator.propose` → `_generate_draft` →
  `_sample_sequential` → `_compute_confidence_probs` →
  `confidence.py:381 dspark_confidence_calibrate` → `_calibrate_kernel`
  (`vllm/models/deepseek_v4_1/tilelang/confidence.py:271`). The depth-1
  drafter asks for the confidence kernel as `(5120, 256, 1)`: width, rank
  and `steps`, the last being the draft depth, which the registry never
  declared. `cluster start` exited 1 at 12:48:15 UTC, kept the four
  nodes' logs (`receipts/failed-starts-v2-20261130T124708Z/`) and rolled the
  V1 containers back (API ready again). Depth 2 or 3 was not tried.
- **V3, LSA on** (`v3-lsa.json`; `VLLM_DS41_LSA=1` verified in the
  container's environment by `docker inspect` before measuring; the serve
  arguments are the dev arm's). First boot with it on since 1120. API ready
  at +381.2 s (the other boots took 80-93 s): a new TileLang warm index with
  364 calls prepared in 301 s, against 323 in the only boot log of the day
  without it (V2's). The container log has no error, fallback or LSA-specific
  line; the only mention is vLLM's `Unknown vLLM environment variable
  detected: VLLM_DS41_LSA`, the notice it prints for the site's other
  `VLLM_DS41_*` variables. After the runs the log still had none, and every
  request returned 200.
  - At 8 streams with 8 prompts: 88.5 ms with no context and 101.0 ms with
    131K per stream, against the controls −0.4 and +0.2 ms, inside the runs'
    intervals (0.6-1.8%). The context cost with LSA on is 12.5 ms, against
    11.9 ms off; acceptance (1.50 per draft), TTFT and the per-stream
    documents (130,054-131,943 tokens) match the control. The 13 ms is not in
    what this switch changes at 131K, or the switch does not bind at 131K: no
    log line or metric says whether the shortlist path ran.
- **Solo prefill 131K, V3.** `bench --suites prefill --prefill-sizes 131072
  --prefill-repeats 3 --cool-below 60 --allow-mismatch` on the arm (the
  command of the 11-29 probe): 9,981 ± 0.1% tok/s over three samples from
  below 60 C, `rc=0`, against that probe's 10,048 ± 0.6% on 11-29 (−0.7%) and
  the release suite's prefill step, 9,697 (+2.9%). The hottest GPU read 70 C
  (`spark-141e`), 18 C from its limit; lowest MemAvailable 18.88 GiB (head).

## What this does not say

- Why the target model's step rises from 29 to 70 ms with distinct prompts.
  The split is by presence of the drafter; the 41 ms is everything the
  engine does per step without one (attention and indexer over 16 different
  contexts, expert routing over 16 different tokens, host work). A profile
  is needed to go further.
- What the drafter's 22 ms of prompt sensitivity and its 40-62 ms of cost
  are made of. The depth-1 arm would have separated the drafting rows from
  the fixed part; it needs the kernel registry to declare the depth-1
  confidence kernel first.
- One boot and one run per point. The flat part of the scan (128-133 ms) is
  the run-to-run spread to expect; `v1-k1`'s ±4.8% is wider than any
  difference it is used for here.
- Whether LSA ran at 131K at all. Its recorded gain is at 1M on the 1107 stack
  (`experiments/2026-11-09-site-d-lsa`); the boot prepared 41 more TileLang
  calls under it, but the decode and prefill numbers at 131K are the
  control's. Output text under it was not compared with the control's (the
  client does not record it), so answer quality at 131K with LSA on is not
  judged here; the backlog asks for that before it is ever enabled.

## Window and restore

Owner's maintenance window, second round of the day; the head's
`~/spark-hold.json` (holder unchanged) was kept, its heartbeat refreshed at
every step and its note, rule and `current` set to this round. All times UTC.

- **12:31-12:34, publish.** The arms' commit `27e6bf5c73` (`site/on-main` on
  `dcebc4d5b`) went to the four nodes by bundle (`dcebc4d5b..site/on-main`),
  head first; every node rendered the arms as the Mac had and sat at
  `27e6bf5c7` clean before each start (`receipts/boots/*.boot.rc`). The fetch
  into `refs/heads/site/deploy` was refused once as non-fast-forward (that
  scratch ref still pointed at an 11-29 head-side commit, `c9dd9f7b8`) and was
  repeated with `+`.
- **V1.** `vllm:num_requests_running` 0, then `cluster stop` rc 0 at 12:35:20,
  `cluster start --replace --apply --unqualified-shape` rc 0 at 12:37:04 (API
  ready +92.7 s). `docker inspect`: image `sha256:e77f2d146d5c`, command
  equal to the render (no `--speculative-config`), `VLLM_SERVER_DEV_MODE=1`,
  no `VLLM_DS41_LSA`. Runs 12:37-12:45, both rc 0.
- **V2.** stop rc 0 at 12:45:22; `cluster start` rc 1 at 12:48:15: the head
  container exited before readiness (`Engine core initialization failed`).
  The start preserved the four nodes' logs under the head checkout
  (`*.log`, git-ignored, so the checkout stayed clean) and rolled the V1
  containers back; `/v1/models` 200 again at 12:48:15. No run.
- **V3.** stop rc 0 at 12:49:40; start rc 0 at 12:56:12 (API ready +381.2 s).
  `docker inspect`: `VLLM_DS41_LSA=1` in the container's environment, the
  serve arguments the dev arm's. Runs 12:56-13:06, both rc 0; prefill rc 0
  at 13:10:03.
- **Restore.** stop rc 0 at 13:10:39; the four nodes checked out at
  `dcebc4d5b`, each `dirty=0`; `cluster start --apply --replace` from
  `config/cluster.json` rc 0 at 13:12:16 (API ready +82.0 s).
  `doctor --live` against `config/cluster.json`: `configuration OK; live
  cluster matches with 6 warnings` (the site's known recommendations,
  `receipts/restore/doctor-prod.log.txt`). `/health` 200, `/v1/models` 200;
  `docker ps` on all four nodes `spark-ds41f:1129`, image
  `sha256:e77f2d146d5c`, started 13:11:00-01 from `config/cluster.json`, its
  command carrying `num_speculative_tokens` 5 and no `VLLM_DS41_LSA` or
  `VLLM_SERVER_DEV_MODE` (`receipts/restore/final-state.txt`). The hold stays
  for the owner to close; heartbeat 13:13:35, note updated
  (`receipts/restore/spark-hold.after.json`).

Deviations: `receipts/boots/v2-draft1.boot.rc` records `models=200` and a
container started from `v1-nospec.json`; those lines were written after the
rollback and describe the V1 service, not V2. In the first restore record the
`started-from` field came out empty (a quoting error in the inspect loop);
the label was re-read on all four nodes (`final-state.txt`).

Not done: no torch profile (left for the next window); no draft depth other
than 1; LSA at contexts beyond 131K and its answer quality; one boot and one
run per point.

Raw outputs: `receipts/runs/` (result JSON, `rc.txt`, `table.json`, the
prefill `bench.json` and its console output), `receipts/boots/` (each boot's
record, start and stop logs, the container's environment and command, the V3
container log), `receipts/failed-starts-v2-20261130T124708Z/`, and
`receipts/restore/`. Scripts: `receipts/boot.sh`, `scan.py`, `restore.sh`,
`beat.py`, `table.py`; the same stay in `~/rt1130a/` on the head.
