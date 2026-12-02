#!/bin/bash
# copy_traces.sh [DEST] : the profiled rounds' traces, from every node's checkout cache directory
# (~/nvmodels/spark-ds41f/cache/profiles/step-attr/<round>/rank*.<id>.pt.trace.json.gz, written by the
# engine as root) into a persistent place on the head: DEST/<node>/<round>/ (default
# ~/traces-1201-step-attr). The cache directory changes with later boots, so this is the window's copy.
# Prints every file with its size and a sha256 listing in DEST/sha256.txt.
D=${1:-$HOME/traces-1201-step-attr}
S=nvmodels/spark-ds41f/cache/profiles/step-attr
mkdir -p "$D"
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then
    mkdir -p "$D/$n" && cp -r -p "$HOME/$S/." "$D/$n/"
  else
    mkdir -p "$D/$n" && scp -q -o BatchMode=yes -r "$h:$S/." "$D/$n/"
  fi
  echo "$n rc=$?"
done
cd "$D" && find . -type f -name '*.json.gz' | sort | xargs sha256sum > "$D/sha256.txt"
echo "files: $(wc -l < "$D/sha256.txt"), bytes: $(find . -type f -name '*.json.gz' -printf '%s\n' | awk '{s+=$1} END {print s}')"
cat "$D/sha256.txt" | awk '{print substr($1,1,16), $2}'
