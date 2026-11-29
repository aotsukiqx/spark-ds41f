# Prefix-cache retention interval on spark-eb1a: 8192 against 2048 and 512

## Base and single variable

- **Base deployment commit**: `ee4099d60` (`spark-ds41f:1128`, started from
  `experiments/2026-11-12-site-spark-eb1a/profile.json`: TP4 switched, context
  716,800, 16 sequences, 16,384 batched-token budget, KV 10.5 GiB).
- **Intended variable**: `--prefix-cache-retention-interval`, 8192 on the site
  profile, at 2048 (`r2048.json`) and 512 (`r512.json`, the `tp3-triangle`
  recipe's value). Image, weights, sizing and every other serving argument are
  unchanged.

## Why this lever looked worth a window

Read from the serving image's source before the window
(`/opt/spark-ds41f/candidate/vllm/vllm`). This is the reading as it was before the
run; the conclusion shows that the third point does not hold for DS4.1's cache groups:

- Retention applies to sliding-window and Mamba checkpoints only
  (`v1/core/kv_cache_coordinator.py`, `_validate_prefix_cache_retention_interval`);
  full-attention groups cache densely and ignore it. Every DS4.1 layer also
  keeps the 128-token sliding-window group, so, by this reading, a prefix hit
  for the whole model could land only on a multiple of the interval.
- The scheduler pulls every prefill chunk's end back to the next retention
  boundary (`v1/core/sched/scheduler.py`: `end = min(s for s in stops if start < s < end)`).
  A chunk never crosses a multiple of the interval: at 8192 with the 16,384
  budget a chunk is at most 8,192 tokens, at 2048 at most 2,048, at 512 at most 512.
- The expected two sides were: cold prefill pays one more chunk boundary per
  interval, and a replay or a follow-up turn recomputes at most one interval of
  prompt instead of at most 8,192 tokens (about 0.5 s of prefill lane at the
  site's 8.6K tok/s, averaged).

`SPARKNET_ROCE_PROXY_CPU=fast` was bounded and not run: in sparknet 0.6.0
`big` confines the proxy thread to the ten performance cores and `fast` pins it
to CPU 19 (`oneshot/_roce_proxy.c`, `resolve_proxy_cpus`). The site's cpuset is
already `5-9,15-19`, so the change moves the thread off the worker's cores
(CPU 5, 6) onto an idle one; the effect is below the ±3.5% that four samples
resolve at one stream.

## Commands

Control on the live `1128` service before the window; each arm after
`bin/spark --cluster-config experiments/2026-11-29-prefix-retention/<arm>.json cluster start --replace --apply`.
The window: a manual `~/spark-hold.json` on the head, `cluster stop --apply --parallel`,
the arm's boot, then the site profile again with `cluster start --replace --apply`,
`doctor --live`, and the hold removed.

```sh
bin/spark --cluster-config <profile> bench --suites prefix,prefill --prefix-tokens 131072 \
  --prefill-sizes 131072 --prefill-repeats 3 --cool-below 65 --cool-timeout 900 \
  --compare manifests/benchmarks/2026-11-27-spark-ds41f-1127-switched.json \
  --allow-mismatch --output results/private/bench/2026-11-29-prefix-retention/<arm>
# where that stopped at the thermal guard before `prefix`:
bin/spark --cluster-config <profile> bench --suites prefix --prefix-tokens 131072 \
  --cool-below 62 --cool-timeout 900 --compare none --allow-mismatch \
  --output results/private/bench/2026-11-29-prefix-retention/<arm>-prefix
```

Workload identity: `prefix` is one cold request with a filler prompt of about 127,000
tokens followed by two identical replays, three times, reporting cold and warm time to
first token and the warm hit rate; `prefill` is filler text at 131,072 tokens (the first
control also ran 524,288). The recorded `1127-switched` reference carries the prefill
points only. Receipts: `runs/*.bench.json`.

## Runs (2026-11-29, 05:30 to 05:49 UTC; the window ran 05:40:40 to 05:48:55 UTC)

| Run | Interval | 131K prefill (tok/s) | Replay, cold / warm (s) | Warm hit rate | Note |
| --- | ---: | ---: | --- | ---: | --- |
| `control-8192` | 8192 | 8,527.1 ±8.9% n=2; 524K 6,886.6 ±14.9% n=2 | not run | | stopped at the thermal guard: spark-141e GPU 78 C, within 5 C of its slowdown limit |
| `control-8192-b` | 8192 | 8,580.0 ±0.0% n=3 | 14.811 / 0.429 | 0.999 | |
| `r2048` | 2048 | 8,579.0 ±0.2% n=3 | not run | | stopped at the thermal guard: spark-141e GPU 80 C, within 3 C |
| `r2048-prefix` | 2048 | | 14.829 / 0.407 | 0.999 | |
| `r512` | 512 | not run | not run | | closed after `r2048`, see the conclusion |

- The live arguments were read from the container before each measurement
  (`--prefix-cache-retention-interval 2048` on the arm, image `spark-ds41f:1128`).
- Memory: lowest MemAvailable 19.6 GiB on the head and 22.0 GiB on the other nodes, no
  swap growth, no thermal slowdown. spark-141e is the hot node without fan control: GPU
  82 C and board 91.9 C after the 524K prefill; both guard stops are on it.
- Production came back from the site profile at +121 s: `doctor --live` reports the
  seven site warnings, `/health` 200, live interval 8192.

## Conclusion

**Not adopted: 8192 stays, and the lever is closed.** The interval does not bound this
model's prefix hit. An 8,192 boundary under a 127K prompt would cap the warm hit rate at
0.966; both intervals read 0.999, so a replay recomputes about 180 tokens either way.
That is why warm time to first token moved only from 0.429 s to 0.407 s instead of
dropping by the 0.4 s an 8,192 boundary would have cost, and why 131K prefill is
unchanged (8,580 against 8,579 tok/s). `r512` was not run: with the hit independent of
the interval it could only show the chunk cost. The bound drawn from the source above,
that a hit lands only on a multiple of the interval, does not hold for DS4.1's cache
groups on this image.

Open lead: about 0.4 s of a cached 127K-token prompt's first token is not prefill
compute. Where it goes was not measured.
