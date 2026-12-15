# Qualification of the 1214 weights on the production 1201 image (spark-eb1a): template

Status: prepared 2026-12-15; the window has not run. Every result table below is empty until the
window worker fills it from the receipts under `receipts/`; nothing here is a measurement yet.

## Purpose

DeepSeek-V4.1-Flash-1214 is on every node at `~/nvmodels/DeepSeek-V4.1-Flash-1214`. The question is
whether the production image `spark-ds41f:1201` (image id
`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`) serves it correctly and
steadily with no image change and no code change, and how its throughput and quality sit beside the
1017 weights production serves today. A pass qualifies 1214 on this stack; switching production to
it is another step with its own gate (`config/cluster.json` is not touched here).

## Design: the weights change, nothing else

This is a self-qualification of new weights, not an A/B of two builds. The arm
`tp4-switched-1214.json` overlays the production shape `tp4-switched-eb1a` of `config/cluster.json`
and adds one model entry (`set.models` merges, it does not replace: `scripts/recipe.py`
`overlay` calls `_merge`, and `_merge` recurses into dictionaries). Its `bin/spark render` differs
from the production render by one token, `/hub/DeepSeek-V4.1-Flash-1017` becoming
`/hub/DeepSeek-V4.1-Flash-1214` (`receipts/prep/arm/`). The site arm
`experiments/2026-11-29-site-on-main/tp4-switched.json` was not used: it renders `spark-ds41f:onmain-c77-1`,
an image the 2026-12-15 disk cleanup removed, and it carries no 8,192 prefill tier.

Because the weights change, the outputs change: the four recorded temperature-0 digests of 1017 are
not a reference. The determinism judge is internal to 1214: within one boot the two repeats of each
tool agree, and the second boot's six runs equal the first boot's one by one. Throughput is recorded
as 1214's own reference, with one hard line from the 1017 reference
(`manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`, label `1201-8192`): c8 and c16 output
tok/s may not fall more than 10 % below 208.12 and 274.94 (187.3 and 247.4). Quality (tool-eval-bench,
LongBench v2's 12-question pilot) is the first score of 1214 on this site, beside 1017's 92 and 9/12,
and is not a gate.

## The Engram trap and the two deletions

1017 and 1214 carry Engram tensors of the same shape and byte length. The reader
(`vllm/models/deepseek_v4_1/common/engram.py`, `open_disk_rows`) reuses a packed file that exists with
the expected number of bytes, whatever weights produced it. A start of 1214 over 1017's files, or
of 1017 over 1214's, would serve one version's weights with the other's tables and log nothing.
So `scripts/drop-engram-packed.py` runs on every node twice in the window: before the first 1214
start (1017's files) and before production 1017 returns (1214's files, done by `scripts/restore.sh`).
Each start that follows a deletion must log eight `Engram packed rows ... reused=False
written_bytes=<positive>` lines (two a node); 1214's second start, with no deletion, must log
`reused=True written_bytes=0` eight times. The script refuses while any container with the
`spark.cluster-config` label runs, refuses anything but regular files of the two expected names in
the one expected directory, and refuses a real path under the 1017 weights, the 1214 weights or
`~/dsv41-engram` (`tests/test_ds1214_drop_engram_packed.py`; `scripts/mutation_check.py` shows each
guard is under test).

## Files

| | |
| --- | --- |
| `tp4-switched-1214.json` | the arm |
| `window-brief.md` | the window's task for a one-off worker (ten steps, timetable, pre-authorised deviations) |
| `scripts/drop-engram-packed.py` | removes one node's packed Engram files, with the guards above |
| `scripts/restore.sh` | re-entrant restoration of production 1017: stop, checkouts back, move failed-start logs out, delete, start, verify |
| `scripts/restore_sim.sh` | offline simulation of `restore.sh` over seven entry states |
| `scripts/det_compare.py` | the determinism judge over the six runs of one or two boots |
| `scripts/suite_lines.py` | a `release-eb1a` run against the 1017 reference with the hard line |
| `scripts/brief_check.py` | offline check of the brief: `bash -n`, stdin discipline, verbatim commands, the stop gate's three refusals |
| `scripts/mutation_check.py` | mutation check of the drop script's guards |
| `receipts/` | one directory a step, each with what the window worker puts there; `receipts/prep/` is the preparation's own evidence |

## Results (filled by the window worker)

### Startup and Engram

| | value |
| --- | --- |
| First 1214 start: `cluster start` rc, API ready at | |
| Containers created this start (four nodes) | |
| Command line names `DeepSeek-V4.1-Flash-1214` (four nodes) | |
| `Engram packed rows`: `reused=False` lines / `written_bytes>0` / `reused=True` | / / |
| `pack_s` (eight values) | |
| Second 1214 start: `reused=True` lines / `written_bytes=0` / `reused=False` | / / |
| 1017 restored: `reused=False` lines / `pack_s` | / |

### Determinism (six runs a boot)

| run | boot 1 `identical` | boot 1 digests (12 hex) | boot 2 `identical` | boot 2 digests | equal |
| --- | --- | --- | --- | --- | --- |
| lp1 | | | | | |
| lp2 | | | | | |
| txt1 | | | | | |
| txt2 | | | | | |
| r6g_lp | | | | | |
| r6g_txt | | | | | |

Within boot 1: lp1 = lp2, txt1 = txt2. Within boot 2: the same. Across the boots: six of six.

### release-eb1a against the 1017 reference (output tok/s; hard line c8 187.3, c16 247.4)

| step | 1017 reference | 1214 boot 1 | change | 1214 boot 2 | change | hard line |
| --- | --- | --- | --- | --- | --- | --- |
| c8 | 208.12 | | | | | |
| c16 | 274.94 | | | | | |
| poisson | 180.28 | | | | | |
| grid, stall-3/11/15, prefill | from `scripts/sonar_table.py` | | | | | |

Rows a thermal halt left unmeasured are written as unmeasured; they are not rerun.

### Quality

| | 1017 (2026-12-01) | 1214 |
| --- | --- | --- |
| tool-eval-bench (104 scenarios) | 92 | |
| LongBench v2 pilot (12) | 9/12 | |
| harness identity (version, `selection.json` sha256) | `3.0.1.dev10+g1cd7309e5`, `6b5f2108…15b2` | |
| Evidence of parallel tool calls parsed | | |

### How to read

A run without quality scores (harness absent, or its identity not the recorded one) covers
startup, determinism and throughput; it says nothing about answer correctness or about the
parsing of parallel tool calls. The suite rows other than c8 and c16 are a reference for later
runs of 1214, not a verdict. Determinism equal across two boots on one day does not rule out a
difference on another day or another image. A quality score beside 1017's is one trial of each
bench (104 and 12 items), read with that sample size in mind.

## What these results cannot show

- That 1214 is right for production: switching `config/cluster.json` to it is a separate decision.
- Image-grounded grounding control tokens (1214's eight visual locating tokens, ids 129271 to
  129278): this stack's parser and encoder do not handle them; not tested here, not fixed here.
- Anything about the upstream 1214 recipe (its `cache/ds41_engram/…-<digest>.packed` layout): this
  arm uses the 1201 image's own `engram-264-v1` directory.
- Long-context behaviour beyond what `release-eb1a` and the LongBench pilot exercise.

## Rollback

`scripts/restore.sh` (run on the head node from `~/rt1215/`, outside the checkout) stops whatever
runs, checks every node out at
`3b6d4727775487669019d6c3d74c008cd61b75c0`, deletes 1214's packed Engram files, starts
`config/cluster.json` with `cluster start --apply --replace`, checks eight `reused=False` lines and
verifies image, binds, command line, `/health`, `/v1/models` and `doctor --live`. It is re-entrant:
interrupted, it is run again. If that start fails, the window's rollback is the 1129 line
(`dcebc4d5bcc8004636b488cc7339afe180eaf484`, image `spark-ds41f:1129`, still on the nodes), then
report. Nothing in the window changes the image, the patches or `config/cluster.json`, so the
repository needs no rollback: the nodes simply return to `3b6d47277`.
