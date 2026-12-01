#!/bin/sh
# chain_rest.sh : after the two candidate boots: the same-day control on the 1129 dev arm (c16 and c8, the 11-30
# screen's two-step suite), the 8,192-tier arm (sched-yield-screen's six steps), then release-eb1a-context on the 1129
# dev arm and on the candidate's dev arm. Each through boot_arm.sh and run_step.sh (rc, log, heartbeat, memory);
# records under ~/rt1201a/boots/ and ~/rt1201a/steps-rest/. Stops at a failed boot; a failed step is recorded and
# the chain goes on. ~/rt1201a/boots/chain-rest.rc.
S=$HOME/rt1201a/scripts; B=$HOME/rt1201a/boots; R=$HOME/rt1201a; ST=$R/steps-rest
M=$HOME/nvmodels/spark-ds41f
CAND=experiments/2026-12-01-sched-yield-qual/tp4-switched-dev.json
T8192=experiments/2026-12-01-sched-yield-qual/tp4-switched-dev-8192.json
REF=experiments/2026-11-29-site-on-main/tp4-switched-dev.json
CONLY=$M/experiments/2026-11-30-sched-yield-screen/receipts/c-only.json
SCREEN=$M/experiments/2026-11-30-sched-yield-screen/sched-yield-screen.json
mkdir -p "$B" "$ST/rc"; : > "$ST/rc/chain.txt"
step() { name=$1; t=$2; note=$3; shift 3; sh "$S/run_step.sh" "$ST" "$name" "$t" "window A: $note" "$@"; echo "$name rc=$? $(date -u +%H:%M:%SZ)" >> "$ST/rc/chain.txt"; }
boot() { label=$1; arm=$2; prev=$3; sh "$S/boot_arm.sh" "$arm" "$prev" "$label" > "$B/$label.out" 2>&1 </dev/null; grep -q 'models=200' "$B/$label.rc" && return 0; echo "$label failed $(date -u +%T)" >> "$ST/rc/chain.txt"; return 1; }
cd "$M" || exit 97
if boot control-1129-boot "$REF" "$CAND"; then
  step control-c-only 2400 "control on 1129 (c16, c8)" bin/spark --cluster-config $REF bench --suite "$CONLY" --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label control-1129 --output $R/suites/control-1129/control-1129
fi
if boot cand-8192-boot "$T8192" "$REF"; then
  step tier-8192-screen 5400 "the 8,192-tier arm, sched-yield-screen (c16, c8, stall-3/11/15, prefill)" bin/spark --cluster-config $T8192 bench --suite "$SCREEN" --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-8192 --output $R/suites/sched-yield-qual-8192/cand-8192
fi
if boot ref-1129-context-boot "$REF" "$T8192"; then
  step context-1129 6000 "release-eb1a-context on 1129" bin/spark --cluster-config $REF bench --suite release-eb1a-context --compare none --allow-mismatch --cool-below 60 --cool-timeout 900 --label ref-1129-context --output $R/suites/sched-yield-qual-context/ref-1129-context
fi
if boot cand-context-boot "$CAND" "$REF"; then
  step context-cand 6000 "release-eb1a-context on the candidate" bin/spark --cluster-config $CAND bench --suite release-eb1a-context --compare $R/suites/sched-yield-qual-context/ref-1129-context --allow-mismatch --cool-below 60 --cool-timeout 900 --label cand-context --output $R/suites/sched-yield-qual-context/cand-context
fi
echo "rc=done $(date -u +%T)" > "$B/chain-rest.rc"
cat "$ST/rc/chain.txt"
