#!/bin/bash
# hold.sh [CURRENT] : refresh the maintenance hold's heartbeat on the head and set its "current"
# line (kept in ~/rt1201b/current for later calls without an argument). The hold is never created or
# removed here: the window is the owner's. Exit 1 when there is no hold file.
R="$HOME/rt1201b"
mkdir -p "$R"
if [ -n "$*" ]; then printf '%s\n' "$*" > "$R/current"; fi
[ -f "$HOME/spark-hold.json" ] || { echo "no hold file: not writing one" >&2; exit 1; }
current=$(cat "$R/current" 2>/dev/null || jq -r '.current' "$HOME/spark-hold.json")
tmp=$(mktemp) || exit 1
jq --arg h "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --arg cur "$current" '.heartbeat = $h | .current = $cur' \
   "$HOME/spark-hold.json" > "$tmp" && mv "$tmp" "$HOME/spark-hold.json"
cat "$HOME/spark-hold.json"
