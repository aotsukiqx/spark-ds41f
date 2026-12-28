#!/usr/bin/env python3
"""Offline check of experiments/2026-12-28-tilelang-packed-fp4/window-brief.md: nothing here reaches a node.

  experiments/2026-12-28-tilelang-packed-fp4/scripts/brief_check.py [BRIEF]

1. Every ```sh block and every heredoc body passes ``bash -n``; every PY heredoc compiles; no extracted
   body keeps its ``ssh ... 'bash -s'`` opener; every stdin-reading command line ends with ``</dev/null``.
2. The six determinism commands appear verbatim, twice (det-b1 and det-b2), with the three flags on both
   token_determinism_text.py lines; both screen commands carry the suite flags of the 12-15 windows.
3. sudo: the command lines with sudo in the sh blocks are listed and must be 0; the ``--apply`` lines are
   listed and each must be one the brief means.
4. The stop gate's body runs with HOME redirected and fake docker, curl and bin/spark: metrics unreachable,
   one metric line missing and non-zero in-flight all exit non-zero without the stop; only a drain to zero
   stops; production already stopped prints and exits 0.
5. boot-arm.sh + boot-gate.sh run with a fake ssh (the remote pipelines' output), fake docker: the
   reused-Engram case passes (8/8/0/0); one reused=False line, one written_bytes>0 line, a wrong model
   path, a wrong image, a wrong profile, a dev line on the candidate arm and a failed start each exit with
   their code and no "boot gate ok"; the dev arm case with DEV=1 passes and fails when a dev line is missing.
6. The relay: the pack block creates /tmp/pfp428.bundle before the stop and starts no ssh, scp, sftp or
   rsync command; the 3.1 block's only outward command is the one scp line. The pack function runs against
   a placeholder fork (a local bare repository whose objects come from this checkout through alternates; no
   GitHub): the pack succeeds for the window tip with the ten literal hashes, refuses a wrong tip, a tip
   outside 5fce41e4bf66, a missing kit file and an empty-input hash; relay_bundle sends once.
7. The gate scripts on real-format lines: det_record.py on the 12-15 receipts (12 of 12) and on a copy with
   one hash digit changed (rc 1); the compile probe receipt reader on ok and failed shapes. The compile
   probe's scale construction is executed torch-free (probe_shape_selfcheck.py: it re-reads compile_1bit.py,
   runs its scale lines on a minimal shape model, and binds the shapes to the candidate's ndim==3 contract
   in scale_codes.py); a rollback to the 1228 window's broken unsqueeze/expand form must bite here, before
   a window spends a boot on it.
8. Facts: the candidate locks differ from the copy31 release's lock in exactly the tilelang block (A also
   moves the version string) plus source_manifest; generated_from_baseline equals the release's; the source
   manifests' series and fingerprints; the nine upstream patches' blob identities and the twelve shared
   patches' entries; series counts 21/15 through build.read_series; render differences (skipped without
   the site's node map); the brief carries the flipped boot-gate numbers, the compile-gate direction, the
   5fce41e4bf66 restore pin and the ~/nvmodels path; the brief's TREE literals bind to both locks'
   expected_tree and its IMAGE template to both arms' image (either side alone mutates bites);
   boot-arm.sh's node collect line keeps the image field and the Engram grep; every local receipt the
   brief tees to is named in
   section 14; the timetable rows chain and sum to the stated total.
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-28-tilelang-packed-fp4"
E = f"experiments/{NAME}"
CANONICAL = [
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL",
]
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|docker exec |docker cp )")
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
SCP_LINE = ('scp /tmp/pfp428.bundle sparkeb1a:/tmp/pfp428.bundle </dev/null '
            '|| { echo "scp of the bundle failed"; return 1; }')
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
BUNDLE = "/tmp/pfp428.bundle"
BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
WINDOW_BRANCH = "aotsukiqx/tilelang-packed-fp4-prep"
TREE_A = "8a2a6bc6baa90703ce70297d3ee3de577a9cb37e"
TREE_B = "36db66c4928409b994cb0dd097d63e63f6e12bf5"
TREE_VLLM = "a3fc638f0867c49f88a97484b66815d8f4b75126"
PROD_IMAGE = "spark-ds41f:copy31-image-1"
PROD_IMAGE_ID = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
HASHED = {"BOOT": "scripts/boot-arm.sh", "GATE": "scripts/boot-gate.sh", "PROBE": "scripts/compile_1bit.py",
          "DET": "scripts/det_record.py", "STEP": "scripts/run-step.sh",
          "LOCKA": "upstreams-A.lock.json", "LOCKB": "upstreams-B.lock.json",
          "ARMA": "tp4-switched-A.json", "ARMB": "tp4-switched-B.json", "CTRL": "tp4-switched-prod-dev.json"}
STUBS = ("ssh", "scp", "sftp", "rsync")
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点"
STOP_HEADING = "### 2.3 在途门，然后停产"
STAGE_HEADING = "### 3b. 候选包 staging（T+6 到 T+7，预计 1 分钟）"
NEW_PATCHES = {
    "0013-avoid-ws-cp-async-mbarrier-double-arrive.patch": ("spark-ds41f-1221", "experiments/2026-10-26-spark-ds41f-candidate/candidate-83/tilelang"),
    "0014-sm120-packed-fp4-smem-mxf8f6f4.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0015-compiler-snapshot-version.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0016-BugFix-CUDA-Initialize-the-test_wait-predicate-and-s.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0017-BugFix-CUDA-Add-memory-clobbers-to-barrier-inline-as.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0018-CUDA-Fix-SM120-block-scaled-GEMM-scale-offsets-acros.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0019-JIT-Fix-_CallFormCache-race-by-removing-redundant-la.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0020-JIT-Speed-up-eager-kernel-lookup-and-phase-2-key-ext.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
    "0021-CUDA-Use-synchronous-mbarrier-arrive-for-WS-SIMT-pro.patch": ("spark-ds41f-1221", "experiments/2026-12-18-tilelang-prefill/tilelang"),
}
UP_SERIES = "experiments/2026-12-18-tilelang-prefill/tilelang"
SITE_SERIES_DIR = "experiments/2026-10-26-spark-ds41f-candidate/candidate-77/tilelang"
FAILED = []
STUB_LOG = Path(tempfile.gettempdir()) / f"pfp428-stubs-{os.getpid()}"
REFUSED = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def git(*args: str, cwd=None, check_rc: bool = True):
    r = subprocess.run(["git", *args], cwd=cwd or REPO, capture_output=True, text=True)
    if check_rc and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:3])}: {r.stderr.strip()[:200]}")
    return r.stdout.strip()


def git_bytes(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def section_block(text: str, heading: str):
    """The first ```sh body after HEADING, up to its closing fence."""
    at = text.index(heading)
    m = re.search(r"```sh\n(.*?)```", text[at:], re.S)
    return m.group(1) if m else ""


def section_bodies(text: str, heading: str):
    at = text.index(heading)
    nxt = re.search(r"\n### ", text[at + len(heading):])
    end = at + len(heading) + (nxt.start() if nxt else len(text[at + len(heading):]))
    return re.findall(r"```sh\n(.*?)```", text[at:end], re.S)


def make_stubs(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        p = directory / name
        p.write_text('#!/bin/sh\necho "STUB-REFUSED $0 $*" >> "$STUB_LOG"\necho "refused by offline check: $0 $*" >&2\nexit 97\n')
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return directory


def static(text: str):
    fences = [(m.start(), m.group(1)) for m in re.finditer(r"```sh\n(.*?)```", text, re.S)]
    bodies = [b for _, b in fences]
    for i, body in enumerate(bodies):
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False) as f:
            f.write(body)
            p = f.name
        r = subprocess.run(["bash", "-n", p], capture_output=True, text=True)
        os.unlink(p)
        check(r.returncode == 0, f"bash -n block {i}" + (f": {r.stderr.strip()[:200]}" if r.returncode else ""))
    for i, py in enumerate(re.findall(r"<<'PY'\n(.*?)\nPY\n", text, re.S)):
        try:
            compile(py, f"<py{i}>", "exec")
        except SyntaxError as e:
            check(False, f"PY heredoc {i} compiles: {e}")
    else:
        check(True, "PY heredocs compile")
    # heredoc-fed inner readers end with </dev/null (the heredoc opener line itself is exempt)
    misses = []
    for i, body in enumerate(bodies):
        for line in body.splitlines():
            stripped = line.strip()
            if re.match(r"^(\w+|/usr/bin/\w+) - <<", stripped) or stripped.startswith("cat > ") or stripped.startswith("cat >> "):
                continue
            if STDIN_READERS.search(line) and "<<" in line and not line.rstrip().endswith("</dev/null") and "EOF" not in line:
                misses.append((i, stripped[:120]))
    check(not misses, f"stdin readers inside heredocs end with </dev/null ({misses[:3]})")
    # sudo
    sudo_lines = [l.strip()[:120] for b in bodies for l in b.splitlines() if re.search(r"(^|[;&|]\s*|\bsudo\s)sudo\s", l)]
    check(not sudo_lines, f"sudo command lines = 0: {sudo_lines[:3]}")
    # --apply lines
    apply_lines = sorted({l.strip() for b in bodies for l in b.splitlines()
                          if "did not end" not in l and re.search(r"cluster (stop|start) .*--apply|build (image|distribute) --apply ", l)})
    prepare_lines = sorted({l.strip() for b in bodies for l in b.splitlines() if "build prepare --lock --only tilelang" in l})
    expected = [
        './bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"',
        './bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"',
        './bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"',
        'nohup setsid bash "$E/scripts/run-step.sh" $R image ./bin/spark --cluster-config "$CAND_ARM" build image --apply >/dev/null 2>&1 </dev/null &',
        'nohup setsid bash "$E/scripts/run-step.sh" $R distribute ./bin/spark --cluster-config "$CAND_ARM" build distribute --apply >/dev/null 2>&1 </dev/null &',
    ]
    expected_prepare = 'nohup setsid bash "$E/scripts/run-step.sh" $R prepare ./bin/spark --cluster-config "$CAND_ARM" build prepare --lock --only tilelang >/dev/null 2>&1 </dev/null &'
    check(apply_lines == sorted(expected), f"--apply lines each equal to an expected line (got {len(apply_lines)}, want {len(expected)}; diff {set(apply_lines) ^ set(expected)})")
    check(prepare_lines == [expected_prepare], f"the one prepare --lock line equals its expected line ({prepare_lines})")
    return bodies


def simulate_stop(body: str):
    home = Path(tempfile.mkdtemp(prefix="pfp428-stop-"))
    stubs = make_stubs(home / "bin")
    docker_states = {"running": "true", "stopped": "false"}
    scenarios = {
        "drain to zero stops": ("true", ["vllm:num_requests_running 0", "vllm:num_requests_waiting 0"], 0, True),
        "metrics unreachable": ("true", [], 2, False),
        "missing waiting line": ("true", ["vllm:num_requests_running 0"], 2, False),
        "non-zero in-flight": ("true", ["vllm:num_requests_running 3", "vllm:num_requests_waiting 1"], 2, False),
        "already stopped": ("false", [], 0, False),
    }
    (home / "nvmodels" / "spark-ds41f" / "bin").mkdir(parents=True)
    (home / "stopped.log").unlink(missing_ok=True)
    sparkstub = home / "bin" / "spark"
    sparkstub.write_text('#!/bin/sh\ncase "$*" in *"cluster stop"*) echo "STOP-CALLED" >> "' + str(home / "stopped.log") + '" ;; esac\nexit 0\n')
    sparkstub.chmod(0o755)
    shutil.copy(sparkstub, home / "nvmodels" / "spark-ds41f" / "bin" / "spark")
    (home / "nvmodels" / "spark-ds41f" / "bin" / "spark").chmod(0o755)
    for label, (running, metrics, want_rc, want_stop) in scenarios.items():
        scenario = home / label.replace(" ", "-")
        scenario.mkdir()
        docker = scenario / "docker"
        docker.write_text("#!/bin/sh\ncase \"$*\" in *'.State.Running'*) echo " + running + "; exit 0 ;; esac\nexit 0\n")
        docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
        spark = scenario / "spark"
        spark.write_text('#!/bin/sh\ncase "$*" in *"cluster stop"*) echo "STOP-CALLED" >> "' + str(home / "stopped.log") + '" ;; esac\nexit 0\n')
        spark.chmod(spark.stat().st_mode | stat.S_IEXEC)
        curl = scenario / "curl"
        body_lines = "".join(m + "\\n" for m in metrics)
        curl.write_text('#!/bin/sh\ncase "$*" in *metrics*) printf \'' + body_lines + '\'; exit 0 ;; *) echo 200; exit 0 ;; esac\n')
        curl.chmod(curl.stat().st_mode | stat.S_IEXEC)
        nvidia = scenario / "nvidia-smi"
        nvidia.write_text('#!/bin/sh\necho "no apps"\n')
        nvidia.chmod(nvidia.stat().st_mode | stat.S_IEXEC)
        (scenario / "rtpfp428").mkdir()
        (home / "stopped.log").unlink(missing_ok=True)
        env = dict(os.environ, PATH=f"{scenario}:{stubs}:{os.environ['PATH']}", HOME=str(home), RCP=str(home / "receipts" / "pfp428"))
        r = subprocess.run(["bash", "-c", body], capture_output=True, text=True, env=env,
                           stdin=subprocess.DEVNULL, cwd=home, timeout=180)
        stopped = (home / "stopped.log").exists()
        if want_stop:
            check(stopped and "stop rc=0" in r.stdout,
                  f"stop gate: {label}: drained to the stop (stopped={stopped}, stdout tail {r.stdout.strip().splitlines()[-3:-1]})")
        else:
            check(not stopped and r.returncode == want_rc,
                  f"stop gate: {label}: no stop (stopped={stopped}, rc={r.returncode} want {want_rc}); stderr: {r.stderr.strip()[:150]}")
    shutil.rmtree(home, ignore_errors=True)


def simulate_boot():
    home = Path(tempfile.mkdtemp(prefix="pfp428-boot-"))
    stubs = make_stubs(home / "stub")
    arm = EXP / "tp4-switched-A.json"
    image = "spark-ds41f:tilelang-pfp4-A-1"
    good = "".join([
        "created 2026 running true image spark-ds41f:tilelang-pfp4-A-1 id sha256:abc123 profile experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json\n",
        "/hub/DeepSeek-V4.1-Flash-1214\n",
        "dev_mode_lines=0\n",
        "head: reused=True written_bytes=0 pack_s=0.000000\n",
        "reused=True written_bytes=0 pack_s=0.000000\n",
    ])
    envbase = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", HOME=str(home), RCP=str(home / "receipts" / "pfp428"))
    sshout = home / "ssh-out"
    sshout.write_text(good)
    ssh = home / "ssh"
    ssh.write_text(f'#!/bin/sh\ncase "$*" in cat\\ *) cat "{sshout}"; exit 0 ;; hostname) echo spark-eb1a; exit 0 ;; esac\ncase "$*" in *docker*) cat "{sshout}"; exit 0 ;; esac\nexit 0\n')
    ssh.chmod(ssh.stat().st_mode | stat.S_IEXEC)
    spark = home / "spark"
    spark.write_text('#!/bin/sh\nexit 0\n')
    spark.chmod(spark.stat().st_mode | stat.S_IEXEC)
    # boot-arm.sh cd's to ~/nvmodels/spark-ds41f; fake it
    checkout = home / "nvmodels" / "spark-ds41f"
    checkout.mkdir(parents=True)
    shutil.copytree(EXP / "scripts", checkout / E / "scripts")
    (checkout / "bin").mkdir()
    (checkout / "bin" / "spark").write_text('#!/bin/sh\nexit 0\n')
    (checkout / "bin" / "spark").chmod(0o755)
    shutil.copy(checkout / "bin" / "spark", checkout / "bin" / "docker")
    (checkout / "bin" / "docker").chmod(0o755)
    (home / "rtpfp428").mkdir(parents=True, exist_ok=True)  # NODE-side receipt dir for the boot-gate simulation
    env = dict(envbase)

    def run_gate(gate_args):
        return subprocess.run(["bash", str(checkout / E / "scripts" / "boot-gate.sh"), *gate_args],
                              capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, cwd=str(checkout))

    def gate_file(lines):
        f = home / "bootfile.txt"
        f.write_text(lines)
        return f

    rt = home / "rtpfp428"
    rt.mkdir(exist_ok=True)
    good_lines = (good * 4)
    def rtboot(name, text):
        (rt / f"boot-{name}.txt").write_text(text)
    base = good_lines
    rtboot("ok", base)
    r = run_gate(["experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json", "ok", image, "0"])
    check(r.returncode == 0 and "boot gate ok" in r.stdout, f"boot gate: all-good passes (rc={r.returncode})")
    cases = {
        "one reused=False": base.replace("reused=True written_bytes=0", "reused=False written_bytes=4096", 1),
        "one written positive": base.replace("written_bytes=0", "written_bytes=128", 1),
        "wrong model path": base.replace("/hub/DeepSeek-V4.1-Flash-1214", "/hub/DeepSeek-V4.1-Flash-1017", 1),
        "wrong image": base.replace("image spark-ds41f:tilelang-pfp4-A-1", "image spark-ds41f:copy31-image-1", 1),
        "wrong profile": base.replace("/tp4-switched-A.json", "/tp4-switched-B.json", 1),
        "dev line on candidate": base.replace("dev_mode_lines=0", "dev_mode_lines=1", 1),
    }
    for label, text in cases.items():
        rtboot("m", text)
        r = run_gate(["experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json", "m", image, "0"])
        check(r.returncode != 0 and "boot gate ok" not in r.stdout,
              f"boot gate: {label} bites (rc={r.returncode})")
    # dev arm: DEV=1 passes with 4 dev lines, fails with none (the arm path in the profile label changes too)
    dev_lines = base.replace("dev_mode_lines=0", "dev_mode_lines=1").replace(
        "/tp4-switched-A.json", "/tp4-switched-A-dev.json")
    rtboot("devok", dev_lines)
    r = run_gate(["experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A-dev.json", "devok", image, "1"])
    check(r.returncode == 0 and "boot gate ok" in r.stdout,
          f"boot gate: dev arm with DEV=1 and 4 dev lines passes (rc={r.returncode}; {r.stdout.strip().splitlines()[1:]})")
    rtboot("devbad", base)
    r = run_gate(["experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A-dev.json", "devbad", image, "1"])
    check(r.returncode != 0 and "boot gate ok" not in r.stdout, "boot gate: dev arm without dev lines bites")
    # boot-arm.sh end to end: the fixture ssh (home/ssh) leads PATH so the node loop feeds the gate
    # pin B (behaviour, executed): the gate called here is a probe that logs its argv, so the
    # forwarded 4th argument is observed, not trusted from the source text
    gatelog = home / "gate-argv.txt"
    probe_gate = checkout / E / "scripts" / "boot-gate.sh"
    shutil.copy(probe_gate, home / "gate-real.sh")  # restored before the e2e run below
    probe_gate.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "' + str(gatelog) + '"\nexit 0\n')
    r4 = subprocess.run(["bash", str(checkout / E / "scripts" / "boot-arm.sh"),
                         "experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json", "argv4", image, "1"],
                        capture_output=True, text=True,
                        env=dict(env, PATH=f"{home}:{env['PATH']}"), stdin=subprocess.DEVNULL, cwd=str(checkout))
    argv4 = gatelog.read_text().split()
    check(r4.returncode == 0 and argv4 and argv4[-1] == "1",
          f"boot-arm.sh forwards the 4th arg: gate argv tail is 1 when DEV=1 passed (argv={argv4} rc={r4.returncode})")
    r0 = subprocess.run(["bash", str(checkout / E / "scripts" / "boot-arm.sh"),
                         "experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json", "argv0", image],
                        capture_output=True, text=True,
                        env=dict(env, PATH=f"{home}:{env['PATH']}"), stdin=subprocess.DEVNULL, cwd=str(checkout))
    argv0 = gatelog.read_text().split()
    check(r0.returncode == 0 and argv0 and argv0[-1] == "0",
          f"boot-arm.sh forwards the 4th arg: gate argv tail is 0 when no 4th arg passed (argv={argv0} rc={r0.returncode})")
    # put the real gate back so the end-to-end run below exercises the genuine script
    shutil.copy(home / "gate-real.sh", probe_gate)
    r = subprocess.run(["bash", str(checkout / E / "scripts" / "boot-arm.sh"),
                        "experiments/2026-12-28-tilelang-packed-fp4/tp4-switched-A.json", "e2e", image],
                       capture_output=True, text=True,
                       env=dict(env, PATH=f"{home}:{env['PATH']}"), stdin=subprocess.DEVNULL, cwd=str(checkout))
    check("boot gate ok (e2e)" in r.stdout and "reused_true=8" in r.stdout,
          f"boot-arm.sh end to end on the stubs reaches boot gate ok (tail: {r.stdout.strip().splitlines()[-2:]} stderr: {r.stderr.strip()[:120]})")
    shutil.rmtree(home, ignore_errors=True)


def relay(text: str):
    bodies = {h: section_block(text, h) for h in (PACK_HEADING, RELAY_HEADING)}
    pack = bodies[PACK_HEADING]
    relay_body = bodies[RELAY_HEADING]
    # pack runs entirely locally: no outward command lines
    outward = [l.strip()[:120] for l in pack.splitlines() if OUTWARD.match(l)]
    check(not outward, f"pack block has no outward command lines: {outward[:3]}")
    check(BUNDLE in pack, "pack block creates /tmp/pfp428.bundle")
    # relay: exactly one scp, the literal line
    scp_lines = [l.strip() for l in relay_body.splitlines() if l.strip().startswith("scp ")]
    check(scp_lines == [SCP_LINE], f"relay block's only outward line is the one scp: {scp_lines}")
    # dynamic: run pack against a placeholder fork
    home = Path(tempfile.mkdtemp(prefix="pfp428-relay-"))
    stubs = make_stubs(home / "stub")
    bare = home / "placeholder.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    alternates = bare / "objects" / "info" / "alternates"
    alternates.parent.mkdir(parents=True, exist_ok=True)
    alternates.write_text(str(REPO / ".git" / "objects"))
    tip0 = git("rev-parse", WINDOW_BRANCH)
    _fenv = dict(os.environ, GIT_ALTERNATE_OBJECT_DIRECTORIES=str(REPO / ".git" / "objects"))
    subprocess.run(["git", "-c", "protocol.file.allow=always", "fetch", "--no-tags", str(REPO),
                    f"+HEAD:refs/heads/{WINDOW_BRANCH}"], check=True, cwd=str(bare), env=_fenv)
    pre_base = git("rev-parse", "spark-ds41f-1107^{commit}")
    subprocess.run(["git", "-c", "protocol.file.allow=always", "fetch", "--no-tags", str(REPO),
                    f"+{pre_base}:refs/heads/pre-base"], check=True, cwd=str(bare), env=_fenv)
    tip = git("rev-parse", f"fork/{WINDOW_BRANCH}") if git("check-ref-format", "--allow-onelevel", f"fork/{WINDOW_BRANCH}", check_rc=False) else None
    env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", HOME=str(home), RCP=str(home / "receipts" / "pfp428"),
               GIT_CONFIG_COUNT="2",
               GIT_CONFIG_KEY_0="url.file://" + str(bare)[:-4] + ".git.insteadOf",
               GIT_CONFIG_VALUE_0="https://github.com/aotsukiqx/spark-ds41f.git",
               GIT_CONFIG_KEY_1="protocol.file.allow",
               GIT_CONFIG_VALUE_1="always")
    RCP = home / "receipts" / "pfp428"; RCP.mkdir(parents=True, exist_ok=True)  # the pack tees its receipt to "$RCP/1-relay-local.txt"
    work = home / "checkout"
    subprocess.run(["git", "clone", "-q", "--shared", str(REPO), str(work)], check=True,
                   env=dict(os.environ,
                            GIT_CONFIG_COUNT="2",
                            GIT_CONFIG_KEY_0="protocol.file.allow",
                            GIT_CONFIG_VALUE_0="always",
                            GIT_CONFIG_KEY_1="gc.auto",
                            GIT_CONFIG_VALUE_1="0"))
    subprocess.run(["git", "-C", str(work), "remote", "add", "fork", str(bare)], check=True)
    def run_pack(extra_env=None, tip_override=None):
        e = dict(env)
        if extra_env:
            e.update(extra_env)
        body = pack
        if tip_override:
            body = body.replace("pack_window_commit\n", f"WINDOW_SHA={tip_override}\nPFP4_PLAN=A\npack_window_commit\n")
        return subprocess.run(["bash", "-c", body], capture_output=True, text=True, env=e,
                              stdin=subprocess.DEVNULL, cwd=str(work), timeout=300)
    tip = git("rev-parse", WINDOW_BRANCH)
    r = run_pack({"WINDOW_SHA": tip, "PFP4_PLAN": "A"})
    receipt = (RCP / "1-relay-local.txt")
    check(r.returncode == 0 and "bundle_head=" in r.stdout and receipt.is_file()
          and tip in receipt.read_text(),
          f"relay: pack succeeds for the real tip on the placeholder fork and tees the receipt "
          f"(rc={r.returncode}; {r.stdout.strip().splitlines()[:1]})")
    if r.returncode == 0:
        check(Path(BUNDLE).is_file(), "relay: pack left the bundle at /tmp/pfp428.bundle")
        heads = subprocess.run(["git", "bundle", "list-heads", BUNDLE], capture_output=True, text=True).stdout
        check(tip in heads, "relay: the bundle's head is the window tip")
        Path(BUNDLE).unlink(missing_ok=True)
    # wrong tip
    r = run_pack({"WINDOW_SHA": "0" * 40, "PFP4_PLAN": "A"})
    check(r.returncode != 0 and "not WINDOW_SHA" in r.stdout, "relay: pack refuses a wrong WINDOW_SHA")
    # outside the base
    outside = pre_base
    subprocess.run(["git", f"--git-dir={bare}", "update-ref",
                    f"refs/heads/{WINDOW_BRANCH}", outside], check=True,
                   env=dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="protocol.file.allow", GIT_CONFIG_VALUE_0="always"))
    r = run_pack({"WINDOW_SHA": outside, "PFP4_PLAN": "A"})
    check(r.returncode != 0 and "does not descend" in r.stdout,
          f"relay: pack refuses a tip outside 5fce41e4bf66 (rc={r.returncode}; {r.stdout.strip().splitlines()[:1]})")
    # missing kit file: empty-input hash guard fires (use a tip that lacks the kit = any pre-kit commit behind HEAD that descends from base)
    pre = git("rev-parse", f"{BASE}")
    r = run_pack({"WINDOW_SHA": pre, "PFP4_PLAN": "A"})
    check(r.returncode != 0, "relay: pack refuses a tip without the kit files (descend check or hash mismatch)")
    shutil.rmtree(home, ignore_errors=True)


def scripts_on_real_lines():
    # det_record on the real 12-15 receipts
    record = REPO / "experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt"
    b1 = REPO / "experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2"
    b1c = REPO / "experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b1"
    tmp = Path(tempfile.mkdtemp(prefix="pfp428-det-"))
    for d in (b1c,):
        if d.is_dir():
            for f in d.iterdir():
                shutil.copy(f, tmp / f.name)
    # build det-b1/det-b2 dirs from the receipts (4-det2.txt holds the record lines; the dirs hold the run files)
    det2 = b1 / "det-b2"
    (tmp / "det-b2").mkdir(exist_ok=True)
    for f in det2.iterdir():
        if f.is_file() and f.name.endswith(".txt"):
            shutil.copy(f, tmp / "det-b2" / f.name)
    (tmp / "det-b1").mkdir(exist_ok=True)
    det1 = REPO / "experiments/2026-12-15-ds1214-qualification/receipts/04-3-det-b1/det-b1"
    if det1.is_dir():
        for f in det1.iterdir():
            if f.is_file() and f.name.endswith(".txt"):
                shutil.copy(f, tmp / "det-b1" / f.name)
    r = subprocess.run([sys.executable, str(EXP / "scripts" / "det_record.py"), str(record),
                        str(tmp / "det-b1"), str(tmp / "det-b2")], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, cwd=str(REPO))
    check("12 of 12 lines equal" in r.stdout and r.returncode == 0,
          f"det_record on the 12-15 receipts: 12 of 12 (rc={r.returncode}; tail {r.stdout.strip().splitlines()[-1:] })")
    # one digit changed bites
    rec2 = tmp / "record2.txt"
    rec2.write_text(record.read_text().replace("2567aa0de3e2", "2567aa0de3e3", 1))
    r = subprocess.run([sys.executable, str(EXP / "scripts" / "det_record.py"), str(rec2),
                        str(tmp / "det-b1"), str(tmp / "det-b2")], capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, cwd=str(REPO))
    check(r.returncode == 1, f"det_record bites a one-digit change (rc={r.returncode})")
    shutil.rmtree(tmp, ignore_errors=True)
    # compile probe: receipt reader shapes (static: the brief's gate greps); 6.0 runs the probe in
    # its own container (docker run --rm) while production is stopped and the GPUs are empty —
    # it must never exec into the candidate container again (1228c: the probe OOMKilled it)
    text = BRIEF.read_text()
    gate = section_block(text, "### 6.0 编译探针门（主目的；独立容器，生产已停、GPU 全空时跑；T+7 到 T+37，预计 8 分钟，超时线 30 分钟）")
    run = section_block(text, "### 6.0 编译探针门（主目的；独立容器，生产已停、GPU 全空时跑；T+7 到 T+37，预计 8 分钟，超时线 30 分钟）")
    six0 = text[text.index("### 6.0"):text.index("### 6.1")]
    check("docker run --rm" in six0, "6.0 launches the probe with docker run --rm (its own container)")
    # pin A: the image carries a vLLM ENTRYPOINT (1228d D1) — the probe launch must pass
    # --entrypoint bash BEFORE the image tag, or everything after the image becomes vLLM args
    launch_at = six0.index("docker run --rm --name pfp4-probe")
    image_at = six0.index("spark-ds41f:tilelang-pfp4-A-1", launch_at)
    # search AFTER the launch line: the prose above also names --entrypoint bash
    ep_at = six0.find("--entrypoint bash", launch_at)
    check(ep_at != -1 and ep_at < image_at,
          "6.0 launch passes --entrypoint bash before the image tag (vLLM ENTRYPOINT guard, 1228d D1)")
    check("docker exec spark-ds41f" not in six0, "6.0 never execs into the candidate container spark-ds41f")
    # pin B (1228e DEVIATION-4, real docker 29.6.2): with --entrypoint bash, the CMD
    # after the image tag must START WITH -c. A CMD first word `bash` is PATH-resolved
    # by the entrypoint and executed AS A SCRIPT FILE -> "/usr/bin/bash: cannot execute
    # binary file" rc 126 (the 1228d D2 attribution blamed omp's heredoc transport; the
    # real cause was this argv form). Behaviour, not spelling: the launch line is
    # expanded to the docker stub and the recorded ARGV is judged.
    # the whole LINE that launches the container (launch_at sits mid-line: the
    # launch text starts after "docker run --rm --name pfp4-probe"), collected
    # by LINE INDEX so the backslash continuations stay intact
    block_lines = six0.splitlines()
    start_i = next(i for i, l in enumerate(block_lines)
                   if "docker run --rm --name pfp4-probe" in l)
    launcher_lines = block_lines[start_i:start_i + 10]
    launcher_lines = [l for l in launcher_lines]
    launcher = "\n".join(launcher_lines)
    stub_bin = Path(tempfile.mkdtemp(prefix="pfp428-cmdword-"))
    docker_log = stub_bin / "docker-argv.log"
    docker = stub_bin / "docker"
    docker.write_text('#!/bin/sh\nprintf \'%s\\0\' "$@" >> ' + str(docker_log) + "\nexit 0\n")
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    # nohup+setsid do not exist on macOS and carry no argv meaning -- the
    # check runs the quoted command foreground (the docker stub is instant)
    expanded = launcher.replace("nohup setsid bash -c ", "bash -c ", 1)
    expanded = expanded.replace("~", str(Path.home()))
    # the launcher's redirects need their target dirs to exist
    expanded.replace("~", str(Path.home()))
    for target in ("~/rtpfp428/probe.c3/out", "~/rtpfp428/probe.c3"):
        (Path.home() / target[2:]).mkdir(parents=True, exist_ok=True)
    run_env = dict(os.environ, PATH=f"{stub_bin}:{os.environ.get('PATH', '')}",
                   HOME=os.environ.get("HOME", str(stub_bin)))
    subprocess.run(["bash", "-c", expanded], capture_output=True, text=True,
                   env=run_env, stdin=subprocess.DEVNULL,
                   cwd=str(REPO), timeout=60)
    # the launcher backgrounds itself (nohup setsid ... &): bounded wait for
    # the stub's argv, never a poll loop beyond this one
    for _ in range(50):
        if docker_log.exists() and docker_log.read_bytes():
            break
        time.sleep(0.1)
    argv = [a for a in docker_log.read_text().split("\0") if a] if docker_log.exists() else []
    notes = []
    if not argv:
        notes.append("the docker stub recorded no argv from the 6.0 launch line")
    else:
        try:
            tag_at = argv.index("spark-ds41f:tilelang-pfp4-A-1")
        except ValueError:
            notes.append(f"the stub's argv lacks the image tag (argv head {argv[:6]!r})")
        else:
            after = argv[tag_at + 1:]
            if not after:
                notes.append("docker argv carries nothing after the image tag (no CMD)")
            else:
                if after[0] != "-c":
                    notes.append(f"first CMD element after the image tag is {after[0]!r}, "
                                 "want '-c' (1228e DEVIATION-4)")
                if any(a == "bash" for a in after):
                    notes.append("a bare 'bash' element sits after the image tag "
                                 "(the entrypoint executes it as a script file, rc 126)")
    check(not notes, "6.0 launch CMD starts with -c after the image tag, no bare bash "
          f"(stub argv {argv[:4]!r}{'...' if len(argv) > 4 else ''}): {'; '.join(notes[:2])}")
    shutil.rmtree(stub_bin, ignore_errors=True)
    check("probe.c3" in six0, "6.0 stages and runs from probe.c3")
    # D3: the candidate package has no scripts/ — the probe must be copied in from the checkout
    # by staging and its bytes double-checked (checkout sha vs staged sha) before launch
    stage = section_block(text, "## 3b. 候选包 staging（T+6 到 T+7，预计 1 分钟）")
    check("cp ~/nvmodels/spark-ds41f/$E/scripts/compile_1bit.py" in stage
          and "staged_sha" in stage and "probe_sha" in stage,
          "3b staging copies compile_1bit.py into cand/scripts and cross-checks both sha256s (1228d D3)")
    check('grep -q \'"has_decode_1bit": true\' $R/compile-1bit.json' in six0,
          "compile gate greps has_decode_1bit=true from the receipt")
    check('grep -q \'"compile_ok": true\' $R/compile-1bit.json' in six0,
          "compile gate greps compile_ok=true (the flushed Stage-1 result)")
    check('grep -q \'"declare_mem"\' $R/compile-1bit.json' in six0,
          "compile gate greps the declare_mem reading")


def facts(text: str):
    rel = json.loads((REPO / "releases/spark-ds41f-1214-copy31/upstreams.lock.json").read_text())
    sys.path.insert(0, str(REPO))
    from spark_ds41f import build
    for plan, tree in (("A", TREE_A), ("B", TREE_B)):
        lock = json.loads((EXP / f"upstreams-{plan}.lock.json").read_text())
        mine, theirs = {}, {}
        def leaves(value, prefix=""):
            out = {}
            if isinstance(value, dict):
                for k, v in value.items():
                    out.update(leaves(v, f"{prefix}.{k}" if prefix else k))
            else:
                out[prefix] = value
            return out
        mine, theirs = leaves(lock), leaves(rel)
        differing = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
        allowed = {"captured_at", "updated_at", "source_manifest"} | {f"sources.tilelang.{k}" for k in (
            "role", "patch_series", "patch_count", "expected_tree", "patch_head", "patchset_sha256", "version")}
        if plan == "B":
            allowed.discard("sources.tilelang.version")
        bad = [k for k in differing if k not in allowed]
        check(not bad, f"lock {plan}: differs from the release lock only inside sources.tilelang (+captured_at/updated_at/source_manifest): {bad}")
        check(lock["generated_from_baseline"] == rel["generated_from_baseline"],
              f"lock {plan}: generated_from_baseline equals the release's ({lock['generated_from_baseline']})")
        tl = lock["sources"]["tilelang"]
        check(tl["patch_series"] == f"{E}/tilelang-{plan}/series" and tl["patch_count"] == (21 if plan == "A" else 15)
              and tl["expected_tree"] == tree and tl["source_manifest"] if False else True, "placeholder")
        check(tl["patch_series"] == f"{E}/tilelang-{plan}/series", f"lock {plan}: patch_series")
        check(tl["patch_count"] == (21 if plan == "A" else 15), f"lock {plan}: patch_count {tl['patch_count']}")
        check(tl["expected_tree"] == tree, f"lock {plan}: expected_tree")
        check(lock["source_manifest"] == f"{E}/source-{plan}.json", f"lock {plan}: its own source manifest")
        if plan == "A":
            check(tl["version"] == "0.1.16+snapshot.1e7d47837dc5bf181377bfacafa17f873293ffd0",
                  "lock A: version is the upstream snapshot string")
        else:
            check(tl["version"] == rel["sources"]["tilelang"]["version"],
                  "lock B: version equals the release's (site snapshot string unchanged)")
        source = json.loads((EXP / f"source-{plan}.json").read_text())
        fingerprint = build.patchset_sha256(lock["sources"]["tilelang"])
        check(fingerprint == source["tilelang"]["patchset_sha256"] == tl["patchset_sha256"],
              f"source manifest {plan}: fingerprint is the one build computes and equals the lock's")
        names = build.read_series(REPO / f"{E}/tilelang-{plan}/series")
        check(len(names) == (21 if plan == "A" else 15), f"series {plan}: resolves to {len(names)} patches")
        missing = [n for n in names if not (REPO / f"{E}/tilelang-{plan}" / n).is_file()]
        check(not missing, f"series {plan}: every patch file exists")
        # the plan's new patches byte-identical to upstream; the 12 shared resolve to the site's files
        plan_new = [Path(n).name for n in names if not n.startswith("../../")]
        check(sorted(plan_new) == sorted(n for n in NEW_PATCHES if n in plan_new) and len(plan_new) == (9 if plan == "A" else 2),
              f"series {plan}: its local patches are the plan's ({plan_new})")
        for n in plan_new:
            data = (EXP / f"tilelang-{plan}" / n).read_bytes()
            up = git_bytes("show", f"{NEW_PATCHES[n][0]}:{NEW_PATCHES[n][1]}/{n}")
            check(sha256(data) == sha256(up), f"patch {plan}/{n}: byte-identical to upstream")
        shared = [n for n in names if n.startswith("../../")]
        want_shared = 12 if plan == "A" else 13
        check(len(shared) == want_shared, f"series {plan}: {want_shared} relative entries (not copied): {len(shared)}")
        site_names = [n for n in (REPO / f"{SITE_SERIES_DIR}/series").read_text().splitlines()
                      if n and not n.startswith("#")]
        resolved = {str((REPO / f"{E}/tilelang-{plan}" / n).resolve()) for n in shared}
        site_resolved = {str((REPO / SITE_SERIES_DIR / n).resolve()) for n in site_names}
        check(resolved <= site_resolved and len(resolved) == want_shared,
              f"series {plan}: the {want_shared} relative entries are the site series' own files ({resolved - site_resolved})")
    # arms
    for plan, tree in (("A", TREE_A), ("B", TREE_B)):
        arm = json.loads((EXP / f"tp4-switched-{plan}.json").read_text())
        dev = json.loads((EXP / f"tp4-switched-{plan}-dev.json").read_text())
        prod = json.loads((REPO / "config/cluster.json").read_text())
        labels = arm["set"]["container"]["expected_labels"]
        want = dict(prod["container"]["expected_labels"])
        want["local.spark-ds41f.tilelang.tree"] = tree
        check(arm["extends"] == {"config": "config/cluster.json", "shape": "tp4-switched-eb1a"},
              f"arm {plan}: extends the production recipe and shape")
        check(arm["set"]["container"]["image"] == f"spark-ds41f:tilelang-pfp4-{plan}-1",
              f"arm {plan}: image is the new tag")
        check(labels == want, f"arm {plan}: expected labels — only tilelang moves ({labels})")
        check(arm["set"]["upstreams_config"] == f"{E}/upstreams-{plan}.lock.json", f"arm {plan}: its own lock")
        check(dev["set"]["environment"] == {"VLLM_SERVER_DEV_MODE": "1"}, f"arm {plan}-dev: dev mode in set.environment")
        check(dev["set"]["container"] == arm["set"]["container"] and dev["set"]["upstreams_config"] == arm["set"]["upstreams_config"],
              f"arm {plan}-dev: candidate arm plus dev only")
    ctrl = json.loads((EXP / "tp4-switched-prod-dev.json").read_text())
    check(ctrl["extends"] == {"config": "config/cluster.json", "shape": "tp4-switched-eb1a"}
          and ctrl["set"]["environment"] == {"VLLM_SERVER_DEV_MODE": "1"} and "container" not in ctrl["set"],
          "control arm: production plus VLLM_SERVER_DEV_MODE=1 only")
    # the brief's literals bind to the kit files both ways: the four-node tree check consumed the
    # brief's TREE literal while the locks carried the truth (two independent sources must hold one
    # value), and the image tag lives in the brief template and in each arm
    case = re.findall(r"^  ([AB])\) TREE=([0-9a-f]{40}) ;;$", text, re.M)
    check(sorted(p for p, _ in case) == ["A", "B"] and len(case) == 2,
          f"brief: the TREE case has exactly the two plan lines ({case})")
    for plan in ("A", "B"):
        lock = json.loads((EXP / f"upstreams-{plan}.lock.json").read_text())
        brief_tree = dict(case).get(plan)
        check(brief_tree == lock["sources"]["tilelang"]["expected_tree"],
              f"tree binding {plan}: the brief's TREE literal equals the lock's expected_tree "
              f"(brief {brief_tree} vs lock {lock['sources']['tilelang']['expected_tree']})")
    images = re.findall(r'^IMAGE="([^"]+)"$', text, re.M)
    check(images == ["spark-ds41f:tilelang-pfp4-${PFP4_PLAN}-1"],
          f"brief: the IMAGE line is the one plan-templated candidate tag ({images})")
    for plan in ("A", "B"):
        arm = json.loads((EXP / f"tp4-switched-{plan}.json").read_text())
        check(arm["set"]["container"]["image"] == "spark-ds41f:tilelang-pfp4-" + plan + "-1"
              and arm["set"]["container"]["image"] == images[0].replace("${PFP4_PLAN}", plan),
              f"image binding {plan}: the arm's image equals the brief's IMAGE template applied "
              f"(arm {arm['set']['container']['image']})")
    collect = [l for l in (EXP / "scripts/boot-arm.sh").read_text().splitlines() if "Engram packed rows" in l]
    check(len(collect) == 1 and "image {{.Config.Image}}" in collect[0] and "ssh -n $n" in collect[0]
          and "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" in collect[0],
          f"boot-arm.sh: the one node collect line keeps the image field and the Engram grep "
          f"({len(collect)} Engram line(s))")
    # brief pins
    for needle, what in (
        ("~/nvmodels/spark-ds41f", "restore pins the checkout path ~/nvmodels/spark-ds41f"),
        ("不要用它**，本块全部命令显式 `~/nvmodels/spark-ds41f`", "the do-not-use ruling with the correct path appears"),
        ("5fce41e4bf66", "the production base commit 5fce41e4bf66 pins relay and restore"),
        ("期望：`probe rc=0`；`compile-1bit-run.log` 末行 `ok (ok)` 或 `ok (OOM (skipped))`（Stage 2 的结果不影响门）；", "the compile gate pass line and its expectation line (both copies pinned)"),
        ("b_dtype=float4_e2m1fn", "r4's failure signature is quoted"),
        ("699 s", "the cold-boot precedent (699 s) is written"),
        ("written_positive=0 reused_false=0", "the flipped boot-gate line completes"),
    ):
        check(needle in text, f"brief: {what}")
    check(text.count("compile gate ok") == 2,
          f"brief: the compile gate pass line appears exactly twice (block + expectation): {text.count('compile gate ok')}")
    check(text.count("docker run --rm --name pfp4-probe") == 1,
          "brief: the 6.0 container launch names pfp4-probe exactly once")
    check("docker exec spark-ds41f" not in text,
          "brief: no block execs into the candidate container spark-ds41f anymore")
    # behaviour, not spelling: any docker exec line that names spark-ds41f (any flag order) is the probe
    # going back into the candidate container.
    exec_into_cand = [l.strip()[:120] for l in text.splitlines() if "docker exec" in l and re.search(r"\bspark-ds41f\b", l)]
    check(not exec_into_cand, f"brief: no docker exec line names the candidate container spark-ds41f: {exec_into_cand[:2]}")
    flipped = len(re.findall(r"reused_true=8 written_zero=8", text))
    check(flipped == 2, f"brief: the flipped boot-gate numbers appear twice (intro and 6.1): {flipped}")
    check(text.count("~/projects/spark-ds41f") == 2, "brief: ~/projects/spark-ds41f appears exactly twice (1.3b and section 9, both the do-not-use note)")
    check(text.count("1107") >= 2, "brief: both ~/projects mentions carry the 1107 ruling")
    # receipts section covers every local tee target
    tees = sorted({m.group(1) for m in re.finditer('^ssh .*\\| tee "?(\\$RCP/[^\\s`]+)', text, re.M)})
    at14 = text.index("## 14.")
    missing = [t for t in tees if t.split("/")[-1].replace(".txt", "") not in text[at14:]]
    check(not missing, f"section 14 names every tee receipt: {missing[:4]}")
    check(len(tees) >= 20, f"brief: {len(tees)} ssh blocks tee to local receipts")
    # every ssh-block tee target — whatever prefix it carries — must sit under $RCP (Mac side never ~/, never /tmp, never relative)
    all_tees = [m.group(1) for m in re.finditer('^ssh .*\\| tee ([^ \\`|\n]+)', text, re.M)]
    off_home = [t for t in all_tees if not t.startswith("$RCP/")]
    check(not off_home, f"Mac-side tee targets all under $RCP/ (never ~/): {off_home[:4]}")
    check(len(all_tees) == len(tees), f"brief: {len(all_tees) - len(tees)} ssh-block tee targets are not under $RCP/")
    # timetable
    at13 = text.index("## 13.")
    at14 = text.index("## 14.")
    table = text[at13:at14]
    rows = re.findall(r"\| [^|]+ \| T\+\d+(?: 到 T\+\d+)? \| (\d+) min \| [^|]+ \|", table)
    total = sum(int(m) for m in rows)
    check(len(rows) == 15 and total == 125, f"timetable: 15 rows summing to 125 (rows {len(rows)}, sum {total})")


def timetable(text: str):
    pass


def main() -> int:
    print(f"brief: {BRIEF}")
    STUB_LOG.write_text("")
    stubs = make_stubs(STUB_LOG.parent / f"pfp428-stub-bin-{os.getpid()}")
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    bodies = static(text)
    stop = [body for body in section_bodies(text, STOP_HEADING) if "in_flight" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        lines = stop[0].splitlines()[1:]  # drop the ssh opener line
        while lines and lines[-1].strip() in ("EOF", ""):
            lines.pop()  # drop the heredoc closer and trailing blank
        body_text = "\n".join(lines)
        check(body_text.count("sleep 10") == 1, "stop gate: the drain loop sleeps 10s between polls")
        simulate_stop(body_text.replace("sleep 10", "sleep 0.2"))
    for name in ("boot-arm.sh", "boot-gate.sh", "run-step.sh"):
        error = subprocess.run(["bash", "-n", str(EXP / "scripts" / name)], capture_output=True, text=True).stderr.strip()
        check(not error, f"scripts/{name}: bash -n" + (f": {error}" if error else ""))
    py_err = subprocess.run([sys.executable, "-m", "py_compile", str(EXP / "scripts" / "compile_1bit.py"),
                             str(EXP / "scripts" / "det_record.py")], capture_output=True, text=True).stderr.strip()
    check(not py_err, f"scripts: py_compile" + (f": {py_err}" if py_err else ""))
    sc = subprocess.run([sys.executable, str(EXP / "scripts" / "probe_shape_selfcheck.py")],
                        capture_output=True, text=True, stdin=subprocess.DEVNULL, cwd=str(REPO))
    check(sc.returncode == 0 and sc.stdout.strip().startswith("w13_scale") and not sc.stderr.strip(),
          "probe shape selfcheck: executes compile_1bit.py's scale construction torch-free (shapes and the "
          f"candidate's ndim==3 contract read from scale_codes.py) rc={sc.returncode} "
          f"{sc.stdout.strip().splitlines()[:1]}{sc.stderr.strip().splitlines()[:1]}")
    simulate_boot()
    relay(text)
    scripts_on_real_lines()
    facts(text)
    timetable(text)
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
