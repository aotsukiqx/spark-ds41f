#!/bin/sh
# nodes.sh : read-only state of the four nodes: commit, dirty count, container, running requests, GPU temperatures,
# MemAvailable, and any bench/build process. Run on the head.
for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
  n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then
    echo "-- $n $(git -C ~/nvmodels/spark-ds41f rev-parse --short=9 HEAD </dev/null) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l) | $(docker ps --format '{{.Names}} {{.Image}} {{.Status}}' </dev/null | tr '\n' ';') | running=$(curl -s -m 5 http://127.0.0.1:8000/metrics </dev/null | grep -E '^vllm:num_requests_running' | awk '{print $2}' | cut -d. -f1 | tr '\n' ' ') | gpu=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits </dev/null | tr '\n' ' ')C | memavail=$(awk '/MemAvailable/{printf "%.1f", $2/1048576}' /proc/meminfo)GiB | procs=$(pgrep -af 'sonar|scan\.py|bin/spark|pytest|docker build|release_test_runner' </dev/null | grep -v -E 'pgrep|nodes.sh' | wc -l)"
  else
    ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$h" "cd ~/nvmodels/spark-ds41f; echo \"-- $n \$(git rev-parse --short=9 HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l) | \$(docker ps --format '{{.Names}} {{.Image}} {{.Status}}' </dev/null | tr '\n' ';') | running=\$(curl -s -m 5 http://127.0.0.1:8000/metrics </dev/null | grep -E '^vllm:num_requests_running' | awk '{print \$2}' | cut -d. -f1 | tr '\n' ' ') | gpu=\$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits </dev/null | tr '\n' ' ')C | memavail=\$(awk '/MemAvailable/{printf \"%.1f\", \$2/1048576}' /proc/meminfo)GiB | procs=\$(pgrep -af 'sonar|scan\.py|bin/spark|pytest|docker build|release_test_runner' </dev/null | grep -v -E 'pgrep' | wc -l)\"" < /dev/null
  fi
done
