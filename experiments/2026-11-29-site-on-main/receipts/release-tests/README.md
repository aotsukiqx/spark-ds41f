# Release tests of `spark-ds41f:onmain-c77-1` (2026-11-29)

Gate: the 174 files `config/release-tests.json` classifies as gate for this series, which
has no DFly2 patch and therefore no `tests/models/deepseek_v4_1/test_dfly2.py`
(`release_tests.py check`: 234 selected test files, gate 173, excluded 61, 0 problems;
`release-tests-gate-manifest.json` in the experiment directory).

**Result: 12,082 passed, 356 skipped, 0 failed, 0 errors**, over 18 JUnit reports
(gzipped under `xml/`, SHA-256 in `xml.sha256`; `summary.json` holds the totals,
`results.jsonl` the per-file counts of the 144 files that ran in bundles). The totals equal
upstream's own gate on candidate-77, whose series this is.

## How it ran (cluster stopped)

- 08:06 to 08:41 UTC: the kernel-lab bundle (`bundles/release-tests/`: the gate manifest
  and the runner plugins; its model mount and `DS41F_SNAPSHOT` point at the site's
  node-local 1017 checkpoint) on the head through `scripts/lab.py kernel-local`. Its first
  three chunks (30 files, 1,442 tests) completed; that sequential run was then stopped,
  because at its pace the eighteen chunks needed several hours with a cold TileLang cache.
- 08:53 to 09:19 UTC: the remaining 144 files as fifteen bundles of ten files under
  `~/spark-lab/bundles/1129/`, each run with the docker command `kernel-local --dry-run`
  prints for it, on the four nodes at once with up to four pytest processes on a node:
  head `b00` to `b03`, spark-141e `b04` to `b07`, spark-a89f `b08` to `b11`, spark-2fe7
  `b12` to `b14`. Eleven to twenty-five minutes each.
- The concurrent `b10` on spark-a89f failed: `tests/v1/worker/test_display_carveout.py`
  raised a CUDA illegal memory access, and the six files that pytest ran after it in the
  same process failed with the same sticky error (`results-b10-concurrent.jsonl`,
  `xml/spark-a89f-1129-b10-concurrent-chunk000.xml.gz`). The same ten files run alone on
  an idle spark-141e (`1129-b10r2`, 139 s) passed: 145 tests, 0 failed. The rerun is what
  the totals count.

## What differs from upstream's run

Upstream runs the gate as one process on one node. Here most files ran four to a GPU.
Each test's outcome is the gate's own, but the display-carveout test's fault under
concurrent GPU processes is unexplained. Serving does not exercise it: the site shape
sets `SPARK_DS41F_DISPLAY_CARVEOUT_WEIGHTS=0`.

Raw outputs stay on the nodes under `~/.cache/spark-lab/compile/release-tests/`.
