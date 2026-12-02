#!/usr/bin/env python3
"""Heartbeat for the 2026-11-30 step-attribution round: refresh ~/spark-hold.json and set `current`."""
import json, os, datetime, sys
p = os.path.expanduser("~/spark-hold.json")
if os.path.exists(p):
    h = json.load(open(p))
    h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h["note"] = ("experiments/2026-11-30-step-attribution/ ; dispatch ctx_0d6ff8c657d0 task_020e19d18c10; "
                 "second round of the owner's window: launch-parameter ablations on the 1129 dev arm; "
                 "the holder restores config/cluster.json before leaving")
    if len(sys.argv) > 1:
        h["current"] = sys.argv[1]
    json.dump(h, open(p, "w"), indent=2)
    print("hold heartbeat:", h["heartbeat"], "|", h.get("current"))
