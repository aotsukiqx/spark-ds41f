# Prefill yields to decode: vLLM 0873 on the spark-eb1a site's 1129 stack

## For the window: the four facts the screening needs

- **The patch's commit**: vLLM `5f4ec875a1ddf528cee91b276adc73859f4724a7`
  (`git format-patch` of it is
  [vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch](vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch),
  sha256 `c4d6acbf146759eeef05466224e0284a3a83675a97acddacc4b4ca23965370a6`),
  applied after 0872 by the series as patch head `96d5b3b93f14e7078375d804642beabe112ad5ba`.
- **The overlay copy**: [screen/scheduler.py](screen/scheduler.py), the whole
  patched `vllm/v1/core/sched/scheduler.py`, sha256
  `5a185b1a647ef7717fdd7d0634a23d150e466353e1992f3e08038c302cd0e448`
  (the file's blob in that commit is `4781be76ef15`).
- **The vLLM tree it is from**: `ffdd36ee35150aa6dd696090145eca69f0045bc7`,
  production 1129's tree `e7ee039308cc` (0001..0872) plus 0873;
  `bin/spark build prepare --lock --only vllm` on this arm prepared that tree
  and `cmp` finds its `scheduler.py` identical to the overlay copy.
- **The mount**: [screen-1129.json](screen-1129.json), the production image
  `spark-ds41f:1129` with
  `{checkout}/experiments/2026-11-30-sched-yield/screen/scheduler.py` bound
  read-only at
  `/opt/spark-ds41f/candidate/vllm/vllm/v1/core/sched/scheduler.py`.
  `bin/spark --cluster-config experiments/2026-11-30-sched-yield/screen-1129.json render <node>`
  differs from the image arm's command only in the image and that mount.

## Base and single variable

- **Base deployment commit**: `ed11efbf1` (`site/on-main`; production is
  `spark-ds41f:1129` on `tp4-switched-eb1a`): vLLM 0001..0872 on
  local-inference-lab/vllm `19f2c20e`, patch head `b9240334`, tree `e7ee0393`.
- **Candidate**: the same stack with vLLM `0873`
  ([the patch](vllm/0873-sched-prefill-chunks-of-4-096-beside-decode-streams.patch)):
  746 patches, patch head `96d5b3b93f14`, tree `ffdd36ee3515`, served from
  [tp4-switched.json](tp4-switched.json) as `spark-ds41f:sched-yield-1`, or
  screened without an image from [screen-1129.json](screen-1129.json).
- **Intended variable**: the scheduler's prefill chunk threshold beside decode
  streams. Base, series up to 0872, lock, recipe, sizing, environment and serve
  options are production's.

## The change

`Scheduler._context_aware_chunk_threshold` (0751) steps the chunk threshold
down beside runnable decodes only from 256K computed tokens (4,096 at
256K..512K, 2,048 from 512K); below 256K a chunk stays at the site's full
`long_prefill_token_threshold`, 16,288. `0873` removes the 256K gate: with
`--prefill-yield short` and a runnable decode, a chunk is 4,096 at every
context below 512K. A solo prefill, or the option off, keeps full chunks.

Removing the gate needs two more changes, both active only when decode peers
pace a chunk:

- **A short turn counts against the full chunk.** `_short_prefill_waiting` and
  the waiting pass tested a waiting prompt against its next *aligned chunk*,
  which 0751 had made the tier's. On the 4,096 grid a follow-up turn whose
  uncached delta misses the grid's remainder is not short, and waits behind
  the running prefill, in production up to the end of that prefill. Under the
  tier a prompt whose new tokens fit one *full* chunk (16,288) is short
  wherever it falls on the grid (`_prefill_fits_one_chunk`).
- **A short keeps the step until its prefill ends.** A short larger than one
  share needs more steps, and the running pass gives each step's share to the
  older prefill first (FCFS in `running`, one share per step), which held the
  admitted short to the end of the long prefill. `_short_inflight_prefills`
  keeps the long chunks yielding until the short's prefill ends; the long
  prefill's yield limit (`--prefill-yield-limit-s 10`) still bounds its wait,
  and a held first token or the decode interleave still pauses every chunk.

Without decode peers both tests are the aligned one they were, so nothing
changes: solo chunks, the admission of shorts and the interleave are 1129's.

## Why

Production 1129, read-only on 2026-11-30 (3,068 requests): a prefill runs in
about 65% of the busy time, uncached prompt tokens are 3.3x the output tokens,
and a turn's uncached delta is p50 700-1,700 and p90 3,500-7,200 tokens, so
the 256K gate never steps in. The release suite's stall rows read 1.83-1.98 s
of worst decode wait per 16,384-token chunk (stall-3/11/15 on the 1129
baseline), with prefill under 3/11/15 decode streams at 7,506 / 6,907 / 7,476
tok/s. At 4,096 a chunk step is about a quarter of a full one, and short turns
enter at 4,096-token boundaries instead of 16,288-token ones.

## Tests (2026-11-30, not built or served)

`python -m pytest tests/v1/core/test_aligned_prefill_chunks.py
tests/v1/core/test_prefill_yield.py` on the 0873 tree, CPU only (macOS,
Python 3.12, torch 2.7.0 with the dtype names the tree names at import
shimmed, no GPU and no Triton): **28 passed**. The three tests that pin
unchanged behavior (full chunks without decode peers, with the option off, and
a turn straddling the full grid without decode peers) pass on 1129's
scheduler too; the eight tests of the new contract fail on it and pass on
0873. `tests/v1/core/test_scheduler.py` and nine neighbouring files were
attempted in the same environment (499 passed, 291 failed on "Failed to infer
device type" and model inspection, the device-less environment, none in the
two files above); the in-image release tests remain their gate.

## Window: screen it without an image

The image puts `/opt/spark-ds41f/candidate/vllm` first on `PYTHONPATH`
(`docker/Dockerfile`), so one bind mount carries the patch:
[screen-1129.json](screen-1129.json) extends the frozen 1129 recipe on
`tp4-switched-eb1a` with

```json
"container": { "mounts": [
  ["{checkout}/cache", "/cache", "rw"],
  ["{checkout}/experiments/2026-11-30-sched-yield/screen/scheduler.py",
   "/opt/spark-ds41f/candidate/vllm/vllm/v1/core/sched/scheduler.py", "ro"]
] }
```

(`set` replaces the mount list whole; the model's own mounts are added back.)
`screen/scheduler.py` is the 0873 tree's file, byte for byte, so Git carries it
to every node and `doctor` and `cluster start` agree on the mount.

1. Publish: relay the branch to the four nodes by bundle and detach each at
   the commit. Take the window (`scripts/lab.py window open`).
2. The reference: `release-eb1a` v4 is the suite the recorded 1129 reference
   ran, so run it unchanged and compare with
   `manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched`. The long-context
   row lives in a new suite, `release-eb1a-context` (this branch), so it needs
   a 1129 run of that suite beside the candidate's.
3. `bin/spark --cluster-config experiments/2026-11-30-sched-yield/screen-1129.json
   cluster start --apply`, then check the mount took:
   `docker exec spark-ds41f python3 -c "import inspect, vllm.v1.core.sched.scheduler
   as s; print(s.__file__, '_short_inflight_prefills' in inspect.getsource(s.Scheduler))"`.
   `bin/spark --cluster-config <the same> doctor --live`.
4. `bin/spark --cluster-config <the same> bench --suite release-eb1a --compare
   manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched --cool-below 60`,
   then `--suite release-eb1a-context --compare <the 1129 run of it>`.
5. Stop, detach every node at the site's commit, restore `config/cluster.json`,
   `doctor --live`, close the window.

Read: `stall-3/11/15` (worst decode wait, prefill tok/s under decode streams,
decode steps a chunk holds), `prefill` 32K/131K/262K, `c8`, `c16`, `poisson`,
and in the context suite `c8-context-131k`.

**Expected.** Worst decode wait in the stall rows from 1.83-1.98 s to about
0.5 s (one 4,096-token chunk step). The long prefill is slower under decode:
the stall accounting runs on the step estimate under `--async-scheduling`, and
a 4,096-token chunk estimates 0.98 s at 0 context and more from 5K, so the two
decode-only steps follow every chunk instead of every full one: 4,096 tokens
per about 0.77 s against 16,384 per 2.1 s, roughly 25% less prefill under
decode streams. The share of decode steps a chunk holds in the 11-stream stall
rises. Solo prefill, `c1` and the engine grid do not change.

**Risks.** Heat: the stall steps run four times the chunk steps, so keep
`--cool-below 60` and watch spark-141e. Long-prompt TTFT under a stream of
short turns: every short re-arms the long prefill's 10 s yield limit; read
`poisson`'s TTFT. If the prefill loss dominates the decode gain, the next
lever is the interleave cadence (count prefill tokens instead of estimated
seconds, or raise `_PREFILL_DECODE_STALL_THRESHOLD_S`), one change at a time.
If the solo `prefill` rows move, the mount is not the only difference.

## Runs

None yet: not built, not served. The image arm follows the same gates as
`experiments/2026-11-29-site-on-main` once the screening passes: release tests
in the image, the determinism gate, `release-eb1a` on two boots.
