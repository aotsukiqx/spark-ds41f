# Switch window to the release `spark-ds41f-1214-copy31`: the copy31 image with its seven switches in the production shape (item 101, offline preparation)

The release `spark-ds41f-1214-copy31` (`releases/spark-ds41f-1214-copy31/`, baseline
`manifests/baselines/2026-12-16-spark-ds41f-1214-copy31.json`) promotes what the candidate window of 2026-12-15/16 measured
as Arm 1: the image `spark-ds41f:copy31-image-1` (vLLM 0875 + 0876, `experiments/2026-12-16-copy31-image/`) with the seven
copy31 switches on, on the 1214 weights. This directory is the kit of the window that switches production to it: the brief,
its offline checker, the boot scripts and the static-reference throughput gate. Nothing here has run on a node.

## What is in the directory

| File | What it is |
| --- | --- |
| `window-brief.md` | The one-shot worker's brief. The candidate brief's hold, read-only precheck, stop gate, relay, restore and verification blocks are reused byte for byte after substitutions the checker pins (the receipt directory `~/rt1216sw/`, the bundle and ref names `copy31-release`, the texts this window changes). Model line: `--agent omp --model zhipu-coding-plan/glm-5.4 --effort high`. |
| `tp4-switched.json` | The release's production shape, tp4-switched-eb1a of its frozen recipe, without dev mode. The baseline's `qualified_arms` names it. The arm the candidate window measured was the sealed `tp4-switched-arm1-dev.json`, the same image and switches with `VLLM_SERVER_DEV_MODE=1` for the engine grid. |
| `tp4-switched-dev.json` | The production shape (`config/cluster.json`, tp4-switched-eb1a) with `VLLM_SERVER_DEV_MODE=1` only: the window's suites run from it. The sealed dev arm cannot start after the promotion (its lock names the 1214 baseline; `cluster start`'s doctor refuses), and the sealed `boot-gate.sh` requires dev mode, so neither is reused. |
| `scripts/boot-arm.sh`, `scripts/boot-gate.sh` | The candidate window's pair with one more parameter, the expected `VLLM_SERVER_DEV_MODE=1` lines per node (0 for the production shape, 1 for the dev arm). Engram reuse 8/8/0/0, the 1214 model path, the image tag with one id, the profile label and seven switch lines are checked as before. |
| `scripts/ref_gate.py` | The throughput gate: one boot's release-eb1a run against the recorded 1214 reference (`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched`) through Sonar's `compare_results`, the bounds read from the sealed `arm_gate.py` (`band`, `DECODE`, `prefill_band`), judged on the single pair. `arm_gate.py release` itself wants four run directories (two control boots, two arm boots), which this window does not have. |
| `scripts/brief_check.py` | The offline checker (below). |

## The window

1. Read-only precheck (production is 1214 on `spark-ds41f:1201`, nodes at `ce61e3135`), pack the window commit into a bundle
   before the stop; hold; drain-to-zero then stop; relay `WINDOW_SHA` to the four nodes by bundle.
2. Image gate: the four nodes carry `spark-ds41f:copy31-image-1` with one image id, the qualified build's
   `sha256:b159c80f…`, and the vLLM tree label `a3fc638f…`. No build, no release tests (the candidate window ran them on this
   digest), no `.packed` file deleted.
3. **Hard gate 1, determinism**: the production shape (no dev mode) booted twice, six runs each; `det_compare.py` over the
   two boots, rc 0. Record only: `det_record.py` against the 12-15 record (a mismatch is reported, not stopped on).
4. **Hard gate 2, throughput**: the dev arm booted once; release-eb1a against the 1214 record: c16 and c8 paired decode at
   or above -1.00 %, poisson at or above 0.00 %, prefill within +-2 % (`PASS`; `STOP` holds for a ruling; `FAIL` restores).
5. Records only: single-stream once (the release's third reference record; a later commit copies it into
   `manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream/`), sampled once.
6. Boot the production shape again (the suites leave the dev arm serving) and verify the four nodes against `WINDOW_SHA`, the
   copy31 image tag and id, dev 0, seven switch lines, Engram 8/8/0/0, health and `doctor --live`.
7. Close-out: the hold is removed on the owner's ruling, **the heartbeat `hold.py` stopped first, then `~/spark-hold.json`
   deleted**; the four-node verification of step 6 is not skipped.

Any failed gate, a failed boot gate or a timeout goes to the brief's section 8: restore `PROD_SHA` with `spark-ds41f:1201`
on the 1214 weights (the candidate brief's restore and verification blocks, reused), then close out the same way. No sudo by
design.

The timetable is 125 minutes for everything (each row cites the candidate window's measurement or the 12-15 windows', or
an estimate); the default hard line is `WINDOW_HARD_MIN=200`, a dispatch variable. With the default, `single-stream` falls
to the skip rule (`left` 113 at its start against 122 needed); at 215 all three suites run.

## The checker

`python3 experiments/2026-12-16-copy31-release/scripts/brief_check.py` (a refusing `ssh`, `scp`, `sftp` and `rsync` first on
`PATH`; nothing reaches a node): the static checks of the candidate brief's checker adapted (determinism commands twice,
the three r6g flags on both `token_determinism_text.py` lines and no `sonar_determinism.py` line, sudo command lines 0,
three `--apply` lines, every receipt named in section 12, no `HOLD_END`), the byte identity of every reused block, the stop
gate and the boot gate in simulation (the repack direction of 12-15 among the rejected inputs), `pack_window_commit` and
`relay_bundle` against a placeholder fork, the two gate bodies with a stand-in `python3`, `ref_gate.py` on the suite records
in this repository and on a table of changes, the close-out order, the switch verification's place, the timetable, and the
facts (frozen files against `site/on-main`, the recipe's differences from 1214, the two arms' renders and doctor).

## Only the window can verify

Cross-boot determinism of the production shape with the switches on (the candidate window ran it on Arm 1's first boot
only); the production shape without dev mode booting at all; the single-stream figure; the same-day re-test against the
1214 record; and whether temperature-0 outputs still equal the 12-15 record on the production shape.
