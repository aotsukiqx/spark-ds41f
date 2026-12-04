#!/bin/sh
# The CPU mock over this record's bundle: both timings, twice each; the judge over each pair
# and over one run of each; then the first window's bundle (89b8473f4) under the same mock,
# which reproduces what the window saw. Run from anywhere on the Mac.
#   PF   the reconstructed vllm/models/glm5next/nvidia/l2_prefetch.py of the production patch chain
#   OLD  a directory holding 89b8473f4's lowg_down.py
#        (git show 89b8473f4:experiments/2026-12-04-lowg-down-probe/bundles/lowg-down/lowg_down.py)
set -u
RECORD=$(cd "$(dirname "$0")/../.." && pwd)
MOCK="$RECORD/receipts/mock"
PF=${PF:?set PF} OLD=${OLD:?set OLD}
WORK=$(mktemp -d)
for mode in on off; do
  for run in 1 2; do
    name=$([ "$mode" = on ] && echo events || echo replay)-r$run
    LOWG_MOCK_EVENTS=$mode LOWG_MOCK_GARBAGE=random python3 "$MOCK/run_mock.py" \
      "$RECORD/bundles/lowg-down" "$PF" "$WORK/$name" > "$WORK/$name.log" 2>&1
    echo "$name rc=$? $(tail -1 "$WORK/$name.log")"
    cp "$WORK/$name/output.txt" "$MOCK/output-$name.txt"
  done
done
echo "== the bits and the keys of each run"
for name in events-r1 events-r2 replay-r1 replay-r2; do
  grep '"case"' "$WORK/$name/output.txt" | python3 -c '
import json, sys
for line in sys.stdin:
    r = json.loads(line)
    if r["case"] == "bits":
        print("bits", r["series"], r["experts"], "differs_at", r["differs_at"], "non_route_differs_at",
              r["non_route_differs_at"], "chains", len(r["max_abs_diff"]), "max_abs_diff all 0.0:",
              all(c[k] == 0.0 for c in r["max_abs_diff"] for k in ("down", "filled")))
    elif r["case"] == "point":
        for state in ("off", "on"):
            d = r[state]["derived"]
            print("point", r["series"], r["experts"], r["timing"], state, sorted(r[state]["arms"]),
                  d["method"], sorted(d))
    else:
        print(json.dumps(r)[:300])
'
done
echo "== judge over the two event runs, the two replay runs, and one of each"
for pair in "events-r1 events-r2" "replay-r1 replay-r2" "events-r1 replay-r2"; do
  set -- $pair
  echo "-- judge $1 $2"
  python3 "$RECORD/bundles/lowg-down/judge.py" "$WORK/$1/output.txt" "$WORK/$2/output.txt" | grep -v -E '^ *(${|\[[,]?|\],?|-?[0-9]+,|"[a-z]+"[,]?)$'
  echo "judge rc=$?"
done
echo "== the first window's bundle under the same mock"
for garbage in random nan zero; do
  LOWG_MOCK_EVENTS=on LOWG_MOCK_GARBAGE=$garbage python3 "$MOCK/run_mock.py" "$OLD" "$PF" "$WORK/old-$garbage" > "$WORK/old-$garbage.log" 2>&1
  echo "89b8473f4, events on, garbage $garbage: rc=$? $(tail -1 "$WORK/old-$garbage.log" | cut -c1-80)"
  grep '"case": "bits"' "$WORK/old-$garbage/output.txt" | cut -c1-120
done
LOWG_MOCK_EVENTS=off LOWG_MOCK_GARBAGE=random python3 "$MOCK/run_mock.py" "$OLD" "$PF" "$WORK/old-off" > "$WORK/old-off.log" 2>&1
echo "89b8473f4, events off: rc=$? $(grep -c . "$WORK/old-off.log") log lines; its last lines:"
grep -v '^    ' "$WORK/old-off.log" | tail -4 | cut -c1-160
rm -rf "$WORK"
