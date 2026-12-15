#!/bin/bash
# rt_count.sh : how many of the eighteen release-test bundles (label c31i) have ended on the four nodes:
# one line "finished N/18 (head a/5, 141e b/5, a89f c/4, 2fe7 d/4) <UTC>", then one line per bundle whose
# log does not end with rc=0. Run on the head; the workers are read over ssh -n.
L=c31i; R=$HOME/rt1216ci/release-tests/results/$L
count() { if [ "$1" = spark-eb1a ]; then grep -l '^rc=' $R/*.log 2>/dev/null | wc -l; else ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$1" "grep -l '^rc=' $R/*.log 2>/dev/null | wc -l" </dev/null; fi; }
a=$(count spark-eb1a); b=$(count spark-141e); c=$(count spark-a89f); d=$(count spark-2fe7)
echo "finished $((a + b + c + d))/18 (head $a/5, 141e $b/5, a89f $c/4, 2fe7 $d/4) $(date -u +%FT%TZ)"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  if [ "$n" = spark-eb1a ]; then grep -H '^rc=' $R/*.log 2>/dev/null | grep -v ':rc=0 '; else ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$n" "grep -H '^rc=' $R/*.log 2>/dev/null | grep -v ':rc=0 '" </dev/null; fi
done
exit 0
