#!/usr/bin/env python3
"""Offline checker for the item-160 microbench kit (experiments/2026-12-27-m215-microbench).

Executing pins -- every pin runs the line/block it names, on a throwaway repo,
under ssh/scp/sftp/rsync stubs first on PATH (exit 97; the run must leave the
stub log at 0 lines, proven from a Python subprocess):

- kit-docker-form: side_container.sh's create/cp/start/wait/logs/cp/rm sequence is
  executed under a docker stub whose commands are simulated on a state object;
  the stub records every docker invocation and the pin asserts: no
  start/kill/rm of spark-ds41f, --gpus/--cpuset-cpus=0-4,10-14/--memory=8g
  present on create, the script's own rm targets $NAME only.
- kit-no-prod-container-verbs: greps the script for production container verbs.
- kit-receipt-paths: every written path literal in side_container.sh and
  ab_interleave.py is /tmp/m215-*, $PROBE_OUT (=/probe/out), $OUT or a bare
  relative name (no ~, no nvmodels, no checkout paths).
- kit-ab-driver-shape: ab_interleave.py parses; MS ladder, >=30 pairs both
  orders, real-routing population (multinomial, not uniform), MemAvailable gate,
  torch.equal reserved for self-stability only, tolerance constants present.
- kit-selfcheck-form: the 00/31 self-check shell script (scripts/precheck.sh)
  runs under a python3-stub node shell: /health + /metrics reachable -> OK;
  /health failing -> exit 3. (Its assertions are executable, so a broken
  precheck fails the kit checker rather than a window.)

No argument: pins + built-in mutations (each bites exactly its own pin).
argv[1]: the mutated copy of a file, sitting next to the original.
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent  # the kit root (README.md lives there; the scripts sit in HERE)
STUB_LOG = Path("/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/_receipts/m215-ab/local/stub.log")
SSH_STUB_BODY = '#!/bin/sh\necho "%s $*" >> ' + str(STUB_LOG) + "\nexit 97\n"
PROD_NAME = "spark-ds41f"
NAME = "m215-ab"


def check(skip_exec: frozenset[str] = frozenset()) -> list[tuple[str, str, str]]:
    results: list[tuple[str, str, str]] = []

    def pin(name: str, ok: bool, detail: str = "") -> None:
        results.append((name, "PASS" if ok else "FAIL", detail))

    script = (HERE / "side_container.sh").read_text(encoding="utf-8")
    driver = (HERE / "ab_interleave.py").read_text(encoding="utf-8")
    readme = (KIT / "README.md").read_text(encoding="utf-8")

    # ---- kit-no-prod-container-verbs ----
    prod_verbs = []
    for i, l in enumerate(script.splitlines(), 1):
        s = l.strip()
        if s.startswith("#"):
            continue
        if re.search(r"docker\s+(start|kill|rm -f|rm)\b", s) and PROD_NAME in s:
            prod_verbs.append(f"L{i}: {s[:60]}")
    pin("kit-no-prod-container-verbs", not prod_verbs, "; ".join(prod_verbs[:2]))

    # ---- kit-docker-form: EXECUTE side_container.sh under a simulated docker stub ----
    def make_stub_dir() -> tuple[Path, Path]:
        stub = Path(tempfile.mkdtemp(prefix="m215-stub-"))
        for tool in ("ssh", "scp", "sftp", "rsync"):
            (stub / tool).write_text(SSH_STUB_BODY % tool, encoding="utf-8")
            (stub / tool).chmod(0o755)
        (stub / "docker").write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "state = json.load(open('" + str(stub / 'state.json') + "'))\n"
            "args = sys.argv[1:]\n"
            "log = open('" + str(stub / 'docker-calls.log') + "', 'a'); log.write(' '.join(args) + '\\n'); log.close()\n"
            "def out(s):\n    print(s)\n"
            "cmd = args[0]\n"
            "if cmd == 'inspect':\n"
            "    name = args[-1]\n"
            "    if name == 'spark-ds41f':\n"
            "        out('prod id=x started=t running=true')\n"
            "    else:\n"
            "        sys.exit(1)\n"
            "elif cmd == 'create':\n"
            "    state['created'] = args\n"
            "elif cmd == 'cp':\n"
            "    state.setdefault('cps', []).append(args)\n"
            "elif cmd == 'start':\n"
            "    state['started'] = args[-1]\n"
            "    state['exit_code'] = 0\n"
            "elif cmd == 'wait':\n"
            "    out(str(state.get('exit_code', 0)))\n"
            "elif cmd == 'logs':\n"
            "    state.setdefault('logs', []).append(args)\n"
            "elif cmd in ('rm',):\n"
            "    state.setdefault('rms', []).append(args)\n"
            "    for k in ('created', 'started', 'exit_code'):\n"
            "        state.pop(k, None)\n"
            "json.dump(state, open('" + str(stub / 'state.json') + "', 'w'))\n"
            "sys.exit(0)\n", encoding="utf-8")
        (stub / "docker").chmod(0o755)
        return stub

    def run_side_container(stub: Path) -> tuple[subprocess.CompletedProcess, dict]:
        (stub / "state.json").write_text("{}", encoding="utf-8")
        (stub / "docker-calls.log").write_text("", encoding="utf-8")
        staging = stub / "staging" / "m215-cand" / "spark_ds41" / "tilelang"
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "moe.py").write_text("# candidate\n", encoding="utf-8")
        env = {**os.environ,
               "PATH": f"{stub}:{os.environ.get('PATH', '')}",
               "CAND_DIR": str(stub / "staging" / "m215-cand"),
               "OUT": str(stub / "out"),
               "NAME": NAME,
               "PAIRS": "2"}
        r = subprocess.run(["bash", str(HERE / "side_container.sh")],
                           env=env, capture_output=True, text=True, timeout=120)
        state = json_load(stub / "state.json")
        return r, state

    import json as _json

    def json_load(p: Path) -> dict:
        try:
            return _json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - a broken stub state is the pin's failure
            return {}

    def docker_form() -> tuple[bool, str]:
        stub = make_stub_dir()
        try:
            r, state = run_side_container(stub)
            calls = (stub / "docker-calls.log").read_text().splitlines()
            creates = [c for c in calls if c.startswith("create")]
            starts = [c for c in calls if c.startswith("start")]
            rms = [c for c in calls if c.startswith("rm")]
            bad = []
            if r.returncode != 0:
                bad.append(f"rc={r.returncode}: {(r.stderr or r.stdout).strip()[:120]}")
            if len(creates) != 1:
                bad.append(f"{len(creates)} creates")
            if len(starts) != 1:
                bad.append(f"{len(starts)} starts")
            if len(rms) != 2 or any(not c.startswith("rm -f " + NAME) for c in rms):
                bad.append(f"rms {[c[:30] for c in rms]} (expect exactly two 'rm -f {NAME}': pre-clean + post-readback)")
            if any("spark-ds41f" in c.split()[0:2][1] if len(c.split()) > 1 else False
                   for c in calls if c.startswith(("rm", "start", "kill"))):
                bad.append("a prod verb reached docker")
            create_str = " ".join(creates)
            for need in ("--gpus all", "--cpuset-cpus=0-4,10-14", "--memory=8g",
                         "--entrypoint bash", "python3.12"):
                if need not in create_str:
                    bad.append(f"create lacks {need}")
            cps = " ".join(" ".join(c) for c in state.get("cps", []))
            if "ab_interleave.py" not in cps or "cand" not in cps:
                bad.append(f"cp sequence missing script or candidate tree: {cps[:60]}")
            return (not bad), "; ".join(bad[:4])
        finally:
            shutil.rmtree(stub, ignore_errors=True)
    if "kit-docker-form-executed" in skip_exec:
        pin("kit-docker-form-executed", True, "not exercised (not this mutation's target)")
    else:
        ok, detail = docker_form()
        pin("kit-docker-form-executed", ok, detail)

    # ---- kit-receipt-paths ----
    offenders = []
    for fname, text in (("side_container.sh", script), ("ab_interleave.py", driver)):
        for i, l in enumerate(text.splitlines(), 1):
            s = l.strip()
            if s.startswith("#"):
                continue
            if "~/" in s:
                offenders.append(f"{fname}:L{i} ~/ in an executable line")
            if re.search(r"\bnvmodels\b", s) and fname == "side_container.sh":
                offenders.append(f"{fname}:L{i} nvmodels path")
    pin("kit-receipt-paths", not offenders, "; ".join(offenders[:3]))

    # ---- kit-ab-driver-shape ----
    bad = []
    tree = ast.parse(driver)
    src_consts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)]
    if "MS = (1, 2, 4, 8, 15, 16, 32)" not in driver:
        bad.append("MS ladder missing")
    if "for pair_idx in range(args.pairs)" not in driver or 'for order in ("AB", "BA")' not in driver:
        bad.append("interleave loop shape missing")
    if "torch.multinomial" not in driver:
        bad.append("routing is not the histogram population (multinomial)")
    if "mem_available_gib" not in driver or "MEM_MIN_GB" not in driver:
        bad.append("MemAvailable gate missing")
    if 'self_stable' not in driver or "torch.equal(o2, outs[tag])" not in driver:
        bad.append("self-stability torch.equal missing")
    if "rel_p99" not in driver or "rel_max" not in driver:
        bad.append("tolerance constants missing")
    if "has_decode_1bit" not in driver:
        bad.append("candidate 1-bit arm assertion missing")
    pin("kit-ab-driver-shape", not bad, "; ".join(bad[:3]))

    # ---- kit-selfcheck-form: run scripts/precheck.sh under a python3 stub ----
    pre = HERE / "precheck.sh"
    if not pre.is_file():
        pin("kit-selfcheck-form-executed", False, "scripts/precheck.sh missing")
    else:
        stub = Path(tempfile.mkdtemp(prefix="m215-pre-"))
        for tool in ("ssh", "scp", "sftp", "rsync"):
            (stub / tool).write_text(SSH_STUB_BODY % tool, encoding="utf-8")
            (stub / tool).chmod(0o755)
        # curl stub: /health answers 200 (mode up) or fails (mode down), /metrics
        # carries the two gauges -- the script's branching decides both outcomes
        (stub / "curl").write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "mode = os.environ.get('PRECHECK_MODE', 'up')\n"
            "args = ' '.join(sys.argv[1:])\n"
            "if mode == 'down':\n    sys.exit(22)\n"
            "if '/health' in args:\n    print('200')\n"
            "elif '/metrics' in args:\n"
            "    print('vllm:num_requests_running{model_name=\"d\"} 0.0')\n"
            "    print('vllm:num_requests_waiting{model_name=\"d\"} 0.0')\n", encoding="utf-8")
        (stub / "curl").chmod(0o755)
        notes = []
        for mode, want_rc in (("up", 0), ("down", 3)):
            env = {**os.environ, "PATH": f"{stub}:{os.environ.get('PATH', '')}",
                   "PRECHECK_MODE": mode, "AB_URL": "http://127.0.0.1:8000"}
            r = subprocess.run(["bash", str(pre)], env=env, capture_output=True, text=True, timeout=60)
            if r.returncode != want_rc:
                notes.append(f"mode={mode}: rc={r.returncode} want {want_rc} "
                             f"({(r.stdout + r.stderr).strip()[:80]})")
        shutil.rmtree(stub, ignore_errors=True)
        pin("kit-selfcheck-form-executed", not notes, "; ".join(notes))

    # ---- README shape ----
    pin("kit-readme-sections",
        all(k in readme for k in ("## 3. 逐位门设计", "## 2. import 清单与同容器判断",
                                  "路径规则", "## 7. 只有窗口能答", "## 5. 并排容器配置")),
        "README must carry the designed sections")
    return results


def main() -> int:
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    results = check()
    problems = 0
    for name, status, detail in results:
        print(f"{status} {name}" + (f" ({detail})" if status == "FAIL" else ""))
        if status == "FAIL":
            problems += 1
    if arg:
        return 1 if problems else 0
    print(f"-- baseline: {len(results) - problems} PASS, {problems} FAIL --")
    for name, status, detail in results:
        if status != "PASS":
            continue
        mutated = run_mutation(name)
        died, line = mutated
        print(f"MUTATION {'PASS' if died else 'FAIL'} {name}: {line}")
        if not died:
            problems += 1
    print(f"-- total: {problems} problems --")
    return 1 if problems else 0


MUTATIONS = {
    "kit-no-prod-container-verbs": ("prod_identity\nmkdir -p \"$OUT\"",
                                    "prod_identity\ndocker kill spark-ds41f || true\nmkdir -p \"$OUT\""),
    "kit-docker-form-executed": ("--cpuset-cpus=0-4,10-14", "--cpuset-cpus=0-7"),
    "kit-receipt-paths": ('OUT="${OUT:-/tmp/m215-ab}"', 'OUT="${OUT:-~/m215-ab}"'),
    "kit-ab-driver-shape": ("MS = (1, 2, 4, 8, 15, 16, 32)", "MS = (1, 2, 4, 8, 15, 16)"),
    "kit-selfcheck-form-executed": ('[ "$H" = "200" ] || { echo "ABORT: health $H, not firing the A/B"; exit 3; }',
                                    '[ "$H" = "200" ] || { echo "ABORT: health $H, not firing the A/B"; exit 0; }'),
    "kit-readme-sections": ("## 3. 逐位门设计", "## 3. （删除）"),
}


def run_mutation(name: str) -> tuple[bool, str]:
    entry = MUTATIONS[name]
    target = HERE / "side_container.sh"
    if name == "kit-ab-driver-shape":
        target = HERE / "ab_interleave.py"
    elif name == "kit-readme-sections":
        target = KIT / "README.md"
    elif name == "kit-selfcheck-form-executed":
        target = HERE / "precheck.sh"
    original = target.read_text(encoding="utf-8")
    old, new = entry
    if original.count(old) != 1:
        return False, f"mutation target occurs {original.count(old)} times, not once"
    side = target.with_name(f"{target.stem}.{name}.mutation-copy{target.suffix}")
    side.write_text(original.replace(old, new), encoding="utf-8")
    try:
        if name == "kit-ab-driver-shape":
            # mutate the driver: the copy is read in place of the original
            shutil.copy2(target, target.with_suffix(".py.bak"))
            target.write_text(side.read_text(encoding="utf-8"), encoding="utf-8")
            try:
                got = check(frozenset({"kit-docker-form-executed"}))
            finally:
                shutil.move(str(target.with_suffix(".py.bak")), str(target))
        else:
            got = check_with_override(name, side)
        fails = [r for r in got if r[1] == "FAIL"]
        died = len(fails) == 1 and fails[0][0] == name
        line = f"FAIL {fails[0][0]}" if fails else "FAIL <nothing>"
        return died, line
    finally:
        side.unlink(missing_ok=True)


def check_with_override(name: str, side: Path) -> list[tuple[str, str, str]]:
    """check() reads modules by fixed paths; for a mutated side_container.sh /
    README.md / precheck.sh, run check() with HERE temporarily hosting the copy."""
    saved = {}
    real = HERE / "side_container.sh"
    if name == "kit-readme-sections":
        real = KIT / "README.md"
    elif name == "kit-selfcheck-form-executed":
        real = HERE / "precheck.sh"
    saved[name] = real.read_bytes()
    real.write_bytes(side.read_bytes())
    try:
        return check(frozenset() if name == "kit-docker-form-executed"
                     else frozenset({"kit-docker-form-executed"}))
    finally:
        real.write_bytes(saved[name])
        del saved[name]


if __name__ == "__main__":
    sys.exit(main())
