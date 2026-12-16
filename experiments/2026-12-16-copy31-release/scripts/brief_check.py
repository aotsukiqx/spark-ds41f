#!/usr/bin/env python3
"""Offline check of experiments/2026-12-16-copy31-release/window-brief.md: nothing here reaches a node.

  experiments/2026-12-16-copy31-release/scripts/brief_check.py [BRIEF]

1. Static: every ```sh block and every ``<<'EOF'`` heredoc body passes ``bash -n``; every ``PY`` heredoc compiles; no
   extracted body keeps its ``ssh ... 'bash -s'`` opener; every stdin-reading command line ends with ``</dev/null``; the
   six determinism commands appear verbatim, twice, with the three r6g flags on both token_determinism_text.py lines
   and on no sonar_determinism.py line; sudo command lines are listed and must be 0; the ``--apply`` lines are each one
   of the three the brief means; every receipt the brief tees to is named in section 12 (a tee on an opener line is a
   local receipt, one inside a body is the head's); no ``HOLD_END`` variable (the owner fixed ``remove``).
2. Reused blocks: each block the brief says it takes from the sealed candidate brief equals that block byte for byte
   after the named substitutions (the receipt directory, the bundle and ref names, the texts this window changes);
   the substitutions are pinned here as literal pairs.
3. The stop gate's body runs with HOME redirected and fake docker, curl and bin/spark: metrics unreachable, one metric
   line missing and non-zero in-flight all exit non-zero without the stop; only a drain to zero stops; production
   already stopped prints and exits 0.
4. The new boot-arm.sh + boot-gate.sh run with a fake ssh, docker and bin/spark: the production shape (dev 0) and the
   dev arm (dev 1) pass with reused Engram; the 12-15 repack direction (8 x reused=False, written), one reused=False
   line, one written_bytes>0 line, another model path, another image tag, two image ids, another profile label, a dev
   line where none is expected, no dev line where one is expected, six switch lines, no switch line, a container not
   running, a failed start and a missing boot file each exit with their code and no "boot gate ok".
5. The relay: pack_window_commit creates /tmp/copy31-release.bundle before the stop and starts no ssh, scp, sftp or
   rsync command; the 3.1 block's only outward command is the one scp line. Both functions run against a placeholder
   fork (a local bare repository whose objects come from this checkout through alternates; no GitHub): the pack
   succeeds for the window tip when its ten literals equal sha256 of the files at the tip, refuses a wrong tip, a
   missing remote, a tip outside b0bb73b21119 and a commit without one file; relay_bundle sends once.
6. The gates on real-format lines and in simulation: det_record.py on the 12-15 receipts (12 of 12; 6 of 6 with
   --one; one hash digit changed rc 1; a file missing rc 2); the 5.3 body with a stand-in python3 passes on
   det-compare rc 0 whatever det-record returns and exits 3 on det-compare rc 1; ref_gate.py on the records in this
   repository (1214 reference -> copy31 record PASS; the reverse FAIL; a missing record rc 2) and its verdicts on a
   table of changes through arm_gate.py's bands; the brief's band table carries arm_gate.py's numbers; the 5.5 body
   passes on rc 0 and exits with rc 1 or 3 otherwise.
7. The close-out and the switch: the hold block stops hold.py before it removes ~/spark-hold.json, behind a guard;
   the four-node verification (``switch verify ok``) stands exactly once, after the final production-shape boot and
   before the hold block; the timetable rows chain, each row's minutes equal its span, every step heading is in the
   table, the last row ends at the stated total, the hard line agrees between section 11 and the 0.1 block, and every
   row names a measured or an estimated source.
8. Facts: the sealed candidate directory's brief and scripts, the two patches, their series, config/release-tests.json,
   det_compare.py and the 1214 receipts' record are byte-identical to site/on-main; the release's frozen recipe
   differs from the 1214 recipe in exactly the agreed places; the dev arm extends config/cluster.json at the site
   shape and sets VLLM_SERVER_DEV_MODE only, and (with the site's node map) renders against the production shape by
   exactly {'--env': 1, 'VLLM_SERVER_DEV_MODE=1': 1}; the release arm extends the frozen recipe and renders like
   the production shape; both pass the doctor.
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[2]
NAME = "2026-12-16-copy31-release"
E = f"experiments/{NAME}"
SEALED_E = "experiments/2026-12-16-copy31-image"
MAIN = "4f3a148a43c6da9e960082f4d6945af03bb871e4"  # site/on-main: the merge of PR #22
CANONICAL = [
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 scripts/sonar_determinism.py --no-logprobs $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide $URL",
    "python3 experiments/2026-10-12-r6g/token_determinism_text.py --tokens 192 --long-lines 700 --wide --no-logprobs $URL",
]
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/)")
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
SCP_LINE = ("  scp /tmp/copy31-release.bundle sparkeb1a:/tmp/copy31-release.bundle </dev/null "
            '|| { echo "scp of the bundle failed"; return 1; }')
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
BUNDLE = "/tmp/copy31-release.bundle"
BASE = "b0bb73b21119ebb6b238ba7aa4b964c24150ba03"
WINDOW_BRANCH = "aotsukiqx/ds1214-release-1214-copy31"
PACK_HEADING = "### 1.4 本机：取窗口提交、打 bundle（停产之前做）"
RELAY_HEADING = "### 3.1 本机到头节点"
STOP_HEADING = "### 2.3 在途门，然后停产"
DET_GATE_HEADING = "### 5.3 确定性硬门与记录项"
REF_GATE_HEADING = "### 5.5 吞吐门"
HASHED = {"H_BOOT": f"{E}/scripts/boot-arm.sh", "H_GATE": f"{E}/scripts/boot-gate.sh", "H_REFGATE": f"{E}/scripts/ref_gate.py",
          "H_DEV": f"{E}/tp4-switched-dev.json", "H_CFG": "config/cluster.json",
          "H_RECIPE": "releases/spark-ds41f-1214-copy31/cluster.json", "H_LOCK": "releases/spark-ds41f-1214-copy31/upstreams.lock.json",
          "H_DET": f"{SEALED_E}/scripts/det_record.py", "H_CMP": "experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py",
          "H_ARMGATE": f"{SEALED_E}/scripts/arm_gate.py"}
STUBS = ("ssh", "scp", "sftp", "rsync")
EXPECTED_TREE = "a3fc638f0867c49f88a97484b66815d8f4b75126"
IMAGE_ID = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
SWITCHES = {"SPARK_DS41F_C1_CONCAVE_COPY": "1", "SPARK_DS41F_COPY_INITIAL_DRAFTS": "8", "SPARK_DS41F_COPY_MAX_DRAFTS": "31",
            "SPARK_DS41F_COPY_MIN_MATCH": "16", "SPARK_DS41F_MARGINAL_TAU": "1", "SPARK_DS41F_MARGINAL_TAU_CAP": "0.25",
            "SPARK_DS41F_UNCLAMP_DEAD_ROWS_TAU": "1"}
APPLY_LINES = {
    "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config \"$ACTIVE\" cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "./bin/spark --cluster-config config/cluster.json cluster start --replace --apply </dev/null; echo \"restore start rc=$?\"",
}
# The sealed candidate brief's blocks this brief reuses, and the only substitutions each one carries.
DIR = ("rt1216ci", "rt1216sw")
BUNDLE_TOKENS = (("copy31-image.bundle", "copy31-release.bundle"),)
REF_TOKENS = (("refs/copy31-image/", "refs/copy31-release/"), ("site/copy31-image", "site/copy31-release"))
HOLD_WINDOW = ("Production is stopped for the copy31 candidate image window (item 101: image build, release tests, three "
               "arms on the 1214 weights); the holder restores production before closing.",
               "Production is stopped for the switch to the release spark-ds41f-1214-copy31 (item 101: the copy31 image "
               "with its seven switches on, the 1214 weights); the holder restores production before closing.")
HOLD_NOTE = (f"{SEALED_E}/window-brief.md; owner opened the window", f"{E}/window-brief.md; owner opened the window")
IMAGE_LABELS_LINE = ('[ "$N" = 4 ] && [ "$(printf \'%s\\n\' "$ID" | wc -l | tr -d \' \')" = 1 ] && echo "image labels gate ok" || '
                     '{ echo "ABORT: image spark-ds41f:copy31-image-1 is not the same build with tree a3fc638f0867 on all four nodes"; exit 3; }')
IMAGE_ID_LINE = ('[ "$ID" = ' + IMAGE_ID + ' ] && echo "image id gate ok" || { echo "ABORT: image id $ID is not the qualified build '
                 + IMAGE_ID + '"; exit 4; }')
DEV_TAIL_OLD = " dev=\\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=')\\\"\" </dev/null"
DEV_TAIL_NEW = (" dev=\\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=') "
                "switch=\\$(docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -cE '^SPARK_DS41F_(COPY_|C1_CONCAVE|UNCLAMP_DEAD|MARGINAL_TAU)')\\\"\" </dev/null")
REUSED = [  # (sealed heading, sealed block index, new heading, new block index, substitutions)
    ("### 1.1 本机：开始时刻", 0, "### 1.1 本机：开始时刻", 0, [DIR]),
    ("### 1.2 四个别名各打到哪个主机", 0, "### 1.2 四个别名各打到哪个主机", 0, [DIR]),
    ("### 1.3 头节点上的只读预检", 0, "### 1.3 头节点上的只读预检", 0, [DIR]),
    ("### 1.3b 记下生产提交", 0, "### 1.3b 记下生产提交", 0, [DIR]),
    ("### 2.1 自愈", 0, "### 2.1 自愈", 0, [DIR]),
    ("### 2.2 写 hold 与心跳", 0, "### 2.2 写 hold 与心跳", 0, [DIR, HOLD_WINDOW, HOLD_NOTE]),
    ("### 2.3 在途门，然后停产", 0, "### 2.3 在途门，然后停产", 0, [DIR]),
    ("### 3.1 本机到头节点", 0, "### 3.1 本机到头节点", 0, list(BUNDLE_TOKENS)),
    ("### 3.2 头节点分发、四节点检出", 0, "### 3.2 头节点分发、四节点检出", 0, [DIR, *BUNDLE_TOKENS, *REF_TOKENS,
        ("H_LOCK=$H_LOCK H_ARM0=$H_ARM0 H_ARM1=$H_ARM1", "H_CFG=$H_CFG H_LOCK=$H_LOCK H_DEV=$H_DEV"),
        ("lock \\$(sha256sum experiments/2026-12-16-copy31-image/upstreams.lock.json | cut -c1-64) arm0 "
         "\\$(sha256sum experiments/2026-12-16-copy31-image/tp4-switched-arm0-dev.json | cut -c1-64) arm1 "
         "\\$(sha256sum experiments/2026-12-16-copy31-image/tp4-switched-arm1-dev.json | cut -c1-64)",
         "cfg \\$(sha256sum config/cluster.json | cut -c1-64) lock "
         "\\$(sha256sum releases/spark-ds41f-1214-copy31/upstreams.lock.json | cut -c1-64) dev "
         f"\\$(sha256sum {E}/tp4-switched-dev.json | cut -c1-64)")]),
    ("### 4.4 镜像门", 0, "## 4. 镜像门", 0, [DIR, (IMAGE_LABELS_LINE, IMAGE_LABELS_LINE + "\n" + IMAGE_ID_LINE)]),
    ("## 7. 恢复生产", 0, "## 8. 恢复当前生产", 0, [DIR, *REF_TOKENS]),
    ("## 7. 恢复生产", 1, "## 8. 恢复当前生产", 1, [DIR]),
    ("## 7. 恢复生产", 1, "### 6.2 四节点核对", 0, [DIR, ("7-verify.txt", "6-2-verify.txt"), ("verify-nodes.txt", "switch-nodes.txt"),
        ("restore-engram.txt", "switch-engram.txt"), (DEV_TAIL_OLD, DEV_TAIL_NEW),
        ('ssh sparkeb1a "PROD_SHA=$PROD_SHA bash -s"', 'ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s"'),
        ('need "$n HEAD" "$(f sha)" "$PROD_SHA"', 'need "$n HEAD" "$(f sha)" "$WINDOW_SHA"'),
        ('need "$n image tag" "$(f image)" spark-ds41f:1201', 'need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1'),
        ('need "$n image id" "$(f id)" sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f',
         'need "$n image id" "$(f id)" ' + IMAGE_ID + '\n  need "$n switch lines" "$(f switch)" 7'),
        ('echo "restore verify ok"', 'echo "switch verify ok"')]),
]
TOTAL, HARD = 125, 200
FAILED = []
STUB_LOG = Path(tempfile.gettempdir()) / f"c31r-stubs-{os.getpid()}"


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILED.append(what)


def git(*args: str, cwd=None, check_rc: bool = True):
    result = subprocess.run(["git", *args], cwd=cwd or REPO, capture_output=True, text=True, check=False, stdin=subprocess.DEVNULL)
    if check_rc and result.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()[:200]}")
    return result


def git_bytes(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def blocks(text: str) -> list:
    return re.findall(r"```sh\n(.*?)\n```", text, re.S)


def section_block(text: str, heading: str, index: int = 0):
    start = text.find(heading)
    if start < 0:
        return None
    rest = text[start + len(heading):]
    following = re.search(r"^#{1,3} ", rest, re.M)
    found = re.findall(r"```sh\n(.*?)\n```", rest[:following.start()] if following else rest, re.S)
    return found[index] if len(found) > index else None


def make_stubs(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name in STUBS:
        path = directory / name
        path.write_text(f'#!/bin/sh\necho "{name} $*" >> {STUB_LOG}\necho "{name} REFUSED: $*" >&2\nexit 97\n')
        path.chmod(0o755)
    return directory


def substitute(source: str, pairs: list) -> str:
    for old, new in pairs:
        source = source.replace(old, new)
    return source


# ---------------------------------------------------------------- 1 and 2: static, reused blocks
def static(text: str):
    all_blocks = blocks(text)
    print(f"{len(all_blocks)} sh blocks")
    bodies, lines = [], []
    for index, block in enumerate(all_blocks, 1):
        lines += block.splitlines()
        error = subprocess.run(["bash", "-n"], input=block + "\n", text=True, capture_output=True).stderr.strip()
        check(not error, f"block {index}: bash -n" + (f": {error}" if error else ""))
        for match in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            body = match.group(1)
            bodies.append(body)
            error = subprocess.run(["bash", "-n"], input=body + "\n", text=True, capture_output=True).stderr.strip()
            check(not error, f"block {index}: heredoc body bash -n" + (f": {error}" if error else ""))
            check(not re.search(r"^ssh .*bash -s", body, re.M), f"block {index}: the body keeps no opener line")
            for inner in re.finditer(r"<<'PY'\n(.*?)\nPY\n", body + "\n", re.S):
                error = subprocess.run([sys.executable, "-c", "import sys; compile(sys.stdin.read(), 'heredoc', 'exec')"],
                                       input=inner.group(1) + "\n", text=True, capture_output=True).stderr.strip()
                check(not error, f"block {index}: the PY heredoc compiles" + (f": {error}" if error else ""))
    readers = [line for line in lines if STDIN_READERS.search(line) and not line.lstrip().startswith("#") and "<<'" not in line]
    naked = [line for line in readers if "</dev/null" not in line]
    check(bool(readers) and not naked, f"{len(readers)} stdin-reading command lines, all with </dev/null"
          + (f"; naked: {naked}" if naked else ""))
    found = [re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) for line in lines
             if re.sub(r"\s*> \S+ </dev/null\s*$", "", line.strip()) in CANONICAL]
    check(found == CANONICAL * 2, "the six determinism commands appear verbatim, twice, in order: " + str(
        [CANONICAL.index(c) for c in found]))
    r6g_flags = "--tokens 192 --long-lines 700 --wide"
    r6g = [line for line in lines if "token_determinism_text.py" in line and line.strip().startswith("python3")]
    sonar_det = [line for line in lines if "sonar_determinism.py" in line and line.strip().startswith("python3")]
    check(len(r6g) == 4 and all(r6g_flags in line for line in r6g) and len(sonar_det) == 8
          and not any(flag in line for line in sonar_det for flag in ("--tokens", "--long-lines", "--wide")),
          "four token_determinism_text.py lines carry --tokens 192 --long-lines 700 --wide; the eight sonar_determinism.py lines carry none of them")
    flags = "--compare none --allow-mismatch --cool-below 60 --cool-timeout 900"
    suite = [line for line in lines if "bench --suite" in line]
    kinds = sorted(re.search(r"--suite (\S+)", line).group(1) for line in suite)
    check(kinds == ["release-eb1a", "sampled", "single-stream"] and all(flags in line for line in suite),
          f"suite commands: one release-eb1a, one single-stream, one sampled, all with {flags}")
    outputs = [(re.search(r"--suite (\S+)", line).group(1), re.search(r"--output (\S+)", line).group(1), re.search(r"--label (\S+)", line).group(1))
               for line in suite]
    check(all(out == f"~/rt1216sw/suites/{name}/{label}" for name, out, label in outputs)
          and [(name, label) for name, _, label in outputs] == [("release-eb1a", "copy31-b1"), ("single-stream", "copy31"), ("sampled", "copy31")],
          "each bench writes under ~/rt1216sw/suites/<suite>/<label>, the run directory named after the suite (the receipts and the record steps read it there): "
          + str([(name, label) for name, _, label in outputs]))
    sudo = [line.strip() for line in lines if re.search(r"(^|[;&|]\s*)sudo\b", line) and not line.lstrip().startswith("#")]
    check(not sudo, "sudo command lines in the sh blocks: 0" + (f"; found: {sudo}" if sudo else ""))
    unquote = lambda line: re.sub(r'"[^"]*"', '""', line.strip())
    applies = [line for line in lines if "--apply" in unquote(line)]
    allowed = {unquote(line) for line in APPLY_LINES}
    strangers = [line for line in applies if unquote(line) not in allowed]
    check(not strangers and len(applies) == 3, f"{len(applies)} --apply lines, each one of the three the brief means"
          + (f"; others: {strangers}" if strangers else ""))
    check("HOLD_END" not in text, "no HOLD_END variable: the owner fixed the hold's end as remove")
    local_tees, inside = set(), set()
    for block in all_blocks:
        local_tees |= set(re.findall(r"<<'EOF'[^\n]*tee ~/rt1216sw/([0-9a-z-]+)\.txt", block))
        local_part = re.sub(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", lambda m: "\n" * m.group(1).count("\n"), block + "\n", flags=re.S)
        local_tees |= set(re.findall(r"tee ~/rt1216sw/([0-9a-z-]+)\.txt", local_part))
        for body in re.finditer(r"<<'EOF'[^\n]*\n(.*?)\nEOF\n", block + "\n", re.S):
            inside |= set(re.findall(r"tee ~/rt1216sw/([0-9a-z-]+)\.txt", body.group(1)))
    section12 = text[text.find("## 12. 回执落盘"):]
    local_list = set(re.findall(r"`([0-9a-z-]+)`", section12.split("- 头节点")[0]))
    head_list = set(re.findall(r"([0-9a-z-]+)\.txt", section12.split("- 头节点")[1])) if "- 头节点" in section12 else set()
    missing_local = sorted(t for t in local_tees if t not in local_list)
    missing_head = sorted(t for t in inside if t not in head_list and t not in local_list)
    check(not missing_local and not missing_head,
          f"{len(local_tees)} local receipts teed to, each named in section 12's local list; {len(inside)} head-side receipts, each named there"
          + (f"; local not named: {missing_local}" if missing_local else "") + (f"; head not named: {missing_head}" if missing_head else ""))
    for needle in ("--agent omp --model zhipu-coding-plan/glm-5.4 --effort high", "reused_true=8`、`written_zero=8`、`written_positive=0`、`reused_false=0`",
                   "先停心跳进程 `hold.py`，再删 `~/spark-hold.json`", "这一步不省", "`det_record.py`", "`2567aa0de3e2`", "`12c78acb1858`",
                   "不等于不停机、不恢复", "release-table-vs-4096"):
        if needle == "release-table-vs-4096":
            continue
        check(needle in text, f"the brief carries: {needle}")
    sealed_text = (REPO / SEALED_E / "window-brief.md").read_text()
    for sealed_heading, sealed_index, heading, index, pairs in REUSED:
        old = section_block(sealed_text, sealed_heading, sealed_index)
        new = section_block(text, heading, index)
        same = old is not None and new is not None and substitute(old, pairs) == new
        check(same, f"reused block '{heading}' equals the sealed '{sealed_heading}' block {sealed_index} after its {len(pairs)} pinned substitutions")
        if not same and old is not None and new is not None:
            expected = substitute(old, pairs).splitlines()
            got = new.splitlines()
            for n, (a, b) in enumerate(zip(expected, got), 1):
                if a != b:
                    print(f"    first differing line {n}:\n      expected: {a[:200]}\n      got:      {b[:200]}")
                    break
    return bodies


# ---------------------------------------------------------------- 3: the stop gate
def simulate_stop(body: str):
    sim = Path(tempfile.mkdtemp(prefix="c31r-stop-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "nvmodels/spark-ds41f/bin").mkdir(parents=True)
    bin_dir.mkdir()
    calls = sim / "spark-calls.log"
    ssh_log = sim / "ssh-attempts.log"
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
    (home / "nvmodels/spark-ds41f/bin/spark").write_text(f'#!/bin/sh\necho "$*" >> {calls}\necho "live: running: 4 nodes (fake)"\nexit 0\n')
    (sim / "env.sh").write_text('sleep() { CURL_POLL=$((CURL_POLL + 1)); export CURL_POLL; }\n')
    for name in ("ssh", "docker", "nvidia-smi", "curl"):
        (bin_dir / name).chmod(0o755)
    (home / "nvmodels/spark-ds41f/bin/spark").chmod(0o755)
    cases = [("metrics unreachable", "down", "true", 2, 0, 12, "unknown"), ("one metric line missing", "partial", "true", 2, 0, 12, "unknown"),
             ("in flight 3", "busy", "true", 2, 0, 12, "3"), ("drained to 0", "zero", "true", 255, 1, 1, "0"),
             ("drains after three busy polls", "busy,busy,busy,zero", "true", 255, 1, 4, "0"),
             ("production already stopped", "zero", "false", 0, 0, 0, None)]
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
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 4: boot-arm.sh and boot-gate.sh
def simulate_boot():
    sim = Path(tempfile.mkdtemp(prefix="c31r-boot-"))
    home, bin_dir = sim / "home", sim / "bin"
    checkout = home / "nvmodels/spark-ds41f"
    (checkout / "bin").mkdir(parents=True)
    (checkout / f"experiments/{NAME}/scripts").mkdir(parents=True)
    bin_dir.mkdir()
    for name in ("boot-arm.sh", "boot-gate.sh"):
        shutil.copyfile(EXP / "scripts" / name, checkout / f"experiments/{NAME}/scripts" / name)
    (checkout / "bin/spark").write_text('#!/bin/sh\necho "live: running: 4 nodes (fake)"\nexit "${SIM_START_RC:-0}"\n')
    (checkout / "bin/spark").chmod(0o755)
    (bin_dir / "ssh").write_text(r'''#!/bin/sh
[ "$1" = "-n" ] && shift
node=$1; shift
case "$*" in
  *docker\ inspect*) ;;
  *) echo "hostname-stub"; exit 0;;
esac
img="${SIM_IMAGE:-spark-ds41f:copy31-image-1}"; id="${SIM_ID:-sha256:1111111111111111111111111111111111111111111111111111111111111111}"
[ "$node" = spark-2fe7 ] && id="${SIM_LAST_ID:-$id}"
cmd="${SIM_CMD:-/hub/DeepSeek-V4.1-Flash-1214}"; [ "$node" = spark-2fe7 ] && cmd="${SIM_LAST_CMD:-$cmd}"
echo "created 2026-12-16T00:00:00.000000000Z running ${SIM_RUNNING:-true} image $img id $id profile ${SIM_PROFILE:-ARM}"
echo "$cmd"
dev="${SIM_DEV:-0}"; [ "$node" = spark-2fe7 ] && dev="${SIM_LAST_DEV:-$dev}"; echo "dev_mode_lines=$dev"
echo "switch_lines=${SIM_SWITCH:-7}"
if [ "${SIM_REPACK:-0}" = 1 ]; then
  i=0; while [ $i -lt 2 ]; do echo "Engram packed rows layer$i reused=False written_bytes=26214809600 pack_s=20.1"; i=$((i + 1)); done
  exit 0
fi
if [ "$node" = spark-2fe7 ]; then rt="${SIM_LAST_RT:-8}"; wf="${SIM_LAST_WF:-0}"; else rt=8; wf=0; fi
i=0; while [ $i -lt 2 ]; do echo "Engram packed rows layer$i reused=True written_bytes=0 pack_s=0.1"; i=$((i + 1)); done
if [ "$rt" = 9 ]; then echo "Engram packed rows layerX reused=False written_bytes=1234 pack_s=9.9"; fi
if [ "$wf" = 1 ]; then echo "Engram packed rows layerY reused=True written_bytes=4096 pack_s=0.2"; fi
''')
    (bin_dir / "ssh").chmod(0o755)
    arm = "config/cluster.json"
    base = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", SIM_PROFILE=arm)
    cases = [
        ("production shape: dev 0, seven switch lines, reused Engram", {}, "0", 0, True),
        ("dev arm: dev 1 on every node, seven switch lines", {"SIM_DEV": "1"}, "1", 0, True),
        ("the 12-15 repack direction: eight reused=False lines, written", {"SIM_REPACK": "1"}, "0", 3, False),
        ("one rank wrote its rows again (reused=False)", {"SIM_LAST_RT": "9"}, "0", 3, False),
        ("one rank reused but wrote bytes", {"SIM_LAST_WF": "1"}, "0", 3, False),
        ("a node names another model path", {"SIM_LAST_CMD": "/hub/DeepSeek-V4.1-Flash-1017"}, "0", 4, False),
        ("another image tag", {"SIM_IMAGE": "spark-ds41f:copy31-image-2"}, "0", 5, False),
        ("two image ids", {"SIM_LAST_ID": "sha256:2222222222222222222222222222222222222222222222222222222222222222"}, "0", 5, False),
        ("another profile label", {"SIM_PROFILE": "experiments/other/arm.json"}, "0", 5, False),
        ("production shape but one node carries dev mode", {"SIM_LAST_DEV": "1"}, "0", 6, False),
        ("dev arm but one node has no dev mode", {"SIM_DEV": "1", "SIM_LAST_DEV": "0"}, "1", 6, False),
        ("dev arm expected, every node without dev mode", {}, "1", 6, False),
        ("six switch lines on every node", {"SIM_SWITCH": "6"}, "0", 6, False),
        ("no switch line on every node", {"SIM_SWITCH": "0"}, "0", 6, False),
        ("a container not running", {"SIM_RUNNING": "false"}, "0", 7, False),
        ("the start itself failed", {"SIM_START_RC": "1"}, "0", 1, False),
    ]
    for label, extra, dev, expected_rc, expect_ok in cases:
        env = dict(base, SIM_DEV="0", SIM_SWITCH="7", SIM_REPACK="0")
        env.update(extra)
        result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-arm.sh"), arm, "prod-b1",
                                 "spark-ds41f:copy31-image-1", "7", dev], text=True, capture_output=True, env=env, check=False,
                                stdin=subprocess.DEVNULL, cwd=str(checkout))
        ok = result.returncode == expected_rc and ("boot gate ok" in result.stdout) == expect_ok
        check(ok, f"boot gate: {label}: rc={result.returncode} (expected {expected_rc}), "
                  f"'boot gate ok' {'printed' if 'boot gate ok' in result.stdout else 'not printed'}")
        if not ok:
            print("    " + "\n    ".join((result.stdout + result.stderr).splitlines()[-6:]))
    result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-gate.sh"), arm, "never-booted",
                             "spark-ds41f:copy31-image-1", "7", "0"], text=True, capture_output=True, env=dict(base), check=False,
                            stdin=subprocess.DEVNULL, cwd=str(checkout))
    check(result.returncode == 2 and "boot gate ok" not in result.stdout, "boot gate: no boot file for that name: rc 2")
    result = subprocess.run(["bash", str(checkout / f"experiments/{NAME}/scripts/boot-gate.sh"), arm, "prod-b1",
                             "spark-ds41f:copy31-image-1", "7", "2"], text=True, capture_output=True, env=dict(base), check=False,
                            stdin=subprocess.DEVNULL, cwd=str(checkout))
    check(result.returncode == 2 and "DEV_LINES" in result.stdout, "boot gate: DEV_LINES other than 0 or 1: rc 2")
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 5: the relay
def relay(text: str):
    pack = section_block(text, PACK_HEADING)
    relay_block = section_block(text, RELAY_HEADING)
    check(pack is not None and f"git bundle create {BUNDLE}" in pack and '[ "$bundle_head" = "$WINDOW_SHA" ]' in pack,
          "pack block: creates /tmp/copy31-release.bundle and compares bundle_head with $WINDOW_SHA")
    outward = [line.strip() for line in (pack or "").splitlines() if OUTWARD.search(line)]
    check(pack is not None and not outward, "pack block starts no ssh, scp, sftp or rsync command" + (f"; found: {outward}" if outward else ""))
    case_line = '  case "' + " ".join("$" + name for name in HASHED) + f'" in *{EMPTY_SHA256}*) echo "a file is missing at WINDOW_SHA (sha256 of empty input)"; return 1 ;; esac'
    check(case_line in (pack or ""), "pack block has the case line that stops on the sha256 of empty input, over the ten $H_ names")
    literals = re.findall(r'\[ "\$(H_\w+)" = ([0-9a-f]{64}) \]', pack or "")
    check([name for name, _ in literals] == list(HASHED) and all(len(h) == 64 for _, h in literals),
          f"pack block compares ten hashes with literals, in order: {[n for n, _ in literals]}")
    check(text.find(PACK_HEADING) < text.find(STOP_HEADING), "the pack block comes before the stop gate")
    outward = [line for line in (relay_block or "").splitlines() if OUTWARD.search(line)]
    check(relay_block is not None and outward == [SCP_LINE] and "git fetch" not in relay_block,
          "relay block's only outward command is the one scp line, and it has no git fetch" + (f"; found: {outward}" if outward != [SCP_LINE] else ""))
    if pack is None or relay_block is None:
        return
    sim = Path(tempfile.mkdtemp(prefix="c31r-relay-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "rt1216sw").mkdir(parents=True)
    bin_dir.mkdir()
    for name in STUBS:
        (bin_dir / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {sim}/{name}.log\necho "{name} stand-in" >&2\nexit {0 if name == "scp" else 97}\n')
        (bin_dir / name).chmod(0o755)
    bundle = str(sim / "copy31-release.bundle")
    window_ref = next((ref for ref in (f"refs/heads/{WINDOW_BRANCH}", f"refs/remotes/fork/{WINDOW_BRANCH}")
                       if git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}").returncode == 0), None)
    if window_ref is None:
        check(False, f"sim_pack_ok: this checkout has a ref of {WINDOW_BRANCH} for the placeholder remote")
        shutil.rmtree(sim, ignore_errors=True)
        return
    window_sha = git("rev-parse", window_ref).stdout.strip()
    objects = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()) / "objects"

    def alternates(path: Path) -> Path:
        (path / "objects/info").mkdir(parents=True, exist_ok=True)
        (path / "objects/info/alternates").write_text(f"{objects}\n")
        return path

    def placeholder(name: str) -> Path:
        path = sim / name
        git("init", "--quiet", "--bare", str(path))
        return alternates(path)

    def workdir(remote: Path) -> Path:
        path = sim / f"wt-{len(list(sim.glob('wt-*'))) + 1}"
        git("init", "--quiet", str(path))
        alternates(path)
        git("remote", "add", "fork", str(remote), cwd=path)
        return path

    def stub_lines(name: str) -> list:
        path = sim / f"{name}.log"
        return path.read_text().splitlines() if path.exists() else []

    def clear():
        for name in STUBS:
            (sim / f"{name}.log").write_text("")

    def run(block: str, cwd: Path, sha: str, tail: str = ""):
        body = "\n".join(line if OUTWARD.search(line) else line.replace(BUNDLE, bundle) for line in block.splitlines())
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", WINDOW_SHA=sha)
        return subprocess.run(["bash", "-s"], input=body + "\n" + tail, text=True, capture_output=True, env=env, cwd=cwd, check=False)

    bare = placeholder("fork.git")
    git("fetch", "--quiet", str(REPO), f"+{window_ref}:refs/heads/{WINDOW_BRANCH}", cwd=bare)
    wt = workdir(bare)
    try:
        expected = {var: sha256(git_bytes("show", f"{window_sha}:{path}")) for var, path in HASHED.items()}
    except subprocess.CalledProcessError:
        check(False, f"sim_pack_ok: the tip of {WINDOW_BRANCH} ({window_sha[:12]}) does not carry the ten files this brief hashes: commit the release first")
        shutil.rmtree(sim, ignore_errors=True)
        return
    brief_literals = dict(literals)
    check(brief_literals == expected, "the ten literals in the brief equal sha256 of the ten files at the branch tip "
          + str({k: v[:8] for k, v in expected.items()}) + ("" if brief_literals == expected else f"; brief: {brief_literals}"))
    wrong = window_sha[:-1] + ("0" if window_sha[-1] != "0" else "1")
    over = int(git("rev-list", "--count", f"{BASE}..{window_sha}").stdout.strip())
    clear()
    result = run(pack, wt, window_sha, '\necho "bundle_head=$bundle_head"\n')
    listed = git("bundle", "list-heads", bundle, cwd=wt, check_rc=False).stdout.split()
    receipt = (home / "rt1216sw/1-relay-local.txt").read_text() if (home / "rt1216sw/1-relay-local.txt").exists() else ""
    check(result.returncode == 0 and f"commits over b0bb73b211: {over}" in result.stdout and f"bundle_head={window_sha}" in result.stdout
          and listed[:1] == [window_sha] and f"bundle_head={window_sha}" in receipt
          and all(f"{name}={value}" in result.stdout for name, value in expected.items())
          and not any("__H_" in line for line in pack.splitlines()),
          f"sim_pack_ok: pack_window_commit returns 0 for the window tip ({over} commits over b0bb73b211), the bundle's head is "
          "WINDOW_SHA, the receipt 1-relay-local.txt carries the same ten hashes")
    left = git("for-each-ref", "--format=%(refname)", "refs/copy31-release/", cwd=wt).stdout.strip()
    check(not left, "sim_pack_ok: the temporary ref refs/copy31-release/head is deleted after the pack")
    result = run(pack, wt, wrong)
    left = git("for-each-ref", "--format=%(refname)", "refs/copy31-release/", cwd=wt).stdout.strip()
    check(result.returncode == 1 and "relay tip is" in result.stdout and not left,
          "sim_pack_wrong_sha: a WINDOW_SHA off by one digit returns 1, prints 'relay tip is' and leaves no temporary ref")
    result = run(pack, workdir(sim / "no-such-remote.git"), window_sha)
    check(result.returncode == 1 and "fetch failed" in result.stdout, "sim_pack_fetch_fails: a missing remote returns 1 and prints 'fetch failed'")
    orphan = sim / "orphan"
    git("init", "--quiet", str(orphan))
    identity = ("-c", "user.name=sim", "-c", "user.email=sim@example.invalid", "-c", "commit.gpgsign=false")
    git(*identity, "commit", "--quiet", "--allow-empty", "-m", "outside the base", cwd=orphan)
    orphan_sha = git("rev-parse", "HEAD", cwd=orphan).stdout.strip()
    outside = placeholder("orphan.git")
    git("push", "--quiet", str(outside), f"HEAD:refs/heads/{WINDOW_BRANCH}", cwd=orphan)
    result = run(pack, workdir(outside), orphan_sha)
    check(result.returncode == 1 and "does not descend" in result.stdout, "sim_pack_not_descendant: a tip outside b0bb73b21119 returns 1 and prints 'does not descend'")
    git("read-tree", window_sha, cwd=wt)
    git("update-index", "--force-remove", f"{E}/scripts/boot-arm.sh", cwd=wt)
    missing_sha = git(*identity, "commit-tree", git("write-tree", cwd=wt).stdout.strip(), "-p", window_sha,
                      "-m", "without boot-arm.sh", cwd=wt).stdout.strip()
    git("push", "--quiet", str(bare), f"{missing_sha}:refs/heads/{WINDOW_BRANCH}", cwd=wt)
    result = run(pack, workdir(bare), missing_sha)
    check(result.returncode == 1 and "sha256 of empty input" in result.stdout, "sim_pack_missing_file: a tip without boot-arm.sh returns 1 and prints 'sha256 of empty input'")
    touched = {name: len(stub_lines(name)) for name in STUBS}
    check(not any(touched.values()), "sim_pack_touches_no_stub: after the pack simulations the ssh, scp, sftp and rsync logs are empty" + (f"; lines: {touched}" if any(touched.values()) else ""))
    git("update-ref", f"refs/heads/{WINDOW_BRANCH}", window_sha, cwd=bare)
    run(pack, wt, window_sha)
    clear()
    result = run(relay_block, wt, window_sha)
    check(result.returncode == 0 and stub_lines("scp") == [SCP_LINE.strip().split(" </dev/null")[0]]
          and not stub_lines("ssh") and not stub_lines("sftp") and not stub_lines("rsync"),
          "sim_relay_bundle_sends_once: relay_bundle returns 0, the scp stand-in logged exactly the one send, ssh, sftp and rsync logged nothing")
    clear()
    result = run(relay_block, wt, wrong)
    check(result.returncode == 1 and "not sending it" in result.stdout and not stub_lines("scp"),
          "sim_relay_bundle_wrong_head: a WINDOW_SHA the bundle does not hold returns 1, prints 'not sending it', scp is not called")
    shutil.rmtree(sim, ignore_errors=True)


# ---------------------------------------------------------------- 6: the gates
def load_module(name: str, path: Path):
    sys.path.insert(0, str(REPO))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def simulate_gate(body: str, label: str, shim_cases: list):
    """Run a gate block's heredoc body with a stand-in python3 and HOME redirected; shim_cases map SIM_* to the wanted rc."""
    sim = Path(tempfile.mkdtemp(prefix="c31r-gate-"))
    home, bin_dir = sim / "home", sim / "bin"
    (home / "nvmodels/spark-ds41f").mkdir(parents=True)
    (home / "rt1216sw").mkdir()
    bin_dir.mkdir()
    (bin_dir / "python3").write_text('''#!/bin/sh
for a in "$@"; do case "$a" in
  *det_compare.py) echo "det-b1 lp1     identical=True tokens=192 stand-in"; exit "${SIM_COMPARE_RC:-0}";;
  *det_record.py) echo "record: stand-in"; exit "${SIM_RECORD_RC:-0}";;
  *ref_gate.py) echo "release gate: ${SIM_GATE_VERDICT:-PASS}"; exit "${SIM_GATE_RC:-0}";;
esac; done
echo "python3 stand-in: unknown script" >&2; exit 99
''')
    (bin_dir / "python3").chmod(0o755)
    for name, extra, expected_rc, needle, forbidden in shim_cases:
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_dir}:{os.environ.get('PATH', '')}", **extra)
        result = subprocess.run(["bash", "-s"], input=body + "\n", text=True, capture_output=True, env=env, check=False)
        ok = result.returncode == expected_rc and (needle in result.stdout) and (forbidden not in result.stdout)
        check(ok, f"{label}: {extra}: rc={result.returncode} (expected {expected_rc}), '{needle}' {'printed' if needle in result.stdout else 'not printed'}"
              + (f", '{forbidden}' {'printed' if forbidden in result.stdout else 'not printed'}" if forbidden else ""))
    shutil.rmtree(sim, ignore_errors=True)


def gates(text: str, bodies: list):
    sys.path.insert(0, str(REPO))
    run = lambda *a: subprocess.run([sys.executable, *a], text=True, capture_output=True, stdin=subprocess.DEVNULL, cwd=str(REPO))
    receipts = REPO / "experiments/2026-12-15-ds1214-qualification/receipts"
    record = receipts / "04-6-det-b2/4-det2.txt"
    det = REPO / SEALED_E / "scripts/det_record.py"
    result = run(str(det), str(record), str(receipts / "04-3-det-b1/det-b1"), str(receipts / "04-6-det-b2/det-b2"))
    check(result.returncode == 0 and "record: 12 of 12 lines equal the record in fields 1-8" in result.stdout,
          "det_record.py on the 12-15 receipts: 12 of 12 lines equal the record, rc 0")
    result = run(str(det), "--one", str(record), str(receipts / "04-3-det-b1/det-b1"))
    check(result.returncode == 0 and "record: 6 of 6 lines equal the record in fields 2-8" in result.stdout,
          "det_record.py --one on the 12-15 first boot: 6 of 6, rc 0")
    temp = Path(tempfile.mkdtemp(prefix="c31r-det-"))
    shutil.copytree(receipts / "04-3-det-b1/det-b1", temp / "det-b1")
    shutil.copytree(receipts / "04-6-det-b2/det-b2", temp / "det-b2")
    path = temp / "det-b2/lp1.txt"
    path.write_text(path.read_text().replace("2567aa0de3e2a3c3", "3567aa0de3e2a3c3", 1))
    result = run(str(det), str(record), str(temp / "det-b1"), str(temp / "det-b2"))
    check(result.returncode == 1 and result.stdout.count("DIFF ") == 1, "det_record.py with one hash digit changed in det-b2/lp1.txt: one DIFF line, rc 1")
    shutil.rmtree(temp, ignore_errors=True)
    det_gate = [body for body in bodies if "det_compare.py" in body and "HARD GATE" in body]
    check(len(det_gate) == 1 and 'experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py ~/rt1216sw/det-b1 ~/rt1216sw/det-b2' in det_gate[0]
          and 'det_record.py experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt ~/rt1216sw/det-b1 ~/rt1216sw/det-b2' in det_gate[0],
          "one determinism gate body found; it calls det_compare.py and det_record.py from their sealed directories, unmodified")
    if det_gate:
        simulate_gate(det_gate[0], "determinism gate", [
            ("", {"SIM_COMPARE_RC": "0", "SIM_RECORD_RC": "0"}, 0, "determinism hard gate ok", "HARD GATE FAILED"),
            ("", {"SIM_COMPARE_RC": "0", "SIM_RECORD_RC": "1"}, 0, "determinism hard gate ok", "HARD GATE FAILED"),
            ("", {"SIM_COMPARE_RC": "1", "SIM_RECORD_RC": "0"}, 3, "HARD GATE FAILED", "determinism hard gate ok"),
            ("", {"SIM_COMPARE_RC": "2", "SIM_RECORD_RC": "2"}, 3, "HARD GATE FAILED", "determinism hard gate ok")])
    try:
        from spark_ds41f import sonar
        sonar.module("sonar.__main__")
    except Exception as error:  # noqa: BLE001 - the Sonar checkout is absent: said so, not failed
        print(f"SKIP ref_gate runs: Sonar's checkout is not available here ({type(error).__name__}: {str(error)[:120]})")
    else:
        ref_gate = EXP / "scripts/ref_gate.py"
        reference = REPO / "manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched"
        mine = REPO / "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched"
        result = run(str(ref_gate), str(reference), str(mine))
        check(result.returncode == 0 and "release gate: PASS" in result.stdout and "one pair" in result.stdout,
              "ref_gate.py: the 1214 reference against the copy31 record (the candidate window's second boot): PASS, rc 0")
        result = run(str(ref_gate), str(mine), str(reference))
        check(result.returncode == 1 and "release gate: FAIL" in result.stdout, "ref_gate.py: the copy31 record against the slower 1214 reference: FAIL, rc 1")
        result = run(str(ref_gate), str(reference), str(sim := Path(tempfile.mkdtemp(prefix="c31r-ref-"))))
        shutil.rmtree(sim, ignore_errors=True)
        check(result.returncode == 2 and "ERROR: missing" in result.stdout, "ref_gate.py: an empty candidate directory: rc 2")
        module = load_module("ref_gate", ref_gate)
        gate = module.arm_gate()
        table = [({"c16": -1.00, "c8": -1.00, "poisson": 0.00}, {"prefill 32,768 tok/s": -2.00, "prefill 131,072 tok/s": 2.00, "prefill 262,144 tok/s": 0.0},
                  ["pass", "pass", "pass", "pass", "pass", "pass"]),
                 ({"c16": -1.01, "c8": -2.00, "poisson": -0.01}, {"prefill 32,768 tok/s": -2.01, "prefill 131,072 tok/s": 2.01, "prefill 262,144 tok/s": -3.00},
                  ["stop", "stop", "stop", "stop", "stop", "stop"]),
                 ({"c16": -2.01, "c8": -5.0, "poisson": -1.51}, {"prefill 32,768 tok/s": -3.01, "prefill 131,072 tok/s": 0.0, "prefill 262,144 tok/s": 1.0},
                  ["fail", "fail", "fail", "fail", "pass", "pass"]),
                 ({"c16": 0.5, "c8": 3.0, "poisson": 4.0}, {"prefill 32,768 tok/s": 1.0, "prefill 131,072 tok/s": -1.0, "prefill 262,144 tok/s": 2.0},
                  ["pass", "pass", "pass", "pass", "pass", "pass"])]
        good = True
        for decode, prefill, wanted in table:
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                got = module.judge(gate, decode, prefill)
            good = good and got == wanted
        check(good, "ref_gate.py's verdicts through arm_gate.py's bands: at the pass bound pass, one step beyond stop, beyond the fail bound fail (four rows of six)")
        numbers = {step: (pass_at, fail_below) for step, pass_at, fail_below in gate.DECODE}
        row16 = "| c16、c8 的 `decode tok/s, paired` | ≥ −1.00 % | −2.00 % 到 −1.00 % | < −2.00 % |"
        rowp = "| poisson 的 `decode tok/s, paired` | ≥ 0.00 % | −1.50 % 到 0.00 % | < −1.50 % |"
        rowf = "| prefill 三档（32,768 / 131,072 / 262,144 tok/s） | 每档都在 −2.00 % 到 +2.00 % | 某档在 −3.00 % 到 −2.00 %，或高于 +2.00 % | 某档 < −3.00 % |"
        bound = lambda value: gate.prefill_band(value)
        check(numbers["c16"] == (-1.00, -2.00) and numbers["c8"] == (-1.00, -2.00) and numbers["poisson"] == (0.00, -1.50)
              and row16 in text and rowp in text and rowf in text and bound(-2.00) == "pass" and bound(-2.01) == "stop" and bound(2.01) == "stop"
              and bound(-3.00) == "stop" and bound(-3.01) == "fail",
              "the brief's band table carries arm_gate.py's numbers (decode from DECODE, prefill from prefill_band)")
    ref_block = [body for body in bodies if "ref_gate.py" in body and "throughput gate" in body]
    check(len(ref_block) == 1 and f"python3 {E}/scripts/ref_gate.py manifests/suites/2026-12-15-spark-ds41f-1214-tp4-switched ~/rt1216sw/suites/release-eb1a/copy31-b1" in ref_block[0],
          "one throughput gate body found; it compares the 1214 reference record with the dev arm's release-eb1a run")
    if ref_block:
        simulate_gate(ref_block[0], "throughput gate", [
            ("", {"SIM_GATE_RC": "0"}, 0, "throughput gate ok", "NOT PASSED"),
            ("", {"SIM_GATE_RC": "3", "SIM_GATE_VERDICT": "STOP"}, 3, "NOT PASSED", "throughput gate ok"),
            ("", {"SIM_GATE_RC": "1", "SIM_GATE_VERDICT": "FAIL"}, 1, "NOT PASSED", "throughput gate ok"),
            ("", {"SIM_GATE_RC": "2"}, 2, "NOT PASSED", "throughput gate ok")])


# ---------------------------------------------------------------- 7: close-out order, the switch, the timetable
def structure(text: str):
    all_blocks = blocks(text)
    hold_end = [b for b in all_blocks if "rm -f ~/spark-hold.json" in b]
    check(len(hold_end) == 1, "exactly one block removes ~/spark-hold.json (the close-out)")
    if hold_end:
        body = hold_end[0]
        lines = body.splitlines()
        stop_at = [i for i, line in enumerate(lines) if "pkill -f '[h]old.py'" in line]
        rm_at = [i for i, line in enumerate(lines) if line.strip() == "rm -f ~/spark-hold.json"]
        guard = '[ "$LEFT" = 0 ] || { echo "ABORT: hold.py still runs; ~/spark-hold.json left in place"; exit 3; }'
        ok = (len(stop_at) == 1 and len(rm_at) == 1 and stop_at[0] < rm_at[0] and guard in lines
              and lines.index(guard) > stop_at[0] and lines.index(guard) < rm_at[0]
              and "hold removed after the heartbeat stopped" in body)
        check(ok, "close-out: hold.py is stopped first (pkill), then the count is guarded at 0, then ~/spark-hold.json is removed")
    verify = [i for i, b in enumerate(all_blocks) if "switch verify ok" in b]
    final_boot = [i for i, b in enumerate(all_blocks) if "boot-arm.sh config/cluster.json prod-final " in b]
    hold_at = [i for i, b in enumerate(all_blocks) if "rm -f ~/spark-hold.json" in b]
    check(len(verify) == 1 and len(final_boot) == 1 and len(hold_at) == 1 and final_boot[0] < verify[0] < hold_at[0],
          f"the four-node verification stands exactly once, after the final production-shape boot (block {final_boot}) and before the close-out (block {hold_at}): verification in block {verify}")
    if verify:
        body = all_blocks[verify[0]]
        check('need "$n HEAD" "$(f sha)" "$WINDOW_SHA"' in body and f'need "$n image id" "$(f id)" {IMAGE_ID}' in body
              and 'need "$n image tag" "$(f image)" spark-ds41f:copy31-image-1' in body and 'need "$n dev mode lines" "$(f dev)" 0' in body
              and 'need "$n switch lines" "$(f switch)" 7' in body and 'need "reused=True lines" "$(grep -c \'reused=True\' ~/rt1216sw/switch-engram.txt)" 8' in body
              and 'need "reused=False lines"' in body and '[ "$PROBLEMS" = 0 ] || exit 6' in body and "doctor --live" in body,
              "the four-node verification checks WINDOW_SHA, the copy31 image tag and id, dev 0, seven switch lines, Engram 8/8/0, health and doctor --live on all four nodes")
    restore_verify = [i for i, b in enumerate(all_blocks) if "restore verify ok" in b]
    check(len(restore_verify) == 1 and 'need "$n HEAD" "$(f sha)" "$PROD_SHA"' in all_blocks[restore_verify[0]]
          and 'need "$n image tag" "$(f image)" spark-ds41f:1201' in all_blocks[restore_verify[0]],
          "the rollback's own verification (PROD_SHA, spark-ds41f:1201) stands exactly once")
    timetable(text)


def timetable(text: str):
    rows = re.findall(r"^\| (.+?) \| T\+(\d+) 到 T\+(\d+) \| (\d+) min \| (\d+) min \| (.+?) \|$", text, re.M)
    chained = all(int(rows[i][2]) == int(rows[i + 1][1]) for i in range(len(rows) - 1))
    minutes = all(int(b) - int(a) == int(m) for _, a, b, m, _, _ in rows)
    heads = re.findall(r"^### .+?（T\+(\d+)(?: 到 T\+(\d+))?,", text, re.M)
    table = {(int(a), int(b)) for _, a, b, _, _, _ in rows}
    single = {int(a) for _, a, _, _, _, _ in rows}
    headings_ok = all((int(b) and (int(a), int(b)) in table) or int(a) in single for a, b in heads if a)
    total = int(rows[-1][2])
    point = re.findall(r"^\| (.+?) \| T\+(\d+) \| <1 min \| (\d+) min \| (.+?) \|$", text, re.M)
    spans = [(int(a), int(b)) for _, a, b, _, _, _ in rows]
    at_boundary = all(any(a <= int(p[1]) <= b for a, b in spans) for p in point)
    sourced = all(("实测" in s or "估" in s) for *_, s in rows)
    check(len(rows) == 12 and len(point) == 2 and chained and minutes and headings_ok and rows[0][1] == "0" and total == TOTAL
          and sorted(int(p[1]) for p in point) == [35, 87] and at_boundary,
          f"timetable: {len(rows)} spanned rows from T+0 plus {len(point)} point rows (5.3 at T+35, 5.5 at T+87, each at a boundary), "
          f"chained end to start, each row's minutes equal its span, every step heading in the table, last row ends at T+{total}; "
          f"chained={chained} minutes={minutes} headings={headings_ok} first={rows[0][1]} outside={[h for h in heads if h[1] and (int(h[0]), int(h[1])) not in table]}")
    check(sourced, "every timetable row names its source: a measurement (实测) or an estimate (估)")
    check(f"T+{TOTAL}" in text and f"全程预计 **{TOTAL} 分钟" in text and '| 硬线（默认） | T+%d |' % HARD in text
          and f'WINDOW_HARD_MIN="${{WINDOW_HARD_MIN:-{HARD}}}"' in text and f"跑完全部的最少 {TOTAL} 分钟" in text,
          f"the stated total ({TOTAL} minutes, the minimum to run everything) and the default hard line ({HARD}) agree between section 11 and the 0.1 block")


# ---------------------------------------------------------------- 8: facts
def leaves(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{prefix}.{key}" if prefix else key)
    else:
        yield prefix, json.dumps(value, sort_keys=True)


def main_ref() -> str:
    for ref in ("fork/site/on-main", "origin/site/on-main", MAIN):
        if git("rev-parse", "--verify", "-q", f"{ref}^{{commit}}").returncode == 0:
            return git("rev-parse", ref).stdout.strip()
    return MAIN


def facts(text: str):
    main = main_ref()
    frozen = [f"{SEALED_E}/window-brief.md", f"{SEALED_E}/README.md", f"{SEALED_E}/upstreams.lock.json", f"{SEALED_E}/source.json",
              f"{SEALED_E}/vllm/series", f"{SEALED_E}/vllm/0875-concave-copy31-and-marginal-dead-rows-tau.patch",
              f"{SEALED_E}/vllm/0876-break-dead-rows-estimator-starvation-deadlock.patch", "config/release-tests.json",
              "experiments/2026-12-15-ds1214-qualification/scripts/det_compare.py",
              "experiments/2026-12-15-ds1214-qualification/receipts/04-6-det-b2/4-det2.txt", *[
                 p for p in git("ls-tree", "-r", "--name-only", main, SEALED_E).stdout.split() if "/scripts/" in p]]
    changed = [path for path in sorted(set(frozen)) if (REPO / path).read_bytes() != git_bytes("show", f"{main}:{path}")]
    check(not changed, f"{len(set(frozen))} frozen files byte-identical to {main[:9]}: the sealed candidate directory's brief, scripts, lock, patches and series, config/release-tests.json, det_compare.py and the 12-15 record" + (f"; changed: {changed}" if changed else ""))
    old = json.loads(git_bytes("show", f"{main}:releases/spark-ds41f-1214/cluster.json"))
    new = json.loads((REPO / "releases/spark-ds41f-1214-copy31/cluster.json").read_text())
    a, b = dict(leaves(old)), dict(leaves(new))
    differing = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    wanted = sorted(["container.image", "container.expected_labels.local.spark-ds41f.vllm.tree", "promoted_baseline", "upstreams_config",
                     "shapes.tp4-switched-eb1a.benchmark_reference", "shapes.tp4-switched-eb1a.notes",
                     *[f"shapes.tp4-switched-eb1a.environment.{k}" for k in SWITCHES]])
    check(differing == wanted, f"the frozen recipe differs from the 1214 recipe in exactly the agreed places ({len(wanted)} leaves, (a) image and its vLLM tree label): {differing}")
    check(b["shapes.tp4-ring.environment.SPARK_DS41F_DSPARK_DEAD_ROWS_TAU"] == a["shapes.tp4-ring.environment.SPARK_DS41F_DSPARK_DEAD_ROWS_TAU"] == '"0.2"'
          and "VLLM_SERVER_DEV_MODE" not in new["shapes"]["tp4-switched-eb1a"]["environment"] and new["model"] == old["model"],
          "the frozen recipe keeps SPARK_DS41F_DSPARK_DEAD_ROWS_TAU=0.2, the top-level model, and carries no VLLM_SERVER_DEV_MODE")
    production = json.loads((REPO / "config/cluster.json").read_text())
    check({k: v for k, v in production.items() if k != "upstreams_config"} == {k: v for k, v in new.items() if k != "upstreams_config"}
          and "upstreams_config" not in production, "production equals the frozen recipe apart from upstreams_config")
    dev_arm = json.loads((EXP / "tp4-switched-dev.json").read_text())
    check(dev_arm["extends"] == {"config": "config/cluster.json", "shape": "tp4-switched-eb1a"} and dev_arm["set"] == {"environment": {"VLLM_SERVER_DEV_MODE": "1"}},
          "the dev arm extends config/cluster.json at the site shape and sets VLLM_SERVER_DEV_MODE=1 only")
    arm = json.loads((EXP / "tp4-switched.json").read_text())
    check(arm["extends"] == {"config": "releases/spark-ds41f-1214-copy31/cluster.json", "shape": "tp4-switched-eb1a"} and "set" not in arm,
          "the release arm extends the frozen recipe at the site shape and sets nothing")
    baseline = json.loads((REPO / "manifests/baselines/2026-12-16-spark-ds41f-1214-copy31.json").read_text())
    check(baseline["qualified_arms"] == {"tp4-switched-eb1a": f"{E}/tp4-switched.json"} and baseline["recipe"] == "releases/spark-ds41f-1214-copy31/cluster.json",
          "the baseline names the release arm (the production shape without dev mode) and the frozen recipe")
    site_map = REPO / "config/nodes-switched.local.json"
    if site_map.is_file():
        import collections
        spark = str(REPO / "bin/spark")
        env = dict(os.environ)
        render = lambda config, *shape: subprocess.run([spark, "--cluster-config", config, *shape, "render", "spark-eb1a"], cwd=REPO, text=True,
                                                       capture_output=True, stdin=subprocess.DEVNULL, env=env)
        prod = render("config/cluster.json", "--shape", "tp4-switched-eb1a")
        dev, release = render(f"{E}/tp4-switched-dev.json"), render(f"{E}/tp4-switched.json")
        counters = [collections.Counter(r.stdout.split()) for r in (prod, dev, release)]
        p, d, r = counters
        check(prod.returncode == 0 and d - p == collections.Counter({"--env": 1, "VLLM_SERVER_DEV_MODE=1": 1}) and not (p - d),
              f"render: the dev arm against the production shape differs in exactly {dict(d - p)}")
        check(release.returncode == 0 and r == p and release.stdout == prod.stdout, "render: the release arm renders byte for byte like the production shape")
        for name, config in (("dev arm", f"{E}/tp4-switched-dev.json"), ("release arm", f"{E}/tp4-switched.json"), ("production", "config/cluster.json")):
            result = subprocess.run([spark, "--cluster-config", config, "doctor"], cwd=REPO, text=True, capture_output=True, stdin=subprocess.DEVNULL, env=env)
            check(result.returncode == 0 and "configuration OK" in result.stdout, f"doctor: {name}: rc 0 ({result.stdout.strip().splitlines()[-1][:60]})")
        sealed = subprocess.run([spark, "--cluster-config", f"{SEALED_E}/tp4-switched-arm1-dev.json", "doctor"], cwd=REPO, text=True, capture_output=True, stdin=subprocess.DEVNULL, env=env)
        check(sealed.returncode == 1 and "cluster and upstream locks name different baselines" in sealed.stdout + sealed.stderr,
              "doctor: the sealed arm1-dev arm cannot start after this promotion (different baselines), which is why the window's suites use the new dev arm")
    else:
        print("SKIP render and doctor checks: config/nodes-switched.local.json (the site's node map) is not in this checkout")
    for name in ("boot-arm.sh", "boot-gate.sh"):
        error = subprocess.run(["bash", "-n", str(EXP / "scripts" / name)], capture_output=True, text=True).stderr.strip()
        check(not error, f"scripts/{name}: bash -n" + (f": {error}" if error else ""))
    compile((EXP / "scripts/ref_gate.py").read_text(), "ref_gate.py", "exec")
    print("scripts/ref_gate.py compiles")


def main() -> int:
    print(f"brief: {BRIEF}")
    STUB_LOG.write_text("")
    stubs = make_stubs(STUB_LOG.parent / f"c31r-stub-bin-{os.getpid()}")
    os.environ["PATH"] = f"{stubs}:{os.environ.get('PATH', '')}"
    text = BRIEF.read_text()
    bodies = static(text)
    stop = [body for body in bodies if "in_flight" in body and "cluster stop" in body]
    check(len(stop) == 1, "one stop-gate body found")
    if stop:
        simulate_stop(stop[0])
    simulate_boot()
    relay(text)
    gates(text, bodies)
    structure(text)
    facts(text)
    refused = STUB_LOG.read_text().splitlines() if STUB_LOG.exists() else []
    print(f"calls refused by the session-level stubs: {len(refused)}")
    for line in refused:
        print("    " + line[:150])
    check(not any(re.search(r"sparkeb1a|spark141e|sparka89f|spark2fe7|github", line) for line in refused),
          "no call to a real alias or to GitHub was attempted (only a block's inner loop reached a stub)")
    shutil.rmtree(stubs, ignore_errors=True)
    STUB_LOG.unlink(missing_ok=True)
    print("brief check: " + ("every check passed" if not FAILED else f"{len(FAILED)} FAILED"))
    for what in FAILED:
        print("    FAILED: " + what[:160])
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
