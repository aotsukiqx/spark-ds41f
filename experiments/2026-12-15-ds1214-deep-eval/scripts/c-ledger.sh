#!/bin/bash
# Step C's ledger over all ten trials: the engine's counter delta from the first trial's metrics-before to the
# last trial's metrics-after against the proxy's inference POSTs received in the same window; then the access log.
set -u
OUT=/Users/colin/rt1215-eval/run-c/quality/results/tool-eval
T=$(mktemp -d); ln -s $OUT/trial-1/metrics-before.txt $T/metrics-before.txt; ln -s $OUT/trial-10/metrics-after.txt $T/metrics-after.txt
SB=$(stat -f %m $OUT/trial-1/metrics-before.txt); EB=$(stat -f %m $OUT/trial-10/metrics-after.txt)
bash /Users/colin/rt1215/deep-eval/a-ledger.sh /Users/colin/rt1215-eval/run-c/quality/results $T $SB $EB run-c
rm -rf $T
