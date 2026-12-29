# suites/2026-12-29-spark-ds41f-1214-600kc19-tp4-switched-single-stream

The `single-stream` suite of the release `spark-ds41f-1214-600kc19`: one boot, one record. The item-174 window
measured the companion suites on boot 1 only — the timetable's skip ladder (brief §12) dropped the second boots
of `single-stream` and `sampled` at T+313 of the 360-minute hard line — so this directory holds the first boot's
JSON (receipts `head/suites/rel-single-stream/cand/`, 2026-12-29T00:06:23Z to 00:13:12Z, rc=0). Suite digest
`7c59b27e8503a6bec126b02a58756995b0d16fec42c28989519d567b67eaaefb`; the copy31 single-stream record
(`manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream`) is the reference.

## Data

| file | source |
| --- | --- |
| `c1.json`, `conditions.json`, `suite.json` | the first boot, `cand`, byte for byte; no `model.json.gz` |
| `release-table.txt` | generated on the Mac on 2026-12-29, see below |
| `README.md` | this file |

## release-table.txt

```sh
python3 scripts/sonar_table.py . --suites-dir <receipts>/head/suites/rel-single-stream cand manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`. One boot only, so the table's last column is the candidate
against the recorded copy31 boot with no boot-to-boot repeat.

## Known gap: no second boot

The gate the release tests run (`test_generated_docs_and_pages_match_manifests` → `render_docs.collect_manifest_data`)
needs this directory to exist and to hold a `c1.json` (render_docs.py falls back to
`<stem>-single-stream/c1.json` when the release suite carries no c1 of its own); one boot satisfies it. The
copy31-era convention of taking the second boot's JSON is not met here and never can be from these receipts: a
second single-stream boot for this release would be a new window's measurement, not a receipt. Recorded as-is.
