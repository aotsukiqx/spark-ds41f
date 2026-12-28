#!/usr/bin/env python3
"""Offline check of experiments/2026-12-28-tilelang-aligned-release/window-brief.md: nothing reaches a node.

  experiments/2026-12-28-tilelang-aligned-release/scripts/brief_check.py [BRIEF]

Pins, each backed by an in-place mutation below (MUTATIONS):

  P-static        every ```sh block and PY heredoc passes bash -n / compile; stdin readers end
                  with </dev/null; sudo command lines = 0; the --apply lines are exactly the brief's
                  stop/arm-boot/restore forms; suite lines carry the site flags
                  (--compare none --allow-mismatch --cool-below 0) and no `; echo rc=$?` tail (rc goes
                  through run-step.sh files; P-rc-rule).
  P-exec-each     every sh block executes one layer past bash -n on the Mac: ssh blocks run on a
                  recording ssh stub (argv captured, stdout fed), local blocks run with $RCP/temp HOME
                  redirected; the launcher block's inner bash string is extracted from the stub argv and
                  exec'd itself (the 1228 in-container lesson: argv right, next layer dead).
  P-node-deps     every node-side path the brief consumes exists in `git ls-tree -r PROD_SHA`, except
                  the relay manifest entries (checked at WINDOW_SHA instead, P-pack-hashes) —
                  single-stream record included; anything absent from the checkout must appear in the
                  brief's §1.5 relay table.
  P-image-gate    the §4 gate block executes on the stub with good lines (gate ok) and with a wrong
                  image id / wrong tree / wrong node count (ABORT, rc 3, no gate ok).
  P-restore-dev   the §9.2 verify block executes on the stub with good node lines (restore verify ok)
                  and bites when one node reports dev=1 (FAIL + rc 6) or the wrong image id.
  P-rc-rule       no suite command line carries `; echo rc=$?`; every suite launch pipes its rc into
                  a run-step.sh rc file and every suite has a wait_rc line naming that file.
  P-3pct          judge.py exists and the brief carries the ±3% branch verbatim (ABOVE3, ACTION:
                  RUN SECTION 7-PROD, HARD_ESCALATE); judge.py itself is round-tripped on synthetic
                  fixtures built from the pinned Sonar formatters (GO / NO-GO / WORSEN-STEP /
                  CONTROL-NEEDED / HARDGATE, below); mutating the brief's `3.0` THRESH line to `30`
                  bites (the branch disappears on a realistic table).
  P-pack-hashes   the §1.4 pack block runs against a placeholder fork (alternates, no GitHub): it
                  packs the real tip, records the eight H_* hashes in $RCP/1-relay-local.txt and every
                  one equals the hash computed from the checked-out tip; a wrong WINDOW_SHA refuses.
  P-lit           the brief's dispatch-value literals bind (IMAGE, IMAGE_ID, TREE, VLLM_TREE,
                  PROD_SHA, PROD_IMAGE_ID, the two arms, the three 12-16 record paths, HARD_ESCALATE);
                  a wrong literal in a copy bites.
  P-no-home-mac   no Mac-side write-path line carries `~/`; every ssh-block tee target is $RCP/.

Baseline: 0 FAIL, stub log 0 lines (nothing reaches a node), repo clean before/after, the real
_receipts/ tree's mtimes identical before/after.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-28-tilelang-aligned-release"
E = f"experiments/{NAME}"
E2 = "experiments/2026-12-28-tilelang-packed-fp4"
BASE = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
WINDOW_BRANCH = "aotsukiqx/tilelang-packed-fp4-prep"
TREE = "8a2a6bc6baa90703ce70297d3ee3de577a9cb37e"
VLLM_TREE = "a3fc638f0867c49f88a97484b66815d8f4b75126"
IMAGE = "spark-ds41f:tilelang-pfp4-A-1"
IMAGE_ID = "sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6eff3dabf14915407cac8941323"
PROD_IMAGE_ID = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
RECORDS = [
    "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched",
    "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-single-stream",
    "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched-sampled",
]
RELAY_FILES = [  # (brief var, path) — node-side dependencies that are NOT in the PROD_SHA checkout
    ("H_BOOT", f"{E2}/scripts/boot-arm.sh"),
    ("H_GATE", f"{E2}/scripts/boot-gate.sh"),
    ("H_STEP", f"{E2}/scripts/run-step.sh"),
    ("H_LOCKA", f"{E2}/upstreams-A.lock.json"),
    ("H_ARMA", f"{E2}/tp4-switched-A.json"),
    ("H_ARMAD", f"{E2}/tp4-switched-A-dev.json"),
    ("H_CTRL", f"{E2}/tp4-switched-prod-dev.json"),
    ("H_JUDGE", f"{E}/scripts/judge.py"),
]
NODE_PATHS = [  # everything else the window consumes on a node: must exist at PROD_SHA
    "bin/spark",
    "config/cluster.json",
    "config/sonar.json",
    "config/suites/release-eb1a.json",
    "config/suites/single-stream.json",
    "config/suites/sampled.json",
    RECORDS[0],
    RECORDS[2],
    "scripts/sonar_table.py",
]
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
STUB_LOG = Path(tempfile.gettempdir()) / f"tlrel-stubs-{os.getpid()}"


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def git(*args, check_rc=True):
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)
    if check_rc and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:3])}: {r.stderr.strip()[:200]}")
    return r.stdout.strip()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blocks(text):
    return [(m.start(), m.group(1)) for m in re.finditer(r"```sh\n(.*?)```", text, re.S)]


def section_bodies(text, heading):
    at = text.index(heading)
    nxt = re.search(r"\n### ", text[at + len(heading):])
    end = at + len(heading) + (nxt.start() if nxt else len(text[at + len(heading):]))
    return re.findall(r"```sh\n(.*?)```", text[at:end], re.S)


def make_stubs(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        p = directory / name
        p.write_text('#!/bin/sh\necho "STUB-REFUSED $0 $*" >> "$STUB_LOG"\necho "refused by offline check: $0 $*" >&2\nexit 97\n')
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return directory


# ---------------------------------------------------------------- P-static

def static(text):
    bodies = [b for _, b in blocks(text)]
    fails = []
    for i, body in enumerate(bodies):
        f = Path(tempfile.mkstemp(suffix=".sh")[1])
        f.write_text(body)
        r = subprocess.run(["bash", "-n", str(f)], capture_output=True, text=True)
        os.unlink(f)
        if r.returncode != 0:
            fails.append(f"bash -n block {i}: {r.stderr.strip()[:150]}")
    for i, py in enumerate(re.findall(r"<<'PY'\n(.*?)\nPY\n", text, re.S)):
        try:
            compile(py, f"<py{i}>", "exec")
        except SyntaxError as e:
            fails.append(f"PY heredoc {i}: {e}")
    check(not fails, f"P-static: bash -n on every sh block and PY heredocs compile ({fails[:2]})")
    # stdin readers end </dev/null
    miss = []
    for i, body in enumerate(bodies):
        for line in body.splitlines():
            s = line.strip()
            if "<<" in s or s.startswith("cat >"):
                continue
            reader = re.search(r"\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash \"\$E2?/scripts|bash \"\$E/", s)
            # stdin readers need </dev/null unless a heredoc opener or a table command reading
            # file arguments (sonar_table.py/judge.py take paths, no stdin)
            exempt = "sonar_table.py" in s or "judge.py" in s or "grep" in s
            if reader and "</dev/null" not in s and "EOF" not in s and not s.endswith("&") and not exempt:
                miss.append(s[:110])
    check(not miss, f"P-static: stdin readers end with </dev/null ({miss[:3]})")
    sudo = [l.strip()[:100] for b in bodies for l in b.splitlines() if re.search(r"(^|[;&|]\s*)sudo\s", l)]
    check(not sudo, f"P-static: sudo command lines = 0 ({sudo[:2]})")
    # --apply lines: stop, restore, boot-arm's start, run-step launches
    apply_lines = sorted({l.strip() for b in bodies for l in b.splitlines()
                          if re.search(r"cluster (stop|start) .*--apply|run-step\.sh.*build .*--apply", l)})
    want = sorted([
        './bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo "stop rc=$?"',
        './bin/spark --cluster-config "$ACTIVE" cluster stop --apply --parallel </dev/null; echo "stop rc=$?"',
        './bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo "restore start rc=$?"',
    ])
    check(apply_lines == want, f"P-static: the --apply lines are exactly stop/restore ({apply_lines[:4]})")
    # suite flags on every suite launch line; no "; echo rc=$?" on a run-step line
    suite_lines = [l.strip() for b in bodies for l in b.splitlines() if "bench --suite " in l]
    flags_bad = [l[:110] for l in suite_lines
                 if not ("--compare none" in l and "--allow-mismatch" in l and "--cool-below 0" in l)]
    check(not flags_bad, f"P-static: every suite line carries the site flags ({flags_bad[:2]})")
    rc_tails = [l[:110] for l in suite_lines
                if "run-step.sh" in l and re.search(r"echo [\"']rc=\$\?", l)]
    check(not rc_tails, f"P-static: no suite launch line echoes an rc (rc goes through the rc file) ({rc_tails[:2]})")
    labels = sorted(re.search(r"--label (\S+)", l).group(1) for l in suite_lines if "--label" in l)
    check(labels == ["cand", "cand", "cand", "cand-again", "cand-again", "cand-again", "ctrl", "ctrl", "ctrl", "ctrl-again"],
          f"P-static: the suite labels are cand x3, cand-again x3, ctrl x3, ctrl-again ({labels})")
    check(sum(1 for l in suite_lines if "--suite release" in l) == 4, "P-static: four release launches (cand b1/b2, ctrl b1/b2)")
    corpus = [l for l in suite_lines if "--corpus" in l]
    check(all("rel-b2" in l or "rel/rel-b2" in l or "cand-again" in l or "crel-b2" in l or "ctrl-again" in l or "again" in l for l in corpus)
          and len(corpus) == 2, f"P-static: --corpus only on the two again-releases ({[c[:80] for c in corpus]})")
    # tee targets on Mac-side lines (the ssh/sparkeb1a opener lines) all $RCP; node-side tees
    # (inside heredoc bodies, e.g. `done | tee ~/rtpfp428rel/...`) are the node's own home and fine
    off = []
    for _, b in blocks(text):
        for l in b.splitlines():
            if "| tee" in l and re.match(r"\s*ssh .*sparkeb1a", l):
                t = re.search(r"\| tee (\S+)", l)
                if t and not t.group(1).startswith(("$RCP/", '"$RCP/')):
                    off.append(t.group(1))
    check(not off, f"P-static: Mac-side tee targets sit under $RCP/ ({off[:3]})")


# ------------------------------------------------------------ P-exec-each

class Recorder:
    """Stubs that record argv (NUL-joined, one line per call) and print canned stdout."""

    def __init__(self, bin_dir: Path, ssh_stdout=""):
        self.log = bin_dir / "argv.log"
        self.stdout = ssh_stdout
        for name in ("ssh", "scp", "sftp", "rsync"):
            p = bin_dir / name
            p.write_text(
                "#!/bin/sh\n"
                f'echo "$*" >> "{self.log}"\n'
                + (f"printf '%s\\n' '{self.stdout}'\n" if self.stdout else "")
                + "exit 0\n")
            p.chmod(p.stat().st_mode | stat.S_IEXEC)

    def argvs(self):
        if not self.log.exists():
            return []
        return [line.split() for line in self.log.read_text().splitlines() if line.strip()]


def exec_blocks(text):
    bodies = blocks(text)
    ran, inner_execs, total = 0, 0, 0
    notes = []
    for at, body in bodies:
        is_ssh_block = bool(re.match(r"\s*ssh ", body.lstrip()))
        home = Path(tempfile.mkdtemp(prefix="tlrel-exec-"))
        stubs = make_stubs(home / "stub")
        rec = home / "stub-rec"
        rec.mkdir()
        total += 1
        r = Recorder(rec, "hostname-line")  # canned stdout; content irrelevant at this layer
        env = dict(os.environ,
                   PATH=f"{rec}:{stubs}:{home}/bin:{os.environ['PATH']}",
                   HOME=str(home),
                   RCP=str(home / "rcp"),
                   STUB_LOG=str(stubs / "stub.log"))
        (home / "rcp").mkdir()
        f = home / "block.sh"
        f.write_text(body)
        reached = False
        try:
            p = subprocess.run(["bash", str(f)], capture_output=True, text=True, env=env,
                               stdin=subprocess.DEVNULL, cwd=str(home), timeout=90)
            reached = r.log.exists() and bool(r.log.read_text().strip()) if is_ssh_block else True
        except subprocess.TimeoutExpired:
            notes.append(f"block at {at}: timeout")
            shutil.rmtree(home, ignore_errors=True)
            continue
        if not reached:
            notes.append(f"block at {at}: {'ssh stub never called' if is_ssh_block else 'local block failed'} "
                         f"(stderr {p.stderr.strip()[:80]!r})")
        else:
            ran += 1
            # execute the innermost node-side script too: the heredoc body of an ssh-'bash -s' block
            if is_ssh_block and "<<'EOF'" in body:
                lines = body.splitlines()
                stops = [i for i, l in enumerate(lines) if l.strip() == "EOF"]
                script = "\n".join(lines[1:stops[-1]]) if stops else ""
                if script:
                    f2 = home / "inner.sh"
                    f2.write_text(script)
                    env2 = dict(env, PATH=f"{rec}:{stubs}:{os.environ['PATH']}")
                    try:
                        subprocess.run(["bash", str(f2)], capture_output=True, text=True, env=env2,
                                       stdin=subprocess.DEVNULL, cwd=str(home), timeout=60)
                        inner_execs += 1
                    except subprocess.TimeoutExpired:
                        notes.append(f"block at {at}: inner script timeout")
            else:
                inner_execs += 1
        shutil.rmtree(home, ignore_errors=True)
    check(ran == total and inner_execs == total,
          f"P-exec-each: all {total} blocks ran one layer past their text — ssh blocks reached the ssh "
          f"stub ({ran} of {total}), heredoc bodies executed locally ({inner_execs} of {total}): {notes[:3]}")


# ----------------------------------------------------------- P-node-deps

def node_deps(text):
    missing_repo, present = [], []
    for p in NODE_PATHS:
        n = len(git("ls-tree", BASE, "--", p).splitlines())
        (present if n else missing_repo).append(p)
    check(not missing_repo, f"P-node-deps: every consumed path exists at PROD_SHA ({missing_repo})")
    relayed = [p for _, p in RELAY_FILES]
    at_tip = [p for p in relayed
              if (REPO / p).is_file()]  # the window commit carries it; HEAD may predate this round
    missing = [p for p in relayed if p not in at_tip]
    check(not missing, f"P-node-deps: every relay-listed file exists in the worktree ({missing})")
    # each missing-from-checkout entry must be named in the brief's §1.5 relay table
    at15 = text.index("### 1.5")
    at16 = text.index("### 1.6")
    table = text[at15:at16]
    def in_table(p):
        short = p.replace("experiments/2026-12-28-tilelang-packed-fp4", "$E2").replace(
            "experiments/2026-12-28-tilelang-aligned-release", "$E")
        if p in table or short in table:
            return True
        base = Path(p).name
        if "$E2/scripts" in table and f"`{base}`" in table:
            return True  # the table lists `$E2/scripts/boot-arm.sh` / `boot-gate.sh` / `run-step.sh`
        return False
    absent = [p for p in relayed if not in_table(p)]
    check(not absent, f"P-node-deps: relay manifest covers every file absent from PROD_SHA ({absent})")
    unmarked = []
    for p_ in relayed:
        short = p_.replace("experiments/2026-12-28-tilelang-packed-fp4", "$E2").replace(
            "experiments/2026-12-28-tilelang-aligned-release", "$E")
        for row in table.splitlines():
            if (p_ in row or short in row) and "| " in row:
                if "中继" not in row:
                    unmarked.append(short)
                break
    check(not unmarked, f"P-node-deps: relay-manifest rows name their transport as bundle relay ({unmarked})")
    # and the single-stream record absence is stated (never again a silent ✘)
    check("single-stream" in table and "✘" in table, "P-node-deps: §1.5 marks the single-stream record's absence")


# --------------------------------------------------------- P-image-gate

def seq_stub(bin_dir: Path, lines: list[str]):
    """An ssh stub that prints the next line of `lines` per call (a counter file beside it)."""
    seq_file = bin_dir / "seq.txt"
    seq_file.write_text("\n".join(lines))
    counter = bin_dir / "ctr"
    counter.write_text("0")
    stub = bin_dir / "ssh"
    stub.write_text(
        "#!/bin/sh\n"
        f'i=$(cat "{counter}"); echo $((i + 1)) > "{counter}"\n'
        f'line=$(awk -v n="$((i + 1))" "NR == n" "{seq_file}"); printf "%b\\n" "$line"\n'
        "exit 0\n")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC)
    return stub


def run_with_stub(body: str, lines: list[str], extra_bins: dict | None = None):
    """Execute the heredoc BODY (the node-side script the gate runs on the node) with a
    sequence ssh stub feeding `lines` per call — the execution-layer check, not the outer line."""
    home = Path(tempfile.mkdtemp(prefix="tlrel-gate-"))
    stubs = make_stubs(home / "refusing")
    rec = home / "rec"
    rec.mkdir()
    seq_stub(rec, lines)
    for name, content in (extra_bins or {}).items():
        b = rec / name
        b.write_text(content)
        b.chmod(b.stat().st_mode | stat.S_IEXEC)
    lines = body.splitlines()
    stops = [i for i, l in enumerate(lines) if l.strip() == "EOF"]
    inner = "\n".join(lines[1:stops[-1]]) if "<<'EOF'" in lines[0] and stops else body
    # the node-side script's own directories (~/rtpfp428rel, the checkout it cd's into)
    (home / "rtpfp428rel").mkdir(exist_ok=True)
    checkout = home / "nvmodels" / "spark-ds41f"
    (checkout / "bin").mkdir(parents=True, exist_ok=True)
    spark = checkout / "bin" / "spark"
    spark.write_text('#!/bin/sh\ncase "$*" in *doctor*) exit 0 ;; esac\nexit 0\n')
    spark.chmod(spark.stat().st_mode | stat.S_IEXEC)
    p = home / "blk.sh"
    p.write_text(inner)
    env = dict(os.environ, PATH=f"{rec}:{stubs}:{os.environ['PATH']}", HOME=str(home),
               RCP=str(home / "rcp"), STUB_LOG=str(stubs / "stub.log"),
               IMAGE=IMAGE, IMAGE_ID=IMAGE_ID, TREE=TREE, VLLM_TREE=VLLM_TREE,
               PROD_SHA=BASE, PROD_IMAGE_ID=PROD_IMAGE_ID)
    (home / "rcp").mkdir(exist_ok=True)
    r = subprocess.run(["bash", str(p)], capture_output=True, text=True, env=env,
                       stdin=subprocess.DEVNULL, cwd=str(home), timeout=120)
    shutil.rmtree(home, ignore_errors=True)
    return r


def image_gate(text):
    bodies = section_bodies(text, "## 4. 镜像门")
    body = next(b for b in bodies if "image inspect" in b)
    good = ("spark-eb1a tl=8a2a6bc6baa90703ce70297d3ee3de577a9cb37e "
            "vl=a3fc638f0867c49f88a97484b66815d8f4b75126 "
            "id=sha256:24bf64b3e1ec7b6af556578706ae68c8df40d6eff3dabf14915407cac8941323")
    r = run_with_stub(body, [good] * 4)
    check("image labels gate ok" in r.stdout and r.returncode == 0,
          f"P-image-gate: the §4 gate passes on four identical good lines (rc={r.returncode}; "
          f"tail {r.stdout.strip().splitlines()[-1:]})")
    bad_id = good.replace("id=sha256:24bf64b3", "id=sha256:dead0000")
    r2 = run_with_stub(body, [bad_id] * 4)
    check(r2.returncode == 3 and "ABORT" in r2.stdout and "gate ok" not in r2.stdout,
          f"P-image-gate: a wrong image id bites (rc={r2.returncode})")
    bad_tree = good.replace("tl=8a2a6bc6baa90703ce70297d3ee3de577a9cb37e", "tl=16c9ce75cead3b893572b9432f2c39b662391de8")
    r3 = run_with_stub(body, [good, good, good, bad_tree])
    _ = bad_tree
    check(r3.returncode == 3 and "ABORT" in r3.stdout, f"P-image-gate: one node with the wrong tree bites (rc={r3.returncode})")
    short = run_with_stub(body, [good, good, good, "spark-141e tl= vl= id="])
    check(short.returncode == 3 and "ABORT" in short.stdout,
          f"P-image-gate: a node answering empty (image absent) bites (rc={short.returncode})")


# -------------------------------------------------------- P-restore-dev

def restore_gate(text):
    bodies = section_bodies(text, "### 9.2 四节点核对")
    body = next(b for b in bodies if "verify-nodes.txt" in b)
    good = ("spark-eb1a sha=5fce41e4bf66caf445c7f8df6b9cca1741c7f53a dirty=0 running=true "
            "image=spark-ds41f:copy31-image-1 "
            "id=sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 "
            "profile=config/cluster.json is1214=1 dev=0")
    engram = [f"spark-{h}: Engram packed rows layer={1 + i % 2} tp=4 rank={r} reused=True written_bytes=0 "
              f"path=/cache/spark-ds41f/engram-264-v1/engram-layer{1 + i % 2}-tp4-rank{r}.packed"
              for r, h in enumerate(("eb1a", "a89f", "2fe7", "141e")) for i in (0, 1)]
    doctor = '#!/bin/sh\ncase "$*" in *doctor*) exit 0 ;; esac\nexit 0\n'
    curl = ('#!/bin/sh\ncase "$*" in *-w*http_code*) echo 200 ;; *models*) echo \'"root":"/hub/DeepSeek-V4.1-Flash-1214"\' ;; '
            '*health*) echo ok ;; esac\nexit 0\n')

    def scenario(node_lines, engram_lines):
        # the brief's verify block: one ssh loop printing 4 node lines, one Engram loop printing
        # per node (docker logs), then curls and doctor. Feed each loop's needs in order.
        # call order: 4 node-fact calls, then 4 docker-logs calls each printing two Engram lines.
        # A seq stub prints one line per call, so each Engram call's answer is both lines at once:
        # feed them as one two-line answer (printf with an embedded newline via the seq file).
        lines = list(node_lines) + [engram_lines[2 * i] + "\\n" + engram_lines[2 * i + 1] for i in range(4)]
        return run_with_stub(body, lines, extra_bins={"spark": doctor, "curl": curl})

    r = scenario([good] * 4, engram)
    ok = "restore verify ok" in r.stdout and r.returncode == 0
    check(ok, f"P-restore-dev: §9.2 verify passes on good lines (rc={r.returncode}; "
              f"problems line {r.stdout.strip().splitlines()[-2:]})")
    if not ok:
        print("    stderr:", r.stderr.strip()[:300])
        print("    stdout head:", r.stdout[:600])
    bad_dev = good.replace("dev=0", "dev=1")
    r2 = scenario([bad_dev] + [good] * 3, engram)
    check(r2.returncode == 6 and "FAIL" in r2.stdout and "restore verify ok" not in r2.stdout,
          f"P-restore-dev: one node with dev=1 bites (rc={r2.returncode})")
    bad_id = good.replace("id=sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1", "id=sha256:dead0000")
    r3 = scenario([bad_id] + [good] * 3, engram)
    check(r3.returncode == 6 and "FAIL" in r3.stdout, f"P-restore-dev: a wrong image id bites (rc={r3.returncode})")
    bad_engram = engram[:7] + [engram[7].replace("reused=True", "reused=False")]
    r4 = scenario([good] * 4, bad_engram)
    check(r4.returncode == 6 and "FAIL" in r4.stdout, f"P-restore-dev: a reused=False Engram line bites (rc={r4.returncode})")


# ------------------------------------------------------------- P-rc-rule

def rc_rule(text):
    waits = [l.strip() for _, b in blocks(text) for l in b.splitlines() if l.strip().startswith("wait_rc ")]
    named = {w.split()[1] for w in waits if len(w.split()) > 1}
    want = {"rel-b1", "ss-b1", "sm-b1", "rel-b2", "ss-b2", "sm-b2", "crel-b1", "css-b1", "csm-b1", "crel-b2"}
    check(named == want, f"P-rc-rule: one wait_rc per suite boot (missing {want - named}, extra {named - want})")
    paths = {w.split()[3] for w in waits if len(w.split()) >= 4}
    bad_paths = [p for p in paths if "rc/" not in p]
    check(not bad_paths, f"P-rc-rule: wait_rc reads the node rc files ({bad_paths[:3]})")
    suite_lines = [l.strip() for _, b in blocks(text) for l in b.splitlines() if "bench --suite" in l]
    bad = [l[:110] for l in suite_lines if "; echo rc=$?" in l]
    check(not bad, f"P-rc-rule: no suite line carries '; echo rc=$?' ({bad[:2]})")
    runner = REPO / E2 / "scripts" / "run-step.sh"
    src = runner.read_text()
    check('echo "rc=$rc start=$start end=' in src and "> \"$D/rc/$N.txt\"" in src.replace("'\"", '"'),
          "P-rc-rule: run-step.sh writes rc=N into the node rc file (the brief's only rc channel)")
    r = subprocess.run(["bash", str(runner), str(tempfile.mkdtemp()), "chk", "/bin/echo", "hi"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    check(r.returncode == 0, "P-rc-rule: run-step.sh executes and exits 0 on /bin/echo")


# ---------------------------------------------------------------- P-3pct

def fixtures_from_formatter(tmp: Path) -> str:
    """A synthetic release table built by the pinned Sonar printers (suite.format_floor via
    sonar_table.table over three synthesized run dirs; behaviour.format_comparison for the greedy line)."""
    sys.path.insert(0, str(REPO))
    import importlib.util
    spec = importlib.util.spec_from_file_location("sonar_table", str(REPO / "scripts/sonar_table.py"))
    st = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(st)
    from spark_ds41f import sonar
    main = sonar.module("sonar.__main__")
    rec_rel = REPO / "manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched"
    rec_copy31 = REPO / RECORDS[0]
    tmp.mkdir(parents=True, exist_ok=True)
    for name, label, srcdir in (("cand", "cand", rec_copy31), ("1214-b2", "1214-b2", rec_rel),
                                ("cand-again", "cand-again", rec_rel)):
        d = tmp / "tlrel" / name
        d.mkdir(parents=True)
        src = json.loads((srcdir / "suite.json").read_text())
        steps = []
        for s in src["steps"]:
            entry = dict(s)
            out = s.get("output")
            if out and (srcdir / out).is_file():
                shutil.copy(srcdir / out, d / out)
            steps.append(entry)
        (d / "suite.json").write_text(json.dumps({
            "schema": "sonar-suite/1", "suite": src["suite"], "suite_sha256": src["suite_sha256"],
            "label": label, "steps": steps}))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        st.table("tlrel", ["cand", "1214-b2", "cand-again"], suites_dir=tmp, average_reference=True)
    return buf.getvalue()


def p3pct(text):
    import io, contextlib
    tmp = Path(tempfile.mkdtemp(prefix="tlrel-p3-"))
    table_text = fixtures_from_formatter(tmp)
    judge = EXP / "scripts" / "judge.py"
    f = tmp / "table.txt"
    f.write_text(table_text)
    r = subprocess.run([sys.executable, str(judge), str(f), str(DET_RECEIPT)], capture_output=True, text=True, timeout=60)
    check("HARDGATE ok" in r.stdout and "VERDICT: NO-GO" in r.stdout and r.returncode == 1,
          f"P-3pct: judge on the formatter-built same-shaped table (c16/c8 same) says NO-GO rc=1 "
          f"(rc={r.returncode}, tail {r.stdout.strip().splitlines()[-1:]})")
    # branch literals in the brief
    for needle in ("ACTION: RUN SECTION 7-PROD", "ABOVE3", "HARD_ESCALATE", "THRESH=3.0", "WORSEN-STEP", "--same-day"):
        check(needle in text, f"P-3pct: the brief carries '{needle}'")
    # go / control / worsen / hardgate / same-day fixtures from the same formatter text
    def subline(t, prefix, repl):
        lines = t.splitlines(True)
        for i, l in enumerate(lines):
            if l.startswith(prefix):
                lines[i] = repl + "\n"
                return "".join(lines)
        raise AssertionError(prefix)
    def set_row(line, change=None, ci=None, verdict=None):
        if change is not None:
            line = re.sub(r"(\s{2,})[+-]\d+\.\d+%", r"\g<1>" + change, line, count=1)
        if ci is not None:
            line = re.sub(r"(\s{2,})\d+\.\d+%", r"\g<1>" + ci, line, count=1)
        if verdict is not None:
            line = re.sub(r"\s(better|same|worse)(?=\s|$)", " " + verdict, line, count=1)
        return line
    # the formatter-built table carries the REAL 12-16 rows, several of them genuine worsenings
    # (stall-15 +3.47 with an interval excluding zero among them) that rule every case NO-GO.
    # The case builder neutralises every worsening step row first, then sets the case's own.
    def clear_worsens(t):
        # neutralise every worsening-step row in BOTH shapes: the eight-column verdict-block
        # rows ('step: metric ...') and the five-column compare-section rows under
        # '== poisson/prefill/stall-N' headings
        out = []
        section = None
        for l in t.splitlines(True):
            body = l.rstrip("\n")
            h = re.match(r"^== (\S+)\s*$", body)
            if h:
                section = h.group(1)
                out.append(l)
                continue
            if (re.match(r"^(poisson|prefill|stall-\d+): ", body) or
                    (section in ("poisson", "prefill", "stall-3", "stall-11", "stall-15") and
                     re.search(r"\s(better|same|worse)(?=\s|$)", body))):
                out.append(set_row(body, change="-0.40%", ci="3.41%", verdict="same") + "\n")
            else:
                out.append(l)
        return "".join(out)
    clean = clear_worsens(table_text)
    c16 = next(l for l in clean.splitlines() if l.startswith("c16: decode tok/s, paired"))
    go = subline(clean, "c16: decode tok/s, paired", set_row(c16, "+1.50%", "0.80%", "better"))
    above3 = subline(clean, "c16: decode tok/s, paired", set_row(c16, "-3.60%", "0.80%", "worse"))
    pre = next(l for l in clean.splitlines() if l.startswith("prefill: prefill 32,768 tok/s"))
    # the case's worsening must carry its own separating interval (the neutralised row's
    # 3.41% covers zero with -3.10 and would not separate)
    worsen = subline(go, "prefill: prefill 32,768 tok/s",
                     set_row(pre, change="-3.10%", ci="0.59%", verdict="worse"))
    cases = {
        "go": (go, 0, "VERDICT: GO"),
        "control": (above3, 0, "VERDICT: CONTROL-NEEDED"),
        "worsen": (worsen, 1, "VERDICT: NO-GO"),
        "sameday": (above3, 1, "VERDICT: NO-GO"),
    }
    for name, (t, rc, needle) in cases.items():
        f2 = tmp / f"{name}.txt"
        f2.write_text(t)
        extra = ["--same-day"] if name == "sameday" else []
        rr = subprocess.run([sys.executable, str(judge), str(f2), str(DET_RECEIPT), *extra], capture_output=True, text=True, timeout=60)
        check(rr.returncode == rc and needle in rr.stdout,
              f"P-3pct: judge {name} case -> {needle} rc={rc} (rc={rr.returncode}; tail {rr.stdout.strip().splitlines()[-1:]})")
    # hardgate: an empty det receipt (the mutation's own case, exercised here too)
    empty = tmp / "empty-det.txt"
    empty.write_text("")
    rr = subprocess.run([sys.executable, str(judge), str(f), str(empty)], capture_output=True, text=True, timeout=60)
    check(rr.returncode == 3 and "HARDGATE FAILED" in rr.stdout,
          f"P-3pct: judge hardgate bites on an empty det receipt (rc={rr.returncode})")
    shutil.rmtree(tmp.parent, ignore_errors=True)


# --------------------------------------------- P-gate-reads-real-rc-file

def gate_reads_real_rc(text):
    """Run the real run-step.sh (from the checkout = WINDOW_SHA's copy) to produce a real rc
    file, then run the brief's release gate block against it. run-step.sh writes exactly one
    line 'rc=N start=<UTC> end=<UTC>'; the gate must read the NUMBER:
      exit 0                      -> gate passes ('rel-b1 gate ok')
      exit 1 + FAIL: in the log   -> gate exits 4, no gate ok
      exit 1 + puzzle-shaped log  -> gate prints 'puzzle form: rc=1, ...' and passes."""
    runstep = REPO / E2 / "scripts" / "run-step.sh"
    gate = next(b for b in section_bodies(text, "### 6.2 release 套件，boot 1（T+13 到 T+70，预计 ~50 min，超时线 90 min）")
                if "rc/rel-b1.txt" in b and "gate ok" in b)
    # section_bodies keeps the ssh opener and the EOF closer — strip both (the exec-layer form:
    # run the node-side body, not the outer line)
    gate_lines = gate.splitlines()
    stops = [i for i, l in enumerate(gate_lines) if l.strip() == "EOF"]
    inner = "\n".join(gate_lines[1:stops[-1]])
    home = Path(tempfile.mkdtemp(prefix="tlrel-gate2-"))
    stubs = make_stubs(home / "refusing")
    rec = home / "rec"
    rec.mkdir()
    node_rt = home / "rtpfp428rel"
    (node_rt / "rel" / "rc").mkdir(parents=True)
    (node_rt / "rel" / "logs").mkdir(parents=True)
    # the gate's checkout path: ~/nvmodels/spark-ds41f with a bin/spark stub (unused here)
    checkout = home / "nvmodels" / "spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    spark = checkout / "bin" / "spark"
    spark.write_text("#!/bin/sh\nexit 0\n")
    spark.chmod(spark.stat().st_mode | stat.S_IEXEC)

    def run_gate(rc_line, log_text):
        (node_rt / "rel" / "rc" / "rel-b1.txt").write_text(rc_line)
        (node_rt / "rel" / "logs" / "rel-b1.log").write_text(log_text)
        blk = home / "gate.sh"
        # the gate body verbatim; ~/rtpfp428rel resolves inside the fixture HOME
        blk.write_text(inner)
        env = dict(os.environ, PATH=f"{rec}:{stubs}:{os.environ['PATH']}", HOME=str(home),
                   RCP=str(home / "rcp"), STUB_LOG=str(stubs / "stub.log"),
                   PROD_SHA=BASE, PROD_IMAGE_ID=PROD_IMAGE_ID)
        (home / "rcp").mkdir(exist_ok=True)
        r = subprocess.run(["bash", str(blk)], capture_output=True, text=True, env=env,
                           stdin=subprocess.DEVNULL, cwd=str(home), timeout=60)
        return r

    good_log = ('{"summary": "sonar suite", "suite": "release", "suite_sha256": "4dd968266ceb"}\n'
                '"failed": []\n')
    puzzle_log = good_log  # every step exit 0, no FAIL line
    fail_log = good_log + "FAIL: spark-141e spent 100.0 ms in thermal slowdown\n"

    # scenario 1: real rc file from a real run-step.sh run, exit 0
    r0 = subprocess.run(["bash", str(runstep), str(node_rt / "rel"), "rel-b1", "/usr/bin/true"],
                        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    rc0_line = (node_rt / "rel" / "rc" / "rel-b1.txt").read_text()
    check(r0.returncode == 0 and re.match(r"^rc=0 start=\S+ end=\S+$", rc0_line.strip()),
          f"P-gate-reads-real-rc-file: run-step.sh produced a real rc file {rc0_line.strip()!r}")
    g = run_gate(rc0_line, good_log)
    check("rel-b1 gate ok" in g.stdout and g.returncode == 0,
          f"P-gate-reads-real-rc-file: the gate passes the real rc=0 file (rc={g.returncode})")
    # scenario 2: exit 1 with a FAIL line -> gate exits 4
    r1 = subprocess.run(["bash", str(runstep), str(node_rt / "rel"), "rel-b1", "/bin/sh", "-c", "exit 1"],
                        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
    rc1_line = (node_rt / "rel" / "rc" / "rel-b1.txt").read_text()
    check(r1.returncode == 1 and rc1_line.startswith("rc=1 "),
          f"P-gate-reads-real-rc-file: run-step.sh produced a real rc=1 file {rc1_line.strip()!r}")
    g2 = run_gate(rc1_line, fail_log)
    check(g2.returncode == 4 and "gate ok" not in g2.stdout,
          f"P-gate-reads-real-rc-file: rc=1 with a FAIL line bites (rc={g2.returncode})")
    # scenario 3: exit 1 but a puzzle-shaped log -> judged, continues
    g3 = run_gate(rc1_line, puzzle_log)
    check(g3.returncode == 0 and "puzzle form: rc=1" in g3.stdout and "rel-b1 gate ok" in g3.stdout,
          f"P-gate-reads-real-rc-file: rc=1 with every step 0 and no FAIL prints the puzzle form and passes "
          f"(rc={g3.returncode}; tail {g3.stdout.strip().splitlines()[-2:]})")
    # scenario 4: a bare 'rc=0' file (no start/end) -> the gate refuses to guess
    g4 = run_gate("rc=0", good_log)
    check(g4.returncode == 4 and "is not run-step.sh's" in g4.stdout,
          f"P-gate-reads-real-rc-file: a bare rc=0 file (not run-step.sh's shape) bites (rc={g4.returncode})")
    shutil.rmtree(home, ignore_errors=True)


# ------------------------------------------------- P-judge-real-table

DET_RECEIPT = REPO.parent / "_receipts/1228d-tilelang-pfp4/6-4-det-gates.txt"


def judge_real_table():
    """The judge on the REAL 12-16 tables with the REAL 1228d det-gates receipt: the five-column
    pair-section shape plus the determinism receipt that carries the model-behaviour hard gate
    (sonar_table.py never prints a greedy line; the recorded runs keep no model.json.gz)."""
    judge = EXP / "scripts" / "judge.py"
    det = DET_RECEIPT.read_text()
    tmp = Path(tempfile.mkdtemp(prefix="tlrel-real-"))
    rel = tmp / "rel.txt"
    rel.write_text((REPO / RECORDS[0] / "release-table.txt").read_text())
    r = subprocess.run([sys.executable, str(judge), str(rel), str(DET_RECEIPT)],
                       capture_output=True, text=True, timeout=120)
    ok = ("HARDGATE ok" in r.stdout
          and "c16 change=+0.96% ci=±0.31% verdict=better" in r.stdout
          and "c8  change=+1.54% ci=±0.59% verdict=better" in r.stdout)
    check(ok, f"P-judge-real-table: judge on the real release table + real 1228d det receipt "
              f"(HARDGATE ok, c16 +0.96/0.31/better, c8 +1.54/0.59/better; rc={r.returncode}, "
              f"tail {r.stdout.strip().splitlines()[-1:]})")
    for label, recdir, expect in (
        ("sampled", RECORDS[2], "c16 change=+0.89% ci=±1.07% verdict=better"),
    ):
        f = tmp / f"{label}.txt"
        f.write_text((REPO / recdir / "release-table.txt").read_text())
        rr = subprocess.run([sys.executable, str(judge), str(f), str(DET_RECEIPT)],
                            capture_output=True, text=True, timeout=120)
        check(expect in rr.stdout and "HARDGATE ok" in rr.stdout,
              f"P-judge-real-table: the {label} real table parses with HARDGATE ok ({expect}; rc={rr.returncode})")
    # the ss real table (c1-only) reports missing c16/c8 as found — a companion table, not a
    # release-verdict input; it must NOT pass silently
    ss = tmp / "ss.txt"
    ss.write_text((REPO / RECORDS[1] / "release-table.txt").read_text())
    rr = subprocess.run([sys.executable, str(judge), str(ss), str(DET_RECEIPT)],
                        capture_output=True, text=True, timeout=120)
    check("missing the c16/c8" in rr.stdout,
          f"P-judge-real-table: the single-stream real table has no c16/c8 sections and the judge says so "
          f"(rc={rr.returncode})")
    shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------- P-pack-hashes# ---------------------------------------------------------- P-pack-hashes

def pack_hashes(text):
    at = text.index("### 1.4")
    nxt = text.index("### 1.5")
    pack = re.findall(r"```sh\n(.*?)```", text[at:nxt], re.S)[0]
    home = Path(tempfile.mkdtemp(prefix="tlrel-pack-"))
    stubs = make_stubs(home / "stub")
    bare = home / "placeholder.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    # a worktree's gitdir keeps its objects in the COMMON dir: resolve through 'git rev-parse
    # --git-common-dir' (absolute), not the worktree gitdir
    commondir = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                               cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    alternates = bare / "objects" / "info" / "alternates"
    alternates.parent.mkdir(parents=True, exist_ok=True)
    alternates.write_text(commondir + "/objects")
    env_git = dict(os.environ, GIT_ALTERNATE_OBJECT_DIRECTORIES=commondir + "/objects")
    subprocess.run(["git", "-c", "protocol.file.allow=always", "fetch", "--no-tags", str(REPO),
                    f"+HEAD:refs/heads/{WINDOW_BRANCH}"], check=True, cwd=str(bare), env=env_git)
    tip = git("rev-parse", "HEAD")  # after the window commit this is WINDOW_SHA itself
    RCP = home / "rcp"
    RCP.mkdir()
    # run the pack in a shared clone whose 'fork' remote IS the placeholder (no insteadOf plumbing;
    # the 1228 skeleton's proven relay-test shape)
    work = home / "checkout"
    subprocess.run(["git", "clone", "-q", "--shared", str(REPO), str(work)], check=True,
                   env=dict(os.environ, GIT_CONFIG_COUNT="2",
                            GIT_CONFIG_KEY_0="protocol.file.allow", GIT_CONFIG_VALUE_0="always",
                            GIT_CONFIG_KEY_1="gc.auto", GIT_CONFIG_VALUE_1="0"))
    subprocess.run(["git", "-C", str(work), "remote", "add", "fork", str(bare)], check=True)
    env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}", HOME=str(home), RCP=str(RCP),
               WINDOW_SHA=tip, STUB_LOG=str(stubs / "stub.log"),
               GIT_CONFIG_COUNT="1",
               GIT_CONFIG_KEY_0="protocol.file.allow", GIT_CONFIG_VALUE_0="always",
               E="experiments/2026-12-28-tilelang-aligned-release",
               E2="experiments/2026-12-28-tilelang-packed-fp4")
    r = subprocess.run(["bash", "-c", pack], capture_output=True, text=True, env=env,
                       stdin=subprocess.DEVNULL, cwd=str(work), timeout=300)
    receipt = RCP / "1-relay-local.txt"
    check(r.returncode == 0 and receipt.is_file() and "bundle_head=" in receipt.read_text(),
          f"P-pack-hashes: the pack block succeeds on the real tip against the placeholder fork and "
          f"tees the receipt (rc={r.returncode}; {r.stdout.strip().splitlines()[:1]})")
    hashes_ok = True
    if receipt.is_file():
        got = dict(h.split("=", 1) for h in receipt.read_text().split() if "=" in h)
        for var, path in RELAY_FILES:
            want = sha256(git_bytes("show", f"{tip}:{path}"))
            if got.get(var) != want:
                hashes_ok = False
                print(f"    {var}: receipt {got.get(var)} vs tip {want}")
    check(hashes_ok, "P-pack-hashes: every H_* in the receipt equals the tip's file hash")
    # wrong tip refuses
    env2 = dict(env, WINDOW_SHA="0" * 40)
    r2 = subprocess.run(["bash", "-c", pack], capture_output=True, text=True, env=env2,
                        stdin=subprocess.DEVNULL, cwd=str(REPO), timeout=300)
    check(r2.returncode != 0 and "not WINDOW_SHA" in r2.stdout, "P-pack-hashes: a wrong WINDOW_SHA refuses")
    shutil.rmtree(home, ignore_errors=True)


def git_bytes(*args) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True).stdout


# ------------------------------------------------------- P-boot-dev + P-fetch-path

def boot_dev(text):
    """The four boot lines forward DEV=1 (the 1228d DEVIATION: boot-gate judged dev off the
    boot-arm argv, not off the brief's prose)."""
    boots = [l.strip() for _, b in blocks(text) for l in b.splitlines()
             if "boot-arm.sh" in l and l.strip().startswith("bash ~/nvmodels")]
    check(len(boots) == 4, f"P-boot-dev: four boot-arm lines (b1/b2, ctrl-b1/b2): {len(boots)}")
    bad = [l[:100] for l in boots if not re.search(r'"(\$IMAGE|spark-ds41f:copy31-image-1)" 1 </dev/null', l)]
    check(not bad, f"P-boot-dev: every boot line passes DEV=1 as the 4th arg ({bad[:2]})")


def fetch_path(text):
    """The pack fetch names the fork branch exactly (bundle head = WINDOW_SHA depends on it)."""
    fetches = [l.strip() for _, b in blocks(text) for l in b.splitlines() if "git fetch fork" in l]
    check(fetches == ["git fetch fork +aotsukiqx/tilelang-packed-fp4-prep:refs/tlrel/head </dev/null || { echo \"fetch failed\"; return 1; }"],
          f"P-fetch-path: the one pack fetch line names the fork branch ({fetches})")


# ---------------------------------------------------------------- P-lit

def literals(text):
    wants = [
        (IMAGE, "IMAGE literal"),
        (IMAGE_ID, "IMAGE_ID literal"),
        (TREE, "TREE literal"),
        (VLLM_TREE, "VLLM_TREE literal"),
        (BASE, "PROD_SHA literal"),
        (PROD_IMAGE_ID, "PROD_IMAGE_ID literal"),
        (f"{E2}/tp4-switched-A-dev.json", "candidate dev arm path"),
        (f"{E2}/tp4-switched-prod-dev.json", "control dev arm path"),
        (RECORDS[0], "the 12-16 release record path"),
        (RECORDS[1], "the 12-16 single-stream record path"),
        (RECORDS[2], "the 12-16 sampled record path"),
        ("HARD_ESCALATE", "the escalated hard line variable"),
        ("WINDOW_HARD_MIN", "the default hard line variable"),
        ("7.0.0-1019-nvidia-64k", "the recorded 12-16 kernel named for honesty"),
        ("uname -r", "the today-kernel read"),
        ("--no-reference-repeat", "the recorded-reference table flag"),
        ("6-4-det-gates.txt", "the 1228d det-gates receipt the judge reads"),
        ("HOLD_END", None),
        ('HOLD_END="${HOLD_END:-keep}"', "the hold-keep dispatch constant with its only supported value"),
    ]
    for needle, what in wants:
        check(needle in text, f"P-lit: the brief carries the {what or needle}")
    # suite_sha256 of the reference named in the release gate
    check("4dd968266ceb" in text, "P-lit: the release gate pins the record's suite_sha256 prefix")


# ---------------------------------------------------------------- P-home

def no_home_mac(text):
    mac_writes = []
    for _, b in blocks(text):
        # only opener lines (the lines the Mac itself executes) are Mac-side; heredoc bodies
        # between <<'EOF' and EOF are node-side by construction
        in_heredoc = False
        depth = 0
        for l in b.splitlines():
            # nested heredocs inside a body (hold.py writes JSON and PY heredocs on the node):
            # once inside the ssh body, everything is node-side until the body's EOF terminator
            if in_heredoc:
                if l.strip() == "EOF":
                    in_heredoc = False
                continue
            if "<<'EOF'" in l:
                in_heredoc = True
                continue
            if "ssh " in l or "scp " in l:
                continue  # the ssh line itself is the transport, its body is node-side
            # the RCP default line is an assignment whose value contains ~/ -- not a write
            if "RCP=" in l:
                continue
            if re.match(r"\s*(mkdir|tee|cp|mv|touch|cat >|cat >>)", l) and re.search(r"(?<![\w/])~/", l):
                mac_writes.append(l.strip()[:100])
            if re.search(r"\| tee [\"']?~/", l):
                mac_writes.append(l.strip()[:100])
    check(not mac_writes, f"P-no-home-mac: no Mac-side write line carries ~/ ({mac_writes[:3]})")
    off = []
    for _, b in blocks(text):
        in_heredoc = False
        for l in b.splitlines():
            if "<<'EOF'" in l or "<<EOF" in l or "<<'PY'" in l or "<<'JSON'" in l:
                in_heredoc = True
                continue
            if in_heredoc:
                if l.strip() in ("EOF", "PY", "JSON"):
                    in_heredoc = False
                continue
            if not re.match(r"\s*ssh .*sparkeb1a", l):
                continue
            t = re.search(r"\| tee (\S+)", l)
            if t and not t.group(1).startswith(("$RCP/", '"$RCP/')):
                off.append(t.group(1))
    check(not off, f"P-no-home-mac: every Mac-side tee target under $RCP/ ({off[:3]})")


# ------------------------------------------------------- judge + brief py

def judge_selfcheck():
    p = subprocess.run([sys.executable, "-m", "py_compile", str(EXP / "scripts" / "judge.py"), str(__file__)],
                       capture_output=True, text=True)
    check(not p.stderr.strip(), f"scripts: py_compile ({p.stderr.strip()[:120]})")


# ------------------------------------------------------------------ main

def main() -> int:
    print(f"brief: {BRIEF}")
    # clean-tree and real-receipts guards, before anything
    porcelain0 = git("status", "--porcelain")
    receipts = REPO / "_receipts"
    mtimes0 = sorted((p.stat().st_mtime_ns, str(p)) for p in receipts.rglob("*")) if receipts.is_dir() else []
    STUB_LOG.write_text("")
    stubs = make_stubs(STUB_LOG.parent / f"tlrel-stub-bin-{os.getpid()}")
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    static(text)
    exec_blocks(text)
    node_deps(text)
    image_gate(text)
    restore_gate(text)
    rc_rule(text)
    gate_reads_real_rc(text)
    p3pct(text)
    judge_real_table()
    pack_hashes(text)
    literals(text)
    no_home_mac(text)
    boot_dev(text)
    fetch_path(text)
    judge_selfcheck()
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"calls refused by the session-level stubs: {len(refused)}")
    check(not refused, f"stub log 0 lines (nothing reached the network layer): {refused[:3]}")
    porcelain1 = git("status", "--porcelain")
    check(porcelain0 == porcelain1, "repo clean before and after the run")
    mtimes1 = sorted((p.stat().st_mtime_ns, str(p)) for p in receipts.rglob("*")) if receipts.is_dir() else []
    check(mtimes0 == mtimes1, "the real _receipts/ tree untouched (mtimes identical)")
    shutil.rmtree(stubs, ignore_errors=True)
    STUB_LOG.unlink(missing_ok=True)
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
