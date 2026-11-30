#!/bin/bash
# hold.sh [CURRENT] : refresh the maintenance hold's heartbeat on this node (the head), naming
# this task as its holder. CURRENT, when given, becomes the hold's "current" line and is kept in
# ~/rt1130b/current for later calls without an argument. RULE, when set in the environment,
# replaces the hold's "rule". The hold is never removed here: the window is the owner's.
cd "$HOME" || exit 1
[ -f "$HOME/spark-hold.json" ] || { echo "no hold file: not writing one" >&2; exit 1; }
R="$HOME/rt1130b"
mkdir -p "$R"
if [ -n "$*" ]; then printf '%s\n' "$*" > "$R/current"; fi
current=$(cat "$R/current" 2>/dev/null || jq -r '.current' "$HOME/spark-hold.json")
note="experiments/2026-11-30-sched-yield-screen/ ; dispatch ctx_2e0d851c224f task_0b2f9971f036; vLLM 0873 (prefill chunks of 4,096 beside decode streams) screened by bind mount on spark-ds41f:1129; the worker restores production (config/cluster.json) before it reports"
holder="大都督 (Orca bot, on the owner's behalf) via worker ctx_2e0d851c224f"
tmp=$(mktemp) || exit 1
jq --arg h "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg holder "$holder" --arg note "$note" --arg cur "$current" \
   --arg rule "${RULE:-}" \
   '.heartbeat = $h | .holder = $holder | .note = $note | .current = $cur | (if $rule != "" then .rule = $rule else . end)' \
   "$HOME/spark-hold.json" > "$tmp" && mv "$tmp" "$HOME/spark-hold.json"
cat "$HOME/spark-hold.json"
