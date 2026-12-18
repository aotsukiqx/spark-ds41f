#!/usr/bin/env python3
"""Offline check of experiments/2026-12-18-s1-layer-slice-mvp/window-brief.md.

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check.py [BRIEF]

Nothing here reaches a node: ssh/scp/sftp/rsync refusing stubs are first on PATH and
every refusal is listed. Checks:
1. Every ```sh block and heredoc body passes bash -n; every PY heredoc compiles; every
   stdin-reading command line ends with </dev/null; no unreplaced @@/__H placeholder.
2. Six boot-arm.sh command lines (control/probe/noe1/probe/noe1/diag), six driver lines,
   two report lines, zero sudo lines and only the whitelisted --apply lines; key content
   needles; failure forensics block before section 6; 5.2b E1-off section, 5.3 diagnostic
   section with E1 off, 5.2b tees in section 12, should_compare unchanged; probe report
   E1-off synthetic PASS and missing-8192 mutation.
3. The twenty fixed sha256 literals in pack_window_commit equal the files' sha256.
4. The stop gate body runs with HOME redirected and fake docker/curl/ssh/bin/spark:
   drained -> stops; busy -> aborts without stopping; partial metrics -> aborts; already
   stopped -> skips.
5. boot-gate.sh on synthetic good control and probe fact files and mutations (reused=False,
   wrong image, missing dev line, wrong threshold, wrong weave env, wrong probe env,
   wrong overlay binds, wrong probe sources, missing weave startup log, not running).
6. weave_probe_report.py on synthetic PASS data, four mutations (E1 unequal, content
   differs, reasoning differs, missing FULL decode mode), and an E1-off PASS plus a
   missing-8192-row mutation prints PASS/FAIL with rc 0/1.
7. Facts: every probe_screen self._probe_* hook resolves on its class or a local base
   (AST check); lock differs from the copy31 release lock in only the expected fields;
   source fingerprint equals patchset_sha256(lock); series expands to 749 patches ending
   with 0883; patch contains the weave symbols and tests; release-tests gate has 175 files
   including test_prefill_yield.py; render diffs are only intentional; doctor offline on
   six arms is configuration OK; timetable rows sum to 124 with branch totals 72/92/82 and
   the hard line defaults to 120.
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
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-18-s1-layer-slice-mvp"
PACK_BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
# The round 1-5 brief is a frozen record; its H_* pins describe the tree at
# the commit that recorded it. Files changed later (the 0884 relock, screen and
# probe copies) are checked against this historical commit when the brief's pin
# does not match the working tree.
HISTORICAL_BRIEF_COMMIT = "b9498c392342859fd84dbd027c2ac547df960442"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="s1-weave-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash \$S/)")
HASHED = {
    "BOOT": "scripts/boot-arm.sh",
    "GATE": "scripts/boot-gate.sh",
    "DRIVER": "scripts/weave_probe_driver.py",
    "REPORT": "scripts/weave_probe_report.py",
    "LOCK": "upstreams.lock.json",
    "SRC": "source.json",
    "CTRL": "tp4-switched-control-dev.json",
    "PROBE": "tp4-switched-s1-weave-probe-dev.json",
    "OVERLAY": "tp4-switched-s1-weave-dev.json",
    "CAND": "tp4-switched-s1-weave.json",
    "PATCH": "vllm/0883-prefill-layer-weave-cut20.patch",
    "SERIES": "vllm/series",
    "PROBE_MODEL": "probe_screen/model.py",
    "PROBE_RUNNER": "probe_screen/model_runner.py",
    "PROBE_CORE": "probe_screen/core.py",
    "PROBE_PREFILL": "probe_screen/prefill_weave.py",
    "PROBE_WEAVE": "probe_screen/weave_probe.py",
    "SCREEN_SCHED": "screen/scheduler.py",
    "DIAG": "tp4-switched-s1-weave-diag-dev.json",
    "NOE1": "tp4-switched-s1-weave-noe1-dev.json",
}


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def make_stubs() -> None:
    STUB_DIR.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        path = STUB_DIR / name
        path.write_text(
            f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n'
        )
        path.chmod(0o755)


def run(cmd, *, env=None, input_text=None, cwd=None):
    return subprocess.run(
        cmd, input=input_text, text=True, capture_output=True, cwd=cwd,
        timeout=180, env=env, stdin=subprocess.DEVNULL if input_text is None else None,
    )


def section_block(text: str, heading: str):
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    match = re.search(r"```sh\n(.*?)\n```", rest[: following.start()] if following else rest, re.S)
    return match.group(1) if match else None


def static(text: str) -> None:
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
    check(
        bool(readers) and not naked,
        f"{len(readers)} stdin-reading command lines, all with </dev/null"
        + (f"; naked: {naked[:3]}" if naked else ""),
    )
    boots = [line for line in lines if "scripts/boot-arm.sh" in line and "tp4-switched-" in line]
    check(len(boots) == 6 and all("</dev/null" in line for line in boots), f"6 boot-arm.sh command lines (got {len(boots)})")
    boot_text = "\n".join(boots)
    check(
        all(re.search(rf"\b{re.escape(label)}\b", boot_text) for label in
            ("controlA", "weaveB", "weaveNoE1", "weaveNoE1C", "weaveC", "weaveDiag")),
        "boot-arm labels controlA/weaveB/weaveNoE1/weaveNoE1C/weaveC/weaveDiag present",
    )
    drivers = [line for line in lines if "scripts/weave_probe_driver.py" in line and line.strip().startswith("python3")]
    check(len(drivers) == 6, f"6 weave_probe_driver.py commands (got {len(drivers)})")
    reports = [line for line in lines if "scripts/weave_probe_report.py" in line and line.strip().startswith("python3")]
    check(len(reports) == 2, f"2 weave_probe_report.py commands (got {len(reports)})")
    report_text = "\n".join(reports)
    check(
        "tee ~/rt1218s1/5-5-report.txt" in text and "tee ~/rt1218s1/5-5-report-noe1.txt" in text
        and "/probe/bootB " in report_text and "/probe/bootC " in report_text
        and "/probe/bootB2 " in report_text and "/probe/bootC2 " in report_text,
        "both report commands and tee receipts (normal bootB/bootC and E1-off bootB2/bootC2) present",
    )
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
    for needle in (
        "不建镜像",
        "spark-ds41f:copy31-image-1",
        "SPARK_DS41F_PREFILL_LAYER_SLICES=20",
        "SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe",
        "7608d714a267f37c8e32dcfedde28dd8c4e88bc2",
        "a904dc0174fdd7330db872731d557cb947db6680",
        "weave probe report: PASS",
        "Capturing CUDA graphs",
        "e4_sequence",
        "prepare_global_kv",
        "只探针不升",
        "HOLD_END",
        "只有窗口能答",
        "CUDA_LAUNCH_BLOCKING=1",
        "SPARK_DS41F_WEAVE_PROBE_E1=0",
        "tp4-switched-s1-weave-diag-dev.json",
        "tp4-switched-s1-weave-noe1-dev.json",
        "5.2b Boot B′",
        "5.3 诊断启动（仅当 5.2b 也崩时执行）",
        "e1_skipped",
        "probe E1 env gate ok",
        "failed-",
        "first-error",
        PACK_BASE,
    ):
        check(needle in text, f"the brief carries: {needle}")
    six_at = text.find("## 6. 恢复生产")
    check(six_at >= 0, "the brief has section 6 restore")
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
            and ".log 2>&1" in fb
            and ("H=$(hostname)" in fb or "$(hostname)" in fb),
            "forensics block writes four-node docker logs to failed-<arm>-<hostname>.log",
        )
        check("docker cp spark-ds41f:/tmp" in fb, "forensics block copies the container /tmp directory")
        check("failed-$FAIL_ARM-first-error.txt" in fb, "forensics block writes failed-<arm>-first-error.txt")
        check(re.search(r"Traceback\|CUDA error\|Xid", fb) is not None, "forensics block finds the first Traceback/CUDA error/Xid")
        check(
            "first - 40" in fb and "first + 40" in fb,
            "forensics block extracts 40 lines before and after the first error",
        )
    post = text[six_at:] if six_at >= 0 else ""
    check("scp" in post and "failed-" in post, "section 7 scps the failed-* logs to the Mac after restore")
    noe1_at = text.find("### 5.2b ")
    diag_at = text.find("### 5.3 ")
    diag_end = text.find("### 5.4 ")
    noe1_text = text[noe1_at:diag_at] if noe1_at >= 0 and diag_at > noe1_at else ""
    noe1_blocks = re.findall(r"```sh\n(.*?)\n```", noe1_text, re.S)
    noe1_sh = "\n".join(noe1_blocks)
    check(
        bool(noe1_text) and len(noe1_blocks) == 2
        and all(part in noe1_sh for part in (
            "SPARK_DS41F_WEAVE_PROBE_E1=0",
            "tp4-switched-s1-weave-noe1-dev.json",
            "weaveNoE1",
            "e1_skipped",
            "weave_probe_driver.py",
        )),
        "5.2b Boot B' section exists between 5.2 and 5.3 with noe1 arm, SPARK_DS41F_WEAVE_PROBE_E1=0 and e1_skipped gate",
    )
    diag_text = text[diag_at:diag_end] if diag_at >= 0 and diag_end > diag_at else ""
    diag_boot = section_block(text, "### 5.3 ") or ""
    check(
        bool(diag_text)
        and "tp4-switched-s1-weave-diag-dev.json" in diag_text
        and "CUDA_LAUNCH_BLOCKING=1" in diag_text
        and "weave_probe_driver.py" in diag_text
        and "weaveDiag" in diag_text
        and "SPARK_DS41F_WEAVE_PROBE_E1=0" in diag_boot
        and "probe_e1=" in diag_boot,
        "5.3 diagnostic section sits between 5.2b and 5.4 with diag arm, CUDA blocking, driver and SPARK_DS41F_WEAVE_PROBE_E1=0",
    )
    tees_2b = re.findall(r"tee ~/rt1218s1/([A-Za-z0-9_.-]+)\.txt", noe1_text)
    sec12_at = text.find("## 12. 回执落盘")
    sec12 = text[sec12_at:] if sec12_at >= 0 else ""
    check(
        tees_2b == ["5-2b-noe1-boot-b", "5-2b-noe1-driver-b"] and all(t in sec12 for t in tees_2b),
        f"5.2b tee targets all listed in section 12: {tees_2b}",
    )
    probe_weave_src = (EXP / "probe_screen/weave_probe.py").read_text()
    should_compare = (
        "def should_compare(tag: str) -> bool:\n"
        "    if tag in _SEEN_COMPARE:\n"
        "        return False\n"
        "    _SEEN_COMPARE.add(tag)\n"
        "    return True\n"
    )
    check(
        "_SEEN_COMPARE: set[str] = set()" in probe_weave_src and should_compare in probe_weave_src,
        "probe_screen/weave_probe.py should_compare definition unchanged (each tag once)",
    )
    check("@@" not in text and "__H_" not in text, "no unreplaced placeholder remains")
    for key, rel in HASHED.items():
        digest = hashlib.sha256((EXP / rel).read_bytes()).hexdigest()
        pattern = rf'\[ "\$H_{key}" = ([0-9a-f]{{64}}) \]'
        match = re.search(pattern, text)
        historical = None
        if match and match.group(1) != digest:
            shown = subprocess.run(
                ["git", "show", f"{HISTORICAL_BRIEF_COMMIT}:experiments/{NAME}/{rel}"],
                cwd=REPO,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            if shown.returncode == 0:
                historical = hashlib.sha256(shown.stdout).hexdigest()
        ok = bool(match) and (match.group(1) == digest or match.group(1) == historical)
        suffix = (
            " (historical pin at b9498c392; file changed by 0884)"
            if historical and match and match.group(1) == historical and historical != digest
            else ""
        )
        check(ok, f"brief pins H_{key} = sha256({rel}){suffix}")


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
        sim = Path(tempfile.mkdtemp(prefix="s1-stop-"))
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


def boot_facts(arm: str, image: str, *, mode: str = "probe", reused_false: bool = False,
               image_override: str | None = None, dev: str = "1", threshold: str = "16288",
               weave: str | None = None, probe: str | None = None, binds: str | None = None,
               psrc: str | None = None, wlog: bool | None = None, running: str = "true") -> str:
    if mode == "control":
        weave = "none" if weave is None else weave
        probe = "none" if probe is None else probe
        binds = "0" if binds is None else binds
        psrc = "0" if psrc is None else psrc
        want_wlog = False if wlog is None else wlog
    else:
        weave = "20" if weave is None else weave
        probe = "/cache/weave-probe" if probe is None else probe
        binds = "13" if binds is None else binds
        psrc = "5" if psrc is None else psrc
        want_wlog = True if wlog is None else wlog
    lines = []
    img = image_override or image
    for n in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7"):
        lines.append(f"created 2026-12-18T00:00:00Z running {running} image {img} id sha256:{'a' * 64} profile {arm}")
        lines.append("/hub/DeepSeek-V4.1-Flash-1214")
        lines.append(f"threshold={threshold}")
        lines.append("batched=16384")
        lines.append(f"dev_mode_lines={dev}")
        lines.append("switch_lines=7")
        lines.append("tier8192=1")
        lines.append(f"weave_env={weave}")
        lines.append(f"probe_env={probe}")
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
    ctrl = f"experiments/{NAME}/tp4-switched-control-dev.json"
    probe_arm = f"experiments/{NAME}/tp4-switched-s1-weave-probe-dev.json"
    noe1_arm = f"experiments/{NAME}/tp4-switched-s1-weave-noe1-dev.json"
    diag_arm = f"experiments/{NAME}/tp4-switched-s1-weave-diag-dev.json"
    image = "spark-ds41f:copy31-image-1"
    cases = [
        ("good_control", ctrl, image, "1", "control", boot_facts(ctrl, image, mode="control"), 0, True),
        ("good_probe", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe"), 0, True),
        ("good_noe1", noe1_arm, image, "1", "probe", boot_facts(noe1_arm, image, mode="probe"), 0, True),
        ("good_diag", diag_arm, image, "1", "probe", boot_facts(diag_arm, image, mode="probe"), 0, True),
        ("reused_false", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", reused_false=True), 3, False),
        ("wrong_image", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", image_override="spark-ds41f:s1-weave-1"), 5, False),
        ("missing_dev", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", dev="0"), 6, False),
        ("wrong_threshold", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", threshold="12288"), 8, False),
        ("wrong_weave", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", weave="none"), 9, False),
        ("wrong_probe_env", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", probe="none"), 9, False),
        ("wrong_binds", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", binds="12"), 10, False),
        ("wrong_probe_sources", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", psrc="4"), 10, False),
        ("missing_weave_log", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", wlog=False), 11, False),
        ("not_running", probe_arm, image, "1", "probe", boot_facts(probe_arm, image, mode="probe", running="false"), 7, False),
    ]
    for case, arm, img, dev, mode, facts, want_rc, want_ok in cases:
        sim = Path(tempfile.mkdtemp(prefix="s1-boot-"))
        (sim / "rt1218s1").mkdir()
        (sim / "rt1218s1/boot-x.txt").write_text(facts)
        env = dict(os.environ, HOME=str(sim), PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        result = run(["bash", str(EXP / "scripts/boot-gate.sh"), arm, "x", img, "7", "16288", dev, mode], env=env)
        ok = result.returncode == want_rc and (("boot gate ok" in result.stdout) == want_ok)
        check(ok, f"boot gate {case}: rc={result.returncode} ({want_rc}), ok={want_ok}")
        shutil.rmtree(sim)


def write_responses(path: Path, sha: str) -> None:
    results = []
    for name in ("decoder-0", "decoder-1", "long"):
        results.append({
            "id": name,
            "kind": "long" if name == "long" else "decoder",
            "max_tokens": 4 if name == "long" else 240,
            "ok": True,
            "finish_reason": "length",
            "usage": {"prompt_tokens": 26000 if name == "long" else 20,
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


def make_probe_records(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    records = {
        "e1_compare": [
            {"tag": "encoder_only", "equal": True, "detail": {"items": [{"equal": True}]}, "req_ids": ["long"], "rows": 8192, "reqs": 1},
            {"tag": "final", "equal": True, "detail": {"items": [{"equal": True}]}, "req_ids": ["long"], "rows": 6000, "reqs": 1},
        ],
        "e2_buffers": [
            {"slice_start": 20, "shared_input_ids_changed": True, "shared_positions_changed": False,
             "shared_slots_changed": True, "private_positions_unchanged": True},
        ],
        "e2_decode_substep": [
            {"step": 3, "req_ids": ["decoder-0"], "num_scheduled_tokens": {"decoder-0": 6},
             "spec_lengths": {"decoder-0": 5}, "sampled_token_ids": [[1, 2, 3, 4, 5, 6]],
             "num_spec_tokens_to_schedule": 5},
        ],
        "e3_steps": [
            {"kind": "weave_slice", "slice": [0, 20], "index": 0, "cg_mode": "NONE", "rows": 8192, "reqs": 1, "ms": 300.0},
            {"kind": "weave_decode", "cg_mode": "CUDAGraphMode.FULL", "rows": 24, "reqs": 4, "ms": 44.0},
            {"kind": "weave_slice", "slice": [20, 40], "index": 1, "cg_mode": "NONE", "rows": 8192, "reqs": 1, "ms": 350.0},
        ],
        "e3_layers": [
            {"slice": [0, 20], "layer": i, "ms": 15.0, "early": False}
            for i in range(0, 20)
        ] + [
            {"slice": [20, 40], "layer": i, "ms": 17.5, "early": False}
            for i in range(20, 40)
        ],
        "e3_prepare_global_kv": [{"rows": 8192, "ms": 120.0}],
        "e4_slices": [
            {"slice": [0, 20], "index": 0, "cg_mode": "NONE", "rows": 8192,
             "shared_input_ids_ptr": 100, "private_input_ids_ptr": 200,
             "shared_positions_ptr": 101, "private_positions_ptr": 201,
             "attn_positions_separate": True, "layer_progress": True},
            {"slice": [20, 40], "index": 1, "cg_mode": "NONE", "rows": 8192, "layer_progress": True},
        ],
        "e4_sequence": [
            {"events": [{"kind": "slice", "index": 0}, {"kind": "decode", "weave_decode_only": True},
                        {"kind": "slice", "index": 1}],
             "prefill_req_ids": ["long"], "slices": [[0, 20], [20, 40]],
             "late_admission": True, "batch_queue": True},
        ],
    }
    for name, rows in records.items():
        (directory / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def simulate_report() -> None:
    script = str(EXP / "scripts/weave_probe_report.py")
    sim = Path(tempfile.mkdtemp(prefix="s1-report-"))
    control = sim / "control.json"
    probe_b = sim / "bootB"
    probe_c = sim / "bootC"
    write_responses(control, "sha-ok")
    make_probe_records(probe_b)
    make_probe_records(probe_c)
    write_responses(probe_b / "responses.json", "sha-ok")
    write_responses(probe_c / "responses.json", "sha-ok")
    result = run([sys.executable, script, str(control), str(probe_b), str(probe_c)])
    check(result.returncode == 0 and "weave probe report: PASS" in result.stdout,
          f"probe report synthetic PASS: rc={result.returncode}")
    # Mutation 1: E1 unequal.
    bad = sim / "bad1"
    shutil.copytree(probe_b, bad)
    lines = (bad / "e1_compare.jsonl").read_text().splitlines()
    rows = [json.loads(line) for line in lines]
    rows[0]["equal"] = False
    (bad / "e1_compare.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script, str(control), str(bad), str(probe_c)])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"probe report E1 unequal fails: rc={result.returncode}")
    # Mutation 2: response differs.
    bad2 = sim / "bad2"
    shutil.copytree(probe_b, bad2)
    write_responses(bad2 / "responses.json", "sha-other")
    result = run([sys.executable, script, str(control), str(bad2), str(probe_c)])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"probe report response diff fails: rc={result.returncode}")
    # Mutation 3: decode substep not FULL.
    bad3 = sim / "bad3"
    shutil.copytree(probe_b, bad3)
    rows = [json.loads(line) for line in (bad3 / "e3_steps.jsonl").read_text().splitlines()]
    for row in rows:
        if row.get("kind") == "weave_decode":
            row["cg_mode"] = "NONE"
    (bad3 / "e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script, str(control), str(bad3), str(probe_c)])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"probe report non-FULL decode fails: rc={result.returncode}")
    # Mutation 4: reasoning differs while content stays identical.
    bad4 = sim / "bad4"
    shutil.copytree(probe_b, bad4)
    doc = json.loads((bad4 / "responses.json").read_text())
    for item in doc["results"]:
        item["reasoning_sha256"] = "rsha-other"
    (bad4 / "responses.json").write_text(json.dumps(doc, indent=2) + "\n")
    result = run([sys.executable, script, str(control), str(bad4), str(probe_c)])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"probe report reasoning diff fails: rc={result.returncode}")
    # E1-off branch: no e1_compare, e3_phases carries e1_skipped, e3_layers carries rows=8192.
    probe_off = sim / "bootB2"
    shutil.copytree(probe_b, probe_off)
    (probe_off / "e1_compare.jsonl").unlink()
    rows = [json.loads(line) for line in (probe_off / "e3_layers.jsonl").read_text().splitlines()]
    for row in rows:
        row["rows"] = 8192
    (probe_off / "e3_layers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (probe_off / "e3_phases.jsonl").write_text(
        json.dumps({"phase": "e1_skipped", "tag": "encoder_only", "rows": 8192}) + "\n"
    )
    probe_off2 = sim / "bootC2"
    shutil.copytree(probe_off, probe_off2)
    result = run([sys.executable, script, str(control), str(probe_off), str(probe_off2)])
    check(
        result.returncode == 0 and "weave probe report: PASS" in result.stdout
        and "INFO E1 skipped" in result.stdout and "INFO E3 8192-row per-layer" in result.stdout,
        f"probe report E1-off synthetic PASS: rc={result.returncode}",
    )
    # Mutation 5: E1-off boot missing 8192-row e3_layers records.
    bad5 = sim / "bad5"
    shutil.copytree(probe_off, bad5)
    rows = [json.loads(line) for line in (bad5 / "e3_layers.jsonl").read_text().splitlines()]
    for row in rows:
        row["rows"] = 4096
    (bad5 / "e3_layers.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script, str(control), str(bad5), str(probe_off2)])
    check(result.returncode == 1 and "FAIL" in result.stdout, f"probe report E1-off missing 8192 rows fails: rc={result.returncode}")
    shutil.rmtree(sim)


def _probe_class_members(node: ast.ClassDef) -> set[str]:
    """Methods, class attributes and ``self.<attr> = ...`` stores of one class."""
    members: set[str] = set()
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            members.add(child.name)
            for sub in ast.walk(child):
                if (
                    isinstance(sub, ast.Attribute)
                    and isinstance(sub.ctx, ast.Store)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "self"
                ):
                    members.add(sub.attr)
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name):
                    members.add(target.id)
        elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            members.add(child.target.id)
    return members


def audit_probe_hooks(exp_dir: Path = EXP) -> tuple[list[str], int, int]:
    """Check every ``self._probe_*`` access in probe_screen/* resolves on its class.

    A method defined on a sibling class is not visible to ``self``: the first
    probe window failed at CUDA graph capture because DeepseekV4DecoderLayer
    called ``self._probe_prepare_global_kv`` while the method lived only on
    DeepseekV4Model. Bases defined in the same module are resolved; external
    bases are unknown, and probe hooks must be defined locally.
    """
    errors: list[str] = []
    accesses = 0
    files = sorted((exp_dir / "probe_screen").glob("*.py"))
    hook_re = re.compile(r"^_*(?:weave_)?probe_")
    for path in files:
        rel = path.relative_to(exp_dir)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(rel))
        except SyntaxError as error:
            errors.append(f"{rel}: syntax error: {error}")
            continue
        classes = {
            node.name: node
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
        }
        own = {name: _probe_class_members(node) for name, node in classes.items()}

        def resolved(name: str, seen: set[str] | None = None) -> set[str]:
            seen = set() if seen is None else seen
            if name in seen:
                return set()
            seen.add(name)
            members = set(own[name])
            for base in classes[name].bases:
                base_name = (
                    base.id
                    if isinstance(base, ast.Name)
                    else base.attr
                    if isinstance(base, ast.Attribute)
                    else None
                )
                if base_name in classes:
                    members |= resolved(base_name, seen)
            return members

        resolved_members = {name: resolved(name) for name in classes}

        class Visitor(ast.NodeVisitor):
            def __init__(self) -> None:
                self.stack: list[str] = []

            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                self.stack.append(node.name)
                self.generic_visit(node)
                self.stack.pop()

            def visit_Attribute(self, node: ast.Attribute) -> None:
                nonlocal accesses
                if (
                    isinstance(node.value, ast.Name)
                    and node.value.id == "self"
                    and hook_re.match(node.attr)
                ):
                    accesses += 1
                    if not self.stack:
                        errors.append(
                            f"{rel}:{node.lineno}: self.{node.attr} outside a class"
                        )
                    elif node.attr not in resolved_members[self.stack[-1]]:
                        errors.append(
                            f"{rel}:{node.lineno}: {self.stack[-1]}.self.{node.attr} "
                            "is not defined on the class or a local base"
                        )
                self.generic_visit(node)

        Visitor().visit(tree)
    return errors, accesses, len(files)


def facts() -> None:
    hook_errors, hook_accesses, hook_files = audit_probe_hooks()
    check(
        not hook_errors and hook_accesses > 0,
        f"probe_screen self._probe_* hooks resolve on their class "
        f"({hook_accesses} accesses in {hook_files} files)"
        + (f"; unresolved: {hook_errors[:4]}" if hook_errors else ""),
    )
    diag_env = json.loads((EXP / "tp4-switched-s1-weave-diag-dev.json").read_text())["set"]["environment"]
    noe1_env = json.loads((EXP / "tp4-switched-s1-weave-noe1-dev.json").read_text())["set"]["environment"]
    check(diag_env.get("SPARK_DS41F_WEAVE_PROBE_E1") == "0", "diag arm sets SPARK_DS41F_WEAVE_PROBE_E1=0")
    check(noe1_env == {"SPARK_DS41F_WEAVE_PROBE_E1": "0"}, "noe1 arm sets only SPARK_DS41F_WEAVE_PROBE_E1=0 at set.environment")
    base_lock = json.loads((REPO / "releases/spark-ds41f-1214-copy31/upstreams.lock.json").read_text())
    lock = json.loads((EXP / "upstreams.lock.json").read_text())
    src = json.loads((EXP / "source.json").read_text())
    changed = set()
    for key in set(base_lock) | set(lock):
        if base_lock.get(key) != lock.get(key) and key != "sources":
            changed.add(key)
    for section in set(base_lock["sources"]) | set(lock["sources"]):
        if section == "vllm":
            for key in set(base_lock["sources"][section]) | set(lock["sources"][section]):
                if base_lock["sources"][section].get(key) != lock["sources"][section].get(key):
                    changed.add(f"sources.vllm.{key}")
        elif base_lock["sources"].get(section) != lock["sources"].get(section):
            changed.add(f"sources.{section}")
    want = {"captured_at", "updated_at", "source_manifest",
            "sources.vllm.patch_series", "sources.vllm.patch_count",
            "sources.vllm.patch_head", "sources.vllm.expected_tree"}
    check(changed == want, f"lock diff vs copy31 release lock: {sorted(changed)}")
    check(lock["generated_from_baseline"] == "2026-12-16-spark-ds41f-1214-copy31", "lock keeps generated_from_baseline = release baseline")
    check(lock["source_manifest"] == f"experiments/{NAME}/source.json", "lock source_manifest names this record")
    check(lock["sources"]["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series", "lock patch_series names this series")
    check(lock["sources"]["vllm"]["patch_count"] == 750, "lock patch_count 750")
    check(lock["sources"]["vllm"]["patch_head"] == "47280da827d7f51eb547c054f79830818dd37c1a", "lock patch_head 47280da827d7")
    check(lock["sources"]["vllm"]["expected_tree"] == "20bd0ac478d831fdeda51dddae2f733663e162a6", "lock expected_tree 20bd0ac478d8")
    sys.path.insert(0, str(REPO))
    from spark_ds41f.build import patchset_sha256, read_series
    check(patchset_sha256(lock["sources"]["vllm"]) == src["vllm"]["patchset_sha256"], "source patchset_sha256 == patchset_sha256(lock)")
    check(
        src["vllm"]["patch_count"] == 750
        and src["vllm"]["patch_head"] == lock["sources"]["vllm"]["patch_head"]
        and src["vllm"]["expected_tree"] == lock["sources"]["vllm"]["expected_tree"],
        "source manifest vllm fields match lock",
    )
    names = read_series(EXP / "vllm/series")
    check(
        len(names) == 750
        and names[0].endswith("0001-engram-projection-tp-padding.patch")
        and names[-2] == "0883-prefill-layer-weave-cut20.patch"
        and names[-1] == "0884-prefill-layer-weave-cuts.patch",
        f"series expands to 750 patches ending with 0884 (got {len(names)})",
    )
    patch = (EXP / "vllm/0883-prefill-layer-weave-cut20.patch").read_text()
    check(
        "SPARK_DS41F_PREFILL_LAYER_SLICES" in patch
        and "forward_prefill_slice" in patch
        and "schedule_weave_decode" in patch
        and "execute_weave_slice" in patch
        and "validate_weave_runtime" in patch
        and "capture_sink_decoding" in patch
        and "restore_sink_decoding" in patch
        and "noop_ec_connector=NO_OP_EC_CONNECTOR" in patch
        and "test_weave_engine_drives_slice_decode_slice_sample_then_updates" in patch
        and "test_weave_prompt_completing_step_keeps_placeholders_nonnegative" in patch
        and "test_prefill_weave_off_by_default_keeps_the_step_grid_unchanged" in patch
        and "test_weave_runtime_preflight_accepts_noop_connectors_and_no_ubatching" in patch
        and "test_weave_runtime_preflight_rejects_active_ec_connector_and_ubatch_runner" in patch,
        "0883 patch adds the weave scheduler/engine/runner/model path, runtime preflight and tests",
    )
    check("run_tests" not in patch[:0] and "0882" not in (EXP / "vllm/series").read_text(), "S1 series excludes S2's 0882")
    rt = json.loads((REPO / "config/release-tests.json").read_text())
    gate = rt["gate"]
    check(len(gate) == 175 and "tests/v1/core/test_prefill_yield.py" in gate,
          f"config/release-tests.json gate files: {len(gate)} (175 expected, scheduler test in gate)")
    # Screen copies are byte-identical to the locked canonical tree if a prepared tree exists.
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
    node_cfg = REPO / "config/nodes-switched.local.json"
    if node_cfg.is_file():
        def render(arm_args):
            r = run(["./bin/spark", *arm_args, "render", "spark-eb1a"], cwd=REPO)
            if r.returncode:
                raise RuntimeError(r.stderr[:300])
            return Counter(r.stdout.split())
        prod = render(["--cluster-config", "config/cluster.json", "--shape", "tp4-switched-eb1a"])
        ctrl = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-control-dev.json"])
        probe = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave-probe-dev.json"])
        noe1 = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave-noe1-dev.json"])
        diag = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave-diag-dev.json"])
        overlay = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave-dev.json"])
        cand = render(["--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave.json"])
        ctrl_diff = (ctrl - prod) + (prod - ctrl)
        check(set(ctrl_diff) == {"VLLM_SERVER_DEV_MODE=1", "--env"},
              f"control-dev render diff vs production is only dev mode: {sorted(ctrl_diff)}")
        cand_diff = (cand - prod) + (prod - cand)
        check(set(cand_diff) == {"SPARK_DS41F_PREFILL_LAYER_SLICES=20", "--env",
                                 "spark-ds41f:copy31-image-1", "spark-ds41f:s1-weave-1"},
              f"candidate arm render diff vs production is only image + weave env: {sorted(cand_diff)}")
        ov_diff = (overlay - ctrl) + (ctrl - overlay)
        vol_strings = {tok for tok in ov_diff if tok.startswith("/home/colin/nvmodels/spark-ds41f/experiments/")}
        check(set(ov_diff) <= {"SPARK_DS41F_PREFILL_LAYER_SLICES=20", "--env", "--volume"} | vol_strings
              and len(vol_strings) == 12 and ov_diff["SPARK_DS41F_PREFILL_LAYER_SLICES=20"] == 1,
              f"weave-dev overlay render diff vs control is only 12 bind mounts + weave env ({len(vol_strings)} mounts)")
        probe_diff = (probe - ctrl) + (ctrl - probe)
        probe_vols = {tok for tok in probe_diff if tok.startswith("/home/colin/nvmodels/spark-ds41f/experiments/")}
        check(set(probe_diff) <= {"SPARK_DS41F_PREFILL_LAYER_SLICES=20", "SPARK_DS41F_WEAVE_PROBE_DIR=/cache/weave-probe",
                                  "--env", "--volume"} | probe_vols
              and len(probe_vols) == 13,
              f"probe arm render diff vs control is only 13 bind mounts + weave/probe env ({len(probe_vols)} mounts)")
        noe1_diff = (noe1 - probe) + (probe - noe1)
        check(
            set(noe1_diff) == {"SPARK_DS41F_WEAVE_PROBE_E1=0", "--env"}
            and noe1_diff["SPARK_DS41F_WEAVE_PROBE_E1=0"] == 1 and noe1_diff["--env"] == 1,
            f"noe1 arm render diff vs probe is only SPARK_DS41F_WEAVE_PROBE_E1=0 + one --env: {sorted(noe1_diff)}",
        )
        diag_diff = (diag - probe) + (probe - diag)
        check(
            set(diag_diff) == {"CUDA_LAUNCH_BLOCKING=1", "SPARK_DS41F_WEAVE_PROBE_E1=0", "--env"}
            and diag_diff["CUDA_LAUNCH_BLOCKING=1"] == 1
            and diag_diff["SPARK_DS41F_WEAVE_PROBE_E1=0"] == 1
            and diag_diff["--env"] == 2,
            f"diag arm render diff vs probe is only CUDA_LAUNCH_BLOCKING=1 + SPARK_DS41F_WEAVE_PROBE_E1=0 + two --env: {sorted(diag_diff)}",
        )
        for label, arm in (
            ("control-dev", f"experiments/{NAME}/tp4-switched-control-dev.json"),
            ("s1-weave-dev", f"experiments/{NAME}/tp4-switched-s1-weave-dev.json"),
            ("s1-weave-probe-dev", f"experiments/{NAME}/tp4-switched-s1-weave-probe-dev.json"),
            ("s1-weave-noe1-dev", f"experiments/{NAME}/tp4-switched-s1-weave-noe1-dev.json"),
            ("s1-weave-diag-dev", f"experiments/{NAME}/tp4-switched-s1-weave-diag-dev.json"),
            ("s1-weave", f"experiments/{NAME}/tp4-switched-s1-weave.json"),
        ):
            r = run(["./bin/spark", "--cluster-config", arm, "doctor"], cwd=REPO)
            check(r.returncode == 0 and "configuration OK" in r.stdout,
                  f"doctor offline {label}: rc={r.returncode} " + (r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""))
    else:
        check(True, "config/nodes-switched.local.json absent: render/doctor checks skipped")
    brief_text = BRIEF.read_text()
    rows = re.findall(r"^\| ([\w.\-]+) \| [^|]+ \| (\d+) \|", brief_text, re.M)
    mins = {label: int(value) for label, value in rows}
    total = sum(mins.values())
    check(total == 124, f"timetable rows sum to {total} (124 expected incl. 5.2b, 5.4b and 12-min diagnostic rows)")
    check(
        "| 5.2b |" in brief_text and "| 5.4b |" in brief_text and "| 5.3 | 诊断启动" in brief_text
        and "仅当 5.2b 也崩时执行" in brief_text,
        "timetable carries 5.2b/5.4b rows and the 5.3 diagnostic row keyed to 5.2b",
    )
    check(
        mins.get("5.2b") == mins.get("5.2") and mins.get("5.4b") == mins.get("5.2b"),
        f"timetable 5.2b/5.4b copy 5.2 boot+driver+collect minutes ({mins.get('5.2b')})",
    )
    base = mins.get("1", 0) + mins.get("2", 0) + mins.get("3", 0) + mins.get("4", 0)
    normal = base + mins.get("5.1", 0) + mins.get("5.2", 0) + mins.get("5.4", 0) + mins.get("5.5", 0) + mins.get("6-7", 0)
    e1_pass = base + mins.get("5.1", 0) + mins.get("5.2", 0) + mins.get("5.2b", 0) + mins.get("5.4b", 0) + mins.get("5.5", 0) + mins.get("6-7", 0)
    bp_crash = base + mins.get("5.1", 0) + mins.get("5.2", 0) + mins.get("5.2b", 0) + mins.get("5.3", 0) + mins.get("6-7", 0)
    check(
        (normal, e1_pass, bp_crash) == (72, 92, 82),
        f"timetable branch totals normal/E1-crash+B'-pass/B'-also-crash = {normal}/{e1_pass}/{bp_crash} (want 72/92/82)",
    )
    check(
        all(s in brief_text for s in ("72 分钟", "92 分钟", "82 分钟", "合计 124")),
        "timetable paragraph states all three branch totals and table sum 124",
    )
    check('WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-120}"' in brief_text, "hard line defaults to 120")


def main() -> int:
    make_stubs()
    os.environ["PATH"] = f"{STUB_DIR}:{os.environ.get('PATH', '')}"
    for script in ("weave_probe_driver.py", "weave_probe_report.py"):
        result = run([sys.executable, "-m", "py_compile", str(EXP / "scripts" / script)])
        check(result.returncode == 0, f"{script} compiles")
    text = BRIEF.read_text()
    static(text)
    simulate_stop(text)
    simulate_boot_gate()
    simulate_report()
    facts()
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"refusing stubs: {len(refused)} calls")
    for line in refused:
        print("  " + line)
    print(f"{len(FAILED)} FAIL" if FAILED else "all checks passed")
    shutil.rmtree(STUB_DIR, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
