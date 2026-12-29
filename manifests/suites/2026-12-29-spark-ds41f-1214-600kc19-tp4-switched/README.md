# suites/2026-12-29-spark-ds41f-1214-600kc19-tp4-switched

The `release-eb1a` suite of the release `spark-ds41f-1214-600kc19`: the copy31 image
`spark-ds41f:copy31-image-1` (image id `sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1`,
unchanged from spark-ds41f-1214-copy31) with its seven switches on, serving the 1214 weights on the spark-eb1a site
(spark-eb1a, spark-141e, spark-a89f, spark-2fe7; `oneshot-switched`) at the new sizing 19 streams / 600,000 context.
Suite digest `4dd968266cebc258fd7175c16c5e1043306135d5ec458707cc665b7ea1350923` on both boots (the same suite the
copy31 record ran). Measured in the item-174 window of 2026-12-28/29
(`experiments/2026-12-30-600k-c19-release/window-brief.md`, steps 6.2 and 6.6; window commit `e6f060faf565` on
`aotsukiqx/600k-c19-prep`, receipts `_receipts/1229b-600kc19-rel/` on the Mac that ran the window).

## Data

| file | source |
| --- | --- |
| `c16.json`, `c8.json`, `conditions.json`, `grid.json`, `poisson.json`, `prefill.json`, `stall-3.json`, `stall-11.json`, `stall-15.json`, `suite.json` | the second boot, `cand-again` (2026-12-29T02:11:02Z to 04:12:19Z; receipts `head/suites/rel/cand-again/`), byte for byte. As in the 1214, 1201 and copy31 records, the second boot is the record; `model.json.gz` stays in the receipts, not here. |
| `release-table.txt` | generated on the Mac on 2026-12-29, see below |
| `README.md` | this file |

Both boots were served from the kit's dev arm `experiments/2026-12-30-600k-c19-release/tp4-switched-600k-c19-dev.json`
(`suite.json` `metadata.identity.cluster_config`): the release's production shape plus `VLLM_SERVER_DEV_MODE=1`,
which the engine grid needs and production does not carry. Boot 1 (`cand`, 2026-12-28T23:07:22Z to 00:06:05Z,
rc=0) passed the suite gate clean. Boot 2's first run (2026-12-29T00:41:43Z to 02:10:02Z, rc=1) was halted by the
bench's thermal guard — `FAIL: spark-141e spent 79.3 ms in thermal slowdown` on an otherwise complete nine-step
run — and its rerun (the same one-restart quota the release rule grants a thermal halt) completed with every step
exit 0, `failed: []` and no `FAIL:` line. The archived first run rides in the window receipts
(`head/suites/rel/cand-again.attempt1-thermal/`), not here.

## release-table.txt

The ten JSON files of each boot were laid out as suite runs under a temporary directory and compared against the
recorded copy31 reference, in the form the copy31 record used (`RUN` positional is `.` because the receipts lay
runs directly under the suites dir):

```sh
python3 scripts/sonar_table.py . --suites-dir <receipts>/head/suites/rel cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched cand-again --no-reference-repeat </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`. Sonar at the lock's revision (`config/sonar.json`, `d430736ed3af`).

## The two boots (output tok/s, read from the step files)

Boot `cand` (rc=0) and boot `cand-again` (the rerun above). The reference column is the copy31 record
(`manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched`, its boot `arm1-b2`). The paired decode rows
(c16/c8) and every prefill row read same or better against it; the engine-grid rows read the boot-to-boot
movement and are the window judge's subject (12 rows worse between the two 600k boots by +0.23% to +2.30%,
`_receipts/1229b-600kc19-rel/8-judge.txt`), not this reference comparison.
