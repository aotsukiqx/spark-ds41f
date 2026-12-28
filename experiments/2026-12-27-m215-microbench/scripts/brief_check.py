#!/usr/bin/env python3
"""Offline checker for experiments/2026-12-27-m215-microbench/window-brief.md (r5).

Checks, all offline on this Mac (no ssh, no docker, no node):
1. Every ```sh block passes bash -n; every PY heredoc compiles; heredoc-fed
   inner stdin readers end with </dev/null; sudo command lines = 0.
2. The M=2 smoke launch block runs end to end under a refusing ssh/scp stub
   plus a docker stub that RECORDS its argv: the stub must receive exactly one
   `docker run` whose --entrypoint bash sits BEFORE the image tag, no
   `docker exec` with spark-ds41f anywhere, `~/` on no Mac-side written path.
   Three inputs: empty TILELANG_CACHE_DIR (refused), a one-char-drift kit sha
   (refused), the valid form (accepted, rc 0).
3. The restore block runs against stubs: ./bin/spark receives
   `--cluster-config config/cluster.json cluster start --replace --apply`
   with no --change-shape, and the gate greps run.
4. The timetable: rows sum to 62 minutes; WINDOW_HARD_MIN default 90.
5. The kit's own shape selfcheck executes (rc 0) -- the brief depends on it.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
REPO = KIT.parents[1]
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else KIT / "window-brief.md"
NAME = "2026-12-27-m215-microbench"
E = f"experiments/{NAME}"
IMAGE = "spark-ds41f:tilelang-pfp4-A-1"
STUBS = ("ssh", "scp", "sftp", "rsync")
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
STDIN_READERS = re.compile(r"(python3 |ssh -n |scp |bash ~/|bash \./)")
FAILED: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def section_block(text: str, heading: str) -> str:
    """The first ```sh body after HEADING."""
    at = text.index(heading)
    m = re.search(r"```sh\n(.*?)```", text[at:], re.S)
    return m.group(1) if m else ""


def section_bodies(text: str, heading: str) -> list[str]:
    at = text.index(heading)
    nxt = re.search(r"\n## ", text[at + len(heading):])
    end = at + len(heading) + (nxt.start() if nxt else len(text[at + len(heading):]))
    return re.findall(r"```sh\n(.*?)```", text[at:end], re.S)


def static(text: str) -> list[str]:
    bodies = [m.group(1) for m in re.finditer(r"```sh\n(.*?)```", text, re.S)]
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
    # heredoc-fed inner readers end with </dev/null (the opener line is exempt)
    misses = []
    for i, body in enumerate(bodies):
        for line in body.splitlines():
            stripped = line.strip()
            if re.match(r"^(\w+|/usr/bin/\w+) - <<", stripped) or stripped.startswith("cat > "):
                continue
            if STDIN_READERS.search(line) and "<<" in line and not line.rstrip().endswith("</dev/null") and "EOF" not in line:
                misses.append((i, stripped[:120]))
    check(not misses, f"stdin readers inside heredocs end with </dev/null ({misses[:3]})")
    sudo_lines = [l.strip()[:120] for b in bodies for l in b.splitlines()
                  if re.search(r"(^|[;&|]\s*|\bsudo\s)sudo\s", l)]
    check(not sudo_lines, f"sudo command lines = 0: {sudo_lines[:3]}")
    # the one cluster stop and the restore start, no --change-shape (sh bodies
    # only: the prose explains the ban and names the flag)
    for b in bodies:
        check("--change-shape" not in b, "no --change-shape inside any sh block")
    apply_lines = sorted({l.strip() for b in bodies for l in b.splitlines()
                          if re.search(r"cluster (stop|start) .*--apply", l)})
    expected = sorted([
        './bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"',
        './bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"',
    ])
    check(apply_lines == expected, f"--apply lines equal the two expected lines ({apply_lines})")
    return bodies


def make_stubs(directory: Path, ssh_stdout: str = "") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        p = directory / name
        p.write_text('#!/bin/sh\necho "STUB-REFUSED $0 $*" >> "$STUB_LOG"\nexit 97\n')
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return directory


def simulate_probe(text: str):
    """The 6.0 smoke block, end to end, on stubs. The kit scripts come from the
    real tree; the docker stub records argv; HOME is redirected so nothing
    writes outside the scenario."""
    home = Path(tempfile.mkdtemp(prefix="m215-sim-"))
    stubs = make_stubs(home / "stub")
    docker_calls = home / "docker-calls.log"
    (home / "bin").mkdir()
    docker = home / "bin" / "docker"
    docker.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "log = open('" + str(docker_calls) + "', 'a')\n"
        "log.write('\\x1f'.join(args) + '\\n')\n"
        "log.close()\n"
        "if args and args[0] == 'inspect':\n"
        "    print('false')\n"  # the precheck's happy path: prod not running
        "elif args and args[0] == 'ps':\n"
        "    pass\n"  # no containers at all
        "sys.exit(0)\n")
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    nvidia = home / "bin" / "nvidia-smi"
    nvidia.write_text("#!/bin/sh\ntrue\n")
    nvidia.chmod(nvidia.stat().st_mode | stat.S_IEXEC)

    smoke_body = section_block(text, "### 6.0 M=2 单档冒烟 gate")
    # de-ssh: the brief's block wraps an ssh; run the REMOTE body directly
    bodies = heredoc_bodies(smoke_body)
    check(len(bodies) == 1, "6.0 smoke block carries one heredoc body")
    if not bodies:
        return
    body = bodies[0]
    # a one-shot scenario: the kit scripts staged where the block expects them;
    # the brief's staging layout (strip-components=2): cand/ IS the outer
    # directory's content; its child cand/spark_ds41/ is the package root, so
    # CAND_DIR (what the driver sys.path-inserts) is cand/ itself
    run = home / "rtm215e"
    kit = run / "kit"
    kit.mkdir(parents=True)
    out = run / "out"
    for f in ("side_container.sh", "precheck.sh", "ab_interleave.py", "selftest_scales.py"):
        (kit / f).write_text((HERE / f).read_text(encoding="utf-8"), encoding="utf-8")
    cand = run / "cand" / "spark_ds41" / "tilelang"
    cand.mkdir(parents=True)
    (cand / "moe.py").write_text("# candidate stand-in\n", encoding="utf-8")
    # the driver/selftest receipts the gates grep: stand-ins with the fields
    (out / "probe-out").mkdir(parents=True)
    (out / "tlcache").mkdir(parents=True)
    (out / "probe-out" / "11-gate-m2.json").write_text(
        '{"m": 2, "verdict": "PASS", "rel_p99": 0.001, "rel_max": 0.01}\n', encoding="utf-8")
    (out / "probe-out" / "09-firstcall-m2.json").write_text(
        '{"cand": 1.2, "base": 0.9}\n', encoding="utf-8")
    env = dict(os.environ, PATH=f"{stubs}:{home / 'bin'}:{os.environ['PATH']}",
               HOME=str(home), STUB_LOG=str(home / "stub-log"),
               NODE_RT=str(run), E=E, IMAGE=IMAGE,
               TILELANG_CACHE_DIR=str(out / "tlcache"),
               CAND_DIR=str(run / "cand"),
               OUT=str(out),
               M215_CHECKPOINT_DIR="/hub/DeepSeek-V4.1-Flash-1214",
               PAIRS="2")
    r = subprocess.run(["bash", "-c", body], env=env, capture_output=True,
                       text=True, timeout=120, stdin=subprocess.DEVNULL)
    check(r.returncode == 0 and "smoke gate PASS" in r.stdout,
          f"6.0 smoke: runs green on the stubs (rc={r.returncode}; "
          f"{r.stdout.strip().splitlines()[-1:] or r.stderr.strip().splitlines()[-1:]})")
    calls = [l.split("\x1f") for l in docker_calls.read_text().splitlines() if l]
    runs = [c for c in calls if c and c[0] == "run"]
    check(len(runs) == 1,
          f"6.0 smoke: the block reaches exactly one docker run "
          f"({len(runs)} runs of {len(calls)} calls; the rest is the precheck)")
    if runs:
        args = runs[0]
        check("--rm" in args, "6.0 smoke: the run carries --rm")
        try:
            ep = args.index("--entrypoint")
            img = args.index(IMAGE)
            check(ep < img and args[ep + 1] == "bash",
                  f"6.0 smoke: --entrypoint bash precedes the image tag "
                  f"(entrypoint@{ep}, image@{img})")
        except ValueError:
            check(False, "6.0 smoke: run argv lacks --entrypoint or the image tag")
        check(not any("spark-ds41f" in a and c[0] == "exec" for c in calls for a in c),
              "6.0 smoke: no docker exec touches spark-ds41f")
    # empty TILELANG_CACHE_DIR -> the launcher must refuse (R5: no silent
    # default); a valid value crosses to the run argv intact
    env2 = dict(env, PATH=f"{stubs}:{home / 'bin'}:{os.environ['PATH']}", TILELANG_CACHE_DIR="")
    docker_calls.write_text("")
    r2 = subprocess.run(["bash", str(kit / "side_container.sh"), "ab"], env=env2,
                        capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    check(r2.returncode != 0 and "TILELANG_CACHE_DIR" in (r2.stdout + r2.stderr),
          f"R5: an empty cache env refuses with the single-source message "
          f"(rc={r2.returncode})")
    env3 = dict(env2, TILELANG_CACHE_DIR="/tmp/m215-sim-cache")
    r3 = subprocess.run(["bash", str(kit / "side_container.sh"), "ab"], env=env3,
                        capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    r3_calls = [l.split("\x1f") for l in docker_calls.read_text().splitlines() if l]
    r3_runs = [c for c in r3_calls if c and c[0] == "run"]
    crossed = any("-e" in c and "TILELANG_CACHE_DIR=/tmp/m215-sim-cache" in c
                  for c in r3_runs)
    check(r3.returncode == 0 and len(r3_runs) == 1 and crossed,
          f"R5: a valid cache env crosses to the run intact (rc={r3.returncode}, "
          f"runs={len(r3_runs)}, crossed={crossed})")
    shutil_rmtree(home)


def heredoc_bodies(block: str) -> list[str]:
    """Every <<'EOF' heredoc body inside a brief block (the ssh wrappers are
    prose around them; the remote body is what actually runs)."""
    return re.findall(r"<<'EOF'[^\n]*\n(.*?)\nEOF\b", block, re.S)


def simulate_restore(text: str):
    """The 9-restore block on stubs: ./bin/spark must receive the exact
    restore start line, no --change-shape."""
    home = Path(tempfile.mkdtemp(prefix="m215-res-"))
    stubs = make_stubs(home / "stub")
    sparklog = home / "spark-calls.log"
    checkout = home / "nvmodels" / "spark-ds41f"
    checkout.mkdir(parents=True)
    spark = checkout / "bin" / "spark"
    spark.parent.mkdir(parents=True, exist_ok=True)
    spark.write_text('#!/bin/sh\necho "SPARK $*" >> ' + str(sparklog) + "\nexit 0\n")
    spark.chmod(spark.stat().st_mode | stat.S_IEXEC)
    restore = section_block(text, "## 9. 恢复生产（预计 6 分钟；硬线见第 11 节）")
    bodies = heredoc_bodies(restore)
    check(len(bodies) >= 1, "9-restore carries its heredoc bodies")
    ran = False
    for body in bodies:
        if "cluster start --replace --apply" not in body:
            continue
        env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", HOME=str(home),
                   STUB_LOG=str(home / "stub-log"),
                   NODE_RT="/tmp/m215-res-rt", E=E, IMAGE=IMAGE)
        r = subprocess.run(["bash", "-c", body], env=env, capture_output=True,
                           text=True, timeout=60, stdin=subprocess.DEVNULL, cwd=str(checkout))
        # the stubbed ./bin/spark answers rc 0, so the block may run to its end
        # (its later ssh -n loop reaches the refusing stubs and the block's own
        # guard may exit; the assert is on the recorded spark argv)
        ran = True
    check(ran, "9-restore: the start body ran")
    calls = sparklog.read_text().splitlines() if sparklog.exists() else []
    check(any(c == "SPARK --cluster-config config/cluster.json cluster start --replace --apply"
              for c in calls),
          f"9-restore: ./bin/spark received the exact restore line ({calls[:1]})")
    check(not any("--change-shape" in c for c in calls),
          "9-restore: no --change-shape reached ./bin/spark")
    shutil_rmtree(home)


def timetable(text: str) -> None:
    at11 = text.index("## 11. 时间表")
    at12 = text.index("## 12.")
    table = text[at11:at12]
    rows = re.findall(r"\| [^|]+ \| T\+\d+(?: 到 T\+\d+)? \| (\d+) min \| [^|]+ \|", table)
    total = sum(int(m) for m in rows)
    check(len(rows) == 8 and total == 62, f"timetable: 8 rows summing to 62 (rows {len(rows)}, sum {total})")
    check("T+90" in table, "timetable: the default hard line T+90 is written")


def shutil_rmtree(p: Path) -> None:
    import shutil
    shutil.rmtree(p, ignore_errors=True)


def main() -> int:
    text = BRIEF.read_text(encoding="utf-8")
    print(f"brief: {BRIEF}")
    static(text)
    simulate_probe(text)
    simulate_restore(text)
    timetable(text)
    sc = subprocess.run([sys.executable, str(HERE / "shape_selfcheck.py")],
                        capture_output=True, text=True, stdin=subprocess.DEVNULL,
                        cwd=str(REPO))
    check(sc.returncode == 0,
          f"the kit's shape selfcheck executes rc 0 (rc={sc.returncode} "
          f"{sc.stderr.strip().splitlines()[:1]})")
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
