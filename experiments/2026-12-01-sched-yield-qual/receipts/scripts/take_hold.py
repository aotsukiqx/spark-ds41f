# Take the hold for window A (the owner's maintenance window of 2026-12-01): holder, rule, note and current.
import datetime, json, os
p = os.path.expanduser("~/spark-hold.json")
h = json.load(open(p))
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
h["holder"] = "大都督 (Orca bot, on the owner's behalf) via worker ctx_2c0034160bde"
h.setdefault("since", "2026-11-30T22:22:20Z")
h["taken_over"] = now
h["expected_end"] = None
h["heartbeat"] = now
h["rule"] = ("Maintenance window: no GPU experiment, benchmark, cluster start, stop, restart or sync except by the holder. "
             "Window A (vLLM 0873 through the promotion gates: image build, release tests, determinism gate, release suites on two boots, "
             "the 4,096 and 8,192 tiers, the context row) stops production (config/cluster.json, image spark-ds41f:1129) and the holder "
             "restores it before its work ends; whoever closes the window removes this file.")
h["production_config"] = "config/cluster.json"
h["note"] = ("experiments/2026-12-01-sched-yield-qual/ (window A: vLLM 0873 through the promotion gates, the 4,096 tier against the 8,192 tier); "
             "dispatch ctx_2c0034160bde task_dd47eb1091ab; scripts and raw outputs in ~/rt1201a/ on the head")
h["current"] = "window A: hold taken; read-only checks, then stopping production"
json.dump(h, open(p, "w"), indent=2, ensure_ascii=False); open(p, "a").write("\n")
print(json.dumps(h, indent=2, ensure_ascii=False))
