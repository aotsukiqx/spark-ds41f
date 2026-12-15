#!/usr/bin/env python3
"""Offline check of experiments/2026-12-15-ds1214-qualification/window-brief.md: nothing here reaches a node.

  experiments/2026-12-15-ds1214-qualification/scripts/brief_check.py

1. Every ```sh block and every ``<<'EOF'`` heredoc body passes ``bash -n`` (the pattern allows
   `` | tee ...`` after the delimiter); every ``PY`` heredoc compiles.
2. No extracted body keeps its ``ssh ... 'bash -s'`` opener line.
3. Every ``./bin/spark``, ``python3``, ``ssh -n``, ``ssh sparkeb1a`` and ``scp`` line carries
   ``</dev/null`` (the body is its own stdin); a line that opens a heredoc reads that heredoc.
4. The six determinism commands appear verbatim, twice (once a boot), with the three flags on
   both token_determinism_text.py lines.
5. The stop gate's body runs with HOME redirected and fake docker, curl and bin/spark: metrics
   unreachable, one metric line missing and non-zero in-flight all exit non-zero without the
   stop; only a drain to zero stops; production already stopped prints and exits 0.
A refusing ssh is first on PATH throughout; every call it refused is listed at the end.
Exit 0 when every check holds.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIEF = HERE.parent / "window-brief.md"
CANONICAL = [
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL",
]
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp )")
FAILED = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def run_check(command: list[str], source: str) -> str:
    result = subprocess.run(command, input=source, text=True, capture_output=True, check=False)
    return result.stderr.strip()


def simulate(body: str) -> None:
    sim = Path(tempfile.mkdtemp(prefix="ds1214-brief-sim-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "nvmodels/spark-ds41f/bin").mkdir(parents=True)
    (home / "rt1215").mkdir()
    bin_dir.mkdir()
    ssh_log, calls = sim / "ssh-attempts.log", sim / "spark-calls.log"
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
    (home / "nvmodels/spark-ds41f/bin/spark").write_text(
        f'#!/bin/sh\necho "$*" >> {calls}\necho "live: running: 4 nodes (fake)"\nexit 0\n')
    (sim / "env.sh").write_text('sleep() { CURL_POLL=$((CURL_POLL + 1)); export CURL_POLL; }\n')
    for name in ("ssh", "docker", "nvidia-smi", "curl"):
        (bin_dir / name).chmod(0o755)
    (home / "nvmodels/spark-ds41f/bin/spark").chmod(0o755)
    # label, queue of metric answers, docker running, expected rc, expected stops, expected polls, expected last in_flight
    cases = [
        ("metrics unreachable", "down", "true", 2, 0, 12, "unknown"),
        ("one metric line missing", "partial", "true", 2, 0, 12, "unknown"),
        ("in flight 3", "busy", "true", 2, 0, 12, "3"),
        ("drained to 0", "zero", "true", 255, 1, 1, "0"),
        ("drains after three busy polls", "busy,busy,busy,zero", "true", 255, 1, 4, "0"),
        ("production already stopped", "zero", "false", 0, 0, 0, None),
    ]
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
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-8:]))
    refused = ssh_log.read_text().splitlines() if ssh_log.exists() else []
    print(f"ssh calls refused by the stub during the simulation: {len(refused)}")
    for line in refused:
        print("    " + line[:150])
    check(not any(re.search(r"sparkeb1a|spark141e|sparka89f|spark2fe7", line) for line in refused),
          "no call to a real alias was attempted (only the body's inner node loop reached the stub)")
    shutil.rmtree(sim, ignore_errors=True)


def main() -> int:
    text = BRIEF.read_text()
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    bodies = []
    print(f"{len(blocks)} sh blocks")
    for index, block in enumerate(blocks, 1):
        error = run_check(["bash", "-n"], block + "\n")
        check(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            bodies.append(body)
            error = run_check(["bash", "-n"], body + "\n")
            check(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = run_check([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"], inner.group(1) + "\n")
                check(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    print(f"{len(bodies)} heredoc bodies")
    lines = [line for block in blocks for line in block.splitlines()]
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#")
               and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    check(bool(readers) and not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null"
                                        + (f"; naked: {naked}" if naked else ""))

    found = [re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip())
             for line in lines if re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) in CANONICAL]
    check(found == CANONICAL * 2, "the six determinism commands appear verbatim, twice, in order: " + str(
        [CANONICAL.index(command) for command in found]))
    det_lines = [line for line in lines if "token_determinism_text.py" in line and line.strip().startswith("python3")]
    check(len(det_lines) == 4 and all("--tokens 192 --long-lines 700 --wide" in line for line in det_lines),
          "both token_determinism_text.py lines of both boots carry --tokens 192 --long-lines 700 --wide")
    suite_lines = [line for line in lines if "bench --suite release-eb1a" in line]
    check(len(suite_lines) == 2 and all("--cool-below 60" in line and "--cool-timeout" not in line
                                        and "--compare none --allow-mismatch" in line for line in suite_lines),
          "two suite commands, both with --compare none --allow-mismatch --cool-below 60 and no --cool-timeout")
    for script in ("restore.sh", "drop-engram-packed.py", "det_compare.py", "suite_lines.py"):
        check((HERE / script).is_file(), f"{script} exists beside this check")

    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        simulate(stop[0])
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
