#!/bin/sh
# One boot of an arm of experiments/2026-11-30-step-attribution: stop what runs, start the arm, probe, inspect.
# Usage: boot.sh <arm name> <config the running container was started from>  (logs under ~/rt1130a)
A=$1; RUNNING=$2; M=$HOME/nvmodels/spark-ds41f; B=$HOME/rt1130a; ARM=experiments/2026-11-30-step-attribution/$A.json
R=$B/$A.boot.rc; : > "$R"
beat() { python3 "$HOME/rt1130a/beat.py" "$1" </dev/null 2>&1; }
cd "$M" || { echo "rc=99 no checkout" >> "$R"; exit 1; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 $n "echo \"$n \$(git -C ~/nvmodels/spark-ds41f rev-parse --short=9 HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)\"" >> "$R" 2>&1 </dev/null
done
echo "running-before-stop=$(curl -s -m 5 http://127.0.0.1:8000/metrics | grep -E '^vllm:num_requests_running' | awk '{print $2}')" >> "$R"
beat "step-attribution: stopping for $A"
if docker ps --filter name=spark-ds41f -q | grep -q .; then
  timeout 600 bin/spark --cluster-config "$RUNNING" cluster stop --apply --parallel > "$B/$A.stop.log" 2>&1 </dev/null
  echo "stop rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
else
  echo "stop rc=skipped (no container) $(date -u +%H:%M:%SZ)" >> "$R"
fi
beat "step-attribution: starting $A"
timeout 3600 bin/spark --cluster-config "$ARM" cluster start --replace --apply --unqualified-shape > "$B/$A.start.log" 2>&1 </dev/null
echo "start rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
grep -E "^(live|plan|shape):|API ready at|cluster ready|ERROR|would refuse|refus" "$B/$A.start.log" >> "$R" 2>&1
echo "models=$(curl -s -m 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/v1/models) $(date -u +%H:%M:%SZ)" >> "$R"
echo "image=$(docker inspect spark-ds41f --format '{{.Config.Image}} {{.Image}}') started-from=$(docker inspect spark-ds41f --format '{{index .Config.Labels "spark.cluster-config"}}') started=$(docker inspect spark-ds41f --format '{{.State.StartedAt}}')" >> "$R" 2>&1
docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | sort > "$B/$A.env.txt"
docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null > "$B/$A.cmd.json"
echo "cmd_spec=$(docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null | grep -o -- '--speculative-config[^-]*' | head -c 300)" >> "$R"
echo "env_LSA=$(grep -c '^VLLM_DS41_LSA=' "$B/$A.env.txt") $(grep '^VLLM_DS41_LSA=' "$B/$A.env.txt") env_DEV=$(grep '^VLLM_SERVER_DEV_MODE=' "$B/$A.env.txt")" >> "$R"
beat "step-attribution: $A booted"
echo "rc=done" >> "$R"
cat "$R"
