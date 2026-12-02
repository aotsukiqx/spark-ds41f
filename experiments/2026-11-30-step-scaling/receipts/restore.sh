#!/bin/sh
# restore production from config/cluster.json (form of 11-29 switch.sh); hold kept, heartbeat refreshed
M=$HOME/nvmodels/spark-ds41f; B=$HOME/rt1130; R=$B/restore.rc; : > "$R"
beat() { python3 "$HOME/rt1129/beat.py" "$1" </dev/null 2>&1; }
cd "$M" || { echo "rc=99 no checkout" >> "$R"; exit 1; }
beat "step-scaling: restoring production"
if docker ps --filter name=spark-ds41f -q | grep -q .; then
  timeout 600 bin/spark --cluster-config experiments/2026-11-29-site-on-main/tp4-switched-dev.json cluster stop --apply --parallel > "$B/stop-dev.log" 2>&1 </dev/null
  echo "stop rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
fi
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 $n "echo \"$n \$(git -C ~/nvmodels/spark-ds41f rev-parse --short=9 HEAD) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)\"" >> "$R" 2>&1 </dev/null
done
beat "step-scaling: production starting"
timeout 3600 bin/spark --cluster-config config/cluster.json cluster start --apply --replace > "$B/start-prod.log" 2>&1 </dev/null
echo "start rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
grep -E "^(live|plan|shape):|API ready at|cluster ready|ERROR|would refuse" "$B/start-prod.log" >> "$R"
beat "step-scaling: production up; doctor"
timeout 300 bin/spark --cluster-config config/cluster.json doctor --live > "$B/doctor-prod.log" 2>&1 </dev/null; echo "doctor rc=$?" >> "$R"
grep -v -E "^WARN: (recommend|Kernel)|^  spark-" "$B/doctor-prod.log" | tail -3 >> "$R"
echo "health=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health) image=$(docker inspect spark-ds41f --format '{{.Config.Image}} {{.Image}}') started-from=$(docker inspect spark-ds41f --format '{{index .Config.Labels "spark.cluster-config"}}') started=$(docker inspect spark-ds41f --format '{{.State.StartedAt}}')" >> "$R"
python3 - <<'PY' >> "$R"
import json, os, datetime
p = os.path.expanduser("~/spark-hold.json"); h = json.load(open(p))
h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["note"] = "experiments/2026-11-30-step-scaling/ ; dispatch ctx_42d3ee1fa4fb task_13d08d1aedcb; scan finished, production (config/cluster.json) restored by the worker; the window stays the owner's to close"
json.dump(h, open(p, "w"), indent=2); print("hold updated:", h["heartbeat"])
PY
echo "rc=done" >> "$R"
