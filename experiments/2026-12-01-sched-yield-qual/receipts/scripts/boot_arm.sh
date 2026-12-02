#!/bin/sh
# boot_arm.sh ARM PREV LABEL : (re)boot ARM on the head for window A (2026-12-01). ARM and PREV are repo-relative
# cluster configs: ARM is started (--replace --apply --unqualified-shape); PREV names the config the running containers
# were started from (they are stopped and removed, their logs kept first; "none" when nothing runs). Records under
# ~/rt1201a/boots/LABEL.*: rc (every step and the probes), stop.log, start.log, env.txt, cmd.json, mount-check.txt,
# logscan.txt; the containers' logs under ~/rt1201a/logs/container-LABEL-{prev,}-<node>.log. Exit 1 when the arm did
# not come up (cluster start then rolls the previous containers back by itself; the cause is in the start log).
A=$1; RUNNING=$2; L=$3
M=$HOME/nvmodels/spark-ds41f; B=$HOME/rt1201a/boots; G=$HOME/rt1201a/logs
mkdir -p "$B" "$G"
R=$B/$L.rc; : > "$R"
beat() { [ -f "$HOME/spark-hold.json" ] && python3 - "$1" <<'PY' >> "$R" 2>&1
import datetime, json, os, sys
p = os.path.expanduser("~/spark-hold.json"); h = json.load(open(p))
h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["current"] = sys.argv[1]; json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
print("hold heartbeat:", h["heartbeat"], "|", h["current"])
PY
}
cd "$M" || { echo "rc=99 no checkout" >> "$R"; exit 1; }
echo "arm=$A running=$RUNNING $(date -u +%FT%TZ)" >> "$R"
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$n" "echo \"$n \$(git -C ~/nvmodels/spark-ds41f rev-parse --short=9 HEAD </dev/null) dirty=\$(git -C ~/nvmodels/spark-ds41f status --porcelain </dev/null | wc -l)\"" >> "$R" 2>&1 </dev/null
done
running=$(curl -s -m 5 http://127.0.0.1:8000/metrics </dev/null | grep -E '^vllm:num_requests_running' | awk '{print $2}' | cut -d. -f1)
echo "running-before-stop=${running:-unknown}" >> "$R"
case "${running:-unknown}" in 0|unknown) ;; *) echo "refusing: $running requests running" >> "$R"; cat "$R"; exit 1;; esac
if docker ps --filter name=spark-ds41f -q </dev/null | grep -q .; then
  for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
    n=${spec%%:*}; h=${spec#*:}
    if [ "$h" = 127.0.0.1 ]; then docker logs spark-ds41f > "$G/container-$L-prev-$n.log" 2>&1 < /dev/null
    else ssh -n -o BatchMode=yes "$h" "docker logs spark-ds41f </dev/null" > "$G/container-$L-prev-$n.log" 2>&1; fi
  done
  beat "window A: stopping for $L"
  timeout 600 ./bin/spark --cluster-config "$RUNNING" cluster stop --apply --remove --parallel > "$B/$L.stop.log" 2>&1 </dev/null
  echo "stop rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
else
  echo "stop rc=skipped (no container running) $(date -u +%H:%M:%SZ)" >> "$R"
fi
beat "window A: starting $L ($A)"
timeout 3600 ./bin/spark --cluster-config "$A" cluster start --replace --apply --unqualified-shape > "$B/$L.start.log" 2>&1 </dev/null
echo "start rc=$? $(date -u +%H:%M:%SZ)" >> "$R"
grep -E "^(live|plan|shape):|API ready at|cluster ready|ERROR|would refuse|refus|rolling|rolling back" "$B/$L.start.log" >> "$R" 2>&1
echo "models=$(curl -s -m 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/v1/models </dev/null) $(date -u +%H:%M:%SZ)" >> "$R"
if docker ps --filter name=spark-ds41f -q </dev/null | grep -q .; then
  docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' </dev/null | sort > "$B/$L.env.txt"
  docker inspect spark-ds41f --format '{{json .Config.Cmd}}' </dev/null > "$B/$L.cmd.json"
  echo "image=$(docker inspect spark-ds41f --format '{{.Config.Image}} {{.Image}}' </dev/null) started-from=$(docker inspect spark-ds41f --format '{{index .Config.Labels "spark.cluster-config"}}' </dev/null) started=$(docker inspect spark-ds41f --format '{{.State.StartedAt}}' </dev/null)" >> "$R" 2>&1
  echo "env_DEV=$(grep '^VLLM_SERVER_DEV_MODE=' "$B/$L.env.txt") env_TIER=$(grep '^SPARK_DS41F_PREFILL_CHUNK_TIER=' "$B/$L.env.txt") env_LSA=$(grep -c '^VLLM_DS41_LSA=' "$B/$L.env.txt")" >> "$R"
  echo "cmd_spec=$(grep -o -- '--speculative-config[^-]*' "$B/$L.cmd.json" | head -c 400)" >> "$R"
  echo "cmd_yield=$(grep -o -- '--prefill-yield[^]]*' "$B/$L.cmd.json" | head -c 300)" >> "$R"
fi
{
  echo "mount check $L $(date -u +%FT%TZ)"
  for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
    n=${spec%%:*}; h=${spec#*:}
    if [ "$h" = 127.0.0.1 ]; then
      echo "-- $n $(git rev-parse --short HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l)"
      docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}; {{.Config.Image}} {{.Image}} {{index .Config.Labels "spark.cluster-config"}}' < /dev/null
    else
      ssh -n -o BatchMode=yes "$h" "cd ~/nvmodels/spark-ds41f; echo \"-- \$(hostname) \$(git rev-parse --short HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"; docker inspect spark-ds41f --format '{{range .HostConfig.Binds}}{{println .}}{{end}}; {{.Config.Image}} {{.Image}} {{index .Config.Labels \"spark.cluster-config\"}}' </dev/null" < /dev/null
    fi
  done
  echo "health $(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8000/health < /dev/null)"
} > "$B/$L.mount-check.txt" 2>&1
{
  echo "log scan $L $(date -u +%FT%TZ)"
  for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do
    n=${spec%%:*}; h=${spec#*:}
    if [ "$h" = 127.0.0.1 ]; then docker logs spark-ds41f < /dev/null > "$G/container-$L-$n.log" 2>&1
    else ssh -n -o BatchMode=yes "$h" "docker logs spark-ds41f </dev/null" > "$G/container-$L-$n.log" 2>&1; fi
    f="$G/container-$L-$n.log"
    echo "-- $n lines $(wc -l < "$f") KernelNotPreparedError $(grep -c KernelNotPreparedError "$f") Traceback $(grep -c Traceback "$f") ERROR $(grep -c ' ERROR ' "$f")"
    grep -E "prefill chunks beside decode streams|num_spec_tokens=|TileLang warm index|API ready|Application startup complete|Init Complete|DSpark draft model loaded|JIT kernel warmup.*100%" "$f" | sed -E 's/^([0-9T:.-]+Z) \(([A-Za-z_0-9]+) pid=[0-9]+\) /\1 \2 /' | cut -c1-230 | head -16
  done
  echo "spec counters after boot: $(curl -s -m 5 http://127.0.0.1:8000/metrics </dev/null | grep -E '^vllm:spec_decode_num_(drafts|accepted_tokens|draft_tokens)_total' | tr '\n' ' ')"
} > "$B/$L.logscan.txt" 2>&1
beat "window A: $L booted"
echo "rc=done $(date -u +%H:%M:%SZ)" >> "$R"
cat "$R"
grep -q 'models=200' "$R" || exit 1
