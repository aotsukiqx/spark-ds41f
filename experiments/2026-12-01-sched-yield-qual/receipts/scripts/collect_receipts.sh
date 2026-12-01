#!/bin/sh
# collect_receipts.sh : assemble ~/rt1201a/receipts/ from the window's raw outputs (to be copied to the Mac into
# experiments/2026-12-01-sched-yield-qual/receipts/). Repository ignores *.log: logs are renamed *.log.txt. The
# containers' logs, the model steps' text (model.json.gz) and the suites' run directories stay on the head.
R=$HOME/rt1201a; O=$R/receipts; rm -rf "$O"; mkdir -p "$O"
cpdir() { src=$1; dst=$2; [ -d "$src" ] || return 0; mkdir -p "$dst"; cp -r "$src"/. "$dst"/; }
logs_txt() { find "$1" -name '*.log' -type f | while read -r f; do mv "$f" "$f.txt"; done; }
# build: both image builds (the first under first/), the digests, the memory and temperature samples; the stop; the nodes
cpdir "$R/build" "$O/build"; cpdir "$R/stop" "$O/stop"; cpdir "$R/nodes" "$O/nodes"
cp "$R/prepare-plan.log" "$O/build/first/prepare-plain.log.txt" 2>/dev/null
cp "$R/scripts/nodes.sh" "$O/nodes/nodes.sh"
# release tests: both gates (the first under *-first-gate*)
cpdir "$R/release-tests" "$O/release-tests"
# boots: every boot's rc, mount check, log scan, start and stop logs, env and command
cpdir "$R/boots" "$O/boots"
# the steps of each arm: rc, the determinism summary, the logs, the memory and temperature samples
for d in "$R"/steps-*; do
  [ -d "$d" ] || continue; n=$(basename "$d"); n=${n#steps-}
  cpdir "$d/rc" "$O/suites/rc/$n"; cpdir "$d/logs" "$O/suites/logs/$n"
  [ -f "$d/det-summary.txt" ] && cp "$d/det-summary.txt" "$O/suites/rc/$n/"
  mkdir -p "$O/memwatch/$n"; cp "$d"/memwatch-*.csv "$O/memwatch/$n/" 2>/dev/null
done
for f in "$R"/steps-*.out "$R"/steps-rest/context-step-*.out; do [ -f "$f" ] && cp "$f" "$O/suites/"; done
# the by-hand context step: its one-step suite, metadata and the thermal counters read before and after it
cpdir "$R/suites-defs" "$O/suites-defs"; cp "$R"/steps-rest/thermal-*.txt "$O/suites/rc/rest/" 2>/dev/null
[ -f "$R/restore.out" ] && cp "$R/restore.out" "$O/restore/restore.out.txt"
"$R/scripts/nodes.sh" > "$O/nodes/nodes-final.txt" 2>&1
cpdir "$R/tables" "$O/tables"; cpdir "$R/restore" "$O/restore"
# suites: every run's suite.json, conditions.json and step results (not model.json.gz)
for run in "$R"/suites/*; do [ -d "$run" ] || continue; rn=$(basename "$run")
  for lab in "$run"/*; do [ -d "$lab" ] || continue; ln=$(basename "$lab")
    mkdir -p "$O/suites/$rn/$ln"; find "$lab" -maxdepth 1 -type f ! -name 'model.json.gz' -exec cp {} "$O/suites/$rn/$ln/" \; ; done; done
cpdir "$R/scripts" "$O/scripts"
logs_txt "$O"
rm -rf "$O/scripts/__pycache__"
find "$O" -type d -empty -delete 2>/dev/null
du -sh "$O"; find "$O" -type f | wc -l; find "$O" -type f -size +2M
