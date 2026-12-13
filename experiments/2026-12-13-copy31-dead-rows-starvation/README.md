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

## Results

Measured on `spark-eb1a` in maintenance window `ctx_aee3f8d084d6` (2026-12-13 13:19–15:55 CST) running `window-brief.md` at commit `8976d58fb4`. **Verdict:** `deferred (owner ruling 2026-12-13): validated, default-off candidate; rides with the next image build`.

### Summary Table

Values are taken one by one from `receipts/window-1213/5-tables.txt` and the per-arm receipts, each with its file and line in the last column; the layout is rearranged. The original tables are kept as taken in the receipts.

| Arm / Step | Metric | Reference (`2026-12-01` 1201) | Measured | Change | ±95% / Margin | Verdict | Receipt `file:line` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Control (`ctrl`) | `single-stream` `c1` output tok/s | `86.753` | `85.767` | `-1.14%` | `±3.26%` | `same` | `receipts/window-1213/5-tables.txt:14` |
| Control (`ctrl`) | `single-stream` `c1` decode tok/s, paired | `87.547` | `86.395` | `+0.08%` | `±0.33%` | `same` | `receipts/window-1213/5-tables.txt:15` |
| Control (`ctrl`) | Determinism (`r6g_lp` / `r6g_txt`) | `18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2` | Match (`identical: true`) | `0 diffs` | — | `identical` | `receipts/window-1213/4-control.txt:36-37` |
| Arm 0 (`arm0`) | Determinism (all 6 runs, `--wide`) | `18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2` | All 6 match (`identical: true`) | `0 diffs` | — | `identical` | `receipts/window-1213/4-arm0.txt:36-41` |
| Arm 0 (`arm0`) | `quality` gate | — (no 1201 record) | `ok=True passed=5/5 errors=None sha256=9fa4c641f714ddb1` | — | — | pass | `receipts/window-1213/5-tables.txt:1` |
| Arm 0 (`arm0`) | `single-stream` `c1` output tok/s | `86.753` | `86.930` | `+0.20%` | `±2.74%` | `same` | `receipts/window-1213/5-tables.txt:38` |
| Arm 0 (`arm0`) | `single-stream` `c1` decode tok/s, paired | `87.356` | `87.065` | `+0.20%` | `±0.17%` | `better` | `receipts/window-1213/5-tables.txt:39` |
| Arm 1 (`arm1`) | Determinism (all 6 runs, `--wide`) | `18d619615e51` / `d65686498eb8` / `0a2dacdde6ff` / `12fd825767d2` | All 6 match (`identical: true`) | `0 diffs` | — | `identical` | `receipts/window-1213/4-arm1-b1.txt:41-46` |
| Arm 1 (`arm1`) | `quality` gate | — (matches Arm 0 digest) | `ok=True passed=5/5 errors=None sha256=9fa4c641f714ddb1` | `0 diffs` vs Arm 0 | — | pass | `receipts/window-1213/5-tables.txt:2` |
| Arm 1 (`arm1`, 2 boots) | `grid: decode geometric mean (20)` | `1201-8192` | repeat `-0.21%` | `+0.22%` | `±0.09%` / margin `0.38%` | `same (both candidate boots; recorded A/A floor)` | `receipts/window-1213/5-tables.txt:53` |
| Arm 1 (`arm1`, 2 boots) | `c16: decode tok/s, paired` | `17.146` | `17.074` (B1) / `17.114` (B2) | `+0.76%` | `±0.36%` / margin `0.52%` | `better (both candidate boots; window tok/s +0.77% ±1.00%)` | `receipts/window-1213/5-tables.txt:54,111,225` |
| Arm 1 (`arm1`, 2 boots) | `c16: output tok/s` | `274.937` | `277.060` (B1) / `277.270` (B2) | `+0.77%` | `±1.00%` / margin `1.08%` | `same` | `receipts/window-1213/5-tables.txt:55,110,224` |
| Arm 1 (`arm1`, 2 boots) | `c8: decode tok/s, paired` | `26.013` / `25.998` | `26.415` (B1) / `26.529` (B2) | `+1.22%` | `±0.62%` / margin `1.11%` | `better (both candidate boots; window tok/s +0.55% ±1.58%)` | `receipts/window-1213/5-tables.txt:56,127,241` |
| Arm 1 (`arm1`, 2 boots) | `c8: output tok/s` | `208.120` | `209.263` (B1) / `211.677` (B2) | `+0.55%` | `±1.58%` / margin `2.73%` | `same` | `receipts/window-1213/5-tables.txt:57,126,240` |
| Arm 1 (`arm1`, 2 boots) | `poisson: output tok/s` | `180.280` | `180.323` (B1) / `180.310` (B2) | `+0.02%` | `±19.87%` / margin `19.88%` | `same` | `receipts/window-1213/5-tables.txt:58,142,256` |
| Arm 1 (`arm1`, B1 / B2) | `poisson: decode tok/s, paired` | `31.853` | `33.267` (B1, `+3.92% ±0.60%`) / `33.005` (B2, `+3.56% ±0.56%`) | `+3.92%` / `+3.56%` | `±0.60%` / `±0.56%` | `better` | `receipts/window-1213/5-tables.txt:143,257` |
| Arm 1 (`arm1`, 2 boots) | `stall-3 / 11 / 15` prefill under decode | `6611.893` / `5842.004` / `6122.441` | B2: `6482.553` / `5885.964` / `6213.952` | `-0.99%` / `+0.29%` / `+1.04%` | `±4.84%` / `±2.91%` / `±5.76%` | `same` | `receipts/window-1213/5-tables.txt:59-61,279,291,303` |
| Arm 1 (`arm1-again`, B2 only) | `prefill` `32,768` / `131,072` / `262,144` tok/s | `9201.750` / `9667.852` / `9574.215` | `9233.144` / `9708.949` / `9677.611` | `+0.34%` / `+0.43%` / `+1.08%` | `±1.00%` / `±0.50%` / `±2.72%` | `same` | `receipts/window-1213/5-tables.txt:307-309` |
| Arm 1 (`arm1`, B1) | `single-stream` `c1` output / paired decode | `86.753` / `87.356` | `87.323` / `87.503` | `+0.66%` / `+0.54%` | `±2.98%` / `±0.47%` | `same` / `better` | `receipts/window-1213/5-tables.txt:444-445` |

### Unmeasured Items and Window Deviations

- **Unmeasured (3 items):**
  1. **Arm 2** (`SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840`): skipped by scope ruling.
  2. **`sampled` suite** (`c1`/`c8`/`c16`): skipped per `window-brief.md` section 7 priority order after Boot 1's `release-eb1a` was halted by the thermal guard (ruling `msg_812d523afe09`).
  3. **Boot 1 `prefill`**: not reached because Boot 1's `release-eb1a` halted at `spark-141e` 83 °C before `prefill` (`receipts/window-1213/4-arm1-b1.txt:344`); Boot 2 completed `prefill` (`receipts/window-1213/5-tables.txt:307-309`).
- **Authorized deviations from `window-brief.md`:**
  1. `window-brief.md` sections 4.0 / 4.1 / 4.2 omitted `--tokens 192 --long-lines 700 --wide` on the four `scripts/sonar_determinism.py` calls; per ruling `msg_655b90f1c560`, Control was not rerun and the three flags were added starting from Arm 0.
  2. Boot 2's `release-eb1a` added `--cool-below 60 --cool-timeout 60` (ruling `msg_812d523afe09`).
- **Limitation:** `c8`, `c16`, and `poisson` are compared only against the recorded `2026-12-01` 1201 suite (`manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`), with no same-day 1201 control for those three points (Control ran `single-stream` only); therefore those deltas cannot separate patch effect from day-to-day drift. `c1` has a same-day Control (`ctrl`).

### Next Image Build Promotion Plan ("下次建镜像时怎么上")

- **What promotion requires:**
  1. Include `vllm/0875-concave-copy31-and-marginal-dead-rows-tau.patch` and `vllm/0876-break-dead-rows-estimator-starvation-deadlock.patch` in the deployment vLLM series.
  2. Keep the 7 `#1361` env vars **default-off** (unset) until enabled on the production shape; enabling Arm 1 requires setting all 7 (verified against `screen-1201-arm1-dev.json` and container env echoes in `receipts/window-1213/4-arm1-b1.txt:34-40`):
     - `SPARK_DS41F_COPY_MIN_MATCH=16`
     - `SPARK_DS41F_COPY_MAX_DRAFTS=31`
     - `SPARK_DS41F_COPY_INITIAL_DRAFTS=8`
     - `SPARK_DS41F_C1_CONCAVE_COPY=1`
     - `SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1`
     - `SPARK_DS41F_MARGINAL_TAU=1`
     - `SPARK_DS41F_MARGINAL_TAU_CAP=0.25`
     ("Default-off" means these 7 env vars are unset; 0876 starvation escape is always on.)
- **Required follow-up verification before enabling in production:**
  1. `sampled` suite (`c1` / `c8` / `c16`) — unmeasured in this window.
  2. Same-day 1201 `c8` and `c16` control — this window only compared `c8`/`c16`/`poisson` against `2026-12-01` recorded runs.

### What These Results Do Not Show

- Behaviour on other stacks or cluster shapes (`tp4-ring`, `tp3-triangle`, `tp8`).
- Arm 2 (`SPARKNET_ROCE_ALLREDUCE_DISPATCH_MAX_BYTES=163840`) — not run.
- `sampled` (non-greedy) decode stability — not run.
- Boot 1 `prefill` — halted before `prefill`.
- Same-day 1201 control for `c8`, `c16`, or `poisson`.
- The determinism gate on Arm 1 Boot 2: it ran on Boot 1 only; Boot 2 had the start, the model comparison and `release-eb1a`.

## Errata

1. **Thermal-guard halt in Boot 1 (`4-arm1-b1.txt:344`):** `bench` halted `release-eb1a` after `stall-15` with `HALT: spark-141e: GPU at 83 C is within 5 C of its thermal slowdown limit`, while all four nodes reported `thermal slowdown 0.0 ms` (`4-arm1-b1.txt:193-196`).
2. **`--cool-below 0` scope:** `bench --cool-below 0` only skips pre-step cooling wait; it does not disable the 5 °C headroom floor (`THERMAL_HEADROOM_FLOOR_C`, `spark_ds41f/bench.py:68,206`). Consequently, `window-brief.md`'s statement "不设温度中止" cannot be achieved via `--cool-below 0` alone.
3. **Determinism flags on Control (`4-control.txt:34-35,38-39`):** Four of Control's six determinism runs (`scripts/sonar_determinism.py`) ran without `--tokens 192 --long-lines 700 --wide`, so their long-prompt hashes (`547c1c1cbf91` / `9a833fcd4f46`) are not directly comparable to the recorded `--long-lines 700` hashes (`d65686498eb8` / `12fd825767d2`). The two `token_determinism_text.py` runs on Control (`4-control.txt:36-37`) and all six runs on Arm 0 (`4-arm0.txt:36-41`) and Arm 1 (`4-arm1-b1.txt:41-46`) carried all three flags and matched all four recorded hashes with `identical: true`.
4. **Receipt hygiene (kept verbatim per 2026-12-13 ruling):**
   - Expanded credential patterns (`ghp_|Bearer|ssh-rsa|BEGIN (RSA|OPENSSH|EC)|token=|api[_-]?key|Authorization|X-Api-Key|sk-|AKIA|-----BEGIN`, case-insensitive): `0` hits across all 13 files; the broad `token|secret|password|bearer|api[_-]?key` filter matches only metric/flag names (`token_diffs`, `tokens`, `tokens/step`, `tokens_per_step`, `context_tokens`, `--tokens`, `given-token`, `token/logprob`; no `secret`, `password`, `bearer`, or `api_key`).
   - The only IPv4 address across all 13 files is `192.168.2.23` (head node API address, 7 lines total; `site/on-main` already has 450 files under `experiments/` with `192.168.*`).

