#!/bin/sh
# suites.sh LABEL ARM RUN SUITE_CORPUS : the qualification sequence on a booted arm (window A). doctor --live, the
# determinism gate (scripts/sonar_determinism.py, the 11-29 tool, twice with logprobs and twice with --no-logprobs;
# then experiments/2026-10-12-r6g/token_determinism_text.py once each way), distinct-prompt streams at 16/8/4, then
# release-eb1a (compare the 11-29 record; SUITE_CORPUS, or "none", adds --corpus), single-stream and sampled (their
# 11-29 records). Outputs under ~/rt1201a/suites/<RUN>[-single-stream|-sampled]/LABEL; every step through run_step.sh
# (rc, log, heartbeat, memory under ~/rt1201a/steps-LABEL). Does not stop at a failed step; "done" ends rc/summary.txt.
L=$1; ARM=$2; RUN=$3; CORPUS=$4
M=$HOME/nvmodels/spark-ds41f; S=$HOME/rt1201a/suites; ST=$HOME/rt1201a/steps-$L
REF=manifests/suites/2026-11-29-spark-ds41f-1129-tp4-switched
cd "$M" || exit 97
mkdir -p "$S/$RUN" "$S/$RUN-single-stream" "$S/$RUN-sampled" "$ST"
RS=$HOME/rt1201a/scripts/run_step.sh
mkdir -p "$ST/rc"; : > "$ST/rc/summary.txt"
step() { name=$1; t=$2; shift 2; "$RS" "$ST" "$name" "$t" "window A: $L, $name" "$@"; echo "$name rc=$? $(date -u +%H:%M:%SZ)" >> "$ST/rc/summary.txt"; }
step doctor 300 bin/spark --cluster-config $ARM doctor --live
step det-logprobs-1 1500 python3 scripts/sonar_determinism.py http://localhost:8000 --tokens 192 --long-lines 700 --wide
step det-logprobs-2 1500 python3 scripts/sonar_determinism.py http://localhost:8000 --tokens 192 --long-lines 700 --wide
step det-text-1 1500 python3 scripts/sonar_determinism.py http://localhost:8000 --tokens 192 --long-lines 700 --wide --no-logprobs
step det-text-2 1500 python3 scripts/sonar_determinism.py http://localhost:8000 --tokens 192 --long-lines 700 --wide --no-logprobs
step det-r6g-logprobs 1500 python3 experiments/2026-10-12-r6g/token_determinism_text.py http://localhost:8000 --tokens 192 --long-lines 700 --wide
step det-r6g-text 1500 python3 experiments/2026-10-12-r6g/token_determinism_text.py http://localhost:8000 --tokens 192 --long-lines 700 --wide --no-logprobs
{
  for n in det-logprobs-1 det-logprobs-2 det-text-1 det-text-2 det-r6g-logprobs det-r6g-text; do
    echo "== $n"; grep '"summary"' "$ST/logs/$n.log" | tail -1 | python3 -c '
import json,sys
for line in sys.stdin:
    d=json.loads(line); print({k:(v[:12] if isinstance(v,str) and len(v)==64 else v) for k,v in d.items() if k in ("summary","identical","reference_sha256","long_sha256","reference_text_sha256","long_text_sha256","token_diffs","logprob_diffs","diffs")})'
  done
} > "$ST/det-summary.txt" 2>&1
step distinct-16 1500 python3 scripts/distinct_streams.py http://localhost:8000 --streams 16 --samples 4 --tokens 256
step distinct-8 1500 python3 scripts/distinct_streams.py http://localhost:8000 --streams 8 --samples 4 --tokens 256
step distinct-4 1500 python3 scripts/distinct_streams.py http://localhost:8000 --streams 4 --samples 4 --tokens 256
if [ "$CORPUS" = none ]; then
  step suite-release 7200 bin/spark --cluster-config $ARM bench --suite release-eb1a --compare $REF --allow-mismatch --cool-below 60 --cool-timeout 900 --label $L --output $S/$RUN/$L
else
  step suite-release 7200 bin/spark --cluster-config $ARM bench --suite release-eb1a --compare $REF --allow-mismatch --cool-below 60 --cool-timeout 900 --corpus $CORPUS --label $L --output $S/$RUN/$L
fi
step suite-single-stream 2400 bin/spark --cluster-config $ARM bench --suite single-stream --compare $REF-single-stream --allow-mismatch --cool-below 60 --cool-timeout 900 --label $L --output $S/$RUN-single-stream/$L
step suite-sampled 3600 bin/spark --cluster-config $ARM bench --suite sampled --compare $REF-sampled --allow-mismatch --cool-below 60 --cool-timeout 900 --label $L --output $S/$RUN-sampled/$L
echo "done $(date -u +%H:%M:%SZ)" >> "$ST/rc/summary.txt"
cat "$ST/rc/summary.txt" "$ST/det-summary.txt"
