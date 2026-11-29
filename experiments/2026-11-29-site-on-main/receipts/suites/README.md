# Release qualification receipts (2026-11-29)

Runs of the site's suites on the release candidate and on the site's `1128`, in the
window recorded in [the experiment](../README.md#release-qualification-2026-11-29-the-window-opened-0806-utc).
Scripts, logs and raw runs stay in `~/rt1129` on the head (`spark-eb1a`); the release
tables and each arm's conditions are here. The candidate's first boot is also the
release's recorded reference run, under
`manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched{,-single-stream,-sampled}/`.

- `cand-v3-halted/`: the release suite's first run on the candidate's first boot
  (`release-eb1a` v3, `--cool-below 0`). The bench's thermal guard stopped it at 131K
  repeat 1 (`spark-141e: GPU at 79 C is within 5 C of its thermal slowdown limit`);
  the model step, the grid, `c16`, `c8`, `poisson` and the three stall steps had
  completed. The model step's generated text (15 MB) is left on the head.
- `tables/`: `sonar_table.py` over `cand` (boot 1), `ref-1128` and `cand-again`
  (boot 2), one per suite.
- `ref-1128/`, `cand-again/`: each arm's `rc.txt` (step exits and times),
  `conditions.json` and `suite.json` for the three suites.
