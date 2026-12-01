#!/bin/sh
# chain_qual2.sh : gates 2 and 3 on the dev arm already serving (chain_qual.sh's first boot lost its suites to a
# fault of suites.sh, which exited before its first step: the redirect to rc/summary.txt came before mkdir): the
# sequence on this boot (cand), boot 2 (cand-boot2), the sequence again with boot 1's model text as the corpus
# (cand-again), then the three tables (tables.sh). Stops at a failed boot; a failed step is recorded and the
# sequence goes on. ~/rt1201a/boots/chain-qual2.rc.
S=$HOME/rt1201a/scripts; B=$HOME/rt1201a/boots; R=$HOME/rt1201a
ARM=experiments/2026-12-01-sched-yield-qual/tp4-switched-dev.json
mkdir -p "$B"; rm -f "$B/chain-qual2.rc"
sh "$S/suites.sh" cand "$ARM" sched-yield-qual none > "$R/steps-cand.out" 2>&1 </dev/null
sh "$S/boot_arm.sh" "$ARM" "$ARM" cand-boot2 > "$B/cand-boot2.out" 2>&1 </dev/null
grep -q 'models=200' "$B/cand-boot2.rc" || { echo "boot 2 failed $(date -u +%T)" > "$B/chain-qual2.rc"; exit 1; }
sh "$S/suites.sh" cand-again "$ARM" sched-yield-qual "$R/suites/sched-yield-qual/cand/model.json.gz" > "$R/steps-cand-again.out" 2>&1 </dev/null
mkdir -p "$R/tables"; sh "$S/tables.sh" > "$R/tables/tables.out" 2>&1 </dev/null
echo "rc=done $(date -u +%T)" > "$B/chain-qual2.rc"
