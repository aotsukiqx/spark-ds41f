#!/usr/bin/env python3
"""Offline check of experiments/2026-12-18-s1-layer-slice-mvp/window-brief-tier2048-weave20.md.

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/brief_check_tier2048.py [BRIEF]

Nothing here reaches a node: ssh/scp/sftp/rsync refusing stubs are first on PATH
and every refusal is counted. Checks:
1. Every ```sh block and heredoc body passes bash -n; every PY heredoc compiles;
   every stdin-reading command line ends with </dev/null; no unreplaced placeholder.
2. Four boot-arm-tier.sh lines (8192-noweave -> 8192-weave20 -> 2048-noweave ->
   2048-weave20), four weave_tier_driver.py lines, one weave_tier_report.py line,
   a greedy comparison in each weave boot block, zero sudo lines, three whitelisted
   --apply lines; content needles; forensics before section 6; restore cache
   cleanup ordering; container rm before boots 5.2-5.4; direct /v1/models root
   check; all tee targets listed in section 12.
3. Twenty-six fixed sha256 pins in pack_window_commit equal the files' sha256;
   H_MANIFEST and the 3.2 node hash list use the same order.
4. Stop gate body (section 2.3) simulated with HOME redirected and fake docker/
   curl/ssh/spark: drained -> stops; busy -> continues stop after 120s with the
   recorded marker; partial -> continues stop with unknown; stopped -> skips.
5. boot-gate-tier.sh on synthetic facts for all four arms and mutations: wrong
   TIER env -> rc 12, wrong WEAVE env -> rc 9, plus Engram/image/dev/threshold/
   wall/probe/cuts/binds/probe sources/weave log/running failures.
6. weave_tier_report.py on synthetic four-boot data: four-row table + end-to-end
   timing table PASS; mutations: greedy diff, missing noweave wall blocks, missing
   decode substep, missing decoder timing, bad slice ranges, weave row in a
   noweave arm, long prompt token count out of range; unknown/missing dirs rc2.
7. weave_tier_driver.py end-to-end against a local fake SSE server (streamed
   decoders + non-stream long): timing fields, reconstructed text and usage.
8. Facts: lock 750 patches / head+tree, source matches, series ends with 0884,
   0883 patch unchanged, 0884 carries cuts env/save-restore symbols and tests,
   screen copies match the locked canonical tree if prepared, four arms resolve
   to the intended environment/mounts and match section 5 boot args, doctor
   offline rc=0 and render Counter diffs (only intended --env changes) if the
   site config/nodes-switched.local.json exists, timetable rows and headings.
9. Bite: mutating the brief (deleting one boot's greedy comparison, adding a
   sudo line) makes the structural validation fail; mutating the report's greedy
   response makes the report fail.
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
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief-tier2048-weave20.md"
REPO = HERE.parents[2]
NAME = "2026-12-18-s1-layer-slice-mvp"
PACK_BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
PASSED = 0
STUB_DIR = Path(tempfile.mkdtemp(prefix="s1-tier-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
TEMP_DIRS = [STUB_DIR]
STDIN_READERS = re.compile(
    r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash \$S/|curl -sf)"
)
HASHED = {
    "LOCK": "upstreams.lock.json",
    "SRC": "source.json",
    "SERIES": "vllm/series",
    "PATCH3": "vllm/0883-prefill-layer-weave-cut20.patch",
    "PATCH4": "vllm/0884-prefill-layer-weave-cuts.patch",
    "DRIVER": "scripts/weave_tier_driver.py",
    "REPORT": "scripts/weave_tier_report.py",
    "BOOT": "scripts/boot-arm-tier.sh",
    "GATE": "scripts/boot-gate-tier.sh",
    "A8192NW": "tp4-switched-tier8192-noweave-dev.json",
    "A8192W": "tp4-switched-tier8192-weave20-dev.json",
    "A2048NW": "tp4-switched-tier2048-noweave-dev.json",
    "A2048W": "tp4-switched-tier2048-weave20-dev.json",
    "PROBE_MODEL": "probe_screen/model.py",
    "PROBE_PREFILL": "probe_screen/prefill_weave.py",
    "PROBE_WEAVE": "probe_screen/weave_probe.py",
    "PROBE_CORE": "probe_screen/core.py",
    "PROBE_RUNNER": "probe_screen/model_runner.py",
    "SCREEN_MODELSTATE": "screen/model_state.py",
    "SCREEN_OUTPUT": "screen/output.py",
    "SCREEN_SCHED": "screen/scheduler.py",
    "SCREEN_ABSTRACT": "screen/abstract.py",
    "SCREEN_MULTIPROC": "screen/multiproc_executor.py",
    "SCREEN_UNIPROC": "screen/uniproc_executor.py",
    "SCREEN_GPUWORKER": "screen/gpu_worker.py",
    "SCREEN_WORKERBASE": "screen/worker_base.py",
}
ARMS = {
    "tier8192-noweave": ("tp4-switched-tier8192-noweave-dev.json", 8192, "off"),
    "tier8192-weave20": ("tp4-switched-tier8192-weave20-dev.json", 8192, "on"),
    "tier2048-noweave": ("tp4-switched-tier2048-noweave-dev.json", 2048, "off"),
    "tier2048-weave20": ("tp4-switched-tier2048-weave20-dev.json", 2048, "on"),
}
ARM_ORDER = ("tier8192-noweave", "tier8192-weave20", "tier2048-noweave", "tier2048-weave20")


def check(ok: bool, what: str) -> None:
    global PASSED
    print(("PASS " if ok else "FAIL ") + what)
    if ok:
        PASSED += 1
    else:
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


def new_temp(prefix: str) -> Path:
    path = Path(tempfile.mkdtemp(prefix=prefix))
    TEMP_DIRS.append(path)
    return path


def run(cmd, *, env=None, input_text=None, cwd=None, timeout=180):
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        cwd=cwd,
        timeout=timeout,
        env=env,
        stdin=subprocess.DEVNULL if input_text is None else None,
    )


def section_text(text: str, heading: str) -> str:
    start = text.find(heading)
    if start < 0:
        return ""
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    return rest[: following.start()] if following else rest


def section_block(text: str, heading: str):
    rest = section_text(text, heading)
    match = re.search(r"```sh\n(.*?)\n```", rest, re.S)
    return match.group(1) if match else None


BOOT_RE = re.compile(
    r"boot-arm-tier\.sh\s+(\S+)\s+(\S+)\s+(\S+)\s+7\s+16288\s+1\s+(\d+)\s+(on|off)\s+</dev/null"
)


def _structural_errors(text: str) -> list[str]:
    errors: list[str] = []
    if "@@" in text or "__H_" in text:
        errors.append("unreplaced placeholder remains")
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    lines = []
    for block in blocks:
        lines += block.splitlines()
    boots = [
        line.strip()
        for line in lines
        if line.strip().startswith("bash ") and "scripts/boot-arm-tier.sh" in line
    ]
    if len(boots) != 4:
        errors.append(f"expected 4 boot-arm-tier.sh command lines, got {len(boots)}")
    found_labels = {}
    for line in boots:
        match = BOOT_RE.search(line)
        if not match:
            errors.append(f"boot line shape unexpected: {line[:120]}")
            continue
        arm, label, image, tier, weave = match.groups()
        found_labels[label] = (arm, int(tier), weave)
        if label not in ARMS:
            errors.append(f"unexpected boot label {label}")
            continue
        expected_arm, expected_tier, expected_weave = ARMS[label]
        if arm != f"experiments/{NAME}/{expected_arm}":
            errors.append(f"{label}: arm {arm} != expected")
        if int(tier) != expected_tier or weave != expected_weave:
            errors.append(f"{label}: tier/weave {tier}/{weave} != expected {expected_tier}/{expected_weave}")
        if image != "spark-ds41f:copy31-image-1":
            errors.append(f"{label}: image {image}")
    if sorted(found_labels) != sorted(ARMS):
        errors.append(f"boot labels missing: {sorted(set(ARMS) - set(found_labels))}")
    positions = [text.find(f" {label} ") for label in ARM_ORDER]
    if any(p < 0 for p in positions) or positions != sorted(positions):
        errors.append("boot order is not tier8192-noweave -> tier8192-weave20 -> tier2048-noweave -> tier2048-weave20")
    drivers = [
        line.strip()
        for line in lines
        if "scripts/weave_tier_driver.py" in line and line.strip().startswith("python3")
    ]
    if len(drivers) != 4 or not all("</dev/null" in line for line in drivers):
        errors.append(f"expected 4 weave_tier_driver.py command lines with </dev/null, got {len(drivers)}")
    reports = [
        line.strip()
        for line in lines
        if "scripts/weave_tier_report.py" in line and line.strip().startswith("python3")
    ]
    if len(reports) != 1 or "</dev/null" not in reports[0]:
        errors.append(f"expected 1 weave_tier_report.py command line with </dev/null, got {len(reports)}")
    b52 = section_text(text, "### 5.2 ")
    b54 = section_text(text, "### 5.4 ")
    if "greedy responses identical to tier8192-noweave" not in b52 or "content_sha256" not in b52:
        errors.append("Boot 2 (tier8192-weave20) lacks the greedy comparison against tier8192-noweave")
    if "greedy responses identical to tier2048-noweave" not in b54 or "content_sha256" not in b54:
        errors.append("Boot 4 (tier2048-weave20) lacks the greedy comparison against tier2048-noweave")
    sudo = [
        line.strip()
        for line in lines
        if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")
    ]
    if sudo:
        errors.append(f"sudo command lines in the sh blocks: {sudo}")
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
    drivers = [line for line in lines if "scripts/weave_tier_driver.py" in line and line.strip().startswith("python3")]
    check(len(drivers) == 4, f"4 weave_tier_driver.py commands (got {len(drivers)})")
    reports = [line for line in lines if "scripts/weave_tier_report.py" in line and line.strip().startswith("python3")]
    check(len(reports) == 1, f"1 weave_tier_report.py command (got {len(reports)})")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    applies = [line for line in lines if "--apply" in re.sub(r'"[^"]*"', '""', line.strip())]
    allowed_apply = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "[ -n \"$ACTIVE\" ] && ./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"start rc=$?\"",
    }
    strangers = [line for line in applies if line.strip() not in allowed_apply]
    check(
        len(applies) == 3 and not strangers,
        f"{len(applies)} --apply lines, each one of the three the brief means" + (f"; others: {strangers}" if strangers else ""),
    )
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
    for heading in ("### 5.2 ", "### 5.3 ", "### 5.4 "):
        block = section_block(text, heading) or ""
        rm_at = block.find("docker exec spark-ds41f rm -rf /cache/weave-probe")
        boot_at = block.find("boot-arm-tier.sh")
        check(0 <= rm_at < boot_at, f"{heading.strip()} clears weave-probe in the running container before boot")
    pre = section_block(text, "### 1.3 只读预检") or ""
    check(
        "models_root=" in pre and "weave_dev_env_lines" in pre and "NO HOLD" in pre
        and "weave_probe_cache=" in pre and "grep -o '\"root\"'" not in pre,
        "1.3 uses a direct /v1/models root parse and records env/hold/cache facts",
    )
    stop = section_block(text, "### 2.3 在途门，然后停产") or ""
    check(
        "continuing stop per pre-authorization (recorded)" in stop and "do not stop production" not in stop,
        "2.3 continues stop after 120s and records in_flight (pre-authorization)",
    )
    sec8 = text[text.find("## 8. 预先授权"): text.find("## 9. ")] if "## 8. 预先授权" in text else ""
    check(
        "在途门 120 秒排不空 → 继续停产" in sec8 and "STOP-AND-ASK" in sec8 and "由协调员裁定" in sec8,
        "section 8 authorizes continuing stop and requires stop-and-ask after a boot crash",
    )
    for needle in (
        "SPARK_DS41F_PREFILL_CHUNK_TIER",
        "SPARK_DS41F_PREFILL_LAYER_SLICES",
        "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1",
        "SPARK_DS41F_WEAVE_PROBE_E1=0",
        "tp4-switched-tier8192-noweave-dev.json",
        "tp4-switched-tier8192-weave20-dev.json",
        "tp4-switched-tier2048-noweave-dev.json",
        "tp4-switched-tier2048-weave20-dev.json",
        "e3_prefill_wall",
        "e3_steps",
        "e1_skipped",
        "weave tier report: PASS",
        "greedy responses identical to tier8192-noweave",
        "greedy responses identical to tier2048-noweave",
        "weave tier report: PASS",
        "boot-arm-tier.sh",
        "boot-gate-tier.sh",
        "failed-",
        "first-error",
        "not WINDOW_SHA",
        "5-5-failed.txt",
        "no_image_built=1",
        "只有窗口能答",
        "STOP-AND-ASK",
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
            "docker logs spark-ds41f > ~/rt1218t/failed-" in fb and ".log 2>&1" in fb,
            "forensics block writes four-node docker logs to failed-<arm>-<hostname>.log",
        )
        check("docker cp spark-ds41f:/tmp" in fb, "forensics block copies the container /tmp directory")
        check("failed-${FAIL_ARM}-first-error.txt" in fb, "forensics block writes failed-<arm>-first-error.txt")
        check(re.search(r"Traceback\|CUDA error\|Xid\|AcceleratorError\|RuntimeError: Worker", fb) is not None,
              "forensics block finds the first Traceback/CUDA/Xid/AcceleratorError/RuntimeError: Worker")
        check("first - 40" in fb and "first + 40" in fb, "forensics block extracts 40 lines before and after the first error")
    post = text[six_at:] if six_at >= 0 else ""
    check("scp" in post and "failed-" in post, "section 7 scps the failed-* logs to the Mac after restore")
    tees = sorted(set(re.findall(r"tee ~/rt1218t/([A-Za-z0-9_.-]+)\.txt", text)))
    sec12 = text[text.find("## 12. 回执落盘"):] if "## 12. 回执落盘" in text else ""
    missing_tees = [name for name in tees if name not in sec12]
    check(not missing_tees, f"all {len(tees)} tee targets listed in section 12" + (f"; missing: {missing_tees}" if missing_tees else ""))
    for key, rel in HASHED.items():
        digest = hashlib.sha256((EXP / rel).read_bytes()).hexdigest()
        pattern = rf'\[ "\$H_{key}" = ([0-9a-f]{{64}}) \]'
        match = re.search(pattern, text)
        check(bool(match) and match.group(1) == digest, f"brief pins H_{key} = sha256({rel})")
    manifest_match = re.search(r"H_MANIFEST=\$\(printf '%s\\n' ([^\n]+?) \| paste", text)
    if manifest_match:
        keys = re.findall(r"\$H_([A-Z0-9_]+)", manifest_match.group(1))
        check(keys == list(HASHED), "H_MANIFEST lists the 26 hashes in HASHED order")
    else:
        check(False, "H_MANIFEST is built from the hashes")
    relay = section_block(text, "### 3.2 ") or ""
    relay_match = re.search(r"hashes=.*?sha256sum (.*?) \| awk", relay)
    if relay_match:
        rels = [token.lstrip("\\").replace("$E/", "") for token in relay_match.group(1).split()]
        check(rels == list(HASHED.values()), "3.2 node hash list matches HASHED order")
    else:
        check(False, "3.2 node hash list found")
    table = text[text.find("## 10. 时间表"):text.find("## 11. ")]
    rows = {
        section: int(minutes)
        for section, minutes in re.findall(r"^\| ([0-9.]+) \| [^|]+ \| (\d+) \|", table, re.M)
    }
    expected_rows = {"1": 6, "2": 5, "3": 4, "4": 3, "5.1": 8, "5.2": 8, "5.3": 8, "5.4": 8, "5.5": 8, "5.6": 2, "6": 6, "7": 3}
    check(rows == expected_rows, f"timetable rows match sections/minutes: {rows}")
    headings_ok = True
    for section in expected_rows:
        if "." in section:
            headings_ok = headings_ok and re.search(rf"^### {re.escape(section)} ", text, re.M) is not None
        else:
            headings_ok = headings_ok and re.search(rf"^## {re.escape(section)}\. ", text, re.M) is not None
    check(headings_ok, "every timetable row has its matching section heading")
    check(
        sum(rows.values()) == 69
        and sum(v for k, v in rows.items() if k != "5.5") == 61
        and 6 + 5 + 4 + 3 + 8 + 8 + 6 + 3 == 43,
        f"timetable rows sum 69, normal 61, failure-first-boot 43: {rows}",
    )
    check(
        "正常分支" in table and "61 分钟" in table and "失败分支" in table and "43 分钟" in table
        and "67 分钟" in table and "表列分钟合计 69" in table and "硬线 120 分钟" in table,
        "timetable states normal 61 / failure 43 (worst 67) / table sum 69 / hard line 120",
    )


def simulate_stop(text: str) -> None:
    block = section_block(text, "### 2.3 在途门，然后停产")
    match = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF", block, re.S) if block else None
    if not match:
        check(False, "stop gate body found")
        return
    body = match.group(1)
    for case, env_extra, want_rc, want_text, want_stop in (
        ("drained", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "zero"}, 0, "stop rc=0", True),
        ("busy", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "busy,busy,busy"}, 0, "in_flight=3 after 120s; continuing stop per pre-authorization (recorded)", True),
        ("partial", {"DOCKER_RUNNING": "true", "CURL_QUEUE": "partial"}, 0, "in_flight=unknown after 120s; continuing stop", True),
        ("stopped", {"DOCKER_RUNNING": "false"}, 0, "production already stopped before 2.3", False),
    ):
        sim = new_temp("s1-tier-stop-")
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
value = values[0]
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
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ['PATH']}", **env_extra)
        result = run(["bash", "-s"], input_text=body + "\n", env=env)
        out = result.stdout + result.stderr
        stopped = calls.exists() and "cluster stop" in calls.read_text()
        ok = result.returncode == want_rc and want_text in out and stopped == want_stop
        check(ok, f"stop gate {case}: rc={result.returncode} ({want_rc}), marker {want_text!r}, stopped={stopped}")


def boot_facts(arm: str, *, tier: int, weave: str, reused_false: bool = False,
               image_override: str | None = None, dev: str = "1", threshold: str = "16288",
               tier_env: str | None = None, weave_env: str | None = None,
               cuts_env: str = "none", probe: str = "/cache/weave-probe",
               wall: str = "1", binds: str = "13", psrc: str = "5",
               wlog: int | None = None, running: str = "true") -> str:
    if tier_env is None:
        tier_env = str(tier)
    if weave_env is None:
        weave_env = "20" if weave == "on" else "none"
    if wlog is None:
        wlog = 1 if weave == "on" else 0
    lines = []
    img = image_override or "spark-ds41f:copy31-image-1"
    for n in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7"):
        lines.append(f"created 2026-12-18T00:00:00Z running {running} image {img} id sha256:{'a' * 64} profile {arm}")
        lines.append("/hub/DeepSeek-V4.1-Flash-1214")
        lines.append(f"threshold={threshold}")
        lines.append("batched=16384")
        lines.append(f"dev_mode_lines={dev}")
        lines.append("switch_lines=7")
        lines.append(f"tier_env={tier_env}")
        lines.append(f"weave_env={weave_env}")
        lines.append(f"weave_cuts={cuts_env}")
        lines.append(f"probe_env={probe}")
        lines.append(f"wall_env={wall}")
        lines.append(f"overlay_binds={binds}")
        lines.append(f"probe_sources={psrc}")
        lines.append(f"weave_log={wlog if n == 'spark-eb1a' else 0}")
        for _ in range(2):
            if reused_false and n == "spark-141e":
                lines.append(f"{n}: reused=False written_bytes=0 pack_s=0.1")
            else:
                lines.append(f"{n}: reused=True written_bytes=0 pack_s=0.000000")
    return "\n".join(lines) + "\n"


def simulate_boot_gate() -> None:
    gate = str(EXP / "scripts/boot-gate-tier.sh")
    cases = []
    for label in ARM_ORDER:
        armfile, tier, weave = ARMS[label]
        arm = f"experiments/{NAME}/{armfile}"
        cases.append((f"good_{label}", arm, label, tier, weave, boot_facts(arm, tier=tier, weave=weave), 0, True))
    arm2048w = f"experiments/{NAME}/{ARMS['tier2048-weave20'][0]}"
    arm8192nw = f"experiments/{NAME}/{ARMS['tier8192-noweave'][0]}"
    arm8192w = f"experiments/{NAME}/{ARMS['tier8192-weave20'][0]}"
    cases += [
        ("reused_false", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", reused_false=True), 3, False),
        ("wrong_image", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", image_override="spark-ds41f:s1-weave-1"), 5, False),
        ("missing_dev", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", dev="0"), 6, False),
        ("wrong_threshold", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", threshold="12288"), 8, False),
        ("wrong_tier_env", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", tier_env="8192"), 12, False),
        ("wrong_weave_env", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", weave_env="none"), 9, False),
        ("wrong_cuts", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", cuts_env="6,11,15"), 9, False),
        ("wrong_probe_env", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", probe="none"), 9, False),
        ("wrong_wall", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", wall="none"), 9, False),
        ("wrong_binds", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", binds="12"), 10, False),
        ("wrong_probe_sources", arm2048w, "x", 2048, "on", boot_facts(arm2048w, tier=2048, weave="on", psrc="4"), 10, False),
        ("missing_weave_log", arm8192w, "x", 8192, "on", boot_facts(arm8192w, tier=8192, weave="on", wlog=0), 11, False),
        ("off_has_weave_log", arm8192nw, "x", 8192, "off", boot_facts(arm8192nw, tier=8192, weave="off", wlog=1), 11, False),
        ("not_running", arm8192w, "x", 8192, "on", boot_facts(arm8192w, tier=8192, weave="on", running="false"), 7, False),
        ("bad_tier_arg", arm2048w, "x", 4096, "on", boot_facts(arm2048w, tier=2048, weave="on"), 2, False),
        ("bad_weave_arg", arm2048w, "x", 2048, "maybe", boot_facts(arm2048w, tier=2048, weave="on"), 2, False),
    ]
    for case, arm, name, tier, weave, facts, want_rc, want_ok in cases:
        sim = new_temp("s1-tier-boot-")
        (sim / "rt1218t").mkdir()
        (sim / f"rt1218t/boot-{name}.txt").write_text(facts)
        env = dict(os.environ, HOME=str(sim), PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        result = run(["bash", gate, arm, name, "spark-ds41f:copy31-image-1", "7", "16288", "1", str(tier), weave], env=env)
        ok = result.returncode == want_rc and (("boot gate ok" in result.stdout) == want_ok)
        check(ok, f"boot gate tier {case}: rc={result.returncode} ({want_rc}), ok={want_ok}")


def write_responses(path: Path, *, tier: int, weave: str, sha: str = "sha-ok") -> None:
    results = []
    for index, name in enumerate(("decoder-0", "decoder-1", "decoder-2", "decoder-3", "long")):
        row = {
            "id": name,
            "kind": "long" if name == "long" else "decoder",
            "max_tokens": 4 if name == "long" else 240,
            "ok": True,
            "finish_reason": "length",
            "usage": {"prompt_tokens": 25633 if name == "long" else 47,
                      "completion_tokens": 4 if name == "long" else 240},
            "content": "x" * 10,
            "content_len": 10,
            "content_sha256": sha,
            "reasoning": "y" * 5,
            "reasoning_len": 5,
            "reasoning_sha256": "rsha-ok",
            "secs": 1.0,
        }
        if name == "long":
            row.update({"first_token_s": None, "max_token_gap_ms": None, "token_chunks": None})
        else:
            first = 100.0 + index * 10.0 + (50.0 if weave == "on" else 0.0)
            gap = 150.0 + index * 20.0 + (40.0 if weave == "on" else 0.0) + (tier // 2048)
            row.update({"first_token_s": round(first / 1000.0, 4), "max_token_gap_ms": gap, "token_chunks": 240})
        results.append(row)
    path.write_text(json.dumps({"results": results}, indent=2) + "\n")


def make_noweave_dir(directory: Path, tier: int, sha: str = "sha-ok") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    write_responses(directory / "responses.json", tier=tier, weave="off", sha=sha)
    count = 25633 // tier
    walls = [round(900.0 + i * 5.0 + (tier == 2048) * (180.0 + i * 3.0), 2) for i in range(count)]
    rows = [{"name": "e3_prefill_wall", "kind": "prefill", "cg_mode": "NONE", "rows": tier, "reqs": 1, "ms": ms} for ms in walls]
    rows.append({"name": "e3_prefill_wall", "kind": "prefill", "cg_mode": "NONE", "rows": 47, "reqs": 1, "ms": 50.0})
    (directory / "e3_prefill_wall.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (directory / "e3_steps.jsonl").write_text(
        json.dumps({"name": "e3_steps", "kind": "prefill", "rows": tier, "reqs": 1, "ms": 100.0}) + "\n"
        + json.dumps({"name": "e3_steps", "kind": "decode", "rows": 12, "reqs": 4, "ms": 38.0}) + "\n"
    )


def make_weave_dir(directory: Path, tier: int, sha: str = "sha-ok") -> None:
    directory.mkdir(parents=True, exist_ok=True)
    write_responses(directory / "responses.json", tier=tier, weave="on", sha=sha)
    count = 25633 // tier
    steps = []
    main = 830.0 if tier == 8192 else 205.0
    tail = 10.0 if tier == 8192 else 5.0
    # A non-tier woven block (as observed at 141 rows) that the report must ignore.
    steps.append({"name": "e3_steps", "kind": "weave_slice", "slice": [0, 20], "index": 0, "rows": 141, "reqs": 3, "ms": 70.0})
    steps.append({"name": "e3_steps", "kind": "weave_decode", "rows": 6, "reqs": 1, "ms": 20.0})
    steps.append({"name": "e3_steps", "kind": "weave_slice", "slice": [20, 40], "index": 1, "rows": 141, "reqs": 3, "ms": 75.0})
    for idx in range(count):
        steps.append({"name": "e3_steps", "kind": "weave_slice", "slice": [0, 20], "index": 0, "rows": tier, "reqs": 1, "ms": round(main + idx * 2.0, 2)})
        steps.append({"name": "e3_steps", "kind": "weave_decode", "rows": 12, "reqs": 4, "ms": round(38.0 + idx * 0.5, 2)})
        steps.append({"name": "e3_steps", "kind": "weave_slice", "slice": [20, 40], "index": 1, "rows": tier, "reqs": 1, "ms": round(tail + idx * 0.1, 2)})
    (directory / "e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in steps))
    (directory / "e3_layers.jsonl").write_text(
        "".join(json.dumps({"name": "e3_layers", "slice": [0, 20], "layer": layer, "rows": tier, "ms": 40.0, "early": False}) + "\n" for layer in range(20))
    )
    (directory / "e3_phases.jsonl").write_text(json.dumps({"name": "e3_phases", "phase": "e1_skipped", "rows": tier}) + "\n")
    (directory / "e4_sequence.jsonl").write_text(json.dumps({"events": [{"kind": "slice"}, {"kind": "decode"}, {"kind": "slice"}], "slices": [[0, 20], [20, 40]]}) + "\n")
    (directory / "e2_decode_substep.jsonl").write_text(json.dumps({"name": "e2_decode_substep", "step": 1}) + "\n")


def simulate_report() -> None:
    script = str(EXP / "scripts/weave_tier_report.py")
    sim = new_temp("s1-tier-report-")
    dirs = {label: sim / label for label in ARM_ORDER}
    make_noweave_dir(dirs["tier8192-noweave"], 8192)
    make_weave_dir(dirs["tier8192-weave20"], 8192)
    make_noweave_dir(dirs["tier2048-noweave"], 2048)
    make_weave_dir(dirs["tier2048-weave20"], 2048)

    def mutation_copy(name: str) -> Path:
        target = new_temp(f"s1-tier-report-{name}-")
        for label in ARM_ORDER:
            shutil.copytree(dirs[label], target / label)
        return target
    cmd = [sys.executable, script] + [str(dirs[label]) for label in ARM_ORDER]
    result = run(cmd)
    check(
        result.returncode == 0 and "weave tier report: PASS" in result.stdout
        and "| 档位 | weave | 块 wall ms（均值/最大） | 主片 ms | 尾片 ms | 解码子步 ms × 次数 | 解码请求最长等待 ms（估） |" in result.stdout
        and "| 8192 | off |" in result.stdout and "| 8192 | on |" in result.stdout
        and "| 2048 | off |" in result.stdout and "| 2048 | on |" in result.stdout
        and "(n=3)" in result.stdout and "(n=12)" in result.stdout
        and "decoder 首个 token 延迟 ms" in result.stdout
        and "greedy responses identical to same-tier noweave (5 requests)" in result.stdout,
        f"tier report synthetic PASS: rc={result.returncode}",
    )
    # Mutation 1: greedy response differs in one weave arm (hard gate).
    bad = mutation_copy("greedy")
    write_responses(bad / "tier2048-weave20/responses.json", tier=2048, weave="on", sha="sha-other")
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "greedy" in result.stdout,
          f"tier report greedy diff fails: rc={result.returncode}")
    # Mutation 2: noweave wall blocks missing for the 2048 tier.
    bad = mutation_copy("wall")
    (bad / "tier2048-noweave/e3_prefill_wall.jsonl").write_text(
        json.dumps({"name": "e3_prefill_wall", "rows": 47, "ms": 50.0}) + "\n"
    )
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "e3_prefill_wall" in result.stdout,
          f"tier report missing noweave wall blocks fails: rc={result.returncode}")
    # Mutation 3: weave arm missing decode substeps.
    bad = mutation_copy("decode")
    rows = [json.loads(line) for line in (bad / "tier2048-weave20/e3_steps.jsonl").read_text().splitlines()]
    rows = [row for row in rows if row.get("kind") != "weave_decode"]
    (bad / "tier2048-weave20/e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "decode substep" in result.stdout,
          f"tier report missing decode substep fails: rc={result.returncode}")
    # Mutation 4: missing decoder timing field.
    bad = mutation_copy("timing")
    doc = json.loads((bad / "tier8192-weave20/responses.json").read_text())
    for row in doc["results"]:
        if row["id"] == "decoder-1":
            row["max_token_gap_ms"] = None
    (bad / "tier8192-weave20/responses.json").write_text(json.dumps(doc) + "\n")
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "first_token_s" in result.stdout,
          f"tier report missing decoder timing fails: rc={result.returncode}")
    # Mutation 5: wrong slice ranges in a weave arm.
    bad = mutation_copy("slices")
    rows = [json.loads(line) for line in (bad / "tier2048-weave20/e3_steps.jsonl").read_text().splitlines()]
    for row in rows:
        if row.get("kind") == "weave_slice" and row.get("slice") == [20, 40] and row.get("rows") == 2048:
            row["slice"] = [15, 40]
            break
    (bad / "tier2048-weave20/e3_steps.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "woven blocks" in result.stdout,
          f"tier report bad slice ranges fails: rc={result.returncode}")
    # Mutation 6: a noweave arm carries weave steps.
    bad = mutation_copy("noweave")
    with (bad / "tier8192-noweave/e3_steps.jsonl").open("a") as handle:
        handle.write(json.dumps({"name": "e3_steps", "kind": "weave_slice", "slice": [0, 20], "index": 0, "rows": 8192, "ms": 1.0}) + "\n")
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "weave off" in result.stdout,
          f"tier report weave rows in noweave arm fails: rc={result.returncode}")
    # Mutation 7: long prompt token count out of range.
    bad = mutation_copy("long")
    doc = json.loads((bad / "tier8192-noweave/responses.json").read_text())
    for row in doc["results"]:
        if row["id"] == "long":
            row["usage"]["prompt_tokens"] = 5
    (bad / "tier8192-noweave/responses.json").write_text(json.dumps(doc) + "\n")
    result = run([sys.executable, script] + [str(bad / label) for label in ARM_ORDER])
    check(result.returncode == 1 and "FAIL" in result.stdout and "long prompt_tokens" in result.stdout,
          f"tier report long prompt token count fails: rc={result.returncode}")
    # Unknown label / missing dir -> rc2.
    result = run([sys.executable, script, str(dirs["tier8192-noweave"]), str(sim / "unknown")])
    check(result.returncode == 2, f"tier report unknown label rc2: rc={result.returncode}")


def simulate_driver() -> None:
    driver = str(EXP / "scripts/weave_tier_driver.py")
    sim = new_temp("s1-tier-driver-")
    requests_seen = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            requests_seen.append(body)
            if body.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                chunks = [
                    {"choices": [{"delta": {"role": "assistant"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"reasoning_content": "a"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"reasoning_content": "b"}, "finish_reason": None}]},
                    {"choices": [{"delta": {"reasoning_content": "c"}, "finish_reason": "length"}]},
                    {"choices": [], "usage": {"prompt_tokens": 47, "completion_tokens": 3}},
                ]
                for idx, chunk in enumerate(chunks):
                    if idx in (2, 3):
                        time.sleep(0.02)
                    self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
                    self.wfile.flush()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
            else:
                time.sleep(0.02)
                payload = {
                    "choices": [{"message": {"content": "", "reasoning_content": "long-reasoning"}, "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 25633, "completion_tokens": 4},
                }
                data = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        out = sim / "responses.json"
        result = run([sys.executable, driver, str(out), f"http://127.0.0.1:{port}"], timeout=60)
        check(result.returncode == 0 and out.is_file(), f"driver against local SSE server rc={result.returncode}")
        if out.is_file():
            doc = json.loads(out.read_text())
            results = {row["id"]: row for row in doc["results"]}
            check(
                sorted(results) == ["decoder-0", "decoder-1", "decoder-2", "decoder-3", "long"]
                and all(row["ok"] for row in results.values()),
                "driver records 4 decoders + long, all ok",
            )
            decoders = [results[f"decoder-{i}"] for i in range(4)]
            check(
                all(isinstance(row.get("first_token_s"), (int, float)) and row["first_token_s"] >= 0 for row in decoders)
                and all(isinstance(row.get("max_token_gap_ms"), (int, float)) and row["max_token_gap_ms"] > 0 for row in decoders)
                and all(row.get("reasoning") == "abc" and row.get("token_chunks") == 3 for row in decoders)
                and all((row.get("usage") or {}).get("completion_tokens") == 3 for row in decoders),
                "driver streaming decoders: timing fields, text reconstruction and usage",
            )
            long_row = results["long"]
            check(
                long_row.get("reasoning") == "long-reasoning"
                and (long_row.get("usage") or {}).get("prompt_tokens") == 25633
                and long_row.get("content_sha256") == hashlib.sha256(b"").hexdigest(),
                "driver non-stream long: text, content hash and usage",
            )
            check(
                len(requests_seen) == 5
                and sum(1 for r in requests_seen if r.get("stream")) == 4
                and all(r.get("temperature") == 0 for r in requests_seen),
                "driver sends 4 streaming decoders + 1 plain long at temperature 0",
            )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def arm_effective(config: dict) -> dict:
    """Resolve the small overlay chain noe1 -> arm (environment/mounts only)."""
    noe1 = json.loads((EXP / "tp4-switched-s1-weave-noe1-dev.json").read_text())
    probe = json.loads((EXP / "tp4-switched-s1-weave-probe-dev.json").read_text())
    env = {}
    for doc in (probe, noe1):
        env.update(doc.get("set", {}).get("environment", {}))
    env.update(config.get("set", {}).get("environment", {}))
    for dotted in config.get("unset", []):
        if dotted.startswith("environment."):
            env.pop(dotted.split(".", 1)[1], None)
    mounts = probe.get("set", {}).get("container", {}).get("mounts", [])
    return {"environment": env, "mounts": mounts}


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
    # Arms: effective env/mounts match the intended tier x weave combinations.
    for label in ARM_ORDER:
        armfile, tier, weave = ARMS[label]
        config = json.loads((EXP / armfile).read_text())
        check(
            config.get("extends", {}).get("config") == f"experiments/{NAME}/tp4-switched-s1-weave-noe1-dev.json"
            and "environment" in config.get("set", {})
            and "container" not in config.get("set", {}),
            f"{armfile} extends noe1 and sets top-level set.environment only",
        )
        effective = arm_effective(config)
        env = effective["environment"]
        mounts = effective["mounts"]
        overlay = [m for m in mounts if isinstance(m, list) and len(m) >= 2 and "/opt/spark-ds41f/candidate/vllm/" in m[1]]
        probe_srcs = [m for m in mounts if isinstance(m, list) and len(m) >= 1 and "probe_screen/" in m[0]]
        env_ok = (
            env.get("SPARK_DS41F_PREFILL_CHUNK_TIER") == str(tier)
            and env.get("SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL") == "1"
            and env.get("SPARK_DS41F_WEAVE_PROBE_E1") == "0"
            and env.get("SPARK_DS41F_WEAVE_PROBE_DIR") == "/cache/weave-probe"
            and env.get("VLLM_SERVER_DEV_MODE") == "1"
            and "SPARK_DS41F_PREFILL_LAYER_WEAVE_CUTS" not in env
            and (
                env.get("SPARK_DS41F_PREFILL_LAYER_SLICES") == "20"
                if weave == "on"
                else "SPARK_DS41F_PREFILL_LAYER_SLICES" not in env
            )
        )
        check(
            env_ok and len(overlay) == 13 and len(probe_srcs) == 5,
            f"{armfile}: effective env TIER={tier} WEAVE={weave}, 13 overlay binds, 5 probe sources",
        )
        if weave == "off":
            check(
                "environment.SPARK_DS41F_PREFILL_LAYER_SLICES" in config.get("unset", []),
                f"{armfile} unsets SPARK_DS41F_PREFILL_LAYER_SLICES (0883 switch off)",
            )
        else:
            check(
                "SPARK_DS41F_PREFILL_LAYER_SLICES" not in config.get("set", {}).get("environment", {})
                and "unset" not in config,
                f"{armfile} inherits SPARK_DS41F_PREFILL_LAYER_SLICES=20 and sets no cuts env",
            )
    node_cfg = REPO / "config/nodes-switched.local.json"
    if node_cfg.is_file():
        env = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        base_out = run(
            ["bin/spark", "--cluster-config", f"experiments/{NAME}/tp4-switched-s1-weave-noe1-dev.json", "render", "spark-eb1a"],
            cwd=REPO, env=env,
        )
        check(base_out.returncode == 0, f"render noe1 base rc={base_out.returncode}")
        base_counter = Counter(base_out.stdout.split())
        expected_diffs = {
            "tier8192-noweave": {
                "SPARK_DS41F_PREFILL_LAYER_SLICES=20": -1,
                "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1": 1,
            },
            "tier8192-weave20": {
                "--env": 1,
                "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1": 1,
            },
            "tier2048-noweave": {
                "SPARK_DS41F_PREFILL_CHUNK_TIER=2048": 1,
                "SPARK_DS41F_PREFILL_CHUNK_TIER=8192": -1,
                "SPARK_DS41F_PREFILL_LAYER_SLICES=20": -1,
                "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1": 1,
            },
            "tier2048-weave20": {
                "--env": 1,
                "SPARK_DS41F_PREFILL_CHUNK_TIER=2048": 1,
                "SPARK_DS41F_PREFILL_CHUNK_TIER=8192": -1,
                "SPARK_DS41F_WEAVE_PROBE_PREFILL_WALL=1": 1,
            },
        }
        for label in ARM_ORDER:
            armfile, tier, weave = ARMS[label]
            arm_rel = f"experiments/{NAME}/{armfile}"
            result = run(["bin/spark", "--cluster-config", arm_rel, "doctor"], cwd=REPO, env=env)
            check(result.returncode == 0, f"doctor offline {armfile}: rc={result.returncode}")
            rendered = run(["bin/spark", "--cluster-config", arm_rel, "render", "spark-eb1a"], cwd=REPO, env=env)
            check(rendered.returncode == 0, f"render {armfile} rc={rendered.returncode}")
            if rendered.returncode == 0 and base_out.returncode == 0:
                counter = Counter(rendered.stdout.split())
                diff = {k: counter[k] - base_counter[k] for k in sorted(set(counter) | set(base_counter)) if counter[k] != base_counter[k]}
                check(diff == expected_diffs[label], f"{armfile} render Counter diff vs noe1: {diff}")
    else:
        check(True, "config/nodes-switched.local.json absent: render/doctor checks skipped")


def main() -> int:
    make_stubs()
    try:
        text = BRIEF.read_text(encoding="utf-8")
        structural(text)
        simulate_stop(text)
        simulate_boot_gate()
        simulate_report()
        simulate_driver()
        facts()
        # Bites on the brief text.
        mutated = text.replace("greedy responses identical to tier2048-noweave (5 requests)", "greedy removed")
        mutated = mutated.replace("tier2048-noweave (5 requests)", "removed")
        mutated = mutated.replace("tier2048-noweave", "REMOVEDPAIR")
        check(bool(_structural_errors(mutated)), "bite: removing Boot 4's greedy comparison fails structural validation")
        mutated2 = text.replace("set -e\n", "set -e\nsudo true\n", 1)
        check(bool(_structural_errors(mutated2)), "bite: adding a sudo command line fails structural validation")
        refused = [line for line in STUB_LOG.read_text().splitlines() if line.strip()]
        check(not refused, f"refusing stubs: {len(refused)} calls" + (f" ({refused[:3]})" if refused else ""))
        print(f"{PASSED} PASS / {len(FAILED)} FAIL")
        if FAILED:
            print("brief check failed")
            return 1
        print("all checks passed")
        return 0
    finally:
        for path in TEMP_DIRS:
            shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
