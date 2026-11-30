#!/usr/bin/env python3
"""Render check of the 2026-12-01 profiled arm against the dev arm it extends.

usage: render_check.py [--renders DIR]        (from the repository root)

For the profiled arm (experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json) and the dev
arm (experiments/2026-11-29-site-on-main/tp4-switched-dev.json) this renders every node of the site's
node map (config/nodes-switched.local.json) with `bin/spark --cluster-config <arm> render <node>`,
compares the two token by token, and prints what differs. Written the way the 2026-11-30 step
attribution recorded its own check (experiments/2026-11-30-step-attribution/receipts/render-check.txt).
Exit 0 when every node's render differs from the dev arm's by the two inserted tokens only.
"""
import argparse
import difflib
import hashlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ARM = "experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json"
DEV = "experiments/2026-11-29-site-on-main/tp4-switched-dev.json"


def render(arm: str, node: str, out: Path | None) -> tuple[int, str, str, list[str]]:
    """The arm's render for one node: exit code, stderr, stdout and its tokens."""
    result = subprocess.run([sys.executable, str(ROOT / "bin/spark"), "--cluster-config", arm, "render", node],
                            cwd=ROOT, capture_output=True, text=True, check=False)
    if out is not None:
        out.write_text(result.stdout)
    return result.returncode, result.stderr.strip(), result.stdout, shlex.split(result.stdout)


def parts(tokens: list[str]) -> tuple[list[str], list[str]]:
    """The docker prefix (up to and including the last --env value) and the serving arguments."""
    last = max(index for index, token in enumerate(tokens) if token == "--env")
    return tokens[:last + 2], tokens[last + 2:]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--renders", default=None, help="directory to write each render into")
    args = parser.parse_args()
    out = Path(args.renders) if args.renders else None
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    from spark_ds41f import config as spark_config  # noqa: E402
    nodes = [node["name"] for node in spark_config.site_nodes()["nodes"]]
    problems = 0
    print("Render check: bin/spark --cluster-config <arm> render <node>, one token-level comparison per node "
          "against the dev arm the profiled arm extends.")
    print()
    for label, arm in (("tp4-switched-dev", DEV), ("tp4-switched-dev-profile", ARM)):
        rc, err, text, tokens = render(arm, nodes[0], out / f"{label}.{nodes[0]}.txt" if out else None)
        digest = hashlib.sha256(text.encode()).hexdigest()
        print(f"{label}: arm {arm}")
        print(f"  render {nodes[0]} rc={rc} sha256 {digest} tokens {len(tokens)}" + (f" stderr: {err}" if err else ""))
        problems += rc != 0
    print()
    for node in nodes:
        dev_rc, _, _, dev = render(DEV, node, out / f"tp4-switched-dev.{node}.txt" if out else None)
        arm_rc, _, _, arm = render(ARM, node, out / f"tp4-switched-dev-profile.{node}.txt" if out else None)
        dev_prefix, dev_serve = parts(dev)
        arm_prefix, arm_serve = parts(arm)
        print(f"tp4-switched-dev-profile against tp4-switched-dev, node {node} (rc {arm_rc}/{dev_rc}):")
        print(f"  docker prefix (image, mounts, environment): {'identical' if dev_prefix == arm_prefix else 'DIFFERS'}")
        matcher = difflib.SequenceMatcher(a=dev_serve, b=arm_serve, autojunk=False)
        changes = [(tag, dev_serve[i1:i2], arm_serve[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes()
                   if tag != "equal"]
        if dev_prefix != arm_prefix or len(changes) != 1 or changes[0][0] != "insert" or len(changes[0][2]) != 2:
            problems += 1
        for tag, removed, added in changes:
            print(f"  serve arguments: {tag} dev={removed} profiled={added}")
        added = changes[0][2] if len(changes) == 1 else []
        if len(added) == 2 and added[0] == "--profiler-config":
            print("  profiler config: " + json.dumps(json.loads(added[1]), sort_keys=True))
            at = arm_serve.index("--profiler-config")
            same = dev_serve == arm_serve[:at] + arm_serve[at + 2:]
            problems += not same
            print(f"  inserted before {arm_serve[at + 2]!r}; the dev arm's serve arguments equal the profiled arm's "
                  f"without the two inserted tokens: {same}")
    print()
    print("result: " + ("OK" if not problems else f"{problems} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
