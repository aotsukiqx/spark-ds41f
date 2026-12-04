# Window report: the low-G down probe, 2026-12-04 (spark-eb1a, head only)

Outcome: **stopped on stop condition 1 after the first run (28.3 s); nothing measured.** Run 1
exited 1: its first `bits` line is `"differs_at": [0, 1, 2]` and the script then crashed with
`KeyError: 'read_us'` in the subtraction branch of `derived()`. Production is back on
`spark-ds41f:1201` from `config/cluster.json`, four nodes at `3b6d47277`, verified.

- Worker dispatch `ctx_58a4fd079b78`, task `task_323ec7361b1d`. Hold holder: "大都督 (Orca bot, on
  the owner's behalf) via worker ctx_58a4fd079b78".
- Bundle: `aotsukiqx/lowg-down-probe` at `89b8473f4` (fork tip equals the local branch), base
  `3b6d47277`. The head ran exactly the bundle's files: `verdict.json`'s `inputs_sha256` equal the
  local `candidate.json`, `judge.py`, `lowg_down.py`.
- Receipts: this directory (copies of the Mac's `~/rt1204/` and the head's `~/rt1204/`). Not committed.

## Timeline (UTC)

| Step | Start | End | rc | Receipt |
| --- | --- | --- | --- | --- |
| 1 precheck (first T+0) | 13:10:22 | 13:10:24 | 0, one item open | `1-precheck.txt`, `1b-metrics-raw.txt` |
| question to the coordinator (msg_4223262740c9) | 13:13:21 | ruling msg_a83ad9e9b95d before 13:14:20 | | |
| 2.2 hold written, T+0 rebased | 13:14:20 | | | `2-hold.txt` |
| 2.3 idle, three readings | 13:14:22 | 13:14:38 | all 0.0 | `2-idle.txt` |
| 2.3 `cluster stop --apply --parallel` | 13:14:52 | 13:15:00 | 0 | `2-stop.txt` |
| 2.3 four nodes `containers=0 apps=0` | 13:15:42 | | | `2-stop.txt` |
| 3 relay, head detached at `89b8473f4 dirty=0` | 13:15:44 | 13:15:46 | bundle okay | `3-relay.txt` |
| 4.1 dry-run | 13:15:46 | 13:15:46 | 0 | `4-dry-run.txt` |
| 4.2 run 1 | 13:16:15 | 13:16:43 | **1** | `4-run1.txt`, `run1/` |
| 6.1 head back at `3b6d47277 dirty=0` | 13:18:04 | 13:18:07 | 0 | `6-restore.txt` |
| 6.2 `cluster start --replace --apply` | 13:18:07 | 13:19:37 | 0, ready +78.8 s | `6-restore.txt` |
| 6.4 verify | 13:19:59 | 13:20:14 | doctor 0 | `7-verify.txt` |
| 6.4 probe processes, four nodes | 13:21:22 | | none | `7-verify.txt` |
| 6.5 hold refreshed | 13:21:26 | | | `8-hold.txt`, `hold-after-restore.json` |
| final read (hold after the next heartbeat, health) | 13:23:00 | | | `9-final.txt` |

- Production down from the stop (13:14:52) to `cluster ready` (13:19:36): **4 min 44 s**.
- From the rebased T+0 (13:14:20) to production up: 5 min 16 s; to the hold refresh: 7 min 06 s;
  from the first T+0 (13:10:22) to the final read: 12 min 38 s, of which 3 min 08 s was the question.
- Every step finished far inside its two-times line. 1 min 21 s passed between run 1's end and 6.1
  (reading the failure, then the restore command).

## What run 1 said (`run1/output.txt`, 82 lines; `run1/verdict.json`: `exit` 1, `seconds` 28.3)

1. The image's L2 prefetch kernel compiles and launches in the lab container, and the declared-call
   path works: `[l2_prefetch] TileLang kernel ready (grid=2 block=32 chunk=65536)`, and the `setup`
   line has `"prefetch": {"kernels": "tilelang", "grid": 2, "block": 32, "chunk": 65536,
   "declared": true}`, `"states": ["off", "on"]`. So the exit-3 case did not occur (the record's
   "only a window can verify" item 1 holds).
2. An event does not record inside a captured graph on this stack (`torch 2.13.0+cu130`, `NVIDIA
   GB10`, `l2_bytes` 25165824): `{"case": "note", "what": "events", "error": "AcceleratorError:
   CUDA error: invalid argument ..."}`, `"events": false` (item 2 does not hold; readings would come
   by subtraction).
3. TileLang compiled the MoE kernels in seconds (13:16:26 to 13:16:28), not the 5-7 min estimated;
   the compile cache is `~/.cache/spark-lab/compile/tilelang-lowg-down-1201` (7.2 MB) on the head.
4. The first point's bits check (series 16, G 6): `{"case": "bits", "series": 16, "experts": 6,
   "differs_at": [0, 1, 2]}`. The script does not record which chain differed (`down` alone, or the
   chain with the fill in flight) nor by how much.
5. Then the crash: `lowg_down.py` line 445 calls `derived(res, n, events)`; line 377 reads
   `r["read_us"]`, which does not exist without events (`Timer.read()` returns `{}` when the timer is
   disabled, so `timed()` yields only `replay_us` and `replay_us_min_us`). The `done` line was never
   printed; exit 1 is Python's uncaught-exception status. The CPU mock ran with (fake) events only,
   so this branch never ran offline.
6. Read from the traceback, not observed directly: `timed()` had finished the four graphs R, A, B, B0
   of the first point in the `off` state when `derived()` raised, so capture and replay without event
   marks ran there. The `on` state was never reached.

So of the record's window list: item 1 verified, item 2 answered no, item 3 partly (off state, no
events), item 4 open (all three calls of the first point flagged), item 5 no number, item 6 not
attempted. `judge.py` had nothing to judge (`5-judge.txt`: "no point with G <= 16 in both runs").

For the next bundle (not changed here, rule 0 of the brief): in the subtraction branch `read_cold_us`
has to come from `r["replay_us"]` (the R graph is the read alone), since `judge.py` reads
`read_cold_gbs`; `bits_check` should name the chain, the largest absolute difference and the count of
differing elements, so a flagged call can be read; the mock should also run with `events=False`.

## Restore evidence (`6-restore.txt`, `7-verify.txt`, `9-final.txt`)

- `cluster start`: `live: stopped: 4 nodes, TP4, context 716,800, KV 10.5 GiB, image spark-ds41f:1201,
  started from config/cluster.json`; `API ready at +78.4s`; `cluster ready; memory guards are active
  on all nodes (+78.8s)`; `start rc=0`.
- Four nodes: `3b6d47277 dirty=0`; `image spark-ds41f:1201
  sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`; `SPARK_DS41F_PREFILL_CHUNK_TIER=8192`
  and no `VLLM_SERVER_DEV_MODE`; binds `/home/colin/nvmodels:/hub:ro
  /home/colin/nvmodels/spark-ds41f/cache:/cache:rw`; `docker ps`: `spark-ds41f spark-ds41f:1201 Up`.
- Head log has the `8192-token tier` line (13:19:36). `health 200`, `models 200`.
- In flight before the stop and after the restore: `vllm:num_requests_running{engine="0",
  model_name="deepseek-v4.1-flash"} 0.0`, the same for `waiting`.
- `doctor --live`: the site's six `WARN: recommend:` lines, then `configuration OK; live cluster
  matches with 6 warnings`, rc 0.
- No `sonar`, `bin/spark`, `scripts/lab.py` process on any node (`7-verify.txt`, second block).
- Rollback (6.3) not needed.

## Deviations, with reasons

1. In-flight gauges: the brief's grep (a space after the name) prints nothing on 1201, whose lines
   carry labels. Read with `grep -E "^vllm:num_requests_(running|waiting)[{ ]"` after the
   coordinator's ruling (msg_a83ad9e9b95d), the form `spark_ds41f/lab.py`'s `requests_in_flight` parses.
2. T+0 rebased to 13:14:20Z on the same ruling.
3. `2-stop.txt`: the end `date` and the four-node loop of the stop script were not run. `bin/spark
   cluster stop` starts ssh children that read the rest of a script fed to `bash -s` on stdin. The
   loop was rerun at 13:15:42 and appended to the same file. From then on each `bin/spark` or
   `scripts/lab.py` line in a stdin-fed script had `</dev/null`; `git bundle verify` had `2>&1`.
4. `2-hold.txt`, `8-hold.txt`, `9-final.txt`, `1b-metrics-raw.txt` are receipts the brief did not
   name; `5-judge.txt` was made on the Mac over the one failed run, not on the head.
5. 6.1 gated `cluster start` on the full sha `3b6d4727775487669019d6c3d74c008cd61b75c0` and a zero
   porcelain count on all four nodes, and added `containers`/GPU-app readings on the head (0 and 0).
6. 6.4 added the in-flight reading (the brief's evidence list asks for it after the restore) and a
   second probe-process check. The brief's `pgrep -af "sonar|bin/spark|scripts/lab.py"` matches the
   `zsh -c ...` shell that carries it: the three `<pid> zsh -c pgrep -af ...` lines in `7-verify.txt`
   are that, not probes. The second block uses a pattern the calling shell cannot match.
7. 6.5: besides `heartbeat` and `note`, the `rule`'s second sentence now says production is up (it
   said "Production is stopped"). `hold.py` (pid 3540619) is left running and refreshed the hold at
   13:22:20Z with the new note intact; `hb.log` is empty.
8. `hb.log` is fetched as `hb.log.txt` (the repository ignores `*.log`). The hold file after the
   restore is `hold-after-restore.json`.
9. The bundle was created on the Mac before the first T+0 (local file only); its scp was in step 3 as
   written.

Not done: run 2 (stop condition 1), the judge on the head, the watchdog (inactive before and after:
neither stopped nor started), the rollback.

## Left on the head (all outside the checkout)

`~/spark-hold.json` (the coordinator removes it; `hold.py` exits by itself once it is gone, or
`pkill -f ~/rt1204/hold.py`), `~/rt1204/` (`hold.py`, `hb.log`, `run1/`),
`~/.cache/spark-lab/compile/tilelang-lowg-down-1201` (7.2 MB, the lab's compile cache), and the ref
`refs/heads/site/lowg-probe` at `89b8473f4` in `~/nvmodels/spark-ds41f`.
