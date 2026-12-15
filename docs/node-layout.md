# Node layout at the spark-eb1a site

Where files go on the four nodes of the `tp4-switched-eb1a` site (the head and three
workers), and what a window leaves behind. The rules come from the disk cleanup of
2026-12-15, which recovered 2,702 GiB across the four nodes and took the head from 80 %
to 45 % full (`experiments/2026-12-15-node-disk-closeout/README.md`). Every rule states
what to do, then where it comes from.

## 1. Four kinds of files, four fixed places

| Place | Holds |
|---|---|
| `~/nvmodels/<weight name>/` | Weights: the set production reads, plus at most one candidate. |
| `~/nvmodels/spark-ds41f/` | The code checkout, with `cache/` (TileLang kernel cache and the Engram `.packed` files, mounted read-write as `/cache`) and `.work/build/` (the build trees of the current lock). |
| `~/rt/<task or window id>/` | Receipts of a task or window that is running. |
| `~/archive/<date>-<topic>/` | Receipts of closed windows: the tar, `MANIFEST.txt` and `SHA256SUMS.txt` written with relative paths. |

- Do not create `rt<date><letter>` directories directly under `~`, and do not write loose
  files into the top of `~/nvmodels`; a window's receipts go under `~/rt/<id>/` from the
  start. Source: the head node held nine such directories (`rt1129` to `rt1213w`, about
  160 MiB) and 62 loose files at the top of `~/nvmodels`; the workers held `rt1201a`,
  `rt1129`, `.rt1129` and loose `qeval-*.json`. All of them were archived on 2026-12-15.
- Keep at most one candidate set of weights besides the set production reads. Source:
  each version is a full copy on each node, 475 GiB x 4; `DeepSeek-V4.1-Flash-1214`
  added 1,900 GiB on 2026-12-15 while production still reads `-1017`.
- Put the checkout of another line, or of a repository kept for reference, in
  `~/nvmodels/<repository>/` and register it in the table below; this document covers that
  repository's own files and nothing else.

| Directory under `~/nvmodels/` | What it is | Upstream | Registered by |
|---|---|---|---|
| `spark-vllm-docker` | A reference checkout (owner, 2026-12-15: kept for reference), not a line this site serves. It was on all four nodes that day, each at a different commit with uncommitted files. | `eugr/spark-vllm-docker` | eugr (community) |

## 2. Weights are downloaded by hand into `~/nvmodels`

Download weights by hand into `~/nvmodels/<name>/`; never download a model into
`~/.cache/huggingface`, mount no part of `~/.cache` into a container, and set
`HF_HUB_OFFLINE=1` wherever a tool might fetch. Source: owner's rule of 2026-12-15;
`~/.cache/huggingface` on the head node had grown to 765 GB (three September copies of
the weights in three formats, plus Qwen and MiniMax) and took 344 GiB to remove.

## 3. Window close-out list

A window closes in this order: restore production, remove the hold, then:

1. Commit the receipt files that a record cites into `experiments/<record>/receipts/`,
   unchanged, at the path they had on the node.
2. Pack the raw receipt directory into `~/archive/<date>-<topic>/` with `MANIFEST.txt`
   and `SHA256SUMS.txt`, then empty this task's directory under `~/rt/`.
3. Delete the candidate images this window built, except the one to keep (section 4).
4. Delete the build trees under `~/nvmodels/spark-ds41f/.work/build/` that do not belong
   to the current lock: `bin/spark build prepare` names the one that does
   (`.work/build/vllm-<vllm revision>-<inputs digest>`, one directory per set of build
   inputs).

Source: a window said where receipts were written (`~/rt<date><letter>`) and not where
they go afterwards. Of the 1,940 receipt files archived from the head node, 1,473 carry
the manifest's `IN-REPO` label and 24 more that it labels `NODE-ONLY` match a tracked
file byte for byte (1,497 in all); the other 443 existed only on the node. Also, 20-odd
candidate images built between `1107` and `1201` stayed on all four nodes (265 images
deleted, about 1,312 GiB); 13 build trees and 11 lock leftovers from the `1107`-`1129`
era took 30 GiB.

## 4. Image retention

Keep on every node the production image, one rollback point and at most one candidate
under evaluation, plus small infrastructure images (NFS, alpine); run
`docker builder prune -af` on every node once a `build image` has been distributed.
Source: 64 to 67 unreferenced images per node, and build caches of 582, 147, 101 and
53 GB (883 GB) that one `1201` build left behind.

To decide what an image is:

```sh
docker inspect --format '{{.Image}}' <container>            # image ID a container uses
docker image ls --no-trunc --format '{{.ID}} {{.Repository}}:{{.Tag}}'
```

Keep every tag on an image ID that stays (several tags share one ID, for example
`spark-ds41f:1127` and `1126-sparknet-060-cap`); delete an ID only when no container
uses it and no kept tag points to it. The JIT caches the profile names are inspected and
cleared with `bin/spark cache status` and `cache clear`, not by hand (AGENTS.md).

## 5. Engram is repacked whenever the weight version changes

A `.packed` file is reused when it exists and its byte count equals the expected one,
and by nothing else: not the weight version, not a hash
(`vllm/models/deepseek_v4_1/common/engram.py`, `open_disk_rows`). A task that switches
weight versions lists "move `cache/spark-ds41f/engram-264-v1/` away before the start, on
every node" as a hard precondition, and stops unless the start log shows
`reused=False`. Source: `1017` and `1214` have Engram tensors of the same shape, and
their shards have the same byte counts but different content:

| Shard | `1017` sha256 | `1214` sha256 |
|---|---|---|
| `model-00047` | `76a05106…` | `d2f2b00b…` |
| `model-00048` | `9dc51433…` | `56f2a0e3…` |

Started on top of the existing eight `.packed` files (26 GB each, four nodes), `1214`
would serve `1214` weights with `1017`'s Engram tables and log nothing; today's log says
`reused=True`.

## 6. A `.packed` file is deleted only with the engine stopped

Never delete a `.packed` file while the engine runs: a worker holds it open
(`vllm/models/deepseek_v4_1/engram_rows/_reader.c`, `ple_register_files` and
`py_add_packed`), so an online delete frees no space. Source: same code; the space comes
back only after the engine stops.

## 7. Before a directory is called an old cache, find who uses it

Check the container's command line and environment, other launchers' scripts (for
example `ENGRAM_DIR` in a `start.sh`), the systemd units and the working directories of
running processes before classifying a directory as stale. Source: two wrong
classifications on 2026-12-15, both caught before deletion: the production Engram
`.packed` files under `spark-ds41f/cache/` were first listed as another line's stale
cache, and `~/.cache/spark-lab` is this repository's own kernel-lab compile cache,
written on 12-01 and 12-04.

## 8. A read-only inventory every quarter

Run these on each node; they read and print nothing else:

```sh
df -k /
du -xsk ~/* ~/.[!.]* | sort -n
docker system df -v
find ~ -xdev ! -user "$(id -un)" -printf '%u\n' 2>/dev/null | sort | uniq -c
```

Classify by last-write time and by references, never by access time: on 2026-12-15 the
atime of every large directory was the moment of the `du` scan. Judge a directory by
sections 1, 4 and 7 before listing it as reclaimable.

## 9. Files owned by root

Files a container wrote belong to root and the login user cannot delete them: list them
in a separate section of the cleanup for the owner to remove with `sudo`, and keep
`sudo` out of automation. Source: about 148 GiB of root-owned caches stayed on the four
nodes after the 2026-12-15 cleanup (22, 24, 27 and 75 GiB) for exactly this reason.
