# Receipts: 2026-12-17 prefill P1a/P2 screening window

Copied from the window worker's `~/rt1217pp/` on the Mac (2026-12-18), unchanged except for the
three log filenames noted below. 131 files, 2.4 MB, no archive/compression, no empty files, none
omitted.

## Layout

| directory | source | files | contents |
| --- | --- | --- | --- |
| `local/` | `~/rt1217pp/*` (top level) | 44 | `0-dispatch` through `7-hold`: dispatch, precheck, hold, stop, relay, build steps (`4-1`…`4-4`), six boots (`5-1`…`5-8`) with determinism and suite logs, gates (`5-3`, `5-6`, `5-9`), restore and verify (`6-restore*`, `6-verify`), hold removal (`7-hold`) |
| `head/` | `~/rt1217pp/head/` | 87 | head-node receipts: `boot-*.txt` (7), `build/rc/` (3), `build/logs/` (3), `det/{control,p1a,p2}/det-b{1,2}/` (36), `suites/{control,p1a,p2}-b{1,2}/` (30 JSON: `conditions.json`, `prefill.json`, `grid.json`, `c16.json`, `suite.json`), `image-labels.txt`, `nodes-head.txt`, `restore-stopped.txt`, `restore-checkouts.txt`, `restore-engram.txt`, `verify-nodes.txt`, `vllm-tree.txt`, `active-arm.txt` |

File names and contents match the worker's copies as taken; paths inside outputs that name
`/home/colin/rt1217pp/...` or `experiments/2026-12-17-prefill-p1a-p2-prep/...` are left as recorded.

## Renames and exclusions

- `head/build/logs/prepare.log`, `image.log`, `distribute.log` are stored as `*.log.txt` because
  the repository ignores `*.log`. Contents are unchanged.
- Nothing else was renamed or left out. `~/rt1217pp/prod-sha.txt` was never created by the window
  (`1-prod-sha.txt` shows the ancestry-check abort); `PROD_SHA` is recorded in `local/0-dispatch.txt`.

## Credential scan

`grep -rInE 'ghp_|github_pat_|hf_[A-Za-z0-9]{16,}|Bearer |ssh-rsa|BEGIN (RSA|OPENSSH|EC)|api[_-]?key|token=|HF_TOKEN='`
found no credential values. One word-only hit: `head/build/logs/image.log.txt:237` echoes a
Dockerfile build command containing `--mount=type=secret,id=github_token,required=false` (no value).
