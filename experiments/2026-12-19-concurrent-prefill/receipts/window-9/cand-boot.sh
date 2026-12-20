#!/bin/bash
# cand boot: the dev arm (experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json) with --replace, then per-node facts and the boot gate.
# Exit: 97 outside the checkout, the start's own rc when it is not 0, 3 when the gate fails.
cd ~/nvmodels/spark-ds41f || exit 97
F=~/rt1219/boot-cand.txt
date -u +%FT%TZ
./bin/spark --cluster-config experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json cluster start --replace --apply </dev/null; src=$?
echo "start rc=$src"
date -u +%FT%TZ
[ "$src" = 0 ] || exit "$src"
echo "experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json" > ~/rt1219/active-arm.txt
for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
  ssh -n $n "docker inspect spark-ds41f --format 'running {{.State.Running}} image {{.Config.Image}} id {{.Image}} profile {{index .Config.Labels \"spark.cluster-config\"}}'; docker inspect spark-ds41f --format '{{json .Config.Cmd}}' | grep -o '/hub/DeepSeek-V4.1-Flash-[0-9]*' | sort -u; docker inspect spark-ds41f --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -c '^VLLM_SERVER_DEV_MODE=1$' | sed 's/^/dev=/'; docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" </dev/null
done > "$F"
cat "$F"
echo "reused_true=$(grep -c 'reused=True' "$F") written_zero=$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ') written_positive=$(grep 'reused=True' "$F" | grep -vc 'written_bytes=0 ') reused_false=$(grep -c 'reused=False' "$F")"
G=0
[ "$(grep -c 'running true' "$F")" = 4 ] && [ "$(grep -c 'image spark-ds41f:copy31-image-1' "$F")" = 4 ] \
  && [ "$(grep -c 'id sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1' "$F")" = 4 ] \
  && [ "$(grep -c 'profile experiments/2026-12-19-concurrent-prefill/tp4-switched-arm0-dev.json' "$F")" = 4 ] \
  && [ "$(grep -c '/hub/DeepSeek-V4.1-Flash-1214' "$F")" = 4 ] && [ "$(grep -c '^dev=1$' "$F")" = 4 ] \
  && [ "$(grep -c 'reused=True' "$F")" = 8 ] && [ "$(grep 'reused=True' "$F" | grep -c 'written_bytes=0 ')" = 8 ] \
  && [ "$(grep -c 'reused=False' "$F")" = 0 ] && G=1
[ "$G" = 1 ] && echo "boot gate ok (cand)" || { echo "ABORT: boot gate failed"; exit 3; }
