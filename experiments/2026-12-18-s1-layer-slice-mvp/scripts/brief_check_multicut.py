#!/usr/bin/env python3
"""Offline check of experiments/2026-12-18-s1-layer-slice-mvp/window-brief-multicut.md.

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check_multicut.py [BRIEF]

Nothing here reaches a node: ssh/scp/sftp/rsync refusing stubs are first on PATH
and every refusal is counted. Checks:
1. Every ```sh block and heredoc body passes bash -n; every PY heredoc compiles; every
   stdin-reading command line ends with </dev/null; no unreplaced placeholder.
2. Three boot-arm-multicut.sh lines (controlA/cutsN2/cutsN4), three driver lines, one
   multicut report line, zero sudo lines, three whitelisted --apply lines; content
   needles (arms, cuts env, control wall hook env, report PASS, e1_skipped, forensics
   before section 6, restore cache cleanup ordering, 5.2/5.3 container rm before boot,
   direct /v1/models root check, all tee targets listed in section 12).
3. Twenty-three fixed sha256 pins in pack_window_commit equal the files' sha256.
4. Stop gate body (section 2.3) simulated with HOME redirected and fake docker/curl/
   ssh/spark: drained -> stops; busy -> aborts; partial -> aborts; stopped -> skips.
5. boot-gate-multicut.sh on synthetic controlprobe/cutsN2/cutsN4 facts and mutations
   (Engram reused=False, wrong image, missing dev, wrong threshold, wrong weave env,
   wrong cuts env, wrong wall env, wrong probe env, wrong binds, wrong probe sources,
   missing weave log, not running).
6. weave_multicut_report.py on synthetic PASS data, greedy response diff mutation,
   missing decode substep mutation, missing control wall mutation.
7. Facts: lock patched to 750 patches / new head+tree, source matches, series ends
   with 0884, 0883 patch unchanged, 0884 carries the cuts env/save-restore symbols
   and tests, screen copies match the locked canonical tree if prepared, five new
   arms doctor offline rc=0 with zero refused stub calls if config exists, timetable
   row sum 61 and branch totals 53 normal / 51 failure.
8. Bite: mutating the brief (removing the N=4 driver section) makes the structural
   validation fail; mutating the report's greedy response makes the report fail.
Exit 0 when every check holds.
"""
import ast
import hashlib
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
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief-multicut.md"
REPO = HERE.parents[2]
NAME = "2026-12-18-s1-layer-slice-mvp"
PACK_BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="s1-mc-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
STDIN_READERS = re.compile(
    r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash \$S/|curl -sf)"
)
HASHED = {
    "LOCK": "upstreams.lock.json",
    "SRC": "source.json",
    "SERIES": "vllm/series",
    "PATCH3": "vllm/0883-prefill-layer-weave-cut20.patch",
    "PATCH4": "vllm/0884-prefill-layer-weave-cuts.patch",
    "DRIVER": "scripts/weave_probe_driver.py",
    "REPORT": "scripts/weave_multicut_report.py",
    "BOOT": "scripts/boot-arm-multicut.sh",
    "GATE": "scripts/boot-gate-multicut.sh",
    "CTRLP": "tp4-switched-control-probe-dev.json",
    "N2": "tp4-switched-s1-weave-cuts-n2-dev.json",
    "N4": "tp4-switched-s1-weave-cuts-n4-dev.json",
    "N6": "tp4-switched-s1-weave-cuts-n6-dev.json",
    "N8": "tp4-switched-s1-weave-cuts-n8-dev.json",
    "PROBE_MODEL": "probe_screen/model.py",
    "PROBE_RUNNER": "probe_screen/model_runner.py",
    "PROBE_PREFILL": "probe_screen/prefill_weave.py",
    "PROBE_CORE": "probe_screen/core.py",
    "PROBE_WEAVE": "probe_screen/weave_probe.py",
    "SCREEN_MODEL": "screen/model.py",
    "SCREEN_RUNNER": "screen/model_runner.py",
    "SCREEN_PREFILL": "screen/prefill_weave.py",
    "SCREEN_SCHED": "screen/scheduler.py",
}


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def make_stubs() -> None:
    STUB_DIR.mkdir(parents=True, exist_ok=True)
    STUB_LOG.write_text("")
    for name in STUBS:
        path = STUB_DIR / name
        path.write_text(
            f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n'
        )
        path.chmod(0o755)


def run(cmd, *, env=None, input_text=None, cwd=None):
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        cwd=cwd,
        timeout=180,
        env=env,
        stdin=subprocess.DEVNULL if input_text is None else None,
    )


def section_block(text: str, heading: str):
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    match = re.search(r"```sh\n(.*?)\n```", rest[: following.start()] if following else rest, re.S)
    return match.group(1) if match else None


def _structural_errors(text: str) -> list[str]:
    errors: list[str] = []
    if "@@" in text or "__H_" in text:
        errors.append("unreplaced placeholder remains")
    boots = [
        line for line in text.splitlines()
        if line.strip().startswith("bash ") and "scripts/boot-arm-multicut.sh" in line
    ]
    if len(boots) != 3 or not all("</dev/null" in line for line in boots):
        errors.append(f"expected 3 boot-arm-multicut.sh command lines, got {len(boots)}")
    boot_text = "\n".join(boots)
    for label in ("controlA", "cutsN2", "cutsN4"):
        if not re.search(rf"\b{label}\b", boot_text):
            errors.append(f"missing boot label {label}")
    for arm in (
        "tp4-switched-control-probe-dev.json",
        "tp4-switched-s1-weave-cuts-n2-dev.json",
        "tp4-switched-s1-weave-cuts-n4-dev.json",
    ):
        if arm not in boot_text:
            errors.append(f"boot block missing arm {arm}")
    if "cuts-n4" not in text or "5-3-cuts-n4-driver" not in text:
        errors.append("N=4 boot/driver section missing")
    if not re.search(r"probe 6,11,15\s*</dev/null", text):
        errors.append("N=4 boot line missing CUTS 6,11,15")
    if not re.search(r"probe 11\s*</dev/null", text):
        errors.append("N=2 boot line missing CUTS 11")
    return errors


def structural(text: str) -> None:
    errors = _structural_errors(text)
    check(not errors, "structural content checks" + (f"; errors: {errors[:4]}" if errors else ""))
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    print(f"{len(blocks)} sh blocks")
    lines = []
    for index, block in enumerate(blocks, 1):
        lines += block.splitlines()
        error = run(["bash", "-n"], input_text=block + "\n").stderr.strip()
        check(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            error = run(["bash", "-n"], input_text=body + "\n").stderr.strip()
            check(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = run(
                    [sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"],
                    input_text=inner.group(1) + "\n",
                ).stderr.strip()
                check(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    readers = [
        line for line in lines
        if STDIN_READERS.search(line) and not line.lstrip().startswith("#") and "<<'" not in line
    ]
    naked = [line for line in readers if "</dev/null" not in line]
    check(not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null" + (f"; naked: {naked[:3]}" if naked else ""))
    drivers = [line for line in lines if "scripts/weave_probe_driver.py" in line and line.strip().startswith("python3")]
    check(len(drivers) == 3, f"3 weave_probe_driver.py commands (got {len(drivers)})")
    reports = [line for line in lines if "scripts/weave_multicut_report.py" in line and line.strip().startswith("python3")]
    check(len(reports) == 1, f"1 weave_multicut_report.py command (got {len(reports)})")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    applies = [line for line in lines if "--apply" in re.sub(r'"[^"]*"', '""', line.strip())]
    allowed_apply = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "[ -n \"$ACTIVE\" ] && ./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"start rc=$?\"",
    }
    strangers = [line for line in applies if line.strip() not in allowed_apply]
    check(len(applies) == 3 and not strangers, f"{len(applies)} --apply lines, each one of the three the brief means" + (f"; others: {strangers}" if strangers else ""))
    restore = section_block(text, "## 6. 恢复生产") or ""
    match = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF", restore, re.S)
    restore_body = match.group(1) if match else ""
    start_at = restore_body.find("cluster start --replace --apply")
    exec_at = restore_body.find("docker exec spark-ds41f rm -rf /cache/weave-probe")
    check(
        "rm -rf ~/nvmodels/spark-ds41f/cache/weave-probe" in restore_body
        and exec_at >= 0
        and 0 <= start_at < exec_at,
        "restore block cleans weave-probe: host rm, then docker exec on the restored container",
    )
    for heading in ("### 5.2 ", "### 5.3 "):
        block = section_block(text, heading) or ""
        rm_at = block.find("docker exec spark-ds41f rm -rf /cache/weave-probe")
        boot_at = block.find("boot-arm-multicut.sh")
        check(0 <= rm_at < boot_at, f"{heading.strip()} clears weave-probe in the running container before boot (待修 a)")
    pre = section_block(text, "### 1.3 只读预检") or ""
    check(
        "models_root=" in pre and 'grep -o \'"root"\'`' not in pre and "weave_dev_env_lines" in pre and "NO HOLD" in pre,
        "1.3 uses a direct /v1/models root parse (待修 c) and records env/hold facts",
    )
    for needle in (
        "SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=11",
        "SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS=6,11,15",
        "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1",
        "e3_prefill_wall",
        "weave multicut report: PASS",
        "boot-arm-multicut.sh",
        "boot-gate-multicut.sh",
        "e1_skipped",
        "failed-",
        "first-error",
        "not WINDOW_SHA",
        "cut",
        "controlA",
        "cutsN2",
        "cutsN4",
        "5-5-failed.txt",
        "no_image_built=1",
        "只有窗口能答",
    ):
        check(needle in text, f"the brief carries: {needle}")
    check(PACK_BASE in text and "not WINDOW_SHA" in text, "the brief pins base commit and bundle head check")
    six_at = text.find("## 6. 恢复生产")
    prefix = text[:six_at] if six_at >= 0 else ""
    forensics_blocks = [
        block for block in re.findall(r"```sh\n(.*?)\n```", prefix, re.S)
        if "docker cp spark-ds41f:/tmp" in block and "first-error.txt" in block
    ]
    check(bool(forensics_blocks), "failure forensics block exists before section 6")
    if forensics_blocks:
        fb = forensics_blocks[0]
        check("for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do" in fb, "forensics block loops over all four nodes")
        check(
            "docker logs spark-ds41f > ~/rt1218s1/failed-" in fb
            and ".log 2>&1" in fb,
            "forensics block writes four-node docker logs to failed-<arm>-<hostname>.log",
        )
        check("docker cp spark-ds41f:/tmp" in fb, "forensics block copies the container /tmp directory")
        check("failed-${FAIL_ARM}-first-error.txt" in fb, "forensics block writes failed-<arm>-first-error.txt")
        check(re.search(r"Traceback\|CUDA error\|Xid\|AcceleratorError\|RuntimeError: Worker", fb) is not None,
              "forensics block finds the first Traceback/CUDA/Xid/AcceleratorError/RuntimeError: Worker")
        check("first - 40" in fb and "first + 40" in fb, "forensics block extracts 40 lines before and after the first error")
    post = text[six_at:] if six_at >= 0 else ""
    check("scp" in post and "failed-" in post, "section 7 scps the failed-* logs to the Mac after restore")
    tees = sorted(set(re.findall(r"tee ~/rt1218s1/([A-Za-z0-9_.-]+)\.txt", text)))
    sec12 = text[text.find("## 12. 回执落盘"):] if "## 12. 回执落盘" in text else ""
    missing_tees = [name for name in tees if name not in sec12]
    check(not missing_tees, f"all {len(tees)} tee targets listed in section 12" + (f"; missing: {missing_tees}" if missing_tees else ""))
    for key, rel in HASHED.items():
        digest = hashlib.sha256((EXP / rel).read_bytes()).hexdigest()
        pattern = rf'\[ "\$H_{key}" = ([0-9a-f]{{64}}) \]'
        match = re.search(pattern, text)
        check(bool(match) and match.group(1) == digest, f"brief pins H_{key} = sha256({rel})")
    table = text[text.find("## 10. 时间表"):text.find("## 11. ")]
    rows = {
        section: int(minutes)
        for section, minutes in re.findall(r"^\| ([0-9.]+) \| [^|]+ \| (\d+) \|", table, re.M)
    }
    check(
        sum(rows.values()) == 61
        and rows.get("5.5") == 8
        and sum(v for k, v in rows.items() if k != "5.5") == 53
        and 53 - rows.get("5.3", 0) - rows.get("5.4", 0) + rows.get("5.5", 0) == 51,
        f"timetable rows sum 61, normal 53, failure 51: {rows}",
    )
    check(
        "正常分支" in table and "53 分钟" in table and "失败分支" in table and "51 分钟" in table
        and "表列分钟合计 61" in table and "硬线 90 分钟" in table,
        "timetable states normal 53 / failure 51 / table sum 61 / hard line 90",
    )


def simulate_stop(text: str) -> None:
    block = section_block(text, "### 2.3 在途门，然后停产")
    match = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF", block, re.S) if block else None
    if not match:
        check(False, "stop gate body found")
        return
    body = match.group(1)
    for case, env_extra, want_rc, want_text, no_stop in (
        ("drained", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "zero"}, 0, "stop rc=0", False),
        ("busy", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "busy,busy,busy"}, 2, "ABORT: in_flight=3", True),
        ("partial", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "partial"}, 2, "ABORT: in_flight=unknown", True),
        ("stopped", {"DOCKER_RUNNING": "false"}, 0, "production already stopped before 2.3", True),
    ):
        sim = Path(tempfile.mkdtemp(prefix="s1-mc-stop-"))
        home, bin_dir = sim / "home", sim / "bin"
        (home / "nvmodels/spark-ds41f/bin").mkdir(parents=True)
        bin_dir.mkdir()
        calls = sim / "spark-calls.log"
        (bin_dir / "ssh").write_text('#!/bin/sh\necho "$(echo $1) containers=0 apps=0"\nexit 0\n')
        (bin_dir / "ssh").chmod(0o755)
        (bin_dir / "docker").write_text('#!/bin/sh\ncase "$*" in\n  *State.Running*) echo "${DOCKER_RUNNING:-true}";;\n  *) exit 0;;\nesac\n')
        (bin_dir / "docker").chmod(0o755)
        (bin_dir / "nvidia-smi").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "nvidia-smi").chmod(0o755)
        (bin_dir / "sleep").write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / "sleep").chmod(0o755)
        (bin_dir / "curl").write_text('''#!/usr/bin/env python3
import os, sys
values = os.environ.get("CURL_QUEUE", "zero").split(",")
value = values[min(int(os.environ.get("CURL_POLL", "1")), len(values)) - 1]
if value == "partial":
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
elif value == "busy":
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 3.0')
    print('vllm:num_requests_waiting{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
else:
    print('vllm:num_requests_running{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
    print('vllm:num_requests_waiting{engine="0",model_name="deepseek-v4.1-flash"} 0.0')
''')
        (bin_dir / "curl").chmod(0o755)
        (home / "nvmodels/spark-ds41f/bin/spark").write_text(f'#!/bin/sh\necho "$*" >> {calls}\nexit 0\n')
        (home / "nvmodels/spark-ds41f/bin/spark").chmod(0o755)
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ['PATH']}", **env_extra)
        result = run(["bash", "-s"], input_text=body + "\n", env=env)
        out = result.stdout + result.stderr
        stopped = calls.exists() and "cluster stop" in calls.read_text()
        ok = result.returncode == want_rc and want_text in out and (not stopped if no_stop else stopped)
        check(ok, f"stop gate {case}: rc={result.returncode} ({want_rc}), marker {want_text!r}, stopped={stopped}")
        shutil.rmtree(sim)


def boot_facts(arm: str, *, mode: str, cuts: str, reused_false: bool = False,
               image_override: str | None = None, dev: str = "1", threshold: str = "16288",
               weave: str | None = None, cuts_env: str | None = None,
               probe: str | None = None, wall: str | None = None,
               binds: str | None = None, psrc: str | None = None,
               wlog: bool | None = None, running: str = "true") -> str:
    if mode == "controlprobe":
        weave = "none" if weave is None else weave
        cuts_env = "none" if cuts_env is None else cuts_env
        probe = "/cache/weave-probe" if probe is None else probe
        wall = "1" if wall is None else wall
        binds = "13" if binds is None else binds
        psrc = "5" if psrc is None else psrc
        want_wlog = False if wlog is None else wlog
    else:
        weave = "20" if weave is None else weave
        cuts_env = cuts if cuts_env is None else cuts_env
        probe = "/cache/weave-probe" if probe is None else probe
        wall = "none" if wall is None else wall
        binds = "13" if binds is None else binds
        psrc = "5" if psrc is None else psrc
        want_wlog = True if wlog is None else wlog
    lines = []
    img = image_override or "spark-ds41f:copy31-image-1"
    for n in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7"):
        lines.append(f"created 2026-12-18T00:00:00Z running {running} image {img} id sha256:{'a' * 64} profile {arm}")
        lines.append("/hub/DeepSeek-V4.1-Flash-1214")
        lines.append(f"threshold={threshold}")
        lines.append("batched=16384")
        lines.append(f"dev_mode_lines={dev}")
        lines.append("switch_lines=7")
        lines.append("tier8192=1")
        lines.append(f"weave_env={weave}")
        lines.append(f"weave_cuts={cuts_env}")
        lines.append(f"probe_env={probe}")
        lines.append(f"wall_env={wall}")
        lines.append(f"overlay_binds={binds}")
        lines.append(f"probe_sources={psrc}")
        lines.append(f"weave_log={1 if (want_wlog and n == 'spark-eb1a') else 0}")
        for _ in range(2):
            if reused_false and n == "spark-141e":
                lines.append(f"{n}: reused=False written_bytes=0 pack_s=0.1")
            else:
                lines.append(f"{n}: reused=True written_bytes=0 pack_s=0.000000")
    return "\n".join(lines) + "\n"


def simulate_boot_gate() -> None:
    gate = str(EXP / "scripts/boot-gate-multicut.sh")
    ctrl_arm = f"experiments/{NAME}/tp4-switched-control-probe-dev.json"
    n2_arm = f"experiments/{NAME}/tp4-switched-s1-weave-cuts-n2-dev.json"
    n4_arm = f"experiments/{NAME}/tp4-switched-s1-weave-cuts-n4-dev.json"
    cases = [
        ("good_controlprobe", ctrl_arm, "none", "controlprobe", boot_facts(ctrl_arm, mode="controlprobe", cuts="none"), 0, True),
        ("good_n2", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11"), 0, True),
        ("good_n4", n4_arm, "6,11,15", "probe", boot_facts(n4_arm, mode="probe", cuts="6,11,15"), 0, True),
        ("reused_false", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", reused_false=True), 3, False),
        ("wrong_image", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", image_override="spark-ds41f:s1-weave-1"), 5, False),
        ("missing_dev", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", dev="0"), 6, False),
        ("wrong_threshold", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", threshold="12288"), 8, False),
        ("wrong_weave", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", weave="none"), 9, False),
        ("wrong_cuts", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", cuts_env="6,11,15"), 9, False),
        ("wrong_wall", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", wall="1"), 9, False),
        ("wrong_probe_env", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", probe="none"), 9, False),
        ("wrong_binds", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", binds="12"), 10, False),
        ("wrong_probe_sources", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", psrc="4"), 10, False),
        ("missing_weave_log", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", wlog=False), 11, False),
        ("not_running", n2_arm, "11", "probe", boot_facts(n2_arm, mode="probe", cuts="11", running="false"), 7, False),
        ("control_wrong_wall", ctrl_arm, "none", "controlprobe", boot_facts(ctrl_arm, mode="controlprobe", cuts="none", wall="none"), 9, False),
    ]
    for case, arm, cuts, mode, facts, want_rc, want_ok in cases:
        sim = Path(tempfile.mkdtemp(prefix="s1-mc-boot-"))
        (sim / "rt1218s1").mkdir()
        (sim / "rt1218s1/boot-x.txt").write_text(facts)
        env = dict(os.environ, HOME=str(sim), PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        result = run(["bash", gate, arm, "x", "spark-ds41f:copy31-image-1", "7", "16288", "1", mode, cuts], env=env)
        ok = result.returncode == want_rc and (("boot gate ok" in result.stdout) == want_ok)
        check(ok, f"boot gate multicut {case}: rc={result.returncode} ({want_rc}), ok={want_ok}")
        shutil.rmtree(sim)


def write_responses(path: Path, sha: str) -> None:
    results = []
    for name in ("decoder-0", "decoder-1", "decoder-2", "decoder-3", "long"):
        results.append({
            "id": name,
            "kind": "long" if name == "long" else "decoder",
            "max_tokens": 4 if name == "long" else 240,
            "ok": True,
            "finish_reason": "length",
            "usage": {"prompt_tokens": 25633 if name == "long" else 20,
                      "completion_tokens": 4 if name == "long" else 240},
            "content": "x" * 10,
            "content_len": 10,
            "content_sha256": sha,
            "reasoning": "y" * 5,
            "reasoning_len": 5,
            "reasoning_sha256": "rsha-ok",
            "secs": 1.0,
        })
    path.write_text(json.dumps({"results": results}, indent=2) + "\n")


def make_multicut_dir(directory: Path, slices: list[list[int]], sha: str = "sha-ok") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    write_responses(directory / "responses.json", sha)
    n = len(slices)
    steps = []
    for idx in range(n):
        if idx > 0:
            steps.append({"kind": "weave_decode", "rows": 24, "reqs": 4, "ms": 40.0, "cg_mode": "CUDAGraphMode.FULL"})
        steps.append({"kind": "weave_slice", "slice": slices[idx], "index": idx, "rows": 8192, "reqs": 1, "ms": 600.0 / n,
                      "cg_mode": "NONE", "cudagraph_runtime_mode": None})
    (directory / "e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in steps))
    layers = []
    for a, b in slices:
        for layer in range(a, b):
            layers.append({"slice": [a, b], "layer": layer, "rows": 8192, "ms": 40.0, "early": False})
    (directory / "e3_layers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in layers))
    events = []
    for idx in range(n):
        if idx > 0:
            events.append({"kind": "decode", "weave_decode_only": True})
        events.append({"kind": "slice", "index": idx, "slice": slices[idx]})
    (directory / "e4_sequence.jsonl").write_text(
        json.dumps({"events": events, "slices": slices, "late_admission": True, "batch_queue": True}) + "\n"
    )
    (directory / "e3_phases.jsonl").write_text(json.dumps({"phase": "e1_skipped", "tag": "encoder_only", "rows": 8192}) + "\n")


def simulate_report() -> None:
    script = str(EXP / "scripts/weave_multicut_report.py")
    sim = Path(tempfile.mkdtemp(prefix="s1-mc-report-"))
    control = sim / "controlA"
    control.mkdir()
    write_responses(control / "responses.json", "sha-ok")
    (control / "e3_prefill_wall.jsonl").write_text(
        "".join(json.dumps({"name": "e3_prefill_wall", "rows": 8192, "ms": wall}) + "\n" for wall in (1000.0, 1010.0))
    )
    make_multicut_dir(sim / "cutsN2", [[0, 11], [11, 40]])
    make_multicut_dir(sim / "cutsN4", [[0, 6], [6, 11], [11, 15], [15, 40]])
    cmd = [sys.executable, script, str(control / "responses.json"), str(control), str(sim / "cutsN2"), str(sim / "cutsN4")]
    result = run(cmd)
    check(
        result.returncode == 0 and "weave multicut report: PASS" in result.stdout
        and "longest_slice_ms=" in result.stdout and "decode_substeps_per_block=[1]" in result.stdout
        and "decode_substeps_per_block=[3]" in result.stdout and "control_block_wall_ms=" in result.stdout,
        f"multicut report synthetic PASS: rc={result.returncode}",
    )
    # Mutation 1: greedy response differs (hard gate).
    bad = sim / "bad1"
    shutil.copytree(sim / "cutsN2", bad)
    write_responses(bad / "responses.json", "sha-other")
    result = run([sys.executable, script, str(control / "responses.json"), str(control), str(bad), str(sim / "cutsN4")])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"multicut report greedy diff fails: rc={result.returncode}")
    # Mutation 2: missing decode substep.
    bad2 = sim / "bad2"
    shutil.copytree(sim / "cutsN2", bad2)
    rows = [json.loads(line) for line in (bad2 / "e3_steps.jsonl").read_text().splitlines()]
    rows = [row for row in rows if row.get("kind") != "weave_decode"]
    (bad2 / "e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script, str(control / "responses.json"), str(control), str(bad2), str(sim / "cutsN4")])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"multicut report missing decode fails: rc={result.returncode}")
    # Mutation 3: control wall records missing.
    bad3 = sim / "control_bad"
    bad3.mkdir()
    write_responses(bad3 / "responses.json", "sha-ok")
    (bad3 / "e3_prefill_wall.jsonl").write_text(json.dumps({"name": "e3_prefill_wall", "rows": 4096, "ms": 1000.0}) + "\n")
    result = run([sys.executable, script, str(bad3 / "responses.json"), str(bad3), str(sim / "cutsN2"), str(sim / "cutsN4")])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"multicut report missing control 8192 wall fails: rc={result.returncode}")
    shutil.rmtree(sim)


def facts() -> None:
    lock = json.loads((EXP / "upstreams.lock.json").read_text())
    src = json.loads((EXP / "source.json").read_text())
    vllm = lock["sources"]["vllm"]
    check(
        vllm["patch_count"] == 750
        and vllm["patch_head"] == "47280da827d7f51eb547c054f79830818dd37c1a"
        and vllm["expected_tree"] == "20bd0ac478d831fdeda51dddae2f733663e162a6"
        and src["vllm"]["patch_count"] == 750
        and src["vllm"]["patch_head"] == vllm["patch_head"]
        and src["vllm"]["expected_tree"] == vllm["expected_tree"]
        and "vllm: 0884-prefill-layer-weave-cuts.patch" in src["added_patches"],
        "lock/source record 750 patches with the 0884 head and tree",
    )
    sys.path.insert(0, str(REPO))
    from spark_ds41f.build import patchset_sha256, read_series
    check(patchset_sha256(vllm) == src["vllm"]["patchset_sha256"], "source patchset_sha256 == patchset_sha256(lock)")
    names = read_series(EXP / "vllm/series")
    check(
        len(names) == 750 and names[-2] == "0883-prefill-layer-weave-cut20.patch"
        and names[-1] == "0884-prefill-layer-weave-cuts.patch",
        f"series expands to 750 patches ending with 0884 (got {len(names)})",
    )
    check(
        hashlib.sha256((EXP / "vllm/0883-prefill-layer-weave-cut20.patch").read_bytes()).hexdigest()
        == "825c49039a57fe8b07df83aa07a40a71c2e3c9bba483be1bdddeaaef85df9237",
        "0883 patch bytes unchanged",
    )
    patch4 = (EXP / "vllm/0884-prefill-layer-weave-cuts.patch").read_text()
    check(
        "SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS" in patch4
        and "capture_slice_shared_buffers" in patch4
        and "restore_resumed_slice_state" in patch4
        and "capture_engram_state" in patch4
        and "test_weave_multicut_engine_sequence_and_placeholder_ledger" in patch4
        and "test_weave_slice_state_topk_save_restores_after_decode" in patch4
        and "test_weave_slice_state_engram_save_restores_and_restages_after_decode" in patch4
        and "test_prefill_weave_cuts_env_and_slices" in patch4,
        "0884 patch adds cuts env, shared-state save/restore and tests",
    )
    canonical = REPO / ".work/build/vllm-19f2c20ed4d6-e1e2a07a/src/vllm"
    if canonical.is_dir():
        pairs = {
            "screen/model.py": "vllm/models/deepseek_v4_1/nvidia/model.py",
            "screen/model_state.py": "vllm/models/deepseek_v4_1/nvidia/model_state.py",
            "screen/prefill_weave.py": "vllm/models/deepseek_v4_1/prefill_weave.py",
            "screen/output.py": "vllm/v1/core/sched/output.py",
            "screen/scheduler.py": "vllm/v1/core/sched/scheduler.py",
            "screen/core.py": "vllm/v1/engine/core.py",
            "screen/abstract.py": "vllm/v1/executor/abstract.py",
            "screen/multiproc_executor.py": "vllm/v1/executor/multiproc_executor.py",
            "screen/uniproc_executor.py": "vllm/v1/executor/uniproc_executor.py",
            "screen/model_runner.py": "vllm/v1/worker/gpu/model_runner.py",
            "screen/gpu_worker.py": "vllm/v1/worker/gpu_worker.py",
            "screen/worker_base.py": "vllm/v1/worker/worker_base.py",
        }
        bad = [rel for rel, target in pairs.items() if (EXP / rel).read_bytes() != (canonical / target).read_bytes()]
        check(not bad, f"screen copies match the locked canonical tree ({len(pairs)} files)" + (f"; diff: {bad}" if bad else ""))
    for arm, cuts in (
        ("tp4-switched-control-probe-dev.json", None),
        ("tp4-switched-s1-weave-cuts-n2-dev.json", "11"),
        ("tp4-switched-s1-weave-cuts-n4-dev.json", "6,11,15"),
        ("tp4-switched-s1-weave-cuts-n6-dev.json", "4,7,11,14,17"),
        ("tp4-switched-s1-weave-cuts-n8-dev.json", "3,6,8,11,13,15,18"),
    ):
        config = json.loads((EXP / arm).read_text())
        env = config["set"]["environment"]
        if cuts is None:
            check(
                env.get("SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL") == "1"
                and "SPARK_DS41F_PREFILL_LAYER_SLICES" not in env
                and "SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS" not in env,
                f"{arm} sets the wall hook but no weave variables",
            )
        else:
            check(env.get("SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS") == cuts, f"{arm} sets cuts {cuts}")
    node_cfg = REPO / "config/nodes-switched.local.json"
    if node_cfg.is_file():
        for arm in (
            "tp4-switched-control-probe-dev.json",
            "tp4-switched-s1-weave-cuts-n2-dev.json",
            "tp4-switched-s1-weave-cuts-n4-dev.json",
            "tp4-switched-s1-weave-cuts-n6-dev.json",
            "tp4-switched-s1-weave-cuts-n8-dev.json",
        ):
            env = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
            result = run(["bin/spark", "--cluster-config", f"experiments/{NAME}/{arm}", "doctor"], cwd=REPO, env=env)
            check(result.returncode == 0, f"doctor offline {arm}: rc={result.returncode}")


def main() -> int:
    make_stubs()
    text = BRIEF.read_text(encoding="utf-8")
    structural(text)
    simulate_stop(text)
    simulate_boot_gate()
    simulate_report()
    facts()
    # Bite: removing the N=4 driver section must fail the structural validation.
    mutated = text.replace("### 5.3 Boot N=4", "### 5.3 removed")
    mutated = re.sub(r"### 5\.3 removed.*?### 5\.4 ", "", mutated, flags=re.S)
    check(bool(_structural_errors(mutated)), "bite: removing the N=4 boot/driver section fails the brief validation")
    refused = [line for line in STUB_LOG.read_text().splitlines() if line.strip()]
    check(not refused, f"refusing stubs: {len(refused)} calls" + (f" ({refused[:3]})" if refused else ""))
    print(f"{len(FAILED)} FAIL")
    if FAILED:
        print("brief check failed")
        return 1
    print("all checks passed")
    shutil.rmtree(STUB_DIR, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
