# suites/2026-12-15-spark-ds41f-1214-tp4-switched

The `release-eb1a` suite on the 1214 weights, served from the production image `spark-ds41f:1201`
(image id `sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`) on the
spark-eb1a site (spark-eb1a, spark-141e, spark-a89f, spark-2fe7; `oneshot-switched`). Suite digest
`4dd968266ceb` on both boots and on the 1201 reference. This is a record of new weights on an
unchanged stack, not a verdict against 1201: the hard line of the qualifying window was 10 % below
the 1201 reference at c8 and c16, and no row reached it.

## Data

| file | source |
| --- | --- |
| `c16.json`, `c8.json`, `conditions.json`, `grid.json`, `poisson.json`, `prefill.json`, `stall-3.json`, `stall-11.json`, `stall-15.json`, `suite.json` | the second boot, `1214-b2`: `git show e6e05d786d19:experiments/2026-12-15-ds1214-qualification/receipts/04-7-suite-b2/1214-b2/<file>` (branch `aotsukiqx/ds1214-qualification-window`), byte for byte. The window commit the nodes ran is `7a20e793d2d1613d4e20e69f281430f23d18a3f8`. `model.json.gz` stays in the receipts, not here (as in the 1201 record). |
| `release-table.txt` | generated on the Mac on 2026-12-15, see below |
| `README.md` | this file |

Both suites were served from the dev arm `experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json`
(`suite.json` `metadata.identity.cluster_config`), the production-shape arm plus
`VLLM_SERVER_DEV_MODE=1`, which the engine grid needs; the 1201 reference was served the same way
from `tp4-switched-dev-8192.json`. Commands: `experiments/2026-12-15-ds1214-qualification/window-brief.md`
at e6e05d786d19, steps 4.4 and 4.7 (`--suite release-eb1a --compare none --allow-mismatch --cool-below 60`).

## release-table.txt

The ten JSON files were laid out as a suite run under a temporary directory (`<tmp>/suites/1214/1214-b2/`,
run `1214`, label `1214-b2`) and compared against the recorded 1201 reference, in the form window 2
used (`~/rt1215w2/blocks/tables.sh`):

```sh
python3 scripts/sonar_table.py --suites-dir <tmp>/suites 1214 1214-b2 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`. Sonar at the lock's revision (`config/sonar.json`,
`d430736ed3af`), `scripts/sonar_table.py` identical between `site/on-main` and the window commit.

`release-table-vs-4096.txt` is not generated: the 1201 record's file compares its 8,192 prefill tier
against a recorded 4,096-tier run (`1201-4096-record`), and the 1214 windows ran no 4,096-tier boot.
There is no such run to compare against.

## The two boots (output tok/s, read from the step files)

Boot `1214-b1` (2026-12-15T07:20:36+00:00 to 2026-12-15T08:12:22+00:00; receipts `04-4-suite-b1/1214-b1/` at e6e05d786d19) and
boot `1214-b2` (2026-12-15T08:28:09+00:00 to 2026-12-15T09:17:58+00:00; this directory). The reference column is the 1201
record's label `1201-8192` (`manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched`). The last column
is the two 1214 boots against each other.

| step | 1201 reference | 1214-b1 | b1 vs ref | 1214-b2 | b2 vs ref | b1 to b2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `c16` | 274.937 | 275.517 | +0.21% | 274.823 | -0.04% | -0.25% |
| `c8` | 208.120 | 208.107 | -0.01% | 207.723 | -0.19% | -0.18% |
| `poisson` | 180.280 | 179.890 | -0.22% | 179.850 | -0.24% | -0.02% |
| prefill 32,768 tok/s | 9,201.8 | 9,200.8 | -0.01% | 9,321.8 | +1.30% | +1.31% |
| prefill 131,072 tok/s | 9,667.9 | 9,672.3 | +0.05% | 9,788.7 | +1.25% | +1.20% |
| prefill 262,144 tok/s | 9,574.2 | 9,639.4 | +0.68% | 9,756.2 | +1.90% | +1.21% |
| engine grid, decode geometric mean over 20 shapes (sonar's paired verdict) | — | +0.30% ±0.09%, worse | +0.30% | +0.30% ±0.09%, worse | +0.30% | −0.00% ±0.10%, same |

Step seconds (b1 / b2): model 273 / 273, grid 84 / 84, c16 370 / 371,
c8 364 / 364, poisson 366 / 366, stall-3 126 / 125,
stall-11 133 / 133, stall-15 130 / 130, prefill 521 / 490.
Every step exited 0 on both boots; no step was halted by the thermal guard. The per-step sd and
±95 % of each boot are in the step files (`summary.output_tps`). The grid row is sonar's own verdict
line `decode geometric mean (20)`: b2 against the reference is line 39 of this directory's
`release-table.txt`; b1 against the same reference and the b1-to-b2 block are in window 1's
`receipts/06-restore/6-tables.txt` at e6e05d786d19 (lines 58, 178 and 308). The per-shape `step_ms`
of both boots are in `grid.json`.
