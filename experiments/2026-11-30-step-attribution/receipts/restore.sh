#!/bin/sh
# Restore production after the 2026-11-30 step-attribution round: stop the arm, put the four nodes back at
# dcebc4d5b (clean), start config/cluster.json with --replace, doctor --live, health, docker ps; hold kept and refreshed.
M=$HOME/nvmodels/spark-ds41f; B=$HOME/rt1130a; R=$B/restore.rc; : > "$R"
RUNNING=${1:-experiments/2026-11-30-step-attribution/v3-lsa.json}
BASE=dcebc4d5bcc8004636b488cc7339afe180eaf484
beat() { python3 "$HOME/rt1130a/beat.py" "$1" </dev/null 2>&1; }
cd "$M" || { echo "rc=99 no checkout" >> "$R"; exit 1; }
echo "running-before-stop=$(curl -s -m 5 http://127.0.0.1:8000/metrics | grep -E '^vllm:num_requests_running' | awk '{print $2}')" >> "$R"
beat "step-attribution: restoring production"
if docker ps --filter name=spark-ds41f -q | grep -q .; then
  timeout 600 bin/spark --cluster-config "$RUNNING" cluster stop --apply --parallel > "$B/stop-arm.log" 2>&1 </dev/null
  echo "stop rc=$? $(date -u +%H:%M:%SZ) from $RUNNING" >> "$R"
else
  echo "stop rc=skipped (no container) $(date -u +%H:%M:%SZ)" >> "$R"
fi
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 $n "git -C ~/nvmodels/spark-ds41f checkout -q --detach $BASE" </dev/null 2>&1
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 $n "echo \"$n \$(git -C ~/nvmodels/spark-ds41f rev-parse --short=9 HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)\"" >> "$R" 2>&1 </dev/null
done
beat "step-attribution: production starting"
timeout 3600 bin/spark --cluster-config config/cluster.json cluster start --apply --replace > "$B/start-prod.log" 2>&1 </dev/null
echo "start rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
grep -E "^(live|plan|shape):|API ready at|cluster ready|ERROR|would refuse|refus|rolling" "$B/start-prod.log" >> "$R"
beat "step-attribution: production up; doctor"
timeout 300 bin/spark --cluster-config config/cluster.json doctor --live > "$B/doctor-prod.log" 2>&1 </dev/null; echo "doctor rc=$?" >> "$R"
grep -v -E "^WARN: (recommend|Kernel)|^  spark-" "$B/doctor-prod.log" | tail -3 >> "$R"
echo "health=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health) models=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/v1/models)" >> "$R"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 $n "echo \"$n: $(docker ps --filter name=spark-ds41f --format '{{.Image}} | {{.Status}}') image=$(docker inspect spark-ds41f --format '{{.Image}}') started-from=$(docker inspect spark-ds41f --format '{{index .Config.Labels \"spark.cluster-config\"}}') started=$(docker inspect spark-ds41f --format '{{.State.StartedAt}}')\"" >> "$R" 2>&1 </dev/null
done
python3 - <<'PY' >> "$R"
import json, os, datetime
p = os.path.expanduser("~/spark-hold.json"); h = json.load(open(p))
h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["note"] = ("experiments/2026-11-30-step-attribution/ ; dispatch ctx_0d6ff8c657d0 task_020e19d18c10; "
             "ablations finished, production (config/cluster.json) restored by the worker, nodes at dcebc4d5b; "
             "the window stays the owner's to close")
h["current"] = "step-attribution: production up; doctor"
json.dump(h, open(p, "w"), indent=2); print("hold updated:", h["heartbeat"])
PY
echo "rc=done" >> "$R"
