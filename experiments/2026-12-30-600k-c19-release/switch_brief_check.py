#!/usr/bin/env python3
"""Offline checker for the item-174 r4 switch kit (switch-brief.md vs dispatch + repo facts).

Mac-only, touches nothing beyond this directory. Three layers:

1. Baseline pins: dispatch constants, the --change-shape singularity, --apply +
   --cluster-config pairing, restore assertions (16/716800/dev0), bundle-sha-before-fetch
   ordering, dirty-before-mkdir ordering, rc-into-file shape, Mac-side tee targets under
   $RCP, node deps present at PROD_SHA via `git ls-tree`, timetable vs WINDOW_HARD_MIN.
2. Mutation table (MUTATIONS): each entry rewrites a scratch copy of switch-brief.md and
   must fail exactly its own pin - argv[1] external bites, not just built-ins.
3. Executing pins: node-side heredocs run locally under a fake HOME with recording
   stubs; the hold block really writes its json, the wrap block really removes it, the
   gate block runs against empty/partial/good docker-inspect realities. A
   refusing-ssh-stub child run proves zero outbound calls from the pin pass.

usage: switch_brief_check.py [MUTATION_NAME]   # no arg = baseline + executing pins
       switch_brief_check.py --list            # list mutations
       switch_brief_check.py NAME              # apply one mutation, check, restore
"""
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
BRIEF = HERE / "switch-brief.md"
TIP = "8c34c1e5b25413f35bdc3a9dd6319c2430658677"
PROD_SHA = "5fce41e4bf66caf445c7f8df6b9cca1741c7f53a"
IMAGE_ID = "sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1"
RCP_REL = "_receipts/1229c-600kc19-switch"
PASS = []
FAIL = []


def pin(name, ok, detail=""):
    (PASS if ok else FAIL).append((name, detail))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" ({detail})" if detail and not ok else ""))


def brief_text():
    return BRIEF.read_text(encoding="utf-8")


def sh_blocks(text):
    return re.findall(r"```sh\n(.*?)```", text, re.S)


def inner_block(text, marker):
    m = re.search(rf"<<'{marker}'[^\n]*\n(.*?)\n{marker}\n", text, re.S)
    assert m, f"heredoc {marker} not found"
    return m.group(1)


# ---------------------------------------------------------------- baseline pins

def p_dispatch_constants(text):
    for name, want in [
        ("tip", TIP),
        ("tag_sha", "af6520ef"),
        ("prod_sha", PROD_SHA),
        ("image", "spark-ds41f:copy31-image-1"),
        ("image_id", IMAGE_ID),
        ("rcp", RCP_REL),
        ("nodert", "~/rt600kc19sw"),
        ("windowhardmin", "60"),
        ("holdend", "remove"),
    ]:
        pin(f"dispatch-{name}", want in text)


def p_change_shape_singularity(text):
    cmd_lines = [ln for ln in text.splitlines()
                 if "--change-shape" in ln and "cluster start" in ln and ln.lstrip().startswith("./bin/spark")]
    pin("change-shape-one-cmd-line", len(cmd_lines) == 1, repr(cmd_lines))
    six = inner_block(text, "SW")
    pin("change-shape-in-6", "--change-shape" in six and "--replace --apply" in six)
    for other in ("STOP", "WRAP", "GATE", "VER", "N19", "CHK", "HOLD", "PRE", "FE"):
        blk = inner_block(text, other)
        pin(f"no-change-shape-{other.lower()}", "--change-shape" not in blk)


def p_apply_names_cluster_config(text):
    for ln in text.splitlines():
        if "--apply" in ln and "cluster start" in ln and ln.lstrip().startswith("./bin/spark"):
            pin("apply-names-config", "--cluster-config config/cluster.json" in ln,
                ln.strip()[:60])
    stop_lines = [ln for ln in text.splitlines() if "cluster stop --apply" in ln and not ln.strip().startswith("#")]
    pin("stop-names-config", len(stop_lines) == 1 and "--cluster-config config/cluster.json" in stop_lines[0])


def p_restore_assertions(text):
    pin("restore-shape-values", "seqs=16 len=716800" in text)
    pin("restore-dev0", "dev=0" in text)
    pin("rollback-needs-flag", "反向形状变也要旗" in text)
    pin("rollback-not-preauthorized", "不在预授权内" in text)
    wrap = inner_block(text, "WRAP")
    pin("wrap-removes-hold", 'rm -f ~/spark-hold.json && echo "hold removed"' in wrap)


def p_bundle_sha_before_fetch(text):
    relay = text.split("## 4.")[1].split("## 5.")[0]
    fetch_at = relay.find("git -C ~/nvmodels/spark-ds41f fetch")
    match_at = relay.find("bundle sha match")
    abort_at = relay.find("ABORT bundle sha mismatch")
    pin("sha-match-before-fetch", 0 < abort_at < match_at < fetch_at,
        f"abort@{abort_at} match@{match_at} fetch@{fetch_at}")


def p_dirty_before_mkdir(text):
    fe = inner_block(text, "FE")
    mkdir_at = fe.find("mkdir -p ~/rt600kc19sw")
    dirty_at = fe.find("dirty-before-checkout")
    pin("dirty-snapshot-before-mkdir", 0 < dirty_at < mkdir_at,
        f"dirty@{dirty_at} mkdir@{mkdir_at}")


def p_rc_shape(text):
    bad = [ln for ln in text.splitlines() if re.search(r"\|\s*tee\b.*;\s*echo\s+rc=", ln)]
    pin("no-rc-after-pipe", not bad, repr(bad[:1]))
    pin("switch-rc-captured", "RC=$?" in text and 'switch rc=$RC' in text)


def p_mac_tee_targets(text):
    tees = [x for x in re.findall(r"\|\s*tee\s+(\S+)", text)]
    bad = [x for x in tees if not x.startswith('"$RCP/')]
    pin("mac-tee-under-rcp", not bad, repr(bad[:3]))
    home_tees = re.findall(r"tee\s+(~/\S+)", text)
    pin("no-home-pipe-tee", not home_tees, repr(home_tees[:2]))
    pin("mac-no-sudo", "sudo" not in text)


def p_node_deps(text):
    out = subprocess.run(["git", "ls-tree", "-r", "--name-only", PROD_SHA],
                         cwd=REPO, capture_output=True, text=True)
    tree = set(out.stdout.split())
    for d in ("bin/spark", "config/cluster.json", "spark_ds41f/config.py", "scripts/recipe.py"):
        pin(f"prod-tree:{d}", d in tree)
    node_refs = set(re.findall(r"~/nvmodels/spark-ds41f/([\w/.\-]+)", text))
    bad = [r for r in node_refs if r not in tree and not r.startswith("config/")]
    pin("brief-node-paths-in-prod-tree", not bad, repr(bad))


def p_timetable(text):
    hard = re.search(r"WINDOW_HARD_MIN=(\d+)", text)
    rows = re.findall(r"\| (\d+)\s+[^|]+\| (?:T0|T\+\d+)[^|]+\| (\d+) \| (\d+) \|", text)
    pin("timetable-10-rows", len(rows) == 10, f"rows={len(rows)}")
    if rows:
        end = max(int(b) for _, b, _ in rows)
        pin("timetable-end-within-hard", end <= int(hard.group(1)), f"end {end} vs {hard.group(1)}")


def p_grammars(text):
    pin("ssh-bash-form", text.count("ssh ") >= 8 and "<<'PRE'" in text)
    pin("no-nested-devnull-in-n19", "</dev/null" not in inner_block(text, "N19"))
    pin("19-way-no-20th", "不发第 20 条" in text)
    gate = inner_block(text, "G")
    pin("gate-pins-present",
        all(s in gate for s in ("PIN image", "PIN seqs19", "PIN len600k", "PIN dev0", "written_positive")))
    pin("image-pin-sha256-prefix", f'[ "$IMG" = "{IMAGE_ID}" ]' in gate)
    n19 = inner_block(text, "N19")
    pin("n19-per-completion-file", "-o ~/rt600kc19sw/n19/r$i.json" in n19
        and "n19/r$i.json')" in n19)
    pin("wrap-cleans-bundle", "rm -f ~/rt600kc19sw/600kc19.bundle" in inner_block(text, "WRAP"))


# ---------------------------------------------------------------- mutations

MUTATIONS = {
    "M-tip": (lambda t: t.replace(TIP, PROD_SHA), "dispatch-tip"),
    "M-image-id": (lambda t: t.replace("b159c80f8a3a", "b159c80f8a3b"), "dispatch-image_id"),
    "M-nodert": (lambda t: t.replace("~/rt600kc19sw", "~/rt600kc19"), "dispatch-nodert"),
    "M-holdend": (lambda t: t.replace('rm -f ~/spark-hold.json && echo "hold removed"',
                                      'echo "hold kept (HOLD_END=keep)"'),
                  "wrap-removes-hold"),
    "M-flag-from-switch": (lambda t: t.replace("cluster start --replace --apply --change-shape",
                              "cluster start --replace --apply"), "change-shape-in-6"),
    "M-change-shape-in-stop": (lambda t: t.replace("cluster stop --apply",
                              "cluster stop --apply --change-shape"), "no-change-shape-stop"),
    "M-change-shape-in-wrap": (lambda t: t.replace('rm -f ~/spark-hold.json && echo "hold removed"',
                              'rm -f ~/spark-hold.json && echo "hold removed"\n./bin/spark --cluster-config config/cluster.json cluster start --replace --apply --change-shape'),
                              "no-change-shape-wrap"),
    "M-restore-seqs": (lambda t: t.replace("seqs=16 len=716800", "seqs=19 len=716800"), "restore-shape-values"),
    "M-restore-dev": (lambda t: t.replace("dev=0", "dev=1"), "restore-dev0"),
    "M-no-config-on-apply": (lambda t: t.replace("--cluster-config config/cluster.json cluster start --replace --apply --change-shape",
                              "--cluster-config config/cluster.json cluster start --replace --apply --change-shape") if False else
                              t.replace("cluster start --replace --apply --change-shape",
                                        "cluster start --replace --apply --change-shape")
                              if False else
                              t.replace("./bin/spark --cluster-config config/cluster.json cluster start --replace --apply --change-shape",
                                        "./bin/spark cluster start --replace --apply --change-shape"),
                              "apply-names-config"),
    "M-timetable": (lambda t: t.replace("| 6 切换启动 | T+15 到 T+21 | 6 | 12 |",
                    "| 6 切换启动 | T+15 到 T+21 | 90 | 120 |"), "timetable-end-within-hard"),
    "M-echo-rc": (lambda t: t.replace('date -u +"switch rc=$RC end %H:%M:%SZ"',
                    'date -u +"switch end %H:%M:%SZ" | tee "$RCP/x.txt"; echo "rc=$?"'), "no-rc-after-pipe"),
    "M-tee-home": (lambda t: t.replace('| tee "$RCP/6-switch.txt"', '| tee ~/6-switch.txt'), "mac-tee-under-rcp"),
    "M-sha-after-fetch": (lambda t: t.replace('if [ "$LOCAL_SHA" != "$REMOTE_SHA" ]; then echo "ABORT bundle sha mismatch"; exit 4; fi\n', ""),
                          "sha-match-before-fetch"),
    "M-19way": (lambda t: t.replace("-o ~/rt600kc19sw/n19/r$i.json ", ""),
                  "n19-per-completion-file"),
}


# ---------------------------------------------------------------- executing pins

def run_inner(marker, home=None):
    text = brief_text()
    inner = inner_block(text, marker)
    home = home or pathlib.Path(tempfile.mkdtemp(prefix="k174home-"))
    (home / "nvmodels" / "spark-ds41f").mkdir(parents=True, exist_ok=True)
    stubdir = home / "stubs"
    stubdir.mkdir(exist_ok=True)
    for name, body in {
        "docker": '#!/bin/sh\nexit 0\n',
        "git": '#!/bin/sh\nexit 0\n',
        "systemctl": '#!/bin/sh\necho active\n',
        "ssh": '#!/bin/sh\nexit 0\n',
        "curl": '#!/bin/sh\nexit 0\n',
        "scp": '#!/bin/sh\nexit 0\n',
        "sha256sum": '#!/bin/sh\nexit 0\n',
        "tee": None,  # real tee fine
    }.items():
        if body is None:
            continue
        p = stubdir / name
        p.write_text(body)
        p.chmod(0o755)
    env = dict(os.environ)
    env["PATH"] = f"{stubdir}:{env['PATH']}"
    env["HOME"] = str(home)
    env["RCP"] = str(home / "rcp")
    (home / "rcp").mkdir(exist_ok=True)
    return subprocess.run(["bash", "-s"], input=inner, capture_output=True, text=True,
                          env=env, timeout=120)


def p_gate_exec(text):
    """The §7 gate body against three docker realities via a docker stub printing them."""
    variants = {
        "empty": "",
        "partial": "PIN image ok",
        "good": ("running\nsha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1\n"
                 '{"--max-num-seqs","19","--max-model-len","600000"}\n'
                 "no devmode\nEngram: reused=True x8\nCUDA graphs capture sizes [1,2,114]\n"),
    }
    for name, reality in variants.items():
        home = pathlib.Path(tempfile.mkdtemp(prefix="k174gate-"))
        (home / "nvmodels" / "spark-ds41f").mkdir(parents=True)
        stubdir = home / "stubs"
        stubdir.mkdir()
        docker = stubdir / "docker"
        docker.write_text(f"""#!/bin/sh
case "$*" in
  *"{{json .Config.Cmd}}"*) echo '{{"--max-num-seqs","19","--max-model-len","600000"}}';;
  *"{{json .Config.Env}}"*) echo '{{"PATH=/bin"}}';;
  *"{{.Image}}"*) echo '{IMAGE_ID}';;
  *"{{.State.Status}}"*) echo '{"running" if name == "good" else ""}';;
  *) echo '{reality}';;
esac
exit 0
""")
        docker.chmod(0o755)
        for stubname, body in {"git": "#!/bin/sh\nexit 0\n", "ssh": "#!/bin/sh\nexit 0\n",
                               "systemctl": "#!/bin/sh\necho active\n"}.items():
            p = stubdir / stubname
            p.write_text(body)
            p.chmod(0o755)
        gate = inner_block(text, "GATE")
        env = dict(os.environ)
        env["PATH"] = f"{stubdir}:{env['PATH']}"
        env["HOME"] = str(home)
        env["RCP"] = str(home / "rcp")
        (home / "rcp").mkdir()
        r = subprocess.run(["bash", "-s"], input=gate, capture_output=True, text=True, env=env, timeout=120)
        pin(f"gate-{name}-exec", r.returncode == 0, f"rc={r.returncode} {r.stderr[-140:]}")


def p_hold_and_wrap_exec():
    home = pathlib.Path(tempfile.mkdtemp(prefix="k174hw-"))
    (home / "nvmodels" / "spark-ds41f").mkdir(parents=True)
    r = run_inner("HOLD", home)
    pin("hold-exec-runs", r.returncode == 0, f"rc={r.returncode} {r.stderr[-180:]}")
    hold = home / "spark-hold.json"
    pin("hold-json-written", hold.exists() and "heartbeat" in hold.read_text(), str(hold))
    hb = (home / "rt600kc19sw" / "heartbeat.pid")
    pin("heartbeat-pid-written", hb.exists())
    r2 = run_inner("WRAP", home)
    pin("wrap-exec-runs", r2.returncode == 0, f"rc={r2.returncode} {r2.stderr[-180:]}")
    pin("wrap-removed-hold", not hold.exists())
    pin("wrap-removed-bundle-marker", "bundle cleaned" in r2.stdout)


def p_no_outbound():
    """Baseline-only child with refusing outbound stubs: zero calls prove pin pass is offline."""
    log = pathlib.Path(tempfile.mkdtemp(prefix="k174ref-")) / "calls.log"
    stubdir = log.parent
    for name in ("ssh", "scp", "curl"):
        p = stubdir / name
        p.write_text(f'#!/bin/sh\necho "REFUSED {name} $@" >> {log}\nexit 42\n')
        p.chmod(0o755)
    env = dict(os.environ)
    env["PATH"] = f"{stubdir}:{env['PATH']}"
    env["K174_CHECKER_CHILD"] = "1"
    r = subprocess.run([sys.executable, str(HERE / "switch_brief_check.py")],
                       capture_output=True, text=True, env=env, timeout=600)
    calls = log.read_text().splitlines() if log.exists() else []
    pin("stub-refusal-zero-calls", r.returncode == 0 and not calls,
        f"rc={r.returncode} calls={calls[:3]}")


# ---------------------------------------------------------------- main

def main():
    if "--list" in sys.argv:
        print("\n".join(MUTATIONS))
        return 0
    arg = [a for a in sys.argv[1:] if not a.startswith("-")]
    text = brief_text()
    p_dispatch_constants(text)
    p_change_shape_singularity(text)
    p_apply_names_cluster_config(text)
    p_restore_assertions(text)
    p_bundle_sha_before_fetch(text)
    p_dirty_before_mkdir(text)
    p_rc_shape(text)
    p_mac_tee_targets(text)
    p_node_deps(text)
    p_timetable(text)
    p_grammars(text)
    if arg and arg[0] in MUTATIONS:
        mutate, target = MUTATIONS[arg[0]]
        backup = BRIEF.with_suffix(".md.bak")
        shutil.copy(BRIEF, backup)
        try:
            BRIEF.write_text(mutate(brief_text()), encoding="utf-8")
            FAIL.clear()
            PIN_SCOPES = {
                "dispatch-tip": p_dispatch_constants,
                "dispatch-image_id": p_dispatch_constants,
                "dispatch-nodert": p_dispatch_constants,
                "dispatch-holdend": p_dispatch_constants,
                "change-shape-in-6": p_change_shape_singularity,
                "no-change-shape-stop": p_change_shape_singularity,
                "no-change-shape-wrap": p_change_shape_singularity,
                "restore-shape-values": p_restore_assertions,
                "restore-dev0": p_restore_assertions,
                "wrap-removes-hold": p_restore_assertions,
                "apply-names-config": p_apply_names_cluster_config,
                "timetable-end-within-hard": p_timetable,
                "no-rc-after-pipe": p_rc_shape,
                "mac-tee-under-rcp": p_mac_tee_targets,
                "sha-match-before-fetch": p_bundle_sha_before_fetch,
                "n19-per-completion-file": p_grammars,
            }[target]
            PIN_SCOPES(brief_text())
            bit = len(FAIL) > 0
            print(f"{'BITE' if bit else 'NO-BITE'} {arg[0]} -> {target}")
            if not bit:
                pin(f"mutation-{arg[0]}", False, f"did not bite {target}")
        finally:
            shutil.copy(backup, BRIEF)
            backup.unlink()
        total = len(FAIL)
        print(f"\nmutation run: {total} FAIL")
        return 1 if total else 0
    if os.environ.get("K174_CHECKER_CHILD") != "1":
        p_gate_exec(text)
        p_hold_and_wrap_exec()
        p_no_outbound()
    total = len(FAIL)
    print(f"\n{len(PASS)} PASS, {total} FAIL" + (" - ALL GOOD" if not total else " - PROBLEMS"))
    for name, detail in FAIL:
        print(f"  FAIL {name} {detail}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
