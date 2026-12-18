#!/usr/bin/env python3
"""Offline check of experiments/2026-12-18-s2-decode-deadline/window-brief.md.

usage: python3 experiments/2026-12-18-s2-decode-deadline/scripts/brief_check.py [BRIEF]

Nothing here reaches a node. ssh/scp/sftp/rsync refusing stubs are first on PATH; every refusal is listed.
Checks:
1. Every ```sh block and heredoc body passes bash -n; every PY heredoc compiles; every stdin-reading
   command line ends with </dev/null; no unreplaced @@ placeholder.
2. Six canonical determinism commands x 4 boots appear verbatim (24 lines), token_determinism_text lines
   carry --tokens 192 --long-lines 700 --wide, four burst_replay.py commands carry their labels and
   expected deadline, one burst_make_replay.py line, boot-gate labels, sudo command lines are 0,
   --apply lines are only the whitelisted ones.
3. The fourteen fixed sha256 literals in pack_window_commit equal the files' sha256.
4. The stop gate body runs with HOME redirected and fake docker/curl/ssh/bin/spark: drained -> stops;
   busy -> aborts without stopping; partial metrics -> aborts; already stopped -> skips.
5. boot-gate.sh on good fact files (control and candidate) and six mutated fact files (reused=False,
   wrong image, missing dev line, wrong threshold, wrong deadline env, wrong guard env) exits
   0/0/3/5/6/8/9/9 and prints no "boot gate ok" on failures.
6. burst_gate.py on synthetic PASS, STOP and FAIL pairs prints PASS/STOP/FAIL with rc 0/3/1, and an
   incomplete pair exits 2.
7. Facts: lock differs from the release copy31 lock in only the expected fields; source manifest
   fingerprint equals patchset_sha256(lock); patch_count=749; series includes copy31 + 0882; patch
   files contain the expected files; config/release-tests.json gate has 175 files and the scheduler
   test; render token difference between control-dev and candidate-dev is the image + two deadline
   env tokens; doctor offline on the three arms is configuration OK; timetable rows sum to 138 and
   the hard line defaults to 240.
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
NAME = "2026-12-18-s2-decode-deadline"
BASE = "79bcacbfc6c59f7f27774a30dab8d9dacf708f76"
PACK_BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="s2-deadline-stubs-"))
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
    "BURSTGATE": "scripts/burst_gate.py",
    "BURSTMAKE": "scripts/burst_make_replay.py",
    "BURSTREPLAY": "scripts/burst_replay.py",
    "STEP": "scripts/run-step.sh",
    "LOCK": "upstreams.lock.json",
    "CTRL": "tp4-switched-control-dev.json",
    "ARM": "tp4-switched-s2-deadline-dev.json",
    "ARM0": "tp4-switched-s2-deadline.json",
    "SRC": "source.json",
    "PATCH": "vllm/0882-decode-deadline-cap-draft-rows.patch",
    "SERIES": "vllm/series",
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
    replay = [line for line in lines if "scripts/burst_replay.py" in line and line.strip().startswith("python3")]
    check(len(replay) == 4, f"4 burst_replay.py commands (got {len(replay)})")
    replay_args = sorted(re.search(r"burst_replay\.py (\S+) (\S+) ", line).groups()
                         for line in replay if "burst_replay.py" in line and re.search(r"burst_replay\.py (\S+) (\S+) ", line))
    check(replay_args == [("control-b1", "unset"), ("control-b2", "unset"),
                          ("s2deadline-b1", "96"), ("s2deadline-b2", "96")],
          f"burst_replay.py labels and expected deadlines: {replay_args}")
    make_replay = [line for line in lines if "burst_make_replay.py" in line and line.strip().startswith("python3")]
    check(len(make_replay) == 1, f"1 burst_make_replay.py line (got {len(make_replay)})")
    boots = [line for line in lines if "scripts/boot-arm.sh" in line and "tp4-switched-" in line]
    check(len(boots) == 4 and all("</dev/null" in line for line in boots),
          f"4 boot-arm.sh command lines (got {len(boots)})")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    applies = [line for line in lines if "--apply" in re.sub(r'"[^"]*"', '""', line.strip())]
    allowed_apply = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
        "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"start rc=$?\"",
        "nohup setsid bash experiments/2026-12-18-s2-decode-deadline/scripts/run-step.sh $R image ./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json build image --apply >/dev/null 2>&1 </dev/null &",
        "nohup setsid bash experiments/2026-12-18-s2-decode-deadline/scripts/run-step.sh $R distribute ./bin/spark --cluster-config experiments/2026-12-18-s2-decode-deadline/tp4-switched-s2-deadline.json build distribute --apply >/dev/null 2>&1 </dev/null &",
        "[ -n \"$ACTIVE\" ] && ./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    }
    strangers = [line for line in applies if line.strip() not in allowed_apply]
    check(len(applies) == 5 and not strangers, f"{len(applies)} --apply lines, each one of the five the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    for needle in ("只筛不升", "不做 promotion", "--tokens 192 --long-lines 700 --wide", "burst_gate.py",
                   "burst_replay.py", "只有窗口能答", "det-same-b1 rc", "burst gate: PASS", "HOLD_END",
                   "不跑发布测试门", "decode_enqueued_at",
                   "test_decode_deadline_trim_does_not_rewrite_a_pending_sink_step",
                   "request.spec_token_ids[:1]", "fa01b1313804423a701174874db129ac28449f89",
                   "8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96", PACK_BASE):
        check(needle in text, f"the brief carries: {needle}")
    check("@@" not in text, "no unreplaced @@ placeholder remains")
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
        sim = Path(tempfile.mkdtemp(prefix="s2-stop-"))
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
               dev: str = "1", threshold: str = "16288", deadline: str = "96", guard: str = "6") -> str:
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
        lines.append(f"deadline_env={deadline}")
        lines.append(f"guard_env={guard}")
        for _ in range(2):
            if reused_false and n == "spark-141e":
                lines.append(f"{n}: reused=False written_bytes=0 pack_s=0.1")
            else:
                lines.append(f"{n}: reused=True written_bytes=0 pack_s=0.000000")
    return "\n".join(lines) + "\n"


def simulate_boot_gate() -> None:
    arm = f"experiments/{NAME}/tp4-switched-s2-deadline-dev.json"
    image = "spark-ds41f:s2-deadline-2"
    cases = [
        ("good_candidate", arm, image, "1", "96", "6", boot_facts(arm, image), 0, True),
        ("good_control", f"experiments/{NAME}/tp4-switched-control-dev.json", "spark-ds41f:copy31-image-1",
         "1", "none", "none",
         boot_facts(f"experiments/{NAME}/tp4-switched-control-dev.json", "spark-ds41f:copy31-image-1",
                    deadline="none", guard="none"), 0, True),
        ("reused_false", arm, image, "1", "96", "6", boot_facts(arm, image, reused_false=True), 3, False),
        ("wrong_image", arm, image, "1", "96", "6",
         boot_facts(arm, image, image_override="spark-ds41f:copy31-image-1"), 5, False),
        ("missing_dev", arm, image, "1", "96", "6", boot_facts(arm, image, dev="0"), 6, False),
        ("wrong_threshold", arm, image, "1", "96", "6", boot_facts(arm, image, threshold="12288"), 8, False),
        ("wrong_deadline", arm, image, "1", "96", "6", boot_facts(arm, image, deadline="none"), 9, False),
        ("wrong_guard", arm, image, "1", "96", "6", boot_facts(arm, image, guard="none"), 9, False),
    ]
    for case, a, img, dev, deadline, guard, facts, want_rc, want_ok in cases:
        sim = Path(tempfile.mkdtemp(prefix="s2-boot-"))
        (sim / "rt1218s2").mkdir()
        (sim / "rt1218s2/boot-x.txt").write_text(facts)
        env = dict(os.environ, HOME=str(sim), PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
        result = run(["bash", str(EXP / "scripts/boot-gate.sh"), a, "x", img, "7", "16288", dev, deadline, guard], env=env)
        ok = result.returncode == want_rc and (("boot gate ok" in result.stdout) == want_ok)
        check(ok, f"boot gate {case}: rc={result.returncode} ({want_rc}), ok={want_ok}")
        shutil.rmtree(sim)


def make_burst(root: Path, under: float, longest: float, overall: float, samples: int = 40) -> None:
    root.mkdir(parents=True, exist_ok=True)
    with open(root / "prometheus-1s.jsonl", "w") as handle:
        for i in range(samples):
            handle.write(json.dumps({
                "t": 1000.0 + i, "num_requests_running": 5.0, "num_requests_waiting": 1.0,
                "iteration_tokens_total_count": 100.0 + i,
                "generation_tokens_total": under * 4.0 * i,
            }) + "\n")
    with open(root / "requests.jsonl", "w") as handle:
        for i in range(4):
            handle.write(json.dumps({
                "kind": "decoder", "i": i, "rc": "ok", "secs": 100.0,
                "completion_tokens": overall * 100.0, "prompt_tokens": 10, "err": None,
            }) + "\n")
        for i in range(4):
            handle.write(json.dumps({
                "kind": "long", "name": f"p{i + 1}", "rc": "ok",
                "secs": longest if i == 0 else longest * 0.6, "prompt_tokens": 1000, "err": None,
            }) + "\n")
    (root / "engine.log").write_text("engine log\n")


def simulate_burst_gate() -> None:
    script = str(EXP / "scripts/burst_gate.py")
    for name, under2, longest2, overall2, want_rc, want_marker in (
        ("pass", 7.6, 104.0, 20.0, 0, "burst gate: PASS"),
        ("stop", 6.4, 104.0, 20.0, 3, "burst gate: STOP"),
        ("fail", 5.2, 104.0, 20.0, 1, "burst gate: FAIL"),
        ("fail_long", 7.6, 117.0, 20.0, 1, "burst gate: FAIL"),
    ):
        sim = Path(tempfile.mkdtemp(prefix="s2-burst-"))
        make_burst(sim / "c1", 6.0, 100.0, 20.0)
        make_burst(sim / "c2", 7.0, 100.0, 20.0)
        make_burst(sim / "a1", under2 * 1.08, longest2, overall2)
        make_burst(sim / "a2", under2 * 1.08, longest2, overall2)
        result = run([sys.executable, script, str(sim / "c1"), str(sim / "c2"), str(sim / "a1"), str(sim / "a2")])
        check(result.returncode == want_rc and want_marker in result.stdout,
              f"burst gate {name}: rc={result.returncode} ({want_rc}), marker {want_marker!r}")
        shutil.rmtree(sim)
    sim = Path(tempfile.mkdtemp(prefix="s2-burst-bad-"))
    make_burst(sim / "c1", 6.0, 100.0, 20.0)
    (sim / "a1").mkdir()
    (sim / "a2").mkdir()
    result = run([sys.executable, script, str(sim / "c1"), str(sim / "c2"), str(sim / "a1"), str(sim / "a2")])
    check(result.returncode == 2, f"burst gate incomplete input: rc={result.returncode} (2)")
    shutil.rmtree(sim)


def facts() -> None:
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
    check(lock["sources"]["vllm"]["patch_count"] == 749, "lock patch_count 749")
    check(lock["sources"]["vllm"]["patch_head"] == "8061a5eecb925457b7ca5fa2c76ba3f58ed5bd96", "lock patch_head 8061a5eecb92")
    check(lock["sources"]["vllm"]["expected_tree"] == "fa01b1313804423a701174874db129ac28449f89", "lock expected_tree fa01b1313804")
    sys.path.insert(0, str(REPO))
    from spark_ds41f.build import patchset_sha256, read_series
    check(patchset_sha256(lock["sources"]["vllm"]) == src["vllm"]["patchset_sha256"], "source patchset_sha256 == patchset_sha256(lock)")
    check(src["vllm"]["patch_count"] == 749 and src["vllm"]["patch_head"] == lock["sources"]["vllm"]["patch_head"]
          and src["vllm"]["expected_tree"] == lock["sources"]["vllm"]["expected_tree"],
          "source manifest vllm fields match lock")
    names = read_series(EXP / "vllm/series")
    check(len(names) == 749 and names[0].endswith("0001-engram-projection-tp-padding.patch")
          and names[-1] == "0882-decode-deadline-cap-draft-rows.patch",
          f"series expands to 749 patches ending with 0882 (got {len(names)})")
    patch = (EXP / "vllm/0882-decode-deadline-cap-draft-rows.patch").read_text()
    check("decode_enqueued_at" in patch and "SPARK_DS41F_DECODE_DEADLINE_MS" in patch
          and "test_decode_deadline_expired_caps_draft_rows_to_zero_and_recovers" in patch
          and "test_decode_deadline_trim_does_not_rewrite_a_pending_sink_step" in patch
          and "request.spec_token_ids = request.spec_token_ids[:1]" in patch
          and "_trim_decode_drafts" in patch,
          "0882 patch adds the scheduler deadline, trim and tests (with the in-place trim fix)")
    rt = json.loads((REPO / "config/release-tests.json").read_text())
    gate = rt["gate"]
    check(len(gate) == 175 and "tests/v1/core/test_prefill_yield.py" in gate,
          f"config/release-tests.json gate files: {len(gate)} (175 expected, scheduler test in gate)")
    node_cfg = REPO / "config/nodes-switched.local.json"
    if node_cfg.is_file():
        def render(arm):
            r = run(["./bin/spark", "--cluster-config", arm, "render", "spark-eb1a"], cwd=REPO)
            if r.returncode:
                raise RuntimeError(r.stderr[:300])
            return Counter(r.stdout.split())
        ctrl = f"experiments/{NAME}/tp4-switched-control-dev.json"
        cand = f"experiments/{NAME}/tp4-switched-s2-deadline-dev.json"
        a, b = render(ctrl), render(cand)
        diff = (b - a) + (a - b)
        allowed = {"spark-ds41f:copy31-image-1", "spark-ds41f:s2-deadline-2", "--env",
                   "SPARK_DS41F_DECODE_DEADLINE_MS=96", "SPARK_DS41F_DECODE_DEADLINE_GUARD_MS=6"}
        check(set(diff) <= allowed and "--env" in diff and "SPARK_DS41F_DECODE_DEADLINE_MS=96" in diff,
              f"render token difference only image + deadline env: {sorted(diff)}")
        for label, arm in (("control-dev", ctrl), ("s2-deadline-dev", cand),
                           ("s2-deadline", f"experiments/{NAME}/tp4-switched-s2-deadline.json")):
            r = run(["./bin/spark", "--cluster-config", arm, "doctor"], cwd=REPO)
            check(r.returncode == 0 and "configuration OK" in r.stdout,
                  f"doctor offline {label}: rc={r.returncode} " + r.stdout.strip().splitlines()[-1])
    else:
        check(True, "config/nodes-switched.local.json absent: render/doctor checks skipped")
    rows = re.findall(r"^\| \d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)? \| [^|]+ \| (\d+) \|", BRIEF.read_text(), re.M)
    total = sum(int(x) for x in rows)
    check(total == 138, f"timetable rows sum to {total} (138 expected)")
    check('WINDOW_HARD_MIN="${WINDOW_HARD_MIN:-240}"' in BRIEF.read_text(), "hard line defaults to 240")


def main() -> int:
    make_stubs()
    os.environ["PATH"] = f"{STUB_DIR}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    static(text)
    simulate_stop(text)
    simulate_boot_gate()
    simulate_burst_gate()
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
