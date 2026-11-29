# Prefix-cache retention interval on spark-eb1a: 8192 against 2048 and 512

## Base and single variable

- **Base deployment commit**: `ee4099d60` (`spark-ds41f:1128`, started from
  `experiments/2026-11-12-site-spark-eb1a/profile.json`: TP4 switched, context
  716,800, 16 sequences, 16,384 batched-token budget, KV 10.5 GiB).
- **Intended variable**: `--prefix-cache-retention-interval`, 8192 on the site
  profile, at 2048 (`r2048.json`) and 512 (`r512.json`, the `tp3-triangle`
  recipe's value). Image, weights, sizing and every other serving argument are
  unchanged.

## Why this lever

Read from the serving image's source before taking a window
(`/opt/spark-ds41f/candidate/vllm/vllm`):

- Retention applies to sliding-window and Mamba checkpoints only
  (`v1/core/kv_cache_coordinator.py`, `_validate_prefix_cache_retention_interval`);
  full-attention groups cache densely and ignore it. Every DS4.1 layer also
  keeps the 128-token sliding-window group, so a prefix hit for the whole model
  can land only on a multiple of the interval.
- The scheduler pulls every prefill chunk's end back to the next retention
  boundary (`v1/core/sched/scheduler.py`: `end = min(s for s in stops if start < s < end)`).
  A chunk never crosses a multiple of the interval: at 8192 with the 16,384
  budget a chunk is at most 8,192 tokens, at 2048 at most 2,048, at 512 at most 512.
- The two sides therefore are: cold prefill pays one more chunk boundary per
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

Control, on the live `1128` service before the window; each arm after
`bin/spark --cluster-config experiments/2026-11-29-prefix-retention/<arm>.json cluster start --replace --apply`:

```sh
bin/spark --cluster-config <profile> bench --suites prefix,prefill --prefix-tokens 131072 \
  --prefill-sizes 131072,524288 --prefill-repeats 2 \
  --compare manifests/benchmarks/2026-11-27-spark-ds41f-1127-switched.json \
  --allow-mismatch --cool-below 0 \
  --output results/private/bench/2026-11-29-prefix-retention/<arm>
```

Workload identity: `prefix` is one cold 131K filler request followed by two
identical replays, three times, reporting cold and warm time to first token;
`prefill` is filler text at 131,072 and 524,288 tokens, two repeats each. The
recorded `1127-switched` reference carries the prefill points only.

## Runs

Recorded after the window.

## Conclusion

Pending.
