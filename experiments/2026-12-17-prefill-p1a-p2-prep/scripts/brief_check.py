#!/usr/bin/env python3
"""Offline check of experiments/2026-12-17-prefill-p1a-p2-prep/window-brief.md: nothing here reaches a node.

usage: python3 experiments/2026-12-17-prefill-p1a-p2-prep/scripts/brief_check.py [BRIEF]

1. Every ```sh block and every heredoc body passes bash -n; every PY heredoc compiles; no extracted body
   keeps its `ssh ... 'bash -s'` opener; every stdin-reading command line ends with `</dev/null`.
2. Determinism commands: the six canonical commands appear 6 times (once per boot), 36 lines, in order;
   every token_determinism_text.py line carries `--tokens 192 --long-lines 700 --wide`; every suite line
   carries the suite path and the four suite flags and the six labels; sudo command lines are 0; every
   `--apply` line is one of the four whitelisted ones.
3. The stop gate's body runs with HOME redirected and fake docker, curl, ssh and bin/spark: metrics
   unreachable, one metric line missing, in-flight 3 exit non-zero without the stop; drained to 0 and
   drains-after-busy stop; production already stopped prints and exits 0.
4. boot-arm.sh + boot-gate.sh run with a fake ssh, docker and bin/spark: control, P1a and P2 good boots pass;
   one reused=False, one written_bytes>0, wrong model path, wrong image, two image ids, missing dev line,
   6 switch lines, missing tier line, wrong threshold, wrong batched budget, not running and failed start
   each exit with their code and no "boot gate ok".
5. pack_window_commit and relay_bundle run against a placeholder fork (local bare repo with alternates):
   the pack succeeds for the branch tip with the thirteen literal hashes equal to sha256 of git show at
   the tip; refuses a wrong tip, a missing remote, a tip outside 79bcacbfc and a commit without a script;
   relay_bundle sends once.
6. Gate scripts on real receipts: arm_gate.py screen and record on the 1214 and copy31 release records
   (PASS) and the band edge table; det_same.py on the 12-15 determinism receipts (self-equal) and on a copy
   with one digest changed (rc 1).
7. Facts: the candidate lock differs from the release lock in exactly the expected fields; patch sha256;
   source manifest fingerprint equals patchset_sha256(lock); patch_count 749; series includes copy31 and
   0877; render token-counter differences (P1a vs control: image tag + profile label; P2 vs control:
   threshold pair + profile label); doctor offline on three arms; config/release-tests.json unchanged
   (175 gate files); timetable rows chain and sum to 230 with hard line 300; no placeholder tokens remain.
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-17-prefill-p1a-p2-prep"
BASE = "79bcacbfc6c59f7f27774a30dab8d9dacf708f76"
WINDOW_BRANCH = "aotsukiqx/prefill-p1a-p2-prep"
BUNDLE = "/tmp/prefill-p1a-p2.bundle"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="prefill-p1a-p2-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
CANONICAL = [
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL",
]
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/)")
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
SCP_LINE = ("  scp /tmp/prefill-p1a-p2.bundle sparkeb1a:/tmp/prefill-p1a-p2.bundle </dev/null "
            "|| { echo \"scp of the bundle failed\"; return 1; }")
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点"
STOP_HEADING = "### 2.3 在途门，然后停产"
HASHED = {
    "BOOT": "scripts/boot-arm.sh", "GATE": "scripts/boot-gate.sh", "DETSAME": "scripts/det_same.py",
    "ARMGATE": "scripts/arm_gate.py", "STEP": "scripts/run-step.sh", "LOCK": "upstreams.lock.json",
    "CTRL": "tp4-switched-control-dev.json", "P1A": "tp4-switched-p1a-dev.json",
    "P2": "tp4-switched-p2-dev.json", "SRC": "source.json",
    "PATCH": "vllm/0877-grouped-moe-gemm-warp-specialization.patch",
    "SERIES": "vllm/series", "SUITE": "suites/screen-prefill-eb1a.json",
}
APPLY_LINES = {
    "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json build image --apply >/dev/null 2>&1 </dev/null &",
    "nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-17-prefill-p1a-p2-prep/tp4-switched-p1a.json build distribute --apply >/dev/null 2>&1 </dev/null &",
}


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def make_stubs() -> None:
    STUB_DIR.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        path = STUB_DIR / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n')
        path.chmod(0o755)


def git(*args: str, cwd=None, check_rc: bool = True):
    result = subprocess.run(["git", *args], cwd=cwd or REPO, capture_output=True, text=True, check=False,
                            stdin=subprocess.DEVNULL, env=dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}"))
    if check_rc and result.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()[:200]}")
    return result


def git_bytes(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def section_block(text: str, heading: str):
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    match = re.search(r"```sh\n(.*?)\n```", rest[:following.start()] if following else rest, re.S)
    return match.group(1) if match else None


def static(text: str) -> None:
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    print(f"{len(blocks)} sh blocks")
    bodies = []
    lines = []
    for index, block in enumerate(blocks, 1):
        lines += block.splitlines()
        error = subprocess.run(["bash", "-n"], input=block + "\n", text=True, capture_output=True).stderr.strip()
        check(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            bodies.append(body)
            error = subprocess.run(["bash", "-n"], input=body + "\n", text=True, capture_output=True).stderr.strip()
            check(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = subprocess.run([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"],
                                       input=inner.group(1) + "\n", text=True, capture_output=True).stderr.strip()
                check(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#") and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    check(bool(readers) and not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null"
          + (f"; naked: {naked}" if naked else ""))
    stripped = [re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) for line in lines]
    found = [line for line in stripped if line in CANONICAL]
    check(found == CANONICAL * 6, "the six determinism commands appear verbatim, six times, in order: "
          + str([CANONICAL.index(c) for c in found]))
    r6g = [line for line in lines if "token_determinism_text.py" in line and line.strip().startswith("python3")]
    check(len(r6g) == 12 and all("--tokens 192 --long-lines 700 --wide" in line for line in r6g),
          "all twelve token_determinism_text.py lines carry --tokens 192 --long-lines 700 --wide")
    flags = "--compare none --allow-mismatch --cool-below 60 --cool-timeout 900"
    suite = [line for line in lines if "bench --suite" in line]
    suite_path = "experiments/2026-12-17-prefill-p1a-p2-prep/suites/screen-prefill-eb1a.json"
    check(len(suite) == 6 and all(suite_path in line and flags in line for line in suite),
          f"6 suite commands, all with {suite_path} and {flags}")
    labels = sorted(re.search(r"--label (\S+)", line).group(1) for line in suite)
    check(labels == ["control-b1", "control-b2", "p1a-b1", "p1a-b2", "p2-b1", "p2-b2"], f"the six suite labels: {labels}")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    unquote = lambda line: re.sub(r'"[^"]*"', '""', line.strip())
    applies = [line for line in lines if "--apply" in unquote(line)]
    allowed = {unquote(line) for line in APPLY_LINES}
    strangers = [line for line in applies if unquote(line) not in allowed]
    check(not strangers and len(applies) == 4, f"{len(applies)} --apply lines, each one of the four the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    local_tees = set()
    inside = set()
    for block in re.findall(r"```sh\n(.*?)\n```", text, re.S):
        local_tees |= set(re.findall(r"<<'EOF'[^\n]*tee ~/rt1217pp/([0-9a-z-]+)\.txt", block))
        local_part = re.sub(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", lambda m: "\n" * m.group(1).count("\n"), block + "\n", flags=re.S)
        local_tees |= set(re.findall(r"tee ~/rt1217pp/([0-9a-z-]+)\.txt", local_part))
        for body in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            inside |= set(re.findall(r"tee ~/rt1217pp/([0-9a-z-]+)\.txt", body.group(1)))
    section12 = text[text.find("## 12. 回执落盘"):]
    local_list = set(re.findall(r"`([0-9a-z-]+)`", section12.split("- 头节点")[0]))
    head_list = set(re.findall(r"([0-9a-z-]+)\.txt", section12.split("- 头节点")[1])) if "- 头节点" in section12 else set()
    missing_local = sorted(t for t in local_tees if t not in local_list)
    missing_head = sorted(t for t in inside if t not in head_list and t not in local_list)
    check(not missing_local and not missing_head,
          f"{len(local_tees)} local receipts teed to, each named in section 12; {len(inside)} head-side receipts named"
          + (f"; local not named: {missing_local}" if missing_local else "") + (f"; head not named: {missing_head}" if missing_head else ""))
    for needle in ("只筛不升", "不做 promotion", "12,288", "16,288", "16288", "12288",
                   "screen-prefill-eb1a.json", "--tokens 192 --long-lines 700 --wide",
                   "只有窗口能答", "det-same rc", "screen gate: PASS", "HOLD_END", "不跑发布测试门"):
        check(needle in text, f"the brief carries: {needle}")
    check("@@" not in text, "no unreplaced placeholder token remains")


def simulate_stop(body: str) -> None:
    sim = Path(tempfile.mkdtemp(prefix="prefill-p1a-p2-stop-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "nvmodels/spark-ds41f/bin").mkdir(parents=True)
    bin_dir.mkdir()
    calls = sim / "spark-calls.log"
    (bin_dir / "ssh").write_text('#!/bin/sh\necho "$(echo $1) containers=0 apps=0"\nexit 0\n')
    (bin_dir / "docker").write_text('#!/bin/sh\ncase "$*" in\n  *State.Running*) echo "${DOCKER_RUNNING:-true}";;\n  *) exit 0;;\nesac\n')
    (bin_dir / "nvidia-smi").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "curl").write_text('''#!/usr/bin/env python3
import os, sys
values = os.environ.get("CURL_QUEUE", "zero").split(",")
value = values[min(int(os.environ.get("CURL_POLL", "1")), len(values)) - 1]
if value == "down":
    sys.exit(7)
if value == "partial":
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
elif value == "busy":
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 3.0')
    print('vllm:num_requests_waiting{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
else:
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
    print('vllm:num_requests_waiting{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
''')
    (home / "nvmodels/spark-ds41f/bin/spark").write_text(f'#!/bin/sh\necho "$*" >> {calls}\necho "live: running: 4 nodes (fake)"\nexit 0\n')
    (sim / "env.sh").write_text('sleep() { CURL_POLL=$((CURL_POLL + 1)); export CURL_POLL; }\n')
    for name in ("ssh", "docker", "nvidia-smi", "curl"):
        (bin_dir / name).chmod(0o755)
    (home / "nvmodels/spark-ds41f/bin/spark").chmod(0o755)
    cases = [
        ("metrics unreachable", "down", "true", 2, 0, 12, "unknown"),
        ("one metric line missing", "partial", "true", 2, 0, 12, "unknown"),
        ("in flight 3", "busy", "true", 2, 0, 12, "3"),
        ("drained to 0", "zero", "true", 0, 1, 1, "0"),
        ("drains after three busy polls", "busy,busy,busy,zero", "true", 0, 1, 4, "0"),
        ("production already stopped", "zero", "false", 0, 0, 0, None),
    ]
    for label, queue, running, expected_rc, expected_stops, expected_polls, expected_last in cases:
        calls.write_text("")
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}",
                   BASH_ENV=str(sim / "env.sh"), CURL_QUEUE=queue, CURL_POLL="1", DOCKER_RUNNING=running)
        result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=env, check=False)
        made = calls.read_text().count("cluster stop --apply --parallel")
        inflight = re.findall(r"poll \d+: in_flight=(\S+)", result.stdout)
        ok = (result.returncode == expected_rc and made == expected_stops and len(inflight) == expected_polls
              and (inflight[-1] if inflight else None) == expected_last
              and (("ABORT: in_flight=" in result.stdout) == (expected_rc == 2))
              and (("production already stopped before 2.3" in result.stdout) == (expected_last is None)))
        check(ok, f"stop gate: {label}: rc={result.returncode} (expected {expected_rc}), cluster stop called {made} time(s), in_flight {inflight}")
    shutil.rmtree(sim, ignore_errors=True)


def simulate_boot() -> None:
    sim = Path(tempfile.mkdtemp(prefix="prefill-p1a-p2-boot-"))
    home, bin_dir = sim / "home", sim / "bin"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    (checkout / f"experiments/{NAME}/scripts").mkdir(parents=True)
    bin_dir.mkdir()
    for name in ("boot-arm.sh", "boot-gate.sh"):
        shutil.copyfile(EXP / "scripts" / name, checkout / f"experiments/{NAME}/scripts" / name)
    (checkout / "bin/spark").write_text('#!/bin/sh\necho "live: running: 4 nodes (fake)"\nexit "${SIM_START_RC:-0}"\n')
    (checkout / "bin/spark").chmod(0o755)
    (bin_dir / "ssh").write_text(r'''#!/bin/sh
[ "$1" = "-n" ] && shift
node=$1; shift
img="${SIM_IMAGE:-spark-ds41f:copy31-image-1}"; id="${SIM_ID:-sha256:1111111111111111111111111111111111111111111111111111111111111111}"
[ "$node" = spark-2fe7 ] && id="${SIM_LAST_ID:-$id}"
cmd="${SIM_CMD:-/hub/DeepSeek-V4.1-Flash-1214}"; [ "$node" = spark-2fe7 ] && cmd="${SIM_LAST_CMD:-$cmd}"
echo "created 2026-12-17T00:00:00.000000000Z running ${SIM_RUNNING:-true} image $img id $id profile ${SIM_PROFILE:-ARM}"
echo "$cmd"
echo "threshold=${SIM_THRESHOLD:-16288}"
echo "batched=${SIM_BATCHED:-16384}"
echo "dev_mode_lines=${SIM_DEV:-1}"
echo "switch_lines=${SIM_SWITCH:-7}"
echo "tier8192=${SIM_TIER:-1}"
if [ "$node" = spark-2fe7 ]; then rt="${SIM_LAST_RT:-8}"; wf="${SIM_LAST_WF:-0}"; else rt=8; wf=0; fi
if [ "$rt" = 9 ]; then echo "Engram packed rows layerX reused=False written_bytes=1234 pack_s=9.9"; else
  i=0; while [ $i -lt 2 ]; do echo "Engram packed rows layer$i reused=True written_bytes=0 pack_s=0.1"; i=$((i + 1)); done; fi
if [ "$wf" = 1 ]; then echo "Engram packed rows layerY reused=True written_bytes=4096 pack_s=0.2"; fi
''')
    (bin_dir / "ssh").chmod(0o755)
    for name in ("docker", "nvidia-smi"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / name).chmod(0o755)
    control = f"experiments/{NAME}/tp4-switched-control-dev.json"
    p1a = f"experiments/{NAME}/tp4-switched-p1a-dev.json"
    p2 = f"experiments/{NAME}/tp4-switched-p2-dev.json"
    base = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}")
    cases = [
        ("control good", control, "spark-ds41f:copy31-image-1", "16288", "1", {}, "0", True),
        ("P1a good", p1a, "spark-ds41f:prefill-p1a-1", "16288", "1", {}, "0", True),
        ("P2 good", p2, "spark-ds41f:copy31-image-1", "12288", "1", {}, "0", True),
        ("one rank reused=False", p1a, "spark-ds41f:prefill-p1a-1", "16288", "1", {"SIM_LAST_RT": "9"}, "0", False),
        ("one rank wrote bytes", p1a, "spark-ds41f:prefill-p1a-1", "16288", "1", {"SIM_LAST_WF": "1"}, "0", False),
        ("wrong model path", control, "spark-ds41f:copy31-image-1", "16288", "1", {"SIM_LAST_CMD": "/hub/DeepSeek-V4.1-Flash-1017"}, "0", False),
        ("wrong image tag", p1a, "spark-ds41f:prefill-p1a-1", "16288", "1", {"SIM_IMAGE": "spark-ds41f:prefill-p1a-2"}, "0", False),
        ("two image ids", control, "spark-ds41f:copy31-image-1", "16288", "1",
         {"SIM_LAST_ID": "sha256:2222222222222222222222222222222222222222222222222222222222222222"}, "0", False),
        ("no dev mode", control, "spark-ds41f:copy31-image-1", "16288", "1", {"SIM_DEV": "0"}, "0", False),
        ("6 switch lines", control, "spark-ds41f:copy31-image-1", "16288", "1", {"SIM_SWITCH": "6"}, "0", False),
        ("tier missing", control, "spark-ds41f:copy31-image-1", "16288", "1", {"SIM_TIER": "0"}, "0", False),
        ("threshold still 16288 on P2", p2, "spark-ds41f:copy31-image-1", "12288", "1", {"SIM_THRESHOLD": "16288"}, "0", False),
        ("batched lowered to 12288", p2, "spark-ds41f:copy31-image-1", "12288", "1", {"SIM_BATCHED": "12288"}, "0", False),
        ("container not running", control, "spark-ds41f:copy31-image-1", "16288", "1", {"SIM_RUNNING": "false"}, "0", False),
        ("start itself failed", control, "spark-ds41f:copy31-image-1", "16288", "1", {}, "1", False),
    ]
    for label, arm, image, threshold, dev, extra, start_rc, expect_ok in cases:
        env = dict(base, SIM_PROFILE=arm, SIM_IMAGE=image, SIM_THRESHOLD=threshold, SIM_START_RC=start_rc)
        env.update(extra)
        result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-arm.sh"), arm,
                                 "sim", image, "7", threshold, dev], text=True, capture_output=True, env=env,
                                check=False, stdin=subprocess.DEVNULL, cwd=str(checkout))
        ok = ("boot gate ok" in result.stdout) == expect_ok and (
            result.returncode == 0 if expect_ok else result.returncode != 0)
        check(ok, f"boot gate: {label}: rc={result.returncode}, 'boot gate ok' {'printed' if 'boot gate ok' in result.stdout else 'not printed'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-4:]))
    shutil.rmtree(sim, ignore_errors=True)


def relay(text: str) -> None:
    pack = section_block(text, PACK_HEADING)
    relay_block = section_block(text, RELAY_HEADING)
    check(pack is not None and "git bundle create /tmp/prefill-p1a-p2.bundle" in pack
          and '[ "$bundle_head" = "$WINDOW_SHA" ]' in pack, "pack block: creates /tmp/prefill-p1a-p2.bundle and compares bundle_head with WINDOW_SHA")
    outward = [line.strip() for line in (pack or "").splitlines() if OUTWARD.search(line)]
    check(pack is not None and not outward, "pack block starts no ssh, scp, sftp or rsync command" + (f"; found: {outward}" if outward else ""))
    check("case \"$H_BOOT $H_GATE" in (pack or ""), "pack block has the case line that stops on the sha256 of empty input")
    literals = re.findall(r'\[ "\$H_(\w+)" = ([0-9a-f]{64}) \]', pack or "")
    check(len(literals) == len(HASHED) and all(len(h) == 64 for _, h in literals), f"pack block compares {len(HASHED)} hashes with literals: {[n for n, _ in literals]}")
    check(text.find(PACK_HEADING) < text.find(STOP_HEADING), "the pack block comes before the stop gate")
    outward = [line for line in (relay_block or "").splitlines() if OUTWARD.search(line)]
    check(relay_block is not None and outward == [SCP_LINE] and "git fetch" not in relay_block,
          "relay block's only outward command is the one scp line, and it has no git fetch" + (f"; found: {outward}" if outward != [SCP_LINE] else ""))
    if pack is None or relay_block is None:
        return
    sim = Path(tempfile.mkdtemp(prefix="prefill-p1a-p2-relay-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "rt1217pp").mkdir(parents=True)
    bin_dir.mkdir()
    for name in STUBS:
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {sim}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "prefill-p1a-p2.bundle")
    window_ref = next((ref for ref in (f"refs/heads/{WINDOW_BRANCH}", f"refs/remotes/fork/{WINDOW_BRANCH}")
                       if git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}").returncode == 0), None)
    if window_ref is None:
        check(False, f"sim_pack_ok: this checkout has a ref of {WINDOW_BRANCH} for the placeholder remote")
        shutil.rmtree(sim, ignore_errors=True)
        return
    window_sha = git("rev-parse", window_ref).stdout.strip()
    objects = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) / "objects"

    def alternates(path: Path) -> Path:
        (path / "objects/info").mkdir(parents=True, exist_ok=True)
        (path / "objects/info/alternates").write_text(f"{objects}\n")
        return path

    def placeholder(name: str) -> Path:
        path = sim / name
        git("init", "--quiet", "--bare", str(path))
        return alternates(path)

    def workdir(remote: Path) -> Path:
        path = sim / f"wt-{len(list(sim.glob('wt-*'))) + 1}"
        git("init", "--quiet", str(path))
        alternates(path)
        git("remote", "add", "fork", str(remote), cwd=path)
        return path

    def stub_lines(name: str) -> list:
        path = sim / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def clear():
        for name in STUBS:
            (sim / f"{name}.log").write_text("")

    def run(block: str, cwd: Path, sha: str, tail: str = ""):
        body = "\n".join(line if OUTWARD.search(line) else line.replace(BUNDLE, bundle) for line in block.splitlines())
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}", WINDOW_SHA=sha)
        return subprocess.run(["bash", "-s"], input=body + "\n" + tail, text=True, capture_output=True, env=env, cwd=cwd, check=False)

    bare = placeholder("fork.git")
    git("fetch", "--quiet", str(REPO), f"+{window_ref}:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    wt = workdir(bare)
    expected = {var: sha256(git_bytes("show", f"{window_sha}:experiments/{NAME}/{path}")) for var, path in HASHED.items()}
    wrong = window_sha[:-1] + ("0" if window_sha[-1] != "0" else "1")
    over = int(git("rev-list", "--count", f"{BASE}..{window_sha}").stdout.strip())
    clear()
    result = run(pack, wt, window_sha, '\necho "bundle_head=$bundle_head"\n')
    listed = git("bundle", "list-heads", bundle, cwd=wt, check_rc=False).stdout.split()
    receipt = (home / "rt1217pp/1-relay-local.txt").read_text() if (home / "rt1217pp/1-relay-local.txt").exists() else ""
    check(result.returncode == 0 and f"commits over 79bcacbfc: {over}" in result.stdout and f"bundle_head={window_sha}" in result.stdout
          and listed[:1] == [window_sha] and f"bundle_head={window_sha}" in receipt
          and all(f"H_{name}={value}" in result.stdout for name, value in expected.items())
          and all(EMPTY_SHA256 != value for value in expected.values()) and not any("__H_" in line for line in pack.splitlines()),
          f"sim_pack_ok: pack_window_commit returns 0 for the branch tip ({over} commits over 79bcacbfc), the bundle head is WINDOW_SHA, "
          "the thirteen hashes equal sha256 of git show at WINDOW_SHA, and 1-relay-local.txt carries the same values")
    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/prefill-p1a-p2/", cwd=wt).stdout.strip()
    check(result.returncode == 1 and "relay tip is" in result.stdout and not left,
          "sim_pack_wrong_sha: a WINDOW_SHA off by one digit returns 1, prints 'relay tip is' and leaves no temporary ref")
    result = run(pack, workdir(sim / "no-such-remote.git"), window_sha)
    check(result.returncode == 1 and "fetch failed" in result.stdout, "sim_pack_fetch_fails: a missing remote returns 1 and prints 'fetch failed'")
    orphan = sim / "orphan"
    git("init", "--quiet", str(orphan))
    identity = ("-c", "user.name=sim", "-c", "user.email=sim@example.invalid", "-c", "commit.gpgsign=false")
    (orphan / "README").write_text("x\n")
    git("add", "README", cwd=orphan)
    git(*identity, "commit", "--quiet", "-m", "orphan", cwd=orphan)
    git("fetch", "--quiet", str(orphan), f"+HEAD:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    orphan_sha = git("rev-parse", f"refs/heads/{WINDOW_BRANCH}", cwd=bare).stdout.strip()
    result = run(pack, wt, orphan_sha)
    check(result.returncode == 1 and "does not descend from 79bcacbfc" in result.stdout, "sim_pack_outside_base: a tip outside 79bcacbfc returns 1")
    # a commit on the base line missing one script
    partial = sim / "partial"
    git("init", "--quiet", str(partial))
    alternates(partial)
    git("fetch", "--quiet", str(REPO), f"+{BASE}:refs/heads/base", cwd=partial)
    git("checkout", "--quiet", "-B", "base", cwd=partial)
    git(*identity, "commit", "--quiet", "--allow-empty", "-m", "empty", cwd=partial)
    partial_sha = git("rev-parse", "HEAD", cwd=partial).stdout.strip()
    git("fetch", "--quiet", str(partial), f"+HEAD:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    result = run(pack, wt, partial_sha)
    check(result.returncode == 1 and "sha256 of empty input" in result.stdout, "sim_pack_missing_script: a commit lacking the scripts returns 1 on the empty-sha guard")
    # restore the real tip, rebuild the bundle with it, and run the relay
    git("fetch", "--quiet", str(REPO), f"+{window_ref}:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    run(pack, wt, window_sha)
    clear()
    result = run(relay_block, sim, window_sha)
    check(result.returncode == 0 and len(stub_lines("scp")) == 1 and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          f"sim_relay_ok: relay_bundle sends once ({len(stub_lines('scp'))} scp, no other stub)")
    shutil.rmtree(sim, ignore_errors=True)


def gate_scripts() -> None:
    env = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
    gate = EXP / "scripts" / "arm_gate.py"
    ref = "manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched"
    cand = "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched"
    if not (REPO / ".work/sonar").is_dir():
        check(True, "arm_gate.py runs skipped: no .work/sonar checkout")
    else:
        result = subprocess.run([sys.executable, str(gate), "screen", ref, ref, cand, cand], cwd=REPO, text=True, capture_output=True, env=env)
        check(result.returncode == 0 and "screen gate: PASS" in result.stdout, f"arm_gate.py screen on the 1214/copy31 records: rc={result.returncode}")
        result = subprocess.run([sys.executable, str(gate), "record", cand, ref], cwd=REPO, text=True, capture_output=True, env=env)
        check(result.returncode == 0 and "record comparison" in result.stdout, f"arm_gate.py record on the records: rc={result.returncode}")
    import importlib.util
    spec = importlib.util.spec_from_file_location("arm_gate", gate)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    bands = [
        (module.decode_band, [(-2.01, "fail"), (-2.0, "stop"), (-1.0, "pass"), (0.0, "pass")]),
        (module.grid_band, [(-0.5, "pass"), (1.0, "pass"), (1.01, "stop"), (2.0, "stop"), (2.01, "fail")]),
        (module.prefill_band, [(-3.01, "fail"), (-3.0, "stop"), (-2.0, "pass"), (5.0, "pass")]),
    ]
    ok = all(fn(value) == want for fn, table in bands for value, want in table)
    check(ok, "arm_gate.py band edges (decode, grid, prefill)")
    # det_same on real receipts
    det_dir = REPO / "experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/det-b2"
    if det_dir.is_dir():
        result = subprocess.run([sys.executable, str(EXP / "scripts" / "det_same.py"), str(det_dir), str(det_dir)],
                                cwd=REPO, text=True, capture_output=True, env=env)
        check(result.returncode == 0 and "same-boot determinism" in result.stdout, f"det_same.py on the 12-15 det-b2 receipts: rc={result.returncode}")
        sim = Path(tempfile.mkdtemp(prefix="prefill-p1a-p2-det-"))
        copy = sim / "det-b1"
        shutil.copytree(det_dir, copy)
        lp = copy / "lp1.txt"
        text = lp.read_text()
        m = re.search(r'("reference_sha256": ")([0-9a-f]{12})', text)
        if m:
            lp.write_text(text.replace(m.group(0), m.group(1) + ("0" if m.group(2)[0] != "0" else "1") + m.group(2)[1:], 1))
        result = subprocess.run([sys.executable, str(EXP / "scripts" / "det_same.py"), str(det_dir), str(copy)],
                                cwd=REPO, text=True, capture_output=True, env=env)
        check(result.returncode == 1, f"det_same.py on a copy with one digest changed: rc={result.returncode}")
        shutil.rmtree(sim, ignore_errors=True)
    else:
        check(False, f"det receipts missing: {det_dir}")


def facts(text: str) -> None:
    lock = json.loads((EXP / "upstreams.lock.json").read_text())
    release = json.loads((REPO / "releases/spark-ds41f-1214-copy31/upstreams.lock.json").read_text())
    diff = [(key, lock[key], release[key]) for key in sorted(set(lock) | set(release)) if lock.get(key) != release.get(key)]
    expected_diff_keys = ["captured_at", "source_manifest", "sources", "updated_at"]
    vdiff = sorted(k for k in set(lock["sources"]["vllm"]) | set(release["sources"]["vllm"])
                   if lock["sources"]["vllm"].get(k) != release["sources"]["vllm"].get(k))
    check([d[0] for d in diff] == expected_diff_keys and vdiff == ["expected_tree", "patch_count", "patch_head", "patch_series"],
          f"lock vs release differs in {[d[0] for d in diff]} and vllm {vdiff}")
    check(lock["generated_from_baseline"] == "2026-12-16-spark-ds41f-1214-copy31", "lock generated_from_baseline stays the release baseline")
    check(lock["source_manifest"] == f"experiments/{NAME}/source.json", "lock source_manifest names the candidate's own source.json")
    src = json.loads((EXP / "source.json").read_text())
    sys.path.insert(0, str(REPO))
    from spark_ds41f import build
    fingerprint = build.patchset_sha256(lock["sources"]["vllm"])
    check(lock["sources"]["vllm"]["patch_count"] == 749 and src["vllm"]["patch_count"] == 749, "patch_count is 749 in lock and source manifest")
    check(fingerprint == src["vllm"]["patchset_sha256"] == lock["sources"]["vllm"].get("patchset_sha256", fingerprint),
          f"patchset_sha256 matches lock/source ({fingerprint[:16]}…)")
    patch = EXP / "vllm/0877-grouped-moe-gemm-warp-specialization.patch"
    patch_sha = sha256(patch.read_bytes())
    series = (EXP / "vllm/series").read_text().splitlines()
    check(series == ["include ../../2026-12-16-copy31-image/vllm/series", "0877-grouped-moe-gemm-warp-specialization.patch"],
          "candidate series includes copy31's series and 0877")
    check(lock["sources"]["vllm"]["patch_head"] == src["vllm"]["patch_head"] and lock["sources"]["vllm"]["expected_tree"] == src["vllm"]["expected_tree"],
          "lock and source manifest agree on patch_head and expected_tree")
    check(len(lock["sources"]["vllm"]["patch_head"]) == 40 and len(lock["sources"]["vllm"]["expected_tree"]) == 40
          and lock["sources"]["vllm"]["patch_head"] != "27b970e7f23ab3f58664beac5a33866b92ccd416"
          and lock["sources"]["vllm"]["expected_tree"] != "a3fc638f0867c49f88a97484b66815d8f4b75126",
          f"new patch_head/tree recorded ({lock['sources']['vllm']['patch_head'][:12]}, {lock['sources']['vllm']['expected_tree'][:12]})")
    # release-tests unchanged
    diff_rt = git("diff", BASE, "HEAD", "--", "config/release-tests.json", cwd=REPO, check_rc=False)
    rt = json.loads((REPO / "config/release-tests.json").read_text())
    check(diff_rt.stdout.strip() == "" and len(rt["gate"]) == 175, f"config/release-tests.json unchanged, 175 gate files")
    # doctor and renders
    env = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
    for arm in ("tp4-switched-control-dev.json", "tp4-switched-p1a-dev.json", "tp4-switched-p2-dev.json", "tp4-switched-p1a.json", "tp4-switched-p2.json"):
        result = subprocess.run(["./bin/spark", "--cluster-config", f"experiments/{NAME}/{arm}", "doctor"],
                                cwd=REPO, text=True, capture_output=True, env=env)
        check(result.returncode == 0 and "configuration OK" in result.stdout, f"doctor offline {arm}: rc={result.returncode}")
    # token counters of renders
    def render(arm):
        result = subprocess.run(["./bin/spark", "--cluster-config", f"experiments/{NAME}/{arm}", "render", "spark-eb1a"],
                                cwd=REPO, text=True, capture_output=True, env=env)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return Counter(result.stdout.split())
    try:
        control = render("tp4-switched-control-dev.json")
        p1a = render("tp4-switched-p1a-dev.json")
        p2 = render("tp4-switched-p2-dev.json")
        p2_arm_render = render("tp4-switched-p2.json")
        d1 = control - p1a
        d1b = p1a - control
        check(dict(d1) == {"spark-ds41f:copy31-image-1": 1} and dict(d1b) == {"spark-ds41f:prefill-p1a-1": 1},
              f"P1a render vs control differs only in the image name: {dict(d1)} / {dict(d1b)}")
        d2 = control - p2
        d2b = p2 - control
        check(dict(d2) == {"16288": 1} and dict(d2b) == {"12288": 1},
              f"P2 dev render vs control differs only in --long-prefill-token-threshold 16288->12288: {dict(d2)} / {dict(d2b)}")
        check(render("tp4-switched-p2.json") == p2_arm_render, "P2 production render is stable")
    except RuntimeError as error:
        check(False, f"render failed: {error}")
    # timetable
    rows = re.findall(r"^\|\s*([0-9.]+[^|]*) \| T\+(\d+) 到 T\+(\d+) \| (\d+) min \|", text, re.M)
    check(len(rows) == 18, f"timetable has 18 rows: {len(rows)}")
    if rows:
        starts = [int(r[1]) for r in rows]
        ends = [int(r[2]) for r in rows]
        mins = [int(r[3]) for r in rows]
        ok = all(ends[i] == starts[i] + mins[i] for i in range(len(rows)))
        ok = ok and all(starts[i] == ends[i - 1] for i in range(1, len(rows)))
        ok = ok and starts[0] == 0 and ends[-1] == 230 and sum(mins) == 230
        check(ok, f"timetable rows chain from T+0 to T+{ends[-1] if rows else '?'} and sum to {sum(mins)}")
    check("硬线默认 **T+300" in text or "WINDOW_HARD_MIN:-300" in text, "hard line default is 300 minutes")
    check("只有窗口能答" in text, "the brief carries the window-only list")


def mutations(text: str) -> None:
    # a few static mutations on a copy of the brief must drop the PASS count
    def count_fail(candidate: str) -> int:
        saved = list(FAILED)
        FAILED.clear()
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            static(candidate)
        n = len(FAILED)
        FAILED[:] = saved
        return n
    base = count_fail(text)
    m1 = text.replace("--wide --no-logprobs $URL", "--no-logprobs $URL", 1)
    check(count_fail(m1) > base, "mutation: dropping --wide from one determinism line fails the static check")
    m2 = text.replace("ssh -n sparkeb1a 'systemctl --user start", "sudo ssh -n sparkeb1a 'systemctl --user start", 1)
    check(count_fail(m2) > base, "mutation: adding sudo in one line fails the static check")
    m3 = text.replace("--cool-timeout 900 --label control-b1", "--label control-b1", 1)
    check(count_fail(m3) > base, "mutation: dropping one suite flag fails the static check")


def main() -> int:
    make_stubs()
    os.environ["PATH"] = f"{STUB_DIR}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    static(text)
    stop = section_block(text, STOP_HEADING)
    if stop is None:
        check(False, "stop gate section found")
    else:
        m = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", stop + "\n", re.S)
        check(m is not None, "stop gate block has a heredoc body")
        if m:
            simulate_stop(m.group(1))
    simulate_boot()
    relay(text)
    gate_scripts()
    facts(text)
    mutations(text)
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"refusing stubs on PATH: {STUB_DIR}; refused calls: {len(refused)}")
    for line in refused:
        check(False, f"a session-level stub was called, not a simulation stand-in: {line}")
    shutil.rmtree(STUB_DIR, ignore_errors=True)
    print(f"{len(FAILED)} failure(s)" if FAILED else "all checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
