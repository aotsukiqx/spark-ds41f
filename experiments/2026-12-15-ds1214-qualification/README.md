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
| `tp4-switched-1214-dev.json` | the dev arm (the arm plus `VLLM_SERVER_DEV_MODE=1`), for `release-eb1a`'s engine grid and the second window |
| `window-brief.md` | the first window's task for a one-off worker (ten steps, timetable, pre-authorised deviations) |
| `suites-window-brief.md` | the second window's task: `single-stream` and `sampled` on the dev arm, then restore |
| `scripts/drop-engram-packed.py` | removes one node's packed Engram files, with the guards above |
| `scripts/restore.sh` | re-entrant restoration of production 1017: stop, checkouts back, move failed-start logs out, delete, start, verify |
| `scripts/restore_sim.sh` | offline simulation of `restore.sh` over ten entry states (`RESTORE_SCRIPT` names a copy under test) |
| `scripts/det_compare.py` | the determinism judge over the six runs of one or two boots |
| `scripts/suite_lines.py` | a `release-eb1a`, `single-stream` or `sampled` run against its 1201 record, with the hard lines |
| `scripts/brief_check.py` | offline check of both briefs: `bash -n`, stdin discipline, verbatim commands, the stop gate, the relay, the second brief's 4.1 and 4.2b bodies, the timetable, the hard-line numbers against the 1201 records |
| `scripts/mutation_check.py` | mutation check of the drop script's guards |
| `scripts/suites_mutation_check.py` | ten mutations of the second brief and of `restore.sh`, each shown to fail its check |
| `receipts/` | one directory a step, each with what the window worker puts there; `receipts/prep/` is the preparation's own evidence |

## The second window: single-stream and sampled

Status: kit prepared 2026-12-15; the window has not run. Its task for a one-off worker is
`suites-window-brief.md`, self-contained like the first one. Owner's choice of 2026-12-15: record the
two missing suites before any switch.

**What it runs.** Same image (`spark-ds41f:1201`), same 1214 weights, dev arm
`tp4-switched-1214-dev.json` (commit `7a20e793d`: the production-shape arm plus
`VLLM_SERVER_DEV_MODE=1`). Ruling of 15:04: window 1's `release-eb1a` runs and both suites here are
measured on the dev arm, as 1201's three records were. Sequence: read-only pre-check (with an archive
of window 1's receipts on the head node) → hold and stop → relay → delete 1017's `.packed` → start
1214 (Engram repacks; 4.2b checks the dev variable on all four containers) → `single-stream` →
`sampled` → restore production 1017 (the restore script deletes 1214's eight `.packed`, 1017 repacks) →
close out and fetch the evidence. No `release-eb1a`, no determinism, no quality, no harness.

**Reused from window 1** (each compared by `scripts/brief_check.py` with `window-brief.md` at
`cf8984402`): byte for byte the 1.2 aliases block, the 1.3 Engram-hash block, 2.1, 2.3, 3.1
(`relay_bundle`), 3.2 (distribution), 5.1 (the restore line) and the 5.2 hold block; the 1.3 pre-check
block by one line (its read-only `ls -ld` of the Engram directory without `sudo -n`) and 2.2 by its
`if pgrep` branch only (a hold carried over from the previous window gets its holder, rule and note
rewritten, `since` kept, no second heartbeat; the rule is the hold text's own); plain blocks
without their local `| tee` (the Mac's receipts move to `~/rt1215w2/`). `drop-engram-packed.py`
(sha256 `46cb482a…b7e6`) and `restore.sh` (`ef3c2f63…8726`) are the blobs of `cf8984402`, and the 1.4
pack function refuses a relay tip whose copies differ.

**Changed: 4.1's closing check.** Window 1's line `if grep -L '^rc=0$' ~/rt1215/drop-1017.*.txt; then
echo "ABORT …"; exit 3; fi` aborts when all four nodes succeed: GNU grep 3.11's `-L` lists no file yet
exits 0 (BSD grep on the Mac does the same); the owner reproduced it on the head node (item 100,
comment e831). The second brief counts the `rc=0` lines (`ZERO=$(cat … | grep -c '^rc=0$')`, then
`[ "$ZERO" = 4 ] || { …; exit 3; }`): only grep's printed count and a string compare. Safety is the
same, since the drop script exits 0 only when the directory holds no `*.packed`. It passed the first
kit because `brief_check.py` never executed that line; now check 8 runs the body (four nodes at 0 →
`drop-1017 ok`; one node at 2 or 3, unreachable, an empty file, or no files → `ABORT`, exit 3), check
5 pins the difference to that one line, to the list-mode step and to the hash gate, and check 6 refuses any
`grep -L` or `-l` whose exit status is judged. The 4.2 boot block differs from window 1's by its one `ARM=` line (the
dev arm).

**4.1 lists first** (the coordinator's ruling of 2026-12-15): before the `--apply` loop the body runs
`drop-engram-packed.py --home /home/colin` on each node in list mode, without `--apply` and without
sudo (the command window 1's worker ran; without sudo the script has no `SUDO_USER`, so the home
directory comes from `--home`), writes `list-1017.<node>.txt` and goes on only when all four end
with `rc=0`;
check 5 pins the inserted lines and refuses `--apply` or `sudo` in its call, and check 8 shows that a
failing list call aborts before any `--apply` call. A hash gate follows the `rc=0` gate (the coordinator's
ruling of 2026-12-15): for each node, the 64-hex hashes anywhere in its `engram-before.<node>.txt` and
the `sha256=` prefixes in its `list-1017.<node>.txt` are each cut to 16 digits and sorted, and the two
sorted lists must be equal, with exactly two entries a side and one `candidates=2` line; otherwise
`ABORT: list mode: <node> packed files differ from engram-before`, exit 3. Check 5 pins its six lines
(no `--apply`, no `sudo`), and check 8 passes four real-shaped pairs and stops eight changed inputs at
the hash gate, naming the node, and two more at the `rc=0` gate, each before any `--apply` call.

**New.** The archive block (window 1's receipts on the head node move to `~/rt1215/prev-<time>/`,
nothing deleted; `hb.log` stays, a running `hold.py` writes to it). The two suite blocks: the commands
and every parameter are those of `experiments/2026-12-01-sched-yield-qual/receipts/scripts/suites.sh`
lines 39–40 (`--allow-mismatch --cool-below 60 --cool-timeout 900`; the timeout is the record's own),
with only the arm path, the label `1214-b3`, the output directory and the `--compare` reference (the
previous release 1201's record instead of 1129's) changed. 5.3 fetches the evidence read-only. The pack
function gains two guards (a descendant of `7a20e793d`; the dev arm file's sha256) and prints three
commit counts instead of pinning one. `scripts/suite_lines.py` reads `suite.name` and knows the three
suites (hard lines below). `scripts/restore_sim.sh` gained `one-node-drop-fails`,
`one-node-verify-fails` and `start-fails`. `scripts/brief_check.py --suites` checks the second brief
(16 checks) beside the first (its 79 unchanged); `scripts/suites_mutation_check.py` shows ten
mutations each failing its check (`receipts/prep/f-suites/`).

**Hard lines**, the rule of window 1's release suite (10 % below the 1201 record on 1017):
single-stream c1 86.75 → 78.1 tok/s; sampled c16 269.66 → 242.7, c8 204.86 → 184.4, c1 84.46 →
76.0 tok/s. `lines rc=1` at 4.3 means 4.4 is not run; both go on to restore. `brief_check.py` checks
these eight figures against the three 1201 records' `summary.output_tps.mean` (two decimals; its 90 % to
one decimal, ROUND_HALF_UP), here, in the brief's two sentences and in `suite_lines.py`.

**Timetable**: 48 minutes expected, hard line `T+120` by default (`WINDOW_HARD_MIN`). Rows 1 to 4.2
come from window 1's measurements (start 06:33:03Z, hash block done 06:36:16Z; hold 3 s, stop 11 s;
relay 34 s; API ready +117.6 s with the repack). For 4.1 (the drop), the coordinator's ruling of 2026-12-15: expected 3 minutes = the previous 2 + 1; the extra minute covers the drop script's list mode (window 1, about 25 s, head node 06:39:52Z) and the hash gate (milliseconds).
4.3 and 4.4 come from the 1201 records (6 min 01 s; 21 min 45 s), 5.1 from window 1's restore
(measured 4 min 37 s, 09:46:52Z to 09:51:29Z; expected 6 minutes), 5.2 is 12-13's minute for the
hold refresh and tables plus an unmeasured fetch. Skip rule (the coordinator's ruling of 2026-12-15):
4.3 runs from `left >= 76` and also from 30 to 61, where 4.4 is skipped and only 4.3 runs; 4.4 from
`left >= 61`.

**Suite digests**: single-stream `7c59b27e8503a6be…` and sampled `ab647d3850241f3f…` on the window
checkout equal the two 1201 records' `suite_sha256` (computed by 集群研发 at 15:13 on 2026-12-15; not
recomputed here), so `--compare` will not be refused for the digest.

**Still open**: both suites' duration on 1214; the dev-arm boot's duration (not measured yet); the
list-mode receipts stay on the head node (5.3 does not fetch them); window 1's receipts on the head
node are archived by 1.3, not fetched.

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
