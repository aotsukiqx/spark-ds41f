# r4 window (item 160, 7th) — deviations & timeline, 2026-12-28

## Timeline (CST)
- 06:20:51 kit_check (Mac): 26 PASS / 0 FAIL / 0 problems, ssh/scp stub log 0 lines.
- 06:24:19 baseline read from all four nodes (0-baseline.txt). Head prod container `de958e792e3b`
  started 2026-12-27T21:43:50Z (05:43:50 CST) — matches the coordinator's note; its boot args give
  the live record "716800 / 16 seqs / KV 10.5 GiB / copy31-image-1".
- 06:24:48Z hold taken on spark-eb1a (~/spark-hold.json), released 06:32Z. Watchdog never fired.
- 06:24:51 cluster stop --apply (rc 0). All four nodes: memguard inactive, zero running containers.
- 06:25:21-06:25:26 stage (3-stage.txt): `git archive spark-ds41f-1221 packages/spark_ds41`
  (2c3ad0c7faec) -> /tmp/m215-ab, staged-ok, four script sha256 match the kit blobs.
- 06:25:38-06:26:14 selftest: ok, rc 0, baseline_prepare_s 10.3, candidate_prepare_s 4.2,
  scale_span_max 3, w13 scales_gpu [384,4608,160] (4-selftest.txt, 4-mem-during.txt: 36 samples,
  min 101884708 kB ~ 97.2 GiB — recorded only, production was stopped).
- 06:26:28-06:27:32 A/B: CRASH. docker wait exit code 1. TileLang compile-time error:
  `ValueError: mxf8f6f4 expects a_dtype and b_dtype in ('e4m3', 'e5m2', 'e2m1') ...`
  `got a_dtype=float8_e4m3fn, b_dtype=float4_e2m1fn, accum_dtype=float32`
  (tilelang/cuda/op/gemm/gemm_mma_sm120.py `_make_mma_emitter`, image tilelang v0.1.16).
  Receipts reach 04-weights-sha.json only; zero pair results; no 00-abort.json (the driver died
  inside TileLang compilation, before any gate). `ab rc=0` printed by the wrapper is a false
  "ran" signal — the JSON completeness rule is what decides: CRASH. Per the hard gate: receipts
  pulled, production restored, no retry.
- 06:27:53 restore attempt 1 FAILED (rc 1): run from `~/projects/spark-ds41f` (see deviation D1).
  Tool refused fail-closed: plan (context 1,048,576, image spark-ds41f:1107) != live
  (716,800, copy31-image-1); suggested --change-shape, which the hard gate forbids. Nothing was
  modified; no --change-shape was passed.
- 06:28-06:30 read-only forensics: the true site checkout is `~/nvmodels/spark-ds41f`
  (head 5fce41e4bf66, dirty 0, site shape tp4-switched-eb1a, promoted 2026-12-16-copy31).
  Its recipe resolves exactly to the stopped live record. `~/projects/spark-ds41f` is a stale
  2026-11-20 clone at 66b8c553 (1107-era recipe, tp4-ring default, 1048576 sizing).
- 06:30:26-06:31:48 restore attempt 2 from ~/nvmodels/spark-ds41f: plan == live, shape unchanged,
  rc 0, "cluster ready; memory guards are active on all nodes (+82.3s)". Startup memguard
  prelaunch -> steady handover logged on all four ranks.
- 06:31:57 identity verify (6-restore.txt): four nodes image sha256 b159c80f8a3a..., checkout
  5fce41e4b dirty 0, DEV_MODE unset, memguard active, exactly one container spark-ds41f per node,
  only container ids changed (expected). /v1/models 200.
- Cleanup: my /tmp/m215-* removed; no m215 containers on any node; hold released.

## Deviations
- D1 restore-checkout mistake (mine): steps 2/6 in the brief do not name a checkout path; I used
  `~/projects/spark-ds41f`. The head node's authoritative site checkout is `~/nvmodels/spark-ds41f`
  (the 5fce41e4bf66 the brief itself cites). Cost: ~2.5 min extra downtime, zero state change
  (fail-closed refusal, no --change-shape). Reproduce: run `cluster start --replace --apply` from
  ~/projects/spark-ds41f while live is 716800/copy31 -> same refusal.
- D2 A/B crash (candidate/image mismatch, not kit driver): the staged candidate's fp4 MoE kernel
  requests b_dtype float4_e2m1fn; the image's tilelang v0.1.16 SM120 gemm emitter only accepts
  e4m3/e5m2/e2m1 for that fused dtype. This is a compile-time dtype-contract failure, upstream of
  the A/B loop; no timing data, no gate results. Baseline side had already imported and prepared
  (selftest used the baseline path only). Reproduce: step 5 command as recorded in 5-ab.txt.
- D3 leftover debris not mine, left in place: /tmp/m215-restore (created 00:04 CST today, before
  this window) and /tmp/m215-st (created yesterday 21:42). Removal candidates for the owner.
- D4 baseline note: the brief's earlier claim "production checkout 5fce41e4bf66 dirty=0" refers to
  ~/nvmodels/spark-ds41f; `~/projects/spark-ds41f` (66b8c553, also dirty 0) is a different, older
  clone. Baseline captured both in 0-baseline.txt to disambiguate.

## Only-this-window answers
- Candidate vs image tilelang: prepare_weights passes (4.2 s vs baseline 10.3 s) but kernel
  compilation of the fp4/e2m1 gemm path is rejected by tilelang v0.1.16 on SM120. The M=2..15
  A/B question is still unanswered — it now blocks on a dtype-contract fix (pack to e4m3/e5m2
  storage or an emitter that accepts float4_e2m1fn), not on the driver.
