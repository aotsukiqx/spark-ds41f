#!/usr/bin/env python3
"""Offline check of experiments/2026-12-17-weave-prefill/window-brief.md: nothing here reaches a node.

  experiments/2026-12-17-weave-prefill/scripts/brief_check.py [BRIEF]

1. Every ```sh block and every ``<<'EOF'`` heredoc body passes ``bash -n``; every ``PY`` heredoc compiles; no
   extracted body keeps its ``ssh ... 'bash -s'`` opener; every stdin-reading command line ends with
   ``</dev/null``.
2. The six determinism commands appear verbatim, three times (candidate b1, candidate b2, weave 2048 b1,
   control b2), with the three flags on both token_determinism_text.py lines; every bench line carries the
   suite flags of the 12-15 and 12-16 windows.
3. sudo: the command lines with sudo in the sh blocks are listed and must be 0; the ``--apply`` lines are
   listed and each must be one of the five the brief means.
4. The stop gate's body runs with HOME redirected and fake docker, curl and bin/spark: metrics unreachable,
   one metric line missing and non-zero in-flight all exit non-zero without the stop; only a drain to zero
   stops; production already stopped prints and exits 0.
5. boot-arm.sh + boot-gate.sh run with a fake ssh (the remote pipelines' output), docker and bin/spark: the
   reused-Engram case passes for "unset" and for a weave value; one reused=False line, one written_bytes>0
   line, a wrong model path, a wrong image, a dev line, a weave line missing where one is due, a weave line
   present where none is due, a wrong weave value, a failed start each exit with their code and no
   "boot gate ok".
6. replay.sh with a fake docker (the container's env) and a fake burst_send.py: the arm check passes when
   the weave line is the one expected; a wrong weave value, a dev line and a failing burst each stop with
   their code, and no request is sent when the arm check fails.
7. The relay: the pack block creates /tmp/weave-prefill.bundle before the stop and starts no ssh, scp, sftp
   or rsync command; the 3.1 block's only outward command is the one scp line. Both functions run against a
   placeholder fork (a local bare repository whose objects come from this checkout through alternates; no
   GitHub): the pack succeeds for the window tip with the nine literal hashes, refuses a wrong tip, a
   missing remote, a tip outside 79bcacbfc6 and a commit without one script; relay_bundle sends once.
8. The gate scripts on real lines: burst_read.py and burst_gate.py on the 2026-12-16 replays (12-16's
   receipts, copied into .work/ by the checker from the coordinator's bot directory when present, else
   skipped): the readings reproduce the 12-17 tables, the gate's bands judge the two fixed tiers stop and
   fail. det_record.py on the 12-15 receipts (6 of 6, --one) and with one hash digit changed (rc 1);
   arm_gate.py proxy on six copies of a real c1.json (PASS) and with one value scaled by 0.95 (STOP).
   rt_collect.py --compare on the baseline plus the new file (PASS), with one count changed and one status
   not ok (FAIL each).
9. Every shell closing check in the brief runs with two inputs, all-success and one-failure: the stop gate
   (section 4), the boot gate (5), the replay arm check (6), the prepare/image/distribute rc gates, the
   image-labels gate, the burst gate, the proxy gate, the restore verify's need() function. Each must pass
   the first and fail the second.
10. Facts: the candidate lock differs from the copy31 release's lock in exactly the seven leaves and
    carries patch_count 749 and the expected tree; the source manifest's series and fingerprint; the
    patch's sha256; the frozen files (0873 and every patch before it, the two candidate experiments' locks
    and arms, config/cluster.json, releases/) byte-identical to site/on-main; the renders of the candidate
    and the two weave arms differ from production's and from each other by exactly what the brief says;
    every reused block cmps against git show of the 12-16 brief apart from its named substitutions; every
    local receipt the brief tees to is named in section 12; the timetable rows chain and sum to the stated
    total; every heading's minutes are a row of the table.
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-17-weave-prefill"
PREV = "2026-12-16-copy31-image"
SOURCE_COMMIT = "79bcacbfc"
RT = "rt1217wp"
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
SCP_LINE = ("  scp /tmp/weave-prefill.bundle sparkeb1a:/tmp/weave-prefill.bundle </dev/null "
            '|| { echo "scp of the bundle failed"; return 1; }')
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
BUNDLE = "/tmp/weave-prefill.bundle"
BASE = "79bcacbfc6c59f7f27774a30dab8d9dacf708f76"
WINDOW_BRANCH = "aotsukiqx/weave-prefill-prep"
SCRIPTS = ("boot-arm.sh", "boot-gate.sh", "replay.sh", "burst_gate.py", "det_record.py")
HASHED = {"BOOT": "scripts/boot-arm.sh", "GATE": "scripts/boot-gate.sh", "REPLAY": "scripts/replay.sh",
          "BURSTGATE": "scripts/burst_gate.py", "DET": "scripts/det_record.py", "LOCK": "upstreams.lock.json",
          "CAND": "tp4-switched.json", "W2048": "tp4-switched-weave2048.json", "W4096": "tp4-switched-weave4096.json"}
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点"
STOP_HEADING = "### 2.3 在途门，然后停产"
EXPECTED_TREE = "f4b945316108bc601f7be3885cf9759305a6832c"
EXPECTED_HEAD = "98a6e4a419a1afef8fd363f14a3f78d3b0feb79a"
PATCH = "0877-sched-prefill-chunks-beside-decode-streams-paced-by-a-time-budget.patch"
APPLY_LINES = {
    "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"restore start rc=$?\"",
    "./bin/spark --cluster-config \"$ARM\" cluster start --replace --apply </dev/null; src=$?",
    "run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-17-weave-prefill/tp4-switched.json build image --apply",
    "run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-17-weave-prefill/tp4-switched.json build distribute --apply",
}
# the 12-16 receipts on this Mac (the coordinator's bot directory); absent on another machine: those checks skip
RECEIPTS_1216 = Path.home() / ".orca/bots/bot-2/reports/2026-12-16-burst-latency"
TOTAL_MIN = 179
HARD_MIN = 240
# the boot each section 6.x carries, by its heading (对照 ctrl, 候选默认 cand, weave 2048 w2048, weave 4096 w4096;
# 第一次 b1, 第二次 b2, 第三次 b3): boot_calls() reads the section above each boot-arm.sh line against this
SECTIONS = {"6.1": "ctrl-b1", "6.2": "cand-b1", "6.3": "cand-b2", "6.4": "w2048-b1",
            "6.5": "w2048-b2", "6.6": "w4096-b1", "6.7": "ctrl-b2", "6.8": "cand-b3"}
FAILED = []
STUB_LOG = Path(tempfile.gettempdir()) / f"weave-stubs-{os.getpid()}"


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def git(*args: str, cwd=None, check_rc: bool = True):
    result = subprocess.run(["git", *args], cwd=cwd or REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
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


def make_stubs(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("ssh", "scp", "sftp", "rsync"):
        path = directory / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n')
        path.chmod(0o755)
    return directory


def write_exec(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(0o755)
    return path


# ---------------------------------------------------------------- 1 to 3: static
def static(text: str):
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
    found = [re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) for line in lines
             if re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) in CANONICAL]
    check(found == CANONICAL * 4, "the six determinism commands appear verbatim, four times, in order: " + str(
        [CANONICAL.index(c) for c in found]))
    r6g = [line for line in lines if "token_determinism_text.py" in line and line.strip().startswith("python3")]
    check(len(r6g) == 8 and all("--tokens 192 --long-lines 700 --wide" in line for line in r6g),
          "all eight token_determinism_text.py lines carry --tokens 192 --long-lines 700 --wide")
    flags = "--compare none --allow-mismatch --cool-below 60 --cool-timeout 900"
    suite = [line for line in lines if "bench --suite" in line]
    check(len(suite) == 6 and all(flags in line and "c1-tool-proxy/suite.json" in line for line in suite),
          f"suite commands: 6 proxy runs (control, candidate, weave 2048 x2), all with {flags} and the 12-16 proxy suite")
    labels = sorted(re.search(r"--label (\S+)", line).group(1) for line in suite)
    check(labels == ["cand-r1", "cand-r2", "ctrl-r1", "ctrl-r2", "w2048-r1", "w2048-r2"], f"the six proxy runs' labels: {labels}")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    unquote = lambda line: re.sub(r'"[^"]*"', '""', line.strip())  # noqa: E731
    applies = [line for line in lines if "--apply" in unquote(line)]
    allowed = {unquote(line) for line in APPLY_LINES}
    strangers = [line for line in applies if unquote(line) not in allowed and not line.strip().startswith("nohup setsid bash ")]
    check(not strangers and len(applies) == 5, f"{len(applies)} --apply lines, each one of the five the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    local_tees = set()
    inside = set()
    for block in re.findall(r"```sh\n(.*?)\n```", text, re.S):
        local_tees |= set(re.findall(rf"<<'EOF'[^\n]*tee ~/{RT}/([0-9a-z-]+)\.txt", block))
        local_part = re.sub(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", lambda m: "\n" * m.group(1).count("\n"), block + "\n", flags=re.S)
        local_tees |= set(re.findall(rf"tee ~/{RT}/([0-9a-z-]+)\.txt", local_part))
        for body in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            inside |= set(re.findall(rf"tee ~/{RT}/([0-9a-z-]+)\.txt", body.group(1)))
    section12 = text[text.find("## 12. 回执落盘"):]
    local_list = set(re.findall(r"`([0-9a-z-]+)`", section12.split("- 头节点")[0]))
    head_list = set(re.findall(r"([0-9a-z-]+)\.txt", section12.split("- 头节点")[1])) if "- 头节点" in section12 else set()
    missing_local = sorted(t for t in local_tees if t not in local_list)
    missing_head = sorted(t for t in inside if t not in head_list and t not in local_list)
    check(not missing_local and not missing_head,
          f"{len(local_tees)} local receipts teed to, each named in section 12's local list; {len(inside)} head-side receipts, each named there"
          + (f"; local not named: {missing_local}" if missing_local else "") + (f"; head not named: {missing_head}" if missing_head else ""))
    # the engine-line ruling appears twice (the gate's paragraph and the owner's ruling): each copy's own wording is pinned,
    # so removing it from one copy fails (a needle that appears twice passes when one copy is removed: seen 2026-12-17)
    for needle in ("它不是上游的 c1_edit，与 +34.4 % 不可比",
                   "各自对同日对照，读数以引擎自己 10 秒一行的日志为准",
                   "**读数的口径（业主 12-17 裁定）**：读数以引擎自己 10 秒一行的日志为准（`Avg generation throughput`",
                   "Prometheus 采样只作参考",
                   "`reused_true=8 written_zero=8 written_positive=0 reused_false=0`", "SPARK_DS41F_PREFILL_WEAVE_MS=300", "SPARK_DS41F_PREFILL_WEAVE_MS=450",
                   "这组带是本任务书定的", "协调员可以改", "f4b945316108bc601f7be3885cf9759305a6832c", "98a6e4a419a1 (tree f4b945316108)",
                   "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a", "b159c80f8a3a", "--compare none --allow-mismatch --cool-below 60 --cool-timeout 900"):
        check(needle in text, f"the brief carries: {needle}")
    return bodies


# ---------------------------------------------------------------- 4: the stop gate
def simulate_stop(body: str):
    sim = Path(tempfile.mkdtemp(prefix="weave-stop-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "nvmodels/spark-ds41f/bin").mkdir(parents=True)
    bin_dir.mkdir()
    calls = sim / "spark-calls.log"
    ssh_log = sim / "ssh-attempts.log"
    (bin_dir / "ssh").write_text(f'#!/bin/sh\necho "$*" >> {ssh_log}\necho "ssh REFUSED: $*" >&2\nexit 255\n')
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
    cases = [("metrics unreachable", "down", "true", 2, 0, 12, "unknown"), ("one metric line missing", "partial", "true", 2, 0, 12, "unknown"),
             ("in flight 3", "busy", "true", 2, 0, 12, "3"), ("drained to 0", "zero", "true", 255, 1, 1, "0"),
             ("drains after three busy polls", "busy,busy,busy,zero", "true", 255, 1, 4, "0"),
             ("production already stopped", "zero", "false", 0, 0, 0, None)]
    for label, queue, running, expected_rc, expected_stops, expected_polls, expected_last in cases:
        calls.write_text("")
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", BASH_ENV=str(sim / "env.sh"),
                   CURL_QUEUE=queue, CURL_POLL="1", DOCKER_RUNNING=running)
        result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=env, check=False)
        made = calls.read_text().count("cluster stop --apply --parallel")
        inflight = re.findall(r"poll \d+: in_flight=(\S+)", result.stdout)
        ok = (result.returncode == expected_rc and made == expected_stops and len(inflight) == expected_polls
              and (inflight[-1] if inflight else None) == expected_last
              and (("ABORT: in_flight=" in result.stdout) == (expected_rc == 2))
              and (("production already stopped before 2.3" in result.stdout) == (expected_last is None)))
        check(ok, f"stop gate: {label}: rc={result.returncode} (expected {expected_rc}), cluster stop called {made} time(s) "
                  f"(expected {expected_stops}), in_flight readings {inflight}")
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 5: boot-arm.sh and boot-gate.sh
def simulate_boot():
    sim = Path(tempfile.mkdtemp(prefix="weave-boot-"))
    home, bin_dir = sim / "home", sim / "bin"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    (checkout / f"experiments/{NAME}/scripts").mkdir(parents=True)
    bin_dir.mkdir()
    for name in ("boot-arm.sh", "boot-gate.sh"):
        shutil.copyfile(EXP / "scripts" / name, checkout / f"experiments/{NAME}/scripts" / name)
    (checkout / "bin/spark").write_text('#!/bin/sh\necho "live: running: 4 nodes (fake)"\nexit "${SIM_START_RC:-0}"\n')
    (checkout / "bin/spark").chmod(0o755)
    # The stand-in for the remote pipelines: what each node prints, driven by SIM_* variables.
    (bin_dir / "ssh").write_text(r'''#!/bin/sh
[ "$1" = "-n" ] && shift
node=$1; shift
case "$*" in
  *docker\ inspect*) ;;
  *) echo "hostname-stub"; exit 0;;
esac
img="${SIM_IMAGE:-spark-ds41f:weave-prefill-1}"; id="${SIM_ID:-sha256:1111111111111111111111111111111111111111111111111111111111111111}"
[ "$node" = spark-2fe7 ] && id="${SIM_LAST_ID:-$id}"
cmd="${SIM_CMD:-/hub/DeepSeek-V4.1-Flash-1214}"; [ "$node" = spark-2fe7 ] && cmd="${SIM_LAST_CMD:-$cmd}"
echo "created 2026-12-17T00:00:00.000000000Z running ${SIM_RUNNING:-true} image $img id $id profile ${SIM_PROFILE:-ARM}"
echo "$cmd"
echo "dev_mode_lines=${SIM_DEV:-0}"
if [ -n "${SIM_WEAVE:-}" ]; then echo "weave_line=SPARK_DS41F_PREFILL_WEAVE_MS=${SIM_WEAVE}"; fi
if [ "$node" = spark-2fe7 ] && [ -n "${SIM_LAST_WEAVE:-}" ]; then echo "weave_line=SPARK_DS41F_PREFILL_WEAVE_MS=${SIM_LAST_WEAVE}"; fi
echo "weave_lines=${SIM_WEAVE_COUNT:-$([ -n "${SIM_WEAVE:-}" ] && echo 1 || echo 0)}"
i=0; while [ $i -lt 2 ]; do echo "Engram packed rows layer$i reused=True written_bytes=0 pack_s=0.1"; i=$((i + 1)); done
if [ "${SIM_LAST_RT:-8}" = 9 ]; then echo "Engram packed rows layerX reused=False written_bytes=1234 pack_s=9.9"; fi
if [ "${SIM_LAST_WF:-0}" = 1 ]; then echo "Engram packed rows layerY reused=True written_bytes=4096 pack_s=0.2"; fi
''')
    (bin_dir / "ssh").chmod(0o755)
    arm = f"experiments/{NAME}/tp4-switched.json"
    base = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", SIM_PROFILE=arm)
    cases = [
        ("candidate default: reused Engram, no weave line", {}, "unset", 0, True),
        ("weave 2048: reused Engram, the weave line on every node", {"SIM_WEAVE": "300"}, "300", 0, True),
        ("one rank wrote its rows again (reused=False)", {"SIM_LAST_RT": "9"}, "unset", 3, False),
        ("one rank reused but wrote bytes", {"SIM_LAST_WF": "1"}, "unset", 3, False),
        ("a node names another model path", {"SIM_LAST_CMD": "/hub/DeepSeek-V4.1-Flash-1017"}, "unset", 4, False),
        ("another image tag", {"SIM_IMAGE": "spark-ds41f:weave-prefill-2"}, "unset", 5, False),
        ("two image ids", {"SIM_LAST_ID": "sha256:2222222222222222222222222222222222222222222222222222222222222222"}, "unset", 5, False),
        ("a dev mode line on a node", {"SIM_DEV": "1"}, "unset", 6, False),
        ("a weave line where none is due", {"SIM_WEAVE": "300"}, "unset", 6, False),
        ("weave 2048 booted, a node carries no weave line", {"SIM_WEAVE": "300", "SIM_WEAVE_COUNT": "0"}, "300", 6, False),
        ("weave 2048 booted, a node carries another value", {"SIM_WEAVE": "300", "SIM_LAST_WEAVE": "450"}, "300", 6, False),
        ("a container not running", {"SIM_RUNNING": "false"}, "unset", 7, False),
        ("the start itself failed", {"SIM_START_RC": "1"}, "unset", 1, False),
    ]
    for label, extra, weave, expected_rc, expect_ok in cases:
        env = dict(base)
        env.update(extra)
        result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-arm.sh"), arm, "cand-b1",
                                 "spark-ds41f:weave-prefill-1", weave], text=True, capture_output=True, env=env, check=False,
                                stdin=subprocess.DEVNULL, cwd=str(checkout))
        ok = result.returncode == expected_rc and ("boot gate ok" in result.stdout) == expect_ok
        check(ok, f"boot gate: {label}: rc={result.returncode} (expected {expected_rc}), "
                  f"'boot gate ok' {'printed' if 'boot gate ok' in result.stdout else 'not printed'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-6:]))
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 6: replay.sh's arm check
def simulate_replay():
    sim = Path(tempfile.mkdtemp(prefix="weave-replay-"))
    home, bin_dir = sim / "home", sim / "bin"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / f"experiments/{NAME}/scripts").mkdir(parents=True)
    (checkout / f"experiments/{NAME}/burst-replay/prompts").mkdir(parents=True)
    bin_dir.mkdir()
    for name in ("p1", "p2", "p3", "p4"):
        (checkout / f"experiments/{NAME}/burst-replay/prompts" / f"{name}.txt").write_text("x")
    shutil.copyfile(EXP / "scripts/replay.sh", checkout / f"experiments/{NAME}/scripts/replay.sh")
    # The burst is a stand-in: it records that it ran and returns SIM_SEND_RC.
    (checkout / f"experiments/{NAME}/scripts/burst_send.py").write_text(
        'import os, sys\nopen(os.path.join(sys.argv[2], "requests.jsonl"), "w").write("")\n'
        'sys.exit(int(os.environ.get("SIM_SEND_RC", "0")))\n')
    (bin_dir / "docker").write_text(r'''#!/bin/sh
case "$*" in
  *Config.Env*)
    echo "PATH=/usr/bin"
    [ "${SIM_DEV:-0}" = 1 ] && echo "VLLM_SERVER_DEV_MODE=1"
    echo "SPARK_DS41F_PREFILL_CHUNK_TIER=8192"
    [ -n "${SIM_WEAVE:-}" ] && echo "SPARK_DS41F_PREFILL_WEAVE_MS=${SIM_WEAVE}"
    exit 0;;
  *Config.Image*) echo "spark-ds41f:weave-prefill-1"; exit 0;;
  *Config.Cmd*) echo '["/hub/DeepSeek-V4.1-Flash-1214"]'; exit 0;;
  logs*) i=0; while [ $i -lt 20 ]; do echo "Engine 000: Avg prompt throughput: 0.0 tokens/s, Avg generation throughput: 100.0 tokens/s, Running: 4 reqs, Waiting: 0 reqs, GPU KV cache usage: 0.1%, Prefix cache hit rate: 0.0%"; i=$((i + 1)); done; exit 0;;
esac
exit 0
''')
    (bin_dir / "docker").chmod(0o755)
    base = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", SIM_SEND_RC="0")
    cases = [("candidate default: no weave line, as expected", {}, "unset", 0),
             ("weave 2048: the line reads 300, as expected", {"SIM_WEAVE": "300"}, "300", 0),
             ("told unset, the container carries a weave line", {"SIM_WEAVE": "300"}, "unset", 3),
             ("told 300, the container carries 450", {"SIM_WEAVE": "450"}, "300", 3),
             ("told 300, the container carries none", {}, "300", 3),
             ("dev mode on in the container", {"SIM_DEV": "1"}, "unset", 3),
             ("the burst itself failed", {"SIM_SEND_RC": "1"}, "unset", 4)]
    for label, extra, weave, expected_rc in cases:
        env = dict(base)
        env.update(extra)
        out = sim / f"out-{len(list(sim.glob('out-*'))) + 1}"
        result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/replay.sh"), weave, "x", str(out)],
                                text=True, capture_output=True, env=env, check=False, stdin=subprocess.DEVNULL, cwd=str(checkout))
        sent = out.exists() and (out / "requests.jsonl").exists()
        ok = result.returncode == expected_rc and sent == (expected_rc in (0, 4))
        check(ok, f"replay arm check: {label}: rc={result.returncode} (expected {expected_rc}), the burst "
                  f"{'was' if sent else 'was not'} sent" + ("" if expected_rc != 3 else " (it must not be)"))
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-5:]))
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 7: the relay
def relay(text: str):
    pack = section_block(text, PACK_HEADING)
    relay_block = section_block(text, RELAY_HEADING)
    check(pack is not None and "git bundle create /tmp/weave-prefill.bundle" in pack
          and '[ "$bundle_head" = "$WINDOW_SHA" ]' in pack, "pack block: creates /tmp/weave-prefill.bundle and compares bundle_head with $WINDOW_SHA")
    outward = [line.strip() for line in (pack or "").splitlines() if OUTWARD.search(line)]
    check(pack is not None and not outward, "pack block starts no ssh, scp, sftp or rsync command" + (f"; found: {outward}" if outward else ""))
    literals = re.findall(r'\[ "\$H_(\w+)" = ([0-9a-f]{64}) \]', pack or "")
    check(len(literals) == 9 and all(len(h) == 64 for _, h in literals) and all(h != EMPTY_SHA256 for _, h in literals),
          f"pack block compares nine hashes with 64-hex literals: {[n for n, _ in literals]}")
    check(text.find(PACK_HEADING) < text.find(STOP_HEADING), "the pack block comes before the stop gate")
    outward = [line for line in (relay_block or "").splitlines() if OUTWARD.search(line)]
    check(relay_block is not None and outward == [SCP_LINE] and "git fetch" not in relay_block,
          "relay block's only outward command is the one scp line, and it has no git fetch" + (f"; found: {outward}" if outward != [SCP_LINE] else ""))
    if pack is None or relay_block is None:
        return
    sim = Path(tempfile.mkdtemp(prefix="weave-relay-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / RT).mkdir(parents=True)
    bin_dir.mkdir()
    for name in ("ssh", "scp", "sftp", "rsync"):
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {sim}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "weave-prefill.bundle")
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
        for name in ("ssh", "scp", "sftp", "rsync"):
            (sim / f"{name}.log").write_text("")

    def run(block: str, cwd: Path, sha: str, tail: str = ""):
        body = "\n".join(line if OUTWARD.search(line) else line.replace(BUNDLE, bundle) for line in block.splitlines())
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", WINDOW_SHA=sha)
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
    receipt = (home / RT / "1-relay-local.txt").read_text() if (home / RT / "1-relay-local.txt").exists() else ""
    check(result.returncode == 0 and f"commits over 79bcacbfc6: {over}" in result.stdout and f"bundle_head={window_sha}" in result.stdout
          and listed[:1] == [window_sha] and f"bundle_head={window_sha}" in receipt
          and all(f"H_{name}={value}" in result.stdout for name, value in expected.items())
          and all(EMPTY_SHA256 != value for value in expected.values()) and not any("__H_" in line for line in pack.splitlines()),
          f"sim_pack_ok: pack_window_commit returns 0 for the window tip ({over} commits over 79bcacbfc6), the bundle's head is "
          "WINDOW_SHA, the nine hashes equal sha256 of git show at WINDOW_SHA (so the brief's literals match the committed files), "
          "and 1-relay-local.txt carries the same values")
    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/weave-prefill/", cwd=wt).stdout.strip()
    check(result.returncode == 1 and "relay tip is" in result.stdout and not left,
          "sim_pack_wrong_sha: a WINDOW_SHA off by one digit returns 1, prints 'relay tip is' and leaves no temporary ref")
    result = run(pack, workdir(sim / "no-such-remote.git"), window_sha)
    check(result.returncode == 1 and "fetch failed" in result.stdout, "sim_pack_fetch_fails: a missing remote returns 1 and prints 'fetch failed'")
    orphan = sim / "orphan"
    git("init", "--quiet", str(orphan))
    identity = ("-c", "user.name=sim", "-c", "user.email=sim@example.invalid", "-c", "commit.gpgsign=false")
    git(*identity, "commit", "--quiet", "--allow-empty", "-m", "outside the base", cwd=orphan)
    orphan_sha = git("rev-parse", "HEAD", cwd=orphan).stdout.strip()
    outside = placeholder("orphan.git")
    git("push", "--quiet", str(outside), f"HEAD:refs/heads/{WINDOW_BRANCH}", cwd=orphan)
    result = run(pack, workdir(outside), orphan_sha)
    check(result.returncode == 1 and "does not descend" in result.stdout, "sim_pack_not_descendant: a tip outside 79bcacbfc6 returns 1 and prints 'does not descend'")
    git("read-tree", window_sha, cwd=wt)
    git("update-index", "--force-remove", f"experiments/{NAME}/scripts/boot-arm.sh", cwd=wt)
    missing_sha = git(*identity, "commit-tree", git("write-tree", cwd=wt).stdout.strip(), "-p", window_sha,
                      "-m", "without boot-arm.sh", cwd=wt).stdout.strip()
    git("push", "--quiet", str(bare), f"{missing_sha}:refs/heads/{WINDOW_BRANCH}", cwd=wt)
    result = run(pack, workdir(bare), missing_sha)
    check(result.returncode == 1 and "sha256 of empty input" in result.stdout, "sim_pack_missing_script: a tip without boot-arm.sh returns 1 and prints 'sha256 of empty input'")
    touched = {name: len(stub_lines(name)) for name in ("ssh", "scp", "sftp", "rsync")}
    check(not any(touched.values()), "sim_pack_touches_no_stub: after the pack simulations the ssh, scp, sftp and rsync logs are empty" + (f"; lines: {touched}" if any(touched.values()) else ""))
    git("update-ref", f"refs/heads/{WINDOW_BRANCH}", window_sha, cwd=bare)
    run(pack, wt, window_sha)
    clear()
    result = run(relay_block, wt, window_sha)
    check(result.returncode == 0 and stub_lines("scp") == [f"scp /tmp/weave-prefill.bundle sparkeb1a:/tmp/weave-prefill.bundle"]
          and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          "sim_relay_bundle_sends_once: relay_bundle returns 0, the scp stand-in logged exactly the one send, ssh, sftp and rsync logged nothing")
    clear()
    result = run(relay_block, wt, wrong)
    check(result.returncode == 1 and "not sending it" in result.stdout and not stub_lines("scp"),
          "sim_relay_bundle_wrong_head: a WINDOW_SHA the bundle does not hold returns 1, prints 'not sending it', scp is not called")
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 8: the gate scripts on real lines
def run(*a, env=None):
    return subprocess.run([sys.executable, *a], text=True, capture_output=True, stdin=subprocess.DEVNULL, env=env)


def scripts_on_real_lines():
    sys.path.insert(0, str(REPO))
    receipts = REPO / "experiments/2026-12-15-ds1214-qualification/receipts"
    record = receipts / "04-6-det-b2/4-det2.txt"
    det = EXP / "scripts/det_record.py"
    result = run(str(det), "--one", str(record), str(receipts / "04-3-det-b1/det-b1"))
    check(result.returncode == 0 and "record: 6 of 6 lines equal the record in fields 2-8" in result.stdout,
          "det_record.py --one on the 12-15 first boot: 6 of 6, rc 0")
    result = run(str(det), str(record), str(receipts / "04-3-det-b1/det-b1"), str(receipts / "04-6-det-b2/det-b2"))
    check(result.returncode == 0 and "record: 12 of 12 lines equal the record in fields 1-8" in result.stdout,
          "det_record.py on the 12-15 receipts: 12 of 12, rc 0")
    temp = Path(tempfile.mkdtemp(prefix="weave-det-"))
    shutil.copytree(receipts / "04-6-det-b2/det-b2", temp / "det-b2")
    path = temp / "det-b2/lp1.txt"
    path.write_text(path.read_text().replace("2567aa0de3e2a3c3", "3567aa0de3e2a3c3", 1))
    result = run(str(det), str(record), str(receipts / "04-3-det-b1/det-b1"), str(temp / "det-b2"))
    check(result.returncode == 1 and result.stdout.count("DIFF ") == 1, "det_record.py with one hash digit changed: one DIFF line, rc 1")
    shutil.rmtree(temp, ignore_errors=True)

    # the burst reading and the burst gate on the 2026-12-16 replays, when this Mac has them
    if RECEIPTS_1216.is_dir():
        reader, gate = EXP / "scripts/burst_read.py", EXP / "scripts/burst_gate.py"
        result = run(str(reader), str(RECEIPTS_1216 / "run-1217/base8192"), "base8192")
        per_stream = re.search(r"per-stream decode ([\d.]+) tok/s, worst 10 s ([\d.]+)", result.stdout)
        check(result.returncode == 0 and per_stream and abs(float(per_stream.group(1)) - 8.1) < 0.15 and abs(float(per_stream.group(2)) - 5.6) < 0.15,
              f"burst_read.py on run-1217/base8192: per-stream {per_stream.group(1) if per_stream else '?'} (8.1 expected), worst {per_stream.group(2) if per_stream else '?'} (5.6)")
        result = run(str(gate), f"{RECEIPTS_1216}/run-1217/base8192,{RECEIPTS_1216}/run-1217-rev/base8192",
                     f"{RECEIPTS_1216}/run-1217/tier4096,{RECEIPTS_1216}/run-1217-rev/tier4096",
                     f"{RECEIPTS_1216}/run-1217/tier2048,{RECEIPTS_1216}/run-1217-rev/tier2048")
        check(result.returncode == 1 and result.stdout.count("-> stop") == 1 and result.stdout.count("-> fail") == 1
              and result.stdout.count("-> pass") == 2 and "burst gate: FAIL" in result.stdout,
              "burst_gate.py on the 12-17 fixed tiers against the 8192 control: 4096 stops on prompts (+25.9 %), 2048 fails them (+59.7 %), both pass streams")
        result = run(str(gate), "/tmp/weave-no-such-dir", f"{RECEIPTS_1216}/run-1217/tier4096")
        check(result.returncode == 2 and "ERROR" in result.stdout, "burst_gate.py with a missing control directory: rc 2")
    else:
        print(f"SKIP burst_read/burst_gate on the 12-16 receipts: {RECEIPTS_1216} is not on this machine")

    try:
        from spark_ds41f import sonar
        sonar.module("sonar.suite")
    except Exception as error:  # noqa: BLE001 - the Sonar checkout is absent: said so, not failed
        print(f"SKIP arm_gate proxy checks: Sonar's checkout is not available here ({type(error).__name__}: {str(error)[:120]})")
    else:
        gate = EXP / "scripts/arm_gate.py"
        temp = Path(tempfile.mkdtemp(prefix="weave-proxy-"))
        c1 = REPO / "experiments/2026-12-13-copy31-dead-rows-starvation/receipts/rt1213w/suites/ctrl-ss/ctrl/c1.json"
        dirs = []
        for index in range(6):
            directory = temp / f"r{index}"
            directory.mkdir()
            shutil.copyfile(c1, directory / "c1_tool.json")
            dirs.append(directory)
        result = run(str(gate), "proxy", *[str(d) for d in dirs])
        check(result.returncode == 0 and "Arm 0 - control +0.00% -> PASS" in result.stdout and "(reported, no line)" in result.stdout,
              "arm_gate.py proxy on six copies of a real c1.json: Arm 0 - control +0.00% PASS, rc 0")
        data = json.loads((dirs[2] / "c1_tool.json").read_text())
        data["summary"]["output_tps"]["mean"] *= 0.95
        (dirs[2] / "c1_tool.json").write_text(json.dumps(data))
        result = run(str(gate), "proxy", *[str(d) for d in dirs])
        check(result.returncode == 3 and "STOP" in result.stdout, "arm_gate.py proxy with one candidate run scaled by 0.95: STOP, rc 3")
        shutil.rmtree(temp, ignore_errors=True)

    collect = EXP / "scripts/rt_collect.py"
    baseline = REPO / "experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl"
    rows = [json.loads(line) for line in baseline.read_text().splitlines() if line.strip()]
    temp = Path(tempfile.mkdtemp(prefix="weave-collect-"))
    good_rows = rows + [{"file": "tests/v1/spec_decode/test_concave_copy31_marginal_tau.py", "status": "ok", "seconds": 1.0, "passed": 9, "failed": 0, "error": 0, "skipped": 0, "failures": []}]
    (temp / "good.jsonl").write_text("".join(json.dumps(r) + "\n" for r in good_rows))
    result = run(str(collect), "--compare", str(temp / "good.jsonl"))
    check(result.returncode == 0 and "release-test gate: PASS" in result.stdout, "rt_collect.py --compare on the 174 baseline lines plus the 0875 file: PASS, rc 0")
    changed = [dict(r) for r in good_rows]
    next(r for r in changed if r["file"] == "tests/config/test_multimodal_config.py")["passed"] += 1
    (temp / "count.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    result = run(str(collect), "--compare", str(temp / "count.jsonl"))
    check(result.returncode == 1 and "counts differ from the baseline (outside the 2 exempt): 1" in result.stdout,
          "rt_collect.py --compare with one non-exempt file's passed count changed: FAIL, rc 1")
    shutil.rmtree(temp, ignore_errors=True)


# ---------------------------------------------------------------- 9: every closing check, two inputs
def closing_checks(text: str, bodies: list):
    """Each shell check that ends a step runs with an all-success input and a one-failure input; it must
    pass the first and fail the second. Each case builds a stand-in of what the step reads (rc files, log
    tails, label files, the prepared tree) and runs the heredoc's body with HOME redirected."""
    def body_with(needle):
        found = [b for b in bodies if needle in b]
        return found[0] if found else None

    sim = Path(tempfile.mkdtemp(prefix="weave-closing-"))
    home = sim / "home"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / ".work/build/vllm-19f2c20ed4d6-xxxx/src/vllm").mkdir(parents=True)
    (home / RT / "build/rc").mkdir(parents=True)
    (home / RT / "build/logs").mkdir(parents=True)
    bin_dir = sim / "bin"
    bin_dir.mkdir()
    # git stand-in: status prints nothing (clean) unless SIM_DIRTY; rev-parse 'HEAD^{tree}' prints SIM_TREE
    # for the prepared tree's path and a short sha otherwise; everything else succeeds quietly.
    write_exec(bin_dir / "git", f'''#!/bin/sh
case "$*" in
  *status*) [ -n "${{SIM_DIRTY:-}}" ] && echo " M ${{SIM_DIRTY}}"; exit 0;;
  *HEAD^{{tree}}*) echo "${{SIM_TREE:-0000}}"; exit 0;;
  rev-parse*) echo 98a6e4a419a1; exit 0;;
  *) exit 0;;
esac
''')
    # the image-labels loop's ssh stand-in: hostname, the tree the image carries, one id
    label_ssh = "#!/bin/sh\n[ \"$1\" = \"-n\" ] && shift\ncase \"$*\" in\n  *docker?image?inspect*) echo \"$(hostname) ${SIM_LABEL_TREE:-" + EXPECTED_TREE + "} ${SIM_LABEL_ID:-sha256:" + "b" * 64 + "}\";;\nesac\nexit 0\n"
    write_exec(bin_dir / "ssh", label_ssh)
    env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}")
    cases = []
    # the three build rc gates
    for step in ("prepare", "image", "distribute"):
        body = body_with(f"cat $R/rc/{step}.txt")
        if body is None:
            continue
        for label, rc_line, ok in (("all success", "rc=0 start=a end=b", True), ("one failure", "rc=1 start=a end=b", False)):
            (home / RT / "build/rc" / f"{step}.txt").write_text(rc_line + "\n")
            (home / RT / "build/logs" / f"{step}.log").write_text("vllm: prepared 98a6e4a419a1 (tree f4b945316108)\nbuild inputs ready\n")
            case_env = dict(env, SIM_TREE=EXPECTED_TREE)
            result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=case_env, check=False)
            passed = result.returncode == 0 and f"{step} gate ok" in result.stdout
            cases.append((f"{step} gate, {label}", passed == ok, result.returncode))
    # the prepare gate's tree check with the wrong tree, and with a dirty checkout (rc 0, tree right)
    body = body_with("cat $R/rc/prepare.txt")
    if body is not None:
        (home / RT / "build/rc/prepare.txt").write_text("rc=0 start=a end=b\n")
        for label, extra, ok in (("prepared tree of another candidate", {"SIM_TREE": "a3fc638f0867c49f88a97484b66815d8f4b75126"}, False),
                                 ("prepare rewrote committed files", {"SIM_DIRTY": "experiments/x/upstreams.lock.json"}, False)):
            result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=dict(env, **extra), check=False)
            cases.append((f"prepare gate, {label}", result.returncode != 0 and "prepare gate ok" not in result.stdout, result.returncode))
    # the image-labels gate
    body = body_with("nodes_with_tree=")
    if body is not None:
        for label, extra, ok in (("all success", {}, True), ("one node carries another tree", {"SIM_LABEL_TREE": "a3fc638f0867c49f88a97484b66815d8f4b75126"}, False)):
            result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=dict(env, **extra), check=False)
            passed = result.returncode == 0 and "image labels gate ok" in result.stdout
            cases.append((f"image labels gate, {label}", passed == ok, result.returncode))
    shutil.rmtree(sim, ignore_errors=True)
    for name, ok, rc in cases:
        check(ok, f"closing check, two inputs: {name}: rc={rc}")


# ---------------------------------------------------------------- 10: facts
def leaves(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{prefix}.{key}" if prefix else key)
    else:
        yield prefix, json.dumps(value, sort_keys=True)


def facts(text: str):
    lock = json.loads((EXP / "upstreams.lock.json").read_text())
    reference = json.loads((REPO / "releases/spark-ds41f-1214-copy31/upstreams.lock.json").read_text())
    mine, theirs = dict(leaves(lock)), dict(leaves(reference))
    differing = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
    expected = ["captured_at", "source_manifest", "sources.vllm.expected_tree", "sources.vllm.patch_count", "sources.vllm.patch_head",
                "sources.vllm.patch_series", "updated_at"]
    check(differing == expected, f"the candidate lock differs from the copy31 release's lock in exactly seven leaves: {differing}")
    check(lock["sources"]["vllm"]["expected_tree"] == EXPECTED_TREE and lock["sources"]["vllm"]["patch_count"] == 749
          and lock["sources"]["vllm"]["patch_head"] == EXPECTED_HEAD
          and lock["sources"]["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series"
          and lock["source_manifest"] == f"experiments/{NAME}/source.json"
          and lock["generated_from_baseline"] == reference["generated_from_baseline"],
          f"the lock: tree {EXPECTED_TREE[:12]}, head {EXPECTED_HEAD[:12]}, 749 patches, its own series and source manifest, and the copy31 baseline (cluster start's doctor refuses another)")
    sys.path.insert(0, str(REPO))
    from spark_ds41f import build
    source = json.loads((EXP / "source.json").read_text())
    fingerprint = build.patchset_sha256(lock["sources"]["vllm"])
    check(fingerprint == source["vllm"]["patchset_sha256"] == "872b2c9c4317a7a9c9faee43bea4bd136e500d06f83950827a5914625fd630ce"
          and source["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series" and source["vllm"]["patch_count"] == 749
          and source["vllm"]["expected_tree"] == EXPECTED_TREE,
          "the source manifest: its series is this experiment's, its fingerprint is the one build computes for the series")
    names = build.read_series(REPO / f"experiments/{NAME}/vllm/series")
    check(len(names) == 749 and names[-1] == PATCH, "the series resolves to 749 patches, the last one 0877")
    data = (EXP / "vllm" / PATCH).read_bytes()
    check(sha256(data) == "5aa05739312eab6aa0a80eb7f01c5d2c7739030708992a3305003c3bae015643", f"vllm/{PATCH}: sha256 5aa05739312eab6a")
    # frozen: everything the dispatch forbids touching, against site/on-main
    frozen_paths = git("ls-tree", "-r", "--name-only", "site/on-main", "--",
                       "experiments/2026-11-30-sched-yield/vllm",
                       "experiments/2026-12-13-copy31-dead-rows-starvation/upstreams.lock.json",
                       "experiments/2026-12-13-copy31-dead-rows-starvation/tp4-switched.json",
                       "experiments/2026-12-16-copy31-image/upstreams.lock.json", "experiments/2026-12-16-copy31-image/tp4-switched.json",
                       "experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json", "experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json",
                       "experiments/2026-12-16-copy31-image/vllm", "config/cluster.json", "releases").stdout.split()
    # every patch the series includes before 0877, wherever it lives: resolved through the series
    series_dir = (REPO / f"experiments/{NAME}/vllm").resolve()
    frozen_paths += sorted({str((series_dir / p).resolve().relative_to(REPO)) for p in names[:-1]})
    frozen_paths += [p for p in git("ls-tree", "-r", "--name-only", "site/on-main", "--", "patches").stdout.split()
                     if p.endswith(".patch") or p.endswith("series")]
    changed = [p for p in frozen_paths if not (REPO / p).is_file() or (REPO / p).read_bytes() != git_bytes("show", f"site/on-main:{p}")]
    check(frozen_paths and not changed, f"frozen: {len(frozen_paths)} files (0873 and every patch before it, both candidate experiments' locks and arms, config/cluster.json, releases/) byte-identical to site/on-main"
          + (f"; differ: {changed[:5]}" if changed else ""))
    prompts = EXP / "burst-replay/prompts"
    manifest = json.loads((prompts / "manifest.json").read_text())
    expected_sha = {"p1": "76282b34ff666275116c14032dd910d5c45a3f6147a39f1d989b1c584df77944", "p2": "d8a4ecc85f04a82663e2a03352c22784de0eeec74693b3aa806eab6a9020c947",
                    "p3": "fe8f7a36d86413b2990f52538a11d2a8513aba95a2cffb3ad8b2304a00868499", "p4": "bfeef8ef4af6e451aca558ef57cc558bc6f02b81f95bdf67a0cb0b8d52465bc5"}
    check(all(sha256((prompts / f"{n}.txt").read_bytes()) == s for n, s in expected_sha.items())
          and [manifest["files"][n]["measured_tokens"] for n in ("p1", "p2", "p3", "p4")] == [170044, 261953, 321782, 266971],
          "the four prompts: sha256 as recorded, token counts 170,044 / 261,953 / 321,782 / 266,971 in the manifest")
    site_map = REPO / "config/nodes-switched.local.json"
    if site_map.is_file():
        import collections
        renders = {}
        for key, arm in (("prod", None), ("cand", f"experiments/{NAME}/tp4-switched.json"),
                         ("w2048", f"experiments/{NAME}/tp4-switched-weave2048.json"), ("w4096", f"experiments/{NAME}/tp4-switched-weave4096.json")):
            args = [str(REPO / "bin/spark"), "--cluster-config", arm or "config/cluster.json", "render", "spark-eb1a"]
            if arm is None:
                args.insert(3, "--shape")
                args.insert(4, "tp4-switched-eb1a")
            renders[key] = subprocess.run(args, cwd=REPO, text=True, capture_output=True, stdin=subprocess.DEVNULL).stdout.split()
        counter = {k: collections.Counter(v) for k, v in renders.items()}
        prod, cand, w2048, w4096 = (counter[k] for k in ("prod", "cand", "w2048", "w4096"))
        check(renders["prod"] and cand - prod == {"spark-ds41f:weave-prefill-1": 1} and prod - cand == {"spark-ds41f:copy31-image-1": 1},
              "render: the candidate against production (config/cluster.json --shape tp4-switched-eb1a) differs in the image name only")
        check(w2048 - cand == collections.Counter({"SPARK_DS41F_PREFILL_WEAVE_MS=300": 1, "--env": 1}) and not (cand - w2048),
              "render: weave 2048 against the candidate differs in its one variable (with --env) only")
        check(w4096 - cand == collections.Counter({"SPARK_DS41F_PREFILL_WEAVE_MS=450": 1, "--env": 1}) and not (cand - w4096),
              "render: weave 4096 against the candidate differs in its one variable (with --env) only")
    else:
        print("SKIP render checks: config/nodes-switched.local.json (the site's node map) is not in this checkout")
    # the identifiers of the window this brief was copied from must be gone: a short form of the old tree or
    # head in an ABORT message is a direction the worker would follow (seen twice on 2026-12-17, in the
    # prepare gate's and the image-labels gate's messages, both caught by a mutation's missing target)
    stale = re.findall(r"a3fc638f[0-9a-f]*|27b970e7f[0-9a-f]*|c289f4feda3f|ce61e3135b|b0bb73b211|rt1216ci|copy31-image-1(?!\s*\)|)", text)
    check(not stale, "the brief names no identifier of the 12-16 window (old tree, head, image id, production commit, bundle base, receipt dir, image tag as an expectation)"
          + (f"; found: {sorted(set(stale))[:6]}" if stale else ""))
    reused_blocks(text)
    timetable(text)


def arm_weave_ms(config: str):
    """The SPARK_DS41F_PREFILL_WEAVE_MS the config sets, read from the file: the string it writes into the
    container's environment, or None when no file of its extends chain sets the key (a production config and the
    candidate's default boot). The value is a string in the arm files, never a number, and a missing key is not
    a key with the value "unset": boot-arm.sh's fourth argument must be "unset" exactly when this returns None."""
    seen = set()
    path = REPO / config
    while True:
        if not path.is_file() or path in seen:
            return None
        seen.add(path)
        data = json.loads(path.read_text())
        value = data.get("set", {}).get("environment", {}).get("SPARK_DS41F_PREFILL_WEAVE_MS")
        if value is not None:
            return str(value)
        parent = data.get("extends", {}).get("config")
        if not parent:
            return None
        path = (path.parent / parent).resolve()


def boot_calls(text: str):
    """Every boot-arm.sh line: its fourth argument (WEAVE, what the boot gate and the replay's arm check expect
    the containers to carry) must equal the SPARK_DS41F_PREFILL_WEAVE_MS the config named first sets, read from
    the config file. The brief pins the three arm files' sha256, which proves each is the file that was checked,
    not that each step boots the arm it was written for: one step's config swapped for another arm's passed all
    248 checks on 2026-12-17 (the boot gate would have stopped it after the stop, a needless halt in production).
    Also the boot's name (the second argument) must be the one its section heading names."""
    calls = []
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r"bash ~/nvmodels/spark-ds41f/\S+/scripts/boot-arm\.sh (\S+) (\S+) (\S+) (\S+) </dev/null", line)
        if match:
            calls.append((number, *match.groups()))
    check(len(calls) == 8, f"boot-arm.sh is called on {len(calls)} lines (8 boots expected)")
    wrong = []
    for number, config, name, _image, weave in calls:
        expected = arm_weave_ms(config)
        if (weave == "unset") != (expected is None) or (expected is not None and weave != expected):
            wrong.append(f"line {number}: {name} boots {config} with weave {weave}, the config sets "
                         + ("unset" if expected is None else f"SPARK_DS41F_PREFILL_WEAVE_MS={expected}"))
    check(not wrong, "every boot-arm.sh line's fourth argument equals the SPARK_DS41F_PREFILL_WEAVE_MS its config file sets, unset exactly when the key is absent"
          + (f"; {wrong}" if wrong else ""))
    # the name against its section: the "### 6.x" heading above the call line is in Chinese and names the arm
    # and the ordinal, not the boot's name, so each section is pinned to the name it must carry (the headings
    # say 对照 / 候选默认 / weave 2048 / weave 4096, and 第一次 / 第二次 / 第三次 启动)
    lines = text.splitlines()
    misplaced = []
    for number, _config, name, _image, _weave in calls:
        heading = next((h for h in lines[number - 2::-1] if h.startswith("### ")), "")
        section = re.match(r"### (6\.\d+) ", heading)
        expected = SECTIONS.get(section.group(1)) if section else None
        if expected != name:
            misplaced.append(f"line {number}: {name} under {heading[:48] or 'no heading'}, section 6.{section.group(1) if section else '?'} carries {expected}")
    check(not misplaced, "every boot's name is the one its section's heading carries (6.1 ctrl-b1, 6.2 cand-b1, 6.3 cand-b2, 6.4 w2048-b1, "
                         "6.5 w2048-b2, 6.6 w4096-b1, 6.7 ctrl-b2, 6.8 cand-b3)" + (f"; {misplaced}" if misplaced else ""))


def reused_blocks(text: str):
    """Every block the brief says it reuses from the 12-16 brief cmps against git show of that brief's
    block at 79bcacbfc apart from the substitutions reused_blocks.py names."""
    source = subprocess.run(["git", "show", f"{SOURCE_COMMIT}:experiments/{PREV}/window-brief.md"], cwd=REPO, capture_output=True,
                            text=True, check=True, stdin=subprocess.DEVNULL).stdout
    src_blocks = re.findall(r"```sh\n(.*?)\n```", source, re.S)
    temp = Path(tempfile.mkdtemp(prefix="weave-reused-"))
    result = subprocess.run([sys.executable, str(EXP / "scripts/reused_blocks.py"), str(temp)], text=True, capture_output=True, stdin=subprocess.DEVNULL)
    names = sorted(p.stem for p in temp.glob("*.src"))
    check(result.returncode == 0 and len(names) == 29, f"reused_blocks.py writes {len(names)} blocks (29 expected)")
    brief_blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    missing = []
    for name in names:
        src = (temp / f"{name}.src").read_text().rstrip("\n")
        rewritten = (temp / f"{name}.txt").read_text().rstrip("\n")
        if src not in src_blocks:
            missing.append(f"{name}: its .src is not a block of the 12-16 brief at {SOURCE_COMMIT}")
        elif rewritten not in brief_blocks:
            missing.append(f"{name}: its rewritten block is not in this brief")
    check(not missing, f"reused blocks: each .src is a verbatim block of the 12-16 brief, each rewritten block is in this brief verbatim"
          + (f"; {missing}" if missing else ""))
    shutil.rmtree(temp, ignore_errors=True)


def timetable(text: str):
    rows = re.findall(r"^\| (.+?) \| T\+(\d+) 到 T\+(\d+) \| (\d+) min \| (\d+) min \|", text, re.M)
    chained = all(int(rows[i][2]) == int(rows[i + 1][1]) for i in range(len(rows) - 1))
    minutes = all(int(b) - int(a) == int(m) for _, a, b, m, _ in rows)
    heads = re.findall(r"^### .+?（T\+(\d+)(?: 到 T\+(\d+))?,", text, re.M)
    table = {(int(a), int(b)) for _, a, b, _, _ in rows}
    outside = [h for h in heads if h[1] and (int(h[0]), int(h[1])) not in table]
    check(len(rows) == 21 and chained and minutes and not outside and rows[0][1] == "0" and int(rows[-1][2]) == TOTAL_MIN,
          f"timetable: {len(rows)} rows from T+0, chained end to start, each row's minutes equal its span, every step heading in the table, last row ends at T+{TOTAL_MIN}"
          + (f"; headings outside the table: {outside}" if outside else "") + f"; rows={len(rows)} chained={chained} minutes={minutes}")
    check(f"T+{TOTAL_MIN}" in text and '| 硬线（默认） | T+240 |' in text and 'WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-240}"' in text,
          "the stated total (179 minutes) and the default hard line (240) agree between section 11 and the 0.1 block")
    skip = re.findall(r"^\| (.+?) \| `left >= (\d+)` \|", text, re.M)
    check(len(skip) == 5 and all(int(b) < int(a) for (_, a), (_, b) in zip(skip, skip[1:])) and int(skip[0][1]) < HARD_MIN - TOTAL_MIN + 60,
          f"skip rules: five rows, the first skipped has the largest left bound and they fall down the table (what follows each is shorter): {[(n, b) for n, b in skip]}")


def main() -> int:
    print(f"brief: {BRIEF}")
    STUB_LOG.write_text("")
    stubs = make_stubs(STUB_LOG.parent / f"weave-stub-bin-{os.getpid()}")
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    bodies = static(text)
    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        simulate_stop(stop[0])
    for name in SCRIPTS:
        if name.endswith(".sh"):
            error = subprocess.run(["bash", "-n", str(EXP / "scripts" / name)], capture_output=True, text=True).stderr.strip()
            check(not error, f"scripts/{name}: bash -n" + (f": {error}" if error else ""))
    simulate_boot()
    simulate_replay()
    relay(text)
    scripts_on_real_lines()
    closing_checks(text, bodies)
    facts(text)
    boot_calls(text)
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"calls refused by the session-level stubs: {len(refused)}")
    for line in refused:
        print("    " + line[:150])
    check(not any(re.search(r"sparkeb1a|spark141e|sparka89f|spark2fe7|github", line) for line in refused),
          "no call to a real alias or to GitHub was attempted (only a block's inner loop reached a stub)")
    shutil.rmtree(stubs, ignore_errors=True)
    STUB_LOG.unlink(missing_ok=True)
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
