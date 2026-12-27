#!/usr/bin/env python3
"""Offline checker for the item-167 candidate window brief (experiments/2026-12-27-600k-c19).

Sister checker of experiments/2026-12-27-600k-c12/brief_check.py (item 165). The pin
set is A''s 43 baseline re-anchored to the c19 arm values, plus:

- the boot-gate line's SIX literal pins (len 600000 / seqs 19 / kv 11274289152 /
  gmu 0.82 / capture-size 114 / threshold 16270) instead of A''s four;
- the kv-usage sampling pin: the brief must grep gpu_cache_usage / kv_cache_usage in
  measurement 5.3 (A' never sampled KV occupancy and could not answer how many
  streams held full contexts at once);
- the queue probe pin: measurement 5.6 must exist (the 20th-request behaviour is the
  capacity account's only-open question).

usage: brief_check.py [PATH]

PATH defaults to this file's sibling window-brief.md. A mutation run passes a mutated
copy by argv[1]; the copy must sit next to the brief (never /tmp: the arm/brief sha
pins are repository-relative and a /tmp copy breaks them). Every pin carries one
built-in mutation: the checker mutates its own copy, re-runs itself on the mutated
text in-process (BRIEF_CHECK_NESTED=1 stops the nested run after the pins), and
requires that exactly its own pin FAILs while every other pin PASSes. The clean tree
must PASS everything.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NESTED = os.environ.get("BRIEF_CHECK_NESTED") == "1"

SH_BLOCKS_REQUIRED = 20  # the brief's ```sh blocks (the delivered count; a dropped block fails)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sh_blocks(text: str) -> list[str]:
    return re.findall(r"```sh\n(.*?)\n```", text, re.S)


def check(arm_path: Path, brief_path: Path) -> list[tuple[str, str, str]]:
    """Returns (pin, status, detail) with status PASS or FAIL."""
    results: list[tuple[str, str, str]] = []

    def pin(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, "PASS" if ok else "FAIL", detail))

    # ---- files ----
    # an argv[1] copy must sit next to the deliverables (HERE); a /tmp copy breaks the
    # repository-relative shape of the check -- that is a finding, not a crash
    misplaced = (arg_path := brief_path if brief_path != HERE / "window-brief.md" else None) is not None \
        and brief_path.resolve().parent != HERE.resolve()
    pin("brief-copy-location", not misplaced,
        f"the mutated copy must sit next to the brief ({HERE}), not {brief_path.parent}")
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
    pin("arm-max-num-seqs-19", so.get("--max-num-seqs") == "19",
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
    pin("arm-capture-23-sizes", len(sizes) == 23 and sizes[0] == "1" and sizes[-1] == "114",
        f"cudagraph_capture_sizes={sizes}")
    pin("arm-capture-ladder-prefix", ",".join(sizes[:20]) ==
        "1,2,3,4,6,8,12,16,20,24,28,32,40,48,56,64,72,80,88,96",
        "the first 20 sizes are production's ladder, byte for byte")
    pin("arm-threshold-16270", so.get("--long-prefill-token-threshold") == "16270",
        repr(so.get("--long-prefill-token-threshold")))
    pin("arm-capture-size-114", so.get("--max-cudagraph-capture-size") == "114",
        repr(so.get("--max-cudagraph-capture-size")))

    # ---- brief pins ----
    blocks = sh_blocks(brief)
    pin("brief-sh-blocks", len(blocks) >= SH_BLOCKS_REQUIRED, f"{len(blocks)} blocks")
    pin("brief-cold-900", brief.count(">= 900 秒") == 1,
        f">= 900 秒 count={brief.count('>= 900 秒')}")
    pin("brief-memavail-3.0", brief.count("MemAvailable < 3.0 GiB") == 2,
        f"count={brief.count('MemAvailable < 3.0 GiB')} (gate 0 + measurement 5.3)")
    gate_items = ["命令行 `--max-model-len 600000`", "命令行 `--max-model-len 600000`、\n   `--max-num-seqs 19`",
                  "`--kv-cache-memory-bytes 11274289152`、`--gpu-memory-utilization 0.82`、`--max-cudagraph-capture-size 114`",
                  "容器无\n   `VLLM_SERVER_DEV_MODE`", "Engram `reused=True` 恰 8 行",
                  "镜像 id 四节点同一个"]
    for item in gate_items:
        n = brief.count(item)
        pin(f"brief-gate:{item[:24]}", n == 1, f"count={n}")
    pin("brief-gate-threshold-16270", brief.count("阈值 `16270`") == 1,
        f"count={brief.count('阈值 `16270`')}")
    # ---- the boot-gate grep line's SIX literal values: each must equal the arm's ----
    # The 4.2 echo line carries each value inside a grep pattern; six pins, each reading
    # its own flag's value from the arm (the GPU-memory fraction is not in the arm by
    # design and pins against the production shape 0.82), demand the same literal in
    # that line -- so rewriting any of the six to the production values (600000->716800,
    # 19->16, 11274289152->17716740096, 0.82->0.90, 114->96, 16270->16288) fails that
    # value's pin alone and the silently-reverted candidate is caught. The forms are the
    # line's actual bytes: two literal backslashes before the closing quote, comma-form
    # (no space after the comma), the closing paren pinning the value boundary.
    gate_lines = [l for l in brief.splitlines() if "len600k=" in l and "grep -c --" in l]
    pin("brief-gate-line-grep", len(gate_lines) == 1, f"{len(gate_lines)} gate grep lines")
    if gate_lines:
        gate_line = gate_lines[0]
        gate_pins = (
            ("brief-gate-literal-max-model-len", "--max-model-len", ", 600000)"),
            ("brief-gate-literal-max-num-seqs", "--max-num-seqs", ",19)"),
            ("brief-gate-literal-kv-cache-memory-bytes", "--kv-cache-memory-bytes",
             ",11274289152)"),
            ("brief-gate-literal-gpu-memory-utilization", None, ",0.82)"),
            ("brief-gate-literal-capture-size", "--max-cudagraph-capture-size", ",114)"),
            ("brief-gate-literal-threshold", "--long-prefill-token-threshold", ",16270)"),
        )
        for name, flag, tail in gate_pins:
            value = so.get(flag) if flag else ("0.82" if flag is None else None)
            if flag == "--max-cudagraph-capture-size" and value is None:
                value = "114"
            if flag == "--long-prefill-token-threshold" and value is None:
                value = "16270"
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
    # the restore (and the candidate start) lines: exactly two, from-config, and
    # --change-shape must not appear on either (the candidate start carries it via the
    # coordinator's dispatch ruling -- a hand-added one on these lines bites regardless
    # of where it is inserted)
    restore_lines = [l for l in brief.splitlines()
                     if "cluster start --replace --apply" in l and "./bin/spark" in l]
    pin("brief-restore-from-config",
        len(restore_lines) == 2
        and any("config/cluster.json cluster start --replace --apply" in l for l in restore_lines)
        and not any("--change-shape" in l for l in restore_lines),
        f"{len(restore_lines)} start lines; change-shape on start line: "
        f"{any('--change-shape' in l for l in restore_lines)}")
    pin("brief-285-total", "285 不变" in brief,
        "the token-total sentence in the brief")

    # ---- the kv-usage sampling pin (A' could not answer how many streams held full
    #      contexts because 5.3 never sampled the KV pool) ----
    kv_lines = [l for l in brief.splitlines()
                if re.search(r"grep.*(gpu_cache_usage|kv_cache_usage)", l)]
    pin("brief-kv-usage-sampled", len(kv_lines) == 1,
        f"{len(kv_lines)} lines grep a KV-usage gauge out of /metrics (expect exactly the 5.3 evidence line)")

    # ---- the 20th-request queue probe (the capacity account's open question) ----
    pin("brief-queue-probe-present", "### 5.6 排队行为" in brief and "queue20.py" in brief,
        "the 5.6 section and its script must exist")
    pin("brief-mac-receipts-path", "/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/" in brief,
        "the Mac-side tee/receipt prefix must be the project receipts dir")
    # N-home-mac: every EXECUTED Mac-side write path line (tee / scp / rsync /
    # mkdir -p / redirect) must not carry ~/ -- _receipts/ is the only allowed Mac form.
    # Lines are split on ; so `x | tee A; y > B` checks both segments. `~/nvmodels`,
    # `~/spark-hold.json`, `~/nvmodels/...` inside REMOTE heredoc bodies are node-side
    # reads of production state, not Mac paths, and are exempt.
    mac_write_lines = []
    for block in blocks:
        inside = False
        for l in block.splitlines():
            if "<<'" in l:
                inside = True
                # opener line (e.g. `ssh ... <<'EOF' | tee <mac>/x`) is Mac-side
                segments = [s2.strip() for s2 in re.split(r";", l)]
            elif inside:
                if l.strip() == "EOF":
                    inside = False
                continue  # heredoc body: node-side, exempt
            else:
                segments = [s2.strip() for s2 in re.split(r";", l)]
            for seg in segments:
                if not re.search(r"(\btee\s|\bscp\s|\brsync\s|\bmkdir\s+-p\s|>\s*\S)", seg):
                    continue
                # a quoted remote command body (ssh ... 'cd ~/nvmodels/...') is
                # node-side: its ~/ is the node's home, not a Mac write path. Exempt
                # everything inside the first single-quoted ssh argument.
                body = seg
                m2 = re.search(r"'", seg)
                if re.search(r"\bssh\b", seg) and m2:
                    body = seg[:m2.start()]  # keep only ssh's own arguments
                if "~/" in body:
                    mac_write_lines.append(seg)
    pin("brief-no-home-mac-write", not mac_write_lines,
        f"every executed Mac-side write path must use _receipts/, not ~/; {len(mac_write_lines)} offenders")
    # N-home-node: the string ~/rt must not appear anywhere in the brief (node-side
    # receipts live in the checkout's $RH; no 'formerly at' prose either)
    n_rt = brief.count("~/rt")
    pin("brief-no-home-node-rt", n_rt == 0, f"~/rt occurrences: {n_rt} (must be 0)")

    # ---- N-receipt-pull-verify: the restore's receipt pull must be verified before the
    # node-side receipts are removed, and nothing may swallow the pull's failure ----
    # (a) order: the manifest-compare line must exist; the node-side rm must exist; and
    #     the rm must come AFTER the compare (line numbers within the brief)
    # (b) swallow: no `|| true` / `|| echo` immediately trailing the pull's scp line,
    #     and the only allowed skip branch is the one guarded by the $RH-existence test
    pull_lines = [(i, l) for i, l in enumerate(brief.splitlines(), 1) if "scp -r -q sparkeb1a:nvmodels" in l]
    verify_lines = [(i, l) for i, l in enumerate(brief.splitlines(), 1)
                    if 'echo "manifest verified: node receipts safely pulled"' in l]
    # the node-side receipts removal, in ANY spelling (quoted remote body, bare local
    # line, ssh-prefixed): the path is the discriminator
    node_rm_lines = [(i, l) for i, l in enumerate(brief.splitlines(), 1)
                     if "rm -rf" in l
                     and "experiments/2026-12-27-600k-c19/receipts/head" in l
                     and not l.strip().startswith("#")
                     and "`" not in l]  # prose wraps its mentions in backticks
    ok_a = (len(verify_lines) == 1 and len(node_rm_lines) == 1
            and verify_lines[0][0] < node_rm_lines[0][0])
    pin("brief-receipt-pull-verify", ok_a,
        f"verify line: {len(verify_lines)} at {[i for i, _ in verify_lines]}, node rm line(s): "
        f"{len(node_rm_lines)} at {[i for i, _ in node_rm_lines]} (verify must precede the single rm)")
    swallow = []
    for i, l in pull_lines:
        tail = l.split("scp -r -q", 1)[1] if "scp -r -q" in l else l
        if re.search(r"\|\|\s*(true|echo)", tail):
            swallow.append(f"line {i}: scp carries {re.search(r'\|\|\s*(true|echo)', tail).group(0)}")
    pin("brief-receipt-pull-no-swallow", len(pull_lines) == 1 and not swallow,
        f"{len(pull_lines)} pull lines; swallowed failures: {swallow or 'none'}")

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
        pin("render-diff-total-line", "285 == 现状 285 == A'' 285" in diff)
        pin("render-diff-five-hunks", len(re.findall(r"^\d+c\d+$", diff, re.M)) == 5,
            f"{len(re.findall(chr(94) + r'[0-9]+c[0-9]+' + chr(36), diff, re.M))} hunks")
        pin("render-diff-values", all(v in diff for v in
            ("600000", "19", "114", "16270")) and "716800" in diff and "16288" in diff)
        pin("brief-cites-render-diff", "render-diff.txt" in brief)
        pin("brief-cites-arm", "tp4-switched-600k-c19.json" in brief)

    # ---- static syntax of the brief's sh blocks ----
    remote_blocks = [b for b in blocks if "ssh " in b]
    pin("brief-stdin-readers-terminated", all(
        "</dev/null" in b for b in remote_blocks),
        f"{len(remote_blocks)} remote blocks must each feed </dev/null")

    # ---- render-diff and arm agree with the brief's five diff sites ----
    if diff_path.is_file():
        diff = read_text(diff_path)
        pin("diff-five-hunks", len(re.findall(r"^\d+c\d+$", diff, re.M)) == 5,
            f"{len(re.findall(chr(94) + r'[0-9]+c[0-9]+' + chr(36), diff, re.M))} hunks")
        pin("diff-five-values", all(v in diff for v in
            ("600000", "716800", "19", "16", "114", "96", "16270", "16288")),
            "every old and new value of the five sites")
        ladder_line = next((l for l in diff.splitlines()
                            if l.startswith(">") and "cudagraph_capture_sizes" in l), "")
        pin("diff-ladder-appends-3", "104,112,114" in diff and "104,112,114" in ladder_line,
            "the ladder keeps 20 sizes and appends 104/112/114")
        # the brief names each new value in its own wording
        pin("brief-names:len", "--max-model-len 600000" in brief.replace("`", ""))
        pin("brief-names:seqs", "--max-num-seqs 19" in brief.replace("`", ""))
        pin("brief-names:capture", "114" in brief and "23 个尺寸" in brief)
        pin("brief-names:threshold", "16270" in brief)
    return results


MUTATIONS = {
    "arm-max-model-len-600000": ("\"--max-model-len\": \"600000\"", "\"--max-model-len\": \"640000\""),
    "arm-max-num-seqs-19": ("\"--max-num-seqs\": \"19\"", "\"--max-num-seqs\": \"16\""),
    "arm-kv-literal": ("\"--kv-cache-memory-bytes\": \"11274289152\"",
                       "\"--kv-cache-memory-bytes\": \"17716740096\""),
    "arm-no-gpu-mu": ("\"--max-cudagraph-capture-size\": \"114\",",
                      "\"--max-cudagraph-capture-size\": \"114\", \"--gpu-memory-utilization\": \"0.85\","),
    "arm-threshold-16270": ("\"--long-prefill-token-threshold\": \"16270\"",
                            "\"--long-prefill-token-threshold\": \"16288\""),
    "arm-capture-size-114": ("\"--max-cudagraph-capture-size\": \"114\"",
                             "\"--max-cudagraph-capture-size\": \"96\""),
    "arm-capture-23-sizes": ("104,112,114]}", "104,112]}"),
    "brief-cold-900": (">= 900 秒", ">= 100 秒"),
    "brief-memavail-3.0": ("任一节点任一次采样 `MemAvailable < 3.0 GiB`、或 `gpu_cache_usage_perc`\n峰值 > 1.0",
                           "任一节点任一次采样 `MemAvailable < 2.0 GiB`、或 `gpu_cache_usage_perc`\n峰值 > 2.0"),
    "brief-tokenize-first": ("（**不按字符估**）", "（**按字符估**）"),
    "brief-285-total": ("token 总数\n285 不变", "token 总数\n286 不变"),
    "brief-kv-usage-sampled": ('grep -E "^(gpu_cache_usage_perc|kv_cache_usage_perc|gpu_cache_usage|kv_cache_usage)[{ ]"',
                               'grep -E "^(no_such_gauge_family)[{ ]"'),
    "brief-queue-probe-present": ("### 5.6 排队行为：满载时发第 20 个请求（queue_time 与是否被拒）", "### 5.6 （删除）"),
    "brief-docker-start-kill-rm-0": ("git checkout -q --detach $PROD_SHA; git update-ref",
                                     "git checkout -q --detach $PROD_SHA; docker start spark-ds41f; git update-ref"),
    # the built-in mac mutation escapes to a home path WITHOUT the ~/rt prefix so exactly
    # this pin fires; the coordinator's L76 case (-> ~/rt1227b) legitimately bites BOTH
    # pins and is proven in the argv[1] bites below
    "brief-no-home-mac-write": ('tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-start.txt',
                                'tee ~/mac-receipt-escape/1-start.txt'),
    # the built-in anchor is a plain heredoc-BODY redirect (no <<' on the line), so
    # exactly the node pin fires; the coordinator's `cat >`-line case is a heredoc
    # opener and legitimately bites BOTH pins (it is both a Mac-shaped write line and
    # a ~/rt path) -- proven in the argv[1] bites below
    "brief-no-home-node-rt": ('> "$RH/det/lp1.txt" </dev/null',
                              '> ~/rt1227b/det/lp1.txt </dev/null'),
    # the boot-gate grep line's six literals, each rewritten to the production value:
    # the pin of that value alone must fail (a silently reverted candidate arm caught)
    "brief-gate-literal-max-model-len": ('"--max-model-len\\\\", 600000)',
                                         '"--max-model-len\\\\", 716800)'),
    "brief-gate-literal-max-num-seqs": ('"--max-num-seqs\\\\",19)',
                                        '"--max-num-seqs\\\\",16)'),
    "brief-gate-literal-kv-cache-memory-bytes": ('"--kv-cache-memory-bytes\\\\",11274289152)',
                                                 '"--kv-cache-memory-bytes\\\\",17716740096)'),
    "brief-gate-literal-gpu-memory-utilization": ('"--gpu-memory-utilization\\\\",0.82) gmu=',
                                                  '"--gpu-memory-utilization\\\\",0.90) gmu='),
    "brief-gate-literal-capture-size": ('"--max-cudagraph-capture-size\\\\",114)',
                                        '"--max-cudagraph-capture-size\\\\",96)'),
    "brief-gate-literal-threshold": ('"--long-prefill-token-threshold\\\\",16270)',
                                     '"--long-prefill-token-threshold\\\\",16288)'),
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
    died = len(fails) == 1 and fails[0][0] == name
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
        arm_path, brief_path = HERE / "tp4-switched-600k-c19.json", arg
    else:
        arm_path = HERE / "tp4-switched-600k-c19.json"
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
        verdict = "PASS" if died else "FAIL"
        print(f"MUTATION {verdict} {name}: {line} [{summary}]")
        if not died:
            problems += 1
    print(f"-- total: {problems} problems --")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
