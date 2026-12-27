#!/bin/bash
# Node-side pre-check for the item-160 side-container A/B (read-only probes of the
# LIVE production API + one-time import smoke of both sides in the side container
# is left to the A/B driver; this script only asserts the API and the image).
#
# Executed assertions (the kit checker runs this under a python3 stub):
#   /health must answer 200 and /metrics must carry the running/waiting gauges;
#   anything else exits 3 (the window must not fire the A/B on an unhealthy target).
# Receipts: stdout only -- the CALLER tee's it into the Mac-side _receipts dir.
set -u
URL="${AB_URL:-http://127.0.0.1:8000}"
H=$(curl -sf --max-time 5 "$URL/health" -o /dev/null -w '%{http_code}') || H=000
echo "health $H"
M=$(curl -sf --max-time 5 "$URL/metrics") || M=""
echo "$M" | grep -E '^vllm:num_requests_(running|waiting)[{ ]' | head -2
[ "$H" = "200" ] || { echo "ABORT: health $H, not firing the A/B"; exit 3; }
echo "$M" | grep -q '^vllm:num_requests_running[{ ]' || { echo "ABORT: no running gauge"; exit 3; }
echo "$M" | grep -q '^vllm:num_requests_waiting[{ ]' || { echo "ABORT: no waiting gauge"; exit 3; }
echo "precheck OK"
exit 0
