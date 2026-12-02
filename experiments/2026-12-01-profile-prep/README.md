# Torch profile of the step's growth (spark-eb1a, 2026-12-01): the window, prepared offline

> Recorded on the fork `aotsukiqx/spark-ds41f` (branch `site/on-main`, commit `ad1bfecd0`) and
> re-homed here unchanged except for this note. The profiled arm extends that fork's site arm
> (`experiments/2026-11-29-site-on-main/` there), which is not part of this repository. The
> analyser of section 5 is now `scripts/step_cost.py`, parameterised (a trace or an archived
> summary); these scripts are kept as the record of what ran in the window.

**Question.** Two amounts the 2026-11-30 scans measured on the 1129 dev arm have no kernel-level
attribution. At 16 streams the decode step grows by 63 ms from one prompt (69.7 ms) to 16 (132.7 ms);
41 ms of it remains without a drafter (`experiments/2026-11-30-step-attribution`). At 8 streams a
per-stream context of 32K adds 13 ms (88.9 to 102.4 ms), the same at 131K
(`experiments/2026-11-30-step-scaling`). One profiled boot of about 45 minutes answers "which kernel
families carry the 63 ms" and "which path carries the 13 ms".

**What this is.** Everything the window needs, prepared without touching the cluster: the profiled
arm, the round driver, the trace analyser and this runbook. Nothing here was run on a node; the
offline evidence is under `receipts/` and summarised at the end. The window itself is not opened.

## 1. Files

| Path | What it is |
| --- | --- |
| `tp4-switched-dev-profile.json` | the profiled arm: the site's dev arm plus `--profiler-config` (section 2) |
| `kernel-families.json` | kernel names to families, for the analyser (data, not code) |
| `scripts/boot.sh` | stop what serves, start the profiled arm, probe it, record the commit to restore to |
| `scripts/rounds.sh` | the four rounds on the head: `rounds.py` through a wrapper |
| `scripts/rounds.py` | warm-up, unprofiled control, `/start_profile`, profiled run, `/stop_profile`, memory and temperature guards, trace filing (section 4) |
| `scripts/analyze_trace.py` | kernel union, families, idle gaps by predecessor, `--diff` tables (section 5) |
| `scripts/sample_trace.py` | a minimal trace with known numbers, and `--check` of the analyser against them |
| `scripts/rounds_offline_test.py` | `rounds.py` end to end on a simulated head |
| `scripts/render_check.py` | the render comparison of section 2, as the 11-30 receipts recorded theirs |
| `scripts/restore.sh` | restore production after the window (section 6) |
| `scripts/hold.sh`, `relay.sh`, `relay_all.sh` | the hold's heartbeat; the bundle relay of the commit |
| `receipts/` | renders, doctor, render check, and every offline verification's output |

## 2. The profiled arm

`tp4-switched-dev-profile.json` extends `experiments/2026-11-29-site-on-main/tp4-switched-dev.json`
(the 1129 dev arm: `VLLM_SERVER_DEV_MODE=1`, image `spark-ds41f:onmain-c77-1`, the 1129 digest
`sha256:e77f2d146d5c`) with one entry:

```json
"add_serve_options": {
  "--profiler-config": "{\"profiler\":\"torch\",\"torch_profiler_dir\":\"/cache/profiles/step-attr\",\"torch_profiler_with_stack\":false,\"ignore_frontend\":true,\"torch_profiler_record_shapes\":true,\"torch_profiler_use_gzip\":true}"
}
```

**Form.** An overlay arm, which this line's renderer supports: `scripts/recipe.py` `overlay()` takes
`add_serve_options` for a flag the base does not pass (it refuses one the base already passes, and
appends the pair to `serve_args`), and `spark_ds41f/doctor.py` lists `--profiler-config` among the
diagnostic serve options it skips when comparing an arm with its qualified profile. The frozen
resolved config the lever-bounding skill describes (for a line whose validator refused the flag) is
not needed here; it stays the fallback of section 7.

**Offline evidence** (`receipts/render-check.txt`, `receipts/renders/`, `receipts/doctor.txt`), all
from the Mac with the site's node map in `config/nodes-switched.local.json`:

- `bin/spark --cluster-config <arm> render <node>` for all four nodes: the docker prefix (image,
  mounts, environment) is the dev arm's byte for byte, and the serving arguments are the dev arm's
  with two tokens inserted before `--node-rank`: `--profiler-config` and its value. Head:
  dev arm sha256 `8daf8def…` (271 tokens, equal to the 11-30 receipt), profiled arm `3db7d279…`
  (273 tokens). Workers differ from the head in `VLLM_HOST_IP`, `--node-rank` and `--headless` only.
- `bin/spark --cluster-config experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json doctor`:
  `configuration OK`, rc 0; the dev arm and `config/cluster.json` read the same.
- The six keys are fields of the pinned vLLM's `ProfilerConfig`
  (`vllm/config/profiler.py` at `local-inference-lab/vllm` `19f2c20e`, the lock's serving source):
  `profiler`, `torch_profiler_dir`, `torch_profiler_with_stack` (default true), `ignore_frontend`,
  `torch_profiler_record_shapes` (default false), `torch_profiler_use_gzip` (default true). Its
  validator requires `torch_profiler_dir` for the torch profiler and takes an absolute path;
  `/cache/profiles/step-attr` is the checkout's read-write cache mount
  (`~/nvmodels/spark-ds41f/cache/profiles/step-attr/` on every node).

`cluster start` uses the arm like the 11-30 arms: `--replace --apply --unqualified-shape` (the flag
is harmless: an overlay carries neither `shape` nor `benchmark_reference`). `--profiler-config`
changes nothing until `/start_profile` is posted, so the unprofiled rounds measure the dev arm.

## 3. Before the window

- The owner opens the window; the head's `~/spark-hold.json` names the holder, `production_config`
  `config/cluster.json`, and is heartbeated by whoever holds it (`scripts/hold.sh "current line"`
  refreshes it on the head). `scripts/rounds.py` and `boot.sh` refresh the heartbeat themselves at
  every phase while the file exists; none of them writes or removes a hold.
- Publish this branch's commit to the nodes by bundle, as the 11-30 rounds did. On the Mac:
  `git bundle create /tmp/up.bundle dcebc4d5b..aotsukiqx/profile-prep` (`dcebc4d5b` is the commit every
  node sat at after the 11-30 restore; confirm with `git -C ~/nvmodels/spark-ds41f rev-parse HEAD`
  on the head first and use that commit as the base if it moved), copy it to the head, then on the
  head `bash experiments/2026-12-01-profile-prep/scripts/relay_all.sh <sha> aotsukiqx/profile-prep`
  after copying `relay_all.sh` and `relay.sh` there (`~/rt1201/`). Every node prints the same short
  SHA with `dirty=0`. About 2 minutes.
- Prompt files: `~/rt1130/runs/k1.jsonl`, `k16.jsonl`, `k8.jsonl` on the head (the scan's).
  `rounds.py` checks their sha256 against the copies committed in
  `experiments/2026-11-30-step-scaling/receipts/runs/` and falls back to those copies; a different
  file stops it before anything runs (rc 3).

## 4. The window, in order

| Step | Command (head, from `~/nvmodels/spark-ds41f`) | Expected | Exit |
| --- | --- | --- | --- |
| 1 | `bash experiments/2026-12-01-profile-prep/scripts/boot.sh` | stop 20 s, start 80-95 s warm, probes; `boot.rc` ends `rc=done`, `models=200`, `cmd_profiler=` shows the config, `env_DEV=VLLM_SERVER_DEV_MODE=1` | 1 if the arm did not come up |
| 2 | `nohup setsid bash experiments/2026-12-01-profile-prep/scripts/rounds.sh > ~/rt1201/rounds.log 2>&1 < /dev/null &` then `tail -f ~/rt1201/rounds.log` | 6.5-8 min a round, 27-32 min for four | 0 done; 4 cooling; 5 memory; 6 profiler; 7 Sonar |
| 3 | the two `analyze_trace.py --diff` of section 5, on the head or after copying rank 0's traces to the Mac | seconds a trace once loaded | |
| 4 | `bash experiments/2026-12-01-profile-prep/scripts/restore.sh` | stop 20 s, start 80-95 s, doctor; `restore/restore-health.txt` 200/200, every node `spark-ds41f:1129` from `config/cluster.json` | 1 at the first failure |

About 45 minutes with the margin; the hold stays for the owner to close.

**A round** (`rounds.py`; the four in this order: `c16-k1`, `c16-k16`, `c8-ctx0`, `c8-ctx32K`):

1. Cooling: wait until the hottest thermal zone of each of the four nodes is below 60 C (the 11-30
   runs needed about 30 s after a run; 900 s allowed, then rc 4). Memory: `MemAvailable` on every
   node; below 6 GiB anywhere nothing starts (120 s to recover, then rc 5). Both readings are
   printed before and after the round.
2. Warm-up: a 15 s Sonar run of the round's own load, not profiled.
3. Control: the scan's own call through the pinned Sonar (`d430736`): `sonar run --mode closed
   --concurrency N --prompts <file> --context T --warmup 30 --duration 180`, temperature 0, 256 output
   tokens, fresh cache salt per request, `--extra-body {"chat_template_kwargs": {"thinking": false}}`
   (what `receipts/scan.py` passed as `reasoning_off=True`). Not profiled. This is the number to
   set beside the recorded step: 69.7, 132.7, 88.9, 102.4 ms. About 214 s (242 s with the 32K
   documents' priming).
4. Cool and check memory again.
5. Profiled: `mkdir` of the trace directory on every node, then the same Sonar call with
   `--duration 20`. The script polls `/metrics` once a second and posts `/start_profile` when
   generation tokens grow and prompt tokens stand still for three polls (the load decodes steadily)
   and the 30 s warm-up has passed; it posts `/stop_profile` when Sonar returns. While the profiler
   runs it reads `MemAvailable` on every node every 2 s and stops the profiler early below 4 GiB (the
   steady guard kills the container at 3), recording that. Then it waits until every node's new
   trace files stop growing (300 s allowed) and moves them into `step-attr/<round>/` on every node
   through `docker exec` (the files are root's).
6. The record: every rc, the control's and the profiled run's steps and step ms
   (`1000 / engine steps per second over the window`), both runs' intervals, `MemAvailable` and the
   temperatures of the four nodes, every node's trace paths and rank 0's, appended to
   `~/rt1201/rounds.json` and `~/rt1201/rc.txt`.

**Why the profiled window is 20 s, not the scan's 180.** The torch profiler holds every event in
memory until `/stop_profile`; 180 s at 7-14 steps a second is 1,350-2,600 steps of some two
thousand launches each, untested against the 3 GiB line. Twenty seconds is 150-290 steps (k16 to k1),
each family's per-step mean over hundreds of steps of hundreds of launches, which is what the Δ
tables need; the 11-13 profile decided on 23-26 steps. At the 11-13 trace size (2.9 MB gzipped for
26 steps) a rank's trace should be 17-32 MB gzipped [INFERENCE]. `--profiled-duration` changes it
(10 s if a round is stopped early, 180 s if the first round leaves `MemAvailable` far above the
line). The control keeps the scan's 180 s so it compares with the recorded runs.

## 5. Reading the traces

Rank 0's trace of a round is `~/nvmodels/spark-ds41f/cache/profiles/step-attr/<round>/rank0.<id>.pt.trace.json.gz`
on the head (the path the round prints). On the head, or on the Mac after copying:

```sh
A=experiments/2026-12-01-profile-prep/scripts/analyze_trace.py
T=~/nvmodels/spark-ds41f/cache/profiles/step-attr
python3 $A --inspect $T/c16-k1/rank0.<id>.pt.trace.json.gz        # what the trace holds; the step source
python3 $A $T/c16-k1/rank0.<id>.pt.trace.json.gz                  # families, kernels, gaps per step
python3 $A --diff $T/c16-k1/rank0.<id>.json.gz $T/c16-k16/rank0.<id>.json.gz --label c16-k1=c16-k16 --top 25
python3 $A --diff $T/c8-ctx0/rank0.<id>.json.gz $T/c8-ctx32K/rank0.<id>.json.gz --label c8-ctx0=c8-ctx32K --top 25
```

`--diff` prints, per step (B against A): the window, busy and idle; every family by owned time with
Δ sorted; every kernel by owned time with Δ sorted (launches per step on both sides, so a family
that grows by launching more shows apart from one whose kernels run longer); the idle gaps by the
kernel that ran last before them; and the check that the kernel deltas and the idle delta add up to
the window delta. Add `--decode-only` to leave the prefill-only and mixed steps out (a stream's
restart every 256 tokens puts a mixed step in about every twelve at 8 streams; the Sonar average
includes them). `--json` keeps the tables.

- Owned time: each instant counts once, for the running kernel that started first, so the families'
  owned times add up to the kernel union exactly (the rule of
  `experiments/2026-11-17-indexer-decode-share/busy_time.py`). Row sums double-count the overlaps
  (PDL, the prefetch kernel beside the others) and are shown for comparison only.
- Steps come from the trace itself: the engine's step annotations
  (`execute_context_<reqs>(<tokens>)_generation_<reqs>(<tokens>)`, present in every trace this
  lineage has written since 2026-09), else `--steps`, else a kernel that runs once a step. Never
  divide the trace window by a client-side step count.
- **Verify the format on the first trace** with `--inspect` before trusting the tables: it lists the
  categories, the annotation names, the step source and the kernel names that fall in `other`.
  Extend `kernel-families.json` for names the 1129 image adds (its names should be the 1120
  lineage's, which the file covers); the analyser needs no change.

**The gate before any Δ is read.** The controls must reproduce the recorded gaps: the control
steps of `c16-k1` and `c16-k16` about 63 ms apart (69.7 and 132.7 recorded; k1's interval is wide,
±14 %, because its streams drift apart), `c8-ctx0` and `c8-ctx32K` about 13 ms apart (88.9 and
102.4). If they do not, the profiled Δ answers a different question and the README of the window
says so first.

Then: the k1-against-k16 family table says where the 63 ms sits (the target model's 41 ms and the
drafter's 22 ms, by family); the ctx0-against-ctx32K table says which path the 13 ms is (indexer
score and top-k over a longer context, attention, metadata, or idle). `Σ kernel Δ + idle Δ = window Δ`
closes the books.

## 6. Restore

`scripts/restore.sh` is `experiments/2026-11-30-sched-yield-screen/receipts/scripts/restore.sh`
with this experiment's paths: it lists the traces on every node
(`~/rt1201/restore/traces-before-stop.txt`), keeps every node's container log, stops and removes the
arm's containers with the arm's profile, checks every node out at the commit production ran from
before the window (`~/rt1201/production-commit.txt`, written by `boot.sh`; else `dcebc4d5b`) and
requires `dirty=0` on all four, starts `config/cluster.json` with `--replace --apply`, runs
`doctor --live` against it (the site's known `nvidia-drm fbdev=N` and host-policy warnings are the
pre-existing deviations), and records `/health`, `/v1/models` and every node's `docker ps` under
`~/rt1201/restore/`. The hold is left for the owner. Copy `~/rt1201` into `receipts/` and commit it
with the results.

## 7. Risks, and the way back

- **Memory guards.** The arm carries the site's: startup 5 GiB (every 0.25 s for 120 s), steady
  3 GiB (every 2 s); a breach kills the container. The profiler's buffers are host memory on GB10.
  `torch_profiler_with_stack` is false for that reason (on 2026-11-13 `with_stack=True` took the
  guard down); keep it false. The profiled window is 20 s (section 4), `MemAvailable` is at least
  6 GiB on every node before anything runs, and the profiler is stopped at 4 GiB. If a round is
  stopped early, run it again with `--profiled-duration 10`; if the guard still kills the engine,
  `cluster start` rolls the previous containers back by itself and the window restores (section 6).
- **Dev arm only.** The profiled arm extends `tp4-switched-dev.json`; never add `--profiler-config`
  to `config/cluster.json` or the site arm. Production is restored by `restore.sh`.
- **Never quote `cuda_runtime` or `cpu_op` spans from a profiled trace as host cost.** The
  profiler inflates them; the kernel union is the robust number, and profiler overhead only
  inflates idle, so a small idle share is conservative. `gpu_memcpy` time is reported beside the
  kernels and kept out of the union.
- **The profiler inflates the profiled run's step.** The Δ tables compare profiled with profiled;
  the control against the recorded run is the unprofiled comparison. A profiled step far above its
  control (more than a few percent at 16 streams) is the profiler, not the workload.
- **If the profiled arm does not boot** (`boot.rc` has `start rc=1`): `cluster start` keeps the four
  nodes' logs under the head checkout's `runs/failed-starts/<UTC>-spark-ds41f/` and rolls the
  previous containers back (API ready again); the cause is in those logs. A `configuration file
  does not exist` refusal means a node lacks the commit: relay again. An engine that refuses a
  profiler key names it: drop the key, commit, relay (the six are the pinned base's fields). A
  trace directory it cannot write is the cache mount: `docker inspect spark-ds41f --format
  '{{json .Mounts}}'` on the head. The way back without a profile: boot the dev arm
  (`experiments/2026-11-29-site-on-main/tp4-switched-dev.json`) and run `rounds.sh --no-profile`,
  which gives the four controls on this boot and no attribution; or, if the overlay itself is
  refused, the skill's older method, a frozen resolved config with `distributed.master_addr` set to
  the head's `192.168.2.23` and `extends` removed (`bin/spark --cluster-config <file> doctor` must
  say `configuration OK` before it is relayed).
- **If `/start_profile` answers anything but 200**, `rounds.py` stops with rc 6 after that round's
  control; the controls already taken stand. **If a Sonar run fails** (rc 7) the remaining rounds
  are skipped unless `--keep-going`; a failed request count above zero stops the round the same way.
- **A round re-run** adds a second trace to `step-attr/<round>/`; `analyze_trace.py` takes one file,
  so name the one to read.

## 8. Offline verification (`receipts/`)

- `render-check.txt`, `renders/`: section 2. `doctor.txt`: `configuration OK` for the profiled arm.
- `verify-compile.txt`: `python3 -m py_compile` of the five Python scripts, `bash -n` of the six
  shell scripts (`sh -n` for `boot.sh`, which the head runs under `sh`), `--help` of every script
  (rc 0), and `rounds.sh --help` through the wrapper with a fake `$HOME/nvmodels/spark-ds41f`.
- `verify-analyze-inspect.txt`, `verify-analyze-single.txt`, `verify-analyze-decode-only.txt`,
  `verify-analyze-diff.txt`, `verify-analyze-diff-decode-only.txt`: the analyser on the two traces
  this repository keeps (`experiments/2026-09-24-kk-speed-tuning/runs/profile-c1/` and
  `experiments/2026-09-24-improvement-leads/runs/profile-engramtp-c1/`, rank 0, the 2026-09 r5
  stack on three nodes). Same format as the 11-13 analysis assumes (`traceEvents`, `ph X`,
  `cat kernel`, `ts`/`dur` as strings, step annotations): 20 steps from the annotations (19 decode,
  one prefill-only), 39,189 kernels on six streams, window 1,312.8 ms, busy 1,182.8 ms, idle 9.9 %
  in gaps after the per-step metadata kernels. The diff of the two runs closes exactly:
  Σ kernel Δ −10.75 + idle Δ +7.40 = −3.34 against the window Δ −3.34 ms per step.
- `verify-sample-trace.txt`: `sample_trace.py --check`, 24 assertions with known numbers (union,
  owned and alone per family, the gap after `oneshot_allreduce`, `--decode-only`, the k16
  difference, `--steps`), then the analyser's three outputs on the samples.
- `verify-rounds-self-check.txt`: the metrics parser and steady detection, the Sonar result reader
  on the four recorded control runs (69.69, 132.74, 88.89, 102.39 ms), the prompt files' digests.
- `verify-rounds-dry-run.txt`: the plan with every command, no node, no API.
- `verify-rounds-offline-test.txt`: `rounds.py` end to end on a simulated head (18 checks): the
  runs in order, `/start_profile` once, 30 s after steady decode, `/stop_profile` after the run,
  traces filed on both nodes, the record and `rc.txt`, the memory floor (rc 5), the early stop below
  4 GiB, the cooling timeout (rc 4), a Sonar failure (rc 7).

Not verified offline, because it needs the cluster: that the 1129 engine takes the six keys and
writes `rank0.<id>.pt.trace.json.gz` as the 1107 and r5 engines did, the steady-decode detection
against the real `/metrics`, the trace sizes and the time the ranks take to write them, and the
warm boot's time. Each is observed in the window by `boot.rc` and the first round's record.

## 9. The window, run (2026-12-01)

Ran as prepared in the owner's maintenance window (window B): `experiments/2026-12-01-profile/README.md`
has the results, the two Δ tables and the deviations. What the window changed here: `boot.sh` treats
an empty reading of `vllm:num_requests_running` (production already stopped) as `unknown`, as its own
log line did, and writes its trace-directory listing under the output directory instead of under
`boot.rc/`; `analyze_trace.py` gained `--min-requests N` (under `--decode-only`, keep the decode
steps of at least N generation requests, so a run's ramp-down stays out of the steady step);
`kernel-families.json` names the twelve kernels the 1129 image adds; `steps_by_span.py` and
`step_kinds.py` sit beside the analyser. The `c8-ctx32K` control did not reproduce the recorded
run that day (restart prefills over the cached document stalled on the host); read that README's
gate before using its context table.
