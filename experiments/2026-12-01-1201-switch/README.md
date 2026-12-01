# spark-ds41f-1201 at the 8,192 tier into production on spark-eb1a (2026-12-01)

The owner's decision: promote `spark-ds41f:1201` at the 8,192 prefill chunk tier. The reference had to be a
`release-eb1a` run at that tier first, then the switch. This directory is the receipt of both; the measurements
and their tables are in [the qualification record](../2026-12-01-sched-yield-qual/README.md#the-8192-reference)
(section "The 8,192 reference"). Holder of the window throughout: "大都督 (Orca bot, on the owner's behalf) via
worker ctx_d41c6ce4412a"; scripts and raw outputs under `~/rt1201c/` on the head, copied to `receipts/`.

## Stage 1: the 8,192 reference (`receipts/0-stop.log.txt` to `receipts/3-stop-arm.log.txt`, `receipts/tables/`)

| step | UTC | rc |
|---|---|---:|
| hold taken over (holder, rule, note, current rewritten; heartbeat every 60 s by `hold.py`) | 09:47:48 | 0 |
| `vllm:num_requests_running == 0`, no `sonar`/`bin/spark` process; `config/cluster.json cluster stop --apply --parallel` | 09:48 | 0 |
| bundle `dcebc4d5b..site/on-main` relayed, four nodes detached at `e1e7618ac`, `dirty=0` | 09:49 | 0 |
| `tp4-switched-dev-8192.json cluster start --replace --apply --unqualified-shape` (`boot.sh`); API ready +78.6 s | 09:49:48-09:50:40 | 0 |
| `bench --suite release-eb1a --compare none --allow-mismatch --cool-below 60 --label 1201-8192` (`bench.sh`) | 09:51:14-10:36:57 | 0 |
| `tables.sh`: `tables/vs-4096.txt`, `tables/vs-1129.txt` (`sonar_table.py`, one boot against a record) | 10:40 | 0 |
| the arm stopped (`cluster stop --apply --parallel` with the arm's config); production stayed down | 10:45 | 0 |

Boot checks (`receipts/1-start.log.txt`, `receipts/1-boot-8192-verify.txt`): every node's container image
`sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f` (`spark-ds41f:1201`),
`SPARK_DS41F_PREFILL_CHUNK_TIER=8192` and `VLLM_SERVER_DEV_MODE=1` in every container's environment, the
head's log line `prefill chunks beside decode streams: 8192-token tier below 512K on the 2048-token grid, 2048
from 512K (SPARK_DS41F_PREFILL_CHUNK_TIER=8192, ...)`, binds `/hub:ro` and `/cache:rw`. The three workers'
`docker logs` carry no scheduler line at all on this site (the engine core's line is on the head), so the tier
is proven on them by the environment only. Every step exit 0, `failed: []`, suite digest `4dd968266ceb`.

Verdict, against the 11-29 record (`manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched`, its repeat boot
as the reference repeat): the `worse` rows are the three stall steps' prefill under decode (`-11.9` / `-15.4` /
`-18.1 %`, the designed cost) and, by the table's letter, two engine grid rows (`decode 8x24` at 64K and 256K,
`+0.13%` ±0.11% each); the grid's mean `-0.07%` ±0.10% `same`, `c16 +4.08%` `better` (the day: `+0.13%`
`same` against the 4,096 record), `c8`, `poisson` and the solo prefill points `same`, every stall decode wait
and p90 `better` (`-39` to `-44 %`). Against the 4,096 record the same closed-loop rows are `same` and the two
grid rows `same`. Asked; the coordinator accepted the two grid rows as the day's drift (below the record's own
0.29-0.37 % repeat floor) and merged PR #5.

The branch update is commit `81b3526aa2` on `aotsukiqx/promote-1201` (rebased by the merge into `3b6d47277`,
same tree): the reference's release files, a "The 8,192 reference" section, the baseline manifest,
`docs/current-state.md` and `TODO.md`.

## Stage 2: the switch (`receipts/4-start-prod.log.txt` to `receipts/7-hold-closed.txt`)

| step | UTC | rc |
|---|---|---:|
| `git fetch fork site/on-main` -> `3b6d4727775487669019d6c3d74c008cd61b75c0`; `config/cluster.json` there: `promoted_baseline` `2026-12-01-spark-ds41f-1201`, image `spark-ds41f:1201`, `SPARK_DS41F_PREFILL_CHUNK_TIER=8192` in the eb1a shape | 10:49 | 0 |
| bundle `e1e7618ac..site/on-main` relayed; four nodes detached at `3b6d47277`, `dirty=0` | 10:49 | 0 |
| `config/cluster.json cluster start --apply --replace` (`boot2.sh`); `cluster ready; memory guards are active on all nodes (+78.6s)` | 10:49:23-10:50:42 | 0 |
| `verify.sh` -> `receipts/5-verify.txt` | 10:51 | 0 |
| `docker rmi spark-ds41f:sched-yield-1` on the four nodes (`cleanup.sh` -> `receipts/6-cleanup.txt`); `spark-ds41f:1129`, `onmain-c77-1`, `1201` and `sched-yield-2` kept | 10:51 | 0 |
| no `sonar`, `bin/spark`, memwatch or hold process on any node | 10:51 | - |
| `~/spark-hold.json` moved to `~/spark-hold.20261201.closed.json` (the owner asked for the window to close) | 10:52 | 0 |

Verification after the start (`receipts/5-verify.txt`), all four nodes: `docker inspect` image
`spark-ds41f:1201` = `sha256:c289f4feda3f…5758f`, environment `SPARK_DS41F_PREFILL_CHUNK_TIER=8192` (no
`VLLM_SERVER_DEV_MODE`), two binds only (`/home/colin/nvmodels:/hub:ro`, `<checkout>/cache:/cache:rw`),
`docker ps` `spark-ds41f spark-ds41f:1201`; the head's log has the `8192-token tier` line (10:50:40 UTC);
`/health` 200; `/v1/models` 200 listing `deepseek-v4.1-flash` (`max_model_len` 716800);
`bin/spark --cluster-config config/cluster.json doctor --live`: `configuration OK; live cluster matches with 6
warnings` (the site's six recommendations: 64k kernel, memory saver, wifi off, fan control, desktop services,
weight-shard defragmentation), rc 0. Rollback: `site/on-main` at `dcebc4d5b` with `spark-ds41f:1129`, which
stays on every node.

## Deviations

- One boot for the reference (the dispatch's estimate was one run): `sonar_table.py` prints no verdict block
  without a repeat; each row is one pair with its own ±95 %.
- The 4,096 record is not on the nodes' commit `e1e7618ac`, so for `tables/vs-4096.txt` its eleven files were
  copied to the head's `results/private/suites/1201-4096-record/` (git-ignored; removed afterwards, the
  checkout stayed clean).
- `cluster stop` rc 0 and the bench rc 0 are from the logs; `cluster stop` prints the site's `nvidia-drm fbdev`
  and missing-kernel-package WARN lines as on every other start here.
- The hold's heartbeat loop (`hold.py` every 60 s) outlived the bench by a few minutes and was let to run
  out; no process named `hold.py` remained at the cleanup check.
