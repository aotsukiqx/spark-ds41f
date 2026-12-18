#!/usr/bin/env python3
"""Offline check of experiments/2026-12-17-routing-overlay-prep/window-brief.md and its kit.
Nothing here reaches a node, docker or the serving cluster.

usage: python3 experiments/2026-12-17-routing-overlay-prep/scripts/brief_check.py [BRIEF]

1. Every ```sh block and every heredoc body passes bash -n; PY heredocs compile; no extracted body keeps
   its opener line; stdin-reading command lines end with </dev/null; sudo command lines are 0; the only
   --apply line is the production stop; the timetable chains T+0..T+84 and names hard line 150.
2. Pinned hashes in the brief match the seven files in this experiment; every pinned literal occurs once.
3. The overlay: python3 -m py_compile; RouteStatsSampler.capture contains no host sync or readback (only
   the device copy_); its log field list equals parse_route_stats.py's INT_KEYS; the two wiring points are
   the initialize_kv_cache end and execute_model after-forward; RouteStatsSampler.rank_enabled returns
   False on the unset env without touching the TP rank, and honours RANK=0/other/all; parser self-test.
4. The arm JSON: extends config/cluster.json shape tp4-switched-eb1a; mounts cache rw and the overlay ro;
   environment exactly the three ROUTE_STATS variables. With config/nodes-switched.local.json present
   (optional offline), render token Counter diff vs production and doctor pass.
5. boot-arm.sh + boot-gate.sh simulated with a fake ssh/curl and fake bin/spark: one good boot passes and
   20 mutations exit with their codes and no "overlay gate ok".
6. restore-arm.sh simulated with fake ssh/curl and fake bin/spark: one good restore passes and 8
   mutations exit 3-6.
7. sample-window.sh simulated with fake docker/curl and a no-op sleep: two minutes produce two rows and
   the summary; window_summary.py on synthetic receipts gives PASS/INSUFFICIENT and the drift bands.
8. Static mutations of the brief (a changed hash literal, an added sudo, a removed required gate line)
   each add failures.
A refusing ssh, scp, sftp and rsync are first on PATH; the stub log must stay empty.
Exit 0 when every check holds.
"""

from __future__ import annotations

import ast
import base64
import hashlib
import importlib.util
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
REPO = EXP.parents[1]
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
NAME = "2026-12-17-routing-overlay-prep"
BASE = "79bcacbfc6c59f7f27774a30dab8d9dacf708f76"
WINDOW_BRANCH = "aotsukiqx/routing-overlay-prep"
BUNDLE = "/tmp/routing-overlay.bundle"
STUBS = ("ssh", "scp", "sftp", "rsync")
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
HASHED = {
    "ARM": "tp4-switched-route-stats.json",
    "OVERLAY": "overlay/model_runner.py",
    "BOOT": "scripts/boot-arm.sh",
    "GATE": "scripts/boot-gate.sh",
    "RESTORE": "scripts/restore-arm.sh",
    "SAMPLE": "scripts/sample-window.sh",
    "SUMMARY": "scripts/window_summary.py",
}
OVERLAY_BASE_SHA = "21361c5cc49e141b24dc0994d9035cbf85ef12ce49c687f3548247d70bbd4ac0"
OVERLAY_ARM_ENV = {
    "SPARK_DS41F_ROUTE_STATS": "1",
    "SPARK_DS41F_ROUTE_STATS_EVERY": "25",
    "SPARK_DS41F_ROUTE_STATS_FULL": "0",
}
FAILED: list[str] = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="routing-overlay-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
TEMP_DIRS: list[Path] = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def make_stubs() -> None:
    STUB_DIR.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        path = STUB_DIR / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n')
        path.chmod(0o755)
    env = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
    for name in STUBS:
        result = subprocess.run([sys.executable, "-c",
                                 f"import subprocess,sys; sys.exit(subprocess.run(['{name}','selftest']).returncode)"],
                                capture_output=True, text=True, env=env)
        check(result.returncode == 97, f"refusing {name} stub is first on PATH (child rc={result.returncode})")
    STUB_LOG.write_text("")


def block_sections(text: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(1)) for m in re.finditer(r"```sh\n(.*?)\n```", text, re.S)]


def section_block(text: str, heading: str) -> str | None:
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    match = re.search(r"```sh\n(.*?)\n```", rest[: following.start()] if following else rest, re.S)
    return match.group(1) if match else None


STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash ~/rt1217rs/|python3 ~/rt1217rs/)")


def static_failures(text: str) -> list[str]:
    failures: list[str] = []

    def fail(ok: bool, what: str) -> None:
        if not ok:
            failures.append(what)

    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    fail(len(blocks) >= 20, f"the brief has {len(blocks)} sh blocks (>= 20 expected)")
    lines: list[str] = []
    for index, block in enumerate(blocks, 1):
        lines += block.splitlines()
        error = subprocess.run(["bash", "-n"], input=block + "\n", text=True, capture_output=True).stderr.strip()
        fail(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            error = subprocess.run(["bash", "-n"], input=body + "\n", text=True, capture_output=True).stderr.strip()
            fail(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            fail(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = subprocess.run([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"],
                                       input=inner.group(1) + "\n", text=True, capture_output=True).stderr.strip()
                fail(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#") and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    fail(bool(readers) and not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null; naked: {naked}")
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    fail(not sudo, f"sudo command lines in the sh blocks: 0; found: {sudo}")
    unquote = lambda line: re.sub(r'"[^"]*"', '""', line.strip())
    applies = [line for line in lines if "--apply" in unquote(line)]
    allowed = {unquote('./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"')}
    strangers = [line for line in applies if unquote(line) not in allowed]
    fail(len(applies) == 1 and not strangers,
         f"{len(applies)} --apply lines in the brief, each one the production stop; others: {strangers}")
    for needle in (
        "HOLD_END", "WINDOW_HARD_MIN", "WINDOW_SHA", "parse_route_stats.py", "overall", "by_rows_bucket",
        "by_layer", "band_tile_share_mean", "band_tile_share_pooled", "step_count", "SPARK_DS41F_ROUTE_STATS_EVERY=25",
        "SPARK_DS41F_ROUTE_STATS_FULL=0", "LAYERS", "RANK", "MAX_ROWS", "60 分钟", "90 分钟", "未采够",
        "iteration_tokens_total_count", "overlay gate ok", "restore verify ok", "RouteStatsSampler enabled",
        "window_summary.py", "H_OVERLAY", "H_SUMMARY", "只延长一次", "T+150", "engram-264-v1",
        "route_every=1 route_full=1",
        "parse_route_stats.py ~/rt1217rs/head/route-window.txt --json ~/rt1217rs/head/route-summary.json",
    ):
        fail(needle in text, f"the brief carries: {needle}")
    fail("@@" not in text, "no unreplaced @@ placeholder remains")
    # packs block: hashes and branch/base
    pack = section_block(text, "### 1.4 本机：取窗口提交、打 bundle（停产之前做）")
    fail(pack is not None and f"aotsukiqx/{'routing-overlay-prep'}" in (pack or "")
         and f"{BASE}..refs/routing-overlay/head" in (pack or "")
         and '[ "$tip" = "$WINDOW_SHA" ]' in (pack or ""),
         "pack block fetches the branch, compares tip to WINDOW_SHA and bundles base..head")
    if pack:
        outward = [line.strip() for line in pack.splitlines() if re.match(r"^\s*(ssh|scp|sftp|rsync) ", line)]
        fail(not outward, f"pack block starts no outward command; found: {outward}")
        fail("case \"$H_ARM $H_OVERLAY $H_BOOT $H_GATE $H_RESTORE $H_SAMPLE $H_SUMMARY\"" in pack,
             "pack block has the empty-sha guard case over the seven hashes")
        for name, rel in HASHED.items():
            matches = re.findall(rf'\[ "\$H_{name}" = ([0-9a-f]{{64}}) \]', pack)
            expected = sha256_file(EXP / rel)
            fail(len(matches) == 1 and matches[0] == expected,
                 f"brief pins H_{name} == sha256({rel}) = {expected}" + (f" (found {matches})" if matches != [expected] else ""))
    relay = section_block(text, "### 3.1 本机到头节点")
    fail(relay is not None and f"scp /tmp/{'routing-overlay'}.bundle sparkeb1a:/tmp/routing-overlay.bundle </dev/null" in (relay or ""),
         "relay block sends the bundle once over scp")
    fail(f"<<'EOF'[^\\n]*tee ~/rt1217rs" in f"{text}" or "tee ~/rt1217rs/" in text, "receipts are teed into ~/rt1217rs/")
    # Timetable rows chain and headings carry the same boundaries.
    rows = re.findall(r"^\|\s*([0-9]+) [^|]*\| T\+(\d+) 到 T\+(\d+) \| (\d+) min \|", text, re.M)
    fail(len(rows) == 8, f"timetable has 8 rows: {len(rows)}")
    if len(rows) == 8:
        starts = [int(r[1]) for r in rows]
        ends = [int(r[2]) for r in rows]
        mins = [int(r[3]) for r in rows]
        ok = all(ends[i] == starts[i] + mins[i] for i in range(8))
        ok = ok and all(starts[i] == ends[i - 1] for i in range(1, 8))
        ok = ok and starts[0] == 0 and ends[-1] == 84 and sum(mins) == 84
        fail(ok, f"timetable rows chain T+0..T+{ends[-1]} and sum to {sum(mins)} (84 expected)")
        for step, start, end in zip([r[0] for r in rows], starts, ends):
            heading = re.search(rf"^## {step}\. .*T\+{start}", text, re.M)
            if not heading:
                # section 8 heading has no step number prefix in the same "## 8." shape? it does.
                fail(False, f"heading for step {step} names T+{start}")
            heading_line = next((line for line in text.splitlines() if line.startswith(f"## {step}. ")), "")
            fail(f"T+{start}" in heading_line and f"T+{end}" in heading_line,
                 f"section {step} heading names T+{start} and T+{end}")
    fail("WINDOW_HARD_MIN:-150" in text and "**T+150" in text, "hard line default and table are 150 minutes")
    fail("总预计" in text and "114" in text and "**84 分钟**" in text, "timetable states 84 minutes and conditional 114")
    return failures


def overlay_checks() -> None:
    path = EXP / "overlay/model_runner.py"
    text = path.read_text()
    pycache = Path(tempfile.mkdtemp(prefix="routing-overlay-pyc-"))
    TEMP_DIRS.append(pycache)
    env = dict(os.environ, PYTHONPYCACHEPREFIX=str(pycache))
    result = subprocess.run([sys.executable, "-m", "py_compile", str(path)], capture_output=True, text=True, env=env)
    check(result.returncode == 0, f"overlay python3 -m py_compile rc={result.returncode}" + (f": {result.stderr.strip()[:200]}" if result.returncode else ""))
    result = subprocess.run([sys.executable, "-m", "py_compile", str(EXP / "scripts/window_summary.py")],
                            capture_output=True, text=True, env=env)
    check(result.returncode == 0, "window_summary.py python3 -m py_compile")
    for script in sorted((EXP / "scripts").glob("*.sh")):
        result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        check(result.returncode == 0, f"scripts/{script.name}: bash -n" + (f": {result.stderr.strip()[:160]}" if result.returncode else ""))
    arm_text = (EXP / "scripts/boot-arm.sh").read_text()
    gate_text = (EXP / "scripts/boot-gate.sh").read_text()
    check(
        "grep -c '^SPARK_DS41F_ROUTE_STATS_EVERY=25$'" in arm_text
        and "grep -c '^SPARK_DS41F_ROUTE_STATS_FULL=0$'" in arm_text
        and "route_every=1 route_full=1 route_other=0$" in gate_text,
        "boot-arm.sh counts the ROUTE_STATS env lines and boot-gate.sh expects those counts",
    )
    tree = ast.parse(text)
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    check("RouteStatsSampler" in classes, "overlay defines RouteStatsSampler at module level")
    cls = classes.get("RouteStatsSampler")
    if cls:
        methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
        check(set(methods) >= {"rank_enabled", "_env_int", "__init__", "capture", "after_step", "_emit"}, "RouteStatsSampler methods present")
        capture = methods.get("capture")
        calls = []
        if capture:
            for node in ast.walk(capture):
                if isinstance(node, ast.Call):
                    func = node.func
                    calls.append(func.attr if isinstance(func, ast.Attribute) else ast.unparse(func))
        check(calls == ["copy_"], f"capture calls only copy_ (found {calls})")
        forbidden = []
        if capture:
            for node in ast.walk(capture):
                if isinstance(node, ast.Attribute) and node.attr in {
                    "cpu", "item", "tolist", "numpy", "synchronize", "to", "unique", "bincount", "nbytes",
                }:
                    forbidden.append(node.attr)
                if isinstance(node, ast.Name) and node.id in {"get_forward_context", "bincount", "print"}:
                    forbidden.append(node.id)
        check(not forbidden, f"capture has no host sync/readback calls (found {forbidden})")
        emit = methods.get("_emit")
        keys: list[str] = []
        if emit:
            for node in ast.walk(emit):
                if isinstance(node, ast.List) and node.elts and isinstance(node.elts[0], ast.Constant) and node.elts[0].value == "[route_stats]":
                    for element in node.elts[1:]:
                        if isinstance(element, ast.JoinedStr):
                            first = element.values[0]
                            if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value.endswith("="):
                                keys.append(first.value[:-1])
        spec = importlib.util.spec_from_file_location("parse_route_stats", REPO / "experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py")
        parser = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(parser)
        check(keys == list(parser.INT_KEYS), f"overlay log field list equals parse_route_stats.INT_KEYS: {keys}")
        result = subprocess.run([sys.executable, str(REPO / "experiments/2026-12-17-routing-sample/scripts/parse_route_stats.py"), "--self-test"],
                                capture_output=True, text=True)
        check(result.returncode == 0 and "self-test PASS" in result.stdout, "parse_route_stats.py --self-test PASS")
        # Execute rank_enabled / _env_int in a small namespace with no torch/numpy.
        segment = ast.get_source_segment(text, cls)
        if segment is None:
            check(False, "RouteStatsSampler source segment extracted")
        else:
            class Logger:
                def __init__(self): self.warnings = []
                def warning(self, *args): self.warnings.append(args)
            rank_call = {"count": 0, "value": 0}
            def rank():
                rank_call["count"] += 1
                return rank_call["value"]
            class Dummy: pass
            fake_torch = Dummy()
            fake_torch.Tensor = object
            fake_torch.device = object
            fake_torch.cuda = Dummy()
            namespace = {"os": os, "VllmConfig": object, "torch": fake_torch, "np": object, "base64": base64,
                         "logger": Logger(), "get_tensor_model_parallel_rank": rank, "__name__": "overlay_test"}
            exec(compile(segment, "overlay_class", "exec"), namespace)
            Sampler = namespace["RouteStatsSampler"]
            saved = {key: os.environ.pop(key, None) for key in (
                "SPARK_DS41F_ROUTE_STATS", "SPARK_DS41F_ROUTE_STATS_RANK", "SPARK_DS41F_ROUTE_STATS_EVERY",
                "SPARK_DS41F_ROUTE_STATS_LAYERS", "SPARK_DS41F_ROUTE_STATS_FULL")}
            try:
                rank_call["count"] = 0
                check(Sampler.rank_enabled() is False and rank_call["count"] == 0,
                      "env unset: rank_enabled() False with no TP-rank call (zero side effect)")
                os.environ["SPARK_DS41F_ROUTE_STATS"] = "0"
                check(Sampler.rank_enabled() is False and rank_call["count"] == 0, "env=0: rank_enabled() False, no TP-rank call")
                os.environ["SPARK_DS41F_ROUTE_STATS"] = "1"
                rank_call["value"] = 0
                check(Sampler.rank_enabled() is True and rank_call["count"] == 1, "env=1 RANK default 0: rank 0 enabled")
                rank_call["value"] = 2
                check(Sampler.rank_enabled() is False, "env=1 RANK=0: rank 2 disabled")
                os.environ["SPARK_DS41F_ROUTE_STATS_RANK"] = "all"
                check(Sampler.rank_enabled() is True, "env=1 RANK=all: enabled on rank 2")
                os.environ["SPARK_DS41F_ROUTE_STATS_RANK"] = "bad"
                check(Sampler.rank_enabled() is False, "env=1 RANK=bad: disabled, no exception")
                os.environ.pop("SPARK_DS41F_ROUTE_STATS_RANK", None)
                check(Sampler._env_int("SPARK_DS41F_ROUTE_STATS_EVERY", 100, 1) == 100, "_env_int unset returns default 100")
                os.environ["SPARK_DS41F_ROUTE_STATS_EVERY"] = "25"
                check(Sampler._env_int("SPARK_DS41F_ROUTE_STATS_EVERY", 100, 1) == 25, "_env_int reads 25")
                os.environ["SPARK_DS41F_ROUTE_STATS_EVERY"] = "0"
                check(Sampler._env_int("SPARK_DS41F_ROUTE_STATS_EVERY", 100, 1) == 1, "_env_int clamps below minimum")
            finally:
                for key, value in saved.items():
                    os.environ.pop(key, None)
                    if value is not None:
                        os.environ[key] = value
    # Wiring points.
    init_start = text.find("    def initialize_kv_cache(")
    init_end = text.find("\n    def _init_kv_zero_meta(", init_start)
    init = text[init_start:init_end]
    check(init_start > 0 and "not is_profiling" in init and "not self.model_config.enable_return_routed_experts" in init
          and "RouteStatsSampler.rank_enabled()" in init and "bind_routed_experts_capturer(self.model, sampler)" in init
          and "self.route_stats = sampler" in init and "RouteStatsSampler enabled:" in init,
          "initialize_kv_cache wiring is env/rank/is_profiling gated and binds the duck-typed sampler")
    exec_start = text.find("    def execute_model(")
    exec_end = text.find("\n    def sample_tokens(", exec_start)
    body = text[exec_start:exec_end]
    after_pos = body.find("route_stats.after_step(num_toks)")
    routed_pos = body.find("routed_experts = capturer.get_routed_experts(slot_mappings, num_toks)")
    check(after_pos > routed_pos > 0 and 'if not dummy_run and (route_stats := getattr(self, "route_stats", None)) is not None:' in body,
          "execute_model after_step sits after forward/routed_experts, guarded by not dummy_run and getattr(self, 'route_stats', None)")


def arm_checks() -> None:
    arm_path = EXP / "tp4-switched-route-stats.json"
    arm = json.loads(arm_path.read_text())
    check(arm.get("extends") == {"config": "config/cluster.json", "shape": "tp4-switched-eb1a"},
          "arm extends config/cluster.json shape tp4-switched-eb1a")
    mounts = arm.get("set", {}).get("container", {}).get("mounts", [])
    expected_overlay = [f"{{checkout}}/experiments/{NAME}/overlay/model_runner.py",
                        "/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py", "ro"]
    check(expected_overlay in mounts and ["{checkout}/cache", "/cache", "rw"] in mounts and len(mounts) == 2,
          f"arm mounts exactly cache rw and the overlay ro: {mounts}")
    env = arm.get("set", {}).get("environment", {})
    check(env == OVERLAY_ARM_ENV, f"arm environment exactly the three ROUTE_STATS variables: {env}")
    check("VLLM_SERVER_DEV_MODE" not in arm.get("set", {}).get("environment", {}) and "serve_options" not in arm,
          "arm changes no serve option and sets no dev mode")
    check(arm.get("set", {}).get("container", {}).get("image") is None, "arm keeps the production image tag")
    # Render + doctor offline when a site node map is present.
    nodes_map = REPO / "config/nodes-switched.local.json"
    if not nodes_map.is_file():
        print("SKIP render/doctor: config/nodes-switched.local.json absent (copy the site map to run them)")
        return
    env_run = dict(os.environ, PATH=f"{STUB_DIR}:{os.environ.get('PATH', '')}")
    arm_rel = f"experiments/{NAME}/tp4-switched-route-stats.json"
    render_arm = subprocess.run(["./bin/spark", "--cluster-config", arm_rel, "render", "spark-eb1a"],
                                cwd=REPO, capture_output=True, text=True, env=env_run)
    render_prod = subprocess.run(["./bin/spark", "--cluster-config", "config/cluster.json", "--shape", "tp4-switched-eb1a",
                                  "render", "spark-eb1a"], cwd=REPO, capture_output=True, text=True, env=env_run)
    check(render_arm.returncode == 0 and render_prod.returncode == 0,
          f"render arm rc={render_arm.returncode}, production rc={render_prod.returncode}")
    if render_arm.returncode == 0 and render_prod.returncode == 0:
        diff = Counter(render_arm.stdout.split()) - Counter(render_prod.stdout.split())
        back = Counter(render_prod.stdout.split()) - Counter(render_arm.stdout.split())
        expected_added = {"--env": 3, **{f"{k}={v}": 1 for k, v in OVERLAY_ARM_ENV.items()}, "--volume": 1,
                          f"/home/colin/nvmodels/spark-ds41f/experiments/{NAME}/overlay/model_runner.py:/opt/spark-ds41f/candidate/vllm/vllm/v1/worker/gpu/model_runner.py:ro": 1}
        check(dict(diff) == expected_added and dict(back) == {},
              f"arm render vs production adds only the 3 env lines, --env x3 and the overlay --volume: {dict(diff)}")
    doctor = subprocess.run(["./bin/spark", "--cluster-config", arm_rel, "doctor"],
                            cwd=REPO, capture_output=True, text=True, env=env_run)
    check(doctor.returncode == 0 and "configuration OK" in doctor.stdout,
          f"doctor offline on the arm: rc={doctor.returncode} {doctor.stdout.strip().splitlines()[-1] if doctor.stdout.strip() else ''}")


def make_sim_bin(sim: Path, files: dict[str, str]) -> Path:
    bin_dir = sim / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = bin_dir / name
        path.write_text(content)
        path.chmod(0o755)
    return bin_dir


def boot_sim() -> None:
    sim = Path(tempfile.mkdtemp(prefix="routing-overlay-boot-"))
    TEMP_DIRS.append(sim)
    home = sim / "home"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    (home / "rt1217rs/scripts").mkdir(parents=True)
    for name in ("boot-arm.sh", "boot-gate.sh"):
        shutil.copyfile(EXP / "scripts" / name, home / "rt1217rs/scripts" / name)
    (checkout / "bin/spark").write_text(f'#!/bin/sh\necho "$*" >> {sim}/spark.log\necho "live: running: 4 nodes (fake)"\nexit "${{SIM_START_RC:-0}}"\n')
    (checkout / "bin/spark").chmod(0o755)
    fake_ssh = r'''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
node = ""
for a in args:
    if "NODE=" in a:
        node = a.split("NODE=", 1)[1].split()[0]
if not node:
    non = [a for a in args if not a.startswith("-")]
    node = non[0] if non else "spark-eb1a"
last = node == "spark-2fe7"
def val(name, default):
    key = ("SIM_LAST_" + name) if last and os.environ.get("SIM_LAST_" + name) is not None else ("SIM_" + name)
    return os.environ.get(key, default)
osa = os.environ["SIM_OSHA"]
arm = os.environ["SIM_ARM"]
image = val("IMAGE", "spark-ds41f:copy31-image-1")
image_id = val("ID", "sha256:1111111111111111111111111111111111111111111111111111111111111111")
profile = val("PROFILE", arm)
print(f"node={node} created 2026-12-17T00:00:00.000000000Z running {val('RUNNING', 'true')} image {image} id {image_id} profile {profile}")
print(f"node={node} models {val('MODELS', '/hub/DeepSeek-V4.1-Flash-1214')}")
print(f"node={node} prefill threshold={val('THRESHOLD', '16288')} batched={val('BATCHED', '16384')}")
print(f"node={node} env dev={val('DEV', '0')} switch={val('SWITCH', '7')} tier8192={val('TIER', '1')} route={val('ROUTE', '1')} route_every={val('ROUTE_EVERY', '1')} route_full={val('ROUTE_FULL', '1')} route_other={val('ROUTE_OTHER', '0')}")
print(f"node={node} overlay_mounts={val('OM', '1')}")
print(f"node={node} model_runner_sha={val('CSHA', osa)} host_overlay_sha={val('HSHA', osa)}")
rt = val("REUSED_TRUE", "8")
wf = val("WRITTEN_POS", "0")
reused = "reused=True" if rt != "9" else "reused=False"
written = "written_bytes=0 " if wf == "0" else "written_bytes=4096 "
print(f"node={node} engram layer1 {reused} {written}pack_s=0.1")
print(f"node={node} engram layer14 {reused} {written}pack_s=0.1")
sampler = "1" if node == "spark-eb1a" else val("SAMPLER", "0")
if node == "spark-eb1a":
    sampler = val("HEAD_SAMPLER", "1")
print(f"node={node} sampler_enabled={sampler}")
'''
    fake_curl = r'''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
text = " ".join(args)
if "/health" in text:
    print(os.environ.get("SIM_HEALTH", "200"), end="")
elif "-w" in args:
    print(os.environ.get("SIM_MODELS_CODE", "200"), end="")
else:
    print(os.environ.get("SIM_MODELS_ROOT", '"root":"/hub/DeepSeek-V4.1-Flash-1214"'), end="")
'''
    bin_dir = make_sim_bin(sim, {"ssh": fake_ssh, "curl": fake_curl})
    arm_rel = f"experiments/{NAME}/tp4-switched-route-stats.json"
    osa = sha256_file(EXP / "overlay/model_runner.py")
    base_env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}",
                    SIM_OSHA=osa, SIM_ARM=arm_rel)
    cases = [
        ("good", {}, 0, True, True),
        ("last reused=False", {"SIM_LAST_REUSED_TRUE": "9"}, 3, False, True),
        ("last wrote bytes", {"SIM_LAST_WRITTEN_POS": "1"}, 3, False, True),
        ("wrong model path", {"SIM_LAST_MODELS": "/hub/DeepSeek-V4.1-Flash-1017"}, 4, False, True),
        ("wrong image tag", {"SIM_LAST_IMAGE": "spark-ds41f:copy31-image-2"}, 5, False, True),
        ("two image ids", {"SIM_LAST_ID": "sha256:3333333333333333333333333333333333333333333333333333333333333333"}, 5, False, True),
        ("wrong profile", {"SIM_LAST_PROFILE": "config/cluster.json"}, 5, False, True),
        ("env dev=1", {"SIM_LAST_DEV": "1"}, 6, False, True),
        ("env route_other=1", {"SIM_LAST_ROUTE_OTHER": "1"}, 6, False, True),
        ("env route missing", {"SIM_LAST_ROUTE": "0"}, 6, False, True),
        ("env route_every not one", {"SIM_LAST_ROUTE_EVERY": "0"}, 6, False, True),
        ("env route_full not one", {"SIM_LAST_ROUTE_FULL": "0"}, 6, False, True),
        ("container not running", {"SIM_LAST_RUNNING": "false"}, 7, False, True),
        ("health 500", {"SIM_HEALTH": "503"}, 7, False, True),
        ("wrong threshold", {"SIM_LAST_THRESHOLD": "12288"}, 8, False, True),
        ("overlay mount missing", {"SIM_LAST_OM": "0"}, 9, False, True),
        ("container sha differs", {"SIM_LAST_CSHA": "0" * 64}, 9, False, True),
        ("host sha differs", {"SIM_LAST_HSHA": "0" * 64}, 9, False, True),
        ("sampler log missing on head", {"SIM_HEAD_SAMPLER": "0"}, 10, False, True),
        ("sampler log on worker too", {"SIM_LAST_SAMPLER": "1"}, 10, False, True),
        ("start rc 7", {"SIM_START_RC": "7"}, 7, False, False),
    ]
    for label, extra, expected_rc, expect_ok, _ in cases:
        env = dict(base_env, **extra)
        if label == "container sha differs":
            env["SIM_LAST_CSHA"] = "f" * 64
        result = subprocess.run(["bash", str(home / "rt1217rs/scripts/boot-arm.sh"), arm_rel, "route-b1",
                                 "spark-ds41f:copy31-image-1", osa], capture_output=True, text=True, env=env,
                                stdin=subprocess.DEVNULL)
        ok = result.returncode == expected_rc and (("overlay gate ok" in result.stdout) == expect_ok)
        check(ok, f"boot gate sim: {label}: rc={result.returncode} (expected {expected_rc}), gate ok {'printed' if 'overlay gate ok' in result.stdout else 'absent'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-5:]))


def restore_sim() -> None:
    sim = Path(tempfile.mkdtemp(prefix="routing-overlay-restore-"))
    TEMP_DIRS.append(sim)
    home = sim / "home"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    (home / "rt1217rs").mkdir(parents=True)
    shutil.copyfile(EXP / "scripts/restore-arm.sh", home / "rt1217rs/scripts-restore-arm.sh")
    (home / "rt1217rs/restore-arm.sh").write_text((EXP / "scripts/restore-arm.sh").read_text())
    (home / "rt1217rs/restore-arm.sh").chmod(0o755)
    (checkout / "bin/spark").write_text(
        f'''#!/bin/sh
echo "$*" >> {sim}/spark.log
case "$*" in
  *doctor*) exit "${{SIM_DOCTOR_RC:-0}}" ;;
  *" start "*) exit "${{SIM_START_RC:-0}}" ;;
  *) exit 0 ;;
esac
''')
    (checkout / "bin/spark").chmod(0o755)
    fake_ssh = r'''#!/usr/bin/env python3
import os, sys
args = [a for a in sys.argv[1:] if a != "-n"]
node = args[0] if args else "spark-eb1a"
cmd = " ".join(args[1:])
last = node == "spark-2fe7"
def val(name, default):
    key = ("SIM_LAST_" + name) if last and os.environ.get("SIM_LAST_" + name) is not None else ("SIM_" + name)
    return os.environ.get(key, default)
prod_sha = os.environ["SIM_PROD_SHA"]
if "containers=" in cmd:
    c = val("LEFT_CONTAINERS", "0")
    a = val("LEFT_APPS", "0")
    print(f"{node} containers={c} apps={a}")
elif "checkout -q --detach" in cmd:
    sha = val("CHECKOUT_SHA", prod_sha)
    dirty = val("CHECKOUT_DIRTY", "0")
    print(f"{node} {sha} dirty={dirty}")
elif "profile=" in cmd:
    print(f"{node} sha={val('VERIFY_SHA', prod_sha)} dirty={val('VERIFY_DIRTY', '0')} running={val('RUNNING', 'true')} "
          f"image={val('IMAGE', 'spark-ds41f:copy31-image-1')} "
          f"id={val('ID', 'sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1')} "
          f"profile={val('PROFILE', 'config/cluster.json')} paths={val('PATHS', '1')} "
          f"is1214={val('IS1214', '1')} dev={val('DEV', '0')} route={val('ROUTE', '0')} overlay={val('OVERLAY', '0')}")
elif "Engram packed rows" in cmd:
    bad = val("ENGRAM_FALSE", "0") == "1"
    write = val("ENGRAM_WRITE", "0") == "1"
    reused = "reused=False" if bad else "reused=True"
    written = "written_bytes=4096 " if write else "written_bytes=0 "
    print(f"{node}: Engram packed rows layer1 {reused} {written}pack_s=0.1")
    print(f"{node}: Engram packed rows layer14 {reused} {written}pack_s=0.1")
else:
    print(f"{node}")
'''
    fake_curl = r'''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
text = " ".join(args)
if "/health" in text:
    print(os.environ.get("SIM_HEALTH", "200"), end="")
elif "-w" in args:
    print(os.environ.get("SIM_MODELS_CODE", "200"), end="")
else:
    print(os.environ.get("SIM_MODELS_ROOT", '"root":"/hub/DeepSeek-V4.1-Flash-1214"'), end="")
'''
    bin_dir = make_sim_bin(sim, {"ssh": fake_ssh, "curl": fake_curl})
    prod_sha = "a" * 40
    base_env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}",
                    SIM_PROD_SHA=prod_sha)
    (home / "rt1217rs/active-arm.txt").write_text(f"experiments/{NAME}/tp4-switched-route-stats.json\n")
    cases = [
        ("good", {}, 0, False),
        ("node still runs a container", {"SIM_LAST_LEFT_CONTAINERS": "1"}, 3, False),
        ("checkout wrong sha", {"SIM_LAST_CHECKOUT_SHA": "b" * 40}, 4, False),
        ("checkout dirty", {"SIM_LAST_CHECKOUT_DIRTY": "2"}, 4, False),
        ("production start failed", {"SIM_START_RC": "1"}, 5, False),
        ("doctor --live fails", {"SIM_DOCTOR_RC": "1"}, 6, False),
        ("route env still present", {"SIM_LAST_ROUTE": "1"}, 6, False),
        ("overlay bind still present", {"SIM_LAST_OVERLAY": "1"}, 6, False),
        ("engram reused=False", {"SIM_LAST_ENGRAM_FALSE": "1"}, 6, False),
        ("health 503", {"SIM_HEALTH": "503"}, 6, False),
    ]
    for label, extra, expected_rc, _ in cases:
        env = dict(base_env, **extra)
        result = subprocess.run(["bash", str(home / "rt1217rs/restore-arm.sh"), prod_sha],
                                capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
        ok = result.returncode == expected_rc and (("restore verify ok" in result.stdout) == (expected_rc == 0))
        if label == "doctor --live fails":
            ok = ok and "FAIL doctor --live rc = 1" in result.stdout
        if label == "route env still present":
            ok = ok and "FAIL" in result.stdout and "route stats env lines" in result.stdout
        check(ok, f"restore arm sim: {label}: rc={result.returncode} (expected {expected_rc}), restore verify ok {'printed' if 'restore verify ok' in result.stdout else 'absent'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-8:]))


def sample_sims() -> None:
    sim = Path(tempfile.mkdtemp(prefix="routing-overlay-sample-"))
    TEMP_DIRS.append(sim)
    home = sim / "home"
    (home / "rt1217rs").mkdir(parents=True)
    counter = sim / "curl.counter"
    counter.write_text("0")
    fake_curl = f'''#!/usr/bin/env python3
import pathlib
path = pathlib.Path("{counter}")
n = int(path.read_text() or 0) + 1
path.write_text(str(n))
print('vllm:iteration_tokens_total_count{{engine="0"}} ' + str(1000 + n * 100))
print('vllm:generation_tokens_total{{engine="0"}} ' + str(5000 + n * 1000))
print('vllm:num_requests_running{{engine="0"}} 1.0')
print('vllm:num_requests_waiting{{engine="0"}} 0.0')
'''
    fake_docker = '''#!/bin/sh
i=0
while [ $i -lt 40 ]; do
  echo "[route_stats] step=1 rows=12 live_rows=12 layer=$i distinct=6 routes=72 max=12 tiles16=6 b17_32=0 h1=0 h2=0 h3_4=0 h5_8=0 h9_16=6 h17_32=0 h33_64=0 h65_128=0 h129p=0"
  i=$((i + 1))
done
'''
    bin_dir = make_sim_bin(sim, {"curl": fake_curl, "docker": fake_docker})
    bash_env = sim / "env.sh"
    bash_env.write_text("sleep() { :; }\n")
    env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{STUB_DIR}:{os.environ.get('PATH', '')}", BASH_ENV=str(bash_env))
    result = subprocess.run(["bash", str(EXP / "scripts/sample-window.sh"), "2"], capture_output=True, text=True, env=env)
    tsv = (home / "rt1217rs/sample-metrics.tsv").read_text().splitlines() if (home / "rt1217rs/sample-metrics.tsv").exists() else []
    check(result.returncode == 0 and len(tsv) == 3 and "route_total=80" in result.stdout and "steps_delta=200" in result.stdout,
          f"sample-window.sh 2 simulated: rc={result.returncode}, tsv rows={len(tsv)}, summary: {result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ''}")
    # metrics unreadable at start exits 2
    (bin_dir / "curl").write_text("#!/bin/sh\nexit 7\n")
    env2 = dict(env)
    home2 = sim / "home2"
    (home2 / "rt1217rs").mkdir(parents=True)
    env2["HOME"] = str(home2)
    result = subprocess.run(["bash", str(EXP / "scripts/sample-window.sh"), "1"], capture_output=True, text=True, env=env2)
    check(result.returncode == 2 and "ABORT: metrics unreadable" in result.stdout,
          f"sample-window.sh metrics unreadable exits 2 (rc={result.returncode})")

    # window_summary: synthetic receipts
    ws = EXP / "scripts/window_summary.py"
    wdir = sim / "ws"
    wdir.mkdir()
    base = wdir / "baseline.tsv"
    base.write_text(
        "t_start\tt_end\tsteps_start\tsteps_end\tsteps_delta\tgen_start\tgen_end\tgen_delta\trunning_start\trunning_end\twaiting_start\twaiting_end\n"
        "2026-12-17T10:00:00Z\t2026-12-17T10:01:00Z\t10000\t11000\t1000\t50000\t56000\t6000\t1\t1\t0\t0\n"
    )

    def write_samples(path: Path, step_per_min: int, gen_per_min: int, minutes: int = 20) -> None:
        lines = ["t_end_utc\tsteps\tgen_tokens\trunning\twaiting\troute_delta\troute_total"]
        steps = 10000
        gen = 50000
        for minute in range(1, minutes + 1):
            steps += step_per_min
            gen += gen_per_min
            lines.append(f"2026-12-17T10:{minute:02d}:00Z\t{steps}\t{gen}\t1\t0\t40\t{minute * 40}")
        path.write_text("\n".join(lines) + "\n")

    def write_routes(path: Path, steps: int, buckets=(12, 24, 48)) -> None:
        lines = []
        for step in range(1, steps + 1):
            rows = buckets[(step - 1) % len(buckets)]
            for layer in range(40):
                lines.append(
                    f"(Worker_TP0) INFO [route_stats] step={step} rows={rows} live_rows={rows} layer={layer} "
                    "distinct=6 routes=72 max=12 tiles16=6 b17_32=0 h1=0 h2=0 h3_4=0 h5_8=0 h9_16=6 h17_32=0 h33_64=0 h65_128=0 h129p=0"
                )
        path.write_text("\n".join(lines) + "\n")

    samples = wdir / "sample-metrics.tsv"
    routes = wdir / "routes.txt"
    write_samples(samples, 1000, 6000)
    write_routes(routes, 500)
    result = subprocess.run([sys.executable, str(ws), str(base), str(samples), str(routes)], capture_output=True, text=True)
    check(result.returncode == 0 and "drift: PASS" in result.stdout and "adequacy: PASS" in result.stdout
          and "bucket_1_16=6680" in result.stdout and "bucket_17_32=6680" in result.stdout
          and "bucket_33_96=6640" in result.stdout,
          f"window_summary adequate synthetic: rc={result.returncode}: {result.stdout.strip()}")
    write_routes(routes, 100)
    result = subprocess.run([sys.executable, str(ws), str(base), str(samples), str(routes)], capture_output=True, text=True)
    check(result.returncode == 1 and "adequacy: INSUFFICIENT" in result.stdout, f"window_summary 100 steps insufficient: rc={result.returncode}")
    # drift bands: -1.1% WATCH, -2.1% >2%, +0.5% PASS
    for spm, gpm, want in ((990, 6000, "WATCH"), (979, 6000, ">2%"), (1005, 6030, "PASS")):
        write_samples(samples, spm, gpm)
        result = subprocess.run([sys.executable, str(ws), str(base), str(samples), str(routes)], capture_output=True, text=True)
        check(f"drift: {want} " in result.stdout, f"window_summary drift band {spm}/{6000} -> {want}: {result.stdout.splitlines()[0] if result.stdout else ''}")
    result = subprocess.run([sys.executable, str(ws), str(base), str(samples), str(wdir / "missing.txt")], capture_output=True, text=True)
    check(result.returncode == 2, f"window_summary missing route file exits 2 (rc={result.returncode})")


def mutations(text: str) -> None:
    base = len(static_failures(text))
    m1 = re.sub(r'\[ "\$H_OVERLAY" = [0-9a-f]{64} \]', '[ "$H_OVERLAY" = ' + "0" * 64 + " ]", text, count=1)
    check(len(static_failures(m1)) > base, "mutation: changing the pinned overlay hash fails the static check")
    m2 = text.replace("ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/1-precheck.txt",
                      "sudo ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1217rs/1-precheck.txt", 1)
    check(len(static_failures(m2)) > base, "mutation: adding sudo to one command line fails the static check")
    m3 = text.replace("parse_route_stats.py ~/rt1217rs/head/route-window.txt", "parse_route_stats.py ~/rt1217rs/head/route-window.bak", 1)
    check(len(static_failures(m3)) > base, "mutation: changing the parser receipt target fails the static check")


def main() -> int:
    make_stubs()
    os.environ["PATH"] = f"{STUB_DIR}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    for failure in static_failures(text):
        check(False, failure)
    static_count = len(FAILED)
    check(static_count == 0, f"brief static checks: {len(re.findall(r'```sh', text))} sh fences, 0 failures")
    overlay_checks()
    arm_checks()
    boot_sim()
    restore_sim()
    sample_sims()
    mutations(text)
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"refusing stubs on PATH: {STUB_DIR}; refused calls since selftest: {len(refused)}")
    for line in refused[:10]:
        check(False, f"a session-level stub was called, not a simulation stand-in: {line}")
    shutil.rmtree(STUB_DIR, ignore_errors=True)
    for path in TEMP_DIRS:
        shutil.rmtree(path, ignore_errors=True)
    print(f"{len(FAILED)} failure(s)" if FAILED else "all checks passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
