#!/bin/sh
# tables_rest.sh : the same-day control, the 8,192 tier and the context row into the checkout's results tree
# (git-ignored), then their tables under ~/rt1201a/tables/. The control and the tier are runs of other suites
# (sched-yield-c-only, sched-yield-screen): by_id_table.py pairs their steps with release-eb1a's by id. In the
# tier table the candidate is the 4,096 arm (cand, repeat cand-again) and the reference the 8,192 boot, so its
# verdicts read "cand-8192 -> cand": what changes from 8,192 to 4,096.
M=$HOME/nvmodels/spark-ds41f; S=$HOME/rt1201a/suites; T=$HOME/rt1201a/tables; mkdir -p "$T"
cd "$M" || exit 97
BYID=experiments/2026-11-30-sched-yield-screen/receipts/scripts/by_id_table.py
REF=manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched
for r in control-1129 sched-yield-qual-8192 sched-yield-qual-context; do mkdir -p "results/private/suites/$r"; done
[ -d "$S/control-1129/control-1129" ] && { rm -rf results/private/suites/control-1129/control-1129; cp -r "$S/control-1129/control-1129" results/private/suites/control-1129/; }
[ -d "$S/sched-yield-qual-8192/cand-8192" ] && { rm -rf results/private/suites/sched-yield-qual-8192/cand-8192; cp -r "$S/sched-yield-qual-8192/cand-8192" results/private/suites/sched-yield-qual-8192/; }
[ -d "$S/sched-yield-qual-context/ref-1129-context" ] && { rm -rf results/private/suites/sched-yield-qual-context/ref-1129-context; cp -r "$S/sched-yield-qual-context/ref-1129-context" results/private/suites/sched-yield-qual-context/; }
[ -d "$S/sched-yield-qual-context/cand-context" ] && { rm -rf results/private/suites/sched-yield-qual-context/cand-context; cp -r "$S/sched-yield-qual-context/cand-context" results/private/suites/sched-yield-qual-context/; }
[ -d results/private/suites/control-1129/control-1129 ] && python3 "$BYID" sched-yield-qual cand results/private/suites/control-1129/control-1129 cand-again --no-reference-repeat > "$T/control-table.txt" 2> "$T/control-table.err"; echo "control table rc=$? $(wc -l < "$T/control-table.txt" 2>/dev/null) lines"
[ -d results/private/suites/sched-yield-qual-8192/cand-8192 ] && python3 "$BYID" sched-yield-qual cand results/private/suites/sched-yield-qual-8192/cand-8192 cand-again --no-reference-repeat > "$T/tier-table.txt" 2> "$T/tier-table.err"; echo "tier table rc=$? $(wc -l < "$T/tier-table.txt" 2>/dev/null) lines"
[ -d results/private/suites/sched-yield-qual-8192/cand-8192 ] && python3 "$BYID" sched-yield-qual-8192 cand-8192 $REF --no-reference-repeat > "$T/tier-vs-record-table.txt" 2> "$T/tier-vs-record-table.err"; echo "tier vs record table rc=$? $(wc -l < "$T/tier-vs-record-table.txt" 2>/dev/null) lines"
[ -d results/private/suites/sched-yield-qual-context/cand-context ] && python3 scripts/sonar_table.py sched-yield-qual-context cand-context ref-1129-context --no-reference-repeat > "$T/context-table.txt" 2> "$T/context-table.err"; echo "context table rc=$? $(wc -l < "$T/context-table.txt" 2>/dev/null) lines"
[ -d results/private/suites/sched-yield-qual-context/cand-context ] && python3 "$BYID" sched-yield-qual-context cand-context $REF --no-reference-repeat > "$T/context-vs-record-table.txt" 2> "$T/context-vs-record-table.err"; echo "context vs record table rc=$? $(wc -l < "$T/context-vs-record-table.txt" 2>/dev/null) lines"
