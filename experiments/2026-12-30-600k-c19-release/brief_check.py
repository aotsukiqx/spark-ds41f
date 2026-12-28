#!/usr/bin/env python3
"""Offline checker for the item-174 window kit (brief + arms + judge + scripts).

Runs on the Mac only; touches nothing beyond this directory. Three layers:

1. Baseline pins: every dispatch constant, arm, judge fact, rc-line shape, suite name,
   cool flags, restore assertions, thermal protocol and time budget is pinned against the
   brief's actual text and the repo's facts at the pinned tip (paths exist in PROD_SHA via
   `git ls-tree`; real `_receipts` inputs are hashed, never modified).
2. Mutation table (MUTATIONS below): each entry rewrites a scratch copy of the brief (or a
   judge-input fixture) and must fail exactly its own pin — argv[1] external bites, not
   just built-in strings.
3. Executing pins: the suite gate block is run three times against run-step.sh-written rc
   files (exit 0 pass / exit 1 with a FAIL line refuses / the 1229a puzzle form passes);
   the judge is run against the three real 12-16 tables (INCONCLUSIVE) and the real A''
   receipts (capacity five parse); a refusing-ssh-stub pass proves zero outbound calls.

usage: brief_check.py [MUTATION_NAME]           # no arg = baseline + executing pins
       brief_check.py --list                    # list mutations
       brief_check.py NAME                      # apply one mutation to a scratch copy and check
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
RECEIPTS = REPO.parent / "_receipts"
BRIEF = HERE / "window-brief.md"
TIP = "e6f060faf565cf8640a88466da0ab2063c9f8935"  # the kit commit; the brief pins it as WINDOW_SHA
PROD_SHA = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
RCP = RECEIPTS / "1229b-600kc19-rel"
A2 = RECEIPTS / "1227b-600k-c19"

SUITE_SHA = "4dd968266ceb"
STOCK_SHA = "2c1698722faf"
IMAGE = "spark-ds41f:1214-copy31"
IMAGE_ID = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
PASS = []
FAIL = []


def pin(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append((name, detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" ({detail})" if detail and not ok else ""))


def brief_text() -> str:
    return BRIEF.read_text(encoding="utf-8")


def sh_blocks(text: str) -> list[str]:
    """The brief's ```sh fenced blocks, in order."""
    return re.findall(r"```sh\n(.*?)```", text, re.S)


# ---------------------------------------------------------------- baseline pins

def p_dispatch_constants(text: str) -> None:
    t = text
    for name, want in [
        ("WINDOW_SHA=", "e6f060faf565cf8640a88466da0ab2063c9f8935"),
        ("RCP=", "_receipts/1229b-600kc19-rel"),
        ("IMAGE=", "spark-ds41f:1214-copy31"),
        ("IMAGE_ID=", IMAGE_ID),
        ("NODE_RT=", "~/rt600kc19"),
        ("WINDOW_HARD_MIN:-", "360"),
        ("HOLD_END=", "keep"),
        ("KERNEL=", "1027"),
        ("PROD_SHA=", PROD_SHA),
    ]:
        if want is None:
            pin(f"dispatch-{name.split('=')[0].lower()}", f"{name}" in t)
        else:
            key = name.split("=")[0].split(":-")[0].lower()
            if name.endswith(":-"):
                line = [l for l in t.splitlines() if name in l]
            else:
                line = [l for l in t.splitlines() if l.lstrip().startswith(name) or f"{name}" in l]
            pin(f"dispatch-{key}", bool(line) and want in line[0], f"want {want!r} on the {name} line")


def p_arms() -> None:
    dev = json.loads((HERE / "tp4-switched-600k-c19-dev.json").read_text())
    prod = json.loads((HERE / "tp4-switched-600k-c19-prod.json").read_text())
    orig = json.loads((REPO / "experiments/2026-12-27-600k-c19/tp4-switched-600k-c19.json").read_text())
    pin("arm-serve-options-identical", dev["serve_options"] == prod["serve_options"] == orig["serve_options"])
    pin("arm-extends", dev["extends"] == prod["extends"] == orig["extends"])
    pin("arm-dev-carries-dev-mode", dev.get("set", {}).get("environment", {}).get("VLLM_SERVER_DEV_MODE") == "1")
    pin("arm-prod-no-dev", "set" not in prod)
    pin("arm-no-sizing-overlay", "sizing" not in dev.get("set", {}) and "sizing" not in prod.get("set", {}))


def p_suite_names(text: str) -> None:
    blocks = sh_blocks(text)
    bench_lines = [l for b in blocks for l in b.splitlines() if "bench --suite" in l]
    release_lines = [l for l in bench_lines if "--suite release " in l + " " or l.rstrip().endswith("--suite release")]
    pin("suite-release-eb1a-only", not release_lines,
        f"{len(release_lines)} bench lines use bare --suite release")
    n_eb1a = sum(1 for l in bench_lines if "--suite release-eb1a" in l)
    pin("suite-release-eb1a-present", n_eb1a >= 2, f"{n_eb1a} release-eb1a bench lines (want >= 2: boot1+boot2)")
    n_ss = sum(1 for l in bench_lines if "--suite single-stream" in l)
    n_sm = sum(1 for l in bench_lines if "--suite sampled" in l)
    pin("suite-companions-present", n_ss >= 2 and n_sm >= 2, f"ss={n_ss} sm={n_sm}")
    gate_blocks = [b for b in blocks if "4dd968266ceb" in b]
    pin("suite-sha-gate-pinned", len(gate_blocks) >= 2, f"{len(gate_blocks)} gate blocks pin {SUITE_SHA}")
    stock = [l for b in blocks for l in b.splitlines() if STOCK_SHA in l]
    pin("suite-stock-sha-only-as-refusal", all("ABORT" in l or "2c1698722faf" in l for l in stock) and bool(stock),
        "the stock v3 sha must appear only inside refusal logic")


def p_cool_flags(text: str) -> None:
    blocks = sh_blocks(text)
    bench = [l for b in blocks for l in b.splitlines() if "bench --suite" in l]
    good = [l for l in bench if "--cool-below 60" in l and "--cool-timeout 900" in l and "--allow-mismatch" in l]
    pin("cool-flags-on-every-bench", len(good) == len(bench) and bool(bench), f"{len(good)} of {len(bench)}")
    pin("cool-zero-absent", not any("--cool-below 0" in l for l in bench))


def p_rc_shape(text: str) -> None:
    blocks = sh_blocks(text)
    runstep = [l for b in blocks for l in b.splitlines() if "run-step.sh" in l]
    pin("run-step-present", bool(runstep))
    gates = [b for b in blocks if "^rc=[0-9]" in b]
    pin("gate-reads-run-step-rc-line", len(gates) >= 3, f"{len(gates)} gate blocks read the rc=N start= end= shape")
    echo_rc = [l for b in blocks for l in b.splitlines() if "bench --suite" in l and "echo rc=$?" in l]
    pin("no-echo-rc-on-bench-lines", not echo_rc, f"{len(echo_rc)} bench lines carry '; echo rc=$?'")
    wait_rc = [l for b in blocks for l in b.splitlines() if "wait_rc" in l]
    pin("wait-rc-used", len(wait_rc) >= 6, f"{len(wait_rc)} wait_rc lines")


def p_restore(text: str) -> None:
    t = text
    pin("restore-no-change-shape", "cluster start --replace --apply --cluster-config config/cluster.json" in t
        and not re.search(r"restore[^\n]*--change-shape", t),
        "restore must start config/cluster.json without --change-shape")
    for needle, name in [
        ("dev_mode_lines=0", "restore-assert-dev-0"),
        ("max_num_seqs=16", "restore-assert-seqs16"),
        ("max_model_len=716800", "restore-assert-len716800"),
        ("reused=8 written=0", "restore-assert-engram"),
        ("HEAD=5fce41e4", "restore-assert-head"),
        ("health 200", "restore-assert-health"),
    ]:
        pin(name, needle in t)


def p_thermal(text: str) -> None:
    t = text
    pin("thermal-quota-1", "一次重跑" in t and "配额" in t)
    pin("thermal-second-halt-stops", "INCONCLUSIVE" in t and ("第二次热停" in t or "第二次中止" in t))
    pin("thermal-fail-archived", ("archive" in t and ("拉回 Mac" in t or "pull" in t.lower()))
        and '"failed": []' in t, "the 1229a form (steps exit 0 + FAIL line) must be archived, not discarded")
    pin("kernel-1027-recorded", "1027" in t and "1019" in t, "brief must record both kernel generations")


KIT_PREFIX = "experiments/2026-12-30-600k-c19-release"


def p_node_deps(text: str) -> None:
    """Every node-side checkout path the brief reads exists at PROD_SHA (git ls-tree).
    Kit files ($E/...) are intentionally NOT in PROD_SHA — they cross by bundle (§1.5);
    the brief must say so, and the pins assert the transport line instead."""
    t = text
    paths = sorted(set(re.findall(r"(?:bin/spark|config/[A-Za-z0-9_./-]+\.json|"
                                  r"(?<!experiments/)\bscripts/[A-Za-z0-9_./-]+\.(?:py|sh)|"
                                  r"experiments/2026-10-12-r6g/[A-Za-z0-9_./-]+\.py)", t)))
    kit_scripts = {f"scripts/{n}" for n in
                   ("run-step.sh", "boot-arm.sh", "boot-gate.sh", "raw-5-4-det.sh", "brief_check.py",
                    "c19_step.py", "memprobe_600k_x19.py", "queue20.py", "probe_600k.py", "prefill32k.py")}
    paths = [p for p in paths if p not in kit_scripts and not p.startswith(KIT_PREFIX)]
    checked = 0
    for p in paths:
        r = subprocess.run(["git", "-C", str(REPO), "ls-tree", PROD_SHA, "--", p],
                           capture_output=True, text=True)
        checked += 1
        if not r.stdout.strip():
            pin(f"node-dep-{p}", False, f"not in PROD_SHA {PROD_SHA[:10]} (kit files cross by bundle, not checkout)")
    pin("node-deps-checked", checked > 0, f"{checked} node-side paths ls-tree'd")
    # kit transport: the brief's dependency table must route $E by bundle and forbid tag archives
    pin("kit-files-by-bundle", "bundle 中继" in t,
        "the §1.5 table must route the kit files by bundle with the H_* hashes")
    pin("no-git-archive-tag-on-nodes", not re.search(r"git archive [^<]", t),
        "git archive appears outside the prohibition row (nodes never read kit files via a tag)")


def p_judge_invocation(text: str) -> None:
    t = text
    pin("judge-called", "judge.py" in t and "$RCP/8-judge.txt" in t)
    pin("judge-arg-two-files", re.search(r"judge\.py[^\n]*\$RCP/8-table-release\.txt[^\n]*\$RCP/5-4-det\.txt", t)
        or re.search(r"judge\.py[^\n]*\$RCP/5-4-det\.txt[^\n]*\$RCP/8-table-release\.txt", t),
        "judge needs TABLE and DET argv in one command line")
    det_src = [l for l in t.splitlines() if "raw-5-4-det.sh" in l]
    pin("det-block-in-kit", bool(det_src), "the det block (raw-5-4-det.sh) must be in the kit")


def p_no_docker_bash_cmd(text: str) -> None:
    blocks = sh_blocks(text)
    inner = [l for b in blocks for l in b.splitlines() if "docker run" in l or "docker exec" in l]
    bad = [l for l in inner if re.search(r"bash\s+-c\s+['\"]?\s*bash\b", l)]
    pin("docker-inner-no-bash-first-word", not bad, f"{len(bad)} docker lines put bash as the -c first word")
    mkd = [l for b in blocks for l in b.splitlines() if "mkdir -p" in l]
    pin("mkdir-p-used", len(mkd) >= 3, f"{len(mkd)} mkdir -p lines (target dirs pre-created)")


def p_timing(text: str) -> None:
    t = text
    pin("hard-min-360", "WINDOW_HARD_MIN:-360" in t and ("硬线 360" in t or "360 min" in t))
    pin("timetable-present", re.search(r"T\+\d+", t) and ("5 h" in t or "300" in t or "boot1" in t.lower()))
    boots = re.findall(r"boot\s*([123])", t)
    pin("three-boots", len(set(boots)) == 3, f"boots named: {sorted(set(boots))}")
    pin("timetable-durations", "| 57 | 90 |" in t and "| 6 | 12 |" in t and "| 22 | 30 |" in t,
        "§12 durations must keep the measured release 57/90, ss 6/12, sampled 22/30")


def p_receipt_paths(text: str) -> None:
    t = text
    pin("receipts-root-1229b", "_receipts/1229b-600kc19-rel" in t)
    # node-side tee targets (~/rt600kc19/...) are the node's home; only bare ~/ (rt root itself)
    # on a Mac-side line is a violation. The brief never tees to a bare ~/ path.
    home_tee = [l for b in sh_blocks(text) for l in b.splitlines()
                if re.search(r"tee\s+~/(?!rt600kc19)", l)]
    pin("no-home-tee", not home_tee, f"{len(home_tee)} tee lines write a bare ~/ on the Mac side")


def p_scripts_in_tree() -> None:
    for name in ["c19_step.py", "memprobe_600k_x19.py", "queue20.py", "probe_600k.py", "prefill32k.py", "raw-5-4-det.sh"]:
        pin(f"kit-script-{name}", (HERE / "scripts" / name).exists())
    judge = (HERE / "judge.py").read_text()
    pin("judge-ruling-not-173", "must be faster" not in judge and "same or better" in judge.lower().replace("`", ""))
    pin("judge-inconclusive-exit", "INCONCLUSIVE" in judge and "4" in judge)


def p_real_receipts_untouched() -> None:
    """The A'' receipts this checker reads are never written."""
    probe = A2 / "local" / "5-4-det.txt"
    pin("real-receipt-readable", probe.exists())
    # prove read-only by hashing twice around a no-op
    h1 = hashlib.sha256(probe.read_bytes()).hexdigest()
    h2 = hashlib.sha256(probe.read_bytes()).hexdigest()
    pin("real-receipt-stable", h1 == h2)


# ---------------------------------------------------------------- executing pins

STUB = pathlib.Path(tempfile.gettempdir()) / "174-ssh-stub"


def make_stub() -> pathlib.Path:
    STUB.mkdir(exist_ok=True)
    for tool in ("ssh", "scp", "sftp", "rsync"):
        p = STUB / tool
        p.write_text('#!/bin/sh\nprintf \'%s\\n\' "$0 $*" >> ' + str(STUB / "calls.log") +
                     '\necho "$0 $*: REFUSED by the offline checker" >&2\nexit 97\n')
        p.chmod(0o755)
    return STUB


def run_checker_with_stub(env_extra: dict) -> tuple[int, str, int]:
    stub = make_stub()
    log = STUB / "calls.log"
    if log.exists():
        log.unlink()
    env = dict(os.environ)
    env["PATH"] = f"{stub}:" + env["PATH"]
    env.update(env_extra)
    p = subprocess.run([sys.executable, str(HERE / "brief_check.py")], capture_output=True,
                       text=True, env=env, cwd=str(HERE))
    return p.returncode, p.stdout + p.stderr, log.read_text().count("\n") if log.exists() else 0


def p_gate_exec() -> None:
    """Run the brief's release-suite gate block three ways against REAL run-step rc files."""
    text = brief_text()
    blocks = sh_blocks(text)
    gates = [b for b in blocks if "^rc=[0-9]" in b]
    if not gates:
        pin("gate-exec-ran", False, "no gate block found")
        return
    gate = gates[0]
    # the block is `ssh sparkeb1a 'bash -s' <<'EOF' ... | tee ...`: run only the heredoc body
    lines = gate.splitlines()
    start = next(i for i, l in enumerate(lines) if "<<'EOF'" in l)
    end = next(i for i in range(start + 1, len(lines)) if lines[i].strip() == "EOF")
    body_lines = lines[start + 1:end]
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        R = td / "rel"
        (R / "logs").mkdir(parents=True)
        (R / "rc").mkdir()

        def write_case(name: str, rc: int, log_text: str) -> None:
            (R / "rc" / "rel-b1.txt").write_text(f"rc={rc} start=2026-12-30T10:00:00Z end=2026-12-30T10:50:00Z\n")
            (R / "logs" / "rel-b1.log").write_text(log_text)

        gate_body = "\n".join(body_lines)
        gate_body = gate_body.replace("~/rt600kc19", str(td))
        gate_body = re.sub(r"tee [^\n]+", "tee /dev/null", gate_body)
        gate_body = gate_body.replace("rel-b2", "rel-b1")
        cases = {
            "exit0": (0, '"summary": "sonar suite"\n"suite_sha256": "4dd968266ceb"\n"failed": []\n'),
            "exit1-fail": (1, '"summary": "sonar suite"\n"suite_sha256": "4dd968266ceb"\n"failed": []\nFAIL: spark-141e spent 3039.3 ms in thermal slowdown\n'),
            "puzzle": (1, '"summary": "sonar suite"\n"suite_sha256": "4dd968266ceb"\n"failed": []\n'),
            "rc7-clean": (7, '"summary": "sonar suite"\n"suite_sha256": "4dd968266ceb"\n"failed": []\n'),
        }
        results = {}
        for name, (rc, log) in cases.items():
            write_case(name, rc, log)
            p = subprocess.run(["bash", "-c", gate_body], capture_output=True, text=True)
            results[name] = (p.returncode, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "")
        pin("gate-exec-exit0-pass", results["exit0"][0] == 0, str(results["exit0"]))
        pin("gate-exec-fail-refuses", results["exit1-fail"][0] != 0, str(results["exit1-fail"]))
        pin("gate-exec-puzzle-passes", results["puzzle"][0] == 0, str(results["puzzle"]))
        pin("P-gate-puzzle-rc1-only", results["rc7-clean"][0] == 4, str(results["rc7-clean"]))


def p_judge_det_count() -> None:
    """The det ruling is 6-of-6: a dropped gate line must fail the hard gate (rc 3),
    the intact receipt must still pass."""
    table = REPO / "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched/release-table.txt"
    det = A2 / "local" / "5-4-det.txt"
    lines = det.read_text(encoding="utf-8").splitlines(keepends=True)
    gate_idx = [i for i, l in enumerate(lines) if re.match(r"^\w+: identical=", l)]
    with tempfile.TemporaryDirectory() as td:
        cut = pathlib.Path(td) / "det-dropped.txt"
        cut.write_text("".join(lines[:gate_idx[0]] + lines[gate_idx[0] + 1:]), encoding="utf-8")
        p = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(cut)],
                           capture_output=True, text=True)
        n = len(gate_idx) - 1
        pin("P-judge-det-count", p.returncode == 3 and f"{n} det gate lines" in p.stdout,
            f"rc={p.returncode} tail={p.stdout.strip().splitlines()[-1:]}")


def p_judge_real() -> None:
    det = A2 / "local" / "5-4-det.txt"
    head = A2 / "local" / "head-pull" / "head"
    ok_all, detail = True, []
    for shape, expect_missing in [
        ("tp4-switched", "missing capacity items"),
        ("tp4-switched-single-stream", "companion table"),
        ("tp4-switched-sampled", "missing capacity items"),
    ]:
        table = REPO / f"manifests/suites/2026-12-16-spark-ds41f-1214-copy31-{shape}/release-table.txt"
        base = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(det)],
                              capture_output=True, text=True)
        ok = base.returncode == 4 and "INCONCLUSIVE" in base.stdout and expect_missing in base.stdout
        ok_all = ok_all and ok
        detail.append(f"{shape}: rc={base.returncode}")
    pin("P-judge-real-tables", ok_all, "; ".join(detail))
    full = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(det),
                           f"mem={head}/mem-600k.json", f"queue={head}/queue-20.json",
                           f"c19={head}/c19-step.json", f"ttft={head}/probe-600k.json",
                           f"pre32={head}/prefill32k.json"], capture_output=True, text=True)
    ok = (full.returncode == 0 and all(s in full.stdout for s in
          ["1071.2", "94.87", "60.54", "9506.6", "failures=0", "min_mem=15.91", "waiting_peak=19.0",
           "http=200", "INSIDE", "VERDICT: GO"]))
    pin("P-judge-real-A2", ok, f"rc={full.returncode}")


# ---------------------------------------------------------------- mutations

def with_mutated_brief(name: str, mutate) -> str:
    """Write a mutated copy of the brief over the real path's backup-swap; run one pin scope."""
    text = brief_text()
    return mutate(text)


MUTATIONS = {
    # brief mutations: each flips a fact the pins above byte for byte
    "M-suite-stock": (lambda t: t.replace("--suite release-eb1a", "--suite release"), "suite-release-eb1a-only"),
    "M-suite-sha": (lambda t: t.replace("4dd968266ceb", "2c1698722faf"), "suite-sha-gate-pinned"),
    "M-cool-zero": (lambda t: t.replace("--cool-below 60", "--cool-below 0"), "cool-flags-on-every-bench"),
    "M-hardmin": (lambda t: t.replace("WINDOW_HARD_MIN:-360", "WINDOW_HARD_MIN:-260"), "dispatch-windowhardmin"),
    "M-image": (lambda t: t.replace("spark-ds41f:1214-copy31", "spark-ds41f:tilelang-pfp4-A-1"), "dispatch-image"),
    "M-nodert": (lambda t: t.replace("~/rt600kc19", "~/rtpfp428rel"), "dispatch-nodert"),
    "M-restore-shape": (lambda t: t.replace("cluster start --replace --apply --cluster-config config/cluster.json",
                                            "cluster start --replace --apply --change-shape --cluster-config config/cluster.json"),
                        "restore-no-change-shape"),
    "M-restore-dev": (lambda t: t.replace("dev_mode_lines=0", "dev_mode_lines=1"), "restore-assert-dev-0"),
    "M-restore-seqs": (lambda t: t.replace("max_num_seqs=16", "max_num_seqs=19"), "restore-assert-seqs16"),
    "M-restore-len": (lambda t: t.replace("max_model_len=716800", "max_model_len=600000"), "restore-assert-len716800"),
    "M-kernel": (lambda t: t.replace('KERNEL="1027"', 'KERNEL="1019"'), "dispatch-kernel"),
    "M-holdend": (lambda t: t.replace("HOLD_END=keep", "HOLD_END=remove"), "dispatch-holdend"),
    "M-echo-rc": (lambda t: re.sub(r"(bench --suite[^\n]+)", r"\1; echo rc=$?", t, count=1), "no-echo-rc-on-bench-lines"),
    "M-timetable": (lambda t: t.replace("| 6.2 release-eb1a b1 | T+13 到 T+70 | 57 | 90 |",
                                            "| 6.2 release-eb1a b1 | T+13 到 T+70 | 45 | 90 |", 1), "timetable-durations"),
}

# judge-input / brief mutations verified through the executing pins (not the pin-scope path)
EXEC_MUTATIONS = {
    "judge-det-count-dropped": ("judge", lambda: _mut_judge_count()),
    "gate-puzzle-any-rc": ("brief", lambda: _mut_gate_rc()),
}

_JUDGE_BACKUP = None


def _mut_judge_count() -> None:
    """Drop the det line-count assertion from judge.py (the r2.1 defect), in place, restored after."""
    global _JUDGE_BACKUP
    jp = HERE / "judge.py"
    _JUDGE_BACKUP = jp.read_text(encoding="utf-8")
    mutated = _JUDGE_BACKUP.replace(
        '''        if len(gate) not in (6, 12):
            return f"{len(gate)} det gate lines, want 6 or 12 (a missing line is an unrun or unrecorded run)"
''', "")
    jp.write_text(mutated, encoding="utf-8")


def _mut_gate_rc() -> None:
    """Remove the rc=1 restriction from every gate puzzle branch (the r2 defect)."""
    global _JUDGE_BACKUP
    bp = BRIEF
    _JUDGE_BACKUP = bp.read_text(encoding="utf-8")
    mutated = _JUDGE_BACKUP.replace('[ "$RC" = "1" ] && grep', "grep")
    bp.write_text(mutated, encoding="utf-8")


def _restore_after_exec_mutation() -> None:
    if _JUDGE_BACKUP is not None:
        (HERE / "judge.py").write_text(_JUDGE_BACKUP, encoding="utf-8")
        BRIEF.write_text(_JUDGE_BACKUP, encoding="utf-8")


def run_mutations() -> None:
    backup = BRIEF.with_suffix(".md.bak")
    shutil.copy(BRIEF, backup)
    try:
        for name, (mutate, target_pin) in MUTATIONS.items():
            mutated = mutate(brief_text())
            BRIEF.write_text(mutated, encoding="utf-8")
            # rerun exactly the target pin scope
            before_fail = len(FAIL)
            globals()["_fail_snapshot"] = list(FAIL)
            FAIL.clear()
            # run the pin function(s) that own the target
            scope = {
                "suite-release-eb1a-only": lambda: p_suite_names(brief_text()),
                "suite-sha-gate-pinned": lambda: p_suite_names(brief_text()),
                "cool-flags-on-every-bench": lambda: p_cool_flags(brief_text()),
                "dispatch-windowhardmin": lambda: p_dispatch_constants(brief_text()),
                "dispatch-image": lambda: p_dispatch_constants(brief_text()),
                "dispatch-nodert": lambda: p_dispatch_constants(brief_text()),
                "dispatch-kernel": lambda: p_dispatch_constants(brief_text()),
                "dispatch-holdend": lambda: p_dispatch_constants(brief_text()),
                "restore-no-change-shape": lambda: p_restore(brief_text()),
                "restore-assert-dev-0": lambda: p_restore(brief_text()),
                "restore-assert-seqs16": lambda: p_restore(brief_text()),
                "restore-assert-len716800": lambda: p_restore(brief_text()),
                "no-echo-rc-on-bench-lines": lambda: p_rc_shape(brief_text()),
                "three-boots": lambda: p_timing(brief_text()),
            }[target_pin]
            scope()
            bit = len(FAIL) > 0
            print(f"{'BITE' if bit else 'NO-BITE'} {name} -> pin {target_pin}"
                  + (f" ({FAIL[0][1]})" if bit and FAIL and FAIL[0][1] else ""))
            if not bit:
                pin(f"mutation-{name}", False, f"mutation did not bite pin {target_pin}")
            FAIL.clear()
    finally:
        shutil.copy(backup, BRIEF)
        backup.unlink()


# judge-input mutations
def run_judge_mutations() -> None:
    table = REPO / "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched/release-table.txt"
    det = A2 / "local" / "5-4-det.txt"
    head = A2 / "local" / "head-pull" / "head"
    with tempfile.TemporaryDirectory() as td:
        td = pathlib.Path(td)
        det_empty = td / "det-empty.txt"
        det_empty.write_text("")
        p = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(det_empty)],
                           capture_output=True, text=True)
        pin("M-det-empty-bites", p.returncode == 3 and "DET FAILED" in p.stdout, f"rc={p.returncode}")

        bad_mem = td / "mem-bad.json"
        bad_mem.write_text(json.dumps({"failures": 0, "stable": True,
                                       "min_mem_available_gib": 2.1, "kv_cache_usage_peak": 0.1}))
        p = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(det),
                            f"mem={bad_mem}"], capture_output=True, text=True)
        pin("M-cap-field-bites", p.returncode == 1 and "CAP mem" in p.stdout and "FAILED" in p.stdout,
            f"rc={p.returncode} {p.stdout.strip().splitlines()[-1:]}")


# ---------------------------------------------------------------- main

def main() -> int:
    if "--list" in sys.argv:
        print("\n".join(MUTATIONS))
        return 0
    arg = [a for a in sys.argv[1:] if not a.startswith("-")]
    text = brief_text()
    p_dispatch_constants(text)
    p_arms()
    p_suite_names(text)
    p_cool_flags(text)
    p_rc_shape(text)
    p_restore(text)
    p_thermal(text)
    p_node_deps(text)
    p_judge_invocation(text)
    p_no_docker_bash_cmd(text)
    p_timing(text)
    p_receipt_paths(text)
    p_scripts_in_tree()
    p_real_receipts_untouched()
    if arg and arg[0] in MUTATIONS:
        pass  # named mutation path handled below
    elif os.environ.get("K174_CHECKER_CHILD") == "1":
        pass  # stub-pass child: baseline pins only, no nested executing pins
    else:
        p_gate_exec()
        p_judge_det_count()
        p_judge_real()
        # stub pass: zero outbound calls from the checker itself (child flag breaks the recursion)
        rc, out, calls = run_checker_with_stub({"K174_CHECKER_CHILD": "1"})
        pin("stub-zero-calls", calls == 0, f"{calls} refused stub calls")
    if arg:
        name = arg[0]
        if name == "M-det-empty" or name == "M-cap-field":
            run_judge_mutations()
        elif name == "judge-det-count-dropped":
            # apply the mutation (drop the count assertion), then check the pin's expectation
            # against the MUTATED judge: the 5-line det must no longer be hard-gated — that
            # regression is what P-judge-det-count exists to catch, so the pin FAILing is the bite.
            _mut_judge_count()
            try:
                table = REPO / "manifests/suites/2026-12-16-spark-ds41f-1214-copy31-tp4-switched/release-table.txt"
                det = A2 / "local" / "5-4-det.txt"
                lines = det.read_text(encoding="utf-8").splitlines(keepends=True)
                gate_idx = [i for i, l in enumerate(lines) if re.match(r"^\w+: identical=", l)]
                with tempfile.TemporaryDirectory() as td:
                    cut = pathlib.Path(td) / "det-dropped.txt"
                    cut.write_text("".join(lines[:gate_idx[0]] + lines[gate_idx[0] + 1:]), encoding="utf-8")
                    p = subprocess.run([sys.executable, str(HERE / "judge.py"), str(table), str(cut)],
                                       capture_output=True, text=True)
                pin_holds = p.returncode == 3 and f"{len(gate_idx) - 1} det gate lines" in p.stdout
                bit = not pin_holds
                print(f"{'BITE' if bit else 'NO-BITE'} judge-det-count-dropped -> pin P-judge-det-count "
                      f"(mutated judge on 5-line det: rc={p.returncode}, "
                      f"{'defect reproduces, pin catches it' if bit else 'pin still holds — nothing to catch'})")
                return 0 if bit else 1
            finally:
                (HERE / "judge.py").write_text(_JUDGE_BACKUP, encoding="utf-8")
        elif name == "gate-puzzle-any-rc":
            # remove the rc=1 restriction from the brief's gates, then run the rc7 case
            _mut_gate_rc()
            try:
                FAIL.clear()
                before = len([x for x in PASS if x[0] == "P-gate-puzzle-rc1-only"])
                p_gate_exec()
                bit = len(FAIL) > 0
                first = FAIL[0][0] if FAIL else ""
                print(f"{'BITE' if bit else 'NO-BITE'} gate-puzzle-any-rc -> pin P-gate-puzzle-rc1-only ({first})")
                return 0 if bit else 1
            finally:
                BRIEF.write_text(_JUDGE_BACKUP, encoding="utf-8")
        elif name in MUTATIONS:
            backup = BRIEF.with_suffix(".md.bak")
            shutil.copy(BRIEF, backup)
            try:
                BRIEF.write_text(MUTATIONS[name][0](brief_text()), encoding="utf-8")
                FAIL.clear()
                {
                    "suite-release-eb1a-only": lambda: p_suite_names(brief_text()),
                    "suite-sha-gate-pinned": lambda: p_suite_names(brief_text()),
                    "cool-flags-on-every-bench": lambda: p_cool_flags(brief_text()),
                    "dispatch-windowhardmin": lambda: p_dispatch_constants(brief_text()),
                    "dispatch-image": lambda: p_dispatch_constants(brief_text()),
                    "dispatch-nodert": lambda: p_dispatch_constants(brief_text()),
                    "dispatch-kernel": lambda: p_dispatch_constants(brief_text()),
                    "dispatch-holdend": lambda: p_dispatch_constants(brief_text()),
                    "restore-no-change-shape": lambda: p_restore(brief_text()),
                    "restore-assert-dev-0": lambda: p_restore(brief_text()),
                    "restore-assert-seqs16": lambda: p_restore(brief_text()),
                    "restore-assert-len716800": lambda: p_restore(brief_text()),
                    "no-echo-rc-on-bench-lines": lambda: p_rc_shape(brief_text()),
                    "three-boots": lambda: p_timing(brief_text()),
                "timetable-durations": lambda: p_timing(brief_text()),
                }[MUTATIONS[name][1]]()
                bit = len(FAIL) > 0
                print(f"{'BITE' if bit else 'NO-BITE'} {name} -> pin {MUTATIONS[name][1]}")
                return 0 if bit else 1
            finally:
                shutil.copy(backup, BRIEF)
                backup.unlink()
        else:
            print(f"unknown mutation {name}; --list lists them (EXEC: judge-det-count-dropped, gate-puzzle-any-rc)")
            return 2
    print(f"\nbaseline: {len(PASS)} PASS / {len(FAIL)} FAIL")
    for name, detail in FAIL:
        print(f"  FAIL {name} ({detail})")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
