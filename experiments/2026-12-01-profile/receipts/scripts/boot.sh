#!/bin/sh
# boot.sh [RUNNING_CONFIG] : one boot of the profiled arm for the 2026-12-01 step-attribution profile.
# Stops what serves (started from RUNNING_CONFIG, default config/cluster.json) after confirming no
# request runs, starts experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json, then probes
# /v1/models and inspects the container. Records under ~/rt1201b: boot.rc (every step's rc and the
# probes), boot.stop.log, boot.start.log, boot.env.txt, boot.cmd.json, production-commit.txt (the
# commit production ran from, which restore.sh puts the nodes back at). Run on the head from any
# directory; the checkout's bin/spark does the work. Exit 1 when the arm did not come up.
RUNNING=${1:-config/cluster.json}
M=$HOME/nvmodels/spark-ds41f; B=$HOME/rt1201b
ARM=experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json
R=$B/boot.rc
mkdir -p "$B"
: > "$R"
beat() { [ -f "$HOME/spark-hold.json" ] && python3 - "$1" <<'PY' >> "$R" 2>&1
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json"); h = json.load(open(p))
h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["current"] = sys.argv[1]; json.dump(h, open(p, "w"), indent=2); print("hold heartbeat:", h["heartbeat"], "|", h["current"])
PY
}
cd "$M" || { echo "rc=99 no checkout" >> "$R"; exit 1; }
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$n" "echo \"$n \$(git -C ~/nvmodels/spark-ds41f rev-parse HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l)\"" >> "$R" 2>&1 </dev/null
done
echo "arm=$ARM running=$RUNNING $(date -u +%FT%TZ)" >> "$R"
running=$(curl -s -m 5 http://127.0.0.1:8000/metrics </dev/null | grep -E '^vllm:num_requests_running' | awk '{print $2}' | cut -d. -f1)
echo "running-before-stop=${running:-unknown}" >> "$R"
case "${running:-unknown}" in 0|unknown) ;; *) echo "refusing: $running requests running on production" >> "$R"; cat "$R"; exit 1;; esac
beat "profile-prep: stopping for the profiled arm"
if docker ps --filter name=spark-ds41f -q </dev/null | grep -q .; then
  timeout 600 bin/spark --cluster-config "$RUNNING" cluster stop --apply --parallel > "$B/boot.stop.log" 2>&1 </dev/null
  echo "stop rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
else
  echo "stop rc=skipped (no container) $(date -u +%H:%M:%SZ)" >> "$R"
fi
beat "profile-prep: starting the profiled arm"
timeout 3600 bin/spark --cluster-config "$ARM" cluster start --replace --apply --unqualified-shape > "$B/boot.start.log" 2>&1 </dev/null
echo "start rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
grep -E "^(live|plan|shape):|API ready at|cluster ready|ERROR|would refuse|refus|rolling" "$B/boot.start.log" >> "$R" 2>&1
echo "models=$(curl -s -m 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/v1/models </dev/null) $(date -u +%H:%M:%SZ)" >> "$R"
docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | sort > "$B/boot.env.txt"
docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null > "$B/boot.cmd.json"
echo "image=$(docker inspect spark-ds41f --format '{{.Config.Image}} {{.Image}}' </dev/null) started-from=$(docker inspect spark-ds41f --format '{{index .Config.Labels "spark.cluster-config"}}' </dev/null) started=$(docker inspect spark-ds41f --format '{{.State.StartedAt}}' </dev/null)" >> "$R" 2>&1
echo "cmd_profiler=$(grep -o -- '--profiler-config[^-]*' "$B/boot.cmd.json" | head -c 400)" >> "$R"
echo "env_DEV=$(grep '^VLLM_SERVER_DEV_MODE=' "$B/boot.env.txt") env_LSA=$(grep -c '^VLLM_DS41_LSA=' "$B/boot.env.txt")" >> "$R"
mkdir -p "$B/traces" && for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  if [ "$n" = spark-eb1a ]; then docker exec spark-ds41f sh -c 'mkdir -p /cache/profiles/step-attr && ls -la /cache/profiles/step-attr' </dev/null
  else ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$n" "docker exec spark-ds41f sh -c 'mkdir -p /cache/profiles/step-attr && ls -la /cache/profiles/step-attr'" </dev/null 2>&1; fi | sed "s/^/$n: /" | head -4 >> "$R/traces/dir-$n.txt"
done
# The commit production ran from (the head's line above), for restore.sh; written once.
[ -s "$B/production-commit.txt" ] || grep -E '^spark-eb1a [0-9a-f]{40} ' "$R" | awk '{print $2}' > "$B/production-commit.txt"
beat "profile-prep: profiled arm booted"
echo "rc=done" >> "$R"
cat "$R"
grep -q -- '--profiler-config' "$B/boot.cmd.json" || { echo "the container's command carries no --profiler-config" >&2; exit 1; }
grep -q 'models=200' "$R" || exit 1
