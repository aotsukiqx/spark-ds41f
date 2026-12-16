# Candidate image `spark-ds41f:copy31-image-1`: vLLM 0875 + 0876 in the stack, default off (item 101, offline preparation)

The 12-13 screening (`experiments/2026-12-13-copy31-dead-rows-starvation/`) mounted two patched Python files over the
1201 image and found the candidate validated, default-off, "rides with the next image build" (owner, 2026-12-13). This
experiment is that build's kit: the lock, the arms, the window brief and the gate scripts, prepared offline on
`site/on-main` @ `9f1eadec4`. Nothing here has run on a node.

## What is in the directory

| File | What it is |
| --- | --- |
| `upstreams.lock.json` | The 1214 release's lock with the vLLM series of the candidate. Against `releases/spark-ds41f-1214/upstreams.lock.json` exactly seven places differ: `sources.vllm` `patch_series`, `patch_count` (748), `patch_head` (`27b970e7f23ab3f58664beac5a33866b92ccd416`), `expected_tree` (`a3fc638f0867c49f88a97484b66815d8f4b75126`), and the three metadata lines `captured_at`, `source_manifest`, `updated_at`. `generated_from_baseline` stays `2026-12-15-spark-ds41f-1214` on purpose: the arms extend `config/cluster.json` (which promotes 1214) and `cluster start` runs the doctor, which refuses a lock that names another baseline (`cluster and upstream locks name different baselines`, reproduced offline with 12-13's value `2026-12-01-spark-ds41f-1201`). |
| `source.json` | 12-13's source manifest with this experiment's series, `candidate` and `base`. Its vLLM fingerprint is the one `build.patchset_sha256` computes for the series and equals the 12-13 record's (`f47428087df60be8…`): the series and the two patches are byte-identical copies. |
| `vllm/series`, `vllm/0875-…patch`, `vllm/0876-…patch` | The series of 12-13 (`include ../../2026-11-30-sched-yield/vllm/series` plus the two patches) and the two patches, copied byte for byte (sha256 `f0583045…`, `bd175443…`). |
| `tp4-switched.json` | The candidate arm: `config/cluster.json` + shape `tp4-switched-eb1a`, image `spark-ds41f:copy31-image-1`, `expected_labels` tree `a3fc638f…`, this lock. |
| `tp4-switched-arm0-dev.json` | Arm 0: the candidate arm plus `VLLM_SERVER_DEV_MODE=1`. Its render differs from the same-day control's (`experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json`) in the image name only. |
| `tp4-switched-arm1-dev.json` | Arm 1: Arm 0 plus the seven #1361 variables (the values of 12-13's `screen-1201-arm1-dev.json`). Its render differs from Arm 0's in those seven variables only. |
| `config/release-tests.json` (repository root) | 0875 adds `tests/v1/spec_decode/test_concave_copy31_marginal_tau.py`; it is classified `gate` (the ten other `spec_decode` files are), so `release_tests.py check` passes: `235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems`, and the gate has 175 files. |
| `c1-tool-proxy/suite.json`, `c1-tool-proxy/prompts.jsonl` | The proxy workload for the upstream `c1_edit` column (below). |
| `scripts/` | The gates and helpers the brief calls, and `brief_check.py`, the offline checker of the brief. |
| `window-brief.md` | The window brief (12 sections, 52 sh blocks): preflight, hold and stop, relay, build, image gate, release-test gate, three arms with two boots each, restore, timetable. No sudo. |

## Verified offline (this Mac, 2026-12-16)

- `build prepare --lock` on the candidate arm: the lock step found nothing to rewrite (the lock, the manifest and the
  arms are already canonical); the full prepare that follows it stopped at GitHub (this Mac could not resolve
  `github.com` between 22:04Z and 22:14Z on 2026-12-15, then got TLS resets).
- `build prepare --only vllm` (no `--lock`), base fetched from `https://github.com/local-inference-lab/vllm.git` at
  22:39Z: `.work/build/vllm-19f2c20ed4d6-69cd9941/src/vllm`, `vllm: prepared 27b970e7f23a (tree a3fc638f0867)`, 748
  commits over the base `19f2c20ed4d6`, clean, `git diff --check` rc 0. The same head and tree came out of the hand
  run made an hour earlier with `prepare_project`'s own steps (`git am --committer-date-is-author-date`, the build's
  committer identity) from a local checkout of the base, while GitHub was unreachable: `patch_head` is reproducible.
- On a worktree at the 1214 lock's patch head `18dafa86d8898e07b1914d1aa62722190d0f4f53` (tree `e57e1f2f493750a1765c3f2cb705e49ae766ddac`):
  `git apply --check` of 0875 rc 0; of 0876 rc 0, alone and after 0875; 1214 tree + both patches is byte-identical to the
  candidate tree for both source files.
- 12-13's `screen/speculative.py` and `screen/adaptive_verification.py` are byte-identical (`cmp`) to the patched tree's
  `vllm/config/speculative.py` and `vllm/v1/worker/gpu/spec_decode/adaptive_verification.py`.
- `bin/spark doctor` (offline, with the site's node map): candidate arm and Arm 0 `configuration OK`; Arm 1 OK with the
  seven expected `qualified config drift` warnings.
- Renders: Arm 0 against the control differs in the image name only; Arm 1 against Arm 0 in the seven switch
  variables (each with `--env`) only.
- `scripts/brief_check.py`: every check passed (227), including the stop gate, the boot gate (the Engram numbers flipped:
  `reused_true=8 written_positive=0 reused_false=0`), the relay against a placeholder remote, and the gate scripts on
  real-format lines (the 12-15 determinism receipts, the 1214 suite receipts, the 174-line release-test baseline).

## The gates, and what they mean

1. **Arm 0's determinism** (`scripts/det_record.py`): two boots, six runs each, `det_compare.py` rc 0, and the twelve
   hash lines equal to the 1214 qualification's record (`experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt`)
   in all eight fields. The control and Arm 1 (first boot) are compared with the same record (`--one`).
2. **Arm 1 against the same-day control** (`scripts/arm_gate.py release`, release-eb1a, two boots each): c16 and c8
   `decode tok/s, paired` at or above -1.00 % (stop from -2.00 % up to it, fail below); poisson `decode tok/s, paired`
   at or above 0.00 % (stop from -1.50 % up to it, fail below); prefill at each of three sizes within -2.00 % .. +2.00 %
   (stop between -3.00 % and -2.00 % or above +2.00 %, fail below -3.00 %).
3. **The c1 tool-call proxy** (`scripts/arm_gate.py proxy`): Arm 0 against the control within ±2.00 % (mean of two runs
   each), else stop and report; Arm 1 minus Arm 0 is reported with no line.
4. **The release-test gate** (`scripts/rt_bundles.py`, `scripts/rt_run.sh`, `scripts/rt_count.sh`, `scripts/rt_collect.py`):
   175 gate files in 18 bundles on four nodes against the 1201 baseline of 174 files, every file ok, counts equal except
   the two files the series touches (`test_adaptive_verification.py`, which 0876 changes; `test_copy_draft_bitmask_rows.py`,
   which reads the copy-draft configuration 0875 changes).

## c1_copy_edit: the proxy, and what it is not

The upstream record (`git show 0e9623b89:experiments/2026-12-04-concave-copy31-marginal-tau/README.md`) has only the
results: line 30, `stock-1126`, column `c1_edit` is `256.6`; line 41, `2-Boot Mean`, `c1_edit` is `+34.4%`. It names its
evaluator as `speed_suite.py`, and that script is in no tree (neither the record's nor upstream `main` @ `759419e964`).
The definition is not being requested: **the owner ruled on 2026-12-16 not to**, the reason recorded being that the proxy
workload's conclusion is enough for this site.

So this window measures a proxy and answers one question with it: on the same proxy workload, how far Arm 1 (all seven
switches on) is from Arm 0 (all off). Three arms, two runs each; every run's value is reported, not only the mean. Arm 0
must sit within ±2 % of the control, or the Arm 1 difference cannot be attributed to the switches.

**The proxy is not the upstream `c1_edit`, and its tok/s are not comparable with `+34.4%`.** It is
`c1-tool-proxy/suite.json`: one stream over 64 tool-call-shaped edit prompts (`c1-tool-proxy/prompts.jsonl`, written
deterministically by `scripts/make_c1_tool_prompts.py`: a file of about 500 words with six misspelled words, answered by
one JSON `apply_edit` call whose `new_text` carries the whole corrected file), greedy, thinking off, natural length with
a 4,096-token cap, 60 s warm-up and 300 s measured. The requests carry no `tools`: the call is written as text, because
Sonar's stream accounting counts a chunk as output only when it carries text or token ids, which is not verified for
`tool_calls` deltas and cannot be verified without a server.

## What can only be verified in the window

- The build on the head (`prepare --lock` with GitHub reachable from the node, `image --apply`, `distribute --apply`) and
  the image label `local.spark-ds41f.vllm.tree` = `a3fc638f…` on four nodes with one image id.
- The 175 release-test files in the image (the triage and the bundle split are checked offline; the outcomes are not).
- Every boot's `reused=True` × 8 with `written_bytes=0` (the weights do not change; `reused=False` means something moved).
- The determinism record on this image, Arm 1's numbers against the same-day control, the proxy's numbers.
- That the proxy's requests complete as intended (a JSON tool call of roughly the file's length): the prompt set was
  never sent to a server.
- `sonar_table.py` and `arm_gate.py` need Sonar's checkout on the head; it is there from earlier windows.
