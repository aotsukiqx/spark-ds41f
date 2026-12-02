#!/bin/sh
# context_step.sh LABEL ARM : release-eb1a-context's c8-context-131k step, verbatim and alone, through Sonar's own
# suite client. The bench's thermal guard halted this step on spark-141e at 80 C (within 5 C of the slowdown limit)
# during its eight 131K prefills on 2026-12-01, and the owner's rule for that node is that the temperature is the
# firmware's: record it, do not abort for it. So: every node below 60 C first (the suite's --cool-below 60, waited
# here by hand), GPU temperature and MemAvailable sampled every 10 s, the thermal slowdown counters of every node
# before and after, then `python3 -m sonar suite` with the step's own arguments. Records under ~/rt1201a/steps-rest/:
# rc/context-step-LABEL.txt, logs/context-step-LABEL.log, memwatch-context-step-LABEL.csv, thermal-LABEL-{before,after}.txt;
# the run under ~/rt1201a/suites/sched-yield-qual-context-step/LABEL.
L=$1; ARM=$2; R=$HOME/rt1201a; ST=$R/steps-rest; O=$R/suites/sched-yield-qual-context-step/$L; D=$R/suites-defs
mkdir -p "$O" "$ST/rc" "$ST/logs" "$D"
cd "$HOME/nvmodels/spark-ds41f" || exit 97
python3 - "$ARM" "$L" "$D" <<'PY'
import json, sys
arm, label, d = sys.argv[1:4]
s = json.load(open("config/suites/release-eb1a-context.json"))
step = [x for x in s["steps"] if x["id"] == "c8-context-131k"]
out = {"name": "sched-yield-context-131k", "version": 1,
       "description": "release-eb1a-context's c8-context-131k step, verbatim and alone: the bench's thermal guard halts it on "
                      "spark-141e (80 C, within 5 C of the slowdown limit, during its eight 131K prefills), so it runs through "
                      "Sonar's suite client without that guard, as the owner directs for temperature (2026-12-01). Judged against "
                      "the same step of another arm with by_id_table.py.",
       "steps": step}
json.dump(out, open(f"{d}/context-131k.json", "w"), indent=1)
meta = {"image": "from the running container", "arm": arm, "label": label, "note": "the one step run by hand; see experiments/2026-12-01-sched-yield-qual"}
json.dump(meta, open(f"{d}/metadata-{label}.json", "w"), indent=1)
PY
thermal() { for spec in "spark-eb1a:127.0.0.1" "spark-141e:192.168.2.20" "spark-a89f:192.168.2.21" "spark-2fe7:192.168.2.22"; do n=${spec%%:*}; h=${spec#*:}
  if [ "$h" = 127.0.0.1 ]; then echo "$n $(nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons_counters.sw_thermal_slowdown,clocks_event_reasons_counters.hw_thermal_slowdown,clocks_event_reasons_counters.sw_power_cap,clocks_event_reasons_counters.hw_power_brake_slowdown --format=csv,noheader,nounits </dev/null)"
  else ssh -n -o BatchMode=yes "$h" "echo \"$n \$(nvidia-smi --query-gpu=temperature.gpu,clocks_event_reasons_counters.sw_thermal_slowdown,clocks_event_reasons_counters.hw_thermal_slowdown,clocks_event_reasons_counters.sw_power_cap,clocks_event_reasons_counters.hw_power_brake_slowdown --format=csv,noheader,nounits </dev/null)\"" </dev/null; fi; done; }
echo "context-step $L start $(date -u +%H:%M:%SZ) arm=$ARM image=$(docker inspect spark-ds41f --format '{{.Config.Image}}' </dev/null)" >> "$ST/rc/context-step-$L.txt"
{ echo "# node gpu_c sw_thermal_slowdown hw_thermal_slowdown sw_power_cap hw_power_brake_slowdown (counters, ms) $(date -u +%FT%TZ)"; thermal; } > "$ST/thermal-$L-before.txt" 2>&1
# cool below 60 C on every node first, as --cool-below 60 does
for i in $(seq 1 90); do
  hottest=$(thermal | awk '{print $2}' | tr -d ',' | sort -n | tail -1); [ "${hottest:-99}" -lt 60 ] && break; sleep 10
done
echo "cooled below 60 C after $((i * 10)) s at most: $(thermal | tr '\n' ';')" >> "$ST/rc/context-step-$L.txt"
rm -f "$R/memwatch.stop"; python3 "$R/scripts/memwatch.py" "$ST/memwatch-context-step-$L.csv" 10 </dev/null >/dev/null 2>&1 &
mw=$!
python3 "$R/scripts/context_step_run.py" "$O" "$L" "$D" > "$ST/logs/context-step-$L.log" 2>&1 </dev/null &
pid=$!
while kill -0 $pid 2>/dev/null; do python3 "$R/scripts/beat.py" "window A: c8-context-131k by hand on $L (Sonar's suite client)" >/dev/null 2>&1 </dev/null; sleep 60; done
wait $pid; rc=$?
touch "$R/memwatch.stop"; wait $mw 2>/dev/null
{ echo "# node gpu_c sw_thermal_slowdown hw_thermal_slowdown sw_power_cap hw_power_brake_slowdown (counters, ms) $(date -u +%FT%TZ)"; thermal; } > "$ST/thermal-$L-after.txt" 2>&1
echo "context-step $L rc=$rc $(date -u +%H:%M:%SZ)" >> "$ST/rc/context-step-$L.txt"
cat "$ST/rc/context-step-$L.txt" "$ST/thermal-$L-before.txt" "$ST/thermal-$L-after.txt"
exit $rc
