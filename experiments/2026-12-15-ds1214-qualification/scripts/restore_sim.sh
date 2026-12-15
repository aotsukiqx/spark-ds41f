#!/usr/bin/env bash
# Offline simulation of restore.sh: a fake home stands in for the four nodes and nothing here
# reaches one. ssh, docker, git, sudo, curl, hostname, pgrep, bin/spark and the drop script are
# fakes that read and write state files under a temporary directory.
#
#   experiments/2026-12-15-ds1214-qualification/scripts/restore_sim.sh [SCENARIO ...]
#
# Scenarios (default: all ten): production-running, 1214-running, fresh, wrong-sha, drop-fails,
# engram-reuse, again (a second run over the 1214-running world, which must only verify),
# one-node-drop-fails (only spark-2fe7's removal exits 2), one-node-verify-fails (after the
# start, spark-141e's container serves 1214) and start-fails. Each run prints its exit status and
# what bin/spark and the drop script were asked to do. Exit 0 when every run has its expected
# status and made the calls it should, 1 otherwise. RESTORE_SCRIPT names the restore.sh under
# test (default: the one beside this script), so a mutated copy can be shown to fail here.
 set -u
 HERE=$(cd "$(dirname "$0")" && pwd)
 RESTORE=${RESTORE_SCRIPT:-$HERE/restore.sh}
PROD_SHA=3b6d4727775487669019d6c3d74c008cd61b75c0
WINDOW_SHA=1111111111111111111111111111111111111111
IMAGE_ID=sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
ARM=experiments/2026-12-15-ds1214-qualification/tp4-switched-1214.json
NODES="spark-eb1a spark-141e spark-a89f spark-2fe7"
FAILED=0
W= H= B= S= RC= LAST_W=

make_world() {
  W=$(mktemp -d /tmp/ds1214-restore-sim.XXXXXX)
  H=$W/home; B=$W/bin; S=$W/state
  mkdir -p "$H/nvmodels/spark-ds41f/bin" "$H/nvmodels/spark-ds41f/config" "$H/nvmodels/spark-ds41f/.git" "$H/rt1215" "$B" "$S"
  echo "{}" > "$H/nvmodels/spark-ds41f/config/cluster.json"
  cat > "$B/ssh" <<'EOF'
#!/usr/bin/env bash
[ "$1" = -n ] && shift
export FAKE_NODE=$1; shift
exec bash -c "$*" </dev/null
EOF
  cat > "$B/docker" <<'EOF'
#!/usr/bin/env bash
S=$FAKE_STATE/$FAKE_NODE
cmd=$1; shift
case "$cmd" in
  inspect)
    name=$1; shift; fmt=$2
    if [ ! -f "$S/container" ]; then echo "Error: No such object: $name" >&2; exit 1; fi
    read -r running image id profile model dev < "$S/container"
    case "$fmt" in
      *State.Running*) printf 'state=%s image=%s id=%s profile=%s\n' "$running" "$image" "$id" "$profile" ;;
      *json\ .Config.Cmd*) printf '["vllm","serve","/hub/DeepSeek-V4.1-Flash-%s","--tensor-parallel-size","4"]\n' "$model" ;;
      *Config.Env*) echo "PATH=/usr/bin"; echo "SPARK_DS41F_PREFILL_CHUNK_TIER=8192"; [ "$dev" = 1 ] && echo "VLLM_SERVER_DEV_MODE=1"; exit 0 ;;
      *HostConfig.Binds*) printf '%s/nvmodels:/hub:ro %s/nvmodels/spark-ds41f/cache:/cache:rw \n' "$HOME" "$HOME" ;;
      *) echo "fake docker: unsupported format $fmt" >&2; exit 9 ;;
    esac ;;
  ps) [ -f "$S/container" ] && echo "spark-ds41f spark-ds41f:1201"; exit 0 ;;
  logs) [ -f "$S/engram" ] && cat "$S/engram"; exit 0 ;;
  *) echo "fake docker: unsupported $*" >&2; exit 9 ;;
esac
EOF
  cat > "$B/git" <<'EOF'
#!/usr/bin/env bash
S=$FAKE_STATE/$FAKE_NODE
args="$*"
case "$args" in
  *"rev-parse HEAD"*) cat "$S/sha" ;;
  *"status --porcelain"*) n=$(cat "$S/dirty"); [ "$n" -gt 0 ] && for i in $(seq 1 "$n"); do echo " M modified$i"; done; exit 0 ;;
  *"checkout -q --detach"*)
    if [ -f "$S/checkout-fails" ]; then echo "error: Your local changes to the following files would be overwritten by checkout" >&2; exit 1; fi
    echo "${args##* }" > "$S/sha" ;;
  *"branch -D"*) exit 0 ;;
  *) echo "fake git: unsupported $*" >&2; exit 9 ;;
esac
EOF
  # sudo -n <command>: the command runs as is; a python3 script runs under bash (the drop mock)
  cat > "$B/sudo" <<'EOF'
#!/usr/bin/env bash
if [ "$2" = python3 ]; then shift 2; exec bash "$@"; fi
shift 1; exec "$@"
EOF
  printf '#!/usr/bin/env bash\necho spark-eb1a\n' > "$B/hostname"
  printf '#!/usr/bin/env bash\nexit 0\n' > "$B/pgrep"
  cat > "$B/curl" <<'EOF'
#!/usr/bin/env bash
S=$FAKE_STATE/spark-eb1a
args="$*"; url=${args##* }
case "$url" in
  */health|*/v1/models) if [ -f "$S/container" ]; then code=200; else code=000; fi ;;
  *) code=000 ;;
esac
case "$*" in
  *-w*) printf '%s' "$code" ;;
  *v1/models*) printf '{"object":"list","data":[{"id":"deepseek-v4.1-flash","root":"/hub/DeepSeek-V4.1-Flash-%s","max_model_len":716800}]}\n' "$(cat "$S/model" 2>/dev/null)" ;;
esac
EOF
  cat > "$H/nvmodels/spark-ds41f/bin/spark" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_HOME/rt1215/spark-calls.log"
profile=$2; shift 2
case "$*" in
  "cluster stop --apply --parallel")
    for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do rm -f "$FAKE_STATE/$n/container" "$FAKE_STATE/$n/engram"; echo "$n: stop exact container spark-ds41f and stop its memguard"; done
    exit "${FAKE_STOP_RC:-0}" ;;
  "cluster start --apply --replace")
    for n in spark-eb1a spark-141e spark-a89f spark-2fe7; do
      model=$(cat "$FAKE_STATE/$n/start-model" 2>/dev/null || echo 1017)
      echo "true spark-ds41f:1201 $FAKE_IMAGE_ID $profile $model 0" > "$FAKE_STATE/$n/container"; echo "$model" > "$FAKE_STATE/$n/model"
      if [ "${FAKE_ENGRAM_REUSE:-0}" = 1 ]; then
        printf 'Engram packed rows layer=%s tp=4 rank=0 layout=264-v1 bytes=27158118400 written_bytes=0 reused=True pack_s=0.000000 path=/cache/spark-ds41f/engram-264-v1/engram-layer%s-tp4-rank0.packed\n' 1 1 14 14 > "$FAKE_STATE/$n/engram"
      else
        printf 'Engram packed rows layer=%s tp=4 rank=0 layout=264-v1 bytes=27158118400 written_bytes=27158118400 reused=False pack_s=13.512345 path=/cache/spark-ds41f/engram-264-v1/engram-layer%s-tp4-rank0.packed\n' 1 1 14 14 > "$FAKE_STATE/$n/engram"
      fi
    done
    echo "cluster ready; memory guards are active on all nodes (+105.4s)"
    exit "${FAKE_START_RC:-0}" ;;
  "doctor --live") echo "configuration OK; live cluster matches with 6 warnings"; exit 0 ;;
  *) echo "fake bin/spark: unsupported $*" >&2; exit 9 ;;
esac
EOF
  # The removal's exit status: $FAKE_STATE/<node>/drop-rc when that file exists, else FAKE_DROP_RC, else 0.
  cat > "$H/rt1215/drop-engram-packed.py" <<'EOF'
#!/usr/bin/env bash
echo "$FAKE_NODE $*" >> "$FAKE_HOME/rt1215/drop-calls.log"
echo "drop-engram-packed: node=$FAKE_NODE removed engram-layer1-tp4-rank0.packed"
rc=$(cat "$FAKE_STATE/$FAKE_NODE/drop-rc" 2>/dev/null)
exit "${rc:-${FAKE_DROP_RC:-0}}"
EOF
  chmod +x "$B"/* "$H/nvmodels/spark-ds41f/bin/spark" "$H/rt1215/drop-engram-packed.py"
  for n in $NODES; do mkdir -p "$S/$n"; echo "$PROD_SHA" > "$S/$n/sha"; echo 0 > "$S/$n/dirty"; echo 1017 > "$S/$n/model"; done
}

set_sha() { for n in $NODES; do echo "$1" > "$S/$n/sha"; done; }
set_container() {  # running image id profile model dev
  for n in $NODES; do echo "$*" > "$S/$n/container"; echo "$5" > "$S/$n/model"; done
}
engram_line() {  # layer reused(True|False)
  if [ "$2" = True ]; then w=0; p=0.000000; else w=27158118400; p=13.500000; fi
  printf 'Engram packed rows layer=%s tp=4 rank=0 layout=264-v1 bytes=27158118400 written_bytes=%s reused=%s pack_s=%s path=/cache/spark-ds41f/engram-264-v1/engram-layer%s-tp4-rank0.packed\n' "$1" "$w" "$2" "$p" "$1"
}
set_engram() { for n in $NODES; do { engram_line 1 "$1"; engram_line 14 "$1"; } > "$S/$n/engram"; done; }

run_restore() {
  ( export HOME=$H FAKE_HOME=$H FAKE_STATE=$S FAKE_IMAGE_ID=$IMAGE_ID
    export PATH="$B:/usr/bin:/bin"
    export FAKE_DROP_RC="${DROP_RC:-0}" FAKE_ENGRAM_REUSE="${ENGRAM_REUSE:-0}" FAKE_STOP_RC="${STOP_RC:-0}" FAKE_START_RC="${START_RC:-0}"
    bash "$RESTORE" </dev/null > "$W/out.txt" 2>&1 ); RC=$?
}
count() { [ -f "$H/rt1215/spark-calls.log" ] && grep -c -- "$1" "$H/rt1215/spark-calls.log" | tr -d ' ' || echo 0; }
drops() { [ -f "$H/rt1215/drop-calls.log" ] && wc -l < "$H/rt1215/drop-calls.log" | tr -d ' ' || echo 0; }
check() { if [ "$1" = 0 ]; then echo "    ok: $2"; else echo "    FAILED: $2"; FAILED=1; fi; }
report() {  # NAME EXPECTED DESCRIPTION
  if [ "$RC" = "$2" ]; then verdict=PASS; else verdict=FAIL; FAILED=1; fi
  printf '%-20s exit=%s (expected %s) %-4s stop=%s start=%s drop=%s doctor=%s\n' "$1" "$RC" "$2" "$verdict" "$(count 'cluster stop')" "$(count 'cluster start')" "$(drops)" "$(count 'doctor --live')"
  [ "$verdict" = PASS ] || tail -15 "$W/out.txt" | sed 's/^/    | /'
}

for scenario in ${*:-production-running 1214-running fresh wrong-sha drop-fails engram-reuse again one-node-drop-fails one-node-verify-fails start-fails}; do
  unset DROP_RC ENGRAM_REUSE STOP_RC START_RC
  case "$scenario" in
    production-running)
      make_world
      set_container true spark-ds41f:1201 "$IMAGE_ID" config/cluster.json 1017 0; set_engram False
      run_restore; report "$scenario" 0
      check $([ "$(count 'cluster stop')" = 0 ] && [ "$(count 'cluster start')" = 0 ] && [ "$(drops)" = 0 ] && echo 0 || echo 1) "a running production is only verified: no stop, no start, no removal" ;;
    1214-running)
      make_world
      set_sha "$WINDOW_SHA"; set_container true spark-ds41f:1201 "$IMAGE_ID" "$ARM" 1214 0; set_engram False
      run_restore; report "$scenario" 0
      ok=0; for n in $NODES; do [ "$(cat "$S/$n/sha")" = "$PROD_SHA" ] || ok=1; grep -q "config/cluster.json 1017" "$S/$n/container" || ok=1; done
      check $([ "$(count 'cluster stop')" = 1 ] && [ "$(count 'cluster start')" = 1 ] && [ "$(drops)" = 4 ] && echo "$ok" || echo 1) "stop once, remove on four nodes, start once, every node back at the production commit serving 1017"
      LAST_W=$W; W= ;;
    fresh)
      make_world
      set_sha "$WINDOW_SHA"
      run_restore; report "$scenario" 0
      check $([ "$(count 'cluster stop')" = 0 ] && [ "$(count 'cluster start')" = 1 ] && [ "$(drops)" = 4 ] && echo 0 || echo 1) "nothing running: no stop, remove on four nodes, start once" ;;
    wrong-sha)
      make_world
      set_sha "$WINDOW_SHA"; touch "$S/spark-2fe7/checkout-fails"
      run_restore; report "$scenario" 3
      check $([ "$(count 'cluster start')" = 0 ] && [ "$(drops)" = 0 ] && echo 0 || echo 1) "a node that cannot reach the production commit: nothing removed, nothing started" ;;
    drop-fails)
      make_world
      set_sha "$WINDOW_SHA"; DROP_RC=2
      run_restore; report "$scenario" 4
      check $([ "$(count 'cluster start')" = 0 ] && echo 0 || echo 1) "a failed removal: nothing started" ;;
    engram-reuse)
      make_world
      set_sha "$WINDOW_SHA"; ENGRAM_REUSE=1
      run_restore; report "$scenario" 7
      check $([ "$(count 'cluster start')" = 1 ] && echo 0 || echo 1) "the start happened and stays up; the reuse is reported" ;;
    again)
      if [ -z "$LAST_W" ]; then echo "again: run 1214-running first"; FAILED=1; continue; fi
      W=$LAST_W; H=$W/home; B=$W/bin; S=$W/state
      run_restore; report "$scenario" 0
      check $([ "$(count 'cluster stop')" = 1 ] && [ "$(count 'cluster start')" = 1 ] && [ "$(drops)" = 4 ] && [ "$(count 'doctor --live')" = 2 ] && echo 0 || echo 1) "the second run only verifies" ;;
    one-node-drop-fails)
      make_world
      set_sha "$WINDOW_SHA"; echo 2 > "$S/spark-2fe7/drop-rc"
      run_restore; report "$scenario" 4
      check $([ "$(count 'cluster start')" = 0 ] && [ "$(drops)" = 4 ] && echo 0 || echo 1) "only the last node's removal fails: the three before it ran, nothing started" ;;
    one-node-verify-fails)
      make_world
      set_sha "$WINDOW_SHA"; echo 1214 > "$S/spark-141e/start-model"
      run_restore; report "$scenario" 6
      check $([ "$(count 'cluster start')" = 1 ] && [ "$(drops)" = 4 ] && grep -q "FAIL spark-141e command does not name DeepSeek-V4.1-Flash-1017" "$W/out.txt" && echo 0 || echo 1) "the start happened once; one node serving 1214 fails the verification and production stays up" ;;
    start-fails)
      make_world
      set_sha "$WINDOW_SHA"; START_RC=1
      run_restore; report "$scenario" 5
      check $([ "$(count 'cluster start')" = 1 ] && [ "$(drops)" = 4 ] && [ "$(count 'doctor --live')" = 0 ] && echo 0 || echo 1) "four removals, one start that fails, no verification" ;;
    *) echo "unknown scenario $scenario"; FAILED=1; continue ;;
  esac
  [ -n "$W" ] && rm -rf "$W"
done
[ -n "$LAST_W" ] && rm -rf "$LAST_W"
if [ "$FAILED" = 0 ]; then echo "restore simulation: every scenario as expected"; else echo "restore simulation: FAILURES above"; fi
exit "$FAILED"
