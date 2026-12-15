#!/bin/bash
# One tool-eval-bench run of the 1214 deep evaluation on the Mac (window 1's layout, as ruled: A-Mac).
# The block below is the code block of window-brief.md section 5 at e6e05d786, changed only where marked:
#   results directory -> ~/rt1215-eval/run-N/   (three paths: OUT, chain.out, summary.md, and the tee target)
#   chain.sh arguments -> tool-eval only
#   a 600 s idle baseline between the sampler's start and the evaluation
# QUALITY_HARNESS, traffic_watch.py and MAX_TTFT are as in the block.
set -u
N=${1:?run number, 2 or 3}
R=$HOME/rt1215-eval/run-$N
export QUALITY_HARNESS=${QUALITY_HARNESS:-/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f/quality-harness}
mkdir -p "$R"

# Before the block (not part of it): the port chain.sh hard-codes must be free; the harness identity on record.
if lsof -nP -iTCP:8902 -sTCP:LISTEN </dev/null 2>/dev/null | grep -q .; then
  echo "STOP: port 8902 is in use (chain.sh line 31 hard-codes it); nothing started" | tee "$R/5-quality.txt"
  lsof -nP -iTCP:8902 -sTCP:LISTEN </dev/null
  exit 3
fi
{ echo "harness present at $QUALITY_HARNESS"
  "$QUALITY_HARNESS/.work/quality-eval-prep/tool-eval-bench/.venv/bin/tool-eval-bench" --version
  shasum -a 256 "$QUALITY_HARNESS/.work/quality-eval-prep/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1/selection.json"
} </dev/null > "$R/1-harness.txt" 2>&1
echo "run-$N started $(date -u +%FT%TZ) (Mac $(uname -m), port 8902 free)" | tee "$R/0-start.txt"

if grep -q '3.0.1.dev10+g1cd7309e5' ~/rt1215/1-harness.txt && grep -q '6b5f2108068004401ad18c7514d1e524b9198a73a175089b82dfb1f2b85815b2' ~/rt1215/1-harness.txt; then
  Q=$QUALITY_HARNESS; X=$Q/experiments/2026-12-01-quality-eval-1201; OUT=$HOME/rt1215-eval/run-$N/quality/results; URL=http://192.168.2.23:8000
  mkdir -p $OUT/tool-eval $OUT/longbench
  date -u +%FT%TZ
  python3 $X/sample_metrics.py --url $URL --interval 5 --out $OUT/metrics.jsonl </dev/null > $OUT/sampler.log 2>&1 &
  echo $! > $OUT/sampler.pid
  sleep 600
  python3 $X/pace_proxy.py --listen 127.0.0.1:8902 --upstream 192.168.2.23:8000 --min-interval 3.5 --interval-file $OUT/tool-eval/pace.interval --log $OUT/tool-eval/proxy.jsonl </dev/null > $OUT/proxy.log 2>&1 &
  echo $! > $OUT/proxy.pid
  python3 $X/traffic_watch.py --metrics $OUT/metrics.jsonl --interval-file $OUT/tool-eval/pace.interval --log $OUT/traffic.log </dev/null > $OUT/traffic-watch.log 2>&1 &
  echo $! > $OUT/traffic-watch.pid
  sleep 5
  URL=$URL OUT=$OUT MAX_TTFT=15 bash $X/chain.sh tool-eval </dev/null > $HOME/rt1215-eval/run-$N/quality/chain.out 2>&1
  echo "quality chain rc=$?"
  kill $(cat $OUT/sampler.pid $OUT/proxy.pid $OUT/traffic-watch.pid) 2>/dev/null
  echo "helpers stopped"
  date -u +%FT%TZ
  python3 $X/summarize.py --results $OUT </dev/null | tee $HOME/rt1215-eval/run-$N/quality/summary.md
  grep -o '"tool_eval_bench_version": "[^"]*"\|"final_score": [0-9.]*\|"rating": "[^"]*"\|"total_scenarios": [0-9]*' $OUT/tool-eval/tool-eval-bench.json
  grep -o '"accuracy": [0-9.]*' $OUT/longbench/longbench-v2.json | head -1
  grep -rn -i "parallel\|multiple tool\|two tool" $OUT/tool-eval/reports | head -5 || echo "no parallel-tool line in the reports"
  ls -la $OUT/tool-eval/data 2>/dev/null || echo "no bench data directory"
else
  echo "quality: 未跑（harness 不在或身份不符）"
  cat ~/rt1215/1-harness.txt
fi | tee $HOME/rt1215-eval/run-$N/5-quality.txt
echo "run-$N ended $(date -u +%FT%TZ)" | tee -a "$R/0-start.txt"
