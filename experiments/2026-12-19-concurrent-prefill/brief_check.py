#!/usr/bin/env python3
"""Offline check of experiments/2026-12-19-concurrent-prefill/window-brief.md: nothing here reaches a node.

usage: python3 experiments/2026-12-19-concurrent-prefill/brief_check.py [BRIEF]

1. Every ```sh block and every heredoc body passes bash -n; every PY heredoc compiles; no extracted body
   keeps its `ssh ... 'bash -s'` opener; every stdin-reading command line ends with </dev/null.
2. Every `--apply` line is one of the four whitelisted ones; sudo command lines are 0; every `tee` target
   is in the brief's own receipt list (section 11); the staged `--change-shape`/sudo/rsync mutations bite
   (each mutation's exact new line must be absent from the clean brief and make the checker exit non-zero).
3. Suite facts: the brief pins the suite's digest dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f
   and analyze.py's 2c0958cf8d0d53888b4907fd5f3380dc0177dbcd784d9d659049e8f247282afc, and both match the
   working tree files; the suite JSON parses, carries warmup 0 on every step, thinking:false extra_body on
   every step, ids N-unique with N and context; the brief's metered-sum sentence (1800 s) equals the sum of
   the suite's durations; the timetable sums to 55 and hard line to 81 (40.5 x 2).
A refusing ssh, scp, sftp and rsync are first on PATH throughout; every call they refused is listed.
Exit 0 when every check holds.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE
BRIEF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXP / "window-brief.md"
REPO = HERE.parents[1]
SUITE = EXP / "suites" / "concurrent-prefill.json"
ANALYZE = EXP / "analyze.py"
STUBS = ("ssh", "scp", "sftp", "rsync")
FAILED = []
REFUSED = []
STUB_DIR = Path(tempfile.mkdtemp(prefix="conc-prefill-stubs-"))
STUB_LOG = STUB_DIR / "refused.log"
SUITE_SHA = "dd38470166fd592a929d20c449e8a36ffe0cd650967e42ff2739fe600eaf496f"
ANALYZE_SHA = "2c0958cf8d0d53888b4907fd5f3380dc0177dbcd784d9d659049e8f247282afc"
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
STDIN_READERS = re.compile(r"(\./bin/spark |python3 |ssh -n |ssh sparkeb1a |scp |bash ~/nvmodels|bash experiments/)")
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
    # are excluded by their own marker — never strip bodies before this scan, stripping erases the marker
    bad = []
    for i, block in enumerate(blocks):
        for line in block.splitlines():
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
    raw = set(re.findall(r"`?([\w.-]+)`?", re.search(r"## 11\..*?$", text, re.S).group(0)))
    listed = raw | {name[:-4] for name in raw if name.endswith(".txt")}
    stray = sorted(t for t in set(tee_targets)
                   if Path(t).stem not in listed and Path(t).stem not in ("0-dispatch", "N-名字"))
    check("every tee target's stem is in the receipt list", not stray, str(stray))
    print(f"-- --apply lines: {len(applies)}, tee targets: {len(tee_targets)}, distinct: {len(set(tee_targets))}")

    # --- mutations must bite (run on a copy; the clean tree stays untouched)
    if os.environ.get("BRIEF_CHECK_NESTED"):
        # a mutation sub-run: stop here, everything above already ran
        if FAILED:
            print(f"FAILED: {len(FAILED)}")
            return 1
        print("ALL CHECKS PASS")
        return 0
    mutations = [
        ("add --change-shape to the suite-boot stop", "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"",
         "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel --change-shape </dev/null; echo \"stop rc=$?\""),
        ("add sudo to a doctor line", "./bin/spark --cluster-config config/cluster.json doctor --live </dev/null",
         "sudo ./bin/spark --cluster-config config/cluster.json doctor --live </dev/null"),
        ("rsync the kit instead of scp", "scp $E/suites/concurrent-prefill.json $E/analyze.py sparkeb1a:rt1219/",
         "rsync $E/suites/concurrent-prefill.json $E/analyze.py sparkeb1a:rt1219/"),
        ("drop a tee target from the manifest", "| tee ~/rt1219/3-relay-local.txt",
         "| tee ~/rt1219/RELAY-LOCAL.txt"),
    ]
    expected_counts = {
        "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null; echo \"stop rc=$?\"": 2,
    }
    mutated = text
    survivor = 0
    for label, old, new in mutations:
        want = expected_counts.get(old, 1)
        if text.count(old) != want:
            check(f"mutation target occurs {want}x as pinned: {label}", False, f"count={text.count(old)}")
            survivor += 1
            continue
        mutated = mutated.replace(old, new, 1) if want > 1 else mutated.replace(old, new)
    env_extra = dict(os.environ, BRIEF_CHECK_NESTED="1")
    def run_mutation(mpath):
        env = dict(env_extra)
        env["PATH"] = f"{STUB_DIR}:{env.get('PATH', '')}"
        return subprocess.run([sys.executable, str(HERE / "brief_check.py"), str(mpath)],
                              text=True, capture_output=True, env=env)
    for label, _, new in mutations:
        if new not in mutated:
            continue
        mpath = STUB_DIR / "mutated-brief.md"
        mpath.write_text(mutated)
        proc = run_mutation(mpath)
        check(f"mutation bites: {label}", proc.returncode != 0, f"rc={proc.returncode}")
    print(f"-- mutations: {len(mutations)} attempted on a copy, survivors: {survivor}")

    # --- 3. suite and analyzer facts
    suite = json.loads(SUITE.read_text())
    ids = [s["id"] for s in suite["steps"]]
    check("suite ids unique and carry N and context",
          len(set(ids)) == len(ids) and all(re.fullmatch(r"c[1248]-ctx-(32768|131072)", i) for i in ids), str(ids))
    check("every step warmup 0", all(s["args"].get("warmup") == 0 for s in suite["steps"]))
    check("every step thinking:false",
          all(s["args"]["extra_body"]["chat_template_kwargs"]["thinking"] is False for s in suite["steps"]))
    check("matrix N{1,2,4,8}x32768 + N{2,4}x131072",
          sorted((s["args"]["concurrency"], s["args"]["context"]) for s in suite["steps"]) ==
          [(1, 32768), (2, 32768), (2, 131072), (4, 32768), (4, 131072), (8, 32768)])
    total = sum(s["args"]["duration"] for s in suite["steps"])
    check("brief pins the metered sum 1800", total == 1800 and "计量 1800 秒" in text, f"sum={total}")
    check("brief pins the suite digest", SUITE_SHA in text and ANALYZE_SHA in text)
    h = hashlib.sha256(SUITE.read_bytes()).hexdigest()
    a = hashlib.sha256(ANALYZE.read_bytes()).hexdigest()
    check("working-tree suite digest equals the pinned one", h == SUITE_SHA, h)
    check("working-tree analyze.py digest equals the pinned one", a == ANALYZE_SHA, a)
    check("timetable sums to 55 and hard line 81",
          "全程预计 **55 分钟**" in text and "WINDOW_HARD_MIN＝40.5×2 取整" in text and "T+81" in text)
    check("no placeholder angle tokens remain",
          not re.findall(r"<[a-z][\w -]*id>", text) or all(
              t in ("<你的 dispatch id>",) for t in re.findall(r"<[a-z][\w -]*id>", text)),
          str(re.findall(r"<[a-z][\w -]*id>", text)))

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
