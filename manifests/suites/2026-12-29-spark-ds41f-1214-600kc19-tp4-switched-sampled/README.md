# suites/2026-12-29-spark-ds41f-1214-600kc19-tp4-switched-sampled

The `sampled` suite of the release `spark-ds41f-1214-600kc19`: one boot, one record, for the same reason as the
single-stream record — the item-174 window's skip ladder dropped the second boots of the companion suites
(brief §12; T+313 of the 360-minute hard line). Receipts `head/suites/rel-sampled/cand/`
(2026-12-29T00:13:23Z to 00:39:41Z, rc=0). Suite digest `ab647d3850241f3f49fb40fe9ba0408871dc705aea75e46cc1e99be82162a1cc`;
the copy31 sampled record is the reference.

## Data

| file | source |
| --- | --- |
| `c1.json`, `c16.json`, `c8.json`, `conditions.json`, `suite.json` | the first boot, `cand`, byte for byte; no `model.json.gz` |
| `release-table.txt` | generated on the Mac on 2026-12-29, see below |
| `README.md` | this file |

## release-table.txt

```sh
python3 scripts/sonar_table.py . --suites-dir <receipts>/head/suites/rel-sampled cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`.

## Known gap: no second boot

Same as the single-stream record: the directory exists with its step JSONs, which is what the release tests read;
the two-boot convention is not met and a second boot would be a new window's measurement.
