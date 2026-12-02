#!/bin/bash
# probe_chain.sh LABEL [RATE:MAX_TOKENS ...] : for each short stream, wait for every node to
# cool below 60 C (as bench --cool-below 60 does before a suite step), then run the long-prompt
# TTFT probe (probe_ttft.py) under a Poisson stream of short requests at RATE requests a second
# of MAX_TOKENS output tokens each, beside three cold 131K documents. Default streams:
# 0.35:128 (a light stream, 45 tok/s asked), 0.7:256 (the suite's poisson rate, 179 tok/s
# asked, about the site's capacity) and 1.4:256 (over it: short turns queue). Output under
# ~/rt1130b/probe/LABEL-r<RATE>t<MAX_TOKENS>/ and the chain's log in logs/probe-LABEL.log.
R="$HOME/rt1130b"
label=$1
shift
[ $# -gt 0 ] || set -- 0.35:128 0.7:256 1.4:256
mkdir -p "$R/probe"
{
  for spec in "$@"; do
    rate=${spec%%:*}
    tokens=${spec#*:}
    echo "cool start $(date -u +%H:%M:%SZ) rate $rate tokens $tokens"
    bash "$R/scripts/cool_wait.sh" 60 900 || { echo "cool failed at $spec"; echo "$label probe rc=95 $(date -u +%H:%M:%SZ)"; exit 95; }
    echo "probe rate $rate tokens $tokens start $(date -u +%H:%M:%SZ)"
    python3 "$R/scripts/probe_ttft.py" "$R/probe" "$label-r${rate}t${tokens}" --rate "$rate" --max-tokens "$tokens" \
      --duration 120 --warmup 10 --delay 12 --sizes 131072 --repeats 3 < /dev/null
    echo "probe rate $rate tokens $tokens rc=$? $(date -u +%H:%M:%SZ)"
  done
  echo "$label probe rc=0 $(date -u +%H:%M:%SZ)"
} > "$R/logs/probe-$label.log" 2>&1 < /dev/null
