#!/bin/bash
# After run_all.sh has ended: bring the receipts out of the throwaway worktree (the per-request responses under
# results/private/ stay behind, as on 12-05), summarise with the committed summarize_full.py, tabulate 1214 beside
# 1017, take the second sha256 list of the 12-05 results (here and in the site-on-main checkout), and run the two
# ledgers. The throwaway worktree is removed afterwards by hand, once these are verified.
set -u
WS=/Volumes/LLM2/Workspace/Orca.WorkingSpace/spark-ds41f
RUN=$WS/ds1214-longbench-run
EXP=$WS/ds1214-deep-eval/experiments/2026-12-15-ds1214-deep-eval
SRC=$RUN/experiments/2026-12-05-longbench-full/results
cd "$WS/ds1214-deep-eval" || exit 2
echo "chain.log tail:"; tail -3 "$SRC/chain.log" | cut -c1-200
mkdir -p "$EXP/longbench/results" "$EXP/ledgers"
rsync -a --exclude private/ "$SRC/" "$EXP/longbench/results/"
cp "$RUN/.work/longbench-full/d-launch.txt" "$RUN/.work/longbench-full/sampler.log" "$EXP/ledgers/" 2>/dev/null
PY=$WS/quality-harness/.work/quality-eval-prep/venv-ruler/bin/python
"$PY" experiments/2026-12-05-longbench-full/summarize_full.py --results "$EXP/longbench/results" \
  --record experiments/2026-12-05-longbench-full/selection-full.json </dev/null > "$EXP/longbench/summarize.txt" 2>&1
echo "summarize rc=$?"
python3 "$EXP/lb_table.py" --base experiments/2026-12-05-longbench-full/results/summary.json \
  --run "$EXP/longbench/results/summary.json" --out "$EXP/longbench/tables.md" > /dev/null
echo "tables rc=$?"
for c in ds1214-deep-eval site-on-main; do
  { echo "# sha256 of the 12-05 results as committed at $(git -C "$WS/$c" rev-parse HEAD), computed $(date -u +%FT%TZ) after the run, in the $c checkout"
    (cd "$WS/$c" && git ls-files -z experiments/2026-12-05-longbench-full/results | xargs -0 shasum -a 256)
  } > "$EXP/ledgers/1205-results-sha256-after-$c.txt"
done
cp /Users/colin/rt1215/deep-eval/1205-results-sha256-before.txt "$EXP/ledgers/1205-results-sha256-before.txt"
diff <(tail -n +2 "$EXP/ledgers/1205-results-sha256-before.txt") <(tail -n +2 "$EXP/ledgers/1205-results-sha256-after-ds1214-deep-eval.txt") \
  && echo "12-05 results: identical before and after (this worktree)"
diff <(tail -n +2 "$EXP/ledgers/1205-results-sha256-before.txt") <(tail -n +2 "$EXP/ledgers/1205-results-sha256-after-site-on-main.txt") \
  && echo "12-05 results: identical in site-on-main"
bash /Users/colin/rt1215/deep-eval/d-ledger.sh "$EXP/longbench/results" run-d 2>&1 | tee "$EXP/ledgers/ledger-run-d.txt"
ls "$EXP/longbench/results"
