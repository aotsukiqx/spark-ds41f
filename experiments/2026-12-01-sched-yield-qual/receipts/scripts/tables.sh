#!/bin/sh
# tables.sh : the candidate's two boots into the checkout's results tree (git-ignored), then the three tables of the
# release comparison against the 11-29 record (manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched{,-single-stream,
# -sampled}) with its repeat boot (experiments/2026-11-29-site-on-main/receipts/suites/cand-again), to ~/rt1201a/tables/.
M=$HOME/nvmodels/spark-ds41f; S=$HOME/rt1201a/suites; T=$HOME/rt1201a/tables; mkdir -p "$T"
cd "$M" || exit 97
REF=manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched
RR=experiments/2026-11-29-site-on-main/receipts/suites/cand-again
for r in sched-yield-qual sched-yield-qual-single-stream sched-yield-qual-sampled; do
  mkdir -p "results/private/suites/$r"
  for a in cand cand-again; do
    [ -d "$S/$r/$a" ] || { echo "missing $S/$r/$a"; continue; }
    rm -rf "results/private/suites/$r/$a"; cp -r "$S/$r/$a" "results/private/suites/$r/$a"
  done
done
python3 scripts/sonar_table.py sched-yield-qual cand $REF cand-again --reference-repeat $RR/release > "$T/release-table.txt" 2> "$T/release-table.err"; echo "release table rc=$? $(wc -l < "$T/release-table.txt") lines"
python3 scripts/sonar_table.py sched-yield-qual-single-stream cand $REF-single-stream cand-again --reference-repeat $RR/single-stream > "$T/single-stream-table.txt" 2> "$T/single-stream-table.err"; echo "single-stream table rc=$? $(wc -l < "$T/single-stream-table.txt") lines"
python3 scripts/sonar_table.py sched-yield-qual-sampled cand $REF-sampled cand-again --reference-repeat $RR/sampled > "$T/sampled-table.txt" 2> "$T/sampled-table.err"; echo "sampled table rc=$? $(wc -l < "$T/sampled-table.txt") lines"
