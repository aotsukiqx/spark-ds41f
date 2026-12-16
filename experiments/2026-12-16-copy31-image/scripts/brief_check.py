#!/usr/bin/env python3
"""Offline check of experiments/2026-12-16-copy31-image/window-brief.md: nothing here reaches a node.

  experiments/2026-12-16-copy31-image/scripts/brief_check.py [BRIEF]

1. Every ```sh block and every ``<<'EOF'`` heredoc body passes ``bash -n``; every ``PY`` heredoc compiles; no
   extracted body keeps its ``ssh ... 'bash -s'`` opener; every stdin-reading command line ends with
   ``</dev/null``.
2. The six determinism commands appear verbatim, four times, with the three flags on both
   token_determinism_text.py lines; every suite command carries the suite flags of the 12-15 windows.
3. sudo: the command lines with sudo in the sh blocks are listed and must be 0; the ``--apply`` lines are
   listed and each must be one of the five the brief means.
4. The stop gate's body runs with HOME redirected and fake docker, curl and bin/spark: metrics unreachable,
   one metric line missing and non-zero in-flight all exit non-zero without the stop; only a drain to zero
   stops; production already stopped prints and exits 0.
5. boot-arm.sh + boot-gate.sh run with a fake ssh (the remote pipelines' output), docker and bin/spark: the
   reused-Engram case passes; one reused=False line, one written_bytes>0 line, a wrong model path, a wrong
   image, a missing dev line, a missing switch line and a failed start each exit with their code and no
   "boot gate ok".
6. The relay: the pack block creates /tmp/copy31-image.bundle before the stop and starts no ssh, scp, sftp
   or rsync command; the 3.1 block's only outward command is the one scp line. The two functions run against
   a placeholder fork (a local bare repository whose objects come from this checkout through alternates; no
   GitHub): the pack succeeds for the window tip with the nine literal hashes, refuses a wrong tip, a missing
   remote, a tip outside b0bb73b21119 and a commit without one script; relay_bundle sends once.
7. The gate scripts on real-format lines: det_record.py on the 12-15 receipts (12 of 12) and on a copy with
   one hash digit changed (rc 1); arm_gate.py release on the 1214 receipts (PASS) and its bands on a table;
   arm_gate.py proxy on six copies of a real c1.json (PASS) and with one Arm 0 value scaled by 0.95 (STOP);
   rt_collect.py --compare on the baseline plus the new file (PASS), with one count changed and one status
   not ok (FAIL each). rt_bundles.py runs against the prepared candidate tree when .work/item101-tree
   exists (HOME redirected), else is skipped. Sonar is needed for the arm_gate runs: without its checkout
   they are skipped and said so.
8. Facts: the candidate lock differs from the 1214 release's lock in exactly the seven lines and carries
   patch_count 748 and the expected tree; the source manifest's series and fingerprint; the two patches'
   sha256; the frozen files (drop-engram-packed.py, restore.sh, det_compare.py at e6e05d786; the two overlay
   files at 42b8525ba) unchanged; config/release-tests.json classifies the new test as gate; the renders of
   Arm 0 and Arm 1 differ from the control's and from each other by exactly what the brief says (skipped
   without the site's node map); the brief carries the c1_copy_edit ruling and the flipped boot-gate
   numbers; every local receipt the brief tees to is named in section 12; the timetable rows chain and sum
   to the stated total.
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-16-copy31-image"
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
SCP_LINE = ("  scp /tmp/copy31-image.bundle sparkeb1a:/tmp/copy31-image.bundle </dev/null "
            '|| { echo "scp of the bundle failed"; return 1; }')
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
GUARD = f'case "$H_BOOT $H_GATE $H_DET $H_ARMGATE $H_RTB $H_RTC $H_LOCK $H_ARM0 $H_ARM1" in *{EMPTY_SHA256}*)'
BUNDLE = "/tmp/copy31-image.bundle"
BASE = "b0bb73b21119ebb6b238ba7aa4b964c24150ba03"
WINDOW_BRANCH = "aotsukiqx/copy31-image-prep"
SCRIPTS = ("boot-arm.sh", "boot-gate.sh", "det_record.py", "arm_gate.py", "rt_bundles.py", "rt_collect.py")
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点"
STOP_HEADING = "### 2.3 在途门，然后停产"
HASHED = {"BOOT": "scripts/boot-arm.sh", "GATE": "scripts/boot-gate.sh", "DET": "scripts/det_record.py", "ARMGATE": "scripts/arm_gate.py",
          "RTB": "scripts/rt_bundles.py", "RTC": "scripts/rt_collect.py", "LOCK": "upstreams.lock.json", "ARM0": "tp4-switched-arm0-dev.json",
          "ARM1": "tp4-switched-arm1-dev.json"}
STUBS = ("ssh", "scp", "sftp", "rsync")
EXPECTED_TREE = "a3fc638f0867c49f88a97484b66815d8f4b75126"
PATCHES = {"0875-concave-copy31-and-marginal-dead-rows-tau.patch": "f05830453a5fe8366592a4df0397f5cdfecb302885d399fe5263a8722300d9f4",
           "0876-break-dead-rows-estimator-starvation-deadlock.patch": "bd175443b90b39b8e63d80aa0a33aec8f231297124f3766e7ea52924c441eab9"}
NEW_TEST = "tests/v1/spec_decode/test_concave_copy31_marginal_tau.py"
SWITCHES = {"SPARK_DS41F_C1_CONCAVE_COPY=1", "SPARK_DS41F_COPY_INITIAL_DRAFTS=8", "SPARK_DS41F_COPY_MAX_DRAFTS=31",
            "SPARK_DS41F_COPY_MIN_MATCH=16", "SPARK_DS41F_MARGINAL_TAU=1", "SPARK_DS41F_MARGINAL_TAU_CAP=0.25",
            "SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU=1"}
APPLY_LINES = {
    "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"restore start rc=$?\"",
    "./bin/spark --cluster-config \"$ARM\" cluster start --replace --apply </dev/null; src=$?",
    "run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-16-copy31-image/tp4-switched.json build image --apply",
    "run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-16-copy31-image/tp4-switched.json build distribute --apply",
}
FAILED = []
STUB_LOG = Path(tempfile.gettempdir()) / f"item101-stubs-{os.getpid()}"
REFUSED = []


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
    for name in STUBS:
        path = directory / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n')
        path.chmod(0o755)
    return directory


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
    proxy = [line for line in suite if "c1-tool-proxy/suite.json" in line]
    release = [line for line in suite if "bench --suite release-eb1a" in line]
    sampled = [line for line in suite if "bench --suite sampled" in line]
    check(len(proxy) == 6 and len(release) == 4 and len(sampled) == 2 and all(flags in line for line in suite),
          f"suite commands: 6 proxy, 4 release-eb1a, 2 sampled, all with {flags}")
    labels = sorted(re.search(r"--label (\S+)", line).group(1) for line in proxy)
    check(labels == ["arm0-r1", "arm0-r2", "arm1-r1", "arm1-r2", "ctrl-r1", "ctrl-r2"], f"the six proxy runs' labels: {labels}")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    unquote = lambda line: re.sub(r'"[^"]*"', '""', line.strip())
    applies = [line for line in lines if "--apply" in unquote(line)]
    allowed = {unquote(line) for line in APPLY_LINES}
    strangers = [line for line in applies if unquote(line) not in allowed and not line.strip().startswith("nohup setsid bash ")]
    check(not strangers and len(applies) == 5, f"{len(applies)} --apply lines, each one of the five the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    local_tees = set()
    inside = set()
    for block in re.findall(r"```sh\n(.*?)\n```", text, re.S):
        # a tee on a heredoc's opener line runs on the Mac (the body is the remote part): a local receipt
        local_tees |= set(re.findall(r"<<'EOF'[^\n]*tee ~/rt1216ci/([0-9a-z-]+)\.txt", block))
        local_part = re.sub(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", lambda m: "\n" * m.group(1).count("\n"), block + "\n", flags=re.S)
        local_tees |= set(re.findall(r"tee ~/rt1216ci/([0-9a-z-]+)\.txt", local_part))
        for body in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            inside |= set(re.findall(r"tee ~/rt1216ci/([0-9a-z-]+)\.txt", body.group(1)))
    section12 = text[text.find("## 12. 回执落盘"):]
    local_list = set(re.findall(r"`([0-9a-z-]+)`", section12.split("- 头节点")[0]))
    head_list = set(re.findall(r"([0-9a-z-]+)\.txt", section12.split("- 头节点")[1])) if "- 头节点" in section12 else set()
    missing_local = sorted(t for t in local_tees if t not in local_list)
    missing_head = sorted(t for t in inside if t not in head_list and t not in local_list)
    check(not missing_local and not missing_head,
          f"{len(local_tees)} local receipts teed to, each named in section 12's local list; {len(inside)} head-side receipts, each named there"
          + (f"; local not named: {missing_local}" if missing_local else "") + (f"; head not named: {missing_head}" if missing_head else ""))
    for needle in ("不是上游的 c1_edit", "+34.4 %", "`256.6`", "上游定义不补：业主 12-16 裁定不补", "裁定不补**（原因：代理负载的结论对本站够用）",
                   "不向 christopherowen 要定义，不留待办", "不可比", "0e9623b89",
                   "`reused_true=8`、`written_positive=0`、`reused_false=0`**", "reused_true=8 written_zero=8 written_positive=0 reused_false=0",
                   "`--compare none --allow-mismatch --cool-below 60 --cool-timeout 900`"):
        check(needle in text, f"the brief carries: {needle}")
    return bodies


# ---------------------------------------------------------------- 4: the stop gate
def simulate_stop(body: str):
    sim = Path(tempfile.mkdtemp(prefix="item101-stop-"))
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
    sim = Path(tempfile.mkdtemp(prefix="item101-boot-"))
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
img="${SIM_IMAGE:-spark-ds41f:copy31-image-1}"; id="${SIM_ID:-sha256:1111111111111111111111111111111111111111111111111111111111111111}"
[ "$node" = spark-2fe7 ] && id="${SIM_LAST_ID:-$id}"
cmd="${SIM_CMD:-/hub/DeepSeek-V4.1-Flash-1214}"; [ "$node" = spark-2fe7 ] && cmd="${SIM_LAST_CMD:-$cmd}"
echo "created 2026-12-16T00:00:00.000000000Z running ${SIM_RUNNING:-true} image $img id $id profile ${SIM_PROFILE:-ARM}"
echo "$cmd"
echo "dev_mode_lines=${SIM_DEV:-1}"
echo "switch_lines=${SIM_SWITCH:-0}"
if [ "$node" = spark-2fe7 ]; then rt="${SIM_LAST_RT:-8}"; wf="${SIM_LAST_WF:-0}"; else rt=8; wf=0; fi
i=0; while [ $i -lt 2 ]; do echo "Engram packed rows layer$i reused=True written_bytes=0 pack_s=0.1"; i=$((i + 1)); done
if [ "$rt" = 9 ]; then echo "Engram packed rows layerX reused=False written_bytes=1234 pack_s=9.9"; fi
if [ "$wf" = 1 ]; then echo "Engram packed rows layerY reused=True written_bytes=4096 pack_s=0.2"; fi
''')
    (bin_dir / "ssh").chmod(0o755)
    arm = f"experiments/{NAME}/tp4-switched-arm0-dev.json"
    base = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", SIM_PROFILE=arm)
    cases = [
        ("reused Engram, everything as expected", {}, "0", 0, True),
        ("Arm 1 with its seven switch lines", {"SIM_SWITCH": "7"}, "7", 0, True),
        ("one rank wrote its rows again (reused=False)", {"SIM_LAST_RT": "9"}, "0", 3, False),
        ("one rank reused but wrote bytes", {"SIM_LAST_WF": "1"}, "0", 3, False),
        ("a node names another model path", {"SIM_LAST_CMD": "/hub/DeepSeek-V4.1-Flash-1017"}, "0", 4, False),
        ("another image tag", {"SIM_IMAGE": "spark-ds41f:copy31-image-2"}, "0", 5, False),
        ("two image ids", {"SIM_LAST_ID": "sha256:2222222222222222222222222222222222222222222222222222222222222222"}, "0", 5, False),
        ("no dev mode", {"SIM_DEV": "0"}, "0", 6, False),
        ("Arm 1 with its switches counted as 0", {}, "7", 6, False),
        ("a container not running", {"SIM_RUNNING": "false"}, "0", 7, False),
        ("the start itself failed", {"SIM_START_RC": "1"}, "0", 1, False),
    ]
    for label, extra, switches, expected_rc, expect_ok in cases:
        env = dict(base, SIM_SWITCH="0")
        env.update(extra)
        result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-arm.sh"), arm, "arm0-b1",
                                 "spark-ds41f:copy31-image-1", switches], text=True, capture_output=True, env=env, check=False,
                                stdin=subprocess.DEVNULL, cwd=str(checkout))
        ok = result.returncode == expected_rc and ("boot gate ok" in result.stdout) == expect_ok
        check(ok, f"boot gate: {label}: rc={result.returncode} (expected {expected_rc}), "
                  f"'boot gate ok' {'printed' if 'boot gate ok' in result.stdout else 'not printed'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-6:]))
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 6: the relay
def relay(text: str):
    pack = section_block(text, PACK_HEADING)
    relay_block = section_block(text, RELAY_HEADING)
    check(pack is not None and "git bundle create /tmp/copy31-image.bundle" in pack
          and '[ "$bundle_head" = "$WINDOW_SHA" ]' in pack, "pack block: creates /tmp/copy31-image.bundle and compares bundle_head with $WINDOW_SHA")
    outward = [line.strip() for line in (pack or "").splitlines() if OUTWARD.search(line)]
    check(pack is not None and not outward, "pack block starts no ssh, scp, sftp or rsync command" + (f"; found: {outward}" if outward else ""))
    check(GUARD in (pack or ""), "pack block has the case line that stops on the sha256 of empty input")
    literals = re.findall(r'\[ "\$H_(\w+)" = ([0-9a-f]{64}) \]', pack or "")
    check(len(literals) == 9 and all(len(h) == 64 for _, h in literals), f"pack block compares nine hashes with literals: {[n for n, _ in literals]}")
    check(text.find(PACK_HEADING) < text.find(STOP_HEADING), "the pack block comes before the stop gate")
    outward = [line for line in (relay_block or "").splitlines() if OUTWARD.search(line)]
    check(relay_block is not None and outward == [SCP_LINE] and "git fetch" not in relay_block,
          "relay block's only outward command is the one scp line, and it has no git fetch" + (f"; found: {outward}" if outward != [SCP_LINE] else ""))
    if pack is None or relay_block is None:
        return
    sim = Path(tempfile.mkdtemp(prefix="item101-relay-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "rt1216ci").mkdir(parents=True)
    bin_dir.mkdir()
    for name in STUBS:
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {sim}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "copy31-image.bundle")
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
    receipt = (home / "rt1216ci/1-relay-local.txt").read_text() if (home / "rt1216ci/1-relay-local.txt").exists() else ""
    check(result.returncode == 0 and f"commits over b0bb73b211: {over}" in result.stdout and f"bundle_head={window_sha}" in result.stdout
          and listed[:1] == [window_sha] and f"bundle_head={window_sha}" in receipt
          and all(f"H_{name}={value}" in result.stdout for name, value in expected.items())
          and all(EMPTY_SHA256 != value for value in expected.values()) and not any("__H_" in line for line in pack.splitlines()),
          f"sim_pack_ok: pack_window_commit returns 0 for the window tip ({over} commits over b0bb73b211), the bundle's head is "
          "WINDOW_SHA, the nine hashes equal sha256 of git show at WINDOW_SHA (so the brief's literals match the committed files), "
          "and 1-relay-local.txt carries the same values")
    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/copy31-image/", cwd=wt).stdout.strip()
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
    check(result.returncode == 1 and "does not descend" in result.stdout, "sim_pack_not_descendant: a tip outside b0bb73b21119 returns 1 and prints 'does not descend'")
    git("read-tree", window_sha, cwd=wt)
    git("update-index", "--force-remove", f"experiments/{NAME}/scripts/boot-arm.sh", cwd=wt)
    missing_sha = git(*identity, "commit-tree", git("write-tree", cwd=wt).stdout.strip(), "-p", window_sha,
                      "-m", "without boot-arm.sh", cwd=wt).stdout.strip()
    git("push", "--quiet", str(bare), f"{missing_sha}:refs/heads/{WINDOW_BRANCH}", cwd=wt)
    result = run(pack, workdir(bare), missing_sha)
    check(result.returncode == 1 and "sha256 of empty input" in result.stdout, "sim_pack_missing_script: a tip without boot-arm.sh returns 1 and prints 'sha256 of empty input'")
    touched = {name: len(stub_lines(name)) for name in STUBS}
    check(not any(touched.values()), "sim_pack_touches_no_stub: after the pack simulations the ssh, scp, sftp and rsync logs are empty" + (f"; lines: {touched}" if any(touched.values()) else ""))
    git("update-ref", f"refs/heads/{WINDOW_BRANCH}", window_sha, cwd=bare)
    run(pack, wt, window_sha)
    clear()
    result = run(relay_block, wt, window_sha)
    check(result.returncode == 0 and stub_lines("scp") == ["scp /tmp/copy31-image.bundle sparkeb1a:/tmp/copy31-image.bundle"]
          and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          "sim_relay_bundle_sends_once: relay_bundle returns 0, the scp stand-in logged exactly the one send, ssh, sftp and rsync logged nothing")
    clear()
    result = run(relay_block, wt, wrong)
    check(result.returncode == 1 and "not sending it" in result.stdout and not stub_lines("scp"),
          "sim_relay_bundle_wrong_head: a WINDOW_SHA the bundle does not hold returns 1, prints 'not sending it', scp is not called")
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 7: the gate scripts on real-format lines
def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(REPO))
    spec.loader.exec_module(module)
    return module


def scripts_on_real_lines():
    sys.path.insert(0, str(REPO))
    receipts = REPO / "experiments/2026-12-15-ds1214-qualification/receipts"
    record = receipts / "04-6-det-b2/4-det2.txt"
    det = EXP / "scripts/det_record.py"
    run = lambda *a: subprocess.run([sys.executable, *a], text=True, capture_output=True, stdin=subprocess.DEVNULL)
    result = run(str(det), str(record), str(receipts / "04-3-det-b1/det-b1"), str(receipts / "04-6-det-b2/det-b2"))
    check(result.returncode == 0 and "record: 12 of 12 lines equal the record in fields 1-8" in result.stdout,
          "det_record.py on the 12-15 receipts: 12 of 12 lines equal the record, rc 0")
    result = run(str(det), "--one", str(record), str(receipts / "04-3-det-b1/det-b1"))
    check(result.returncode == 0 and "record: 6 of 6 lines equal the record in fields 2-8" in result.stdout,
          "det_record.py --one on the 12-15 first boot: 6 of 6, rc 0")
    temp = Path(tempfile.mkdtemp(prefix="item101-det-"))
    shutil.copytree(receipts / "04-3-det-b1/det-b1", temp / "det-b1")
    shutil.copytree(receipts / "04-6-det-b2/det-b2", temp / "det-b2")
    path = temp / "det-b2/lp1.txt"
    path.write_text(path.read_text().replace("2567aa0de3e2a3c3", "3567aa0de3e2a3c3", 1))
    result = run(str(det), str(record), str(temp / "det-b1"), str(temp / "det-b2"))
    check(result.returncode == 1 and result.stdout.count("DIFF ") == 1, "det_record.py with one hash digit changed in det-b2/lp1.txt: one DIFF line, rc 1")
    shutil.copytree(receipts / "04-6-det-b2/det-b2", temp / "det-b2", dirs_exist_ok=True)
    (temp / "det-b2/txt1.txt").unlink()
    result = run(str(det), str(record), str(temp / "det-b1"), str(temp / "det-b2"))
    check(result.returncode == 2, "det_record.py with det-b2/txt1.txt missing: rc 2")
    shutil.rmtree(temp, ignore_errors=True)

    try:
        from spark_ds41f import sonar
        sonar.module("sonar.suite")
    except Exception as error:  # noqa: BLE001 - the Sonar checkout is absent: said so, not failed
        print(f"SKIP arm_gate and proxy suite checks: Sonar's checkout is not available here ({type(error).__name__}: {str(error)[:120]})")
        return
    gate = EXP / "scripts/arm_gate.py"
    b1, b2 = receipts / "04-4-suite-b1/1214-b1", receipts / "04-7-suite-b2/1214-b2"
    result = run(str(gate), "release", str(b1), str(b2), str(b2), str(b1))
    check(result.returncode == 0 and "release gate: PASS" in result.stdout and "2 boot pair(s)" in result.stdout,
          "arm_gate.py release on the 1214 receipts against themselves: PASS, rc 0, two boot pairs")
    temp = Path(tempfile.mkdtemp(prefix="item101-release-"))
    shutil.copytree(b2, temp / "arm1-b2")
    (temp / "arm1-b2/prefill.json").unlink()
    result = run(str(gate), "release", str(b1), str(b2), str(b2), str(temp / "arm1-b2"))
    check(result.returncode == 0 and "1 boot pair(s)" in result.stdout and "left out: 1214-b2 -> arm1-b2" in result.stdout
          and "release gate: PASS" in result.stdout,
          "arm_gate.py release with the second Arm 1 boot lacking prefill.json: that pair is left out and said so, the gate judges the first")
    (temp / "arm1-b2/poisson.json").unlink()
    result = run(str(gate), "release", str(temp / "arm1-b2"), str(temp / "arm1-b2"), str(b1), str(b1))
    check(result.returncode == 2 and "no boot pair" in result.stdout, "arm_gate.py release with no usable boot pair: rc 2")
    shutil.rmtree(temp, ignore_errors=True)
    module = load_module("arm_gate", gate)
    table = [(("c16", -1.0, -2.0), -1.00, "pass"), (("c16", -1.0, -2.0), -1.01, "stop"), (("c16", -1.0, -2.0), -1.99, "stop"),
             (("c16", -1.0, -2.0), -2.00, "stop"),
             (("c16", -1.0, -2.0), -2.01, "fail"), (("c8", -1.0, -2.0), 0.5, "pass"), (("poisson", 0.0, -1.5), 0.0, "pass"),
             (("poisson", 0.0, -1.5), -0.01, "stop"), (("poisson", 0.0, -1.5), -1.49, "stop"), (("poisson", 0.0, -1.5), -1.50, "stop"),
             (("poisson", 0.0, -1.5), -1.51, "fail")]
    verdicts = all(module.band(step, value, pass_at, fail_below) == wanted for (step, pass_at, fail_below), value, wanted in table)
    check(verdicts, "arm_gate.py's decode bands: at or above the pass bound pass, from the fail bound up to it stop, below fail (eleven cases)")
    ptable = [(-2.00, "pass"), (2.00, "pass"), (-2.01, "stop"), (2.01, "stop"), (-3.00, "stop"), (-3.01, "fail")]
    check(all(module.prefill_band(value) == wanted for value, wanted in ptable), "arm_gate.py's prefill bands: six cases")
    temp = Path(tempfile.mkdtemp(prefix="item101-proxy-"))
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
    check(result.returncode == 3 and "STOP" in result.stdout, "arm_gate.py proxy with one Arm 0 run scaled by 0.95: STOP, rc 3")
    shutil.rmtree(temp, ignore_errors=True)
    suite = json.loads((EXP / "c1-tool-proxy/suite.json").read_text())
    check(sonar.module("suite").check(suite) == [] and suite["steps"][0]["args"]["natural_length"] is True
          and suite["steps"][0]["args"]["concurrency"] == 1 and "tools" not in json.dumps(suite["steps"][0]["args"]),
          "c1-tool-proxy/suite.json passes Sonar's suite check: one run step, one stream, natural length, no tools in the request")
    tree = REPO / ".work/item101-tree"
    if tree.is_dir():
        temp = Path(tempfile.mkdtemp(prefix="item101-bundles-"))
        env = dict(os.environ, HOME=str(temp))
        result = subprocess.run([sys.executable, str(EXP / "scripts/rt_bundles.py"), str(tree), "spark-ds41f:copy31-image-1", "c31i",
                                 "/hub/DeepSeek-V4.1-Flash-1214", str(temp / "rt")], text=True, capture_output=True, env=env, cwd=str(REPO),
                                stdin=subprocess.DEVNULL)
        candidates = sorted((temp / "spark-lab/bundles/c31i").glob("b*/candidate.json"))
        # lab.py kernel-local --dry-run inspects the image, which exists on the head only: off the nodes the script stops
        # at the first bundle's dry-run, after the triage, the gate manifest and that bundle were written. Everything
        # before that line is checked here; the docker commands are the window's to print.
        abort = "ABORT: dry-run b00: " in result.stdout and "cannot inspect spark-ds41f:copy31-image-1" in result.stdout
        good = (abort and result.returncode == 2
                and "235 selected test files: {'gate': 174, 'periodic': 0, 'excluded': 61}; 0 problems" in result.stdout
                and "gate: 175 gate files (rc=0)" in result.stdout
                and (temp / "rt/manifests/gate-manifest.json").is_file() and len(candidates) == 1
                and json.loads(candidates[0].read_text())["env"]["DS41F_SNAPSHOT"] == "/hub/DeepSeek-V4.1-Flash-1214"
                and ["~/nvmodels", "/hub"] in json.loads(candidates[0].read_text())["mounts"]
                and json.loads((temp / "rt/manifests/c31i-b00.json").read_text())["files"])
        check(good, "rt_bundles.py on the prepared candidate tree (HOME redirected): check 235/174/61 with 0 problems, 175 gate files, "
              "the first bundle written on the 1214 snapshot; it stops at the first dry-run because the image is not on this host"
              + ("" if good else "; output: " + " | ".join(result.stdout.splitlines()[-3:]) + result.stderr[-300:]))
        shutil.rmtree(temp, ignore_errors=True)
    else:
        print("SKIP rt_bundles.py: .work/item101-tree is not prepared in this checkout")
    collect = EXP / "scripts/rt_collect.py"
    baseline = REPO / "experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl"
    rows = [json.loads(line) for line in baseline.read_text().splitlines() if line.strip()]
    temp = Path(tempfile.mkdtemp(prefix="item101-collect-"))
    good_rows = rows + [{"file": NEW_TEST, "status": "ok", "seconds": 1.0, "passed": 9, "failed": 0, "error": 0, "skipped": 0, "failures": []}]
    (temp / "good.jsonl").write_text("".join(json.dumps(r) + "\n" for r in good_rows))
    result = run(str(collect), "--compare", str(temp / "good.jsonl"))
    check(result.returncode == 0 and "release-test gate: PASS" in result.stdout, "rt_collect.py --compare on the 174 baseline lines plus the new file ok: PASS, rc 0")
    changed = [dict(r) for r in good_rows]
    next(r for r in changed if r["file"] == "tests/config/test_multimodal_config.py")["passed"] += 1
    (temp / "count.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    result = run(str(collect), "--compare", str(temp / "count.jsonl"))
    check(result.returncode == 1 and "counts differ from the baseline (outside the 2 exempt): 1" in result.stdout,
          "rt_collect.py --compare with one non-exempt file's passed count changed: FAIL, rc 1, one difference")
    changed = [dict(r) for r in good_rows]
    next(r for r in changed if r["file"] == NEW_TEST)["status"] = "error"
    (temp / "status.jsonl").write_text("".join(json.dumps(r) + "\n" for r in changed))
    result = run(str(collect), "--compare", str(temp / "status.jsonl"))
    check(result.returncode == 1 and "files not ok or with failures: 1" in result.stdout, "rt_collect.py --compare with the new file's status error: FAIL, rc 1")
    result = run(str(collect), "--compare", str(baseline))
    check(result.returncode == 1 and "NOT measured" in result.stdout, "rt_collect.py --compare on the baseline alone (new file absent): FAIL, rc 1")
    shutil.rmtree(temp, ignore_errors=True)


# ---------------------------------------------------------------- 8: facts
def leaves(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{prefix}.{key}" if prefix else key)
    else:
        yield prefix, json.dumps(value, sort_keys=True)


def facts(text: str):
    lock = json.loads((EXP / "upstreams.lock.json").read_text())
    reference = json.loads((REPO / "releases/spark-ds41f-1214/upstreams.lock.json").read_text())
    mine, theirs = dict(leaves(lock)), dict(leaves(reference))
    differing = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
    expected = ["captured_at", "source_manifest", "sources.vllm.expected_tree", "sources.vllm.patch_count", "sources.vllm.patch_head",
                "sources.vllm.patch_series", "updated_at"]
    check(differing == expected, f"the candidate lock differs from the 1214 release's lock in exactly seven places: {differing}")
    check(lock["sources"]["vllm"]["expected_tree"] == EXPECTED_TREE and lock["sources"]["vllm"]["patch_count"] == 748
          and lock["sources"]["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series"
          and lock["source_manifest"] == f"experiments/{NAME}/source.json"
          and lock["generated_from_baseline"] == reference["generated_from_baseline"],
          "the lock: tree a3fc638f0867, 748 patches, its own series and source manifest, and the 1214 baseline (cluster start's doctor refuses another)")
    sys.path.insert(0, str(REPO))
    from spark_ds41f import build
    source = json.loads((EXP / "source.json").read_text())
    thirteenth = json.loads((REPO / "experiments/2026-12-13-copy31-dead-rows-starvation/source.json").read_text())
    fingerprint = build.patchset_sha256(lock["sources"]["vllm"])
    check(fingerprint == source["vllm"]["patchset_sha256"] == thirteenth["vllm"]["patchset_sha256"]
          and source["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series" and source["vllm"]["patch_count"] == 748
          and source["vllm"]["expected_tree"] == EXPECTED_TREE,
          "the source manifest: its series is this experiment's, its fingerprint is the one build computes for the series and equals the 12-13 record's")
    check(len(build.read_series(REPO / f"experiments/{NAME}/vllm/series")) == 748, "the series resolves to 748 patches")
    for name, wanted in PATCHES.items():
        data = (EXP / "vllm" / name).read_bytes()
        check(sha256(data) == wanted, f"vllm/{name}: sha256 {wanted[:16]}")
    frozen = {"experiments/2026-12-15-ds1214-qualification/scripts/drop-engram-packed.py": "e6e05d786d19",
              "experiments/2026-12-15-ds1214-qualification/scripts/restore.sh": "e6e05d786d19",
              "experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py": "e6e05d786d19",
              "experiments/2026-12-13-copy31-dead-rows-starvation/screen/speculative.py": "42b8525ba",
              "experiments/2026-12-13-copy31-dead-rows-starvation/screen/adaptive_verification.py": "42b8525ba"}
    for path, commit in frozen.items():
        check(sha256((REPO / path).read_bytes()) == sha256(git_bytes("show", f"{commit}:{path}")),
              f"frozen: {path} is byte-identical to {commit}")
    config = json.loads((REPO / "config/release-tests.json").read_text())
    check(NEW_TEST in config["gate"] and len(config["gate"]) == 175 and list(config["gate"]) == sorted(config["gate"])
          and NEW_TEST not in json.dumps(config["excluded"]) and config["periodic"] == {},
          "config/release-tests.json: the new test is a gate entry with a reason, 175 gate files in sorted order, nothing periodic")
    rows = [json.loads(line) for line in (REPO / "experiments/2026-12-01-sched-yield-qual/receipts/release-tests/results.jsonl").read_text().splitlines() if line.strip()]
    check(len(rows) == 174 and all(r["status"] == "ok" for r in rows) and len({r["file"] for r in rows}) == 174,
          "the release-test baseline: 174 lines, 174 files, every one status ok")
    prompts = [json.loads(line) for line in (EXP / "c1-tool-proxy/prompts.jsonl").read_text().splitlines() if line.strip()]
    temp = Path(tempfile.mkdtemp(prefix="item101-prompts-"))
    regenerated = subprocess.run([sys.executable, str(EXP / "scripts/make_c1_tool_prompts.py"), str(temp / "prompts.jsonl")],
                                 capture_output=True, text=True, stdin=subprocess.DEVNULL)
    same = regenerated.returncode == 0 and (temp / "prompts.jsonl").read_bytes() == (EXP / "c1-tool-proxy/prompts.jsonl").read_bytes()
    shutil.rmtree(temp, ignore_errors=True)
    words = ("teh", "adn", "wtih", "form", "taht", "fro")
    check(len(prompts) == 64 and len({p["id"] for p in prompts}) == 64 and all(set(p) == {"id", "text"} for p in prompts)
          and all(all(f" {w} " in p["text"] for w in words) for p in prompts) and same,
          "c1-tool-proxy/prompts.jsonl: 64 prompts, unique ids, {id, text} only, each file carries its six misspellings; the generator runs")
    site_map = REPO / "config/nodes-switched.local.json"
    if site_map.is_file():
        renders = {}
        for key, arm in (("control", "experiments/2026-12-15-ds1214-qualification/tp4-switched-1214-dev.json"),
                         ("arm0", f"experiments/{NAME}/tp4-switched-arm0-dev.json"), ("arm1", f"experiments/{NAME}/tp4-switched-arm1-dev.json")):
            renders[key] = subprocess.run([str(REPO / "bin/spark"), "--cluster-config", arm, "render", "spark-eb1a"], cwd=REPO, text=True,
                                          capture_output=True, stdin=subprocess.DEVNULL,
                                          env=dict(os.environ, PATH=f"{os.environ.get('PATH', '')}")).stdout.split()
        import collections
        counter = {k: collections.Counter(v) for k, v in renders.items()}
        control, arm0, arm1 = (counter[k] for k in ("control", "arm0", "arm1"))
        check(renders["control"] and arm0 - control == {"spark-ds41f:copy31-image-1": 1} and control - arm0 == {"spark-ds41f:1201": 1},
              "render: Arm 0 against the control differs in the image name only")
        wanted = collections.Counter({**{s: 1 for s in SWITCHES}, "--env": 7})
        check(arm1 - arm0 == wanted and not (arm0 - arm1), "render: Arm 1 against Arm 0 differs in the seven switch variables (each with --env) only"
              + ("" if arm1 - arm0 == wanted else f"; arm1 - arm0 = {dict(arm1 - arm0)}, arm0 - arm1 = {dict(arm0 - arm1)}"))
    else:
        print("SKIP render checks: config/nodes-switched.local.json (the site's node map) is not in this checkout")
    timetable(text)


def timetable(text: str):
    rows = re.findall(r"^\| (.+?) \| T\+(\d+) 到 T\+(\d+) \| (\d+) min \| (\d+) min \|", text, re.M)
    chained = all(int(rows[i][2]) == int(rows[i + 1][1]) for i in range(len(rows) - 1))
    minutes = all(int(b) - int(a) == int(m) for _, a, b, m, _ in rows)
    heads = re.findall(r"^### .+?（T\+(\d+)(?: 到 T\+(\d+))?,", text, re.M)
    table = {(int(a), int(b)) for _, a, b, _, _ in rows}
    single = {int(a) for _, a, _, _, _ in rows}
    headings_ok = all((int(b) and (int(a), int(b)) in table) or int(a) in single for a, b in heads if a)
    total = int(rows[-1][2])
    point = re.findall(r"^\| (.+?) \| T\+(\d+) \| <1 min \| (\d+) min \|", text, re.M)
    point_at = int(point[0][1]) if point else -1
    neighbours = [(a, b) for _, a, b, _, _ in rows if int(a) <= point_at <= int(b)]
    check(len(rows) == 19 and len(point) == 1 and chained and minutes and headings_ok and rows[0][1] == "0" and total == 403
          and [int(a) for a, _ in neighbours] == [79, 102],
          f"timetable: 19 spanned rows from T+0 plus one point row (6.3, at T+{point[0][1] if point else '?'} between its neighbours), "
          f"chained end to start, each row's minutes equal its span, every step heading in the table, last row ends at T+{total}; "
          f"detail rows={len(rows)} point={len(point)} chained={chained} minutes={minutes} headings={headings_ok} first={rows[0][1]} "
          f"neighbours={[a for a, _ in neighbours]} outside={[h for h in heads if h[1] and (int(h[0]), int(h[1])) not in table]}")
    check(f"T+{total}" in text and '| 硬线（默认） | T+540 |' in text and 'WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-540}"' in text,
          "the stated total (403 minutes) and the default hard line (540) agree between section 11 and the 0.1 block")


def main() -> int:
    print(f"brief: {BRIEF}")
    STUB_LOG.write_text("")
    stubs = make_stubs(STUB_LOG.parent / f"item101-stub-bin-{os.getpid()}")
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    bodies = static(text)
    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        simulate_stop(stop[0])
    for name in ("boot-arm.sh", "boot-gate.sh", "run-step.sh", "rt_run.sh", "rt_count.sh"):
        error = subprocess.run(["bash", "-n", str(EXP / "scripts" / name)], capture_output=True, text=True).stderr.strip()
        check(not error, f"scripts/{name}: bash -n" + (f": {error}" if error else ""))
    simulate_boot()
    relay(text)
    scripts_on_real_lines()
    facts(text)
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
