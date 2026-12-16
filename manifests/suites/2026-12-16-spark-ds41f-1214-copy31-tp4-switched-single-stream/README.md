# single-stream: spark-ds41f-1214-copy31 against the recorded 1214

The `single-stream` suite of `spark-ds41f-1214-copy31` (`spark-ds41f:copy31-image-1`, image
`b159c80f8a3a`, the 1214 weights, the seven copy31 switches set, production shape, no dev mode),
run in the switch window on 2026-12-16 (step 5.6 of `experiments/2026-12-16-copy31-release/window-brief.md`
at `5fce41e4b`), compared with the recorded 1214 reference
(`manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched-single-stream`). The suite definition
is the same file in both records (`suite_sha256 7c59b27e8503`).

## Result

| metric | 1214 (recorded, boot b3) | 1214-copy31 | change | verdict |
|---|---|---|---|---|
| output tok/s | 87.473 | 87.847 | +0.43% (±3.00%) | same |
| decode tok/s, paired | 87.637 | 88.054 | +0.29% (±0.66%) | same |
| engine steps/s | 36.057 | 37.303 | +3.46% (±1.53%) | better |
| TTFT, paired (s) | 0.110 | 0.105 | -4.32% (±0.59%) | better |

One boot of the candidate (label `copy31`), 102 requests paired in both windows. The copy31
switches move the step, not the single-stream output rate: rows a step -9.20%, row yield +6.90%,
steps/s +3.46%, output tokens a step -2.93%. The output rate stays within its interval. The
throughput this release adds is at concurrency (`release-eb1a`: c16 +0.96%, c8 +1.78%, poisson
decode +4.17%, the same window's `ref-gate`), not on one stream.

## Files

| file | origin |
|---|---|
| `c1.json`, `conditions.json`, `suite.json` | the window's output, byte-identical to `~/rt1216sw/head/suites/single-stream/copy31/` on the coordinator's Mac |
| `release-table.txt` | generated on the Mac on 2026-12-16, see below |

## release-table.txt

Generated on the Mac with the repository's table, reading the receipt copy and the recorded 1214
reference (the receipt copy keeps the window's own layout, `single-stream/copy31/`):

```sh
SPARK_DS41F_SONAR=<the Sonar checkout at the lock's revision, d430736ed3af> \
python3 scripts/sonar_table.py --suites-dir ~/rt1216sw/head/suites single-stream copy31 \
  manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched-single-stream </dev/null; echo "table rc=$?"
```

`table rc=0`. Sonar at the lock's revision (`config/sonar.json`, `d430736ed3af`).
