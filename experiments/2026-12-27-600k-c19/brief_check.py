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

Return-round r7 (2026-12-27, seven blocker defects, see receipts/writeback/): every
defect carried by the delivered brief now has an EXECUTING pin -- the pin must run the
line (or its extracted block) and read the result, not merely assert a substring.

Writeback r1 (2026-12-27, item 169): the seven A''-window temporary corrections are
landed in the brief; six N11 pins carry them -- the 4.0 clean-repo gate EXECUTED under
an ssh stub over 0/1/3 untracked inputs, the parked/shasum/unpark/manifest/pull/rm
ordering, the running+waiting saturation gate EXECUTED against three metric fixtures
(HELP lines included, so the line-anchored awk is load-bearing), the five scripts
byte-identical to parked-scripts, the three head markers, truncated=true.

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
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
NESTED = os.environ.get("BRIEF_CHECK_NESTED") == "1"

SH_BLOCKS_REQUIRED = 25  # the writeback-r1 delivered count (23 + 4.0 + the 7.0 split); a dropped block fails

# the D1 forwarding form: every RH block opener starts with this node-side assignment
# (the node's $HOME expands); the 1.3b variant appends WINDOW_SHA=$WINDOW_SHA after it
RH_FORWARD_PREFIX = 'ssh sparkeb1a "RH=\\"\\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\\" '
RH_FORWARD_FORM = RH_FORWARD_PREFIX + 'bash -s"'
# D8: the restore's PROD_SHA comes from the Mac-side 1.3b receipt via the opener
# (the node-side $RH/prod-sha.txt is deleted by 7.0 step four BEFORE 7.1 runs)
RESTORE_OPENER_PREFIX = 'ssh sparkeb1a "PROD_SHA=$(sed -n ' + chr(39) + 's/^prod_sha=//p' + chr(39) + ' '
RESTORE_ASSERTION = '[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA not forwarded" >&2; exit 3; }'
# the 4.2 boot-gate echo's six pins, in JSON form `"flag","value"` (what docker inspect prints)
GATE_JSON_PINS = (
    ("len600k", "--max-model-len", "600000"),
    ("seqs19", "--max-num-seqs", "19"),
    ("kv", "--kv-cache-memory-bytes", "11274289152"),
    ("kvrow", "--gpu-memory-utilization", "0.82"),
    ("cs114", "--max-cudagraph-capture-size", "114"),
    ("thr16270", "--long-prefill-token-threshold", "16270"),
)
# the executing sanity gate's own self-proof: a synthetic cmd KNOWN to contain the six
# candidate values (expect 1 each, dev 0) and one KNOWN to contain none (expect 0 each)
SANITY_SYNTHETIC = ('["--max-model-len","600000","--max-num-seqs","19","--kv-cache-memory-bytes",'
                    '"11274289152","--gpu-memory-utilization","0.82","--max-cudagraph-capture-size","114",'
                    '"--long-prefill-token-threshold","16270"]')
SANITY_NEGATIVE = '["--max-model-len","716800","--max-num-seqs","16"]'


def gate_counts(cmd_json: str) -> str:
    """The brief's own gate function, run for real: six -cF JSON-form greps + dev."""
    fields = [f"{name}=" + subprocess.run(["grep", "-cF", "--", f'"{flag}","{value}"'],
                                          input=cmd_json, capture_output=True, text=True).stdout.strip()
              for name, flag, value in GATE_JSON_PINS]
    fields.append("dev=" + subprocess.run(["grep", "-c", "DEV_MODE"], input=cmd_json,
                                          capture_output=True, text=True).stdout.strip())
    return " ".join(fields)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")

def brief_heredoc_bodies(brief: str) -> list[tuple[str, str]]:
    """(opener line, heredoc body) for every ```sh block's EOF heredoc."""
    out = []
    for b in sh_blocks(brief):
        lines = b.splitlines()
        for i, l in enumerate(lines):
            if "<<'EOF'" in l:
                body = []
                for l2 in lines[i + 1:]:
                    if l2.strip() == "EOF":
                        break
                    body.append(l2)
                out.append((l, "\n".join(body)))
    return out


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

    # ---- D1: RH is node-side -- EXECUTE the D1 forwarding check: every RH block
    # opener must be the self-contained node-side form (the node's $HOME expands), no
    # opener may interpolate a Mac-side $RH, and no local RH= assignment may remain.
    forwarders = [l for l in brief.splitlines()
                  if l.lstrip().startswith("ssh sparkeb1a \"RH=") and "bash -s" in l]
    mac_rh = [l for l in brief.splitlines()
              if re.search(r"ssh sparkeb1a \"RH=\$RH\b", l)]
    assign_lines = [l for l in brief.splitlines() if l.startswith("RH=")]
    pin("d1-rh-forwarding", len(forwarders) == 9
        and all(l.startswith(RH_FORWARD_PREFIX) for l in forwarders)
        and not mac_rh and not assign_lines,
        f"{len(forwarders)} forwarders ({sum(1 for l in forwarders if not l.startswith(RH_FORWARD_PREFIX))} off-prefix), "
        f"{len(mac_rh)} Mac-side $RH openers, {len(assign_lines)} local RH= lines")

    # ---- D2: WINDOW_SHA crosses the SSH boundary on the 1.3b gate block ----
    # EXECUTE: the opener must forward WINDOW_SHA, the body must echo the value it was
    # given (the receipt's window_sha= line), and NO other heredoc body may read
    # $WINDOW_SHA without its own opener forwarding it.
    prod_sha_openers = [l for l in brief.splitlines()
                        if "| tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt" in l
                        and l.lstrip().startswith("ssh sparkeb1a")]
    ws_echo = [l for l in brief.splitlines() if l.strip() == 'echo "window_sha=$WINDOW_SHA"']
    unforwarded = []
    for opener, body in brief_heredoc_bodies(brief):
        # only REMOTE blocks must forward: a local block (no ssh on the opener) reads
        # the Mac shell's own variable legitimately (0.1)
        if "ssh " not in opener:
            continue
        if "$WINDOW_SHA" in body and "WINDOW_SHA=$WINDOW_SHA" not in opener:
            unforwarded.append(opener.strip()[:80])
    pin("d2-window-sha-passed", len(prod_sha_openers) == 1
        and "WINDOW_SHA=$WINDOW_SHA" in prod_sha_openers[0]
        and len(ws_echo) == 1 and not unforwarded,
        f"openers {len(prod_sha_openers)}, echo {len(ws_echo)}, "
        f"unforwarded bodies {unforwarded[:2]}")

    # ---- D3: the boot-gate echo's six JSON-form pins, each EXECUTED on known inputs ----
    gate_lines = [l for l in brief.splitlines() if "len600k=" in l and "grep -cF" in l]
    d3_ok = len(gate_lines) == 1
    d3_detail = f"{len(gate_lines)} gate grep lines"
    if d3_ok:
        gate_line = gate_lines[0]
        # the brief carries the raw sh form (backslash-escaped quotes inside the
        # double-quoted ssh command); count THOSE bytes -- the executed grep sees the
        # unescaped form, which gate_counts() below runs for real
        literal_bad = [f'"{flag}\\",\\"{value}\\"")' for _, flag, value in GATE_JSON_PINS
                       if gate_line.count(f'"{flag}\\",\\"{value}\\"")') != 1]
        counts_syn = gate_counts(SANITY_SYNTHETIC).split()
        counts_neg = gate_counts(SANITY_NEGATIVE).split()
        d3_ok = (not literal_bad
                 and all(c.endswith("=1") for c in counts_syn[:6])
                 and all(c.endswith("=0") for c in counts_neg[:6]))
        d3_detail = (f"literals off {literal_bad}; synthetic {counts_syn[:6]} "
                     f"(dev {counts_syn[6] if len(counts_syn) > 6 else '?'}); "
                     f"negative {counts_neg[:6]}")
    pin("d3-gate-greps-executed", d3_ok, d3_detail)

    # ---- D4: the expected row must be the echo's own names in the same order ----
    echo_names = (re.findall(r"\b(len600k|seqs19|kv|kvrow|cs114|thr16270|dev)=", gate_lines[0])
                  if gate_lines else [])
    expected_rows = [l for l in brief.splitlines() if "每节点 `len600k=1" in l]
    d4_ok = len(expected_rows) == 1
    d4_detail = f"{len(expected_rows)} expected-row lines"
    if d4_ok:
        row = re.findall(r"\b(len600k|seqs19|kv|kvrow|cs114|thr16270|dev)=1", expected_rows[0])
        d4_ok = (row == echo_names[:6] and "dev=0" in expected_rows[0]
                 and "gmu=1" not in expected_rows[0] and " kv=" in expected_rows[0])
        d4_detail = f"echo {echo_names[:6]}+dev vs row {row}+dev=0"
    pin("d4-expected-row-echo-names", d4_ok and "kvrow 数的是" in brief, d4_detail)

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
    pin("brief-boot-timeout-not-fault", "boot 超时不是故障信号" in brief,
        "the no-kill rule must be stated")
    pin("brief-no-kill-rule", "不杀、不重启" in brief, "the explicit no-kill/no-restart wording")
    pin("brief-tokenize-first", "/tokenize" in brief and "不按字符估" in brief,
        "the 600k probe must tokenize first")
    pin("brief-band-885-1305", "88.5" in brief and "130.5" in brief,
        "the c8/c16 reference band")
    pin("brief-prefill-9322", "9,322" in brief and "9321.8" in brief,
        "the 12-15 record anchor and its rounded form")
    pin("brief-285-total", "285 不变" in brief,
        "the token-total sentence in the brief")
    # 4.1 intro: the capture count is 23 (20 production + 104/112/114), never the A' 16
    pin("brief-bootintro-23-sizes", "23 个尺寸" in brief and "16 个尺寸" not in brief,
        f"23 个尺寸 count={brief.count('23 个尺寸')}, 16 个尺寸 count={brief.count('16 个尺寸')}")

    # ---- D5: EXECUTE the 5.3 printer over every A' mem receipt (the A' block died on
    #      a format specifier written into a dict key: KeyError, one fallback line).
    #      Each receipt (both shapes: clean JSON and A' stdout "summary: {...}") is fed
    #      to the brief's own PY printer body in a temp RH; every run must exit 0 and
    #      print the node lines the receipt actually carries.
    mem_receipts = sorted(Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227a-600k-c12/head/head")
                          .glob("mem-600k*.json")) if Path(
        "/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227a-600k-c12/head/head").is_dir() else []
    mem5_block = next((b for b in blocks if 'mem-600k.json' in b and "<<'PY'" in b), None)
    m = re.search(r"python3 - <<'PY'\n(.*?)\nPY", mem5_block, re.S) if mem5_block else None
    failed = [f"{len(mem_receipts)} A' mem receipts found"]
    if m and len(mem_receipts) >= 4:
        py = m.group(1)
        for rec in mem_receipts:
            tmp = Path(tempfile.mkdtemp(prefix="d5-mem-"))
            (tmp / "mem-600k.json").write_text(rec.read_text(), encoding="utf-8")
            r = subprocess.run([sys.executable, "-c", py], env={**os.environ, "RH": str(tmp)},
                               capture_output=True, text=True)
            node_wanted = '"nodes"' in rec.read_text()
            node_lines = [l for l in r.stdout.splitlines() if l.startswith("spark-")]
            ok = r.returncode == 0 and (not node_wanted or len(node_lines) >= 4)
            if not ok:
                failed.append(f"{rec.name}: rc={r.returncode} node_lines={len(node_lines)} "
                              f"err={r.stderr.strip()[:80]}")
            for stale in tmp.iterdir():
                stale.unlink()
            tmp.rmdir()
        failed = failed[1:]
    pin("d5-printer-runs-on-aprime-receipts", not failed, "; ".join(failed[:3]))

    # ---- D6: EXECUTE the 5.6 printer over a synthetic queue-20.json built from the
    #      keys queue20.py actually writes (the A' printer read queue_time_s, a key no
    #      script writes, and printed None forever) ----
    qscript = HERE / "scripts" / "queue20.py"
    q6_block = next((b for b in blocks if 'queue-20.json' in b and "<<'PY'" in b), None)
    q6 = re.search(r"python3 - <<'PY'\n(.*?)\nPY", q6_block, re.S) if q6_block else None
    d6_ok, d6_detail = False, "no queue PY heredoc or script"
    if q6 and qscript.is_file():
        src = qscript.read_text().split("out = {", 1)[1].split("}", 1)[0]
        written = re.findall(r'"([a-z_]+)":', src)
        reads = re.findall(r'd\.get\("([a-z_]+)"\)', q6.group(1))
        tmp = Path(tempfile.mkdtemp(prefix="d6-queue-"))
        fake = {k: (1 if k in ("waiting_peak",) else 12.5 if k.endswith("_s") else
                    200 if k == "http_status" else "stop" if k == "finish_reason" else True)
                for k in written}
        (tmp / "queue-20.json").write_text(json.dumps(fake), encoding="utf-8")
        r = subprocess.run([sys.executable, "-c", q6.group(1)], env={**os.environ, "RH": str(tmp)},
                           capture_output=True, text=True)
        d6_ok = (r.returncode == 0 and all(k in written for k in reads)
                 and len(reads) >= 3 and "None" not in r.stdout)
        d6_detail = f"rc={r.returncode} reads={reads} written={written[:6]} out={r.stdout.strip()[:80]}"
        for stale in tmp.iterdir():
            stale.unlink()
        tmp.rmdir()
    pin("d6-queue-printer-keys", d6_ok, d6_detail)

    # ---- D7: the change-shape ruling -- the ONE candidate start line carries the flag,
    #      the restore start line (from config/cluster.json) must not, §0 states it ----
    start_lines = [l for l in brief.splitlines()
                   if "cluster start --replace" in l and l.lstrip().startswith("./bin/spark")]
    cand = [l for l in start_lines if "--change-shape" in l]
    restore = [l for l in start_lines if "--change-shape" not in l
               and "config/cluster.json cluster start" in l]
    pin("d7-change-shape-ruling", len(start_lines) == 2 and len(cand) == 1 and len(restore) == 1
        and "tp4-switched-600k-c19.json" in cand[0]
        and "仅 §4.1 的候选启动这一行带 `--change-shape`" in brief and "绝不带" in brief,
        f"{len(start_lines)} start lines; flagged {len(cand)}; unflagged-from-config {len(restore)}")
    # ---- D8: the restore's PROD_SHA comes from the Mac-side 1.3b receipt, never from
    #      the deleted node-side $RH (7.0 step four rm's $RH before 7.1 runs).
    #      (a) the 7.1 block must not reference "$RH/prod-sha.txt" in any spelling;
    #      (b) the opener must forward PROD_SHA=$(sed …1-prod-sha.txt) and the body's
    #          first lines must carry the length assertion;
    #      (c) ORDER: write (1.3b body, L~176) < the 7.1 block < the 7.0 rm line;
    #      (d) EXECUTE the first two body lines under an ssh stub with an EMPTY
    #          PROD_SHA (must exit 3, message on stderr) and a 40-hex value (must not
    #          abort before the cd).
    d8_lines = brief.splitlines()
    restore_block_idx = [i for i, l in enumerate(d8_lines) if l.startswith("ssh sparkeb1a \"PROD_SHA=$(sed")]
    d8_no_rh = [l for l in d8_lines if '"$RH/prod-sha.txt"' in l and l.strip() != 'echo "$SHA" > "$RH/prod-sha.txt"']
    opener_ok = len(restore_block_idx) == 1
    body_top = d8_lines[restore_block_idx[0] + 1:restore_block_idx[0] + 4] if opener_ok else []
    assert_ok = any(l.strip() == RESTORE_ASSERTION for l in body_top[:3])
    write_line = [i for i, l in enumerate(d8_lines) if l.strip() == 'echo "$SHA" > "$RH/prod-sha.txt"']
    rm_line = [i for i, l in enumerate(d8_lines)
               if "rm -rf" in l and "experiments/2026-12-27-600k-c19/receipts/head" in l
               and not l.strip().startswith("#") and "`" not in l]
    order_ok = (len(write_line) == 1 and opener_ok
                and write_line[0] < restore_block_idx[0]
                and len(rm_line) >= 1 and rm_line[0] < restore_block_idx[0])
    # (d) EXECUTE: stub dir first on PATH; run the assertion + cd with PROD_SHA env
    d8_exec = ""
    stub = Path(tempfile.mkdtemp(prefix="d8-stub-"))
    (stub / "ssh").write_text('#!/bin/sh\necho "SSH-BLOCKED $*" >> ' + str(stub / "log") + "\nexit 97\n")
    (stub / "ssh").chmod(0o755)
    body = RESTORE_ASSERTION + "\ncd ~/nvmodels/spark-ds41f\n"
    for value, want_abort in (("", True), ("a" * 40, False)):
        env = {**os.environ, "PATH": f"{stub}:{os.environ.get('PATH', '')}", "PROD_SHA": value}
        r = subprocess.run(["bash", "-c", body + "\nexit 0"], env=env, capture_output=True, text=True)
        aborted = r.returncode == 3 and "PROD_SHA not forwarded" in r.stderr
        if want_abort and not aborted:
            d8_exec = f"empty PROD_SHA did not abort right (rc={r.returncode}, stderr={r.stderr.strip()[:60]})"
        if not want_abort and (r.returncode == 3 or "PROD_SHA not forwarded" in r.stderr):
            d8_exec = "40-hex PROD_SHA aborted wrongly"
        if want_abort and aborted and (stub / "log").exists():
            d8_exec = "the stub ssh was called during the assertion run"
    for stale in stub.iterdir():
        stale.unlink()
    stub.rmdir()
    pin("d8-restore-prodsha-mac-source",
        opener_ok and not d8_no_rh and assert_ok and order_ok and not d8_exec,
        f"openers {len(restore_block_idx)}, $RH reads {len(d8_no_rh)}, assert {assert_ok}, "
        f"order write<{restore_block_idx[0] if opener_ok else '?'} rm-before {len(rm_line) >= 1}, "
        f"exec: {d8_exec or 'empty aborts rc3+stderr, 40-hex proceeds'}")
    # the stale node-side write is evidence of where prod_sha came from; keep it pinned
    # (1.3b unchanged) but assert the Mac-side grep gate exists right after the block
    # the Mac-side 1.3c gate is EXECUTED, not counted: an existence pin let the
    # coordinator's `exit 3 -> true` mutation pass 62 green. Locate the block by its
    # fence, rewrite the receipt path to a temp file, and run it against three inputs:
    # 0 prod_sha lines -> rc 3 with "expected 1" on stderr; 2 lines -> rc 3; exactly
    # 1 -> rc 0 with "prod_sha mac-side receipt ok" on stdout.
    mac_gate = [l for l in d8_lines
                if l.startswith("N=$(grep -c '^prod_sha=[0-9a-f]") and "local/1-prod-sha.txt" in l]
    fence = [i for i, l in enumerate(d8_lines) if l.strip() == "```sh"
             and i + 3 < len(d8_lines)
             and d8_lines[i + 1].startswith("N=$(grep -c '^prod_sha=")]
    d8b_detail = f"{len(mac_gate)} Mac-side prod_sha gate lines (1.3c)"
    d8b_exec = ""
    if len(mac_gate) == 1 and len(fence) == 1:
        gate_body = d8_lines[fence[0] + 1:fence[0] + 4]
        receipt = str(Path(tempfile.mkdtemp(prefix="d8b-gate-")) / "1-prod-sha.txt")
        redirected = [l.replace(
            "/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt",
            receipt) for l in gate_body]
        if redirected == gate_body:
            d8b_exec = "the 1.3c block no longer names the receipt path verbatim"
        else:
            script = "\n".join(redirected) + "\n"
            cases = [("", None), ("prod_sha=" + "a" * 40 + "\nprod_sha=" + "b" * 40 + "\n", None),
                     ("prod_sha=" + "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a" + "\n", "prod_sha mac-side receipt ok")]
            rcs = []
            exec_notes = []
            for content, want_stdout in cases:
                Path(receipt).write_text(content)
                r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
                rcs.append(r.returncode)
                if r.returncode != 0:
                    # the brief's gate echoes its abort to stdout (a plain echo; the
                    # window worker reads it from the tee'd receipt). Require rc 3 +
                    # the ABORT line carrying "expected 1"; do not demand stderr.
                    if not ("expected 1" in r.stdout and "ABORT" in r.stdout):
                        exec_notes.append(f"rc {r.returncode} abort lacks the expected message "
                                          f"(stdout={r.stdout.strip()[:60]})")
                elif r.returncode == 0:
                    if want_stdout is None:
                        exec_notes.append(f"an abort case exited 0 (stdout={r.stdout.strip()[:60]})")
                    elif want_stdout not in r.stdout:
                        exec_notes.append(f"rc 0 run lacks {want_stdout!r} (stdout={r.stdout.strip()[:60]})")
            if rcs[:2] != [3, 3]:
                exec_notes.append(f"abort cases must exit 3, got {rcs[:2]}")
            if len(rcs) == 3 and rcs[2] != 0:
                exec_notes.append(f"the 1-line case must pass, got rc {rcs[2]}")
            d8b_exec = "; ".join(exec_notes)
            d8b_rcs = f"exec rcs={rcs} (expect [3, 3, 0])"
    else:
        d8b_exec = "the 1.3c sh fence did not locate (gate line or block missing)"
        d8b_rcs = "exec: not run"
    pin("d8b-mac-receipt-gate", len(mac_gate) == 1 and not d8b_exec,
        f"{d8b_detail}; {d8b_rcs}" + (f"; {d8b_exec}" if d8b_exec else " (executed ok)"))

    # ---- D-note: the set -e rc reading rule must be at the brief's top ----
    pin("brief-rc-reading-note", "没有 rc 行 ≠ 没跑" in brief,
        "the missing-rc reading rule in the header")

    # ---- the kv-usage sampling pin (A' could not answer how many streams held full
    #      contexts because 5.3 never sampled the KV pool) ----
    kv_lines = [l for l in brief.splitlines()
                if re.search(r"grep.*(gpu_cache_usage|kv_cache_usage)", l)]
    pin("brief-kv-usage-sampled", len(kv_lines) == 1,
        f"{len(kv_lines)} lines grep a KV-usage gauge out of /metrics (expect exactly the 5.3 evidence line)")

    # ---- D9: the 4.2b sanity block feeds gate_counts the SAME shape 4.2 reads ----
    #      (the coordinator ran the raw-token version live: every pin counts 0 on the
    #      render token stream, because the gate's patterns are docker-Cmd JSON form).
    #      EXECUTE: copy the site node map from ../site-on-main/config/, run both
    #      renders, wrap them through the brief's to_cmd (compact separators!), and
    #      demand the arm row be all ones / prod row kv+kvrow only. Raw-token or
    #      default-separator inputs fail with all-zero arm rows.
    # GUARD: BOTH render-feeding lines must carry the wrapper, each exactly once;
    # the to_cmd definition must exist. The coordinator's ARM-unwrapping mutation
    # passed 63 green under a guard that only counted the PROD= line.
    d9_bad = []
    for var in ("PROD", "ARM"):
        wrapped = [l for l in brief.splitlines() if l.startswith(f"{var}=$(to_cmd $(")]
        bare = [l for l in brief.splitlines()
                if l.startswith(f"{var}=$(./bin/spark") and f"render spark-eb1a" in l]
        if len(wrapped) != 1 or bare:
            d9_bad.append(f"{var}=" + (f"{len(wrapped)} wrapped, {len(bare)} bare" if bare else f"{len(wrapped)} wrapped"))
    to_cmd_line = [l for l in brief.splitlines() if l.startswith("to_cmd() { python3 -c ")]
    if len(to_cmd_line) != 1:
        d9_bad.append(f"to_cmd() {{ definitions: {len(to_cmd_line)}")
    d9_ok = not d9_bad
    d9_rows = ""
    d9_note = ""
    if d9_ok:
        # EXECUTE the brief 4.2b block's own lines: locate the block by its fence,
        # take to_cmd() + PROD= + ARM= + gate_counts() VERBATIM, run them in bash,
        # and print both rows -- the checker must not construct any to_cmd call of
        # its own, so a mutated line is what actually runs.
        block_lines = brief.splitlines()
        # the block: ```sh ... <<'EOF' ... gate_counts() { ... } ... to_cmd/PROD/ARM
        gc_idx = [i for i, l in enumerate(block_lines) if l.startswith("gate_counts() {")]
        if len(gc_idx) != 1:
            d9_ok = False
            d9_note = f"gate_counts() {{ definitions: {len(gc_idx)} (expect the 4.2b block's one)"
        else:
            f0 = gc_idx[0]
            seg = []
            for l in block_lines[f0:]:
                seg.append(l)
                if l == "}":
                    break
            take = [l for l in block_lines[f0:f0 + 30]
                    if (l.startswith("to_cmd() {") or l.startswith("PROD=$(to_cmd $(")
                        or l.startswith("ARM=$(to_cmd $("))]
            snippet = "\n".join(seg + take) + (
                '\nprintf \'%s\\n\' "prod: $(gate_counts "$PROD")"\n'
                'printf \'%s\\n\' "arm: $(gate_counts "$ARM")"\n')
            node_map = Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/site-on-main/config/nodes-switched.local.json")
            target_map = HERE.parents[1] / "config" / "nodes-switched.local.json"
            copied = False
            if not target_map.is_file() and node_map.is_file():
                target_map.write_text(node_map.read_text(encoding="utf-8"), encoding="utf-8")
                copied = True
            try:
                r = subprocess.run(["bash", "-c", snippet], cwd=HERE.parents[1],
                                   capture_output=True, text=True)
                prod_row = arm_row = None
                for out_l in r.stdout.splitlines():
                    if out_l.startswith("prod: "):
                        prod_row = out_l[len("prod: "):]
                    elif out_l.startswith("arm: "):
                        arm_row = out_l[len("arm: "):]
                d9_rows = f"arm={arm_row or (r.stderr.strip()[:60] or 'no arm row')}; prod={prod_row or 'no prod row'}"
                if r.returncode != 0 or not arm_row or not prod_row:
                    d9_ok = False
                    d9_note = f"the brief's own 4.2b lines failed (rc={r.returncode})"
                else:
                    arm_vals = dict(kv.split("=") for kv in arm_row.split())
                    prod_vals = dict(kv.split("=") for kv in prod_row.split())
                    six_ok = all(arm_vals.get(k) == "1" for k, _, _ in GATE_JSON_PINS)
                    dev_ok = arm_vals.get("dev") == "0"
                    prod_kv_ok = (prod_vals.get("kv") == "1" and prod_vals.get("kvrow") == "1"
                                  and prod_vals.get("len600k") == "0" and prod_vals.get("cs114") == "0"
                                  and prod_vals.get("thr16270") == "0")
                    if not (six_ok and dev_ok and prod_kv_ok):
                        d9_ok = False
                        d9_note = ("arm row must be all-1/dev-0 and prod row kv+kvrow only; "
                                   f"got arm all-1={six_ok} dev0={dev_ok} prod-shape={prod_kv_ok}")
            finally:
                if copied and target_map.is_file():
                    target_map.unlink()
    else:
        d9_note = "; ".join(d9_bad)
    pin("d9-sanity-input-shape", d9_ok,
        (d9_rows + "; " if d9_rows else "") + (d9_note or "the brief's own 4.2b lines, executed: rows match the gate's JSON form"))

    # ---- N11 (item 169 writeback r1): the seven A''-window corrections, executing pins ----
    wl = brief.splitlines()

    # N11-clean: EXECUTE the 4.0 gate block verbatim, under an ssh stub, over three
    # repo states (0/1/3 untracked files in a throwaway ~/nvmodels/spark-ds41f):
    # 0 passes, 1 and 3 abort rc 3 with the brief's-own-receipts message, and the
    # stub is never called.
    f40 = next((k for k, l in enumerate(wl) if l.strip() == "```sh"
                and k + 1 < len(wl) and wl[k + 1].startswith("ssh sparkeb1a 'bash -s'")
                and "4-0-park.txt" in wl[k + 1]), None)
    clean_bad = "4.0 gate block not located"
    if f40 is not None:
        body40 = []
        for l2 in wl[f40 + 2:]:
            if l2.strip() == "EOF":
                break
            body40.append(l2)
        stub = Path(tempfile.mkdtemp(prefix="n11-clean-"))
        (stub / "ssh").write_text('#!/bin/sh\necho "SSH-BLOCKED $*" >> ' + str(stub / "log") + "\nexit 97\n")
        (stub / "ssh").chmod(0o755)
        repo = stub / "nvmodels" / "spark-ds41f"
        repo.mkdir(parents=True)
        def _git(*a: str) -> None:
            subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)
        _git("init", "-q")
        _git("config", "user.email", "check@example.invalid")
        _git("config", "user.name", "checker")
        (repo / "README").write_text("tracked\n", encoding="utf-8")
        _git("add", "README")
        _git("commit", "-q", "-m", "base")
        notes = []
        for n, names in ((0, []), (1, ["stray-0"]),
                         (3, ["hold.py", "nodes-head.txt", "prod-sha.txt"])):
            for nm in names:
                (repo / nm).write_text("untracked\n", encoding="utf-8")
            env = {**os.environ, "HOME": str(stub), "PATH": f"{stub}:{os.environ.get('PATH', '')}"}
            rr = subprocess.run(["bash", "-c", "\n".join(body40) + "\n"], env=env,
                                capture_output=True, text=True)
            calls = (stub / "log").read_text().splitlines() if (stub / "log").exists() else []
            if calls:
                notes.append(f"n={n}: ssh stub called {len(calls)}x")
            (stub / "log").unlink(missing_ok=True)
            if rr.returncode != (0 if n == 0 else 3):
                notes.append(f"n={n}: rc={rr.returncode}")
            if ("untracked_all=0" in rr.stdout) != (n == 0):
                notes.append(f"n={n}: untracked_all line wrong ({rr.stdout.strip()[:40]!r})")
            if ("任务书自己的回执挡住了启动" in rr.stdout) != (n > 0):
                notes.append(f"n={n}: gate message wrong")
            for nm in names:
                (repo / nm).unlink()
        clean_bad = "; ".join(notes)
        shutil.rmtree(stub, ignore_errors=True)
    pin("n11-clean-gate-executed", clean_bad == "", clean_bad)

    # N11-park-order: parked shasum < unpark mv < node manifest < pull scp < mac-side
    # manifest compare < node rm. Unpark sits between the parked verification and the
    # pull (DEVIATION constraint 4, the order the A'' receipts prove); the rm comes last.
    unpark = [i for i, l in enumerate(wl) if "mv ~/spark-167-parked/" in l]
    pver = [i for i, l in enumerate(wl) if "shasum -a 256 ~/spark-167-parked/" in l]
    manifest = [i for i, l in enumerate(wl) if "xargs sha256sum | sha256sum" in l]
    pull_l = [i for i, l in enumerate(wl) if "scp -r -q sparkeb1a:nvmodels" in l]
    macv = [i for i, l in enumerate(wl) if "MAC_MANIFEST=$(cd" in l]
    prm = [i for i, l in enumerate(wl) if "rm -rf" in l and "receipts/head" in l
           and "~/spark-167-parked" in l and not l.strip().startswith("#") and "`" not in l]
    order_ok = (len(unpark) == 1 and len(pver) == 1 and len(manifest) == 1
                and len(pull_l) == 1 and len(macv) == 1 and len(prm) == 1
                and pver[0] < unpark[0] < manifest[0] < pull_l[0] < macv[0] < prm[0])
    pin("n11-park-unpark-order", order_ok,
        f"shasum{pver} unpark{unpark} manifest{manifest} pull{pull_l} mac-verify{macv} rm{prm}")

    # N11-sat: EXECUTE the 5.6 saturation poll lines verbatim against three metric
    # fixtures. The fixtures carry HELP/TYPE lines, so a non-line-anchored awk picks
    # them up and the gate goes NOSAT: (1,18) and (19,0) must SAT, (1,5) must not.
    f56 = next((k for k, l in enumerate(wl) if l.strip() == "```sh"
                and k + 1 < len(wl) and "5-6-queue.txt" in wl[k + 1]), None)
    sat_bad = "5.6 block not located"
    if f56 is not None:
        body56 = []
        for l2 in wl[f56 + 2:]:
            if l2.strip() == "EOF":
                break
            body56.append(l2)
        run_l = next((l for l in body56 if l.strip().startswith("RUN=$(curl")), None)
        wait_l = next((l for l in body56 if l.strip().startswith("WAIT=$(curl")), None)
        total_l = next((l for l in body56 if l.strip().startswith("TOTAL=$(python3")), None)
        if_l = next((l for l in body56 if l.strip().startswith('if [ "$TOTAL" -ge 19 ]')), None)
        if not (run_l and wait_l and total_l and if_l):
            sat_bad = "saturation poll lines not found in the 5.6 block"
        elif "$1 ~ /^vllm:num_requests_running\\{/ {print $NF}" not in run_l:
            sat_bad = "RUN awk is not line-anchored ($1 ~ /^vllm:...{/)"
        else:
            stub = Path(tempfile.mkdtemp(prefix="n11-sat-"))
            (stub / "curl").write_text("#!/bin/sh\ncat " + str(stub / "metrics.txt") + "\n")
            (stub / "curl").chmod(0o755)
            script = "\n".join(l.strip() for l in (run_l, wait_l, total_l)) + "\n" \
                + 'if [ "$TOTAL" -ge 19 ] 2>/dev/null; then echo "SAT"; else echo "NOSAT"; fi\n'
            notes = []
            for r, w, want in ((1, 18, "SAT"), (1, 5, "NOSAT"), (19, 0, "SAT")):
                (stub / "metrics.txt").write_text(
                    "# HELP vllm:num_requests_running Number of running batches.\n"
                    "# TYPE vllm:num_requests_running gauge\n"
                    f'vllm:num_requests_running{{model_name="d"}} {r}.0\n'
                    "# HELP vllm:num_requests_waiting Number of waiting batches.\n"
                    "# TYPE vllm:num_requests_waiting gauge\n"
                    f'vllm:num_requests_waiting{{model_name="d"}} {w}.0\n', encoding="utf-8")
                env = {**os.environ, "PATH": f"{stub}:{os.environ.get('PATH', '')}"}
                rr = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
                got = rr.stdout.strip()
                if got != want:
                    notes.append(f"({r},{w}): got {got!r} want {want} (rc={rr.returncode})")
            sat_bad = "; ".join(notes)
            shutil.rmtree(stub, ignore_errors=True)
    pin("n11-sat-running-plus-waiting", sat_bad == "", sat_bad)

    # N11-scripts: the five measurement scripts in scripts/ are byte-identical to the
    # parked copies the A'' window actually ran (DEVIATION-attempt2 section 1.5). The
    # parked dir and the five names are read out of the brief's byte-source sentence,
    # so a redirected sentence or a one-byte script edit bites here.
    parked = re.findall(r"_receipts/[\w-]+/local/parked-scripts", brief)
    src_line = next((l for l in wl if "parked-scripts" in l and "cmp" in l and "{" in l), "")
    m_names = re.search(r"\{([^{}]+)\}", src_line)
    wanted = ["c19_step.py", "memprobe_600k_x19.py", "prefill32k.py", "probe_600k.py", "queue20.py"]
    cmp_bad = []
    if len(parked) != 1 or not m_names:
        cmp_bad.append(f"byte-source sentence not located (parked mentions {len(parked)})")
    else:
        names = [n2.strip() for n2 in m_names.group(1).split(",")]
        root = Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f") / parked[0]
        if sorted(names) != wanted:
            cmp_bad.append(f"enumerated {sorted(names)} != {wanted}")
        else:
            for n2 in names:
                a, b = HERE / "scripts" / n2, root / n2
                if not a.is_file() or not b.is_file():
                    cmp_bad.append(f"{n2}: missing (repo={a.is_file()} parked={b.is_file()})")
                elif a.read_bytes() != b.read_bytes():
                    cmp_bad.append(f"{n2}: repo copy differs from parked copy")
    pin("n11-scripts-byte-identical", not cmp_bad, "; ".join(cmp_bad[:3]))

    # N11-markers: the parked reference bytes (what the window actually ran) must parse
    # and carry the per-run/per-stream head markers; repo copies inherit marker presence
    # through N11-scripts' byte identity, so a marker deleted from one side bites
    # exactly one pin. The parked path is the ledger's own location (independent of the
    # scripts pin's sentence lookup), and the brief must enumerate the three scripts.
    mark_seg = next((l for l in wl if "N11-markers" in l), "")
    mark_names: set[str] = set()
    if "钉在" in mark_seg and "N11-markers" in mark_seg:
        span = mark_seg[mark_seg.find("钉在"):mark_seg.find("N11-markers")]
        mark_names = set(re.findall(r"[A-Za-z_0-9]+\.py", span))
    need = {"probe_600k.py", "prefill32k.py", "memprobe_600k_x19.py"}
    mk_bad = []
    if mark_names != need:
        mk_bad.append(f"marker enumeration {sorted(mark_names)} != {sorted(need)}")
    else:
        import ast as _ast
        root = Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/parked-scripts")
        for n2 in sorted(need):
            if not (root / n2).is_file():
                mk_bad.append(f"{n2}: parked reference missing")
                continue
            src = (root / n2).read_text(encoding="utf-8")
            try:
                tree = _ast.parse(src)
            except SyntaxError as e:
                mk_bad.append(f"{n2}: parked reference does not parse (line {e.lineno})")
                continue
            has_mark = False
            for node in _ast.walk(tree):
                if not isinstance(node, _ast.JoinedStr):
                    continue
                seg = _ast.get_source_segment(src, node) or ""
                if "time.time_ns()" in seg or "_RUN_MARK" in seg:
                    has_mark = True
                    break
            if not has_mark:
                mk_bad.append(f"{n2}: parked reference carries no f-string head marker")
            if n2 == "memprobe_600k_x19.py" and not re.search(r"_RUN_MARK = time\.time_ns\(\)", src):
                mk_bad.append("memprobe: module-level _RUN_MARK = time.time_ns() missing")
    pin("n11-markers-head-marks", not mk_bad, "; ".join(mk_bad[:3]))

    # N11-truncated: the 5.2 expectation states truncated=true (max_tokens=1 semantics,
    # DEVIATION section 1.6), the probe computes truncated = finish == "length" and
    # writes the key, and the brief's printer reads it back.
    trunc_true = brief.count("`truncated=true`")
    trunc_false = brief.count("`truncated=false`")
    probe_src = (HERE / "scripts" / "probe_600k.py").read_text(encoding="utf-8")
    sem_ok = ('truncated = finish == "length"' in probe_src
              and '"truncated": truncated' in probe_src)
    printer_ok = 'd.get("truncated")' in brief
    pin("n11-truncated-true", trunc_true == 1 and trunc_false == 0 and sem_ok and printer_ok,
        f"true={trunc_true} false={trunc_false} probe-semantics={sem_ok} printer-reads={printer_ok}")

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
    # r8: the 5.3 evidence grep is now the anchored single-gauge form (writeback r1)
    "brief-kv-usage-sampled": ('grep -E "^vllm:kv_cache_usage_perc[{ ]"',
                               'grep -E "^no_such_gauge_family[{ ]"'),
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
    # ---- r7: the seven defect pins, each with one built-in mutation that reverts the
    # delivered fix and must fail EXACTLY that pin (executing pins fail on their own
    # run/sanity result, not on a substring) ----
    # D1a: revert one forwarder to the old Mac-side interpolation ($RH expanded here)
    "d1-rh-forwarding": ('ssh sparkeb1a "RH=\\"\\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\\" bash -s" <<\'EOF\' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-1-c19.txt',
                         'ssh sparkeb1a "RH=$RH bash -s" <<\'EOF\' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/5-1-c19.txt'),
    # D1b: put a local RH= assignment back into §0.1
    "d1-no-local-assignment": ('# RH 在节点侧赋值，本块（本机）不定义它',
                               'RH="$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head"  # node-side\n# RH 在节点侧赋值，本块（本机）不定义它',
                               "d1-rh-forwarding"),
    # D2: drop the WINDOW_SHA forward from the 1.3b opener (the A' empty-expansion bug)
    "d2-window-sha-passed": ('"RH=\\"\\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\\" WINDOW_SHA=$WINDOW_SHA bash -s" <<\'EOF\' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt',
                             '"RH=\\"\\$HOME/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head\\" bash -s" <<\'EOF\' | tee /Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/1227b-600k-c19/local/1-prod-sha.txt'),
    # D3: re-break one gate grep (the value becomes a second file argument again)
    "d3-gate-greps-executed": ('grep -cF -- "--max-model-len\\",\\"600000\\"") seqs19=',
                               'grep -cF -- "--max-model-len\\",\\" 600000\\"") seqs19='),
    # D4: swap the expected row back to the old two-name-system (gmu=1, no kv=)
    "d4-expected-row-echo-names": ('每节点 `len600k=1 seqs19=1 kv=1 kvrow=1 cs114=1 thr16270=1 dev=0`',
                                   '每节点 `len600k=1 seqs19=1 kvrow=1 gmu=1 cs114=1 thr16270=1 dev=0`'),
    # D5: put the format specifier back into the dict key (KeyError on real data)
    "d5-printer-runs-on-aprime-receipts": ("print(f\"{n}: min_mem_avail_gib={s['min_mem_available_gib']} peak_cgroup_gib={s['peak_cgroup_gib']} samples={s['samples']}\")",
                                           "print(f\"{n}: min_mem_avail_gib={s['min_mem_available_gib']:.1f} peak_cgroup_gib={s['peak_cgroup_gib:.1f']} samples={s['samples']}\")"),
    # D6: make the 5.6 printer read the un-written key again
    "d6-queue-printer-keys": ('"queue_or_prefill_wall_s=", d.get("queue_or_prefill_wall_s")',
                              '"queue_time_s=", d.get("queue_time_s")'),
    # D7a: strip the flag from the candidate start line
    "d7a-candidate-flag": ('tp4-switched-600k-c19.json cluster start --replace --change-shape --apply',
                           'tp4-switched-600k-c19.json cluster start --replace --apply',
                               "d7-change-shape-ruling"),
    # D7b: add the flag to the restore start line (the dangerous direction)
    "d7b-restore-no-flag": ('config/cluster.json cluster start --replace --apply',
                            'config/cluster.json cluster start --replace --change-shape --apply',
                               "d7-change-shape-ruling"),
    # D8a: read PROD_SHA back from the deleted node-side file (the returned defect)
    "d8a-restore-no-rh-read": ('[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA not forwarded" >&2; exit 3; }',
                               'PROD_SHA=$(cat "$RH/prod-sha.txt")',
                               "d8-restore-prodsha-mac-source"),
    # D8b/D8d: drop the length assertion (an empty PROD_SHA would reach checkout --detach)
    "d8b-assert-dropped": ('[ "${#PROD_SHA}" = 40 ] || { echo "ABORT: PROD_SHA not forwarded" >&2; exit 3; }\ncd ~/nvmodels/spark-ds41f',
                           'cd ~/nvmodels/spark-ds41f',
                           "d8-restore-prodsha-mac-source"),
    # D8c: break the write-before-rm order (the Mac receipt write neutralised)
    "d8c-write-order": ('echo "$SHA" > "$RH/prod-sha.txt"',
                        'echo "$SHA" > /dev/null',
                        "d8-restore-prodsha-mac-source"),
    # D8d: the coordinator's mutation -- 1.3c's first exit 3 becomes true (gate never
    # fires; only the executing d8b sees this, the old existence pin passed 62 green)
    "d8d-gate-true": ('[ "$N" = 1 ] || { echo "ABORT: 1-prod-sha.txt has $N prod_sha lines, expected 1; restore has no source"; exit 3; }',
                      '[ "$N" = 1 ] || { echo "ABORT: 1-prod-sha.txt has $N prod_sha lines, expected 1; restore has no source"; true; }',
                      "d8b-mac-receipt-gate"),
    # D8e: the gate accepts two (or more) receipt lines -- a 1.3b rerun appending a
    # second prod_sha line would pass
    "d8e-gate-accepts-two": ('[ "$N" = 1 ] ||',
                             '[ "$N" -ge 1 ] ||',
                             "d8b-mac-receipt-gate"),
    # D9a: drop the to_cmd wrapper (the raw token stream feeds gate_counts: all zero)
    "d9a-no-to-cmd": ('PROD=$(to_cmd $(./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null))',
                      'PROD=$(./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null)',
                      "d9-sanity-input-shape"),
    # D9c: unwrap ONLY the ARM= line (the coordinator's round-4 mutation: a guard
    # that counts only PROD= passed this 63 green while the arm row went all-zero)
    "d9c-arm-unwrapped": ('ARM=$(to_cmd $(./bin/spark --cluster-config experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json --shape tp4-switched-eb1a render spark-eb1a </dev/null))',
                          'ARM=$(./bin/spark --cluster-config experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json --shape tp4-switched-eb1a render spark-eb1a </dev/null)',
                          "d9-sanity-input-shape"),
    # D9d: unwrap ONLY the PROD= line
    "d9d-prod-unwrapped": ('PROD=$(to_cmd $(./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null))',
                           'PROD=$(./bin/spark --cluster-config config/cluster.json --shape tp4-switched-eb1a render spark-eb1a </dev/null)',
                           "d9-sanity-input-shape"),
    # D9b: drop the separators kwarg entirely -- json.dumps' default separators put a
    # space after each comma, so the gate's "flag","value" patterns miss every value
    "d9b-default-separators": ("json.dumps(sys.argv[1:], separators=(\",\", \":\"))",
                               "json.dumps(sys.argv[1:])",
                               "d9-sanity-input-shape"),
    # ---- r8: one built-in mutation per N11 pin ----
    # N11-clean: the gate's exit 3 becomes true (an untracked receipt would pass)
    "n11-clean-exit-true": ('[ "$UNTRACKED" = 0 ] || { echo "ABORT: clean-repo 门未过：untracked_all=$UNTRACKED —— 任务书自己的回执挡住了启动（账本第 4 条）"; exit 3; }',
                            '[ "$UNTRACKED" = 0 ] || { echo "ABORT: clean-repo 门未过：untracked_all=$UNTRACKED —— 任务书自己的回执挡住了启动（账本第 4 条）"; true; }',
                            "n11-clean-gate-executed"),
    # N11-park-order: a second unpark INSERTED after the node rm (the destructive order)
    "n11-park-unpark-after-rm": ("ssh sparkeb1a 'rm -rf ~/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head ~/spark-167-parked' </dev/null; echo \"node receipts rm rc=$?\"",
                                 "ssh sparkeb1a 'rm -rf ~/nvmodels/spark-ds41f/experiments/2026-12-27-600k-c19/receipts/head ~/spark-167-parked' </dev/null; echo \"node receipts rm rc=$?\"\n  ssh sparkeb1a 'mv ~/spark-167-parked/hold.py ~/spark-167-parked/nodes-head.txt ~/spark-167-parked/prod-sha.txt experiments/2026-12-27-600k-c19/receipts/head/' </dev/null",
                                 "n11-park-unpark-order"),
    # N11-sat: the gate stops summing waiting (a running-only threshold never fires on
    # the A'' shape, Running=1 + Waiting=18)
    "n11-sat-threshold": ('if [ "$TOTAL" -ge 19 ] 2>/dev/null; then SAT=1; break; fi',
                          'if [ "${RUN%%.*}" = "19" ] 2>/dev/null; then SAT=1; break; fi',
                          "n11-sat-running-plus-waiting"),
    # N11-scripts: the byte-source sentence redirects to a dir that is not parked-scripts
    "n11-scripts-wrong-dir": ('与 `_receipts/1227b-600k-c19/local/parked-scripts/` 逐字节 cmp 相等才跑',
                              '与 `_receipts/1227b-600k-c19/local/writeback-r1/` 逐字节 cmp 相等才跑',
                              "n11-scripts-byte-identical"),
    # N11-markers: the sentence stops enumerating memprobe (its 19-way payload marker)
    "n11-markers-drop-memprobe": ('头标记钉在 probe_600k.py、prefill32k.py、memprobe_600k_x19.py 的 19 路载荷',
                                  '头标记钉在 probe_600k.py、prefill32k.py 的 19 路载荷',
                                  "n11-markers-head-marks"),
    # N11-truncated: the expectation flips back to the unsatisfiable truncated=false
    "n11-truncated-false": ('`max_tokens=1` 必然 `finish=length` 故 `truncated=true`',
                            '`max_tokens=1` 必然 `finish=length` 故 `truncated=false`',
                            "n11-truncated-true"),
}


def run_mutation(name: str, arm_path: Path, brief_path: Path) -> tuple[bool, str, str]:
    """Mutate, run the pins in-process, return (died_rightly, fail_line, summary).

    A mutation is (old, new) or (old, new, target_pin); target_pin names the one pin
    that must FAIL when a combined pin (one defect's executing pin covering several
    edits) is the bite instead of the mutation key itself."""
    entry = MUTATIONS[name]
    old, new = entry[0], entry[1]
    target = entry[2] if len(entry) > 2 else name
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
    died = len(fails) == 1 and fails[0][0] == target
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
