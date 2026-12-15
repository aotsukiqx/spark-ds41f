# Node disk close-out (2026-12-15)

The four nodes of the `tp4-switched-eb1a` site were inventoried 09:07-09:13 and cleaned
09:22-09:50 CST on 2026-12-15 under the owner's ruling; production
`spark-ds41f:1201` served throughout. This record holds the receipts that the
repository's records cite and that were only on the nodes, and says where the rest of
the archive is. The rules that come out of it are in
[`docs/node-layout.md`](../../docs/node-layout.md).

## 1. Before and after

| Node | Used before | Used after | Recovered | Full |
|---|---:|---:|---:|---|
| spark-eb1a (head) | 2,822 GiB | 1,600 GiB | 1,222 GiB | 80 % -> 45 % |
| spark-141e | 1,760 GiB | 1,211 GiB | 549 GiB | 49 % -> 35 % |
| spark-a89f | 1,859 GiB | 1,388 GiB | 471 GiB | 52 % -> 39 % |
| spark-2fe7 | 1,668 GiB | 1,208 GiB | 460 GiB | 47 % -> 34 % |
| total | 8,109 GiB | 5,407 GiB | 2,702 GiB | |

## 2. What was removed

| Action | Recovered | Note |
|---|---:|---|
| Docker build cache, four nodes | 883 GB | head 582, 141e 147, a89f 101, 2fe7 53 |
| Images no container used, 265 on the four nodes (64 to 67 per node) | about 1,312 GiB | kept `spark-ds41f:1201`, `spark-ds41f:1129` and the NFS and alpine images; 0 failures |
| `~/.cache/huggingface` on the head node | 344 GiB | three September weight downloads, plus Qwen and MiniMax |
| Spill and compile caches of earlier lines under `~/.cache` | 128 GiB | 32 GiB per node, last written 10-09 |
| Build trees and lock leftovers of the `1107`-`1129` era under `.work/build` | 30 GiB | 13 trees and 11 leftovers; the 5 trees of the `1201` base stayed |
| November source trees and the `spark-ds41f-onmain` worktree | 2 GiB | the worktree's 5 uncommitted files were archived first |
| Window receipts (`~/rt*`, `.rt1129`, loose files under `~/nvmodels`, on the workers `rt1201a`, `.rt1129`, `qeval-*.json`) | about 0.2 GiB | archived, see below |
| `~/traces-1201-step-attr` | 0.8 GiB | copied to the Mac; the 24 recorded hashes matched before the delete |

About 148 GiB of root-owned cache files stayed on the four nodes (22, 24, 27 and 75 GiB):
the login user cannot delete them, so they were listed for the owner's `sudo`.

## 3. Why it accumulated

1. Every line wrote straight into `~` with no agreed place: receipts as `~/rt<date><letter>`,
   and in mid-November loose in the top of `~/nvmodels`.
2. A window said where its receipts were written, not where they go when it closes; only
   the cited part reached the repository.
3. Images and build caches had no retention rule: every candidate arm built a 24 GB image
   and left it on all four nodes.
4. Switching lines did not clear the previous line's caches.

## 4. The archive

On every node: `~/archive/2026-12-15-node-disk/`. On the Mac:
`~/.orca/bots/bot-2/reports/2026-12-15-node-disk/archive/nodes/<node>/`, each with
`MANIFEST.txt` and `SHA256SUMS.txt`.

| Package | Regular files | Content |
|---|---:|---|
| `spark-eb1a/receipts-home.tar` | 1,940 | `~/rt1129`, `rt1130*`, `rt1201a/b/c`, `rt1204`, `rt1213w`, the top of `~/nvmodels`, `site-on-main-logs`, five loose files in `~` |
| `spark-eb1a/worktree-onmain-untracked.tar` | 5 | the uncommitted files of the removed worktree (paths relative to that worktree) |
| `spark-eb1a/dot-rt1129.tar` | 5 | `~/.rt1129/*.cmd` |
| `spark-141e/receipts.tar`, `spark-2fe7/receipts.tar` | 38 each | `~/.rt1129/*.cmd`, `rt1201a/release-tests`, `boot-kernel617.sh`, `cluster-eb1a.local.json.bak-20261121`, `ups-stop-20261129` |
| `spark-a89f/receipts.tar` | 49 | the same, plus 11 `qeval-*.json` and `b12r2.cmd` |

The head package also carries 19 symbolic links under `rt1130b/table/`, which the
manifest does not list. The manifest's status column is `IN-REPO` or `NODE-ONLY`; for
some directories it compared by path, so section 9 lists the files it calls `NODE-ONLY`
whose bytes are tracked.

## 5. Counting rules

- _Referenced_: a tracked file of the record names the file by path: absolute, `~/`,
  `$HOME/`, or relative to its `rt` directory. A bare file name does not count.
- _Already in the repository_: a tracked file has the same bytes (same git blob),
  whatever its name.
- _Place_: `experiments/<record>/receipts/<path relative to the node's home>`, names and
  bytes unchanged, so `~/x` in a record reads `<record>/receipts/x`.

| Class | Files | Bytes |
|---|---:|---:|
| Referenced, not in the repository, committed here | 38 | 657,734 |
| Referenced, over 5 MB, not committed (section 7) | 5 | 75,811,077 |
| Referenced, byte-identical file already tracked (section 9) | 9 | 87,089 |
| Not referenced, byte-identical file already tracked (section 9) | 77 | 135,701 |
| Not referenced, not in the repository (section 10) | 473 | 74,108,497 |
| total | 602 | |

602 is the head manifest's 467 `NODE-ONLY` files, the 125 files of the three worker
packages, the 5 worktree files and the 5 files of `dot-rt1129.tar`.

## 6. Committed receipt files

Unchanged copies of 38 archived files. Each was compared byte for byte with the archive
member after the copy; the delivery report names the package hash the comparison ran
against. `lowg_down.py` keeps the executable bit it has in the archive.

| Committed file (sha256) | Source archive | Bytes | Referenced by |
|---|---|---:|---|
| `experiments/2026-11-30-sched-yield-screen/receipts/rt1130b/current`<br>`a0d38a31b4f06ccc4c6a418b8d07288ca9d7a0e1a6cb3750b15011e4b546002c` | `receipts-home.tar` (spark-eb1a) | 239 | `receipts/scripts/hold.sh`:4 |
| `experiments/2026-11-30-step-scaling/receipts/rt1129/beat.py`<br>`c7eac6d7db9c6a80392ce53c78bc40072644252a547dc14d43e194cff861fc00` | `receipts-home.tar` (spark-eb1a) | 323 | `receipts/restore.sh`:4, `receipts/scan.py`:29 |
| `experiments/2026-12-01-1201-switch/receipts/rt1201c/hold.py`<br>`bc44137e1f8fdf8733ed409f27899548c688fede0a6791c5e0b9640bfffd5874` | `receipts-home.tar` (spark-eb1a) | 805 | `receipts/bench.sh`:3, `receipts/boot.sh`:3, +1 more |
| `experiments/2026-12-01-profile/receipts/rt1201b/current`<br>`65475cef7240d2a4334e118586f066938fda65bff738d37568e30eb32a3eb847` | `receipts-home.tar` (spark-eb1a) | 132 | `receipts/scripts/hold.sh`:3, `receipts/scripts/window-copies.diff`:81 |
| `experiments/2026-12-01-profile/receipts/rt1201b/renders/d2.spark-eb1a.txt`<br>`c1cf71db910a88dd1e308e23e64771265ade9783a05e3bb9a6b833800de29dce` | `receipts-home.tar` (spark-eb1a) | 5,237 | `receipts/scripts/depth_phase.sh`:10 |
| `experiments/2026-12-01-profile/receipts/rt1201b/renders/d3.spark-eb1a.txt`<br>`966bf5bd8b38f05ca0d90055757e3c5d4c7833e5d385d5e09798f1226643821a` | `receipts-home.tar` (spark-eb1a) | 5,237 | `receipts/scripts/depth_phase.sh`:10 |
| `experiments/2026-12-04-lowg-down-probe/receipts/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/lowg_down.py`<br>`e8c010e524b0aa96fc24523dc7c54dc404a8a5285440bad590aa196d825ccf69` | `receipts-home.tar` (spark-eb1a) | 22,260 | `runs/window2/4-ctl.txt`:5, `runs/window2/ctl-dry-run.txt`:1, +2 more |
| `experiments/2026-12-04-lowg-down-probe/receipts/rt1204/hold.py`<br>`414f636f5de261a61bbba0c30ebe2f2bc9924e05be9aef485d2a0ee3e0bcef81` | `receipts-home.tar` (spark-eb1a) | 392 | `runs/2-hold.txt`:2, `runs/8-hold.txt`:12, +7 more |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/arm0-quality/bench.json`<br>`c1a755e20a7e53ef3dadf49968e04ba88c35adb11a707eda1b9326f4c98d24b1` | `receipts-home.tar` (spark-eb1a) | 57,096 | `receipts/window-1213/4-arm0.txt`:171, `window-brief.md`:316 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/arm1-quality/bench.json`<br>`dfdf2518b4ff6f04185ae2f07161dc016e76396491fcf4f67477c55648cec549` | `receipts-home.tar` (spark-eb1a) | 57,097 | `receipts/window-1213/4-arm1-b1.txt`:176, `window-brief.md`:317 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/det-ctrl/lp1.txt`<br>`27cbafb65dc6f8de2a46b3e8aa72a3885688cafae50f00025c756fe5555a8ef3` | `receipts-home.tar` (spark-eb1a) | 4,897 | `window-brief.md`:202 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/det-ctrl/lp2.txt`<br>`27cbafb65dc6f8de2a46b3e8aa72a3885688cafae50f00025c756fe5555a8ef3` | `receipts-home.tar` (spark-eb1a) | 4,897 | `window-brief.md`:203 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/det-ctrl/txt1.txt`<br>`1755498934ae6d42cdda038361665681d0e1dab2836b68a437da9bbe28000fb2` | `receipts-home.tar` (spark-eb1a) | 4,775 | `window-brief.md`:204 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/det-ctrl/txt2.txt`<br>`1755498934ae6d42cdda038361665681d0e1dab2836b68a437da9bbe28000fb2` | `receipts-home.tar` (spark-eb1a) | 4,775 | `window-brief.md`:205 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/hold.py`<br>`414f636f5de261a61bbba0c30ebe2f2bc9924e05be9aef485d2a0ee3e0bcef81` | `receipts-home.tar` (spark-eb1a) | 392 | `receipts/window-1213/2-hold.txt`:1, `receipts/window-1213/6-restore.txt`:45, +1 more |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/arm0-ss/arm0/c1.json`<br>`78b43078c5a19a28abb30f296460e08c5ce4a0d4b1a4cb46f4fc17239c6a9deb` | `receipts-home.tar` (spark-eb1a) | 24,878 | `receipts/window-1213/4-arm0.txt`:329 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/arm0-ss/arm0/conditions.json`<br>`0983ffd3eaacedbadf431a165ae95495aeced078548790a9c21d34af1f5a05d0` | `receipts-home.tar` (spark-eb1a) | 1,450 | `receipts/window-1213/window-report.md` |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/c16.json`<br>`a1524857895d2f96b6e59ee6b0f197e342c81327644deb1e9ff4c794ab39f374` | `receipts-home.tar` (spark-eb1a) | 54,189 | `receipts/window-1213/4-arm1-b2.txt`:179 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/c8.json`<br>`64ad0df6886033fe82d333f1ad817403066ace657a3e284edc16ce45e8934e16` | `receipts-home.tar` (spark-eb1a) | 46,073 | `receipts/window-1213/4-arm1-b2.txt`:183 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/conditions.json`<br>`e99ae73ce5993aae186d38008e04384ae0e2fee84ee2280feef89221d84718fe` | `receipts-home.tar` (spark-eb1a) | 2,064 | `receipts/window-1213/window-report.md` |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/grid.json`<br>`df07dcad5cc1badc6d402bac014e2cea85481ecf41647bf6a559133cb745dd10` | `receipts-home.tar` (spark-eb1a) | 45,672 | `receipts/window-1213/4-arm1-b2.txt`:176 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/poisson.json`<br>`bb17a18780ef8d5b431f7a7d2df9570e179c2badc6fde5ba16eeaaf12d0f3b41` | `receipts-home.tar` (spark-eb1a) | 43,076 | `receipts/window-1213/4-arm1-b2.txt`:187 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/prefill.json`<br>`914326df1da5cbbe1394ed6b37d0c44e3b2dc7483592d896bcd5221f71e79d8a` | `receipts-home.tar` (spark-eb1a) | 2,827 | `receipts/window-1213/4-arm1-b2.txt`:219 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/stall-11.json`<br>`506f41e03ed3b9e11e39386779e1489718959974067a8bbaa4e1f1ec67f18928` | `receipts-home.tar` (spark-eb1a) | 3,499 | `receipts/window-1213/4-arm1-b2.txt`:195 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/stall-15.json`<br>`6e0b18a0427b394910d8da8db7d268cb601325eaa890386559d607170f421fba` | `receipts-home.tar` (spark-eb1a) | 3,047 | `receipts/window-1213/4-arm1-b2.txt`:199 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1-again/stall-3.json`<br>`38b853607648c6127970fa4b3b8f1b1fccab820a97486b0f31bcc9592756a408` | `receipts-home.tar` (spark-eb1a) | 3,399 | `receipts/window-1213/4-arm1-b2.txt`:191 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/c16.json`<br>`e87763a9b70a845aefaea76607fcf660781212949e7122b972fd53945cb8c386` | `receipts-home.tar` (spark-eb1a) | 54,031 | `receipts/window-1213/4-arm1-b1.txt`:338 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/c8.json`<br>`2079e9e5cac282162d2d3a3e8dcaaf76a83ac6ad65c80e01475f8f99e5d80b4d` | `receipts-home.tar` (spark-eb1a) | 45,771 | `receipts/window-1213/4-arm1-b1.txt`:339 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/conditions.json`<br>`1ac3a1916aa55d2b06a395a83c0c13e3030da62d7ac8b9faa32b2d38f9869803` | `receipts-home.tar` (spark-eb1a) | 1,513 | `receipts/window-1213/window-report.md` |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/grid.json`<br>`b3b48aa9dd1217656359398d23460cfb6c7bb39b61fbb9fef1d8f53924afd5ee` | `receipts-home.tar` (spark-eb1a) | 45,668 | `receipts/window-1213/4-arm1-b1.txt`:337 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/poisson.json`<br>`be02a0907819a11505e708ea0d5aa8d1eff0882054aca5e9f703b35c3bc67f8a` | `receipts-home.tar` (spark-eb1a) | 43,067 | `receipts/window-1213/4-arm1-b1.txt`:340 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/stall-11.json`<br>`9d3253e2a88ea24cf11aa74a4c445bf8884833640697835ddc57cbfce0eff1fe` | `receipts-home.tar` (spark-eb1a) | 3,502 | `receipts/window-1213/4-arm1-b1.txt`:342 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/stall-15.json`<br>`b5ee5b2847a3f552e48ed6faea98dc75882b3a8c80a0da07a66860015fb3ffd2` | `receipts-home.tar` (spark-eb1a) | 3,042 | `receipts/window-1213/4-arm1-b1.txt`:343 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-rel/arm1/stall-3.json`<br>`29798f1729d8040d714ea8f5b6e7c923e8c8c252337bf42fce47ecb00420346d` | `receipts-home.tar` (spark-eb1a) | 3,396 | `receipts/window-1213/4-arm1-b1.txt`:341 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-ss/arm1/c1.json`<br>`c9bab8afe12ad42b0bf50bd0acfdbb4bc949dc8e58c2229acbe6a6ec0fdf078e` | `receipts-home.tar` (spark-eb1a) | 31,389 | `receipts/window-1213/4-arm1-b1.txt`:481 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/copy31-ss/arm1/conditions.json`<br>`09ebeaec7893a8c809785b15561fd1bb910e88f9c029384ffbe7f8bffa1394a2` | `receipts-home.tar` (spark-eb1a) | 1,449 | `receipts/window-1213/window-report.md` |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/ctrl-ss/ctrl/c1.json`<br>`76ff76ed25efea4f235d171fa2592edd91ec46e313a989b9119e26cd8310c70c` | `receipts-home.tar` (spark-eb1a) | 24,730 | `receipts/window-1213/4-control.txt`:175 |
| `experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/ctrl-ss/ctrl/conditions.json`<br>`ed4f7234aec2625355cb93e8ea2c865494f7e67c9662d995860ffa0b3ad51932` | `receipts-home.tar` (spark-eb1a) | 1,448 | `receipts/window-1213/window-report.md` |

The nested `lowg_down.py` is the control round's copy of the bundle, an earlier revision
than `bundles/lowg-down/lowg_down.py`: `runs/window2/4-ctl.txt` records its sha256 and
mounts it by this path. Only that one file is placed there.

## 7. Referenced, over 5 MB, not committed

Each is a suite's `model.json.gz`. Over 5 MB: not committed, pending a ruling. The
repository tracks no `model.json.gz` today. They stay in the node archive and on the Mac.

| Node path (archived, not committed) | Bytes | Record |
|---|---:|---|
| `spark-eb1a:~/rt1201a/suites/sched-yield-qual-context/ref-1129-context/model.json.gz` | 15,162,195 | `experiments/2026-12-01-sched-yield-qual` (`receipts/suites/logs/rest/context-1129.log.txt`:137) |
| `spark-eb1a:~/rt1201a/suites/sched-yield-qual/cand-again/model.json.gz` | 15,162,201 | `experiments/2026-12-01-sched-yield-qual` (`receipts/suites/logs/cand-again/suite-release.log.txt`:137) |
| `spark-eb1a:~/rt1201a/suites/sched-yield-qual/cand/model.json.gz` | 15,162,162 | `experiments/2026-12-01-sched-yield-qual` (`receipts/suites/logs/cand/suite-release.log.txt`:137, `receipts/suites/sched-yield-qual/cand-again/suite.json`:148) |
| `spark-eb1a:~/rt1213w/suites/copy31-rel/arm1-again/model.json.gz` | 15,162,276 | `experiments/2026-12-13-copy31-dead-rows-starvation` (`receipts/window-1213/4-arm1-b2.txt`:172) |
| `spark-eb1a:~/rt1213w/suites/copy31-rel/arm1/model.json.gz` | 15,162,243 | `experiments/2026-12-13-copy31-dead-rows-starvation` (`receipts/window-1213/4-arm1-b1.txt`:336, `window-brief.md`:284) |

## 8. Credential scan

Patterns, case-sensitive: `ghp_`, `github_pat_`, `hf_`, `AKIA`, `Bearer `, `ssh-rsa`,
`BEGIN (RSA|OPENSSH|EC)`, `token=`, `api[_-]?key`, `password=`, `secret`. Every member of
all seven packages was searched individually; the ten `.gz` members and the one nested
`.tar.gz` were decompressed first. None of the 38 committed files matches; the two
`renders/*.txt` contain the environment names `HF_HOME` and `HF_HUB_OFFLINE` in a
rendered `docker run` line, without a token.

Files that carried a credential value, not committed:

- `~/nvmodels/rollback-eb1a-20261112T120033Z/{spark-eb1a,spark-141e,spark-a89f,spark-2fe7}.inspect.json`:
  `HF_TOKEN`'s value in the container environment; the archive now reads
  `REDACTED_HF_TOKEN` in these four files.
- `~/nvmodels/rollback-eb1a-20261112T120033Z.tar.gz`: the nested copy of the same
  directory; its four `inspect.json` carried the value until the archive was rebuilt at
  10:47 on 2026-12-15. The current package has no credential shape in any member.

Hit on a word only, no credential value, not committed (the line is cut to 160
columns; a longer line shows a window on the match):

- `~/rt1129/release-tests/xml/spark-141e-1129-b05-chunk000.xml` (head), 169,785 bytes, `hf_`:
  ``" /><testcase classname="tests.test_config" name="test_with_hf_config_populates_missing_architectures_from_causal_lm_mappin" file="tests/test_config.py" line="``
- `~/site-on-main-logs/image.log` (head), 897,643 bytes, `secret`:
  ``#37 [vllm-native-builder 4/4] RUN --mount=type=secret,id=github_token,required=false     set -eu;     if [ -s /run/secrets/github_token ]; then       github_aut``
- `~/nvmodels/buildlogs/pipeline-20261112T120940Z.log` (head), 183,209 bytes, `secret`:
  ``#36 [vllm-native-builder 4/4] RUN --mount=type=secret,id=github_token,required=false     set -eu;     if [ -s /run/secrets/github_token ]; then       github_aut``
- `~/nvmodels/eb1a-work/2026-11-12-site-spark-eb1a/README.md` (head), 18,885 bytes, `hf_`:
  ``Zero `hf_hub` / `huggingface.co` / `Downloading` lines in any rank's log; the direct``
- `~/nvmodels/imgbuild2.log` (head), 37,038 bytes, `secret`:
  ``#35 [vllm-native-builder 4/4] RUN --mount=type=secret,id=github_token,required=false     set -eu;     if [ -s /run/secrets/github_token ]; then       github_aut``
- `~/nvmodels/uv.lock` (head), 183,173 bytes, `hf_`:
  ``bb543bd987ffa1ee48202cc96a756951b734b79a542335c566148ade36c/hf_xet-1.3.2.tar.gz", hash = "sha256:e130ee08984783d12717444e538587fa2119385e5bd8fc2bb9f930419b73a7a``
- `~/qeval-before-serving-20261018.json` (a89f), 70,608 bytes, `secret`:
  ``ded to a gentle brown. Unfolding it feels like disturbing a secret. The handwriting is familiar yet foreign, a ghost of a voice you once knew by heart. You read``
- `worktree-onmain-untracked.tar: experiments/2026-11-29-site-on-main/release-tests.json`, 38,036 bytes, `hf_`:
  ``  "tests/models/test_deepseek_v4_1_quant_ignore.py": "hf_to_vllm_mapper quantization ignored_layers renaming on DS4.1 VL wrapper (added by 0827)",``

## 9. The manifest says `NODE-ONLY`; the repository already has the file

86 archived files have a byte-identical tracked file. They are not committed again. The
nine with a reference are listed first: the record's citation resolves to the tracked
file in the second column.

| Node path | Byte-identical tracked file | Referenced by |
|---|---|---|
| `spark-141e:~/rt1201a/scripts/run_bundles.sh` | `experiments/2026-12-01-sched-yield-qual/receipts/scripts/run_bundles.sh` | `receipts/scripts/launch_rt.sh`:11, `receipts/scripts/launch_rt_workers.sh`:9 |
| `spark-a89f:~/rt1201a/scripts/run_bundles.sh` | `experiments/2026-12-01-sched-yield-qual/receipts/scripts/run_bundles.sh` | `receipts/scripts/launch_rt.sh`:11, `receipts/scripts/launch_rt_workers.sh`:9 |
| `spark-2fe7:~/rt1201a/scripts/run_bundles.sh` | `experiments/2026-12-01-sched-yield-qual/receipts/scripts/run_bundles.sh` | `receipts/scripts/launch_rt.sh`:11, `receipts/scripts/launch_rt_workers.sh`:9 |
| `spark-eb1a:~/rt1204/ctl1/output.txt` | `experiments/2026-12-04-lowg-down-probe/runs/window2/ctl1/output.txt` | `runs/window2/4-ctl.txt`:16, `window-brief.md`:302 |
| `spark-eb1a:~/rt1204/ctl1/verdict.json` | `experiments/2026-12-04-lowg-down-probe/runs/window2/ctl1/verdict.json` | `window-brief.md`:301 |
| `spark-eb1a:~/rt1204/run1/output.txt` | `experiments/2026-12-04-lowg-down-probe/runs/window2/run1/output.txt` | `README.md`:94, `runs/5-judge.txt`:2, +2 more |
| `spark-eb1a:~/rt1204/run1/verdict.json` | `experiments/2026-12-04-lowg-down-probe/runs/window2/run1/verdict.json` | `window-brief.md`:243 |
| `spark-eb1a:~/rt1204/run2/output.txt` | `experiments/2026-12-04-lowg-down-probe/runs/window2/run2/output.txt` | `README.md`:94, `runs/window2/5-judge.txt`:2, +1 more |
| `spark-eb1a:~/spark-hold.20261201.closed.json` | `experiments/2026-12-01-1201-switch/receipts/hold-before-close.json` | `README.md`:52, `receipts/7-hold-closed.txt`:3 |
| `spark-141e:~/rt1201a/release-tests/cmds/b00.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b00.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b01.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b01.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b02.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b02.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b03.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b03.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b04.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b04.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b05.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b05.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b06.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b06.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b07.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b07.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b08.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b08.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b09.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b09.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b10.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b10.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b11.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b11.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b12.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b12.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b13.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b13.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b14.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b14.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b15.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b15.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b16.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b16.cmd` | — |
| `spark-141e:~/rt1201a/release-tests/cmds/b17.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b17.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b00.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b00.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b01.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b01.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b02.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b02.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b03.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b03.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b04.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b04.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b05.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b05.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b06.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b06.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b07.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b07.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b08.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b08.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b09.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b09.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b10.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b10.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b11.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b11.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b12.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b12.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b13.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b13.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b14.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b14.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b15.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b15.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b16.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b16.cmd` | — |
| `spark-2fe7:~/rt1201a/release-tests/cmds/b17.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b17.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b00.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b00.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b01.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b01.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b02.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b02.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b03.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b03.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b04.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b04.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b05.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b05.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b06.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b06.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b07.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b07.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b08.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b08.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b09.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b09.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b10.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b10.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b11.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b11.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b12.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b12.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b12r2.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b12r2.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b13.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b13.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b14.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b14.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b15.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b15.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b16.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b16.cmd` | — |
| `spark-a89f:~/rt1201a/release-tests/cmds/b17.cmd` | `experiments/2026-12-01-sched-yield-qual/receipts/release-tests/cmds/b17.cmd` | — |
| `worktree-onmain-untracked.tar: experiments/2026-11-29-site-on-main/bundles/release-tests/deepseek_models.py` | `experiments/2026-10-26-spark-ds41f-candidate/candidate-51/bundles/release-tests/deepseek_models.py` | — |
| `worktree-onmain-untracked.tar: experiments/2026-11-29-site-on-main/bundles/release-tests/offline_skip.py` | `experiments/2026-10-26-spark-ds41f-candidate/candidate-51/bundles/release-tests/offline_skip.py` | — |
| `worktree-onmain-untracked.tar: experiments/2026-11-29-site-on-main/bundles/release-tests/release_test_runner.py` | `experiments/2026-10-26-spark-ds41f-candidate/candidate-51/bundles/release-tests/release_test_runner.py` | — |
| `worktree-onmain-untracked.tar: experiments/2026-11-29-site-on-main/bundles/release-tests/tblib_stub.py` | `experiments/2026-10-17-r6u/bundles/release-tests-discovery/tblib_stub.py` | — |
| `spark-eb1a:~/rt1201c/0-stop.log` | `experiments/2026-12-01-1201-switch/receipts/0-stop.log.txt` | — |
| `spark-eb1a:~/rt1201c/1-start.log` | `experiments/2026-12-01-1201-switch/receipts/1-start.log.txt` | — |
| `spark-eb1a:~/rt1201c/2-bench.log` | `experiments/2026-12-01-1201-switch/receipts/2-bench.log.txt` | — |
| `spark-eb1a:~/rt1201c/3-stop-arm.log` | `experiments/2026-12-01-1201-switch/receipts/3-stop-arm.log.txt` | — |
| `spark-eb1a:~/rt1201c/4-start-prod.log` | `experiments/2026-12-01-1201-switch/receipts/4-start-prod.log.txt` | — |
| `spark-eb1a:~/rt1201c/5-verify.txt` | `experiments/2026-12-01-1201-switch/receipts/5-verify.txt` | — |
| `spark-eb1a:~/rt1201c/6-cleanup.txt` | `experiments/2026-12-01-1201-switch/receipts/6-cleanup.txt` | — |
| `spark-eb1a:~/rt1201c/bench.sh` | `experiments/2026-12-01-1201-switch/receipts/bench.sh` | — |
| `spark-eb1a:~/rt1201c/boot.sh` | `experiments/2026-12-01-1201-switch/receipts/boot.sh` | — |
| `spark-eb1a:~/rt1201c/boot2.sh` | `experiments/2026-12-01-1201-switch/receipts/boot2.sh` | — |
| `spark-eb1a:~/rt1201c/cleanup.sh` | `experiments/2026-12-01-1201-switch/receipts/cleanup.sh` | — |
| `spark-eb1a:~/rt1201c/tables.sh` | `experiments/2026-12-01-1201-switch/receipts/tables.sh` | — |
| `spark-eb1a:~/rt1201c/verify.sh` | `experiments/2026-12-01-1201-switch/receipts/verify.sh` | — |
| `spark-eb1a:~/rt1204/2-stop-plan.txt` | `experiments/2026-12-04-lowg-down-probe/runs/window2/2-stop-plan.txt` | — |
| `spark-eb1a:~/rt1204/ctl-dry-run.txt` | `experiments/2026-12-04-lowg-down-probe/runs/window2/ctl-dry-run.txt` | — |
| `spark-eb1a:~/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/candidate.json` | `experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/candidate.json` | — |
| `spark-eb1a:~/rt1204/ctl/experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/judge.py` | `experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/judge.py` | — |
| `spark-eb1a:~/rt1204/run2/verdict.json` | `experiments/2026-12-04-lowg-down-probe/runs/window2/run2/verdict.json` | — |

## 10. Not referenced, not in the repository

473 files stay in the node archive and on the Mac. By source directory:

| Source directory on the node | Files | Bytes |
|---|---:|---:|
| `~/rt1129` | 95 | 64,077,457 |
| `~/rt1201a` | 65 | 3,228,512 |
| `~/nvmodels/(top level)` | 62 | 1,446,484 |
| `~/nvmodels/acceptance-20261112T125508Z` | 49 | 1,428,372 |
| `~/nvmodels/eb1a-work` | 45 | 516,784 |
| `~/site-on-main-logs` | 19 | 902,640 |
| `~/rt1130b` | 17 | 841,969 |
| `spark-141e:~/.rt1129` | 16 | 15,452 |
| `spark-2fe7:~/.rt1129` | 16 | 15,452 |
| `spark-a89f:~/.rt1129` | 16 | 15,452 |
| `~/nvmodels/rollback-eb1a-20261112T120033Z` | 11 | 145,961 |
| `~/nvmodels/buildlogs` | 10 | 209,526 |
| `~/rt1213w` | 6 | 268,523 |
| `~/(top level)` | 5 | 9,267 |
| `~/.rt1129` | 5 | 4,837 |
| `~/nvmodels/bench` | 5 | 7,765 |
| `~/rt1130a` | 3 | 45,792 |
| `~/rt1201b` | 3 | 31,710 |
| `~/rt1130` | 2 | 10,966 |
| `spark-141e:~/boot-kernel617.sh` | 1 | 916 |
| `spark-141e:~/cluster-eb1a.local.json.bak-20261121` | 1 | 1,066 |
| `spark-141e:~/ups-stop-20261129` | 1 | 19,400 |
| `spark-2fe7:~/boot-kernel617.sh` | 1 | 916 |
| `spark-2fe7:~/cluster-eb1a.local.json.bak-20261121` | 1 | 1,066 |
| `spark-2fe7:~/ups-stop-20261129` | 1 | 19,400 |
| `spark-a89f:~/boot-kernel617.sh` | 1 | 916 |
| `spark-a89f:~/cluster-eb1a.local.json.bak-20261121` | 1 | 1,066 |
| `spark-a89f:~/qeval-after-bundle2-20261018.json` | 1 | 69,959 |
| `spark-a89f:~/qeval-after-bundle3-20261024.json` | 1 | 71,154 |
| `spark-a89f:~/qeval-after-h0a-20261025.json` | 1 | 69,800 |
| `spark-a89f:~/qeval-after-h0a2-20261025.json` | 1 | 70,899 |
| `spark-a89f:~/qeval-after-serving-20261018.json` | 1 | 69,931 |
| `spark-a89f:~/qeval-after-sp.json` | 1 | 69,833 |
| `spark-a89f:~/qeval-before-bundle3-20261024.json` | 1 | 72,125 |
| `spark-a89f:~/qeval-before-hc.json` | 1 | 69,532 |
| `spark-a89f:~/qeval-before-serving-20261018.json` | 1 | 70,608 |
| `spark-a89f:~/qeval-before.json` | 1 | 69,336 |
| `spark-a89f:~/ups-stop-20261129` | 1 | 19,400 |
| `worktree-onmain-untracked.tar` (path relative to the removed worktree) | 1 | 38,036 |
| `~/nvmodels/logs-window-2026-11-26` | 1 | 60,824 |
| `~/nvmodels/window-1011` | 1 | 330 |
| `~/ups-stop-20261129` | 1 | 19,063 |
| **total** | **473** | **74,108,497** |

Three of them are named in a record by bare file name, which does not count as a
reference:

- `~/rt1129/switch.sh`: a comment in `experiments/2026-11-30-step-scaling/receipts/restore.sh`
  says "form of 11-29 switch.sh".
- `~/rt1130a/spark-hold.after.json`: `experiments/2026-11-30-step-attribution` cites
  `receipts/restore/spark-hold.after.json`, a later snapshot that is tracked.
- `~/rt1201b/scripts/analyze_trace.py`: `experiments/2026-12-01-profile` cites
  `experiments/2026-12-01-profile-prep/scripts/analyze_trace.py`, a later version that is
  tracked.

`experiments/2026-11-29-site-on-main/release-tests.json` in the table is a member of
`worktree-onmain-untracked.tar`; its path is relative to the removed worktree, not to a
home directory.

The 473 were counted against the tree before this change. One of them,
`~/site-on-main-logs/beat.py`, has the same bytes as the `rt1129/beat.py` committed in
section 6.
