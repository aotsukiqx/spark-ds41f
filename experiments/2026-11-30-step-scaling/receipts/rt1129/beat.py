import json, os, datetime, sys
p = os.path.expanduser("~/spark-hold.json")
if os.path.exists(p):
    h = json.load(open(p))
    h["heartbeat"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if len(sys.argv) > 1:
        h["current"] = sys.argv[1]
    json.dump(h, open(p, "w"), indent=2)
