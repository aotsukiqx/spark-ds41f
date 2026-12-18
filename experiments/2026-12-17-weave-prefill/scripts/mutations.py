#!/usr/bin/env python3
"""Mutations of the window brief and its scripts, each of which must make brief_check.py exit 1.

usage: python3 mutations.py

Works on a copy of the experiment directory under a temp dir? No: brief_check.py resolves REPO from its own
path, so each mutation edits the committed file in place, runs the checker, and restores it with git
checkout. Nothing is left behind; `git status --short` must print nothing at the end. The checker's own
stubs are first on PATH for every run, and the outer session's stub log is read afterwards.
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
E = "experiments/2026-12-17-weave-prefill"
CHECK = f"{E}/scripts/brief_check.py"
BRIEF = f"{E}/window-brief.md"


def run_checker() -> int:
    return subprocess.run([sys.executable, CHECK], cwd=REPO, capture_output=True, text=True, stdin=subprocess.DEVNULL).returncode


def restore() -> None:
    """Every mutation edits tracked files only, so restoring the whole tree is exact (a frozen file outside the
    experiment directory was left dirty once by a path-scoped restore: 2026-12-17)."""
    subprocess.run(["git", "checkout", "--", "."], cwd=REPO, check=True, stdin=subprocess.DEVNULL)


def edit(path: str, old: str, new: str, count: int = 1) -> None:
    file = REPO / path
    text = file.read_text()
    if old not in text:
        raise SystemExit(f"mutation target not found in {path}: {old[:80]!r}")
    file.write_text(text.replace(old, new, count))


def sudo_added() -> None:
    edit(BRIEF, "./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null",
         "sudo ./bin/spark --cluster-config config/cluster.json cluster stop --apply --parallel </dev/null")


def boot_gate_direction() -> None:
    # the boot gate passes a node that wrote its rows again: the Engram check inverted
    edit(f"{E}/scripts/boot-gate.sh", '[ "$RF" = 0 ] || { echo "ABORT: Engram', '[ "$RF" = 0 ] && { echo "ABORT: Engram')


def boot_gate_dev() -> None:
    # the boot gate stops requiring dev mode off
    edit(f"{E}/scripts/boot-gate.sh", '[ "$DEV" = 0 ] && [ "$WL" = 4 ]', '[ "$WL" = 4 ]')


def stop_gate_fails_open() -> None:
    edit(BRIEF, 'if [ "$INFLIGHT" != "0" ]; then\n  echo "ABORT: in_flight=$INFLIGHT after 120s; do not stop production"\n  exit 2\nfi',
         'if [ "$INFLIGHT" != "0" ]; then\n  echo "in_flight=$INFLIGHT after 120s"\nfi')


def stop_gate_removed() -> None:
    edit(BRIEF, 'for i in $(seq 1 12); do', 'for i in $(seq 1 0); do')


def one_hash_digit() -> None:
    edit(BRIEF, '[ "$H_LOCK" = 6233b51727f383d449db5db5d9b4551d6849a4e3a3bb93cf0e9df8a0a308212c ]',
         '[ "$H_LOCK" = 6233b51727f383d449db5db5d9b4551d6849a4e3a3bb93cf0e9df8a0a308212d ]')


def tree_digit() -> None:
    edit(BRIEF, "f4b945316108bc601f7be3885cf9759305a6832c", "f4b945316108bc601f7be3885cf9759305a6832d")


def closing_check_weakened() -> None:
    # the image gate's rc line check: a failed build passes
    edit(BRIEF, 'grep -q \'^rc=0 \' $R/rc/image.txt && echo "image gate ok"', 'grep -q \'^rc= \' $R/rc/image.txt && echo "image gate ok"')


def prepare_gate_no_tree() -> None:
    edit(BRIEF, '[ -n "$TREE" ] || { echo "ABORT: no prepared vLLM tree has the expected tree f4b945316108"; exit 5; }',
         '[ -n "$TREE" ] || TREE=none')  # the substitution list rewrites this message to the candidate tree


def burst_gate_band() -> None:
    # the burst gate's prompt line: fail above +40 % becomes fail above +400 %
    edit(f"{E}/scripts/burst_gate.py", "PROMPTS = (25.0, 40.0)", "PROMPTS = (25.0, 400.0)")


def replay_arm_check_removed() -> None:
    edit(f"{E}/scripts/replay.sh", 'if [ "$NOW" != "$W" ] || [ "$DEV" != 0 ]; then', 'if false; then')


def timetable_row() -> None:
    edit(BRIEF, "| 6.6 weave 4096 启动 1（启动门 3、重放 4） | T+123 到 T+130 | 7 min |", "| 6.6 weave 4096 启动 1（启动门 3、重放 4） | T+123 到 T+131 | 7 min |")


def receipt_renamed() -> None:
    edit(BRIEF, "tee ~/rt1217wp/6-9-burst-gate.txt", "tee ~/rt1217wp/6-9-burstgate.txt")


def ruling_removed() -> None:
    edit(BRIEF, "各自对同日对照，读数以引擎自己 10 秒一行的日志为准", "各自对同日对照，读数")


def ruling_removed_other_copy() -> None:
    edit(BRIEF, "**读数的口径（业主 12-17 裁定）**：读数以引擎自己 10 秒一行的日志为准", "**读数的口径**：读数")


def lock_baseline() -> None:
    path = REPO / f"{E}/upstreams.lock.json"
    path.write_text(path.read_text().replace('"generated_from_baseline": "2026-12-16-spark-ds41f-1214-copy31"', '"generated_from_baseline": "2026-12-15-spark-ds41f-1214"'))


def frozen_file_touched() -> None:
    path = REPO / "experiments/2026-11-30-sched-yield/vllm/series"
    path.write_text(path.read_text() + "# a line\n")


def reused_block_edited() -> None:
    edit(BRIEF, "cat ~/spark-hold.json 2>/dev/null || echo \"NO HOLD\"", "cat ~/spark-hold.json 2>/dev/null")


def apply_added() -> None:
    edit(BRIEF, "./bin/spark --cluster-config config/cluster.json doctor --live </dev/null", "./bin/spark --cluster-config config/cluster.json doctor --live --apply </dev/null")


# the four boot-line mutations the coordinator made on 2026-12-17 (the first passed all 248 checks of the
# checker before boot_calls() existed): each boot line is found by its boot name and its tail, never by line
# number, so a regenerated brief keeps the targets
W4096 = "boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave4096.json w4096-b1 spark-ds41f:weave-prefill-1 450 </dev/null"
W2048 = "boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json w2048-b1 spark-ds41f:weave-prefill-1 300 </dev/null"
CAND = "boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched.json cand-b1 spark-ds41f:weave-prefill-1 unset </dev/null"


def boot_6_6_swapped_to_2048() -> None:
    edit(BRIEF, W4096, W4096.replace("weave4096.json", "weave2048.json"))


def boot_6_4_swapped_to_4096() -> None:
    edit(BRIEF, W2048, W2048.replace("weave2048.json", "weave4096.json"))


def boot_6_6_budget_wrong() -> None:
    edit(BRIEF, W4096, W4096.replace(" 450 </dev/null", " 300 </dev/null"))


def boot_6_2_unset_to_300() -> None:
    edit(BRIEF, CAND, CAND.replace(" unset </dev/null", " 300 </dev/null"))


def boot_6_5_named_like_6_4() -> None:
    """the second weave 2048 boot renamed to the first's name: the section check (not the weave check) catches it"""
    edit(BRIEF, "boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json w2048-b2 spark-ds41f:weave-prefill-1 300 </dev/null",
         "boot-arm.sh experiments/2026-12-17-weave-prefill/tp4-switched-weave2048.json w2048-b1 spark-ds41f:weave-prefill-1 300 </dev/null")


MUTATIONS = [
    ("sudo added to the stop line", sudo_added),
    ("the boot gate's Engram direction inverted (a rewritten rank passes)", boot_gate_direction),
    ("the boot gate no longer requires dev mode off", boot_gate_dev),
    ("the stop gate fails open", stop_gate_fails_open),
    ("the stop gate's poll loop removed", stop_gate_removed),
    ("one hash literal digit", one_hash_digit),
    ("the expected tree, one digit, everywhere", tree_digit),
    ("the image rc gate weakened (any rc passes)", closing_check_weakened),
    ("the prepare gate's tree check removed", prepare_gate_no_tree),
    ("the burst gate's prompt band widened tenfold", burst_gate_band),
    ("the replay's arm check removed", replay_arm_check_removed),
    ("one timetable row's end", timetable_row),
    ("a receipt renamed in its tee only", receipt_renamed),
    ("the engine-line ruling removed from the gate's copy", ruling_removed),
    ("the engine-line ruling removed from the owner's copy", ruling_removed_other_copy),
    ("the lock names another baseline", lock_baseline),
    ("a frozen file touched", frozen_file_touched),
    ("a reused block edited (the precheck's NO HOLD line)", reused_block_edited),
    ("--apply added to doctor --live", apply_added),
    ("6.6's boot line boots the weave 2048 config (the coordinator's mutation)", boot_6_6_swapped_to_2048),
    ("6.4's boot line boots the weave 4096 config", boot_6_4_swapped_to_4096),
    ("6.6's boot line carries budget 300 (the config right, the budget wrong)", boot_6_6_budget_wrong),
    ("6.2's boot line carries budget 300 where the config has no key", boot_6_2_unset_to_300),
    ("6.5's boot named w2048-b1 (the section check)", boot_6_5_named_like_6_4),
]


def main() -> int:
    survived = []
    for name, mutate in MUTATIONS:
        try:
            mutate()
        except SystemExit as error:
            restore()
            print(f"BAD TARGET {name}: {error}")
            survived.append(f"{name} (bad target)")
            continue
        rc = run_checker()
        restore()
        print(("DIED    " if rc else "SURVIVED") + f" {name}")
        if not rc:
            survived.append(name)
    dirty = subprocess.run(["git", "status", "--short"], cwd=REPO, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
    print(f"mutations: {len(MUTATIONS) - len(survived)} died, {len(survived)} survived; tree {'clean' if not dirty else 'DIRTY: ' + dirty}")
    return 1 if survived or dirty else 0


if __name__ == "__main__":
    sys.exit(main())
