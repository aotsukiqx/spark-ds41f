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
6. The relay: the 1.4 block packs the window commit before the stop and starts no ssh, scp,
   sftp or rsync command; the 3.1 block's only outward command is the one scp line; the 3.2
   block equals lines 282-292 of the brief at 10784d3086.
7. The relay functions run against a placeholder ``fork`` (a local bare repository whose
   objects come from this checkout through alternates; no GitHub): the pack succeeds for the
   window tip, refuses a wrong tip, a missing remote, a tip outside 3b6d47277 and a commit
   without one script, and touches none of the four stubs; relay_bundle sends once.
A refusing ssh is first on PATH throughout; every call it refused is listed at the end.
The brief path may be given as the only argument (a copy under /tmp for a mutation).
Exit 0 when every check holds.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent / "window-brief.md"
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


RELAY_COMMIT = "10784d3086"
BRIEF_AT_RELAY_COMMIT = "experiments/2026-12-15-ds1214-qualification/window-brief.md"
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点（本机唯一一条对外命令）"
DIST_HEADING = "### 3.2 头节点分发、四节点检出、两个脚本拷到检出之外（恢复时检出已经退回，检出里的副本就没了）"
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
SCP_LINE = ('  scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle </dev/null '
            '|| { echo "scp of the bundle failed"; return 1; }')
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
GUARD_LINE = (f'  case "$H_DROP $H_RESTORE" in *{EMPTY_SHA256}*) '
              'echo "a script is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac')
BUNDLE = "/tmp/ds1214.bundle"
WINDOW_BRANCH = "aotsukiqx/ds1214-qualification-window"
SCRIPTS = "experiments/2026-12-15-ds1214-qualification/scripts"
STUBS = ("ssh", "scp", "sftp", "rsync")
REPO = HERE.parents[2]


def section_block(text: str, heading: str):
    """The first ```sh block after `heading`, up to the next heading of level 1 to 3."""
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    match = re.search(r"```sh\n(.*?)\n```", rest[:following.start()] if following else rest, re.S)
    return match.group(1) if match else None


def git(*args: str, cwd=None, check: bool = True):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()[:200]}")
    return result


def relay_static(text: str):
    pack = section_block(text, PACK_HEADING)
    relay = section_block(text, RELAY_HEADING)
    dist = section_block(text, DIST_HEADING)
    check(pack is not None and "git bundle create /tmp/ds1214.bundle" in pack
          and '[ "$bundle_head" = "$WINDOW_SHA" ]' in pack,
          "step1_pack_block_present: the 1.4 block is there, creates /tmp/ds1214.bundle and compares bundle_head with $WINDOW_SHA")
    pack_outward = [line.strip() for line in (pack or "").splitlines() if OUTWARD.search(line)]
    check(pack is not None and not pack_outward,
          "step1_pack_no_outward_command: no ssh, scp, sftp or rsync command starts in the 1.4 block"
          + (f"; found: {pack_outward}" if pack_outward else ""))
    check(pack is not None and GUARD_LINE in pack.splitlines(),
          "step1_pack_guards_empty_hash: the 1.4 block has the case line that stops on the sha256 of empty input")
    relay_outward = [line for line in (relay or "").splitlines() if OUTWARD.search(line)]
    check(relay is not None and relay_outward == [SCP_LINE] and "git fetch" not in relay,
          "step3_local_single_outward_command: the 3.1 block's only outward command is the one scp line, and it has no git fetch"
          + (f"; found: {relay_outward}" if relay_outward != [SCP_LINE] else ""))
    old = git("show", f"{RELAY_COMMIT}:{BRIEF_AT_RELAY_COMMIT}", cwd=REPO, check=False)
    # The block that opens at line 281 ("```sh") of that version: line 282 up to the closing fence.
    old_lines = old.stdout.splitlines(keepends=True)
    anchored = old.returncode == 0 and len(old_lines) > 282 and old_lines[280] == "```sh\n"
    end = next((i for i in range(281, len(old_lines)) if old_lines[i] == "```\n"), 281) if anchored else 281
    expected = "".join(old_lines[281:end])
    same = anchored and dist is not None and dist + "\n" == expected
    detail = "" if anchored else f"; git show {RELAY_COMMIT} failed or line 281 is not an opening fence: {old.stderr.strip()[:120]}"
    check(same, "step3_distribution_unchanged: the 3.2 block equals lines 282-292 of the brief at 10784d3086, byte for byte" + detail)
    return pack, relay


def simulate_relay(pack: str, relay: str) -> None:
    if pack is None or relay is None:
        check(False, "sim_pack_ok: the 1.4 and 3.1 blocks are both present (the relay simulations did not run)")
        return
    sim = Path(tempfile.mkdtemp(prefix="ds1214-relay-sim-"))
    home, stubs, bin_dir = sim / "home", sim / "stubs", sim / "bin"
    (home / "rt1215").mkdir(parents=True)
    stubs.mkdir()
    bin_dir.mkdir()
    # scp records the call and answers 0 (the stand-in for the one send); ssh, sftp and rsync refuse.
    for name in STUBS:
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {stubs}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "ds1214.bundle")
    window_ref = next((ref for ref in (f"refs/heads/{WINDOW_BRANCH}", f"refs/remotes/fork/{WINDOW_BRANCH}")
                       if git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}", cwd=REPO, check=False).returncode == 0), None)
    if window_ref is None:
        check(False, f"sim_pack_ok: this checkout has a ref of {WINDOW_BRANCH} for the placeholder remote (the relay simulations did not run)")
        shutil.rmtree(sim, ignore_errors=True)
        return
    window_sha = git("rev-parse", window_ref, cwd=REPO).stdout.strip()
    objects = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=REPO).stdout.strip()) / "objects"

    def with_alternates(path: Path) -> Path:
        """The repository sees this checkout's objects through alternates: nothing is copied."""
        (path / "objects/info").mkdir(parents=True, exist_ok=True)
        (path / "objects/info/alternates").write_text(f"{objects}\n")
        return path

    def placeholder(name: str) -> Path:
        path = sim / name
        git("init", "--quiet", "--bare", str(path))
        return with_alternates(path)

    def workdir(remote: Path) -> Path:
        path = sim / f"wt-{len(list(sim.glob('wt-*'))) + 1}"
        git("init", "--quiet", str(path))
        with_alternates(path)
        git("remote", "add", "fork", str(remote), cwd=path)
        return path

    def stub_lines(name: str) -> list:
        path = stubs / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def clear_stubs() -> None:
        for name in STUBS:
            (stubs / f"{name}.log").write_text("")

    def run(block: str, cwd: Path, sha: str, tail: str = ""):
        # The one substitution: every line but the scp line names the bundle under the temp directory.
        body = "\n".join(line if OUTWARD.search(line) else line.replace(BUNDLE, bundle) for line in block.splitlines())
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", WINDOW_SHA=sha)
        return subprocess.run(["bash", "-s"], input=body + "\n" + tail, text=True, capture_output=True, env=env,
                              cwd=cwd, check=False)

    def blob_sha(path: str) -> str:
        blob = subprocess.run(["git", "-C", str(REPO), "show", f"{window_sha}:{path}"], capture_output=True, check=False,
                              stdin=subprocess.DEVNULL).stdout
        return hashlib.sha256(blob).hexdigest()

    bare = placeholder("fork.git")
    git("fetch", "--quiet", str(REPO), f"+{window_ref}:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    wt = workdir(bare)
    h_drop, h_restore = blob_sha(f"{SCRIPTS}/drop-engram-packed.py"), blob_sha(f"{SCRIPTS}/restore.sh")
    wrong = window_sha[:-1] + ("0" if window_sha[-1] != "0" else "1")

    clear_stubs()
    result = run(pack, wt, window_sha, '\necho "H_DROP=$H_DROP"\necho "H_RESTORE=$H_RESTORE"\necho "bundle_head=$bundle_head"\n')
    listed = git("bundle", "list-heads", bundle, cwd=wt, check=False).stdout.split()
    receipt_path = home / "rt1215/1-relay-local.txt"
    receipt = receipt_path.read_text() if receipt_path.exists() else ""
    check(result.returncode == 0 and "commits over 3b6d47277: 3" in result.stdout
          and f"bundle_head={window_sha}" in result.stdout and listed[:1] == [window_sha]
          and f"H_DROP={h_drop}" in result.stdout and f"H_RESTORE={h_restore}" in result.stdout
          and EMPTY_SHA256 not in (h_drop, h_restore)
          and f"bundle_head={window_sha}" in receipt and f"H_DROP={h_drop} H_RESTORE={h_restore}" in receipt,
          "sim_pack_ok: pack_window_commit returns 0, prints commits over 3b6d47277: 3, bundle_head and the bundle's "
          "list-heads equal WINDOW_SHA, H_DROP and H_RESTORE equal sha256 of git show at WINDOW_SHA and neither is the "
          "sha256 of empty input, and 1-relay-local.txt carries the same values")

    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/ds1214-window/", cwd=wt).stdout.strip()
    check(result.returncode == 1 and "relay tip is" in result.stdout and not left,
          "sim_pack_wrong_sha: a WINDOW_SHA off by one digit returns 1, prints 'relay tip is' and leaves no temporary ref")

    result = run(pack, workdir(sim / "no-such-remote.git"), window_sha)
    check(result.returncode == 1 and "fetch failed" in result.stdout,
          "sim_pack_fetch_fails: a remote path that does not exist returns 1 and prints 'fetch failed'")

    orphan = sim / "orphan"
    git("init", "--quiet", str(orphan))
    identity = ("-c", "user.name=sim", "-c", "user.email=sim@example.invalid", "-c", "commit.gpgsign=false")
    git(*identity, "commit", "--quiet", "--allow-empty", "-m", "outside the base", cwd=orphan)
    orphan_sha = git("rev-parse", "HEAD", cwd=orphan).stdout.strip()
    outside = placeholder("orphan.git")
    git("push", "--quiet", str(outside), f"HEAD:refs/heads/{WINDOW_BRANCH}", cwd=orphan)
    result = run(pack, workdir(outside), orphan_sha)
    check(result.returncode == 1 and "does not descend" in result.stdout,
          "sim_pack_not_descendant: a remote branch whose tip is not under 3b6d47277 returns 1 and prints 'does not descend'")

    # A commit on top of the window tip without drop-engram-packed.py, made the branch of the placeholder remote
    # (index and plumbing only: no working tree is checked out).
    git("read-tree", window_sha, cwd=wt)
    git("update-index", "--force-remove", f"{SCRIPTS}/drop-engram-packed.py", cwd=wt)
    missing_tree = git("write-tree", cwd=wt).stdout.strip()
    missing_sha = git(*identity, "commit-tree", missing_tree, "-p", window_sha, "-m", "without drop-engram-packed.py",
                      cwd=wt).stdout.strip()
    git("push", "--quiet", str(bare), f"{missing_sha}:refs/heads/{WINDOW_BRANCH}", cwd=wt)
    result = run(pack, workdir(bare), missing_sha)
    check(result.returncode == 1 and "sha256 of empty input" in result.stdout,
          "sim_pack_missing_script: a WINDOW_SHA whose tree lacks drop-engram-packed.py returns 1 and prints "
          "'sha256 of empty input'")
    touched = {name: len(stub_lines(name)) for name in STUBS}
    check(not any(touched.values()),
          "sim_pack_touches_no_stub: after every pack simulation the ssh, scp, sftp and rsync logs are empty"
          + (f"; lines: {touched}" if any(touched.values()) else ""))

    git("update-ref", f"refs/heads/{WINDOW_BRANCH}", window_sha, cwd=bare)
    run(pack, wt, window_sha)  # the bundle for WINDOW_SHA again, for the relay simulations
    clear_stubs()
    result = run(relay, wt, window_sha)
    check(result.returncode == 0 and stub_lines("scp") == ["scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle"]
          and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          "sim_relay_bundle_sends_once: relay_bundle returns 0 for the bundle made from WINDOW_SHA, the scp stub logged "
          "exactly 'scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle', and ssh, sftp and rsync logged nothing")
    clear_stubs()
    result = run(relay, wt, wrong)
    check(result.returncode == 1 and "not sending it" in result.stdout and not stub_lines("scp"),
          "sim_relay_bundle_wrong_head: a WINDOW_SHA the bundle does not hold returns 1, prints 'not sending it', and scp is not called")
    shutil.rmtree(sim, ignore_errors=True)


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
    print(f"brief: {BRIEF}")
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

    pack, relay = relay_static(text)
    simulate_relay(pack, relay)

    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        simulate(stop[0])
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
