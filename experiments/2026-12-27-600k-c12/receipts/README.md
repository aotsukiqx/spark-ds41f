# item 165 (arm A') 12-27 window receipts, committed 2026-12-27 (item 167, by-product 7)

From the Mac project tree `_receipts/1227a-600k-c12/head/` (originally the node's
`~/rt1227a/`, pulled 12-27; migrated into the project per the owner's 12-27 rule).
`head/` is the brief's Mac-side tee set; `head/head/` is the head-node's own tree
(measurement JSONs, det hashes, hold.py, prod-sha, checkout-artifacts). All 52 files
copied byte-identical (cmp, 0 diffs); `SHA256SUMS` covers the tree and verifies clean.
The conclusions these receipts carry (boot 211 s, c12 71.5-75.9 ms per-request,
12x600k 689 s / min 16.06 GiB, 600k TTFT 60.2 s / 9,700 tok/s, det six-hash PASS,
cold 32K prefill 9,664 tok/s INSIDE, restore rc=0) are in `9-deviations.txt` and the
item-165 report; the numbers are A' window's, not A''s.
