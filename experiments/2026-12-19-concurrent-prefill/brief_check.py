#!/usr/bin/env python3
"""Offline check of experiments/2026-12-19-concurrent-prefill/window-brief.md: nothing here reaches a node.

usage: python3 experiments/2026-12-19-concurrent-prefill/brief_check.py [BRIEF]

1. Every ```sh block and every heredoc body passes bash -n; every PY heredoc compiles; no extracted body
   keeps its `ssh ... 'bash -s'` opener; every stdin-reading command line carries </dev/null.
2. Every `--apply` line is whitelisted; sudo command lines are 0; every `tee` target is in the brief's own
   receipt list (section 11); the staged `--change-shape`/sudo/rsync/tee mutations bite on a mutated copy.
3. Driver facts (round 2): the brief pins cold_driver.py's b1fe03c98d43a214f23e1d4e22ccd108cfc38d5de2d3ea383a5dbaaceea518e5
   and analyze2.py's 189f5f9ec67302f385d3c205417f37ded4ad4de5842ee1c9e003f3f5b2027f39 in both the 1.4 and 3.1
   blocks and both match the working tree; THE cache_salt pin: every payload() call in the driver passes
   salt=None so sonar mints a fresh uuid per request (sonar/load.py:66) — the stored-salt mutation of the
   driver source trips the same pin (a reused salt would make every repeat hit the prefix cache and the
   matrix would silently read ~0 prefill); barrier + /reset_prefix_cache present; calibration anchors
   3.5/13.4; default matrix N{1,2,4,8}x32K + N{1,2,4}x131K; timetable 19 min / hard line 45.
4. The retired round-1 suite stays byte-identical to what round 1 shipped (dd3847…496f, warmup 0,
   thinking:false, six-step matrix) and the brief retires it explicitly with the load.py line numbers.
5. Round-8 relay-rehearsal pins (N1-N4): the 1.3 ancestor gate is direction-independent with exactly
   two --is-ancestor uses, the 3.3 segment fetches no remote, every 3.3 heredoc delimiter is quoted,
   and the list-heads awk parse matches the committed R3 receipt (fields: SHA then refname).
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[1]

import re as _re
# A2/A4 pin matcher: matches every detach-checkout form for a var, regardless of
# -q presence and heredoc escaping. Added after the coordinator's A2-blind-spot
# finding: a bare-$ or non -q checkout line escaped the old literal substring pin.
def _detach_lines(text, var):
    rx = _re.compile(r"checkout\s+(?:-q\s+)?--detach\s+\\?\$" + var)
    return [i for i, l in enumerate(text.splitlines(), 1) if rx.search(l)]
def _has_detach(text, var):
    return bool(_detach_lines(text, var))
SUITE = EXP / "suites" / "concurrent-prefill.json"
ANALYZE = EXP / "analyze.py"
DRIVER = EXP / "cold_driver.py"
ANALYZE2 = EXP / "analyze2.py"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="conc-prefill-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
SUITE_SHA = "dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f"
ANALYZE_SHA = "2c0958cf8d0d53888b4907fd5f3380dc0177dbcd784d9d659049e8f247282afc"
DRIVER_SHA = "b1fe03c98d43a214f23e1d4e22ccd108cfc38d5de2d3ea383a5dbaaceea518e5"
ANALYZE2_SHA = "189f5f9ec67302f385d3c205417f37ded4ad4de5842ee1c9e003f3f5b2027f39"
DEFAULT_MATRIX_RE = re.compile(r"\(\d, \d{5}\)")
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/|bash ~/rt1219)")
OUTWARD = re.compile(r"^\s*(ssh|scp|sftp|rsync) ")
APPLY_WHITELIST = [
    "cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
    "cluster start --replace --apply </dev/null; src=$?",
]


def stub_path(name: str) -> Path:
    path = STUB_DIR / name
    if not path.exists():
        path.write_text(f'#!/bin/sh\necho "$(date -u +%FT%TZ) {name} $*" >> {STUB_LOG}\n'
                        f'echo "SSH-BLOCKED({name}) $*" >&2\nexit 97\n')
        path.chmod(0o755)
    return path


def run_checked(argv, *, stdin=None, cwd=None):
    env = dict(os.environ)
    env["PATH"] = f"{STUB_DIR}:{env.get('PATH', '')}"
    proc = subprocess.run(argv, input=stdin, text=True, capture_output=True, cwd=cwd, env=env)
    return proc


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'} {name}{(' — ' + detail) if detail and not ok else ''}")
    if not ok:
        FAILED.append(name)
    return ok


def heredoc_bodies(block: str):
    """Bodies of <<'EOF' and <<'PY' … single-line tails like `| tee ...` allowed after the opener."""
    return [m.group(1) for m in re.finditer(r"<<'(EOF|PY)'[^\n]*\n(.*?)\n\1\n", block + "\n", re.S)]


def main():
    for name in STUBS:
        stub_path(name)
    print(f"-- refusing stubs first on PATH: {', '.join(STUBS)}; stub dir {STUB_DIR}, log {STUB_LOG}")
    text = BRIEF.read_text()
    blocks = re.findall(r"```sh\n(.*?)\n```", text, re.S)
    check("brief has sh blocks", len(blocks) >= 20, f"only {len(blocks)} blocks")
    print(f"-- blocks: {len(blocks)}")

    # --- 1. syntax and stdin hygiene
    n_blocks, n_bodies, n_py = 0, 0, 0
    for i, block in enumerate(blocks):
        proc = run_checked(["bash", "-n"], stdin=block + "\n")
        check(f"bash -n block {i + 1}", proc.returncode == 0, proc.stderr.strip()[:200])
        n_blocks += 1
        for body in heredoc_bodies(block):
            proc = run_checked(["bash", "-n"], stdin=body + "\n")
            check(f"bash -n heredoc body (block {i + 1})", proc.returncode == 0, proc.stderr.strip()[:200])
            n_bodies += 1
        for pm in re.finditer(r"<<'PY'[^\n]*\n(.*?)\nPY\n", block + "\n", re.S):
            pyfile = STUB_DIR / f"body-{i + 1}.py"
            pyfile.write_text(pm.group(1))
            proc = run_checked([sys.executable, "-m", "py_compile", str(pyfile)])
            check(f"py_compile PY heredoc (block {i + 1})", proc.returncode == 0, proc.stderr.strip()[:200])
            n_py += 1
        # an extracted body must not carry its opener
        for m in re.finditer(r"<<'(EOF|PY)'[^\n]*\n(.*?)\n\1\n", block + "\n", re.S):
            body = m.group(2)
            check(f"no opener in body (block {i + 1})",
                  not re.search(r"^ssh .*bash -s", body, re.M), body.splitlines()[0][:80] if body else "")
    print(f"-- bash -n blocks: {n_blocks}, heredoc bodies: {n_bodies}, PY compiled: {n_py}")

    # stdin readers carry </dev/null; heredoc feeders (`... <<'EOF'`, `cat > x <<'BOOT'`, `python3 - <<'PY'`)
    # are excluded by their own marker — never strip bodies before this scan, stripping erases the marker.
    # Backslash continuations are joined first: a launcher's `</dev/null &` sits on its last line.
    bad = []
    for i, block in enumerate(blocks):
        joined = re.sub(r"\\\n", " ", block)
        for line in joined.splitlines():
            if STDIN_READERS.search(line) and "<<'" not in line and "</dev/null" not in line:
                bad.append(f"block {i + 1}: {line.strip()[:90]}")
    check("every stdin reader carries </dev/null", not bad, "; ".join(bad[:6]))

    # --- 2. apply whitelist, sudo, tee manifest
    applies, sudo_lines, tee_targets = [], [], []
    for i, block in enumerate(blocks):
        for line in block.splitlines():
            if "--apply" in line:
                applies.append((i + 1, line.strip()))
            if re.search(r"(^|[;\s])sudo\s", line):
                sudo_lines.append((i + 1, line.strip()))
            m = re.search(r"\| tee (~/rt1219/[\w./-]+)", line)
            if m:
                tee_targets.append(m.group(1))
    check("sudo command lines = 0", not sudo_lines, str(sudo_lines[:4]))
    bad_applies = [(i, ln) for i, ln in applies if not any(ln.endswith(w) or ln == w for w in APPLY_WHITELIST)]
    check("every --apply line is whitelisted", not bad_applies, str(bad_applies[:4]))
    check("--apply present in the brief", len(applies) >= 3, str(len(applies)))
    rsync_lines = [l.strip()[:90] for b in blocks for l in b.splitlines() if re.match(r"\s*rsync\s", l)]
    check("no rsync command lines in any sh block", not rsync_lines, str(rsync_lines[:3]))
    raw = set(re.findall(r"`?([\w.-]+)`?", re.search(r"## 11\..*?$", text, re.S).group(0)))
    listed = raw | {name[:-4] for name in raw if name.endswith(".txt")}
    stray = sorted(t for t in set(tee_targets)
                   if Path(t).stem not in listed and Path(t).stem not in ("0-dispatch", "N-名字"))
    check("every tee target's stem is in the receipt list", not stray, str(stray))
    print(f"-- --apply lines: {len(applies)}, tee targets: {len(tee_targets)}, distinct: {len(set(tee_targets))}")

    # --- mutations must bite (run on a copy; the clean tree stays untouched). Sub-runs execute
    # EVERY check (the guard only suppresses their own mutation loop), so a mutation bites at
    # whichever pin it defeats — including the round-7 line-number/count pins.
    mutations = [
        ("add --change-shape to the suite-boot stop", "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
         "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel --change-shape </dev/null; echo \"stop rc=$?\""),
        ("add sudo to a doctor line", "./bin/spark --cluster-config config/cluster.json doctor --live </dev/null",
         "sudo ./bin/spark --cluster-config config/cluster.json doctor --live </dev/null"),
        ("rsync the kit instead of scp", "scp $E/cold_driver.py $E/analyze2.py $E/cold-driver-mock-run.txt sparkeb1a:rt1219/",
         "rsync $E/cold_driver.py $E/analyze2.py $E/cold-driver-mock-run.txt sparkeb1a:rt1219/"),
        ("drop a tee target from the manifest", "| tee ~/rt1219/3-relay-local.txt",
         "| tee ~/rt1219/RELAY-LOCAL.txt"),
        # A1 (delete the advance checkout line): the C2 gate then sees nodes still at PROD_SHA.
        ("A1 bites: delete the advance checkout line",
         "git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA; git checkout -q --detach $WINDOW_SHA; echo \\\"\\$(hostname)",
         "git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA; echo \\\"\\$(hostname)"),
        # A2 (a checkout line AFTER 4.1a's arm read — the fourth abort's execution order):
        # the A2 line-number pin must fail with checkout > arm-read.
        ("A2 bites: a checkout line lands after 4.1a's arm read",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json\ncat >",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json\ngit checkout -q --detach \\$WINDOW_SHA\ncat >"),
        # A2' (the coordinator's A2 blind spot): a checkout line in the BARE-$ form,
        # without -q, landing after 4.1a's arm read — the old literal substring pin could
        # not see this form. The A2 line-number pin must still fail (its FAIL line, not
        # a mutation-target count line).
        ("A2' bites: bare-$ non -q checkout after the arm read",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json\ncat >",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json\ngit checkout --detach $WINDOW_SHA\ncat >"),
        # A3 (point 4.1a's arm path at a file that does not exist in WINDOW_SHA): the cat-file pin fails.
        ("A3 bites: 4.1a arm path points at a nonexistent file",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json",
         "sha256sum ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev-NOPE.json"),
        # A4 (delete the restore checkout): the restore pin must fail.
        ("A4 bites: delete the restore checkout line",
         "cd ~/nvmodels/spark-ds41f && git checkout -q --detach $PROD_SHA && echo \\\"\\$(hostname)",
         "cd ~/nvmodels/spark-ds41f && echo \\\"\\$(hostname)"),
        # N1 bites (D1 reverts to the one-directional descend form): the two-direction pin
        # counts --is-ancestor = 1 and fails.
        ("N1 bites: the 1.3 ancestor gate reverts to the single descend form",
         'merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || git -C ~/nvmodels/spark-ds41f merge-base --is-ancestor "$SHA" 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 </dev/null',
         'merge-base --is-ancestor 79bcacbfc6c59f7f27774a30dab8d9dacf708f76 "$SHA" </dev/null || { echo "ABORT: production HEAD $SHA does not descend from 79bcacbfc"; exit 5; } ||'),
        # N2 bites (a remote fetch returns to 3.3.1): the fetch-fork count pin fails.
        ("N2 bites: 3.3.1 fetches the fork again",
         '  git cat-file -e "$WINDOW_SHA^{commit}" </dev/null || { echo "WINDOW_SHA not in this checkout; not bundling"; return 1; }',
         '  git cat-file -e "$WINDOW_SHA^{commit}" </dev/null || { echo "WINDOW_SHA not in this checkout; not bundling"; return 1; }\n  git fetch fork +refs/heads/concurrent-prefill-measure:refs/conc-prefill/head </dev/null || { echo "fetch fork failed"; return 1; }'),
        # N3 bites (the relay delimiter loses its quotes): the quoted-opener pin fails.
        ("N3 bites: the 3.3.2 relay delimiter loses its quotes (delimiter-only variant)",
         'ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<\'RELAY\' | tee ~/rt1219/3-3-relay.txt',
         "ssh sparkeb1a 'WINDOW_SHA=$WINDOW_SHA bash -s' <<RELAY | tee ~/rt1219/3-3-relay.txt"),
        # N6 bites (a remote fetch returns inside the relay): the bundle-only pin fails.
        ("N6 bites: a remote fetch appears inside the 3.3.2 relay",
         'git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA;',
         'git fetch -q origin; git fetch -q /tmp/conc-prefill.bundle \\$WINDOW_SHA;'),
        ("N6 bites (E2c): a git pull appears inside the relay",
         'cd ~/nvmodels/spark-ds41f; git bundle verify',
         'cd ~/nvmodels/spark-ds41f; git pull -q origin main; git bundle verify'),
        ("N8 bites: the 3.4 count line re-escapes its variable",
         '[ "$HITS" = 4 ]',
         '[ "\\$HITS" = 4 ]'),
        ("N6 bites (E2d): a remote add appears inside the relay",
         'set -e; cd ~/nvmodels/spark-ds41f; git bundle verify',
         'set -e; cd ~/nvmodels/spark-ds41f; git remote add fork https://github.com/aotsukiqx/spark-ds41f.git; git bundle verify'),
        # N7 bites (the head-side forward is deleted): the exactly-once pin fails.
        ("N7 bites: the 3.3.2 head-side forward is deleted",
         'ssh sparkeb1a "WINDOW_SHA=$WINDOW_SHA bash -s" <<\'RELAY\'',
         'ssh sparkeb1a "bash -s" <<\'RELAY\''),
        # N4 bites (the parse's field indexes swap): the field-2 refname pin fails.
        ("N4 bites: the list-heads awk fields swap places",
         'awk \'$2 == "refs/conc-prefill/head" {print $1}\'',
         'awk \'$1 == "refs/conc-prefill/head" {print $2}\''),
        # B6 (relay substitution undone): the silent-death path returns.
        ("B6 bites: launcher reverts to the in-checkout run-step path",
         "nohup setsid bash ~/rt1219/run-step.sh $R cand-boot",
         "nohup setsid bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh $R cand-boot"),
        # C2 (arm-presence re-test dropped from the gate): the C2 pin must fail.
        ("C2 bites: drop the per-node test -f arm re-test from 3.4",
         "test -f ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json && echo \\\"\\$(hostname) arm present\\\" || echo \\\"\\$(hostname) arm ABSENT\\\"",
         "echo \\\"\\$(hostname) arm gate SKIPPED\\\""),
    ]
    expected_counts = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"": 2,
    }
    env_extra = dict(os.environ, BRIEF_CHECK_NESTED="1")
    def run_mutation(mpath):
        env = dict(env_extra)
        env["PATH"] = f"{STUB_DIR}:{env.get('PATH', '')}"
        return subprocess.run([sys.executable, str(HERE / "brief_check.py"), str(mpath)],
                              text=True, capture_output=True, env=env)
    # Each mutation gets a FRESH copy of the clean brief: pins read line numbers and counts, so
    # accumulating mutations on one shared copy would corrupt later bites (A1 vs A2 share a line).
    if not os.environ.get("BRIEF_CHECK_NESTED"):
        survivor = 0
        for label, old, new in mutations:
            want = expected_counts.get(old, 1)
            if text.count(old) != want:
                check(f"mutation target occurs {want}x as pinned: {label}", False, f"count={text.count(old)}")
                survivor += 1
                continue
            # The copy must sit where BRIEF.parent resolves: arm_src reads the arm through
            # BRIEF.parent.parent.parent, and a copy in a bare temp dir crashes with
            # FileNotFoundError — a crash masquerading as a bite (caught in round 7).
            mpath = HERE / "mutated-brief.md"
            mpath.write_text(text.replace(old, new, 1) if want > 1 else text.replace(old, new))
            proc = run_mutation(mpath)
            mpath.unlink(missing_ok=True)
            check(f"mutation bites: {label}", proc.returncode != 0, f"rc={proc.returncode}")
        print(f"-- mutations: {len(mutations)} attempted, each on its own copy, survivors: {survivor}")

    # --- 3a. retired round-1 suite: still on disk, byte-identical to what round 1 shipped, not executed
    suite = json.loads(SUITE.read_text())
    ids = [s["id"] for s in suite["steps"]]
    check("retired suite ids unique and carry N and context",
          len(set(ids)) == len(ids) and all(re.fullmatch(r"c[1248]-ctx-(32768|131072)", i) for i in ids), str(ids))
    check("retired suite every step warmup 0", all(s["args"].get("warmup") == 0 for s in suite["steps"]))
    check("retired suite every step thinking:false",
          all(s["args"]["extra_body"]["chat_template_kwargs"]["thinking"] is False for s in suite["steps"]))
    check("retired suite matrix unchanged",
          sorted((s["args"]["concurrency"], s["args"]["context"]) for s in suite["steps"]) ==
          [(1, 32768), (2, 32768), (2, 131072), (4, 32768), (4, 131072), (8, 32768)])
    # (c) effective-default pin: the shell assignment WINDOW_HARD_MIN:-45 must appear exactly once and be 45.
    # This is the value the window actually runs with; the prose T+45 pin does not guard it.
    _hl = re.findall(r'WINDOW_HARD_MIN:-\s*(\d+)\s*\}', text)
    check("hard-line default: WINDOW_HARD_MIN:- assignment equals 45 (exactly one)",
          len(_hl) == 1 and _hl[0] == "45",
          f"WINDOW_HARD_MIN:- matches={_hl}")
    # (b) gate threshold pin: every "<NN" in the brief must be 25, and there must be >=3 of them
    # (line 66 uses the assignment form `left = WINDOW_HARD_MIN - 已用分钟 < 25`, 599/626 use `left<25`;
    #  the bare `left<` regex would silently miss the assignment form).
    _gate_hits = re.findall(r'<\s*(\d+)', text)
    check("gate threshold: every <NN is 25 and appears >=3 times",
          len(_gate_hits) >= 3 and all(h == "25" for h in _gate_hits),
          f"<NN matches={_gate_hits}")
    check("retired suite digest still dd3847…496f",
          hashlib.sha256(SUITE.read_bytes()).hexdigest() == SUITE_SHA)
    check("brief retires the suite explicitly", "第一轮的" in text and "不在本窗口执行" in text
          and "load.py:131-141" in text and "load.py:66" in text)

    # --- 3b. driver and analyze2: the brief's sha256 pins and the cache_salt pin
    driver_src = DRIVER.read_text()
    arm_src = (BRIEF.parent.parent.parent / "experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json").read_text(encoding="utf-8")
    analyze2_src = ANALYZE2.read_text()
    check("brief pins the driver and analyze2 digests", DRIVER_SHA in text and ANALYZE2_SHA in text)
    check("working-tree cold_driver.py digest equals the pinned one",
          hashlib.sha256(DRIVER.read_bytes()).hexdigest() == DRIVER_SHA)
    check("working-tree analyze2.py digest equals the pinned one",
          hashlib.sha256(ANALYZE2.read_bytes()).hexdigest() == ANALYZE2_SHA)
    check("brief carries both pins in its 1.4 and 3.1 blocks",
          text.count(DRIVER_SHA) >= 2 and text.count(ANALYZE2_SHA) >= 2,
          f"driver {text.count(DRIVER_SHA)}x, analyze2 {text.count(ANALYZE2_SHA)}x")

    # THE cache_salt pin: every payload( call in the driver passes salt=None, so sonar generates a
    # fresh uuid per request (sonar/load.py:66) and no request can hit a stored document salt. A
    # stored-salt reuse would make every repeat hit the prefix cache, the whole matrix would read
    # ~0 prefill time, and nothing would error — the silent failure this pin exists to prevent.
    # Parsed with ast: f-string call sites defeat regex pairing of parens.
    import ast

    def salt_pin(source: str) -> list[str]:
        bad = []
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "payload":
                salt = next((kw.value for kw in node.keywords if kw.arg == "salt"), "MISSING")
                rendered = "None" if (isinstance(salt, ast.Constant) and salt.value is None) \
                    else ast.dump(salt)[:60]
                if rendered != "None":
                    bad.append(f"line {node.lineno}: salt={rendered}")
        return bad

    clean_violations = salt_pin(driver_src)
    check("driver: every payload() call passes salt=None", not clean_violations, str(clean_violations))
    check("driver imports sonar's own client/load", "from sonar import client" in driver_src
          and "from sonar.load import Load, payload, documents" in driver_src)
    check("driver barrier + reset present",
          "threading.Barrier" in driver_src and "reset_prefix_cache" in driver_src
          and "barrier.wait()" in driver_src)
    # reset-route structure pin (ruling d, 2026-12-19): the production route table has no
    # /reset_prefix_cache (the 12-19 window died on the first 404), so the brief's 4.1 must boot
    # the dev arm and prove the route before the driver runs. Four halves, all required:
    # the committed arm file carries "VLLM_SERVER_DEV_MODE": "1" (a file since round 6: the arm
    # ships in the checkout and cluster.py distributes it to all four nodes), the boot gate
    # expects dev=1 at least twice, the brief carries the 4.1d probe step (4-1-devprobe receipt,
    # reset_probe= line), and the driver still calls /reset_prefix_cache.
    def structure_ok(t: str, driver: str, arm: str) -> bool:
        return (len(re.findall(r'"VLLM_SERVER_DEV_MODE":\s*"1"', arm)) >= 1
                and t.count("dev=1") >= 2 and "4-1-devprobe" in t and "reset_probe=" in t
                and "reset_prefix_cache" in driver)
    env_hits = len(re.findall(r'"VLLM_SERVER_DEV_MODE":\s*"1"', text))
    dev1_hits = text.count("dev=1")
    has_probe = "4-1-devprobe" in text and "reset_probe=" in text
    check("reset-route structure pin: dev arm env + dev=1 gate + 4.1d probe + driver reset",
          structure_ok(text, driver_src, arm_src),
          f'env={env_hits} dev1={dev1_hits} probe={has_probe} driver={driver_src.count("reset_prefix_cache")}')
    check("structure pin bites: brief arm env value flipped",
          not structure_ok(text, driver_src,
                           arm_src.replace('"VLLM_SERVER_DEV_MODE": "1"', '"VLLM_SERVER_DEV_MODE": "0"')))
    check("structure pin bites: probe step removed",
          not structure_ok(text.replace("4-1-devprobe", "4-1-probe-x").replace("reset_probe=", "reset_probe_x="),
                           driver_src, arm_src))
    check("structure pin bites: dev=1 reverted to dev=0",
          not structure_ok(text.replace("dev=1", "dev=0"), driver_src, arm_src))
    check("structure pin bites: driver reset call removed",
          not structure_ok(text, driver_src.replace("reset_prefix_cache", "reset_prefix_routes_x"), arm_src))
    flat = driver_src.replace(" ", "")
    check("driver calibration anchors 3.5/13.4 pinned",
          "(1,32768):3.5" in flat and "(1,131072):13.4" in flat)
    matrix_node = next(node for node in ast.walk(ast.parse(driver_src))
                       if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "DEFAULT_MATRIX")
    matrix_pairs = [tuple(el.value for el in tup.elts) for tup in matrix_node.value.elts]
    check("driver default matrix covers N{1,2,4,8}x32K + N{1,2,4}x131K",
          sorted(matrix_pairs) == [(1, 32768), (1, 131072), (2, 32768), (2, 131072),
                                   (4, 32768), (4, 131072), (8, 32768)], str(matrix_pairs))
    check("brief pins the salt rule in prose", "绝不传" in text and "uuid.uuid4().hex" in text
          and "cache_salt" in text)
    check("brief dry-run evidence listed", "cold-driver-dryrun.json" in text and "dry-run" in text.lower()
          and "cold-driver-mock-run.txt" in text)
    # bite proof: the stored-salt mutation of the driver source must trip the same pin
    mutated_driver = driver_src.replace("document=docs[slot][\"text\"], salt=None",
                                        "document=docs[slot][\"text\"], salt=docs[slot][\"salt\"]")
    check("cache_salt mutation bites: stored-salt reuse trips the pin",
          mutated_driver != driver_src and len(salt_pin(mutated_driver)) == 1,
          str(salt_pin(mutated_driver)))
    check("timetable: 19-minute estimate and hard line 45",
          "≈ **19 分钟**" in text and "T+45" in text and "19×2 取整加排空/boot/核对余量" in text)
    check("no placeholder angle tokens remain",
          not re.findall(r"<[a-z][\w -]*id>", text) or all(
              t in ("<你的 dispatch id>",) for t in re.findall(r"<[a-z][\w -]*id>", text)),
          str(re.findall(r"<[a-z][\w -]*id>", text)))

    # A3/C1 (round 7): the brief's 4.1a arm path must EXIST in the window commit, verified by a
    # real `git cat-file -e WINDOW_SHA:<path>` (Mac side), and 3.3/3.4/5.3 must wire the node
    # side: the advance step detaches every node at $WINDOW_SHA and its check reads the arm from
    # HEAD (C3's per-node cat-file), the gate re-tests arm presence ×4 (C2), and the restore
    # detaches back at $PROD_SHA with its own four-node HEAD check (A4).
    arm_rel = "experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json"
    check("brief carries the WINDOW_SHA placeholder (not a hard-coded SHA)",
          "WINDOW_SHA=$WINDOW_SHA" in text or "WINDOW_SHA=\"${WINDOW_SHA" in text,
          "no WINDOW_SHA placeholder found")
    wsha = None
    m = re.search(r'WINDOW_SHA="\$\{WINDOW_SHA:?([^}]*)\}"', text) or re.search(r'WINDOW_SHA=([0-9a-f]{40})', text)
    if m and re.fullmatch(r"[0-9a-f]{40}", m.group(1)):
        wsha = m.group(1)
    else:
        m2 = re.search(r"WINDOW_SHA:?\??=([0-9a-f]{40})", text)
        wsha = m2.group(1) if m2 else None
    if wsha is None and shutil.which("git"):
        probe = run_checked(["git", "rev-parse", "--verify", "HEAD"], cwd=str(REPO))
        wsha = probe.stdout.strip()[:40] if probe.returncode == 0 and len(probe.stdout.strip()) == 40 else None
    check("WINDOW_SHA resolved for the cat-file pin", bool(wsha), "no 40-hex WINDOW_SHA derivable")
    a41_path = None
    for line in text.splitlines():
        pm = re.search(r"sha256sum ~/nvmodels/spark-ds41f/([\w./-]+)", line)
        if pm:
            a41_path = pm.group(1)
            break
    check("A3: the brief's 4.1a arm path is present (parseable from the sha256sum line)",
          a41_path is not None, "no sha256sum ~/nvmodels/... line found")
    if a41_path:
        catfile = run_checked(["git", "cat-file", "-e", f"{wsha}:{a41_path}"], cwd=str(REPO))
        check("A3: arm exists in WINDOW_SHA (git cat-file -e)", catfile.returncode == 0,
              f"{wsha}:{a41_path}: {catfile.stderr.strip()[:140]}")

    check("A1: brief carries the advance checkout line at $WINDOW_SHA",
          _has_detach(text, "WINDOW_SHA")
          and "WINDOW_SHA=$WINDOW_SHA bash -s" in text)
    adv_lines = _detach_lines(text, "WINDOW_SHA")
    a41_line = None
    for idx, line in enumerate(text.splitlines(), 1):
        if a41_line is None and f"sha256sum ~/nvmodels/spark-ds41f/{arm_rel}" in line:
            a41_line = idx
    check("A1: brief carries the four-node HEAD check after the advance",
          "heads_at_window=$HITS arm_present=$ARM dirty0=$DIRT" in text)
    check("A2: every advance checkout line number < 4.1a's first arm-file read line number",
          bool(adv_lines) and a41_line is not None and max(adv_lines) < a41_line,
          f"checkout lines {adv_lines}, 4.1a arm read at line {a41_line}")
    check("A2 bites: 4.1a arm-read line is in the brief",
          a41_line is not None, "4.1a arm sha256sum line missing")
    check("A4: restore section detaches back at $PROD_SHA with a four-node HEAD check",
          _has_detach(text, "PROD_SHA")
          and "heads_at_prod=$ATPROD dirty0=$CLEAN" in text)
    rest_lines = _detach_lines(text, "PROD_SHA")
    check("A4 ordering: restore checkout sits after the cand-restore boot gate prose",
          bool(rest_lines) and any("boot gate ok (prod)" in l for l in text.splitlines()[:rest_lines[0]]),
          "restore checkout line missing" if not rest_lines else "")
    seg = None
    for i, l in enumerate(text.splitlines()):
        if "test -f ~/nvmodels/spark-ds41f/experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json" in l:
            seg = "\n".join(text.splitlines()[i:i + 14])
            break
    check("C2: the advance gate aborts exit 3 when a node lacks the arm file",
          seg is not None and 'exit 3' in seg,
          "arm re-test line missing" if seg is None else "no exit 3 within the gate's 14 lines")
    check("C3: node-side read-only cat-file of the arm runs inside 3.3.2",
          "git cat-file -e HEAD:experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json" in text
          and "arm-file present" in text)

    # arm-committed pin (2026-12-19, third window abort root cause): the dev arm must be a
    # committed, distributed file. An ignored *.local.json profile stays on its host only
    # (spark_ds41f/cluster.py:61-90), so cluster start refuses the plan on the worker nodes.
    arm_file = BRIEF.parent.parent.parent / arm_rel
    ls = run_checked(["git", "ls-files", "--error-unmatch", arm_rel], cwd=str(arm_file.parents[2]))
    check("dev arm is a committed file visible to git ls-files",
          ls.returncode == 0, ls.stderr.strip()[:200] or "tracked")
    check("dev arm is the brief's arm and carries dev-mode",
          text.count(arm_rel) >= 2
          and "VLLM_SERVER_DEV_MODE" in arm_file.read_text(encoding="utf-8"),
          f"brief refs={text.count(arm_rel)}")
    check("no ignored *.local.json arm remains in the brief",
          "tp4-switched-eb1a-dev.local" not in text and "arm0-dev.local" not in text,
          "stale local-arm reference present")
    # coordinator's mutation (must bite): renaming the arm to an ignored *.local.json, with the
    # brief updated to match, removes the committed file and must fail the ls-files pin.
    mutated = text.replace("tp4-switched-arm0-dev.json", "tp4-switched-arm0-dev.local.json")
    ls_renamed = run_checked(["git", "ls-files", "--error-unmatch",
                              arm_rel.replace("arm0-dev.json", "arm0-dev.local.json")],
                             cwd=str(arm_file.parents[2]))
    check("arm-rename mutation bites",
          mutated != text
          and ls_renamed.returncode != 0
          and text.count(arm_rel) >= 2,
          f"mutated_refs={mutated.count('tp4-switched-arm0-dev.local.json')}")

    # B6 (round 7): every detached launcher runs the RELAYED run-step at $HOME. A relative
    # `bash experiments/.../run-step.sh` launched from $HOME dies instantly with stderr to
    # /dev/null — no log, no rc, no process (two lost launches on 2026-12-19).
    old_step = text.count("bash experiments/2026-12-17-prefill-p1a-p2-prep/scripts/run-step.sh")
    relay_lines = len(re.findall(r"nohup setsid bash ~/rt1219/run-step\.sh", text))
    check("B6: no in-checkout run-step path remains in the brief", old_step == 0, f"count={old_step}")
    check("B6: every detached launcher uses the relayed ~/rt1219/run-step.sh (exactly 3)",
          relay_lines == 3, f"count={relay_lines}")
    check("B6: 1.3 documents run-step ABSENT as expected and 3.1 relays the copy",
          "run-step ABSENT" in text and "run-step relayed" in text
          and "8f300f45c10063e630fa041189e328821bccced3a36a8cee13bdb4c27f7e0329" in text)

    # D1 (round 7): the stale-receipt isolation step must run BEFORE the first tee. Prose
    # mentions of tee (the 留痕 paragraph) do not count: the race is against an executed tee.
    iso_line = tee_line = None
    for m in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        base = text[: m.start()].count("\n")
        for j, line in enumerate(m.group(1).splitlines(), 1):
            if "| tee ~/rt1219" in line:
                tee_line = base + j + 1
                break
        if tee_line:
            break
    for idx, line in enumerate(text.splitlines(), 1):
        if "stale isolation: pre-window artifacts moved" in line:
            iso_line = idx
            break
    check("D1: stale-receipt isolation line number < first tee line number",
          iso_line is not None and tee_line is not None and iso_line < tee_line,
          f"isolation at line {iso_line}, first tee at line {tee_line}")
    check("D1: the isolation step is inside the 0.1 block (head.prev + LOCAL-stale prefix)",
          "head.prev/LOCAL-stale-" in text and "[ \"$b\" = head.prev ] && continue" in text)

    # D2 (round 7): every sh block's heredocs must balance. Line scanner: `<<'X'` opener pushes
    # tag X, a lone line exactly equal to the top tag pops it; the stack must end empty. Regex
    # pairing fails on nested PY-in-EOF, hence the scanner.
    def heredocs_balanced(block: str) -> tuple[bool, str]:
        OPEN = re.compile(r"<<'(EOF|BOOT|PY)'")
        stack = []
        opens = closers = 0
        for line in block.splitlines():
            top = stack[-1] if stack else None
            if line == top:
                closers += 1
                stack.pop()
                continue
            m = OPEN.search(line)
            if m:
                opens += 1
                stack.append(m.group(1))
        return (opens == closers and not stack), f"opens={opens} closers={closers} leftover={stack}"

    unbalanced = []
    for i, block in enumerate(blocks):
        okh, why = heredocs_balanced(block)
        if not okh:
            unbalanced.append(f"block {i + 1}: {why}")
    check("D2: every sh block's heredocs balance (scanner)", not unbalanced, "; ".join(unbalanced[:4]))
    check("D2: prose pins the extraction discipline",
          "边界映射" in text and "过语法" in text and "grep '^E='" in text)

    # N1-N4 (round 8, 2026-12-20 relay rehearsal): five defects the relay segment exposed when
    # run on the real head node (receipts/rehearsal/R0..R6). Each pin carries its own built-in
    # mutation below; every pre-existing pin is untouched.
    def _section(text: str, start: str, end: str) -> str:
        lines = text.splitlines()
        s = e = None
        for i, l in enumerate(lines):
            if s is None and l.startswith(start):
                s = i
            elif s is not None and l.startswith(end):
                e = i
                break
        return "\n".join(lines[s:e]) if s is not None and e is not None else ""

    # the D1 gate lives in the 1.3b subsection: the slice runs to 1.4, not to 1.3b
    sec13 = _section(text, "### 1.3 头节点上的只读预检", "### 1.4")
    sec33 = _section(text, "## 3.3 节点检出前进", "### 3.4")
    check("N: sections 1.3 and 3.3 located for the round-8 pins", bool(sec13) and bool(sec33),
          f"1.3={len(sec13)} chars, 3.3={len(sec33)} chars")
    WINDOW_SHA_FULL = "724e8b8a6aee82ad9b06b51bc4754d28af32b869"
    # N1 (D1): the 1.3 ancestor gate is direction-independent — --is-ancestor appears
    # exactly twice (both directions); the one-directional descend form is gone.
    n1_hits = sec13.count("--is-ancestor")
    check("N1: --is-ancestor appears exactly twice in 1.3 (both directions)", n1_hits == 2,
          f"count={n1_hits}")
    check("N1: the single-direction descend form is gone and the reverse direction is present",
          "does not descend from" not in text
          and '--is-ancestor "$SHA" 79bcacbfc6c59f7f27774a30dab8d9dacf708f76' in sec13,
          "reverse-direction ancestor check missing")
    # N2 (D5): the 3.3 segment fetches no remote (the head node has only origin, the
    # upstream author's repository, which nothing here may touch).
    check("N2: 'fetch fork' occurrences = 0 in the 3.3 segment", sec33.count("fetch fork") == 0,
          f"count={sec33.count('fetch fork')}")
    check("N2: no '+aotsukiqx/' refspec anywhere in the brief", "+aotsukiqx/" not in text,
          f"count={text.count('+aotsukiqx/')}")
    check("N2: 3.3.1 builds the thin bundle from a local refname, no remote involved",
          'git bundle create /tmp/conc-prefill.bundle "$PROD_SHA..refs/conc-prefill/head"' in sec33)
    # N5: the bundle's positive end must be the refname (a raw-SHA positive end is refused
    # by git 2.43 and 2.56 alike, and a SHA-range form means the pin no longer reads what
    # the window runs). Exactly one create line, refname positive, no SHA-range form.
    n5_creates = re.findall(r'git bundle create \S+ "\$PROD_SHA\.\.(\$WINDOW_SHA|refs/conc-prefill/head)"', sec33)
    check("N5: 3.3.1 has exactly one bundle create with a refname positive end",
          len(n5_creates) == 1 and n5_creates.count("refs/conc-prefill/head") == 1,
          f"creates={n5_creates}")
    # N6 (E2, whitelist form): the 3.3.2 per-node line is the only relay line that runs
    # git on the nodes. A blacklist (fetch/pull/remote add/…) never converges, so split
    # the line into command segments (shlex handles the line's own \" and \$(…) escapes)
    # and require every segment to be one of the sanctioned forms; anything present or
    # future fails with the offending segment printed.
    node_line = next((l for l in sec33.splitlines() if 'ssh -n $n' in l and 'git bundle verify' in l), None)
    def _n6_segments(line):
        segs, buf = [], []
        q = False
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '\\' and i + 1 < len(line):
                buf.append(line[i:i + 2])
                i += 2
                continue
            if ch == '"':
                q = not q
            if ch == ';' and not q:
                seg = ''.join(buf).strip()
                if seg:
                    segs.append(seg)
                buf = []
                i += 1
                continue
            buf.append(ch)
            i += 1
        if ''.join(buf).strip():
            segs.append(''.join(buf).strip())
        return segs
    n6_bad = []
    if node_line is None:
        n6_bad.append('per-node line not found in 3.3.2')
    else:
        inner = node_line.split('"')[1] if node_line.count('"') >= 2 else node_line
        segs = _n6_segments(inner)
        wl_exact = {'set -e',
                    'cd ~/nvmodels/spark-ds41f',
                    'git bundle verify /tmp/conc-prefill.bundle >/dev/null',
                    'git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA',
                    'git checkout -q --detach $WINDOW_SHA'}
        for seg in segs:
            if seg in wl_exact or seg.startswith('echo '):
                continue
            n6_bad.append(seg)
        for must in ('git fetch -q /tmp/conc-prefill.bundle $WINDOW_SHA',
                     'git checkout -q --detach $WINDOW_SHA'):
            if not any(s == must for s in segs):
                n6_bad.append('missing: ' + must)
    check("N6: the 3.3.2 per-node line's segments are exactly the sanctioned whitelist",
          not n6_bad, " | ".join(n6_bad[:4]))
    # N7 (E3): the head-side WINDOW_SHA forward must exist exactly once in 3.3.2 and sit
    # before bash -s; its absence is the silent no-op detach that caused abort 7.
    n7 = re.findall(r'ssh sparkeb1a "WINDOW_SHA=\$WINDOW_SHA bash -s"', sec33)
    check("N7: the 3.3.2 head-side WINDOW_SHA forward appears exactly once, before bash -s",
          len(n7) == 1, f"count={len(n7)}")
    # N8 (2026-12-20, ninth window; window-4 ruling-53 (γ) family): every variable-carrying
    # site inside the env-forwarded relays (3.3.2 / 3.4 / 5.3) must stay unescaped — the
    # head-side forward already expanded it. An escaped site receives "" on the node (the
    # silent no-op detach) or literal-compares/greps and false-aborts a correct run (the
    # green count + ABORT signature of window 4). Node-side \$(hostname) command
    # substitutions are NOT defects and are not matched here.
    n8_defects = [s for s in (
        'git fetch -q /tmp/conc-prefill.bundle \\$WINDOW_SHA',
        'git checkout -q --detach \\$WINDOW_SHA',
        'git checkout -q --detach \\$PROD_SHA',
        'grep -c "\\$WINDOW_SHA"',
        'grep -c "\\$PROD_SHA"',
        '[ "\\$HITS" = 4 ]',
        '[ "\\$ARM" = 4 ]',
        '[ "\\$DIRT" = 4 ]',
        '[ "\\$ATPROD" = 4 ]',
        '[ "\\$CLEAN" = 4 ]',
    ) if s in text]
    check("N8: no escaped variable-carrying site remains in the brief", not n8_defects,
          " | ".join(n8_defects))
    n8_want = ['git checkout -q --detach $WINDOW_SHA', 'git checkout -q --detach $PROD_SHA',
               'grep -c "$WINDOW_SHA"', 'grep -c "$PROD_SHA"', '[ "$HITS" = 4 ]', '[ "$ATPROD" = 4 ]']
    missing8 = [s for s in n8_want if s not in text]
    check("N8: the corrected unescaped sites are present", not missing8, " | ".join(missing8))
    # N3 (D3): every heredoc opener in 3.3 carries a quoted delimiter (an unquoted outer
    # delimiter expands \$X on the assembly side before the relay body ships).
    unquoted = [l.strip()[:90] for l in sec33.splitlines() if re.search(r"<<(?!')\S", l)]
    check("N3: every << opener in 3.3 is quoted", not unquoted, "; ".join(unquoted[:3]))
    check("N3: the 3.3.2 relay uses <<'RELAY' with its own closing line",
          "<<'RELAY'" in sec33 and re.search(r"^RELAY\s*$", sec33, re.M) is not None)
    # N4 (D4): the list-heads parse matches the real receipt. The real head-node output is a
    # one-line-per-ref two-column form ("<SHA> <refname>"); the brief's awk reads field 2 as
    # the refname and prints field 1. The receipt's first line re-parsed by that program must
    # be WINDOW_SHA.
    receipt = HERE / "receipts" / "rehearsal" / "R3-list-heads.txt"
    check("N4: R3 list-heads receipt is committed next to the brief", receipt.exists(), str(receipt))
    if receipt.exists():
        first = receipt.read_text().strip().splitlines()[0]
        fields = first.split()
        check("N4: receipt head line is '<WINDOW_SHA> refs/conc-prefill/head'",
              len(fields) == 2 and fields[1] == "refs/conc-prefill/head"
              and fields[0] == WINDOW_SHA_FULL, f"line={first[:80]}")
        # extract the awk program THE BRIEF carries and re-parse the receipt line with it:
        # a swapped field index (the D4 class of mistake) fails here even if the literal form
        # still matches, and any program that does not re-derive WINDOW_SHA fails too.
        bm = re.search(r"awk '([^']*)'", sec33)
        check("N4: the brief carries exactly one awk list-heads program", bm is not None)
        if bm:
            reparsed = subprocess.run(["awk", bm.group(1)], input=first, text=True,
                                      capture_output=True).stdout.strip()
            check("N4: the brief's awk program re-derives WINDOW_SHA from the receipt line",
                  reparsed == WINDOW_SHA_FULL, f"program={bm.group(1)!r} reparsed={reparsed!r}")
            check("N4: the brief pins the field-2 refname awk form",
                  '$2 == "refs/conc-prefill/head"' in bm.group(1)
                  and "{print $1}" in bm.group(1), f"program={bm.group(1)!r}")
    # B1/B2 (round 7): the prod boot gate reads the Engram lines it counts (the structural
    # defect that made reused_true=0 for ANY prod boot), and the hold-remove pgrep idiom no
    # longer appends a second 0 (`|| echo 0` yields "0\n0" when nothing matches).
    prod_block = next(b for b in blocks if "prod-boot.sh <<'BOOT'" in b)
    check("B1: prod-boot per-node fact read carries the Engram grep",
          "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" in prod_block)
    check("B1 bites: dev arm's own 4.1a read keeps its Engram grep",
          "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" in next(b for b in blocks if "cand-boot.sh <<'BOOT'" in b))
    check("B2: hold-remove pgrep uses LEFT=${LEFT:-0}, not || echo 0",
          "pgrep -fc '[h]old.py' 2>/dev/null || echo 0" not in text
          and text.count("LEFT=$(pgrep -fc '[h]old.py' 2>/dev/null); LEFT=${LEFT:-0}") >= 2)

    # stub log: everything the checks did was refused and logged
    STUB_LOG.touch()
    refused = STUB_LOG.read_text().strip()
    print("-- stub refusals logged:\n" + (refused if refused else "(none)"))
    REFUSED.append(refused)
    for name in STUBS:
        stub_path(name)  # keep the stub dir for the report
    if FAILED:
        print(f"FAILED: {len(FAILED)}")
        for f in FAILED:
            print(f"  - {f}")
        return 1
    print("ALL CHECKS PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
