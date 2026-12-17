#!/usr/bin/env python3
"""Offline check of experiments/2026-12-18-decode-d1-d2-prep/window-brief.md.

usage: python3 experiments/2026-12-18-decode-d1-d2-prep/scripts/brief_check.py [BRIEF]

Nothing here reaches a node. ssh/scp/sftp/rsync refusing stubs are first on PATH; every refusal is listed.
Checks:
1. Every ```sh block and heredoc body passes bash -n; every PY heredoc compiles; every stdin-reading
   command line ends with </dev/null; no unreplaced @@ placeholder.
2. Six canonical determinism commands x 4 boots appear verbatim (24 lines), token_determinism_text lines
   carry --tokens 192 --long-lines 700 --wide, 4 suite commands carry the suite path and four flags and
   four labels, sudo command lines are 0, --apply lines are only the whitelisted ones.
3. The fourteen fixed sha256 literals in pack_window_commit equal the files' sha256.
4. The stop gate body runs with HOME redirected and fake docker/curl/ssh/bin/spark: drained -> stops;
   busy -> aborts without stopping; partial metrics -> aborts; already stopped -> skips.
5. boot-gate.sh on a good fact file and four mutated fact files (reused=False, wrong image, missing dev
   line, wrong threshold) exits 0/3/5/6/8 and prints no "boot gate ok" on failures.
6. Facts: lock differs from the copy31 lock in only the expected fields; source manifest fingerprint equals
   patchset_sha256(lock); patch_count=750; series includes copy31 + 0880 + 0881; patch files contain the
   expected files; config/release-tests.json gate has 175 files and the moe test; render token Counter
   difference between control-dev and candidate-dev is the image only; doctor offline on both dev arms is
   configuration OK; timetable rows sum to 171 and hard line is 280.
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
NAME = "2026-12-18-decode-d1-d2-prep"
BASE = "79bcacbfc6c59f7f27774a30dab8d9dacf708f76"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="decode-d1-d2-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
CANONICAL = [
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL",
]
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash \$S/)")
HASHED = {
    "BOOT": "scripts/boot-arm.sh",
    "GATE": "scripts/boot-gate.sh",
    "DETSAME": "scripts/det_same.py",
    "ARMGATE": "scripts/arm_gate.py",
    "STEP": "scripts/run-step.sh",
    "LOCK": "upstreams.lock.json",
    "CTRL": "tp4-switched-control-dev.json",
    "ARM": "tp4-switched-d1-d2-dev.json",
    "ARM0": "tp4-switched-d1-d2.json",
    "SRC": "source.json",
    "PATCH0": "vllm/0880-moe-down-compact-17-32.patch",
    "PATCH1": "vllm/0881-mhc-post-pre-wait-residual-product.patch",
    "SERIES": "vllm/series",
    "SUITE": "suites/screen-decode-d1-d2-eb1a.json",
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
        timeout=120, env=env, stdin=subprocess.DEVNULL if input_text is None else None,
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
    bodies = []
    lines = []
    for index, block in enumerate(blocks, 1):
        lines += block.splitlines()
        error = run(["bash", "-n"], input_text=block + "\n").stderr.strip()
        check(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            bodies.append(body)
            error = run(["bash", "-n"], input_text=body + "\n").stderr.strip()
            check(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = run([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"],
                            input_text=inner.group(1) + "\n").stderr.strip()
                check(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#") and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    check(bool(readers) and not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null"
          + (f"; naked: {naked[:3]}" if naked else ""))
    stripped = [re.sub(r"\s+> \S+ </dev/null\s*$", "", line.strip()) for line in lines]
    found = [line for line in stripped if line in CANONICAL]
    check(found == CANONICAL * 4, "the six determinism commands appear verbatim, four times, in order: "
          + str([CANONICAL.index(c) for c in found]))
    r6g = [line for line in lines if "token_determinism_text.py" in line and line.strip().startswith("python3")]
    check(len(r6g) == 8 and all("--tokens 192 --long-lines 700 --wide" in line for line in r6g),
          "all eight token_determinism_text.py lines carry --tokens 192 --long-lines 700 --wide")
    flags = "--compare none --allow-mismatch --cool-below 60 --cool-timeout 900"
    suite_path = "experiments/2026-12-18-decode-d1-d2-prep/suites/screen-decode-d1-d2-eb1a.json"
    suite = [line for line in lines if "bench --suite" in line]
    check(len(suite) == 4 and all(suite_path in line and flags in line for line in suite),
          f"4 suite commands, all with {suite_path} and {flags}")
    labels = sorted(re.search(r"--label (\S+)", line).group(1) for line in suite)
    check(labels == ["control-b1", "control-b2", "d1d2-b1", "d1d2-b2"], f"the four suite labels: {labels}")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    applies = [line for line in lines if "--apply" in re.sub(r'"[^"]*"', '""', line.strip())]
    allowed_apply = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"start rc=$?\"",
        "nohup setsid bash experiments/2026-12-18-decode-d1-d2-prep/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-18-decode-d1-d2-prep/tp4-switched-d1-d2.json build image --apply >/dev/null 2>&1 </dev/null &",
        "nohup setsid bash experiments/2026-12-18-decode-d1-d2-prep/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-18-decode-d1-d2-prep/tp4-switched-d1-d2.json build distribute --apply >/dev/null 2>&1 </dev/null &",
        "[ -n \"$ACTIVE\" ] && ./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    }
    strangers = [line for line in applies if line.strip() not in allowed_apply]
    check(len(applies) == 5 and not strangers, f"{len(applies)} --apply lines, each one of the five the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    for needle in ("只筛不升", "不做 promotion", "--tokens 192 --long-lines 700 --wide", "screen-decode-d1-d2-eb1a.json",
                   "只有窗口能答", "det-same-b1 rc", "screen gate: PASS", "HOLD_END", "不跑发布测试门",
                   "moe_down_compact_v41", "a3645bac26b9ffc31d7f38a9fff7caaad378a682", "f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab"):
        check(needle in text, f"the brief carries: {needle}")
    check("@@" not in text, "no unreplaced @@ placeholder remains")
    # fixed literal hashes in pack_window_commit
    for key, rel in HASHED.items():
        digest = hashlib.sha256((EXP / rel).read_bytes()).hexdigest()
        pattern = rf'\[ "\$H_{key}" = ([0-9a-f]{{64}}) \]'
        match = re.search(pattern, text)
        check(bool(match) and match.group(1) == digest, f"brief pins H_{key} = sha256({rel})")


def simulate_stop(text: str) -> None:
    block = section_block(text, "### 2.3 在途门，然后停产")
    match = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF", block, re.S)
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
        sim = Path(tempfile.mkdtemp(prefix="decode-stop-"))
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


def boot_facts(arm: str, image: str, *, reused_false: bool = False, image_override: str | None = None,
               dev: str = "1", threshold: str = "16288") -> str:
    lines = []
    img = image_override or image
    for n in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7"):
        lines.append(f"created 2026-12-18T00:00:00Z running true image {img} id sha256:{'a' * 64} profile {arm}")
        lines.append("/hub/DeepSeek-V4.1-Flash-1214")
        lines.append(f"threshold={threshold}")
        lines.append("batched=16384")
        lines.append(f"dev_mode_lines={dev}")
        lines.append("switch_lines=7")
        lines.append("tier8192=1")
        for _ in range(2):
            if reused_false and n == "spark-141e":
                lines.append(f"{n}: reused=False written_bytes=0 pack_s=0.1")
            else:
                lines.append(f"{n}: reused=True written_bytes=0 pack_s=0.000000")
    return "\n".join(lines) + "\n"


def simulate_boot_gate() -> None:
    arm = f"experiments/{NAME}/tp4-switched-d1-d2-dev.json"
    image = "spark-ds41f:decode-d1-d2-1"
    cases = [
        ("good", boot_facts(arm, image), 0, True),
        ("reused_false", boot_facts(arm, image, reused_false=True), 3, False),
        ("wrong_image", boot_facts(arm, image, image_override="spark-ds41f:copy31-image-1"), 5, False),
        ("missing_dev", boot_facts(arm, image, dev="0"), 6, False),
        ("wrong_threshold", boot_facts(arm, image, threshold="12288"), 8, False),
    ]
    for case, facts, want_rc, want_ok in cases:
        sim = Path(tempfile.mkdtemp(prefix="decode-boot-"))
        (sim / "rt1218d1d2").mkdir()
        (sim / "rt1218d1d2/boot-x.txt").write_text(facts)
        env = dict(os.environ, HOME=str(sim), PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        result = run(["bash", str(EXP / "scripts/boot-gate.sh"), arm, "x", image, "7", "16288", "1"], env=env)
        ok = result.returncode == want_rc and (("boot gate ok" in result.stdout) == want_ok)
        check(ok, f"boot gate {case}: rc={result.returncode} ({want_rc}), ok={want_ok}")
        shutil.rmtree(sim)


def facts() -> None:
    base_lock = json.loads((REPO / "experiments/2026-12-16-copy31-image/upstreams.lock.json").read_text())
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
    want = {"captured_at", "updated_at", "source_manifest", "generated_from_baseline",
            "sources.vllm.patch_series", "sources.vllm.patch_count",
            "sources.vllm.patch_head", "sources.vllm.expected_tree"}
    check(changed == want, f"lock diff vs copy31 lock: {sorted(changed)}")
    check(lock["generated_from_baseline"] == "2026-12-16-spark-ds41f-1214-copy31", "lock keeps generated_from_baseline = release baseline")
    check(lock["source_manifest"] == f"experiments/{NAME}/source.json", "lock source_manifest names this record")
    check(lock["sources"]["vllm"]["patch_series"] == f"experiments/{NAME}/vllm/series", "lock patch_series names this series")
    check(lock["sources"]["vllm"]["patch_count"] == 750, "lock patch_count 750")
    check(lock["sources"]["vllm"]["patch_head"] == "f22bb3283acd8c00ac5dc0e2ba7ece7c47ac0bab", "lock patch_head f22bb3283a")
    check(lock["sources"]["vllm"]["expected_tree"] == "a3645bac26b9ffc31d7f38a9fff7caaad378a682", "lock expected_tree a3645bac26")
    sys.path.insert(0, str(REPO))
    from spark_ds41f.build import patchset_sha256, read_series
    check(patchset_sha256(lock["sources"]["vllm"]) == src["vllm"]["patchset_sha256"], "source patchset_sha256 == patchset_sha256(lock)")
    check(src["vllm"]["patch_count"] == 750 and src["vllm"]["patch_head"] == lock["sources"]["vllm"]["patch_head"]
          and src["vllm"]["expected_tree"] == lock["sources"]["vllm"]["expected_tree"], "source manifest vllm fields match lock")
    names = read_series(EXP / "vllm/series")
    check(len(names) == 750 and names[0].endswith("0001-engram-projection-tp-padding.patch")
          and names[-2:] == ["0880-moe-down-compact-17-32.patch", "0881-mhc-post-pre-wait-residual-product.patch"],
          f"series expands to 750 patches ending with 0880/0881 (got {len(names)})")
    p0 = (EXP / "vllm/0880-moe-down-compact-17-32.patch").read_text()
    p1 = (EXP / "vllm/0881-mhc-post-pre-wait-residual-product.patch").read_text()
    check("def moe_down_compact_v41" in p0 and "test_moe_experts_compact_down_matches_old_path" in p0
          and "compact_down_17_32" in p0, "0880 patch adds compact down kernel, selection and tests")
    check("base[n * VEC + v] = cm[n]" in p1 and "pdl.chain()" in p1, "0881 patch moves the mhc_post residual product before the wait")
    rt = json.loads((REPO / "config/release-tests.json").read_text())
    gate = rt["gate"]
    check(len(gate) == 175 and "tests/kernels/moe/test_deepseek_v41_tilelang_moe.py" in gate,
          f"config/release-tests.json gate files: {len(gate)} (175 expected, moe test in gate)")
    # render and doctor (needs the ignored site node map)
    node_cfg = REPO / "config/nodes-switched.local.json"
    check(node_cfg.is_file(), "config/nodes-switched.local.json present for render/doctor")
    if node_cfg.is_file():
        def render(arm):
            r = run(["./bin/spark", "--cluster-config", arm, "render", "spark-eb1a"], cwd=REPO)
            if r.returncode:
                raise RuntimeError(r.stderr[:300])
            return Counter(r.stdout.split())
        ctrl = f"experiments/{NAME}/tp4-switched-control-dev.json"
        cand = f"experiments/{NAME}/tp4-switched-d1-d2-dev.json"
        a, b = render(ctrl), render(cand)
        diff = (b - a) + (a - b)
        check(set(diff) <= {"spark-ds41f:copy31-image-1", "spark-ds41f:decode-d1-d2-1", "spark.cluster-config"},
              f"render token difference only image/profile tokens: {sorted(diff)[:6]}")
        for label, arm in (("control-dev", ctrl), ("d1-d2-dev", cand), ("d1-d2", f"experiments/{NAME}/tp4-switched-d1-d2.json")):
            r = run(["./bin/spark", "--cluster-config", arm, "doctor"], cwd=REPO)
            check(r.returncode == 0 and "configuration OK" in r.stdout,
                  f"doctor offline {label}: rc={r.returncode} " + r.stdout.strip().splitlines()[-1])
    # timetable: sum minutes of rows and hard line
    rows = re.findall(r"^\| \d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)? \| [^|]+ \| (\d+) \|", BRIEF.read_text(), re.M)
    total = sum(int(x) for x in rows)
    check(total == 171, f"timetable rows sum to {total} (171 expected)")
    check("WINDOW_HARD_MIN=\"${WINDOW_HARD_MIN:-280}\"" in BRIEF.read_text(), "hard line defaults to 280")
    check("nodes_with_tree=4" in BRIEF.read_text() and "nodes_with_tag=4" not in BRIEF.read_text(), "image gate expectation names nodes_with_tree")


def main() -> int:
    make_stubs()
    os.environ["PATH"] = f"{STUB_DIR}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    static(text)
    simulate_stop(text)
    simulate_boot_gate()
    facts()
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"refusing stubs: {len(refused)} calls")
    for line in refused:
        print("  " + line)
    print(f"{len([x for x in FAILED])} FAIL" if FAILED else "all checks passed")
    shutil.rmtree(STUB_DIR, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
