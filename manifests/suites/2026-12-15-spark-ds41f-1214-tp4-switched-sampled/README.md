# suites/2026-12-15-spark-ds41f-1214-tp4-switched-sampled

The `sampled` suite on the 1214 weights, served from the production image `spark-ds41f:1201`
(image id `sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f`) on the
spark-eb1a site (`oneshot-switched`), second qualification window of 2026-12-15 (run `1214-b3`,
2026-12-15T11:27:48+00:00 to 2026-12-15T11:49:19+00:00). Suite digest `ab647d385024` on this run and
on the 1201 reference. Served from the dev arm (`metadata.identity.cluster_config`
`experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json`, the production-shape arm plus `VLLM_SERVER_DEV_MODE=1`), as the
1201 reference was from `tp4-switched-dev-8192.json`. The window commit the nodes ran is `98bdf8854d76d178033f79dc402e18c73de809b8`
on `aotsukiqx/ds1214-suites-window` (that branch is now at `a495e833a200`, with its post-window
corrections; task `experiments/2026-12-15-ds1214-qualification/suites-window-brief.md`,
steps 4.3 and 4.4: `--suite sampled --compare manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled --allow-mismatch --cool-below 60 --cool-timeout 900`).
This is a record of new weights on an unchanged stack: the window's hard line was 10 % below the 1201
reference at each step; every row is above it (`suite_lines.py` `lines rc=0`).

## Data

| file | source |
| --- | --- |
| `c1.json`, `c16.json`, `c8.json`, `conditions.json`, `suite.json` | `~/rt1215w2/head/1214-sampled/1214-b3/<file>` on the Mac (window 2's receipt copy, `5.3` of its brief), copied byte for byte on 2026-12-15. The originals stay in `~/rt1215w2/`. These Mac copies are the only copy of window 2's suite data: the window branch holds the brief, not the receipts. |
| `release-table.txt` | generated on the Mac on 2026-12-15, see below |
| `README.md` | this file |

## release-table.txt

Generated on the Mac in the form window 2 used on the head node (`~/rt1215w2/blocks/tables.sh`),
reading the receipt copy and the recorded 1201 reference:

```sh
python3 scripts/sonar_table.py --suites-dir ~/rt1215w2/head 1214-sampled 1214-b3 manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled </dev/null; echo "table rc=$?"
```

Output saved whole; the last line is `table rc=0`. It is identical, line for line, to the
corresponding table in `~/rt1215w2/5-tables.txt` (the table the window generated on the head node),
without its `table rc=` line. Sonar at the lock's revision (`config/sonar.json`, `d430736ed3af`);
`scripts/sonar_table.py` identical between `site/on-main` and the window commit.

## The run (output tok/s, read from the step files)

Reference column: the 1201 record's label, `manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled`.

| step | 1201 reference | 1214 | change | ±95 % of the run | step |
| --- | ---: | ---: | ---: | ---: | --- |
| `c16` | 269.663 | 270.913 | +0.46% | ±0.73% (sd 2.768, n 10) | exit 0, 368.9 s |
| `c8` | 204.860 | 202.827 | -0.99% | ±1.37% (sd 3.876, n 10) | exit 0, 366.1 s |
| `c1` | 84.463 | 85.803 | +1.59% | ±2.28% (sd 2.732, n 10) | exit 0, 362.1 s |

One boot only (the window ran each suite once). Boot-to-boot spread is not measured for these two
suites on 1214; the two release-suite boots of window 1
(`../2026-12-15-spark-ds41f-1214-tp4-switched/README.md`) differ by −0.25 % at c16 and −0.18 % at c8.
