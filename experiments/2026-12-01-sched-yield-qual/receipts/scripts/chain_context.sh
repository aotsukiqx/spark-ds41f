#!/bin/sh
# chain_context.sh : after the candidate's c8-context-131k step (context_step.sh cand-context) has ended, boot the
# 1129 dev arm and run the same step there (context_step.sh ref-1129-context). ~/rt1201a/boots/chain-context.rc.
S=$HOME/rt1201a/scripts; B=$HOME/rt1201a/boots; R=$HOME/rt1201a
CAND=experiments/2026-12-01-sched-yield-qual/tp4-switched-dev.json
REF=experiments/2026-11-29-site-on-main/tp4-switched-dev.json
while ! grep -q "context-step cand-context rc=" "$R/steps-rest/rc/context-step-cand-context.txt" 2>/dev/null; do python3 "$S/beat.py" "window A: c8-context-131k by hand on the candidate" >/dev/null 2>&1 </dev/null; sleep 30; done
sh "$S/boot_arm.sh" "$REF" "$CAND" ref-1129-context-boot2 > "$B/ref-1129-context-boot2.out" 2>&1 </dev/null
grep -q 'models=200' "$B/ref-1129-context-boot2.rc" || { echo "boot failed $(date -u +%T)" > "$B/chain-context.rc"; exit 1; }
sh "$S/context_step.sh" ref-1129-context "$REF" > "$R/steps-rest/context-step-ref-1129-context.out" 2>&1 </dev/null
echo "rc=done $(date -u +%T)" > "$B/chain-context.rc"
