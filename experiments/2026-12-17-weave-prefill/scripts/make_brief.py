#!/usr/bin/env python3
"""Assemble experiments/2026-12-17-weave-prefill/window-brief.md from its four parts and the reused blocks.

usage: python3 make_brief.py BLOCKS_DIR OUT

Reads .work/brief-part1..4.md, replaces each __BLOCK_name__ with the rewritten block BLOCKS_DIR/name.txt
(reused_blocks.py's output), and writes the brief. The pack block (1.4) is built here: the 12-16 function
with this window's branch, base and nine hashes. The hash literals are filled from the files at the
committed tip by brief_check.py's sim_pack run (the literals in the brief must equal sha256 of git show at
WINDOW_SHA); this script writes the brief with the literal placeholders `__H_<name>__` unless a JSON of
hashes is given as a third argument.
"""
import json
import pathlib
import re
import sys

E = "experiments/2026-12-17-weave-prefill"
NAMES = ["BOOT", "GATE", "REPLAY", "BURSTGATE", "DET", "LOCK", "CAND", "W2048", "W4096"]
PATHS = {"BOOT": "scripts/boot-arm.sh", "GATE": "scripts/boot-gate.sh", "REPLAY": "scripts/replay.sh",
         "BURSTGATE": "scripts/burst_gate.py", "DET": "scripts/det_record.py", "LOCK": "upstreams.lock.json",
         "CAND": "tp4-switched.json", "W2048": "tp4-switched-weave2048.json", "W4096": "tp4-switched-weave4096.json"}


def pack_block(hashes: dict) -> str:
    lines = [
        f"E={E}",
        "pack_window_commit() {",
        "  git fetch fork +aotsukiqx/weave-prefill-prep:refs/weave-prefill/head </dev/null || { echo \"fetch failed\"; return 1; }",
        "  tip=$(git rev-parse refs/weave-prefill/head)",
        "  [ \"$tip\" = \"$WINDOW_SHA\" ] || { git update-ref -d refs/weave-prefill/head; echo \"relay tip is $tip, not WINDOW_SHA\"; return 1; }",
        "  git merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 refs/weave-prefill/head || { git update-ref -d refs/weave-prefill/head; echo \"the relay tip does not descend from 79bcacbfc6\"; return 1; }",
        "  echo \"commits over 79bcacbfc6: $(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/weave-prefill/head)\"",
        "  git bundle create /tmp/weave-prefill.bundle 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..refs/weave-prefill/head || { git update-ref -d refs/weave-prefill/head; return 1; }",
        "  git update-ref -d refs/weave-prefill/head",
        "  bundle_head=$(git bundle list-heads /tmp/weave-prefill.bundle </dev/null | awk 'NR==1 {print $1}')",
        "  [ \"$bundle_head\" = \"$WINDOW_SHA\" ] || { echo \"bundle head is $bundle_head, not WINDOW_SHA\"; return 1; }",
    ]
    for name in NAMES:
        lines.append(f"  H_{name}=$(git show \"$WINDOW_SHA:$E/{PATHS[name]}\" | shasum -a 256 | cut -c1-64)")
    guard = " ".join(f"$H_{n}" for n in NAMES)
    lines.append(f"  case \"{guard}\" in *e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855*) echo \"a script is missing at WINDOW_SHA (sha256 of empty input)\"; return 1 ;; esac")
    for name in NAMES:
        h = hashes.get(name, f"__H_{name}__")
        lines.append(f"  [ \"$H_{name}\" = {h} ] || {{ echo \"{PATHS[name]} at WINDOW_SHA is not the file this brief checked (sha256 $H_{name})\"; return 1; }}")
    receipt = " ".join(f"H_{n}=$H_{n}" for n in NAMES)
    lines.append(f"  echo \"bundle_head=$bundle_head commits_over_79bcacbfc6=$(git rev-list --count 79bcacbfc6c59f7f27774a30dab8d9dacf708f76..$WINDOW_SHA) {receipt}\" | tee ~/rt1217wp/1-relay-local.txt")
    lines += ["}", "pack_window_commit"]
    return "\n".join(lines)


def main(blocks: str, out: str, hashes_json: str | None) -> int:
    hashes = json.loads(pathlib.Path(hashes_json).read_text()) if hashes_json else {}
    text = "".join(pathlib.Path(f".work/brief-part{i}.md").read_text() for i in (1, 2, 3, 4))
    directory = pathlib.Path(blocks)

    def replace(match):
        name = match.group(1)
        if name == "pack":
            return pack_block(hashes)
        return (directory / f"{name}.txt").read_text().rstrip("\n")

    text = re.sub(r"__BLOCK_([a-z0-9-]+)__", replace, text)
    assert "__BLOCK_" not in text and "__H_" not in text or not hashes_json, "unfilled placeholder"
    pathlib.Path(out).write_text(text)
    print(f"{out}: {len(re.findall(r'```sh\\n', text))} sh blocks, {text.count('__H_')} hash placeholders")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
