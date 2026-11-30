#!/bin/bash
# proof.sh LABEL ARM SUITE OUTBASE : one suite run (a one-step stall suite) between two
# snapshots of the step-tokens histogram, with a 0.2 s sample of the iteration counter and
# token sum beside it. ARM is the profile the live service was started from (bench checks the
# service against it), SUITE the suite file, OUTBASE the run directory under
# results/private/suites. Everything lands under ~/rt1130b: hist/LABEL-{before,after}.json,
# hist/LABEL-series.txt, rc/LABEL.txt, logs/LABEL.log. Exit 98 when a snapshot fails.
R="$HOME/rt1130b"
label=$1
arm=$2
suite=$3
outbase=$4
python3 "$R/scripts/hist.py" snap "$R/hist/$label-before.json" > "$R/logs/$label-hist-before.log" 2>&1 || exit 98
rm -f "$R/hist/$label.stop"
python3 "$R/scripts/sample.py" "$R/hist/$label-series.txt" --interval 0.2 --stop "$R/hist/$label.stop" --max-s 1800 \
  > "$R/logs/$label-sample.log" 2>&1 < /dev/null &
sampler=$!
bash "$R/scripts/run_step.sh" "$label" ./bin/spark --cluster-config "$arm" bench --suite "$suite" --compare none \
  --allow-mismatch --cool-below 60 --label "$label" --output "results/private/suites/$outbase/$label"
rc=$?
touch "$R/hist/$label.stop"
sleep 1
kill "$sampler" 2>/dev/null
python3 "$R/scripts/hist.py" snap "$R/hist/$label-after.json" > "$R/logs/$label-hist-after.log" 2>&1 || exit 98
python3 "$R/scripts/hist.py" delta "$R/hist/$label-before.json" "$R/hist/$label-after.json" > "$R/hist/$label-delta.txt" 2>&1
echo "$label proof rc=$rc $(date -u +%H:%M:%SZ)"
exit $rc
