#!/usr/bin/env python3
"""The blocks this window reuses from the 12-16 copy31-image brief, pulled from its commit and rewritten.

usage: python3 reused_blocks.py OUT_DIR

Writes OUT_DIR/<name>.src (the block at 79bcacbfc) and OUT_DIR/<name>.txt (the rewritten block) and prints
the rewritten blocks' names. brief_check.py cmps each .src against git show of the source brief, so the
reuse is proved rather than asserted: a reused block differs from its source in exactly the substitutions
named here.
"""
import pathlib
import re
import subprocess
import sys

SOURCE_COMMIT = "79bcacbfc"
SOURCE_BRIEF = "experiments/2026-12-16-copy31-image/window-brief.md"
OLD = "2026-12-16-copy31-image"
NEW = "2026-12-17-weave-prefill"
# the production image of the 12-16 brief and of this one
SUBS_COMMON = [
    ("rt1216ci", "rt1217wp"),
    (OLD, NEW),
    ("copy31-image", "weave-prefill"),
    ("item 101", "item 104"),
]


def source_blocks():
    text = subprocess.run(["git", "show", f"{SOURCE_COMMIT}:{SOURCE_BRIEF}"], capture_output=True, text=True,
                          check=True, stdin=subprocess.DEVNULL).stdout
    return re.findall(r"```sh\n(.*?)\n```", text, re.S)


def apply(block: str, subs: list[tuple[str, str]]) -> str:
    for old, new in subs:
        block = block.replace(old, new)
    return block


# name: (block index in the source brief, extra substitutions beyond SUBS_COMMON)
REUSED = {
    "dispatch": (0, [('aotsukiqx/copy31-image-prep', 'aotsukiqx/weave-prefill-prep'), ('WINDOW_HARD_MIN:-540', 'WINDOW_HARD_MIN:-240')]),
    "start": (1, []),
    "aliases": (2, []),
    "precheck": (3, [("spark-ds41f:1201", "spark-ds41f:copy31-image-1"),
                     ("sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f",
                      "sha256:b159c80f8a3a"),
                     ("ce61e3135b97e5ea2a198d981b229ef3ae97dc16", "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a")]),
    "prod-sha": (4, [("ce61e3135b97e5ea2a198d981b229ef3ae97dc16", "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a")]),
    "watchdog": (6, []),
    "hold": (7, [("the copy31 candidate image window (item 104: image build, release tests, three arms on the 1214 weights)",
                  "the weave prefill candidate image window (item 104: image build, release tests, four arms on the 1214 weights)")]),
    "stop": (8, []),
    "relay-bundle": (9, []),
    "relay-nodes": (10, [("H_ARM0=$H_ARM0 H_ARM1=$H_ARM1", "H_W2048=$H_W2048 H_W4096=$H_W4096"),
                         (" arm0 \\$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-arm0-dev.json | cut -c1-64) arm1 \\$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-arm1-dev.json | cut -c1-64)",
                          " weave2048 \\$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json | cut -c1-64) weave4096 \\$(sha256sum experiments/2026-12-17-weave-prefill/tp4-switched-weave4096.json | cut -c1-64)"),
                         ("arm0 <H_ARM0> arm1 <H_ARM1>", "weave2048 <H_W2048> weave4096 <H_W4096>")]),
    "prepare-launch": (11, []),
    "prepare-wait": (12, []),
    "prepare-gate": (13, [("a3fc638f0867c49f88a97484b66815d8f4b75126", "f4b945316108bc601f7be3885cf9759305a6832c"),
                          ("expected tree a3fc638f0867", "expected tree f4b945316108"),
                          ("27b970e7f23a", "98a6e4a419a1")]),
    "image-launch": (14, []),
    "image-wait": (15, []),
    "image-gate": (16, []),
    "distribute-launch": (17, []),
    "distribute-wait": (18, []),
    "distribute-gate": (19, []),
    "image-labels": (20, [("a3fc638f0867c49f88a97484b66815d8f4b75126", "f4b945316108bc601f7be3885cf9759305a6832c"),
                          ("with tree a3fc638f0867", "with tree f4b945316108")]),
    # the release-test gate: 0877 adds no test file, so the counts are the 12-16 window's (175 files, 18 bundles)
    "rt-bundles": (21, [("c31i", "wp1")]),
    "rt-copy": (22, [("c31i", "wp1")]),
    "rt-launch": (23, [("c31i", "wp1")]),
    "rt-watch": (24, [("c31i", "wp1")]),
    "rt-collect": (25, [("c31i", "wp1")]),
    "restore": (48, []),
    # The production image id is known to its first twelve hex digits (the dispatch's b159c80f8a3a): the
    # collector prints the id's first twelve digits, and the check compares those.
    "restore-verify": (49, [("spark-ds41f:1201", "spark-ds41f:copy31-image-1"),
                            ("id=\\$(docker inspect spark-ds41f --format '{{.Image}}')",
                             "id=\\$(docker inspect spark-ds41f --format '{{.Image}}' | cut -c8-19)"),
                            ("sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f", "b159c80f8a3a")]),
    "hold-end": (50, [("the copy31 candidate image window (item 104)", "the weave prefill candidate image window (item 104)")]),
    "fetch-receipts": (51, []),
}


def main(out: str) -> int:
    blocks = source_blocks()
    directory = pathlib.Path(out)
    directory.mkdir(parents=True, exist_ok=True)
    for name, (index, extra) in REUSED.items():
        (directory / f"{name}.src").write_text(blocks[index] + "\n")
        (directory / f"{name}.txt").write_text(apply(blocks[index], SUBS_COMMON + extra) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
