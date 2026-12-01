#!/bin/sh
# chain_context2.sh : once the 1129 dev arm's boot (ref-1129-context-boot2, started by chain_context.sh) is up, run
# the c8-context-131k step there (context_step.sh ref-1129-context), then boot the candidate's dev arm and run it
# there (cand-context). ~/rt1201a/boots/chain-context2.rc.
S=$HOME/rt1201a/scripts; B=$HOME/rt1201a/boots; R=$HOME/rt1201a
CAND=experiments/2026-12-01-sched-yield-qual/tp4-switched-dev.json
REF=experiments/2026-11-29-site-on-main/tp4-switched-dev.json
while ! grep -q "^rc=done" "$B/ref-1129-context-boot2.rc" 2>/dev/null; do python3 "$S/beat.py" "window A: booting the 1129 dev arm for c8-context-131k" >/dev/null 2>&1 </dev/null; sleep 15; done
grep -q 'models=200' "$B/ref-1129-context-boot2.rc" || { echo "1129 boot failed $(date -u +%T)" > "$B/chain-context2.rc"; exit 1; }
sh "$S/context_step.sh" ref-1129-context "$REF" > "$R/steps-rest/context-step-ref-1129-context.out" 2>&1 </dev/null
sh "$S/boot_arm.sh" "$CAND" "$REF" cand-context-boot2 > "$B/cand-context-boot2.out" 2>&1 </dev/null
grep -q 'models=200' "$B/cand-context-boot2.rc" || { echo "candidate boot failed $(date -u +%T)" > "$B/chain-context2.rc"; exit 1; }
sh "$S/context_step.sh" cand-context "$CAND" > "$R/steps-rest/context-step-cand-context.out" 2>&1 </dev/null
echo "rc=done $(date -u +%T)" > "$B/chain-context2.rc"
