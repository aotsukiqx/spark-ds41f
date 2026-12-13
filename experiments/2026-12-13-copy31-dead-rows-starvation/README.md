# CopyDrafter `max_drafts=31` + Unclamped Marginal DeadRows `tau` + DeadRows Starvation Escape (746→748 Stack)

- **Base stack:** `spark-ds41f-1201` on `aotsukiqx/spark-ds41f` `site/on-main` (`fc9f291a1`), vLLM = `local-inference-lab/vllm` `integration/karmic-kraken-beta@19f2c20ed4d6` + 746 patches (`experiments/2026-11-30-sched-yield/vllm/series`, patch head `18dafa86d889`, tree `e57e1f2f4937`).
- **New stack:** 748 patches (`experiments/2026-12-13-copy31-dead-rows-starvation/vllm/series`):
  - `patch_head`: `27b970e7f23ab3f58664beac5a33866b92ccd416`
  - `expected_tree`: `a3fc638f0867c49f88a97484b66815d8f4b75126`
  - `patchset_sha256`: `f47428087df60be8e8c224167253060d3bbd6451e2b2bda567b16b85e32b9c9e`
- **Overlay copies (`screen/`, byte-identical to locked tree via `cmp`):**
  - `screen/speculative.py` sha256: `09bcb5c0f7cbb293d973946aa64c008d33a87492339d969d3469d2485909e65a`
  - `screen/adaptive_verification.py` sha256: `8014b3062fc89fc2d253c677db63e0f5979ea560881800f71c9d16e0e23692fd`
- **Zero TileLang kernel changes. Zero CUDA-graph capture-limit changes** (`tp4-switched-eb1a` stays at 96 rows: c1 with 31 copy drafts is 32 rows ≤ 96; mixed steps are capped by existing `max_cudagraph_tokens`).

## 1. Patches

### Patch 1: `vllm/0875-concave-copy31-and-marginal-dead-rows-tau.patch`
- **Source:** Ported from upstream `christopherowen/spark-ds41f#1361` (head `0e9623b895`).
- **sha256:** `f05830453a5fe8366592a4df0397f5cdfecb302885d399fe5263a8722300d9f4`
- **Activation:** Environment-variable gated; all new variables default to off/stock so default behavior is unchanged:
  - `SPARK_DS41F_COPY_MIN_MATCH` (default `16`)
  - `SPARK_DS41F_COPY_MAX_DRAFTS` (default `16`; set `31` for 1-warp 32-slot copy drafts)
  - `SPARK_DS41F_COPY_INITIAL_DRAFTS` (default `8`)
  - `SPARK_DS41F_C1_CONCAVE_COPY` (default `0`; set `1` to replace convex `SINGLE_REQ_TILE_SPILL_SCALE` past 16 rows with the calibrated concave curve)
  - `SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU` (default `0`; set `1` to honor configured `SPARK_DS41F_DSPARK_DEAD_ROWS_TAU` without the `2*rc/(1+3*rc)` clamp)
  - `SPARK_DS41F_MARGINAL_TAU` (default `0`; set `1` to apply analytical marginal break-even `tau` to pure-decode multi-request steps `num_verification_reqs >= 2`)
  - `SPARK_DS41F_MARGINAL_TAU_CAP` (default `0.25`)
- **Upstream #1361 reported numbers (other site — 4× DGX Spark `tp4-ring`, `spark-ds41f:1126`, 1M ctx, 2-boot mean, NOT our site):**
  - `c1_copy_edit`: `+34.4%` (`256.6 → 344.8 tok/s`)
  - `sessions6` (`s6_r1`/`s6_r2`): `+4.5%` / `+4.5%`
  - `c1_code`: `+3.3%`, `c1_prose`: `-0.1%`, `c8`: `-1.2%`, `c16`: `+0.9%`, `c32`: `+1.3%`
  - Quality: `22/40`, digest `96ecea5a5fa4d17c`, 0 errors (bit-exact lossless).

### Patch 2: `vllm/0876-break-dead-rows-estimator-starvation-deadlock.patch`
- **Source:** Manually ported from upstream `christopherowen/spark-ds41f#1396` (head `3163bd638`) onto our `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py` (tau-only path; upstream's `_step_dead_rows_rc` / utility branch does not exist on our 746 tree and is omitted; `_pp_async_copy_pending` sync moved ahead of the c1 branch).
- **sha256:** `bd175443b90b39b8e63d80aa0a33aec8f231297124f3766e7ea52924c441eab9`
- **Activation:** Always on (reliability fix).
- **What it fixes & default-behavior boundary:** When `SPARK_DS41F_DSPARK_DEAD_ROWS_TAU=0.2` and `enable_adaptive_verification=true` are active, device-side DeadRows can prune all DSpark drafts to 0 while host `draft_budget > 0`, starving `OnlineAcceptanceEstimator` of observations until restart. Note that **"default behavior unchanged" applies only to Patch 1** (when all 7 new env vars are unset); **Patch 2 intentionally changes `get_num_tokens` once starvation occurs**:
  - When `_steps_without_drafts < 2` (`idle` is 0 or 1, i.e., no persistent starvation), calibrated multi-request steps match 746 identically.
  - Starting at `_steps_without_drafts >= 2` (`and idle < 2`), calibrated multi-request steps skip stale first-draft shrink so host budget drops instead of wasting graph rows (before reaching step 32).
  - At `_steps_without_drafts == EXPLORE_AFTER_IDLE_STEPS` (32), Patch 2 disables DeadRows (`_step_dead_rows_tau = 0.0`) for one exploration step (and ensures DSpark gets at least 1 draft slot in mixed CopyDrafter + DSpark steps).

## 2. Screening Plan (Executed in Separate Maintenance Window; See `window-brief.md`)

All arms unify on `releases/spark-ds41f-1201/cluster.json` shape `tp4-switched-eb1a` (`spark-ds41f:1201`, `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`, `VLLM_SERVER_DEV_MODE=1`, zero image build). Arms 0/1/2 mount `screen/speculative.py` and `screen/adaptive_verification.py` read-only; the Control boot mounts no overlays.

- **Control (`screen-1201-control-dev.json`, run first):** Pure 1201 dev boot (zero overlays, `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`). Establishes same-day `single-stream` (`c1`) baseline and verifies whether the four recorded temperature-0 determinism hashes reproduce at tier `8192` (the recorded hashes were captured at unset/`4096`). If Control's hashes differ from the recorded four, stop and report before running Arm 0/1/2.
- **Arm 0 (`screen-1201-arm0-dev.json`):** Both patches mounted, zero new env vars set (`VLLM_SERVER_DEV_MODE=1` only). Matches production 1201 when no starvation occurs; once `_steps_without_drafts >= 2`, behaves per 0876's design. Runs determinism gate (6 runs), `quality`, and `single-stream` (`c1`) only (does not run `c8`, `c16`, or `poisson`).
- **Arm 1 (`screen-1201-arm1-dev.json`):** Both patches mounted + all 7 `#1361` env vars (`SPARK_DS41F_COPY_MIN_MATCH=16`, `SPARK_DS41F_COPY_MAX_DRAFTS=31`, `SPARK_DS41F_COPY_INITIAL_DRAFTS=8`, `SPARK_DS41F_C1_CONCAVE_COPY=1`, `SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1`, `SPARK_DS41F_MARGINAL_TAU=1`, `SPARK_DS41F_MARGINAL_TAU_CAP=0.25`). Two boots (`arm1` and `arm1-again` with `--corpus` from boot 1).
- **Arm 2 (`screen-1201-arm2-dev.json`, optional, separate boot):** Only `SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840` (production default `2097152`), with default `#1361` env vars off.
  - **Recommendation: separate boot (not combined with Arm 1).** Reason: keeps one causal variable per arm (per `AGENTS.md`), avoiding any conflation between speculative-verification changes (#1361) and RoCE all-reduce dispatch threshold (#1400, upstream TP8 result; unmeasured on our TP4; ceiling ~2% from our 2026-12-01 profile where collectives were ~3.05 ms in c16). If window time is tight, Arm 2 is skipped first without affecting Control / Arm 0 / Arm 1.

### Temperature-0 Determinism Gate & Offline Analysis

- **Tools (6 runs per boot):** `scripts/sonar_determinism.py <URL>` (×2 with logprobs, ×2 with `--no-logprobs`) + `experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide` (×1 with logprobs, ×1 with `--no-logprobs`).
- **Four recorded reference hashes** (provenance: `experiments/2026-12-01-sched-yield-qual/README.md` Gate 2 L116+ & `experiments/2026-12-01-sched-yield-qual/receipts/suites/rc/cand/det-summary.txt`, captured on tier unset/4,096; identical across 1120, 1126, 1129, and 1201):
  - `reference_sha256` = `18d619615e51` (logprobs: 8 prompts)
  - `long_sha256` = `d65686498eb8` (logprobs: long prompt)
  - `reference_text_sha256` = `0a2dacdde6ff` (text: 8 prompts)
  - `long_text_sha256` = `12fd825767d2` (text: long prompt)
- **Offline answer for Arm 0 (does Patch 2 affect determinism-gate requests?):**
  - `experiments/2026-10-12-r6g/token_determinism_text.py` (and `scripts/sonar_determinism.py`) is **not** single-request only: the four recorded hashes come from solo reference runs (8 prompts solo, long prompt solo; L170–171), which take the single-request calibrated branch `adaptive_verification.py:699-710` where 0876 does not alter budget before the exploration step (pinned by `test_calibrated_c1_starvation_keeps_budget_until_explore`).
  - However, the same run also executes multi-request batches `c8`, `staggered`, `mixed`, and `mixed15` (`--wide`, 15 concurrent streams; L174–183) and requires them to match the solo reference token-for-token and logprob-for-logprob, reporting `identical` in the summary (L186–188, L206). Those multi-request steps take the `else:` branch (`adaptive_verification.py:711`), where 0876's `and idle < 2` (L713) **is active**. Whether any request hits 2 consecutive zero-draft steps depends on runtime confidences and **cannot be determined offline**, so the hard gate is **not** relaxed.
  - **Hard gate has two parts:** (1) all 4 hashes equal the recorded values (`18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2`), **and** (2) all 6 runs report `identical: True` (matching `receipts/suites/rc/cand/det-summary.txt`, where all 6 are `True`).
- **Offline answer for Arm 1 (is temperature-0 verification lossless wrt draft count?):** `vllm/v1/worker/gpu/spec_decode/rejection_sampler.py:110` (`use_block_verification = True`) dispatches via `vllm/v1/worker/gpu/spec_decode/rejection_sampler_utils.py:1239-1305` (`rejection_sample` → `verify_and_resample`). At `temperature == 0`, draft acceptance compares each draft token against `argmax(target_logits)` and emits `argmax(target_logits)` at the first rejected or bonus position; **algorithmically this is strictly lossless with respect to draft count**. However, changing verified row counts (`max_drafts` 16→31 or unclamped `dead_rows_tau`) can change GPU GEMM/MoE reduction order by 1 ULP and flip near-tie argmax tokens — which is what the hard 4-hash gate tests in the window. Therefore Arm 1 enforces the same two-part hard gate as Arm 0: all 4 hashes equal the recorded values (`18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2`) **and** all 6 runs report `identical: True`.

### Reference Baseline (Our Site: `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched*`, `spark-ds41f:1201`)

| Suite / Step | 1201 Site Reference (Ours) | What to Watch | Arm 0 Pass / Fail Bound | Arm 1 Pass / Fail Bound | Arm 2 Pass / Fail Bound |
| --- | --- | --- | --- | --- | --- |
| Temperature-0 determinism gate (6 runs) | `18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2` & `identical=True` (Control verifies at tier 8192) | Bit-exact greedy determinism | **Pass:** all 4 hashes match & all 6 `identical=True` (hard gate); **Fail:** any hash diff or `identical=False` | **Pass:** all 4 hashes match & all 6 `identical=True` (hard gate); **Fail:** any hash diff or `identical=False` | Not required (or match if run) |
| `quality` gate | Repo has no 1201 quality record (latest `manifests/benchmarks/` is 1126) | Functional quality | **Pass:** `ok=true`, 0 errors; **Fail:** any error | **Pass:** `ok=true`, 0 errors; record Arm 0 vs Arm 1 digest relation honestly; **Fail:** any error | **Pass:** `ok=true`, 0 errors (if run); **Fail:** any error |
| `single-stream` (`c1`) | `86.8–86.9 tok/s` (`decode paired 87.1–87.4`) | c1 decode speed & CopyDrafter activation | **Pass:** `>= -1.5%` (and `<= +1.5%`); **Fail:** `< -2.0%` | **Pass:** `>= -1.0%` on generic c1 (target `>= +1.0%` on code/copy); **Fail:** `< -2.0%` | Not run on Arm 2 |
| `release-eb1a` `poisson` (sessions-like) | `180.3 tok/s`, `TTFT p99 4.84 s`, `TPOT p50 31.1 ms` | Mixed multi-user session throughput & tail latency | Not run on Arm 0 (no Arm 0 control for `poisson`) | **Pass:** paired decode `>= +1.0%` (target `+2%..+4%`) & TTFT p99 `<= +5%`; **Fail:** paired decode `< -1.5%` | **Pass:** paired decode `>= -0.5%`; **Fail:** `< -1.5%` |
| `release-eb1a` `c8` | `208.1 tok/s` (`decode paired 26.0`, `11.63 steps/s`) | Mid-concurrency DeadRows pruning efficiency | Not run on Arm 0 | **Pass:** paired decode `>= -1.0%` (target `>= 0%`); **Fail:** `< -2.0%` | **Pass:** paired decode `>= 0%`; **Fail:** `< -1.5%` |
| `release-eb1a` `c16` | `274.9 tok/s` (`decode paired 17.0`, `7.75 steps/s`) | High-concurrency throughput & step time | Not run on Arm 0 (no Arm 0 control for `c16`) | **Pass:** paired decode `>= -0.5%` (target `+0.5%..+2.0%`); **Fail:** `< -1.5%` | **Pass:** paired decode `>= +0.5%` (ceiling `~+2%`); **Fail:** `< -1.0%` |
| `release-eb1a` `prefill` (32K/131K/262K) | `9,202 / 9,668 / 9,574 tok/s` | No prefill regression | Not run on Arm 0 | **Pass:** within `±2.0%`; **Fail:** `< -3.0%` | **Pass:** within `±2.0%`; **Fail:** `< -3.0%` |
| `sampled` (`c1`/`c8`/`c16`) | `84.5 / 204.9 / 269.7 tok/s` | Non-greedy sampling stability | Not run on Arm 0 | **Pass:** all `>= -1.5%`; **Fail:** any `< -2.5%` | Not run on Arm 2 |

> **Intermediate band rule (applies to every metric row above):** any result falling between the Pass bound and the Fail bound is **inconclusive** — record it as not-passed in the report and do **not** use it as a release/promotion justification.


## 3. Risks & Rollback

- **Risks:**
  1. `max_drafts=31` increases per-request copy-draft rows up to 32; on `tp4-switched-eb1a` (96-row CUDA graph cap), concurrent copy bursts rely on existing `max_cudagraph_tokens` clamping to avoid eager spill.
  2. Unclamped marginal `tau` (cap `0.25`) prunes more aggressively at c8/c16; if acceptance drops more than step time falls, c8/c16 could regress.
  3. Overlay bind mounts only override Python files; if `screen/` files are missing on any worker node, `docker run` will mount an empty directory and fail boot. Therefore the branch commit must be relayed to **all 4 nodes** before `cluster start`.
- **Rollback:** Stop the screening arm (`cluster stop --apply --parallel`), detach all 4 nodes back to `3b6d4727775487669019d6c3d74c008cd61b75c0`, and start production from `config/cluster.json` (`cluster start --replace --apply`).

## 4. Must-Verify-in-Window Checklist (Cannot Verify Offline)

1. Live boot of `screen-1201-arm0-dev.json` and `screen-1201-arm1-dev.json` on all 4 nodes (SHA256 of both mounted `.py` files inside container matches `screen/`).
2. No `KernelNotPreparedError`, no CUDA graph spill to eager, and healthy `MemAvailable` on all 4 nodes when `max_drafts=31` is active.
3. Bit-exact greedy determinism of Arm 0 and Arm 1 against `spark-ds41f:1201`.
4. Real `release-eb1a` (2 boots), `single-stream`, `sampled`, and `quality` numbers on `spark-eb1a`.
5. Optional Arm 2 (`SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840`) impact on TP4 `c8`/`c16`.
