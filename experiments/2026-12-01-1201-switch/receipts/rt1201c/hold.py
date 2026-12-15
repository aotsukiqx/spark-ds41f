import json,datetime,sys
p="/home/colin/spark-hold.json"
h=json.load(open(p))
h["holder"]="大都督 (Orca bot, on the owner's behalf) via worker ctx_d41c6ce4412a"
h["heartbeat"]=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["rule"]="Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. Production is stopped for the 1201 switch (8,192 tier reference, then the switch); the holder restores it before closing."
h["note"]="experiments/2026-12-01-sched-yield-qual/ + experiments/2026-12-01-1201-switch/; dispatch ctx_d41c6ce4412a task_d91e32d06c24; owner decision: promote 1201 at the 8,192 tier"
if len(sys.argv)>1: h["current"]=sys.argv[1]
json.dump(h,open(p,"w"),indent=2,ensure_ascii=False); open(p,"a").write("\n")
