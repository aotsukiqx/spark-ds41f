# suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched

The `release-eb1a` suite of the release `spark-ds41f-1214-copy31`: the copy31 image `spark-ds41f:copy31-image-1` (image id
`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`; vLLM 0875 + 0876 on the 1201 image's stack) with its seven switches on, serving the 1214
weights on the spark-eb1a site (spark-eb1a, spark-141e, spark-a89f, spark-2fe7; `oneshot-switched`). Suite digest
`4dd968266cebc258fd7175c16c5e1043306135d5ec458707cc665b7ea1350923` on both boots and on the 1214 reference. Measured in the candidate window of 2026-12-15/16
(`experiments/2026-12-16-copy31-image/window-brief.md`, steps 6.6 and 6.7; window commit
`dd2b2478618de714819ca39d97a10e98d5d7b20b` on `aotsukiqx/copy31-image-prep`, now on `site/on-main`). This directory is the
release's reference record; the same-day control of that window and Arm 1's gate against it are the window's
record, not this one.

## Data

| file | source |
| --- | --- |
| `c16.json`, `c8.json`, `conditions.json`, `grid.json`, `poisson.json`, `prefill.json`, `stall-3.json`, `stall-11.json`, `stall-15.json`, `suite.json` | the second boot, `arm1-b2`: `~/rt1216ci/head/suites/rel/arm1-b2/<file>` on the Mac that ran the window (the head's `~/rt1216ci/suites/rel/arm1-b2/`, fetched in the window's step 8), byte for byte. As in the 1214 and 1201 records, the second boot is the record; `model.json.gz` stays in the receipts, not here. |
| `release-table.txt` | generated on the Mac on 2026-12-16, see below |
| `README.md` | this file |

Both boots were served from the dev arm `experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json`
(`suite.json` `metadata.identity.cluster_config`): the release's production shape plus `VLLM_SERVER_DEV_MODE=1`, which the
engine grid needs and production does not carry. Commands: the window brief's 6.6 and 6.7
(`--suite release-eb1a --compare none --allow-mismatch --cool-below 60 --cool-timeout 900`).

## release-table.txt

The ten JSON files were laid out as a suite run under a temporary directory (`<tmp>/suites/copy31/arm1-b2/`,
run `copy31`, label `arm1-b2`) and compared against the recorded 1214 reference, in the form the 1214 record
used:

```sh
python3 scripts/sonar_table.py --suites-dir <tmp>/suites copy31 arm1-b2 manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`. Sonar at the lock's revision (`config/sonar.json`,
`d430736ed3af`), `scripts/sonar_table.py` identical between `site/on-main` and the window commit.

`release-table-vs-4096.txt` is not generated: the 1201 record's file compares its 8,192 prefill tier against a
recorded 4,096-tier run, and neither the 1214 windows nor this window ran a 4,096-tier boot.

## The two boots (output tok/s, read from the step files)

Boot `arm1-b1` (2026-12-16T03:08:53+00:00 to 2026-12-16T03:57:27+00:00; receipts `rel/arm1-b1/`) and boot `arm1-b2`
(2026-12-16T03:59:47+00:00 to 2026-12-16T04:49:18+00:00; this directory). The reference column is the 1214 record
(`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched`, its boot `1214-b2`). The last column is the two Arm 1 boots against each other.

| step | 1214 reference | arm1-b1 | b1 vs ref | arm1-b2 | b2 vs ref | b1 to b2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `c16` | 274.823 | 277.660 | +1.03% | 277.503 | +0.98% | -0.06% |
| `c8` | 207.723 | 211.770 | +1.95% | 211.130 | +1.64% | -0.30% |
| `poisson` | 179.850 | 179.923 | +0.04% | 179.990 | +0.08% | +0.04% |
| prefill 32,768 tok/s | 9,321.8 | 9,313.0 | -0.09% | 9,253.7 | -0.73% | -0.64% |
| prefill 131,072 tok/s | 9,788.7 | 9,758.4 | -0.31% | 9,694.3 | -0.96% | -0.66% |
| prefill 262,144 tok/s | 9,756.2 | 9,730.7 | -0.26% | 9,666.4 | -0.92% | -0.66% |
| engine grid, decode geometric mean over 20 shapes (sonar's paired verdict) | — | — | — | -0.10% ±0.09%, better | — | — |

Step seconds (b1 / b2): model 272 / 272, grid 84 / 84, c16 369 / 369, c8 366 / 366, poisson 365 / 365, stall-3 126 / 126, stall-11 133 / 133, stall-15 129 / 130, prefill 460 / 506.
