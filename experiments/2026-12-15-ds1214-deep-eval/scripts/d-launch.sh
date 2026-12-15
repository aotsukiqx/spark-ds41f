#!/bin/bash
# Step D of the 1214 deep evaluation: the LongBench v2 full set through run_all.sh exactly as committed at
# b0bb73b21, run from the throwaway worktree (layout D-a). The sampler writes the worktree's own
# results/metrics.jsonl (the 12-05 results are removed from that working tree only); the ten minutes before
# the launch are the baseline run_all.sh takes itself. PY and CACHE point at the quality-harness checkout's
# .work/quality-eval-prep through run_all.sh's own environment variables; the script is not edited.
set -u
RUN=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/ds1214-longbench-run
Q=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/quality-harness/.work/quality-eval-prep
LB=$Q/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1
cd "$RUN" || exit 2
RES=$RUN/experiments/2026-12-05-longbench-full/results
KEEP=$RUN/.work/longbench-full
mkdir -p "$RES" "$KEEP"
if lsof -nP -iTCP:8903 -sTCP:LISTEN </dev/null 2>/dev/null | grep -q .; then
  echo "STOP: port 8903 (run_all.sh's PROXY_LISTEN) is in use; nothing started"; exit 3
fi
echo "D: sampler start $(date -u +%FT%TZ)" | tee "$KEEP/d-launch.txt"
python3 experiments/2026-12-01-quality-eval-1201/sample_metrics.py --url http://192.168.2.23:8000 --interval 5 --out "$RES/metrics.jsonl" </dev/null > "$KEEP/sampler.log" 2>&1 &
echo $! > "$KEEP/sampler.pid"
sleep 600
echo "D: run_all.sh start $(date -u +%FT%TZ)" | tee -a "$KEEP/d-launch.txt"
PY=$Q/venv-ruler/bin/python CACHE=$LB bash experiments/2026-12-05-longbench-full/run_all.sh </dev/null
rc=$?
echo "D: run_all.sh rc=$rc at $(date -u +%FT%TZ)" | tee -a "$KEEP/d-launch.txt"
kill "$(cat "$KEEP/sampler.pid")" 2>/dev/null
echo "D: sampler stopped $(date -u +%FT%TZ)" | tee -a "$KEEP/d-launch.txt"
exit $rc
