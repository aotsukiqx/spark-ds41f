# suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled

The `sampled` suite of the release `spark-ds41f-1214-copy31`: the copy31 image `spark-ds41f:copy31-image-1` (image id
`sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`) with its seven switches on, serving the 1214 weights on the spark-eb1a site. Suite digest
`ab647d3850241f3f49fb40fe9ba0408871dc705aea75e46cc1e99be82162a1cc` on this run and on the 1214 reference. Run `arm1` (2026-12-16T05:05:12+00:00 to
2026-12-16T05:27:10+00:00) in the candidate window of 2026-12-15/16 (`experiments/2026-12-16-copy31-image/window-brief.md`, step
6.7; window commit `dd2b2478618de714819ca39d97a10e98d5d7b20b`). Served from the dev arm
`experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json` (the release's production shape plus
`VLLM_SERVER_DEV_MODE=1`), as the 1214 reference was from its dev arm.

## Data

| file | source |
| --- | --- |
| `c1.json`, `c16.json`, `c8.json`, `conditions.json`, `suite.json` | `~/rt1216ci/head/suites/sampled/arm1/<file>` on the Mac that ran the window, byte for byte |
| `release-table.txt` | `python3 scripts/sonar_table.py --suites-dir <tmp>/suites copy31-sampled arm1 manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched-sampled </dev/null; echo "table rc=$?"` on the Mac on 2026-12-16 (run `copy31-sampled`, label `arm1`); output saved whole, the last line `table rc=0` |
| `README.md` | this file |

Sampled is a record, judged by nobody: each step ran once.

| step | 1214 reference | arm1 | arm1 vs ref |
| --- | ---: | ---: | ---: |
| `c16` | 270.913 | 273.600 | +0.99% |
| `c8` | 202.827 | 209.233 | +3.16% |
| `c1` | 85.803 | 86.187 | +0.45% |

Step seconds: c16 370, c8 366, c1 363.
