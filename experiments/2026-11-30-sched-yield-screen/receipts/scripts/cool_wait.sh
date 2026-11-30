#!/bin/bash
# cool_wait.sh [BELOW_C=60] [TIMEOUT_S=900] : wait until the hottest thermal zone of each of the
# four nodes reads below BELOW_C, as bin/spark bench --cool-below does before every suite step;
# for a probe that bench does not run. Run on the head (it reaches the three workers by their
# management addresses, config/nodes-switched.local.json). Prints every node's reading when it
# returns. Exit 1 on timeout.
below=${1:-60}
timeout=${2:-900}
start=$(date +%s)
while :; do
  worst=0
  line=""
  for n in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
    name=${n%%:*}
    host=${n#*:}
    if [ "$host" = 127.0.0.1 ]; then
      t=$(cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1)
    else
      t=$(ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$host" 'cat /sys/class/thermal/thermal_zone*/temp </dev/null | sort -n | tail -1' 2>/dev/null)
    fi
    t=${t:-999999}
    line="$line $name=$((t / 1000))"
    [ "$t" -gt "$worst" ] && worst=$t
  done
  now=$(date +%s)
  if [ "$worst" -lt $((below * 1000)) ]; then echo "cool after $((now - start)) s:$line"; exit 0; fi
  if [ $((now - start)) -gt "$timeout" ]; then echo "timeout after $((now - start)) s:$line"; exit 1; fi
  sleep 15
done
