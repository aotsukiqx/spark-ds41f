# Window report: the low-G down probe with the breaker, 2026-12-04, second window (spark-eb1a, head only)

Outcome: **complete: both runs and the control round measured; `judge.py` says `mixed`.** Production is back on
`spark-ds41f:1201` from `config/cluster.json`, four nodes at `3b6d47277`, verified. It was down from 14:32:23Z
to about 14:41:17Z: 8 min 54 s.

- Worker dispatch `ctx_736752f29b13`, task `task_4f3c137b7dad`. Hold holder: "大都督 (Orca bot, on the
  owner's behalf) via worker ctx_736752f29b13" (window1's hold, rewritten on the coordinator's ruling).
- Bundle: `aotsukiqx/lowg-down-probe` at `90771bb02` (fork tip, the local branch and the head's checkout are
  the same commit), base `3b6d47277`, relayed by bundle (`/tmp/lowg.bundle`, sha256 `4b1c842f76d8…`). `run1`'s
  and `run2`'s `verdict.json` carry `inputs_sha256` equal to the tip's `candidate.json`, `judge.py`,
  `lowg_down.py` (`8e99b8ab…`, `fbd79921…`, `c4f32551…`). Control: `cae77d473`'s bundle by `git archive` into
  `~/rt1204/ctl/`, outside the checkout; `ctl1`'s inputs are the same `candidate.json` and `judge.py` and the
  control's `lowg_down.py` (`e8c010e5…`).
- Receipts: this directory (copies of the Mac's `~/rt1204/` and the head's `~/rt1204/`). Not committed.

## Timeline (UTC)

| Step | Start | End | rc | Receipt |
| --- | --- | --- | --- | --- |
| 1 precheck (first T+0 14:27:09Z): two items off the brief's table | 14:27:09 | 14:27:12 | 0 | `1-precheck.txt` |
| question to the coordinator; ruling: continue under the hold | 14:29:30 | 14:29:39 | | `1b-ask.json` |
| 2.2 hold rewritten, T+0 rebased | 14:30:40 | 14:30:40 | 3 at its own guard (no second heartbeat) | `2-hold.txt` |
| 2.3 idle, three readings | 14:31:17 | 14:31:32 | all 0.0 | `2-idle.txt` |
| 2.3 stop plan, then `cluster stop --apply --parallel` | 14:32:23 | 14:32:30 | 0; four nodes `containers=0 apps=0` | `2-stop.txt`, `2-stop-plan.txt` |
| 3 relay, head detached at `90771bb02 dirty=0` | 14:34:34 | 14:34:37 | bundle okay | `3-relay.txt` |
| 4.1 dry-run | 14:34:37 | 14:34:37 | 0 | `4-dry-run.txt` |
| 4.2 run 1 | 14:34:37 | 14:35:19 | 0; exit 0, 41.6 s | `4-run1.txt`, `run1/` |
| 4.3 run 2 | 14:36:45 | 14:37:25 | 0; exit 0, 39.5 s | `4-run2.txt`, `run2/` |
| 4.4 judge (before the control; it reads run 1 and run 2 only) | 14:37:26 | 14:37:26 | 0, `mixed` | `5-judge.txt` |
| 4.6 control: archive, sha256, dry-run; my gate misfired, nothing started | 14:37:25 | 14:37:25 | | `4-ctl.txt`, `ctl-dry-run.txt` |
| 4.6 control run | 14:37:56 | 14:38:35 | 0; exit 0, 39.1 s | `4-ctl.txt`, `ctl1/` |
| 6.1 head back at `3b6d47277 dirty=0` | 14:39:42 | 14:39:45 | 0 | `6-restore.txt` |
| 6.2 `cluster start --replace --apply` | 14:39:45 | 14:41:18 | 0; API ready at +81.0 s, cluster ready +81.3 s | `6-restore.txt` |
| 6.4 verify | 14:41:18 | 14:41:33 | doctor 0 | `7-verify.txt` |
| 6.5 hold refreshed (heartbeat, note, rule) | 14:43:03 | 14:43:03 | | `8-hold.txt` |
| hold read back after a heartbeat; four nodes, health, in flight | 14:44:21 | 14:44:23 | heartbeat 14:44:21Z | `8-hold.txt` |

- From the rebased T+0 (14:30:40Z) to production up: 10 min 37 s; from the first T+0 (14:27:09Z): 14 min 08 s,
  of which 3 min 28 s was the question. Every step finished far inside its two-times line; T+45 was not
  reached and no step was skipped. The three probe runs took 2 min 00 s of the 8 min 54 s.
- The longest gaps between steps were this worker's reading time: stop to relay 2 min 04 s, run 1 to run 2
  1 min 26 s (the first-point checks), control to 6.1 1 min 07 s.

## What the runs said

1. `setup`: `NVIDIA GB10`, `l2_bytes` 25165824, `torch 2.13.0+cu130`, `"events": false`, `"timing": "replay"`
   (the note line carries the `AcceleratorError`), `"states": ["off", "on"]`, prefetch `tilelang`, grid 2,
   block 32, chunk 65536, declared. The same in run 1, run 2 and the control.
2. Bits: 12 `bits` lines a run, every one `"differs_at": []`, every `down` and `filled` value `0.0`,
   `non_route_differs_at: []`, no `differs` entry, no `error` line, in all three runs. The stock kernels' down
   output is bit-equal down alone and with the fill in flight, on the routes' rows.
3. The first point (16 rows, G 6), checked before run 2 started: bits equal; timing `replay`; `down_b_us`
   57.86 against `down_a_us` 54.91 (off) and 49.19 against 43.74 (on); `read_b_us` 65.37 against the cold
   read 60.50 (off) and 14.26 (on: the filled buffer read from L2). No number without the breaker existed
   before this window; the control below is that number.
4. Both states captured and replayed five graphs a point, R, A, B, B0 and B1 (`on` too, which window1 never
   reached). Each run: 12 `point` lines and
   `{"case": "done", "status": 0, "points": 12, "bit_mismatches": 0}`.
5. Exit status 3 did not occur: the image's prefetch kernel compiled and ran in the lab container.

## `judge.py` over run 1 and run 2 (`5-judge.txt`, verbatim after its two path lines)

```text
series  G rows state |      a_us      b_us  b-vs-a     % |  a GB/s  b GB/s  read GB/s |
     2   6    2 off  |    40.13    39.80       =     0.8 |   227.0   230.5      200.7 | near the ceiling
     2   6    2 on   |    37.76    40.20       =    -6.5 |   234.3   227.8      198.0 | near the ceiling
     2  12    4 off  |    76.95    78.74    slow    -2.3 |   239.1   230.8      196.7 | near the ceiling
     2  12    4 on   |    84.49    96.61       =   -14.3 |   236.4   235.4      197.0 | near the ceiling
     2  24    8 off  |   151.89   153.62       =    -1.1 |   240.9   241.3      197.0 | near the ceiling
     2  24    8 on   |   153.73   153.65       =     0.1 |   239.3   238.4      191.2 | near the ceiling
     2  36   12 off  |   228.24   228.64       =    -0.2 |   240.7   239.8      197.6 | near the ceiling
     2  36   12 on   |   224.69   231.72       =    -3.1 |   237.3   236.5      194.9 | near the ceiling
     2  48   16 off  |   307.61   304.28       =     1.1 |   236.7   240.2      198.8 | near the ceiling
     2  48   16 on   |   310.05   310.17       =    -0.0 |   236.4   236.2      196.4 | near the ceiling
     2  96   32 off  |   610.09   620.90       =    -1.8 |   240.9   235.8      199.5 | near the ceiling
     2  96   32 on   |   646.41   629.94       =     2.5 |   234.1   232.3      192.9 | near the ceiling
    16   6   16 off  |    55.10    57.41    slow    -4.2 |   166.7   158.2      198.3 | under the ceiling
    16   6   16 on   |    43.92    49.32    slow   -12.3 |   209.3   186.1      193.5 | near the ceiling
    16  12   32 off  |   110.57   106.76  faster     3.4 |   165.8   173.1      194.5 | near the ceiling
    16  12   32 on   |   106.61   102.07  faster     4.3 |   172.4   179.9      193.3 | near the ceiling
    16  24   64 off  |   216.44   206.47  faster     4.6 |   169.7   181.0      188.5 | near the ceiling
    16  24   64 on   |   225.32   220.74  faster     2.0 |   163.5   167.0      191.8 | near the ceiling
    16  36   96 off  |   303.74   291.17  faster     4.1 |   181.9   188.2      194.9 | near the ceiling
    16  36   96 on   |   318.53   315.24       =     1.0 |   172.6   174.4      198.6 | near the ceiling
    16  48  128 off  |   389.26   377.44  faster     3.0 |   188.2   194.6      185.7 | near the ceiling
    16  48  128 on   |   407.64   407.22       =     0.1 |   181.6   180.1      191.4 | near the ceiling
    16  96  256 off  |   722.25   722.68       =    -0.1 |   204.2   201.8      201.1 | near the ceiling
    16  96  256 on   |   744.83   742.99       =     0.2 |   196.7   197.3      201.5 | near the ceiling
{
 "fit_g": 16,
 "floor": 0.02,
 "comparisons": 8,
 "clearly_faster": 2,
 "clearly_slower": 3,
 "points": [
  [
   2,
   6,
   "off",
   "="
  ],
  [
   2,
   6,
   "on",
   "="
  ],
  [
   2,
   12,
   "off",
   "slow"
  ],
  [
   2,
   12,
   "on",
   "="
  ],
  [
   16,
   6,
   "off",
   "slow"
  ],
  [
   16,
   6,
   "on",
   "slow"
  ],
  [
   16,
   12,
   "off",
   "faster"
  ],
  [
   16,
   12,
   "on",
   "faster"
  ]
 ],
 "verdict": "mixed: (b) differs from (a) beyond the spread in some points only; read the table"
}
```

## Readings (microseconds a launch: the tip, mean of run 1 and run 2 ± half their difference)

`*` marks a half-spread above 2 % of the mean.

| series | G | rows | state | down_a_us | down_b_us | gu_b_us | read_cold_us | read_b_us |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 6 | 2 | off | 40.13 ±0.20 | 39.80 ±0.09 | 85.66 ±0.03 | 59.93 ±0.13 | 55.15 ±0.23 |
| 2 | 6 | 2 | on | 37.76 ±1.32* | 40.20 ±0.02 | 80.23 ±1.22 | 62.14 ±1.52* | 17.14 ±0.17 |
| 2 | 12 | 4 | off | 76.95 ±0.37 | 78.74 ±0.59 | 157.53 ±0.47 | 60.70 ±0.30 | 57.03 ±0.38 |
| 2 | 12 | 4 | on | 84.49 ±7.05* | 96.61 ±18.83* | 157.06 ±1.41 | 62.66 ±1.74* | 42.38 ±18.63* |
| 2 | 24 | 8 | off | 151.89 ±0.10 | 153.62 ±1.88 | 308.54 ±0.07 | 61.01 ±0.10 | 56.25 ±1.79* |
| 2 | 24 | 8 | on | 153.73 ±0.70 | 153.65 ±0.05 | 310.25 ±0.88 | 62.31 ±0.45 | 28.33 ±0.18 |
| 2 | 36 | 12 | off | 228.24 ±0.02 | 228.64 ±0.44 | 461.11 ±0.12 | 60.66 ±0.06 | 38.28 ±18.82* |
| 2 | 36 | 12 | on | 224.69 ±6.73* | 231.72 ±0.52 | 450.12 ±7.70 | 69.39 ±7.81* | 25.34 ±0.22 |
| 2 | 48 | 16 | off | 307.61 ±1.77 | 304.28 ±0.67 | 614.12 ±0.17 | 60.36 ±0.00 | 8.25 ±48.22* |
| 2 | 48 | 16 | on | 310.05 ±0.22 | 310.17 ±0.06 | 608.34 ±0.00 | 61.09 ±0.00 | 23.23 ±0.20 |
| 2 | 96 | 32 | off | 610.09 ±2.05 | 620.90 ±0.35 | 1221.54 ±0.17 | 60.33 ±0.17 | 66.25 ±0.34 |
| 2 | 96 | 32 | on | 646.41 ±20.63* | 629.94 ±0.60 | 1208.94 ±4.78 | 66.97 ±4.76* | -25.90 ±60.93* |
| 16 | 6 | 16 | off | 55.10 ±0.20 | 57.41 ±0.45 | 90.78 ±0.05 | 60.55 ±0.05 | 64.81 ±0.55 |
| 16 | 6 | 16 | on | 43.92 ±0.18 | 49.32 ±0.13 | 82.69 ±0.03 | 61.97 ±0.06 | 14.04 ±0.22 |
| 16 | 12 | 32 | off | 110.57 ±0.11 | 106.76 ±0.98 | 169.97 ±0.31 | 61.92 ±0.22 | 61.31 ±0.17 |
| 16 | 12 | 32 | on | 106.61 ±0.42 | 102.07 ±0.31 | 167.31 ±0.50 | 62.17 ±0.11 | 9.02 ±0.12 |
| 16 | 24 | 64 | off | 216.44 ±0.70 | 206.47 ±4.19* | 343.80 ±0.88 | 63.59 ±0.06 | 59.83 ±1.90* |
| 16 | 24 | 64 | on | 225.32 ±1.30 | 220.74 ±1.41 | 338.51 ±0.97 | 62.83 ±0.25 | 21.12 ±1.05* |
| 16 | 36 | 96 | off | 303.74 ±1.71 | 291.17 ±0.66 | 492.86 ±0.37 | 61.70 ±0.12 | 50.84 ±1.18* |
| 16 | 36 | 96 | on | 318.53 ±0.23 | 315.24 ±0.31 | 488.81 ±0.14 | 60.45 ±0.05 | 27.75 ±0.12 |
| 16 | 48 | 128 | off | 389.26 ±0.08 | 377.44 ±1.05 | 645.90 ±0.18 | 64.47 ±0.15 | 49.17 ±1.30* |
| 16 | 48 | 128 | on | 407.64 ±4.26 | 407.22 ±0.47 | 644.39 ±1.44 | 61.19 ±1.51* | 32.91 ±0.25 |
| 16 | 96 | 256 | off | 722.25 ±4.90 | 722.68 ±3.28 | 1276.28 ±0.02 | 59.58 ±0.10 | 52.87 ±5.55* |
| 16 | 96 | 256 | on | 744.83 ±0.25 | 742.99 ±0.49 | 1271.18 ±0.37 | 59.53 ±0.01 | 32.09 ±1.29* |

The fill's cost to the chain, the same means:

| series | G | rows | down_a_us, on less off | down_b_us, on less off | gu_b_us, on less off | read_b_us, on |
| --- | --- | --- | --- | --- | --- | --- |
| 2 | 6 | 2 | -2.38 | +0.40 | -5.42 | 17.14 |
| 2 | 12 | 4 | +7.54 | +17.87 | -0.48 | 42.38 |
| 2 | 24 | 8 | +1.84 | +0.02 | +1.71 | 28.33 |
| 2 | 36 | 12 | -3.55 | +3.08 | -10.98 | 25.34 |
| 2 | 48 | 16 | +2.44 | +5.88 | -5.78 | 23.23 |
| 2 | 96 | 32 | +36.33 | +9.04 | -12.60 | -25.90 |
| 16 | 6 | 16 | -11.18 | -8.09 | -8.09 | 14.04 |
| 16 | 12 | 32 | -3.96 | -4.69 | -2.66 | 9.02 |
| 16 | 24 | 64 | +8.88 | +14.28 | -5.29 | 21.12 |
| 16 | 36 | 96 | +14.79 | +24.06 | -4.06 | 27.75 |
| 16 | 48 | 128 | +18.38 | +29.77 | -1.51 | 32.91 |
| 16 | 96 | 256 | +22.58 | +20.30 | -5.11 | 32.09 |

A negative `read_b_us` is a difference under the graph time's noise, as the record says. In `on`,
`read_b_us` is 9 to 33 µs against a cold read of 59 to 65 µs at every 16-row point: the filled buffer's lines
survive (b)'s chain.

## The control round (4.6): `cae77d473`'s bundle, no breaker, one run

`4-ctl.txt`: `ls` is `candidate.json judge.py lowg_down.py`; the two `sha256sum` lines are
`e8c010e524b0aa96fc24523dc7c54dc404a8a5285440bad590aa196d825ccf69` (control) and
`c4f32551cd8639e7ec39ee20e319f50ee738b7648c77ba61894aeee269bc6468` (tip); `checkout dirty=0`; the dry-run's
mount is
`/home/colin/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/lowg_down.py:/b/lowg_down.py:ro`
and `dry-run rc=0`; `no probe process` before and after; `ctl rc=0`, `exit` 0, 39.1 s, 12 points,
`bits: all equal`, `no error lines`, 14 `replay` lines, `done` status 0. The digest the brief asks for,
verbatim:

```text
run1 G 6 {'off': {'down_a_us': 54.91, 'down_b_us': 57.86}, 'on': {'down_a_us': 43.74, 'down_b_us': 49.19}}
run1 G 36 {'off': {'down_a_us': 302.03, 'down_b_us': 291.84}, 'on': {'down_a_us': 318.3, 'down_b_us': 314.93}}
run2 G 6 {'off': {'down_a_us': 55.3, 'down_b_us': 56.96}, 'on': {'down_a_us': 44.1, 'down_b_us': 49.45}}
run2 G 36 {'off': {'down_a_us': 305.45, 'down_b_us': 290.51}, 'on': {'down_a_us': 318.77, 'down_b_us': 315.54}}
ctl1 G 6 {'off': {'down_a_us': 53.5, 'down_b_us': 48.98}, 'on': {'down_a_us': 57.14, 'down_b_us': 49.33}}
ctl1 G 36 {'off': {'down_a_us': 302.69, 'down_b_us': 291.12}, 'on': {'down_a_us': 304.23, 'down_b_us': 313.18}}
```

The same numbers as differences. The brief's reading: the tip's `down_b_us` less the control's is the overlap
the breaker cuts; recorded with no threshold.

| 16 rows | state | reading | tip, mean of run 1 and run 2 | control, one run | tip less control | (b) against (a): tip | control |
| --- | --- | --- | --- | --- | --- | --- | --- |
| G 6 | off | down_a_us | 55.10 | 53.50 | +1.60 (+3.0 %) | -4.2 % | +8.4 % |
| G 6 | off | down_b_us | 57.41 | 48.98 | +8.43 (+17.2 %) |  | |
| G 6 | off | gu_b_us | 90.78 | 90.20 | +0.58 (+0.6 %) |  | |
| G 6 | off | read_b_us | 64.81 | 57.14 | +7.67 (+13.4 %) |  | |
| G 6 | on | down_a_us | 43.92 | 57.14 | -13.22 (-23.1 %) | -12.3 % | +13.7 % |
| G 6 | on | down_b_us | 49.32 | 49.33 | -0.01 (-0.0 %) |  | |
| G 6 | on | gu_b_us | 82.69 | 85.34 | -2.65 (-3.1 %) |  | |
| G 6 | on | read_b_us | 14.04 | 17.08 | -3.04 (-17.8 %) |  | |
| G 36 | off | down_a_us | 303.74 | 302.69 | +1.05 (+0.3 %) | +4.1 % | +3.8 % |
| G 36 | off | down_b_us | 291.17 | 291.12 | +0.05 (+0.0 %) |  | |
| G 36 | off | gu_b_us | 492.86 | 494.13 | -1.27 (-0.3 %) |  | |
| G 36 | off | read_b_us | 50.84 | 55.07 | -4.23 (-7.7 %) |  | |
| G 36 | on | down_a_us | 318.53 | 304.23 | +14.30 (+4.7 %) | +1.0 % | -2.9 % |
| G 36 | on | down_b_us | 315.24 | 313.18 | +2.06 (+0.7 %) |  | |
| G 36 | on | gu_b_us | 488.81 | 492.14 | -3.33 (-0.7 %) |  | |
| G 36 | on | read_b_us | 27.75 | 27.21 | +0.54 (+2.0 %) |  | |

- `down_b_us`: with the breaker (b)'s down reads +8.43 µs a launch more at G 6 with the fill off and -0.01 µs
  with it on; at G 36, +0.05 µs and +2.06 µs. Of the two points read, the breaker moves `down_b_us` at G 6
  with the fill off only.
- In the control (b) is faster than (a) at G 6 in both states (off +8.4 %, on +13.7 %); with the breaker (b) is
  slower in both (off -4.2 %, on -12.3 %). At G 36 the two bundles agree.
- **Read with care:** the sign flip at G 6 `on` is (a)'s doing, not (b)'s. (b) reads the same in both bundles
  (49.32 against 49.33 µs) while (a) reads 43.92 µs with the breaker and 57.14 µs without; at G 36 `on`
  (a) reads the other way, +14.30 µs. (a)'s graphs differ between the two bundles by the breaker alone, and
  the tip's two runs agree at those two readings to ±0.18 and ±0.23 µs. One control run cannot say whether
  that is the `on` state's run-to-run variation (the 2-row series shows some: G 12 `on` `down_b_us` ±18.83 µs,
  G 96 `on` `down_a_us` ±20.63 µs) or the breaker's. The control is not in `judge.py`'s verdict.

## Restore evidence (`6-restore.txt`, `7-verify.txt`, `8-hold.txt`)

- `cluster start`: `live: stopped: 4 nodes, TP4, context 716,800, KV 10.5 GiB, image spark-ds41f:1201,
  started from config/cluster.json`; `API ready at +81.0s`; `cluster ready; memory guards are active on all
  nodes (+81.3s)`; `start rc=0`.
- Four nodes: `3b6d47277 dirty=0`; `image spark-ds41f:1201
  sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`;
  `SPARK_DS41F_PREFILL_CHUNK_TIER=8192` and no `VLLM_SERVER_DEV_MODE`; the binds
  `/home/colin/nvmodels:/hub:ro` and `/home/colin/nvmodels/spark-ds41f/cache:/cache:rw` and no other (the
  head lists the cache first); `docker ps`: `spark-ds41f spark-ds41f:1201 Up About a minute`.
- The head log has the `8192-token tier` line (14:41:17). `health 200`, `models 200`.
- In flight before the stop and after the restore: `vllm:num_requests_running` and
  `vllm:num_requests_waiting` (lines with the `engine="0",model_name="deepseek-v4.1-flash"` labels) `0.0`.
- `doctor --live`: the site's six `WARN: recommend:` lines, then `configuration OK; live cluster matches with 6
  warnings`, rc 0. The whole output is in `7-verify.txt`.
- No `sonar`, `bin/spark` or `scripts/lab.py` process on any node; `containers=0` on the head before the start.
- Rollback (6.3) not needed. The watchdog was `inactive` before and after: neither stopped nor started.
- The hold is kept for the coordinator: holder unchanged, `heartbeat` 14:44:21Z, the note carries both
  windows (window1 restored 13:19:36Z, window2 restored 14:41:17Z); `hold.py` (pid 3540619) still refreshes it.

## Deviations, with reasons

1. **Precheck: two items off the brief's table; asked before touching the cluster** (`1b-ask.json`). The head's
   `~/spark-hold.json` existed, window1's (holder "… via worker ctx_58a4fd079b78", written 13:14:20Z, rule
   "Production is up again"), with its `hold.py` (pid 3540619) heartbeating every 60 s; so the probe-process
   line listed that `hold.py`. `~/spark-request.json` was absent and every other item matched. Ruling: continue
   under that hold, no second heartbeat, T+0 rebased to the resume moment, receipts to `runs/window2/`, the
   note to carry both windows.
2. 2.2 as written: the holder rewritten to `ctx_736752f29b13`, then rc 3 at the script's own guard ("a hold.py
   already runs: not starting another"). `since` is the template's `$(date)`, 14:30:40Z (window1's was
   13:14:20Z).
3. 2.3: the stop plan was read first without `--apply` and gated on `live: running: 4 nodes … image
   spark-ds41f:1201` before the apply (`2-stop-plan.txt`), as AGENTS.md asks.
4. The bundle was built on the Mac and copied to the head's `/tmp` before the stop (a file outside the
   checkout), in parallel with the idle check.
5. The three `kernel-local` runs ran under `timeout -k 10` (820 s, 470 s, 470 s): the brief's two-times lines
   as hard guards. None fired.
6. Chained with gates that stop the chain: relay → dry-run → run 1; run 2 → judge; 6.1 → 6.2 → 6.4. So the judge
   (4.4) ran before the control round (4.6).
7. **The control round was not started by its chain.** My gate looked for `dry-run rc=0` inside
   `ctl-dry-run.txt`, a line `tee` never writes there. Its preconditions had all matched in the same receipt
   (the two sha256 lines, the mount path, rc 0, `no probe process`, `checkout dirty=0`). It then ran once,
   unedited, 14:37:56Z to 14:38:35Z. Cost: 30 s.
8. "The first point first" (4.2) was read after run 1 had run all 12 points (41.6 s): `kernel_local` captures
   the probe's output with `subprocess.run` and writes `output.txt` when the process exits, so there is nothing
   to read mid-run. The five checks passed before run 2 started.
9. My digest in `4-run1.txt` prints `None` for `replay_us_min_us`: the key is `replay_min_us`. A fault of the
   digest only; `run1/output.txt` holds the minima.
10. Receipts the brief did not name: `2-hold.txt`, `2-stop-plan.txt`, `ctl-dry-run.txt`, `8-hold.txt`,
    `1b-ask.json`. `hb.log` is fetched as `hb.log.txt` (the repository ignores `*.log`). `9-final.txt` is a
    last read at 14:52:07Z (health 200, in flight 0.0 and 0.0, heartbeat 14:51:21Z, watchdog `inactive`); its
    `zsh -c …` line under `pgrep` is the shell carrying the command (my echo text held the pattern), not a process.
11. 6.1's gate compared the full sha and an empty porcelain on all four nodes, no probe process and
    `containers=0` on the head before `cluster start`. 6.4 added the in-flight reading.
12. 6.5: besides `heartbeat` and `note` (the chain, as the coordinator asked), the `rule`'s second sentence now
    says production is up; it said "Production is stopped". The holder still starts with "大都督".
13. This window's receipts replaced window1's same-named files in the Mac's `~/rt1204/` and on the head's
    `~/rt1204/run1/` (the brief's paths; the ruling allows the latter). Window1's files under `runs/` are
    untouched (`runs/run1/output.txt` is still `cc2e7b78…`).

Not done: the rollback, the watchdog. No step was skipped.

## Left on the head (all outside the checkout)

`~/spark-hold.json` (the coordinator removes it; `hold.py` exits by itself once it is gone),
`~/rt1204/` (`hold.py`, `hb.log`, `run1/`, `run2/`, `ctl1/`, `ctl/`, `2-stop-plan.txt`, `ctl-dry-run.txt`),
`~/.cache/spark-lab/compile/tilelang-lowg-down-1201`, the ref `refs/heads/site/lowg-probe` at `90771bb02`,
and `/tmp/spark-lab-gpu.lock` (`kernel-local`'s empty lock file).
