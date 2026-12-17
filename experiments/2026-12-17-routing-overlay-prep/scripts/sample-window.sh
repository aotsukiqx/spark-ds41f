#!/bin/bash
# sample-window.sh MINUTES : on the head, record production /metrics once a minute and count the rank-0
# [route_stats] lines written during that minute; append to ~/rt1217rs/sample-metrics.tsv and print a
# summary at the end. Reads only; sends no requests. The route delta is progress only (--since has
# second granularity); the exact receipt is taken from the full container log in brief step 6.
M=${1:?minutes to sample}
D=~/rt1217rs
mkdir -p "$D"
T="$D/sample-metrics.tsv"
if [ ! -s "$T" ]; then
  printf 't_end_utc\tsteps\tgen_tokens\trunning\twaiting\troute_delta\troute_total\n' > "$T"
fi
[ -s "$D/route_total.txt" ] || echo 0 > "$D/route_total.txt"
total=$(cat "$D/route_total.txt")
metrics() {
  curl -sf --max-time 10 http://localhost:8000/metrics </dev/null | awk '
    /^vllm:iteration_tokens_total_count([{ ]|$)/ {s=$NF}
    /^vllm:generation_tokens_total([{ ]|$)/ {g=$NF}
    /^vllm:num_requests_running([{ ]|$)/ {r=$NF}
    /^vllm:num_requests_waiting([{ ]|$)/ {w=$NF}
    END {
      if (s=="" || g=="") { print "unknown unknown na na"; exit }
      printf "%d %d %s %s\n", int(s+0), int(g+0), (r==""?"na":int(r+0)), (w==""?"na":int(w+0))
    }'
}
read -r s0 g0 r0 w0 <<<"$(metrics)"
if [ "$s0" = "unknown" ]; then
  echo "ABORT: metrics unreadable at start"
  exit 2
fi
t0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
s1=$s0; g1=$g0; t1=$t0
for i in $(seq 1 "$M"); do
  sleep 60
  t1=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  read -r s1 g1 r1 w1 <<<"$(metrics)"
  if [ "$s1" = "unknown" ]; then
    echo "WARN: metrics unreadable at minute $i"
    printf '%s\tunknown\tunknown\tna\tna\t0\t%s\n' "$t1" "$total" >> "$T"
    t0=$t1
    continue
  fi
  delta=$(docker logs --since "$t0" spark-ds41f 2>&1 | grep -c '\[route_stats\]' || true)
  [ -n "$delta" ] || delta=0
  total=$((total + delta))
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$t1" "$s1" "$g1" "$r1" "$w1" "$delta" "$total" >> "$T"
  echo "$total" > "$D/route_total.txt"
  echo "minute $i/$M $t1 steps=$s1 gen=$g1 running=$r1 waiting=$w1 route_delta=$delta route_total=$total"
  t0=$t1
done
steps_delta=$((s1 - s0))
gen_delta=$((g1 - g0))
echo "summary minutes=$M start=$t0 end=$t1 steps_start=$s0 steps_end=$s1 steps_delta=$steps_delta gen_delta=$gen_delta route_total=$total"
