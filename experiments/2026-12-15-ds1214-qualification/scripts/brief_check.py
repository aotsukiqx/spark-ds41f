#!/usr/bin/env python3
"""Offline check of the two item 100 window briefs: nothing here reaches a node.

  experiments/2026-12-15-ds1214-qualification/scripts/brief_check.py [--first COPY] [--suites COPY] [--only first|suites]

Without arguments both briefs are checked; ``--first`` and ``--suites`` name copies under /tmp for a
mutation (a lone positional argument is the first brief's copy, as before).

window-brief.md (the first window), unchanged: 1-7 below, 79 checks.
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

suites-window-brief.md (the second window), 16 checks:
1-2. ``bash -n``, ``PY`` heredocs, no opener line, ``</dev/null`` on every stdin-reading line.
3. The local blocks start exactly the 18 outward lines they should, in order; the 3.1 scp line
   on its own.
4. Every reused block (1.2, 1.3 Engram hashes, 2.1, 2.3, 3.1, 3.2, 5.1, the 5.2 hold block)
   equals its block of window-brief.md at cf8984402 byte for byte (heredoc bodies; plain
   blocks without their local ``| tee``). The 1.3 precheck body differs by one line (its
   read-only ``ls -ld`` of the Engram directory no longer carries ``sudo -n``); the 1.3
   archive block, new in the second brief, keeps its ``find`` line verbatim with ``hb.log``
   among the names it leaves; 2.2 differs by its ``if pgrep`` branch only (a carried-over
   hold gets holder, rule and note rewritten, ``since`` kept, no second heartbeat; the body
   from ``cat > ~/spark-hold.json <<JSON`` on is window 1's). The 4.2 boot block differs by
   the one ARM line (the dev arm).
5. The 4.1 body differs from window-brief.md's by the list-mode step (7 lines before the --apply
   loop, present verbatim; its call to the drop script carries neither --apply nor sudo), the
   hash gate after it (6 lines, present verbatim, no --apply and no sudo: the two 16-digit sha256
   prefixes in each node's list receipt must be the two in its engram-before record), one
   deleted line (the grep -L test) and the two rc=0-counting lines.
6. No ``grep -L``, ``-l`` or ``--files-without-match`` is judged by an if, &&, || or while.
7. The stop gate (the same six cases as the first brief).
8. The 4.1 body with HOME redirected. The stand-in prints the real shape of a list receipt (two
   ``packed ... sha256=<16 digits>`` lines from the node name, one ``candidates=2`` line) and
   each node's ``engram-before.<node>.txt`` holds the two full digests behind the node prefix:
   four nodes exit 0 (all four pass the hash gate; the four list calls precede the four --apply
   calls); one node's list call exiting 1, 2 or 3, a list receipt without its rc line, an
   unreachable node, an empty list file or no files at all -> ABORT at the list rc gate, exit 3,
   no --apply call; one changed digit in a before-record or in a list receipt, ``candidates=1``,
   a list receipt with one packed line or none, a before-record with one hash line, empty or
   missing -> ABORT naming the node at the hash gate, exit 3, no --apply call; one node's
   removal exiting 2 or 3, or an empty drop file -> ABORT, exit 3. The 4.2b body: four
   ``dev_mode_lines=1`` lines; a node without the variable shows 0.
9. ``restore_sim.sh`` over its ten scenarios exits 0.
10. Exactly two ``bench --suite`` lines, verbatim, with ``--cool-below 60 --cool-timeout 900``,
    each ``--compare`` directory present and a record of the same suite.
11. ``suite_lines.py`` on the 1201 records and on copies with one change (no c8 file, one digest
    digit, an exit of 1, c1 at 70, c16 at 250), and byte-identical to the first window's script
    on release-eb1a records.
12. ``drop-engram-packed.py`` and ``restore.sh`` are the blobs of cf8984402; the drop script's
    19 unit tests pass.
13. The relay: the second brief's 1.4 and 3.1 against the placeholder ``fork`` on branch
    ``aotsukiqx/ds1214-suites-window``: a descendant of 7a20e793d with the two scripts and the
    dev arm unchanged packs (three 'commits over' counts, H_DROP, H_RESTORE, H_DEV, the receipt);
    a wrong tip, a missing remote, a tip outside 3b6d47277, outside cf8984402, outside 7a20e793d,
    a changed drop script or a changed dev arm each return 1; relay_bundle sends once.
14. The timetable: every row equals its heading's span and minutes, rows join end to end, the
    minutes sum to the stated total, each skip rule's threshold is the sum of the timeouts it
    names; the 4.3 rule's band (``left >= 76，或 30 到 61``) ends at 4.4's threshold and starts
    at the basis without 4.4; the hard-line example follows the rules (4.3 runs inside its band
    and the restore begins after its timeout); and the hard line's default is one number in the
    timetable, the 0.1 block and the skip rules.
15. Every call the refusing stubs (first on PATH throughout) and the simulations' ssh stand-ins
    saw is listed; nothing but the bodies' own inner ``ssh -n <node>`` lines may appear.
16. The four hard-line numbers (single-stream c1; sampled c16, c8, c1): the brief's stop
    condition and its 4.3 hard-line sentence, the README's Hard lines sentence and
    suite_lines.py's hard lines each carry the record's ``summary.output_tps.mean`` to two
    decimals and its 90 % to one decimal (ROUND_HALF_UP, read from the 1201 records as written);
    the brief names the eight figures nowhere else.
Exit 0 when every check holds.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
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


def first_difference(old: list[str], new: list[str], old_label: str = "old", new_label: str = "new") -> str:
    """Where two line lists part: the 1-based body line, and the two lines around their first differing character."""
    for index, (a, b) in enumerate(zip(old, new), 1):
        if a != b:
            at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            return f"body line {index}: {old_label} {a[max(0, at - 40):at + 60]!r} / {new_label} {b[max(0, at - 40):at + 60]!r}"
    if len(old) == len(new):
        return f"no line differs ({len(old)} lines each)"
    return f"every shared line is equal, but the lengths differ: {len(old)} vs {len(new)}"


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


def simulate(body: str, prefix: str = "") -> None:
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
        check(ok, f"{prefix}stop gate: {label}: rc={result.returncode} (expected {expected_rc}), cluster stop called {made} time(s) "
                  f"(expected {expected_stops}), in_flight readings {inflight}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-8:]))
    refused = ssh_log.read_text().splitlines() if ssh_log.exists() else []
    STUB_CALLS.extend(("stop gate", line) for line in refused)
    print(f"ssh calls refused by the stub during the simulation: {len(refused)}")
    for line in refused:
        print("    " + line[:150])
    check(not any(re.search(r"sparkeb1a|spark141e|sparka89f|spark2fe7", line) for line in refused),
          f"{prefix}no call to a real alias was attempted (only the body's inner node loop reached the stub)")
    shutil.rmtree(sim, ignore_errors=True)


def check_first(text: str) -> int:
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
    return 1 if FAILED else 0


# ---- the second brief: suites-window-brief.md (item 100, second window) ----
SUITES_BRIEF = HERE.parent / "suites-window-brief.md"
W1_COMMIT = "cf89844029a2e8cbc2085caa2baa821a570c5a14"
DEV_COMMIT = "7a20e793d2d1613d4e20e69f281430f23d18a3f8"
W1_PARENT = "10784d3086"
WINDOW_BRANCH_2 = "aotsukiqx/ds1214-suites-window"
EXP = "experiments/2026-12-15-ds1214-qualification"
DEV_ARM = f"{EXP}/tp4-switched-1214-dev.json"
H_DROP_W1 = "46cb482a0897d8c46b02d95134aaccc640efd96302351cdbcd74f6d52738b7e6"
H_RESTORE_W1 = "ef3c2f63750e016642f37e8d2622cf79220e94f7c32d16b4204aba0f1c6a8726"
H_DEV = "795b1069dcbe49d47b2d9b09c9b7591ceeb02d79dcaa6c92aa657fe2c6364fa8"
PROD_ARM = f"{EXP}/tp4-switched-1214.json"
H13_W1 = "### 1.3 头节点上的只读预检"
H13_NEW = "### 1.3 头节点上的归档与只读预检"
H21 = "### 2.1 自愈（若 1.3 里是 `active`）"
H22 = "### 2.2 写 hold 与心跳"
H23 = "### 2.3 在途门，然后停产"
H42_W1 = "### 4.2 启动 1214（第一次）与三样核对（T+19 到 T+24，预计 5 分钟）"
H41_NEW = "### 4.1 删 1017 的 Engram（T+6 到 T+9，预计 3 分钟）"
H41_W1 = "### 4.1 删 1017 的 Engram（T+14 到 T+19，预计 5 分钟）"
H42_NEW = "### 4.2 启动 1214 与三样核对（T+9 到 T+12，预计 3 分钟）"
# (label, heading in the first brief, heading in the second brief, block number there, block number here, heredoc?)
PAIRS = [
    ("1.2 aliases", "### 1.2 四个别名各打到哪个主机", "### 1.2 四个别名各打到哪个主机", 1, 1, False),
    ("1.3 Engram hashes", H13_W1, H13_NEW, 2, 3, True),
    ("2.1", H21, H21, 1, 1, False),
    ("2.3", H23, H23, 1, 1, True),
    ("3.1", RELAY_HEADING, RELAY_HEADING, 1, 1, False),
    ("3.2", DIST_HEADING, DIST_HEADING, 1, 1, True),
    ("5.1", "### 6.1 跑恢复脚本", "### 5.1 跑恢复脚本（T+40 到 T+46，预计 6 分钟）", 1, 1, False),
    ("5.2 hold", "### 6.2 收尾", "### 5.2 收尾（T+46 到 T+48，预计 2 分钟）", 1, 1, True),
]
# The 1.3 precheck body (block 2 of the second brief's 1.3) is window 1's 1.3 precheck (block 1 there) by one
# line: the read-only ls -ld of the Engram directory runs without sudo -n (a plain ls -ld prints the same line)
LS_OLD = "sudo -n ls -ld "
LS_NEW = "ls -ld "
# The 1.3 archive body (block 1) is new in the second brief: window 1 has no counterpart, so its find line is
# pinned. hb.log stays behind with the three scripts: a hold.py carried over from the previous window has its
# stdout on that file (2.2 appends to it), and an open handle follows the inode wherever the file is moved
ARCHIVE_FIND = ("  find ~/rt1215 -mindepth 1 -maxdepth 1 ! -name hold.py ! -name drop-engram-packed.py "
                "! -name restore.sh ! -name hb.log ! -name 'prev-*' -exec mv -t \"$P\" {} +")
# 2.2: window 1's body with its if pgrep branch replaced. A hold left by the previous window keeps since and
# its running hold.py (no second heartbeat); holder, rule and note are rewritten and the heartbeat stamped
# once. The rule text is the hold JSON's (unchanged below the branch); the holder still starts with 大都督,
# or the running hold.py would break its loop
IF_22 = 'if pgrep -af "[h]old.py"; then'
HOLD_JSON = "cat > ~/spark-hold.json <<JSON"
RULE_22 = ('"Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. '
           'Production is stopped for the 1214-weights qualification on the 1201 image (item 100); '
           'the holder restores production before closing."')
OLD_22_BRANCH = [
    IF_22,
    '  echo "existing hold.py detected: keeping ~/spark-hold.json unchanged and not starting a second heartbeat"',
    "  cat ~/spark-hold.json",
    "  exit 0",
    "fi",
]
NEW_22_BRANCH = [
    IF_22,
    '  echo "existing hold.py detected: rewriting holder, rule and note; keeping since; not starting a second heartbeat"',
    "  python3 - <<'PY'",
    "import datetime, json, pathlib",
    'path = pathlib.Path.home() / "spark-hold.json"',
    "hold = json.loads(path.read_text())",
    'if not hold.get("holder", "").startswith("大都督"):',
    '    raise SystemExit("existing hold is not the coordinator\'s: leaving it unchanged")',
    'hold["holder"] = "大都督 (Orca bot, on the owner\'s behalf) via worker <你的 dispatch id>"',
    f'hold["rule"] = {RULE_22}',
    'hold["note"] = "experiments/2026-12-15-ds1214-qualification/suites-window-brief.md; owner kept the window open"',
    'hold["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")',
    'path.write_text(json.dumps(hold, indent=2) + "\\n")',
    "PY",
    "  cat ~/spark-hold.json",
    "  exit 0",
    "fi",
]
OLD_41 = ("if grep -L '^rc=0$' ~/rt1215/drop-1017.*.txt; then echo \"ABORT: a node did not remove its files\"; exit 3; fi")
NEW_41 = [
    "ZERO=$(cat ~/rt1215/drop-1017.spark-eb1a.txt ~/rt1215/drop-1017.spark-a89f.txt ~/rt1215/drop-1017.spark-2fe7.txt "
    "~/rt1215/drop-1017.spark-141e.txt 2>/dev/null | grep -c '^rc=0$')",
    '[ "$ZERO" = 4 ] || { echo "ABORT: nodes whose removal ended with rc=0: ${ZERO} of 4"; exit 3; }',
]
# The list-mode step the second window runs before the --apply loop: lists only (no --apply, no sudo)
LIST_41 = [
    "for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do",
    "  (ssh -n $n 'python3 ~/rt1215/drop-engram-packed.py --home /home/colin' </dev/null > ~/rt1215/list-1017.$n.txt 2>&1; "
    'echo "rc=$?" >> ~/rt1215/list-1017.$n.txt) &',
    "done",
    "wait",
    "cat ~/rt1215/list-1017.spark-eb1a.txt ~/rt1215/list-1017.spark-a89f.txt ~/rt1215/list-1017.spark-2fe7.txt ~/rt1215/list-1017.spark-141e.txt",
    "ZERO=$(cat ~/rt1215/list-1017.spark-eb1a.txt ~/rt1215/list-1017.spark-a89f.txt ~/rt1215/list-1017.spark-2fe7.txt "
    "~/rt1215/list-1017.spark-141e.txt 2>/dev/null | grep -c '^rc=0$')",
    '[ "$ZERO" = 4 ] || { echo "ABORT: list mode: nodes that ended with rc=0: ${ZERO} of 4"; exit 3; }',
]
# The hash gate after the list rc gate and before the --apply loop: the 16-digit sha256 prefixes the list step
# printed must be the two in the node's engram-before record (lists only; no --apply, no sudo)
HASH_41 = [
    "hash_gate() { A=$(grep -oE '[0-9a-f]{64}' \"$1\" | cut -c1-16 | sort); B=$(grep -oE 'sha256=[0-9a-f]{16}' \"$2\" | cut -d= -f2 | sort)",
    "  NA=$(printf '%s\\n' \"$A\" | grep -c .); C=$(grep -c '^drop-engram-packed: packed engram-' \"$2\"); "
    "K=$(grep -c '^drop-engram-packed: candidates=2 ' \"$2\")",
    "  [ \"$NA\" = 2 ] && [ \"$C\" = 2 ] && [ \"$K\" = 1 ] && [ \"$(printf '%s\\n' \"$A\")\" = \"$(printf '%s\\n' \"$B\")\" ]; }",
    "for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do",
    "  hash_gate ~/rt1215/engram-before.$n.txt ~/rt1215/list-1017.$n.txt || { echo \"ABORT: list mode: $n packed files differ from engram-before\"; exit 3; }",
    "done",
]
ARM_LINE_OLD = f"ARM={PROD_ARM}"
ARM_LINE_NEW = f"ARM={DEV_ARM}"
SS_LINE = (f"./bin/spark --cluster-config $ARM bench --suite single-stream --compare "
           "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream --allow-mismatch "
           "--cool-below 60 --cool-timeout 900 --label 1214-b3 --output ~/rt1215/suites/1214-single-stream/1214-b3 "
           '</dev/null; echo "ss rc=$?"')
SAMPLED_LINE = (f"./bin/spark --cluster-config $ARM bench --suite sampled --compare "
                "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled --allow-mismatch "
                "--cool-below 60 --cool-timeout 900 --label 1214-b3 --output ~/rt1215/suites/1214-sampled/1214-b3 "
                '</dev/null; echo "sampled rc=$?"')
# Every line of the second brief's local blocks that starts an outward command, in document order
# (the 3.1 function's scp line is checked on its own: relay_bundle sends exactly once).
OUTWARD_18 = [
    'a=${pair%%:*}; want=${pair##*:}; got=$(ssh -n "$a" \'hostname\' </dev/null 2>&1)',
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-archive.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-precheck.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/1-precheck-engram.txt",
    "ssh -n sparkeb1a 'systemctl --user stop dsv41-watchdog.service; systemctl --user is-active dsv41-watchdog.service || true' "
    "</dev/null | tee ~/rt1215w2/2-watchdog.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/2-hold.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/2-stop.txt",
    'ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA H_DROP=$H_DROP H_RESTORE=$H_RESTORE bash -s" <<\'EOF\' | tee ~/rt1215w2/3-relay.txt',
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-drop-1017.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-boot1.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-boot1-dev.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-single-stream.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/4-sampled.txt",
    "ssh sparkeb1a 'bash ~/rt1215/restore.sh </dev/null 2>&1; echo \"restore rc=$?\"' </dev/null | tee ~/rt1215w2/5-restore.txt",
    "ssh sparkeb1a 'bash -s' <<'EOF' | tee ~/rt1215w2/5-hold.txt",
    "ssh sparkeb1a 'cd ~/nvmodels/spark-ds41f && python3 scripts/sonar_table.py --suites-dir ~/rt1215/suites 1214-single-stream 1214-b3 "
    "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-single-stream </dev/null; echo \"ss table rc=$?\"; "
    "python3 scripts/sonar_table.py --suites-dir ~/rt1215/suites 1214-sampled 1214-b3 "
    "manifests/suites/2026-12-01-spark-ds41f-1201-tp4-switched-sampled </dev/null; echo \"sampled table rc=$?\"' </dev/null "
    "| tee ~/rt1215w2/5-tables.txt",
    "scp -r -q sparkeb1a:rt1215/suites/1214-single-stream sparkeb1a:rt1215/suites/1214-sampled ~/rt1215w2/head/ </dev/null "
    '|| echo "fetch suites: not everything was copied"',
    "scp -q 'sparkeb1a:rt1215/engram-before.*.txt' 'sparkeb1a:rt1215/drop-1017.*.txt' sparkeb1a:rt1215/boot1-engram.txt "
    '~/rt1215w2/head/ </dev/null || echo "fetch receipts: not everything was copied"',
]
STUB_CALLS: list[tuple[str, str]] = []  # (simulation, command) as each refusing or fake stub was asked to run it


def nth_block(text: str, heading: str, n: int):
    blocks = re.findall(r"```sh\n(.*?)\n```", section(text, heading), re.S)
    return blocks[n - 1] if len(blocks) >= n else None


def section(text: str, heading: str) -> str:
    start = text.find(heading)
    if start < 0:
        return ""
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    return rest[:following.start()] if following else rest


def local_lines(block_text: str) -> list[str]:
    """The lines a worker runs on the Mac: the block up to a heredoc's opener, without the body."""
    lines = []
    for line in block_text.splitlines():
        lines.append(line)
        if "<<'" in line:
            break
    return lines


def heredoc_body(block_text: str):
    match = re.search(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block_text + "\n", re.S)
    return match.group(1) if match else None


def comparable(block_text: str, heredoc: bool):
    """A heredoc block: its body. A plain block: its lines without the local ``| tee <path>``."""
    if heredoc:
        return heredoc_body(block_text)
    return "\n".join(re.sub(r"\s*\| tee \S+.*$", "", line) for line in block_text.splitlines())


def static_checks(text: str, tag: str) -> list[str]:
    """Checks 1 and 2 of a brief: bash -n, PY heredocs, no opener line, </dev/null. Returns the heredoc bodies."""
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    bodies = []
    print(f"{len(blocks)} sh blocks")
    for index, block in enumerate(blocks, 1):
        error = run_check(["bash", "-n"], block + "\n")
        check(not error, f"{tag}block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            bodies.append(body)
            error = run_check(["bash", "-n"], body + "\n")
            check(not error, f"{tag}block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"{tag}block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = run_check([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"], inner.group(1) + "\n")
                check(not error, f"{tag}block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    print(f"{len(bodies)} heredoc bodies")
    lines = [line for block in blocks for line in block.splitlines()]
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#")
               and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    check(bool(readers) and not naked, f"{tag}{len(readers)} stdin-reading command lines, all with </dev/null>"
                                        + (f"; naked: {naked}" if naked else ""))
    return blocks, bodies


def condition_segments(line: str):
    """The text every if, while, && and || judges on this line."""
    for match in re.finditer(r"\b(?:if|while)\s+(.*?);\s*(?:then|do)\b", line):
        yield match.group(1)
    parts = re.split(r"&&|\|\|", line)
    for part in parts[:-1]:
        yield part.rsplit(";", 1)[-1]


def version_dependent_grep(bodies) -> list[str]:
    """Lines where grep's exit status is judged (if, &&, ||, while) with -L, -l or --files-without-match."""
    hits = []
    for body in bodies:
        for line in body.splitlines():
            for segment in condition_segments(line):
                for flags in re.findall(r"\bgrep\s+((?:-{1,2}\S+\s+)+)", segment):
                    if any(re.fullmatch(r"-[A-Za-z]*[Ll]", flag) or flag == "--files-without-match" for flag in flags.split()):
                        hits.append(line.strip())
    return hits


def timetable_check(text: str) -> None:
    """Check 14: the timetable of section 7 against the headings, the skip table and the hard line."""
    number = r"(\d+(?:\.\d+)?)[. ]"
    rows, skip_rows, hard_row = [], [], None
    for line in section(text, "## 7. 时间表").splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")] if line.startswith("|") else None
        if not cells or cells[0].startswith("---") or cells[0] == "步" or cells[0].startswith("要开始的步"):
            continue
        if len(cells) == 5:
            if cells[0].startswith("硬线"):
                hard_row = int(re.search(r"T\+(\d+)", cells[1]).group(1))
            else:
                a, b = re.search(r"T\+(\d+) 到 T\+(\d+)", cells[1]).groups()
                rows.append((cells[0], int(a), int(b), int(re.search(r"(\d+) min", cells[2]).group(1)),
                             int(re.search(r"(\d+) min", cells[3]).group(1))))
        elif len(cells) == 3:
            # ``left >= N``, or ``left >= N，或 A 到 B``: the threshold, and the band below it where the step also runs
            condition = re.search(r"left >= (\d+)(?:，或 (\d+) 到 (\d+))?", cells[1])
            band = (int(condition.group(2)), int(condition.group(3))) if condition.group(2) else None
            skip_rows.append((cells[0], int(condition.group(1)), band, cells[2]))
    timeout = {re.match(number, row[0]).group(1): row[4] for row in rows}
    start = {re.match(number, row[0]).group(1): row[1] for row in rows}
    expected = {re.match(number, row[0]).group(1): row for row in rows}
    headings = re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.? [^\n（]*（T\+(\d+) 到 T\+(\d+)，预计 (\d+) 分钟", text, re.M)
    ok = True
    for name, a, b, c in ((n, int(x), int(y), int(z)) for n, x, y, z in headings):
        if name in expected:
            row = expected[name]
            if row[1:4] != (a, b, c):
                ok = False
                print(f"    timetable row '{row[0]}' is T+{row[1]} to T+{row[2]}, {row[3]} min; its heading says T+{a} to T+{b}, {c} min")
        else:
            under = [row for n, row in expected.items() if n.startswith(name + ".")]
            if not under or (a, b, c) != (min(r[1] for r in under), max(r[2] for r in under), sum(r[3] for r in under)):
                ok = False
                print(f"    heading '{name}' says T+{a} to T+{b}, {c} min; its rows span "
                      f"{[ (r[1], r[2], r[3]) for r in under ]}")
    for row in rows:
        if row[0].split()[0] not in {n for n, *_ in headings}:
            ok = False
            print(f"    timetable row '{row[0]}' has no heading with a time")
    for previous, following in zip(rows, rows[1:]):
        if previous[2] != following[1]:
            ok = False
            print(f"    timetable row '{previous[0]}' ends at T+{previous[2]} but '{following[0]}' starts at T+{following[1]}")
    total = sum(row[3] for row in rows)
    stated = int(re.search(r"全程预计 \*\*(\d+) 分钟\*\*", text).group(1))
    if total != stated:
        ok = False
        print(f"    the rows' expected minutes sum to {total}; the text says 全程预计 {stated}")
    basis_of: dict[str, list] = {}
    for name, threshold, band, basis in skip_rows:
        step = re.match(number, name).group(1)
        terms = [term.strip() for term in basis.split("+")]
        parsed = [re.fullmatch(r"(\d+(?:\.\d+)?)\s+\S+\s+(\d+)", term) for term in terms]
        if step not in timeout or not all(parsed):
            ok = False
            print(f"    skip rule '{name}': cannot read its basis '{basis}'")
            continue
        numbers = [(m.group(1), int(m.group(2))) for m in parsed]
        basis_of[step] = numbers
        wrong = [(s, n, timeout.get(s)) for s, n in numbers if timeout.get(s) != n]
        if wrong:
            ok = False
            print(f"    skip rule '{name}': its basis names {wrong} as (step, minutes); the timetable's timeouts differ")
        if sum(n for _, n in numbers) != threshold:
            ok = False
            print(f"    skip rule '{name}': condition left >= {threshold}, but its basis sums to {sum(n for _, n in numbers)}")
    # 4.3 also runs inside its band, where 4.4 is skipped: the band runs from the basis without 4.4 up to 4.4's threshold
    rule = {re.match(number, name).group(1): (threshold, band) for name, threshold, band, _ in skip_rows}
    t43, band43 = rule.get("4.3", (None, None))
    t44 = rule.get("4.4", (None, None))[0]
    whole43 = sum(n for _, n in basis_of.get("4.3", []))
    without44 = sum(n for s, n in basis_of.get("4.3", []) if s != "4.4")
    for what, got, want in (
            ("the band's upper bound is 4.4's threshold (inside the band 4.4 is skipped)", band43 and band43[1], t44),
            ("the band's lower bound is the basis without 4.4 (the suite and the restore)", band43 and band43[0], without44),
            ("the threshold is still the sum of the whole basis (with 4.4)", t43, whole43)):
        check(got is not None and got == want, f"suites: skip rule 4.3: {what}"
              + ("" if got is not None and got == want else f"; found {got}, expected {want}"))
    in_code = re.search(r'WINDOW_HARD_MIN="\$\{WINDOW_HARD_MIN:-(\d+)\}"', text)
    in_skip = re.search(r"按默认硬线 (\d+) 分钟", text)
    values = {"the timetable's 硬线 row": hard_row, "the 0.1 code block": int(in_code.group(1)) if in_code else None,
              "the skip-rule paragraph": int(in_skip.group(1)) if in_skip else None}
    if len(set(values.values())) != 1:
        ok = False
        print(f"    the hard line's default differs: {values}")
    lefts = re.search(r"4\.3 为 (\d+)、4\.4 为 (\d+)", text)
    if lefts and values["the skip-rule paragraph"] is not None:
        want = (values["the skip-rule paragraph"] - start.get("4.3", 0), values["the skip-rule paragraph"] - start.get("4.4", 0))
        if tuple(map(int, lefts.groups())) != want:
            ok = False
            print(f"    the text says left is {lefts.groups()} at 4.3 and 4.4; the default hard line minus the starts gives {want}")
    # The example wraps inside its sentences: read it as one line.
    short = re.search(r"硬线取\s*(?P<line>\d+)\s*分钟时：4\.3\s*的\s*`left`\s*是\s*(?P<l43>\d+)，在\s*(?P<a>\d+)\s*到\s*(?P<b>\d+)\s*之间，"
                      r"\*{0,2}(?P<w43>跑|跳过)\*{0,2}；4\.4\s*的\s*`left`\s*是\s*(?P<l44>\d+)，\*{0,2}(?P<w44>跑|跳过)\*{0,2}；"
                      r"约\s*T\+(?P<restore>\d+)\s*恢复", text.replace("\n", ""))
    if short:
        line, l43, a, b, l44, restore = (int(short[g]) for g in ("line", "l43", "a", "b", "l44", "restore"))
        # 4.3 runs from its threshold up and inside its band; the restore then begins after 4.3's timeout, else where 4.3 would start
        runs43 = l43 >= (t43 or 0) or bool(band43 and band43[0] <= l43 < band43[1])
        if not ((a, b) == band43 and l43 == line - start.get("4.3", 0) and l44 == line - start.get("4.4" if runs43 else "4.3", 0)
                and restore == start.get("4.3", 0) + (timeout.get("4.3", 0) if runs43 else 0)
                and short["w43"] == ("跑" if runs43 else "跳过") and short["w44"] == "跳过" and l44 < (t44 or 0)):
            ok = False
            print(f"    the '{line}-minute' example does not follow from the timetable and the skip table")
    check(ok and hard_row is not None and in_code and in_skip and short,
          "suites: timetable: every row equals its heading's T+a to T+b and minutes, rows join end to start, the minutes sum to "
          f"the stated {stated}, each skip rule's threshold is the sum of the timeouts it names, the 4.3 rule's band ends at 4.4's "
          "threshold and starts at the basis without 4.4, the hard-line example follows the timetable and the skip table, and the "
          f"hard line's default ({values['the skip-rule paragraph']}) is the same in the timetable row, the 0.1 block and the skip rules")


def fake_digest(node: str, layer: int) -> str:
    """A full sha256 for one of a node's two files, from the node name: a list receipt carries its first 16 digits."""
    return hashlib.sha256(f"{node}:{layer}".encode()).hexdigest()


def before_record(node: str, edit: str = "") -> str:
    """The shape of 1.3's ``engram-before.<node>.txt``: the ``ls -l`` and ``sha256sum`` lines of the node's two
    files, each behind the node prefix (the body's sed adds it). ``edit`` is "flip" (the first file's hash starts
    with another digit) or "drop-line" (the second file's sha256sum line is gone)."""
    lines = []
    for layer in (1, 14):
        digest = fake_digest(node, layer)
        if edit == "flip" and layer == 1:
            digest = ("0" if digest[0] != "0" else "1") + digest[1:]
        lines.append(f"{node}: -rw-r--r-- 1 root root 26214780928 2026-12-13T06:36:16Z engram-layer{layer}-tp4-rank0.packed")
        if not (edit == "drop-line" and layer == 14):
            lines.append(f"{node}: {digest}  engram-layer{layer}-tp4-rank0.packed")
    return "".join(line + "\n" for line in lines)


def list_receipt(node: str) -> str:
    """What the stand-in prints in list mode for a node, with the rc line the body appends (the two files in the
    other order than the record holds them: the gate sorts)."""
    return (f"drop-engram-packed: node={node} uid=1000 mode=list\n"
            + "".join(f"drop-engram-packed: packed engram-layer{layer}-tp4-rank0.packed bytes=26214780928 "
                      f"sha256={fake_digest(node, layer)[:16]} mtime=1760000000\n" for layer in (14, 1))
            + "drop-engram-packed: candidates=2 (two per node are expected)\nrc=0\n")


def simulate_drop(body: str) -> None:
    """Check 8: the 4.1 body with HOME redirected. The fake ssh runs ``-n <node> <command>`` locally and
    exports FAKE_NODE; the fake sudo drops -n; the drop script is a Python stand-in that prints the real
    shape in the mode its arguments name and exits with FAKE_LIST_RC_<node> or FAKE_APPLY_RC_<node with - as _>
    (0 when unset); a node named in FAKE_DROP_DOWN is unreachable (ssh prints nothing, exits 255). In list
    mode it prints two ``packed ... sha256=<16 digits>`` lines (the digests of before_record) and one
    ``candidates=2`` line, unless FAKE_LIST_EDIT_<node> is "flip" (one digit of the first hash changed),
    "one-candidate", "drop-line" (one packed line) or "silent" (neither); FAKE_NO_RC_LINE_<node> makes its
    receipt read-only after printing, so the body cannot append the rc line. The caller writes each node's
    ``engram-before.<node>.txt`` (before_record), changed by a case's edit. A node that fails the list rc
    gate or the hash gate stops the body before any --apply call."""
    nodes = ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7")
    fake_drop = '''#!/usr/bin/env python3
import hashlib, os, sys
node = os.environ.get("FAKE_NODE", "unknown")
suffix = node.replace("-", "_")
apply = "--apply" in sys.argv[1:]
edit = "" if apply else os.environ.get("FAKE_LIST_EDIT_" + suffix, "")
print(f"drop-engram-packed: node={node} uid={0 if apply else 1000} mode={'apply' if apply else 'list'}")
if apply:
    print("drop-engram-packed: spark-ds41f container: present and stopped")
packed = [(f"engram-layer{layer}-tp4-rank0.packed", hashlib.sha256(f"{node}:{layer}".encode()).hexdigest()[:16]) for layer in (1, 14)]
if edit == "drop-line":
    packed = packed[:1]
if edit == "flip":
    packed[0] = (packed[0][0], ("0" if packed[0][1][0] != "0" else "1") + packed[0][1][1:])
for name, digest in (packed if apply else packed[::-1]):
    print(f"drop-engram-packed: packed {name} bytes=26214780928 sha256={digest} mtime=1760000000")
if edit != "silent":
    print(f"drop-engram-packed: candidates={1 if edit == 'one-candidate' else 2} (two per node are expected)")
if not apply:
    if os.environ.get("FAKE_NO_RC_LINE_" + suffix):
        os.chmod(os.path.expanduser(f"~/rt1215/list-1017.{node}.txt"), 0o444)
    sys.exit(int(os.environ.get("FAKE_LIST_RC_" + suffix, "0")))
for name, _ in packed:
    print(f"drop-engram-packed: removed {name}")
print("drop-engram-packed: directory holds no *.packed file")
sys.exit(int(os.environ.get("FAKE_APPLY_RC_" + suffix, "0")))
'''
    hash_abort = "ABORT: list mode: {node} packed files differ from engram-before"
    list_rc_abort, drop_rc_abort = ("ABORT: list mode: nodes that ended with rc=0: 3 of 4",
                                    "ABORT: nodes whose removal ended with rc=0: 3 of 4")
    # label, environment, the before-records' edits {node: edit}, expected rc, the --apply calls the stand-in sees (4 once
    # the two gates passed; 3 when a read-only drop receipt makes the fourth node's redirect fail before its ssh starts),
    # the ABORT line (exact; None for none), a file to assert: (path, content; ("ends with", "rc=N") for a receipt of
    # the script; None for absent)
    cases = [
        ("four nodes exit 0 (all four pass the hash gate)", {}, {}, 0, 4, None, ("list-1017.spark-eb1a.txt", list_receipt("spark-eb1a"))),
        ("one node's list call exits 1", {"FAKE_LIST_RC_spark_a89f": "1"}, {}, 3, 0, list_rc_abort, None),
        ("one node's list receipt has its lines but no rc line", {"FAKE_NO_RC_LINE_spark_141e": "1"}, {}, 3, 0, list_rc_abort,
         ("list-1017.spark-141e.txt", ("ends with", "candidates=2 (two per node are expected)"))),
        ("one node's list call exits 2", {"FAKE_LIST_RC_spark_2fe7": "2"}, {}, 3, 0, list_rc_abort, ("list-1017.spark-2fe7.txt", ("ends with", "rc=2"))),
        ("one node's list call exits 3", {"FAKE_LIST_RC_spark_a89f": "3"}, {}, 3, 0, list_rc_abort, None),
        ("one node unreachable (its list file holds only rc=255)", {"FAKE_DROP_DOWN": "spark-141e"}, {}, 3, 0, list_rc_abort, ("list-1017.spark-141e.txt", "rc=255\n")),
        ("one node's list file is empty (no rc= line)", {"EMPTY_FILE": "list-1017.spark-141e.txt"}, {}, 3, 0, list_rc_abort, ("list-1017.spark-141e.txt", "")),
        ("one node's before-record has one hash digit changed", {}, {"spark-141e": "flip"}, 3, 0, hash_abort.format(node="spark-141e"), None),
        ("one node's list receipt has one hash digit changed", {"FAKE_LIST_EDIT_spark_a89f": "flip"}, {}, 3, 0, hash_abort.format(node="spark-a89f"), None),
        ("one node's list receipt says candidates=1", {"FAKE_LIST_EDIT_spark_2fe7": "one-candidate"}, {}, 3, 0, hash_abort.format(node="spark-2fe7"), None),
        ("one node's list receipt lacks one packed line", {"FAKE_LIST_EDIT_spark_eb1a": "drop-line"}, {}, 3, 0, hash_abort.format(node="spark-eb1a"), None),
        ("one node's list receipt has no packed line (its mode line and rc=0 only)", {"FAKE_LIST_EDIT_spark_141e": "silent"}, {}, 3, 0, hash_abort.format(node="spark-141e"), None),
        ("one node's before-record lacks one hash line", {}, {"spark-2fe7": "drop-line"}, 3, 0, hash_abort.format(node="spark-2fe7"), None),
        ("one node's before-record is empty", {}, {"spark-141e": "empty"}, 3, 0, hash_abort.format(node="spark-141e"), None),
        ("one node's before-record does not exist", {}, {"spark-141e": "missing"}, 3, 0, hash_abort.format(node="spark-141e"), None),
        ("one node exits 2 (refused)", {"FAKE_APPLY_RC_spark_2fe7": "2"}, {}, 3, 4, drop_rc_abort, None),
        ("one node exits 3 (a file remains)", {"FAKE_APPLY_RC_spark_a89f": "3"}, {}, 3, 4, drop_rc_abort, None),
        ("one node's drop file is empty (no rc= line)", {"EMPTY_FILE": "drop-1017.spark-141e.txt"}, {}, 3, 3, drop_rc_abort, ("drop-1017.spark-141e.txt", "")),
        ("the four files do not exist (no ~/rt1215)", {"NO_RT": "1"}, {}, 3, 0, "ABORT: list mode: nodes that ended with rc=0: 0 of 4", ("list-1017.spark-eb1a.txt", None)),
    ]
    for label, extra, edits, expected_rc, expected_apply, expected_abort, file_state in cases:
        sim = Path(tempfile.mkdtemp(prefix="ds1214-drop-sim-"))
        home, bin_dir, ssh_log_path = sim / "home", sim / "bin", sim / "ssh.log"
        bin_dir.mkdir()
        if not extra.get("NO_RT"):
            (home / "rt1215").mkdir(parents=True)
            (home / "rt1215/drop-engram-packed.py").write_text(fake_drop)
            (home / "rt1215/drop-engram-packed.py").chmod(0o755)
            # 1.3's receipts: each node's two files with their hashes, written before the stop
            for node in nodes:
                edit = edits.get(node, "")
                if edit != "missing":
                    (home / "rt1215" / f"engram-before.{node}.txt").write_text("" if edit == "empty" else before_record(node, edit))
            if extra.get("EMPTY_FILE"):
                target = home / "rt1215" / extra["EMPTY_FILE"]
                target.write_text("")
                target.chmod(0o444)  # the body's redirects fail: the file stays as it is, empty
        (bin_dir / "ssh").write_text(f'''#!/bin/sh
[ "$1" = -n ] && shift
node=$1; shift
echo "-n $node $*" >> {ssh_log_path}
case " $FAKE_DROP_DOWN " in *" $node "*) exit 255;; esac
FAKE_NODE=$node; export FAKE_NODE
exec bash -c "$*" </dev/null
''')
        (bin_dir / "sudo").write_text('#!/bin/sh\n[ "$1" = -n ] && shift\nexec "$@"\n')
        for name in ("ssh", "sudo"):
            (bin_dir / name).chmod(0o755)
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", FAKE_DROP_DOWN=extra.get("FAKE_DROP_DOWN", ""))
        env.update({k: v for k, v in extra.items() if k.startswith(("FAKE_LIST_RC", "FAKE_APPLY_RC", "FAKE_LIST_EDIT", "FAKE_NO_RC_LINE"))})
        result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=env, check=False)
        lines = result.stdout.splitlines()
        log = ssh_log_path.read_text().splitlines() if ssh_log_path.exists() else []
        applied = [line for line in log if "--apply" in line]
        aborts = [line for line in lines if line.startswith("ABORT")]
        # on success the four list calls all precede the four --apply calls
        ok = (result.returncode == expected_rc and len(applied) == expected_apply and aborts == ([expected_abort] if expected_abort else [])
              and (expected_rc != 0 or lines[-1:] == ["drop-1017 ok"] and [("--apply" in line) for line in log] == [False] * 4 + [True] * 4))
        if file_state:
            path, want = home / "rt1215" / file_state[0], file_state[1]
            content = path.read_text() if path.is_file() else None
            ok = ok and (content is not None and content.startswith("drop-engram-packed: node=") and content.endswith(want[1] + "\n")
                         if isinstance(want, tuple) else content == want)
        check(ok, f"suites: 4.1 body: {label}: bash -s exits {result.returncode} (expected {expected_rc}), ABORT line(s) {aborts} "
                  f"(expected {[expected_abort] if expected_abort else 'none'}), --apply calls {len(applied)} (expected {expected_apply}), "
                  f"last line '{lines[-1] if lines else ''}'")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-6:]))
        STUB_CALLS.extend(("4.1 simulation", line) for line in log)
        shutil.rmtree(sim, ignore_errors=True)


def simulate_dev_mode(body: str) -> None:
    """4.2b: the fake docker prints each node's environment; every node must show one VLLM_SERVER_DEV_MODE=1 line."""
    log: list[str] = []
    for label, without, expected in (("four nodes carry VLLM_SERVER_DEV_MODE=1", None, {n: 1 for n in ("spark-eb1a", "spark-141e", "spark-a89f", "spark-2fe7")}),
                                     ("spark-141e lacks it", "spark-141e", {"spark-eb1a": 1, "spark-141e": 0, "spark-a89f": 1, "spark-2fe7": 1})):
        sim = Path(tempfile.mkdtemp(prefix="ds1214-dev-sim-"))
        home, bin_dir, state = sim / "home", sim / "bin", sim / "state"
        bin_dir.mkdir()
        for node in expected:
            (state / node).mkdir(parents=True)
            (state / node / "env").write_text("PATH=/usr/bin\nSPARK_DS41F_PREFILL_CHUNK_TIER=8192\n"
                                              + ("" if node == without else "VLLM_SERVER_DEV_MODE=1\n"))
        (bin_dir / "ssh").write_text(f'''#!/bin/sh
[ "$1" = -n ] && shift
node=$1; shift
echo "-n $node $*" >> {sim}/ssh.log
FAKE_NODE=$node; export FAKE_NODE
exec bash -c "$*" </dev/null
''')
        (bin_dir / "hostname").write_text('#!/bin/sh\nprintf "%s\\n" "$FAKE_NODE"\n')
        (bin_dir / "docker").write_text('#!/bin/sh\ncmd=$1; shift\ncase "$*" in\n'
                                        '  *Config.Env*) grep -v "^PATH=" "$FAKE_STATE/$FAKE_NODE/env" ;;\n'
                                        '  *) echo "fake docker: unsupported $*" >&2; exit 9 ;;\nesac\n')
        for name in ("ssh", "hostname", "docker"):
            (bin_dir / name).chmod(0o755)
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", FAKE_STATE=str(state), FAKE_NODE="spark-eb1a")
        result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=env, check=False)
        got = dict((node, int(count)) for node, count in re.findall(r"^(\S+) dev_mode_lines=(\d+)$", result.stdout, re.M))
        check(result.returncode == 0 and got == expected and len(result.stdout.splitlines()) == 4,
              f"suites: 4.2b body: {label}: rc={result.returncode}, lines {result.stdout.splitlines()}")
        if (sim / "ssh.log").exists():
            STUB_CALLS.extend(("4.2b simulation", line) for line in (sim / "ssh.log").read_text().splitlines())
        shutil.rmtree(sim, ignore_errors=True)


def simulate_relay_suites(pack: str, relay: str) -> None:
    """Check 13: the second brief's 1.4 and 3.1 against a placeholder fork (a local bare repository with
    alternates to this checkout; no GitHub). The tip under test is an empty commit on top of the branch's
    own tip, so both 'commits over' counts are at least one whatever the branch holds."""
    if pack is None or relay is None:
        check(False, "suites: sim: the 1.4 and 3.1 blocks are both present (the relay simulations did not run)")
        return
    sim = Path(tempfile.mkdtemp(prefix="ds1214-relay-sim2-"))
    home, stubs, bin_dir = sim / "home", sim / "stubs", sim / "bin"
    (home / "rt1215w2").mkdir(parents=True)
    stubs.mkdir()
    bin_dir.mkdir()
    for name in STUBS:
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {stubs}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "ds1214.bundle")
    ref = next((r for r in (f"refs/heads/{WINDOW_BRANCH_2}", f"refs/remotes/fork/{WINDOW_BRANCH_2}")
                if git("rev-parse", "--verify", "-q", f"{r}^{{commit}}", cwd=REPO, check=False).returncode == 0), None)
    if ref is None:
        check(False, f"suites: sim_pack_ok: this checkout has a ref of {WINDOW_BRANCH_2} for the placeholder remote (the relay simulations did not run)")
        shutil.rmtree(sim, ignore_errors=True)
        return
    branch_sha = git("rev-parse", ref, cwd=REPO).stdout.strip()
    objects = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=REPO).stdout.strip()) / "objects"
    identity = ("-c", "user.name=sim", "-c", "user.email=sim@example.invalid", "-c", "commit.gpgsign=false")

    def with_alternates(path: Path) -> Path:
        (path / "objects/info").mkdir(parents=True, exist_ok=True)
        (path / "objects/info/alternates").write_text(f"{objects}\n")
        return path

    bare = sim / "fork.git"
    git("init", "--quiet", "--bare", str(bare))
    with_alternates(bare)
    git("fetch", "--quiet", str(REPO), f"+{ref}:refs/heads/{WINDOW_BRANCH_2}", cwd=bare)
    wt = sim / "wt"
    git("init", "--quiet", str(wt))
    with_alternates(wt)
    git("remote", "add", "fork", str(bare), cwd=wt)
    git("fetch", "--quiet", str(bare), f"+refs/heads/{WINDOW_BRANCH_2}:refs/sim/branch", cwd=wt)  # the branch's objects, for the plumbing below

    def stub_lines(name: str) -> list:
        path = stubs / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def clear_stubs() -> None:
        for name in STUBS:
            (stubs / f"{name}.log").write_text("")

    def run(block: str, cwd: Path, sha: str, tail: str = ""):
        body = "\n".join(line if OUTWARD.search(line) else line.replace(BUNDLE, bundle) for line in block.splitlines())
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", WINDOW_SHA=sha)
        return subprocess.run(["bash", "-s"], input=body + "\n" + tail, text=True, capture_output=True, env=env,
                              cwd=cwd, check=False)

    def blob(sha: str, path: str) -> bytes:
        return subprocess.run(["git", "-C", str(wt), "show", f"{sha}:{path}"], capture_output=True, check=False,
                              stdin=subprocess.DEVNULL).stdout

    def sha256(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def set_branch(sha: str) -> None:
        git("push", "--quiet", "--force", str(bare), f"{sha}:refs/heads/{WINDOW_BRANCH_2}", cwd=wt)

    def changed(path: str, extra: bytes, parent: str) -> str:
        """A commit on top of `parent` whose `path` has `extra` appended (plumbing only)."""
        git("read-tree", parent, cwd=wt)
        mode = git("ls-tree", parent, "--", path, cwd=wt).stdout.split()[0]
        new_blob = subprocess.run(["git", "-C", str(wt), "hash-object", "-w", "--stdin"], input=blob(parent, path) + extra,
                                  capture_output=True, check=True).stdout.decode().strip()
        git("update-index", "--cacheinfo", f"{mode},{new_blob},{path}", cwd=wt)
        tree = git("write-tree", cwd=wt).stdout.strip()
        return git(*identity, "commit-tree", tree, "-p", parent, "-m", f"sim: {path} changed", cwd=wt).stdout.strip()

    tree = git("rev-parse", f"{branch_sha}^{{tree}}", cwd=wt).stdout.strip()
    tip = git(*identity, "commit-tree", tree, "-p", branch_sha, "-m", "sim: empty commit on the branch tip", cwd=wt).stdout.strip()
    set_branch(tip)
    h_drop, h_restore, h_dev = (sha256(blob(tip, p)) for p in (f"{SCRIPTS}/drop-engram-packed.py", f"{SCRIPTS}/restore.sh", DEV_ARM))
    wrong = tip[:-1] + ("0" if tip[-1] != "0" else "1")
    over = re.compile(r"commits over (3b6d47277|cf8984402|7a20e793d): (\d+)")

    clear_stubs()
    result = run(pack, wt, tip, '\necho "H_DROP=$H_DROP"\necho "H_RESTORE=$H_RESTORE"\necho "H_DEV=$H_DEV"\necho "bundle_head=$bundle_head"\n')
    listed = git("bundle", "list-heads", bundle, cwd=wt, check=False).stdout.split()
    receipt_path = home / "rt1215w2/1-relay-local.txt"
    receipt = receipt_path.read_text() if receipt_path.exists() else ""
    counts = {m.group(1): int(m.group(2)) for m in over.finditer(result.stdout)}
    packed = (result.returncode == 0 and counts.get("3b6d47277", -1) >= 1 and counts.get("cf8984402", -1) >= 1 and counts.get("7a20e793d", -1) >= 1
          and len(counts) == 3 and f"bundle_head={tip}" in result.stdout and listed[:1] == [tip]
          and f"H_DROP={h_drop}" in result.stdout and f"H_RESTORE={h_restore}" in result.stdout and f"H_DEV={h_dev}" in result.stdout
          and (h_drop, h_restore, h_dev) == (H_DROP_W1, H_RESTORE_W1, H_DEV)
          and f"bundle_head={tip}" in receipt and f"H_DROP={h_drop} H_RESTORE={h_restore} H_DEV={h_dev}" in receipt
          and f"commits_over_cf8984402={counts.get('cf8984402')}" in receipt and f"commits_over_7a20e793d={counts.get('7a20e793d')}" in receipt)
    check(packed,
          "suites: sim_pack_ok: pack_window_commit returns 0 for a descendant of 7a20e793d with the two scripts and the dev arm "
          "unchanged; prints the three 'commits over' counts (each at least 1), bundle_head equal to WINDOW_SHA, H_DROP, H_RESTORE and "
          "H_DEV equal to sha256 of git show at WINDOW_SHA (the first two are the first window's scripts), and 1-relay-local.txt "
          "carries the same values" + f"; counts {counts}"
          + ("" if packed else f"; bash -s exit {result.returncode}; stdout tail: " + result.stdout[-800:] + "; stderr tail: " + result.stderr[-300:]
             + ("" if f"bundle_head={tip}" in receipt else "; receipt: " + receipt[-300:])))

    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/ds1214-window/", cwd=wt).stdout.strip()
    check(result.returncode == 1 and "relay tip is" in result.stdout and not left,
          "suites: sim_pack_wrong_sha: a WINDOW_SHA off by one digit returns 1, prints 'relay tip is' and leaves no temporary ref"
          + ("" if result.returncode == 1 else f"; stdout tail: {result.stdout[-300:]}"))

    missing_wt = sim / "wt-missing"
    git("init", "--quiet", str(missing_wt))
    git("remote", "add", "fork", str(sim / "no-such-remote.git"), cwd=missing_wt)
    result = run(pack, missing_wt, tip)
    check(result.returncode == 1 and "fetch failed" in result.stdout,
          "suites: sim_pack_fetch_fails: a remote path that does not exist returns 1 and prints 'fetch failed'")

    orphan = sim / "orphan"
    git("init", "--quiet", str(orphan))
    git(*identity, "commit", "--quiet", "--allow-empty", "-m", "outside the base", cwd=orphan)
    orphan_sha = git("rev-parse", "HEAD", cwd=orphan).stdout.strip()
    outside = sim / "orphan.git"
    git("init", "--quiet", "--bare", str(outside))
    git("push", "--quiet", str(outside), f"HEAD:refs/heads/{WINDOW_BRANCH_2}", cwd=orphan)
    outside_wt = sim / "wt-outside"
    git("init", "--quiet", str(outside_wt))
    git("remote", "add", "fork", str(outside), cwd=outside_wt)
    result = run(pack, outside_wt, orphan_sha)
    check(result.returncode == 1 and "does not descend from 3b6d47277" in result.stdout,
          "suites: sim_pack_not_descendant: a remote branch whose tip is not under 3b6d47277 returns 1 and prints that message")

    full = git("rev-parse", "--verify", f"{W1_PARENT}^{{commit}}", cwd=REPO).stdout.strip()
    for label, sha, message in (("sim_pack_not_descendant_of_first_window", full, "does not descend from the first window's commit"),
                                ("sim_pack_not_descendant_of_dev_arm", W1_COMMIT, "does not descend from the dev arm commit 7a20e793d")):
        set_branch(sha)
        result = run(pack, wt, sha)
        check(result.returncode == 1 and message in result.stdout,
              f"suites: {label}: a tip that is not under it ({sha[:9]}) returns 1 and prints '{message}'"
              + ("" if result.returncode == 1 and message in result.stdout else f"; rc={result.returncode}; stdout tail: {result.stdout[-400:]}"))

    for label, path, extra, message in (
            ("sim_pack_drop_script_changed", f"{SCRIPTS}/drop-engram-packed.py", b"\n", "not the script that ran in the first window"),
            ("sim_pack_dev_arm_changed", DEV_ARM, b" ", "not the dev arm")):
        sha = changed(path, extra, tip)
        set_branch(sha)
        result = run(pack, wt, sha)
        check(result.returncode == 1 and message in result.stdout,
              f"suites: {label}: a tip whose {path.rsplit('/', 1)[-1]} differs by one byte returns 1 and prints '{message}'")
    touched = {name: len(stub_lines(name)) for name in STUBS}
    check(not any(touched.values()),
          "suites: sim_pack_touches_no_stub: after every pack simulation the ssh, scp, sftp and rsync logs are empty"
          + (f"; lines: {touched}" if any(touched.values()) else ""))

    set_branch(tip)
    run(pack, wt, tip)
    clear_stubs()
    result = run(relay, wt, tip)
    check(result.returncode == 0 and stub_lines("scp") == ["scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle"]
          and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          "suites: sim_relay_bundle_sends_once: relay_bundle returns 0 for the bundle made from WINDOW_SHA, the scp stub logged "
          "exactly 'scp /tmp/ds1214.bundle sparkeb1a:/tmp/ds1214.bundle', and ssh, sftp and rsync logged nothing")
    STUB_CALLS.extend(("relay simulation", line) for line in stub_lines("scp"))
    clear_stubs()
    result = run(relay, wt, wrong)
    check(result.returncode == 1 and "not sending it" in result.stdout and not stub_lines("scp"),
          "suites: sim_relay_bundle_wrong_head: a WINDOW_SHA the bundle does not hold returns 1, prints 'not sending it', and scp is not called")
    shutil.rmtree(sim, ignore_errors=True)


def suite_lines_cases() -> None:
    """Check 11: suite_lines.py on the real records and on copies with one change each."""
    script = HERE / "suite_lines.py"
    records = REPO / "manifests/suites"
    single = records / "2026-12-01-spark-ds41f-1201-tp4-switched-single-stream"
    sampled = records / "2026-12-01-spark-ds41f-1201-tp4-switched-sampled"
    old = subprocess.run(["git", "show", f"{W1_COMMIT}:{EXP}/scripts/suite_lines.py"], cwd=REPO, capture_output=True, check=True,
                         stdin=subprocess.DEVNULL).stdout
    w1_script = Path(tempfile.mkdtemp(prefix="ds1214-suite-lines-")) / "suite_lines_w1.py"
    w1_script.write_bytes(old)

    def lines(run_dir: Path, *rest: str):
        result = subprocess.run([sys.executable, str(script), str(run_dir), *rest], cwd=REPO, capture_output=True, text=True,
                                check=False, stdin=subprocess.DEVNULL)
        return result.returncode, result.stdout

    def copy_of(source: Path, name: str) -> Path:
        target = w1_script.parent / name
        shutil.copytree(source, target)
        return target

    def rewrite(path: Path, change) -> None:
        data = json.loads(path.read_text())
        change(data)
        path.write_text(json.dumps(data))

    def set_mean(run_dir: Path, step: str, value: float) -> None:
        rewrite(run_dir / f"{step}.json", lambda data: data["summary"]["output_tps"].__setitem__("mean", value))

    print("suite_lines on records (exit status, then the lines):")
    for label, run_dir, expected_rc, figures in (
            ("single-stream record against itself", single, 0, ["86.75"]),
            ("sampled record against itself", sampled, 0, ["269.66", "204.86", "84.46"])):
        code, out = lines(run_dir)
        print(f"  {label}: rc={code}\n" + "\n".join("    " + line[:160] for line in out.splitlines()))
        check(code == expected_rc and all(f" {figure} tok/s" in out for figure in figures) and "BELOW" not in out,
              f"suites: suite_lines: {label}: rc={code} (expected {expected_rc}), prints {', '.join(figures)} tok/s")
    no_c8 = copy_of(sampled, "no-c8")
    (no_c8 / "c8.json").unlink()
    code, out = lines(no_c8)
    check(code == 3 and "UNMEASURED or not successful: c8" in out,
          f"suites: suite_lines: sampled copy without c8.json: rc={code} (expected 3) and names c8")
    bad_digest = copy_of(sampled, "bad-digest")
    def flip(data: dict) -> None:
        digest = data["suite_sha256"]
        data["suite_sha256"] = digest[:-1] + ("0" if digest[-1] != "0" else "1")
    rewrite(bad_digest / "suite.json", flip)
    code, out = lines(bad_digest)
    check(code == 2 and "differs from the reference's" in out,
          f"suites: suite_lines: sampled copy with one digit of suite_sha256 changed: rc={code} (expected 2)")
    failed_step = copy_of(sampled, "failed-step")
    rewrite(failed_step / "suite.json", lambda data: data["steps"][1].__setitem__("exit", 1))  # steps[1] is c8
    code, out = lines(failed_step)
    check(code == 3 and "UNMEASURED or not successful: c8" in out,
          f"suites: suite_lines: sampled copy with c8's exit set to 1: rc={code} (expected 3) and names c8")
    low = copy_of(single, "low-c1")
    set_mean(low, "c1", 70)
    code, out = lines(low)
    check(code == 1 and "hard line 78.1 -> BELOW" in out,
          f"suites: suite_lines: single-stream copy with c1 mean 70: rc={code} (expected 1) and prints 'hard line 78.1 -> BELOW'")
    fine = copy_of(sampled, "c16-250")
    set_mean(fine, "c16", 250)
    code, out = lines(fine)
    check(code == 0 and "250.00 tok/s" in out and "BELOW" not in out,
          f"suites: suite_lines: sampled copy with c16 mean 250: rc={code} (expected 0)")
    for name in ("2026-12-01-spark-ds41f-1201-tp4-switched", "2026-11-29-spark-ds41f-1129-tp4-switched"):
        run_dir = records / name
        new = subprocess.run([sys.executable, str(script), str(run_dir)], cwd=REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
        old_run = subprocess.run([sys.executable, str(w1_script), str(run_dir)], cwd=REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
        check((new.returncode, new.stdout) == (old_run.returncode, old_run.stdout) and new.stdout,
              f"suites: suite_lines: release-eb1a record {name}: the new script's stdout and exit status equal the first window's "
              f"(rc={new.returncode})")
    shutil.rmtree(w1_script.parent, ignore_errors=True)


def hard_line_numbers_check(text: str) -> None:
    """Check 16: the brief's four hard-line numbers against the 1201 records they come from. The reference is the
    record's ``summary.output_tps.mean`` to two decimals and the line 90 % of it to one decimal, both ROUND_HALF_UP,
    the mean read as the record writes it (``parse_float=Decimal``). Every copy is held to them: the brief's stop
    condition (section 0), its 4.3 hard-line sentence, the README's Hard lines sentence and suite_lines.py's
    ``hard_line`` values; and the brief may name the eight figures nowhere else, so a new copy fails here until
    it is added to this check."""
    records = REPO / "manifests/suites"
    single, sampled = (records / "2026-12-01-spark-ds41f-1201-tp4-switched-single-stream",
                       records / "2026-12-01-spark-ds41f-1201-tp4-switched-sampled")
    keys = (("single-stream", "c1"), ("sampled", "c16"), ("sampled", "c8"), ("sampled", "c1"))
    files = dict(zip(keys, (single / "c1.json", sampled / "c16.json", sampled / "c8.json", sampled / "c1.json")))
    means, unread = {}, []
    for key, path in files.items():
        try:
            raw = json.loads(path.read_text(), parse_float=Decimal)["summary"]["output_tps"]["mean"]
            if isinstance(raw, bool) or not isinstance(raw, (Decimal, int)):
                raise ValueError(f"summary.output_tps.mean is {raw!r}")
            means[key] = Decimal(raw)
        except (OSError, ValueError, KeyError, TypeError) as error:
            unread.append(f"{path.relative_to(REPO)} ({type(error).__name__}: {error})")
    check(not unread,
          "suites: hard-line numbers: each of the four 1201 records is read with its summary.output_tps.mean as written: "
          + ", ".join(f"{suite} {step} {means.get((suite, step))}" for suite, step in keys) + (f"; unread: {unread}" if unread else ""))

    def rounded(value: Decimal, place: str) -> Decimal:
        return value.quantize(Decimal(place), rounding=ROUND_HALF_UP)

    expected = {key: (rounded(mean, "0.01"), rounded(mean * Decimal("0.9"), "0.1")) for key, mean in means.items()}
    number = r"(\d+\.\d+)"
    flat = text.replace("\n", "")  # both sentences wrap inside themselves
    first = re.search(r"3\. 吞吐硬线：\s*`single-stream` 的 c1 低于 \*\*" + number + r"\*\* tok/s，或 `sampled` 的 c16 低于 \*\*" + number
                      + r"\*\*、c8 低于 \*\*" + number + r"\*\*、c1 低于\s*\*\*" + number + r"\*\* tok/s（各比 1201 的参考 "
                      + "、".join([number] * 4) + " 低 10%", flat)
    arrow = number + r"\s*→\s*\*\*" + number + r"\*\*"
    second = re.search(r"低于 1201 对应参考（[^（）]*）的 90% 就停。\s*single-stream\s*`c1`\s*" + arrow
                       + r"；sampled\s*`c16`\s*" + arrow + r"、`c8`\s*" + arrow + r"、`c1`\s*" + arrow, flat)
    third = re.search(r"single-stream c1 " + number + r" → " + number + r" tok/s; sampled c16 " + number + r" → " + number
                      + r", c8 " + number + r" → " + number + r", c1 " + number + r" →\s*" + number + " tok/s",
                      (HERE.parent / "README.md").read_text().replace("\n", ""))
    try:
        lines = runpy.run_path(str(HERE / "suite_lines.py"))["SUITES"]
    except (OSError, KeyError, SyntaxError):
        lines = {}
    copies = []  # (place, the four references by key, the four thresholds by key)
    for place, match, thresholds_first in (("the brief's stop condition (section 0)", first, True), ("the brief's 4.3 硬线 sentence", second, False),
                                           ("the README's Hard lines sentence", third, False)):
        if match:
            values = [Decimal(value) for value in match.groups()]
            references, thresholds = (values[4:], values[:4]) if thresholds_first else (values[0::2], values[1::2])
            copies.append((place, dict(zip(keys, references)), dict(zip(keys, thresholds))))
    if lines:
        copies.append(("suite_lines.py's hard lines", {}, {(suite, step): Decimal(str(value))
                                                           for suite, spec in lines.items() for step, value in spec["hard_line"].items()}))
    check(len(copies) == 4,
          "suites: hard-line numbers: the brief's stop condition, its 4.3 硬线 sentence, the README's Hard lines sentence and "
          "suite_lines.py's hard lines are each read" + ("" if len(copies) == 4 else f"; read: {[place for place, _, _ in copies]}"))
    for suite, step in keys:
        want = expected.get((suite, step))
        found = [(place, references.get((suite, step)), thresholds.get((suite, step))) for place, references, thresholds in copies]
        ok = (want is not None and len(copies) == 4 and all(t == want[1] and r in (None, want[0]) for _, r, t in found)
              and sum(r is not None for _, r, _ in found) == 3)
        check(ok, f"suites: hard-line numbers: {suite} {step}: reference {want[0] if want else None} (the record's mean to two decimals) "
                  f"and line {want[1] if want else None} (its 90 % to one decimal), ROUND_HALF_UP, in every copy"
              + ("" if ok else "; " + "; ".join(f"{place}: reference {r}, line {t}" for place, r, t in found)))
    if first and second:
        spans = (first.span(), second.span())
        figures = sorted({str(value) for _, references, thresholds in copies[:2] for group in (references, thresholds) for value in group.values()})
        others = [(figure, flat[max(0, match.start() - 25):match.end() + 15]) for figure in figures
                  for match in re.finditer(r"(?<![\d.])" + re.escape(figure) + r"(?!\d)", flat) if not any(a <= match.start() < b for a, b in spans)]
        check(not others, "suites: hard-line numbers: the brief names the four references and the four thresholds nowhere but those two sentences"
              + (f"; other places: {others[:4]}" if others else ""))


def check_suites(text: str) -> None:
    w1_text = git("show", f"{W1_COMMIT}:{EXP}/window-brief.md", cwd=REPO).stdout
    blocks, bodies = static_checks(text, "suites: ")
    # 3. the outward commands of the local blocks, in document order
    pack, relay = section_block(text, PACK_HEADING), section_block(text, RELAY_HEADING)
    outward = [line.strip() for block in blocks if block != relay for line in local_lines(block)
               if OUTWARD.search(line) or "got=$(ssh -n" in line]
    check(outward == OUTWARD_18,
          f"suites: outward commands: the local blocks start exactly the {len(OUTWARD_18)} outward lines they should (1.2 one, 1.3 three, "
          f"2.1 one, 2.2 one, 2.3 one, 3.2 one, 4.1 to 4.2b one each, 4.3 and 4.4 one each, 5.1 one, 5.2 two, 5.3 two); found {len(outward)}"
          + ("" if outward == OUTWARD_18 else "; first difference: " + next(
              (f"line {i + 1}: {a!r} vs {b!r}" for i, (a, b) in enumerate(zip(outward, OUTWARD_18)) if a != b), f"lengths {len(outward)} vs {len(OUTWARD_18)}")))
    relay_outward = [line for line in (relay or "").splitlines() if OUTWARD.search(line)]
    check(relay_outward == [SCP_LINE], "suites: outward commands: the 3.1 block's only outward line is the one scp line (checked on its own; it is not in the 18)")
    # 4. the reused code, byte for byte
    for label, w1_heading, heading, there, here, heredoc in PAIRS:
        old = comparable(nth_block(w1_text, w1_heading, there) or "", heredoc)
        new = comparable(nth_block(text, heading, here) or "", heredoc)
        check(old is not None and old == new,
              f"suites: reused code byte for byte: {label}: '{heading}' block {here} equals '{w1_heading}' block {there} of window-brief.md at cf8984402"
              + ("" if old == new else f"; first difference: {next(((i + 1, a, b) for i, (a, b) in enumerate(zip((old or '').splitlines(), (new or '').splitlines())) if a != b), 'lengths')}"))
    old42, new42 = (heredoc_body(nth_block(w1_text, H42_W1, 1) or "") or "").splitlines(), (heredoc_body(nth_block(text, H42_NEW, 1) or "") or "").splitlines()
    diff = [(a, b) for a, b in zip(old42, new42) if a != b]
    check(len(old42) == len(new42) and diff == [(ARM_LINE_OLD, ARM_LINE_NEW)],
          f"suites: 4.2 differs by one line: the boot block's body equals window-brief.md's 4.2 except the ARM line, which names the dev arm"
          + ("" if diff == [(ARM_LINE_OLD, ARM_LINE_NEW)] else f"; differing lines: {diff[:3]}"))
    # 4b. the 1.3 precheck body: window 1's by one line (the read-only ls -ld without sudo -n)
    old_pre = (heredoc_body(nth_block(w1_text, H13_W1, 1) or "") or "").splitlines()
    new_pre = (heredoc_body(nth_block(text, H13_NEW, 2) or "") or "").splitlines()
    pre_diff = [(a, b) for a, b in zip(old_pre, new_pre) if a != b]
    pre_ok = (len(old_pre) == len(new_pre) and len(pre_diff) == 1 and pre_diff[0][0].count(LS_OLD) == 1
              and pre_diff[0][1] == pre_diff[0][0].replace(LS_OLD, LS_NEW))
    check(pre_ok,
          "suites: 1.3 precheck differs by one line: the body equals window-brief.md's 1.3 precheck except that its read-only ls -ld of "
          "the Engram directory no longer carries sudo -n (the rest of that line and every other line are window 1's)"
          + ("" if pre_ok else "; first difference: " + first_difference(old_pre, new_pre)))
    # 4c. the 1.3 archive body is new in the second brief: its find line is pinned (hb.log among the names it leaves)
    archive = (heredoc_body(nth_block(text, H13_NEW, 1) or "") or "").splitlines()
    finds = [line for line in archive if line.lstrip().startswith("find ")]
    check(finds == [ARCHIVE_FIND],
          "suites: 1.3 archive find line: the archive block has exactly one find line, verbatim (hold.py, drop-engram-packed.py, "
          "restore.sh, hb.log and prev-* stay; everything else moves into prev-<time>)"
          + ("" if finds == [ARCHIVE_FIND] else f"; find lines: {finds[:2]}"))
    # 4d. 2.2: window 1's body with the if pgrep branch replaced; every line outside the branch is window 1's, from
    # cat > ~/spark-hold.json <<JSON to the end included
    old22 = (heredoc_body(nth_block(w1_text, H22, 1) or "") or "").splitlines()
    new22 = (heredoc_body(nth_block(text, H22, 1) or "") or "").splitlines()
    bounds = [(lines.index(IF_22), lines.index(HOLD_JSON)) if lines.count(IF_22) == 1 and lines.count(HOLD_JSON) == 1 else None
              for lines in (old22, new22)]
    (old_start, old_end), (new_start, new_end) = bounds if all(bounds) else ((-1, -1), (-1, -1))
    opcodes = (difflib.SequenceMatcher(None, old22, new22, autojunk=False).get_opcodes() if all(bounds) and old_start < old_end and new_start < new_end
               else [])
    changed = [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in opcodes if tag != "equal"]
    inside = [(tag, i1, i2, j1, j2) for tag, i1, i2, j1, j2 in changed
              if tag == "replace" and old_start < i1 and i2 <= old_end and new_start < j1 and j2 <= new_end]
    # (the three lines the branch ends with are window 1's too, so the last equal opcode starts before the branch's end)
    tail_equal = bool(opcodes) and opcodes[-1][0] == "equal" and opcodes[-1][2] == len(old22) and opcodes[-1][4] == len(new22) \
        and opcodes[-1][1] <= old_end and opcodes[-1][3] <= new_end
    shape_ok = (len(changed) == 1 and changed == inside and tail_equal
                and old22[:old_start] == new22[:new_start] and old22[old_end:] == new22[new_end:])
    check(shape_ok,
          "suites: 2.2 differs inside its if pgrep branch only: one replace opcode lies within the branch; every line before it and "
          "the whole body from cat > ~/spark-hold.json <<JSON to the end equal window-brief.md's 2.2"
          + ("" if shape_ok else "; opcodes: " + (f"{changed[:3]}" if opcodes else "the if pgrep line or the cat > ~/spark-hold.json <<JSON line "
                                                               "is not there exactly once in both bodies")
             + ("; first difference: " + first_difference(old22, new22))))
    expected22 = old22[:old_start] + NEW_22_BRANCH + old22[old_end:] if all(bounds) else []
    branch_ok = (all(bounds) and old22[old_start:old_end] == OLD_22_BRANCH and new22 == expected22
                 and old22.count(f'  "rule": {RULE_22},') == 1)
    branch_detail = "; the if pgrep line or the cat > ~/spark-hold.json <<JSON line is not there exactly once in both bodies"
    if all(bounds):
        rule_count = old22.count(f'  "rule": {RULE_22},')
        if old22[old_start:old_end] != OLD_22_BRANCH:
            branch_detail = ("; window 1's if pgrep branch is not the five pinned lines; first difference: "
                             + first_difference(OLD_22_BRANCH, old22[old_start:old_end], "pinned", "window 1"))
        elif new22 != expected22:
            branch_detail = ("; first difference from the expected body (window 1's with the pinned branch): "
                             + first_difference(expected22, new22, "expected", "found"))
        elif rule_count != 1:
            branch_detail = f"; window 1's hold JSON names the rule {rule_count} times, not once"
    check(branch_ok,
          "suites: 2.2 if pgrep branch replaced verbatim: window 1's branch (the hold kept unchanged, exit 0) gives the pinned "
          "carry-over branch (holder, rule and note rewritten, heartbeat stamped, since kept, no second hold.py; the rule is the "
          "hold JSON's own text; the holder still starts with 大都督)"
          + ("" if branch_ok else branch_detail))
    # 5. 4.1: window 1's body with the list-mode step and the hash gate before the --apply loop, and the grep -L line
    # replaced by the two rc=0-counting lines
    old41 = (heredoc_body(nth_block(w1_text, H41_W1, 1) or "") or "").splitlines()
    new41 = (heredoc_body(nth_block(text, H41_NEW, 1) or "") or "").splitlines()
    expected41 = [("insert", [], LIST_41), ("insert", [], HASH_41), ("replace", [OLD_41], NEW_41)]
    changes = [(tag, old41[i1:i2], new41[j1:j2]) for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old41, new41, autojunk=False).get_opcodes() if tag != "equal"]
    # difflib gives the two adjacent inserts as one opcode (nothing of window 1's body lies between them): they are named as the two they are
    if changes[:1] == [("insert", [], LIST_41 + HASH_41)]:
        changes = expected41[:2] + changes[1:]
    check(changes == expected41,
          "suites: 4.1 differs by one line and the list-mode step and the hash gate: the body equals window-brief.md's 4.1 except that the 7-line "
          "list-mode step and the 6-line hash gate are inserted before the --apply loop and the grep -L line is replaced by the two "
          "rc=0-counting lines (one deleted line, two added lines)" + ("" if changes == expected41 else f"; changes: {changes}"))
    at41 = next((i for i in range(len(new41)) if new41[i:i + len(LIST_41)] == LIST_41), None)
    step41 = new41[at41:at41 + len(LIST_41) + len(HASH_41)] if at41 is not None else []
    verbatim41 = step41 == LIST_41 + HASH_41
    placed41 = at41 == 1 and verbatim41 and len(new41) > at41 + len(step41) + 1 and "--apply" in new41[at41 + len(step41) + 1]
    check(placed41,
          "suites: 4.1 list-mode step present: the 7 list-mode lines and the 6 hash-gate lines are in the 4.1 body verbatim, in that "
          "order right after its first line and before the --apply loop"
          + ("" if placed41 else "; " + ("the list-mode step is not in the body" if at41 is None else
                                         "the 13 lines from it are not the 7 list-mode lines followed by the 6 hash-gate lines" if not verbatim41 else
                                         "the --apply loop does not follow them")))
    list_calls = [line for line in new41 if "drop-engram-packed.py" in line and "list-1017" in line]
    privileged = [line for line in step41 if re.search(r"--apply|sudo", line)]
    list_only = len(list_calls) == 1 and not re.search(r"--apply|sudo", list_calls[0]) and len(step41) == len(LIST_41) + len(HASH_41) and not privileged
    check(list_only,
          "suites: 4.1 list-mode step lists only: its one call to the drop script carries neither --apply nor sudo, and neither does "
          "any of the 7 list-mode lines and the 6 hash-gate lines (the removal is the loop after them)"
          + ("" if list_only else f"; calls: {list_calls}; lines with --apply or sudo among the 13: {privileged}"))
    # 6. no grep whose exit status is judged with -L or -l
    hits = version_dependent_grep(bodies)
    check(not hits, "suites: no grep -L, -l or --files-without-match is judged by an if, &&, || or while (their exit status "
                    "depends on the grep version)" + (f"; lines: {hits}" if hits else ""))
    # 7. the stop gate
    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "suites: one stop-gate body found")
    if stop:
        simulate(stop[0], "suites: ")
    # 8. the 4.1 body
    simulate_drop(heredoc_body(nth_block(text, H41_NEW, 1) or "") or "")
    simulate_dev_mode(heredoc_body(nth_block(text, H42_NEW, 2) or "") or "")
    # 9. the restore simulation
    restore = subprocess.run(["bash", str(HERE / "restore_sim.sh")], cwd=REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    print("restore_sim.sh (ten scenarios):")
    print("\n".join("    " + line[:170] for line in restore.stdout.splitlines()))
    check(restore.returncode == 0 and restore.stdout.count(" PASS ") == 10 and "FAIL" not in restore.stdout.replace("FAILURES", ""),
          f"suites: restore simulation: restore_sim.sh over its ten scenarios exits {restore.returncode} (expected 0)")
    # 10. the suite commands
    suite_lines_found = [line.strip() for block in blocks for line in block.splitlines() if "bench --suite" in line]
    compare_ok = []
    for line in suite_lines_found:
        compare = re.search(r"--compare (\S+)", line)
        suite = re.search(r"--suite (\S+)", line)
        record = REPO / compare.group(1) if compare else None
        name = json.loads((record / "suite.json").read_text())["suite"]["name"] if record and (record / "suite.json").is_file() else None
        compare_ok.append(bool(suite and name == suite.group(1)))
    check(suite_lines_found == [SS_LINE, SAMPLED_LINE] and all(compare_ok) and len(compare_ok) == 2
          and all("--cool-below 60 --cool-timeout 900" in line and f"--cluster-config $ARM" in line for line in suite_lines_found),
          "suites: suite commands: exactly two bench --suite lines, verbatim the 4.3 and 4.4 commands (dev arm through $ARM, "
          "--compare the two 1201 records, --cool-below 60 --cool-timeout 900, label 1214-b3); each --compare directory exists and "
          "its suite.json names the --suite of its line" + ("" if suite_lines_found == [SS_LINE, SAMPLED_LINE] else f"; found {len(suite_lines_found)} lines, first: {suite_lines_found[:1]}"))
    check(all(f"ARM={DEV_ARM}" in block for block in blocks if "bench --suite" in block),
          "suites: suite commands: both suite blocks set ARM to the dev arm")
    # 11. suite_lines.py on the records
    suite_lines_cases()
    # 12. the scripts are the first window's
    for script in ("drop-engram-packed.py", "restore.sh"):
        at_w1 = git("rev-parse", f"{W1_COMMIT}:{SCRIPTS}/{script}", cwd=REPO).stdout.strip()
        at_head = git("rev-parse", f"HEAD:{SCRIPTS}/{script}", cwd=REPO).stdout.strip()
        at_work = git("hash-object", str(HERE / script), cwd=REPO).stdout.strip()
        check(at_w1 == at_head == at_work and bool(at_w1),
              f"suites: {script} unchanged: its blob at HEAD and in the working tree equals the blob at cf8984402 ({at_w1[:12]})")
    tests = subprocess.run([sys.executable, "-m", "unittest", "tests.test_ds1214_drop_engram_packed"], cwd=REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    summary = re.findall(r"^Ran (?:\d+) tests.*$|^OK.*$|^FAILED.*$", tests.stderr, re.M)
    check(tests.returncode == 0 and re.search(r"^Ran 19 tests", tests.stderr, re.M) and "OK" in summary,
          f"suites: tests/test_ds1214_drop_engram_packed.py: {'; '.join(summary)}")
    # 13. the relay
    simulate_relay_suites(pack, relay)
    # 14. the timetable
    timetable_check(text)
    # 16. the hard-line numbers against the 1201 records
    hard_line_numbers_check(text)


def main() -> int:
    global BRIEF
    parser = argparse.ArgumentParser(description="Offline check of the two item 100 window briefs; nothing here reaches a node.")
    parser.add_argument("first", nargs="?", help="the first brief (default: the repository's window-brief.md; a copy under /tmp for a mutation)")
    parser.add_argument("--first", dest="first_option", help="a copy of the first brief to check instead of the repository's")
    parser.add_argument("--suites", help="a copy of the second brief to check instead of the repository's (mutations)")
    parser.add_argument("--only", choices=("first", "suites"), help="check only one of the two")
    options = parser.parse_args()
    BRIEF = Path(options.first_option or options.first or HERE.parent / "window-brief.md").resolve()
    suites_brief = Path(options.suites).resolve() if options.suites else SUITES_BRIEF
    # Refusing stubs first on PATH for every child of this check; the simulations put their own fakes in front.
    stubs = Path(tempfile.mkdtemp(prefix="ds1214-check-stubs-"))
    for name in STUBS:
        (stubs / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {stubs}/{name}.log\necho "{name} REFUSED by brief_check" >&2\nexit 97\n')
        (stubs / name).chmod(0o755)
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    if options.only != "suites":
        print(f"brief: {BRIEF}")
        check_first(BRIEF.read_text())
        print("first brief: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    if options.only != "first":
        print(f"brief: {suites_brief}")
        check_suites(suites_brief.read_text())
    # 15. every call the refusing stubs and the simulations' ssh stand-ins saw
    refused = [line for name in STUBS for line in (stubs / f"{name}.log").read_text().splitlines()] if any((stubs / f"{name}.log").exists() for name in STUBS) else []
    calls = [(name, line) for name, line in STUB_CALLS]
    print(f"calls the refusing stubs saw outside the simulations: {len(refused)}")
    for line in refused:
        print("    " + line[:170])
    print(f"calls the simulations' ssh stand-ins saw: {len(calls)}")
    for name, line in calls:
        print(f"    [{name}] {line[:150]}")
    inner = re.compile(r"^-n spark-(eb1a|141e|a89f|2fe7) ")
    others = [line for line in refused] + [line for name, line in calls if name != "relay simulation" and not inner.match(line)]
    check(not others, "suites: stubs: nothing reached a refusing stub, and every call a simulation's ssh stand-in saw is a body's "
                      "own inner ssh -n <node> line (the relay simulation's one scp stand-in is the 3.1 line)"
                      + (f"; others: {others[:4]}" if others else ""))
    shutil.rmtree(stubs, ignore_errors=True)
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
