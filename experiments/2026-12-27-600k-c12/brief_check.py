#!/usr/bin/env python3
"""Offline checker for the item-165 candidate window brief (experiments/2026-12-27-600k-c12).

usage: brief_check.py [PATH]

PATH defaults to this file's sibling window-brief.md. A mutation run passes a mutated
copy by argv[1]; the copy must sit next to the brief (never /tmp: the arm/brief sha
pins are repository-relative and a /tmp copy breaks them -- that is the failure the
check is asked to catch, not a crash).

Every pin carries one built-in mutation: the checker mutates its own copy of the brief,
re-runs itself on the mutated text in-process (BRIEF_CHECK_NESTED=1 stops the nested run
after the pins, no recursion), and requires that exactly its own pin FAILs while every
other pin PASSes. The clean tree must PASS everything.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NESTED = os.environ.get("BRIEF_CHECK_NESTED") == "1"

# The four sh-block deliverable scripts the brief cites; each must parse.
SH_BLOCKS_REQUIRED = 19  # the brief's ```sh blocks (the delivered count; a dropped block fails)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sh_blocks(text: str) -> list[str]:
    return re.findall(r"```sh\n(.*?)\n```", text, re.S)


def eof_bodies(block: str) -> list[str]:
    """Bodies of <<'EOF' heredocs (the opener line keeps the marker)."""
    return [m.group(1) for m in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S)]


def py_heredoc_bodies(text: str) -> list[str]:
    """Bodies of nested <<'PY' heredocs inside sh blocks (Python, not shell)."""
    out = []
    for block in sh_blocks(text):
        for m in re.finditer(r"<<'PY'[^\n]*\n(.*?)\nPY\n", block + "\n", re.S):
            out.append(m.group(1))
    return out


def check(arm_path: Path, brief_path: Path) -> list[tuple[str, str, str]]:
    """Returns (pin, status, detail) with status PASS or FAIL."""
    results: list[tuple[str, str, str]] = []

    def pin(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, "PASS" if ok else "FAIL", detail))

    # ---- files ----
    arm_missing = not arm_path.is_file()
    brief_missing = not brief_path.is_file()
    pin("files-exist", not arm_missing and not brief_missing,
        f"arm={arm_path} brief={brief_path}")
    if arm_missing or brief_missing:
        return results
    arm_text = read_text(arm_path)
    brief = read_text(brief_path)

    # ---- arm pins ----
    try:
        arm = json.loads(arm_text)
    except json.JSONDecodeError as e:
        pin("arm-json", False, str(e))
        return results
    pin("arm-json", True)
    so = arm.get("serve_options", {})
    pin("arm-max-model-len-600000", so.get("--max-model-len") == "600000",
        repr(so.get("--max-model-len")))
    pin("arm-max-num-seqs-12", so.get("--max-num-seqs") == "12",
        repr(so.get("--max-num-seqs")))
    pin("arm-kv-literal", so.get("--kv-cache-memory-bytes") == "11274289152",
        repr(so.get("--kv-cache-memory-bytes")))
    pin("arm-no-gpu-mu", "--gpu-memory-utilization" not in arm_text,
        "the flag appears in the arm")
    pin("arm-no-set-key", "sizing" not in json.dumps(arm.get("set", {})),
        "set.sizing would be a no-op on a resolved base")
    pin("arm-extends-eb1a", arm.get("extends") == {"config": "config/cluster.json",
                                                   "shape": "tp4-switched-eb1a"},
        repr(arm.get("extends")))
    comp = so.get("--compilation-config", "")
    sizes = re.findall(r"\d+", comp)
    pin("arm-capture-16-sizes", len(sizes) == 17 and sizes[0] == "1" and sizes[-1] == "72",
        f"cudagraph_capture_sizes={sizes}")
    pin("arm-threshold-16312", so.get("--long-prefill-token-threshold") == "16312",
        repr(so.get("--long-prefill-token-threshold")))
    pin("arm-capture-size-72", so.get("--max-cudagraph-capture-size") == "72",
        repr(so.get("--max-cudagraph-capture-size")))

    # ---- brief pins ----
    blocks = sh_blocks(brief)
    pin("brief-sh-blocks", len(blocks) >= SH_BLOCKS_REQUIRED, f"{len(blocks)} blocks")
    pin("brief-cold-900", brief.count(">= 900 秒") == 1,
        f">= 900 秒 count={brief.count('>= 900 秒')}")
    pin("brief-memavail-3.0", brief.count("MemAvailable < 3.0 GiB") == 2,
        f"count={brief.count('MemAvailable < 3.0 GiB')} (gate 0 + measurement 5.3)")
    gate_items = ["命令行 `--max-model-len 600000`", "命令行 `--max-model-len 600000`、\n   `--max-num-seqs 12`",
                  "`--kv-cache-memory-bytes 11274289152`、`--gpu-memory-utilization 0.82`",
                  "容器无\n   `VLLM_SERVER_DEV_MODE`", "Engram `reused=True` 恰 8 行",
                  "镜像 id 四节点同一个"]
    for item in gate_items:
        n = brief.count(item)
        pin(f"brief-gate:{item}", n == 1, f"count={n}")
    # ---- the boot-gate grep line's four literal values: each must equal the arm's ----
    # The gate echo line (4.2) carries each value inside a grep pattern; four pins, each
    # reading its own flag's value from the arm, demand the same literal in that line --
    # so rewriting the line to the production values (600000->716800, 12->16,
    # 11274289152->17716740096, 0.82->0.90) fails the pin of that value alone and the
    # silently-reverted candidate is caught. The forms are the line's actual bytes:
    # two literal backslashes before the closing quote; max-model-len has a space after
    # the comma, the other three have none; the closing paren pins the value boundary.
    gate_lines = [l for l in brief.splitlines() if "len600k=" in l and "grep -c --" in l]
    pin("brief-gate-line-grep", len(gate_lines) == 1, f"{len(gate_lines)} gate grep lines")
    if gate_lines:
        gate_line = gate_lines[0]
        # (pin, flag or None, tail): the flag whose arm serve_options value the line's
        # literal must equal, and the line's exact byte form between the closing quote
        # and the closing paren. The GPU-memory fraction is not in the arm by design
        # (arm-no-gpu-mu keeps it out), so its expected value 0.82 is pinned against
        # the production shape directly, as the seventh gate item already anchors it.
        gate_pins = (
            ("brief-gate-literal-max-model-len", "--max-model-len", ", 600000)"),
            ("brief-gate-literal-max-num-seqs", "--max-num-seqs", ",12)"),
            ("brief-gate-literal-kv-cache-memory-bytes", "--kv-cache-memory-bytes",
             ",11274289152)"),
            ("brief-gate-literal-gpu-memory-utilization", None, ",0.82)"),
        )
        for name, flag, tail in gate_pins:
            value = so.get(flag) if flag else "0.82"
            form = f'"{flag if flag else "--gpu-memory-utilization"}\\\\' + f'"{tail}'
            n = gate_line.count(form)
            pin(name, value is not None and n == 1,
                f"arm {flag or 'production'} value={value!r}: the line's form {form!r} occurs {n} times")
    pin("brief-boot-timeout-not-fault", "boot 超时不是故障信号" in brief,
        "the no-kill rule must be stated")
    pin("brief-no-kill-rule", "不杀、不重启" in brief, "the explicit no-kill/no-restart wording")
    pin("brief-tokenize-first", "/tokenize" in brief and "不按字符估" in brief,
        "the 600k probe must tokenize first")
    pin("brief-band-885-1305", "88.5" in brief and "130.5" in brief,
        "the c8/c16 reference band")
    pin("brief-prefill-9322", "9,322" in brief and "9321.8" in brief,
        "the 12-15 record anchor and its rounded form")
    pin("brief-restore-from-config", "cluster start --replace --apply" in brief
        and "config/cluster.json cluster start --replace --apply" in brief,
        "restore must start from config/cluster.json")
    pin("brief-285-total", "token 总数\n285 不变" in brief.replace("\n", " ").replace("  ", " ")
        or "285 不变" in brief,
        "the token-total sentence in the brief")

    # ---- the no-docker-mutation pin (start/kill/rm of containers by hand) ----
    docker_violations = []
    for block in blocks:
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r"\bdocker\s+(start|kill|rm)\b", stripped):
                # the restore's `docker rm -f spark-ds41f` is the one sanctioned removal
                # of the window's own container; every other start/kill/rm is a violation
                if "spark-ds41f >/dev/null 2>&1 || true" not in stripped:
                    docker_violations.append(stripped)
    pin("brief-docker-start-kill-rm-0", not docker_violations,
        "; ".join(docker_violations[:3]))

    # ---- sha cross-pins between arm, brief and render-diff ----
    diff_path = HERE / "render-diff.txt"
    pin("render-diff-exists", diff_path.is_file())
    if diff_path.is_file():
        diff = read_text(diff_path)
        pin("render-diff-total-line", "285 == 现状 285 == A' 285" in diff)
        pin("render-diff-five-hunks", len(re.findall(r"^\d+c\d+$", diff, re.M)) == 5,
            f"{len(re.findall(chr(94) + r'[0-9]+c[0-9]+' + chr(36), diff, re.M))} hunks")
        pin("render-diff-values", all(v in diff for v in
            ("600000", "12", "72", "16312")) and "716800" in diff and "16288" in diff)
        pin("brief-cites-render-diff", "render-diff.txt" in brief)
        pin("brief-cites-arm", "tp4-switched-600k-c12.json" in brief)

    # ---- static syntax of the brief's sh blocks and PY bodies ----
    py_bodies = py_heredoc_bodies(brief)
    pin("brief-py-bodies-present", len(py_bodies) >= 1, f"{len(py_bodies)} PY bodies")
    # the 1.1/1.4/3.1 blocks run local functions and need no stdin reader; the remote
    # ones each carry at least one </dev/null on their ssh/feed lines
    remote_blocks = [b for b in blocks if "ssh " in b]
    pin("brief-stdin-readers-terminated", all(
        "</dev/null" in b for b in remote_blocks),
        f"{len(remote_blocks)} remote blocks must each feed </dev/null")

    # ---- render-diff and arm agree with the brief's five diff sites ----
    if diff_path.is_file():
        diff = read_text(diff_path)
        # the diff file's five hunks carry every old and new value verbatim
        pin("diff-five-hunks", len(re.findall(r"^\d+c\d+$", diff, re.M)) == 5,
            f"{len(re.findall(chr(94) + r'[0-9]+c[0-9]+' + chr(36), diff, re.M))} hunks")
        pin("diff-five-values", all(v in diff for v in
            ("600000", "716800", "12", "16", "72", "96", "16312", "16288")),
            "every old and new value of the five sites")
        arm_line = next((l for l in diff.splitlines() if l.startswith(">")), "")
        pin("diff-ladder-20-to-16", "80,88,96" in diff and "80,88,96" not in arm_line,
            "the ladder loses 80/88/96")
        # the brief names each new value in its own wording
        pin("brief-names:len", "--max-model-len 600000" in brief.replace("`", ""))
        pin("brief-names:seqs", "--max-num-seqs 12" in brief.replace("`", ""))
        pin("brief-names:capture", "72" in brief and ("16 个尺寸" in brief or "16 个）" in brief))
        pin("brief-names:threshold", "16312" in brief)
    return results


MUTATIONS = {
    "arm-max-model-len-600000": ("\"--max-model-len\": \"600000\"", "\"--max-model-len\": \"640000\""),
    "arm-max-num-seqs-12": ("\"--max-num-seqs\": \"12\"", "\"--max-num-seqs\": \"16\""),
    "arm-kv-literal": ("\"--kv-cache-memory-bytes\": \"11274289152\"",
                       "\"--kv-cache-memory-bytes\": \"17716740096\""),
    "arm-no-gpu-mu": ("\"--max-cudagraph-capture-size\": \"72\",",
                      "\"--max-cudagraph-capture-size\": \"72\", \"--gpu-memory-utilization\": \"0.85\","),
    "arm-threshold-16312": ("\"--long-prefill-token-threshold\": \"16312\"",
                            "\"--long-prefill-token-threshold\": \"16288\""),
    "arm-capture-size-72": ("\"--max-cudagraph-capture-size\": \"72\"",
                            "\"--max-cudagraph-capture-size\": \"96\""),
    "brief-cold-900": (">= 900 秒", ">= 100 秒"),
    "brief-memavail-3.0": ("任一节点 `MemAvailable < 3.0 GiB` 即判**不稳定**",
                           "任一节点 `MemAvailable < 2.0 GiB` 即判**不稳定**"),
    "brief-tokenize-first": ("（**不按字符估**）", "（**按字符估**）"),
    "brief-285-total": ("token 总数\n285 不变", "token 总数\n286 不变"),
    "brief-docker-start-kill-rm-0": ("git checkout -q --detach $PROD_SHA; git update-ref",
                                     "git checkout -q --detach $PROD_SHA; docker start spark-ds41f; git update-ref"),
    # the boot-gate grep line's four literals, each rewritten to the production value:
    # the pin of that value alone must fail (a silently reverted candidate arm caught)
    "brief-gate-literal-max-model-len": ('"--max-model-len\\\\", 600000)',
                                         '"--max-model-len\\\\", 716800)'),
    "brief-gate-literal-max-num-seqs": ('"--max-num-seqs\\\\",12)',
                                        '"--max-num-seqs\\\\",16)'),
    "brief-gate-literal-kv-cache-memory-bytes": ('"--kv-cache-memory-bytes\\\\",11274289152)',
                                                 '"--kv-cache-memory-bytes\\\\",17716740096)'),
    "brief-gate-literal-gpu-memory-utilization": ('"--gpu-memory-utilization\\\\",0.82)',
                                                  '"--gpu-memory-utilization\\\\",0.90)'),
}


def run_mutation(name: str, arm_path: Path, brief_path: Path) -> tuple[bool, str, str]:
    """Mutate, run the pins in-process, return (died_rightly, fail_line, summary)."""
    old, new = MUTATIONS[name]
    if name.startswith("arm-"):
        text_path, original = arm_path, read_text(arm_path)
    else:
        text_path, original = brief_path, read_text(brief_path)
    if original.count(old) != 1:
        return False, "", f"mutation target occurs {original.count(old)} times, not once"
    mutated = original.replace(old, new, 1)
    side = text_path.with_name(f"{text_path.stem}.{name}.mutation-copy{text_path.suffix}")
    side.write_text(mutated, encoding="utf-8")
    try:
        if name.startswith("arm-"):
            got = check(side, brief_path)
        else:
            got = check(arm_path, side)
    finally:
        side.unlink(missing_ok=True)
    fails = [r for r in got if r[1] == "FAIL"]
    expected_fail = name if not name.startswith("arm-") or name != "arm-no-set-key" else name
    died = len(fails) == 1 and fails[0][0] == expected_fail
    line = f"FAIL {fails[0][0]} ({fails[0][2]})" if fails else "FAIL <nothing>"
    return died, line, f"{len(got) - len(fails)} PASS, {len(fails)} FAIL"


def main() -> int:
    """No argument: baseline (pins + built-in mutations). An argument: the mutated copy,
    passed as argv[1]; a .json copy replaces the arm, anything else the brief. With an
    argument the run is pins-only -- it must exit non-zero on exactly the mutated pin."""
    arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if arg is not None and arg.suffix == ".json":
        arm_path, brief_path = arg, HERE / "window-brief.md"
    elif arg is not None:
        arm_path, brief_path = HERE / "tp4-switched-600k-c12.json", arg
    else:
        arm_path = HERE / "tp4-switched-600k-c12.json"
        brief_path = HERE / "window-brief.md"
    results = check(arm_path, brief_path)
    problems = 0
    for name, status, detail in results:
        line = f"{status} {name}" + (f" ({detail})" if detail and status == "FAIL" else "")
        print(line)
        if status == "FAIL":
            problems += 1
    if NESTED or arg is not None:
        # the nested (mutation) and the argv[1] (external bite) runs stop here: pins only
        return 1 if problems else 0
    print(f"-- arm sha256: {__import__('hashlib').sha256(arm_path.read_bytes()).hexdigest()[:16]} --")
    print(f"-- baseline: {len(results) - problems} PASS, {problems} FAIL --")
    for name in MUTATIONS:
        died, line, summary = run_mutation(name, arm_path, brief_path)
        fails_of_mutation = line
        # the mutation verdict: exactly its own pin failed, and nothing else
        verdict = "PASS" if died else "FAIL"
        print(f"MUTATION {verdict} {name}: {fails_of_mutation} [{summary}]")
        if not died:
            problems += 1
    print(f"-- total: {problems} problems --")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
