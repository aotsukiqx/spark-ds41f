#!/bin/bash
# depth_phase.sh SHA : window B (2026-12-01), from the profiled arm to the draft-depth screen. On the head:
# 1. copy every node's trace files of the profile rounds out of the checkout's cache directory into
#    ~/traces-1201-step-attr/<node>/ (the cache directory changes with later boots);
# 2. keep the profiled arm's container logs on the four nodes, stop and remove its containers;
# 3. relay SHA of site/on-main (the bundle /tmp/up.bundle, made on the Mac with ad1bfecd0..site/on-main)
#    to the four nodes and detach there;
# 4. render the depth arms d2.json and d3.json for the head beside the dev arm's render.
# Records under ~/rt1201b: copy-traces.txt, logs/container-profiled-<node>.log, logs/stop-profiled.log,
# relay-depth.txt, renders/d2.spark-eb1a.txt, renders/d3.spark-eb1a.txt, depth-phase.rc. Stops at the
# first failure. The hold's heartbeat is refreshed.
sha=$1
R="$HOME/rt1201b"; D="$R/depth"; M="$HOME/nvmodels/spark-ds41f"
mkdir -p "$D/logs" "$R/renders" "$R/restore/rc"
RC="$R/depth-phase.rc"; : > "$RC"
step() { echo "$1 start $(date -u +%H:%M:%SZ)" >> "$RC"; }
done_() { echo "$1 rc=$2 $(date -u +%H:%M:%SZ)" >> "$RC"; [ "$2" = 0 ] || { echo "stopped at $1"; exit "$2"; }; }
beat() { bash "$R/scripts/hold.sh" "$1" > /dev/null 2>&1 < /dev/null; }
cd "$M" || exit 97
beat "window B: profile rounds done; copying traces, stopping the profiled arm, relaying the depth arms"
step copy-traces; bash "$R/scripts/copy_traces.sh" > "$R/copy-traces.txt" 2>&1 < /dev/null; done_ copy-traces $?
cat "$R/copy-traces.txt" | tail -n 20
step container-logs
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then docker logs spark-ds41f > "$D/logs/container-profiled-$n.log" 2>&1 < /dev/null
  else ssh -n -o BatchMode=yes "$h" "docker logs spark-ds41f </dev/null" > "$D/logs/container-profiled-$n.log" 2>&1; fi
done
done_ container-logs 0
step stop-profiled
timeout 600 ./bin/spark --cluster-config experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json cluster stop --apply --remove --parallel > "$R/logs/stop-profiled.log" 2>&1 < /dev/null
rc=$?; done_ stop-profiled $rc
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then echo "$n containers after stop: $(docker ps -a --filter name=spark-ds41f --format '{{.Names}} {{.Status}}' </dev/null | tr '\n' ';')" >> "$RC"
  else ssh -n -o BatchMode=yes "$h" "echo \"$n containers after stop: \$(docker ps -a --filter name=spark-ds41f --format '{{.Names}} {{.Status}}' </dev/null | tr '\n' ';')\"" </dev/null >> "$RC"; fi
done
step relay
bash "$R/scripts/relay_all.sh" "$sha" site/on-main > "$R/relay-depth.txt" 2>&1 < /dev/null; done_ relay $?
cat "$R/relay-depth.txt"
step render
for a in d2 d3; do
  ./bin/spark --cluster-config "experiments/2026-12-01-draft-depth/$a.json" render spark-eb1a > "$R/renders/$a.spark-eb1a.txt" 2> "$R/renders/$a.spark-eb1a.err" </dev/null
  echo "render $a rc=$? sha256 $(sha256sum "$R/renders/$a.spark-eb1a.txt" | cut -c1-64) tokens $(python3 -c "import shlex,sys;print(len(shlex.split(open(sys.argv[1]).read())))" "$R/renders/$a.spark-eb1a.txt" </dev/null)" >> "$RC"
done
./bin/spark --cluster-config experiments/2026-11-29-site-on-main/tp4-switched-dev.json render spark-eb1a > "$R/renders/tp4-switched-dev-after-relay.spark-eb1a.txt" 2>/dev/null </dev/null
echo "render dev (after relay) sha256 $(sha256sum "$R/renders/tp4-switched-dev-after-relay.spark-eb1a.txt" | cut -c1-64)" >> "$RC"
echo "overlay on the head: $(sha256sum experiments/2026-12-01-draft-depth/screen/confidence.py | cut -c1-64)" >> "$RC"
done_ render 0
cat "$RC"
