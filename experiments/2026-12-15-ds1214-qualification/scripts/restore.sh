#!/usr/bin/env bash
# Restore production (the 1017 weights, config/cluster.json at 3b6d4727...) after the 1214
# qualification window. Run it on the head node from outside the checkout, because it moves the
# checkout back:
#
#   bash ~/rt1215/restore.sh </dev/null | tee ~/rt1215/9-restore.txt
#
# Re-entrant: every step reads the state first and does only what is missing. Production already
# running from config/cluster.json at the production commit -> only the verification. 1214 (or
# anything else) running -> stop it. A node not at the production commit -> check it out and
# compare the full 40-digit SHA. Packed Engram files present -> removed through
# ~/rt1215/drop-engram-packed.py (the checkout's copy is gone once the nodes are back; 1017 must
# repack, never reuse 1214's tables). Failed-start logs inside the checkout -> moved to
# ~/rt1215/failed-starts/ before the start.
#
# Exit: 0 production verified; 2 cannot run here; 3 a node is not at the production commit, nothing
# started; 4 the packed files could not be removed, nothing started; 5 the start failed; 6 production
# is up but a verification failed; 7 production is up but Engram was reused, not repacked.
set -u

PROD_SHA=3b6d4727775487669019d6c3d74c008cd61b75c0
PROD_PROFILE=config/cluster.json
IMAGE_TAG=spark-ds41f:1201
IMAGE_ID=sha256:c289f4feda3fbcdc077677aee0c786fcd6e0aac5101e306409042e96f115758f
CHECKOUT=$HOME/nvmodels/spark-ds41f
RT=$HOME/rt1215
DROP=$RT/drop-engram-packed.py
EXP=$CHECKOUT/experiments/2026-12-15-ds1214-qualification
NODES="spark-eb1a spark-141e spark-a89f spark-2fe7"
URL=http://localhost:8000

log() { printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"; }
fail() { log "ERROR: $*"; exit "$1"; }
field() { printf '%s\n' "$1" | tr ' ' '\n' | sed -n "s/^$2=//p" | head -1; }
field_last() { printf '%s\n' "$1" | sed -n "s/.* $2=//p" | head -1; }

# One line per node: host, the checkout's HEAD and uncommitted-file count, and the engine container.
PROBE='c=$HOME/nvmodels/spark-ds41f
printf "host=%s sha=%s dirty=%s " "$(hostname)" "$(git -C "$c" rev-parse HEAD 2>/dev/null)" "$(git -C "$c" status --porcelain 2>/dev/null | wc -l | tr -d " ")"
docker inspect spark-ds41f --format "state={{.State.Running}} image={{.Config.Image}} id={{.Image}} profile={{index .Config.Labels \"spark.cluster-config\"}}" 2>/dev/null || printf "state=absent\n"'
# One line per node: what production must show in its container.
DETAIL='c=spark-ds41f
printf "cmd1017=%s cmd1214=%s tier=%s dev=%s containers=%s binds=%s\n" \
  "$(docker inspect $c --format "{{json .Config.Cmd}}" | grep -o "DeepSeek-V4.1-Flash-1017" | wc -l | tr -d " ")" \
  "$(docker inspect $c --format "{{json .Config.Cmd}}" | grep -o "DeepSeek-V4.1-Flash-1214" | wc -l | tr -d " ")" \
  "$(docker inspect $c --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^SPARK_DS41F_PREFILL_CHUNK_TIER=8192$" | tr -d " ")" \
  "$(docker inspect $c --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -c "^VLLM_SERVER_DEV_MODE=" | tr -d " ")" \
  "$(docker ps --format "{{.Names}} {{.Image}}" | wc -l | tr -d " ")" \
  "$(docker inspect $c --format "{{range .HostConfig.Binds}}{{.}} {{end}}")"'

probe() {
  local line
  line=$(ssh -n "$1" "$PROBE" </dev/null 2>/dev/null) || line="host=unreachable sha=- dirty=- state=unreachable"
  printf 'node=%s %s\n' "$1" "$line"
}

PROBLEMS=0
need() {  # need LABEL ACTUAL EXPECTED
  if [ "$2" = "$3" ]; then log "PASS $1 = $2"; else log "FAIL $1 = $2 (expected $3)"; PROBLEMS=$((PROBLEMS + 1)); fi
}

verify() {
  local n line detail
  for n in $NODES; do
    line=$(probe "$n")
    log "node $n: $line"
    need "$n checkout HEAD" "$(field "$line" sha)" "$PROD_SHA"
    need "$n uncommitted files" "$(field "$line" dirty)" 0
    need "$n container running" "$(field "$line" state)" true
    need "$n container image tag" "$(field "$line" image)" "$IMAGE_TAG"
    need "$n container image id" "$(field "$line" id)" "$IMAGE_ID"
    need "$n container profile label" "$(field "$line" profile)" "$PROD_PROFILE"
    detail=$(ssh -n "$n" "$DETAIL" </dev/null 2>/dev/null) || detail="cmd1017=0 cmd1214=0 tier=0 dev=0 containers=0 binds="
    log "node $n: $detail"
    [ "$(field "$detail" cmd1017)" -ge 1 ] && log "PASS $n command names DeepSeek-V4.1-Flash-1017" || { log "FAIL $n command does not name DeepSeek-V4.1-Flash-1017"; PROBLEMS=$((PROBLEMS + 1)); }
    need "$n command names 1214 (times)" "$(field "$detail" cmd1214)" 0
    need "$n SPARK_DS41F_PREFILL_CHUNK_TIER=8192 (lines)" "$(field "$detail" tier)" 1
    need "$n VLLM_SERVER_DEV_MODE (lines)" "$(field "$detail" dev)" 0
    need "$n containers running on the node" "$(field "$detail" containers)" 1
    need "$n binds" "$(printf '%s' "$(field_last "$detail" binds)" | tr -s ' ' | sed 's/^ //; s/ $//')" "$HOME/nvmodels:/hub:ro $HOME/nvmodels/spark-ds41f/cache:/cache:rw"
    need "$n bench and determinism processes" "$(ssh -n "$n" 'pgrep -af "[s]onar|[b]in/spark|[t]oken_determinism_text|[s]onar_determinism" | wc -l | tr -d " "' </dev/null 2>/dev/null)" 0
  done
  need "health" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$URL/health" </dev/null)" 200
  need "models" "$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$URL/v1/models" </dev/null)" 200
  need "models root" "$(curl -s --max-time 10 "$URL/v1/models" </dev/null | grep -o '"root":"[^"]*"' | head -1)" '"root":"/hub/DeepSeek-V4.1-Flash-1017"'
  (cd "$CHECKOUT" && ./bin/spark --cluster-config "$PROD_PROFILE" doctor --live </dev/null); local rc=$?
  need "doctor --live rc" "$rc" 0
}

log "restore: start on $(hostname) (uid $(id -u)), checkout $CHECKOUT"
[ "$(hostname)" = "spark-eb1a" ] || fail 2 "run on the head node spark-eb1a, not $(hostname)"
[ -e "$CHECKOUT/.git" ] || fail 2 "no checkout at $CHECKOUT"
[ -f "$CHECKOUT/$PROD_PROFILE" ] || fail 2 "no $PROD_PROFILE in the checkout"
[ -f "$DROP" ] || fail 2 "no $DROP: the relay step copies the drop script outside the checkout"
mkdir -p "$RT/failed-starts"

declare -a STATES=()
for n in $NODES; do STATES+=("$(probe "$n")"); done
printf '%s\n' "${STATES[@]}"

PRODUCTION=1
RUNNING=0
for line in "${STATES[@]}"; do
  [ "$(field "$line" sha)" = "$PROD_SHA" ] && [ "$(field "$line" dirty)" = 0 ] && [ "$(field "$line" state)" = true ] \
    && [ "$(field "$line" image)" = "$IMAGE_TAG" ] && [ "$(field "$line" id)" = "$IMAGE_ID" ] \
    && [ "$(field "$line" profile)" = "$PROD_PROFILE" ] || PRODUCTION=0
  [ "$(field "$line" state)" = true ] && RUNNING=1
done

ENGRAM_BAD=0
if [ "$PRODUCTION" = 1 ]; then
  log "production already runs from $PROD_PROFILE at $PROD_SHA: verifying only"
else
  if [ "$RUNNING" = 1 ]; then
    log "stopping the engine that runs (whichever profile started it)"
    (cd "$CHECKOUT" && ./bin/spark --cluster-config "$PROD_PROFILE" cluster stop --apply --parallel </dev/null)
    log "cluster stop rc=$?"
  fi

  for line in "${STATES[@]}"; do
    n=$(field "$line" node)
    [ "$(field "$line" sha)" = "$PROD_SHA" ] && continue
    log "node $n is at $(field "$line" sha): checking out $PROD_SHA"
    ssh -n "$n" "git -C $CHECKOUT checkout -q --detach $PROD_SHA; git -C $CHECKOUT branch -D site/ds1214-window >/dev/null 2>&1; echo \"\$(hostname) \$(git -C $CHECKOUT rev-parse HEAD)\"" </dev/null 2>&1 | sed "s/^/$n: /"
  done
  BAD=0
  for n in $NODES; do
    line=$(probe "$n")
    log "node $n: $line"
    if [ "$(field "$line" sha)" != "$PROD_SHA" ] || [ "$(field "$line" dirty)" != 0 ]; then BAD=$((BAD + 1)); fi
  done
  [ "$BAD" = 0 ] || fail 3 "$BAD node(s) are not at $PROD_SHA clean; nothing was started (bin/spark --cluster-config $PROD_PROFILE cluster sync --apply is the repository's repair; ask the coordinator)"

  if [ -d "$EXP/runs/failed-starts" ]; then
    DEST=$RT/failed-starts/$(date -u +%Y%m%dT%H%M%SZ)
    mv "$EXP/runs/failed-starts" "$DEST" && log "moved failed-start logs to $DEST"
    rmdir "$EXP/runs" 2>/dev/null
    rmdir "$EXP" 2>/dev/null
  fi

  for n in $NODES; do
    log "node $n: removing packed Engram files"
    ssh -n "$n" "sudo -n python3 $DROP --apply" </dev/null 2>&1 | sed "s/^/$n: /"
    rc=${PIPESTATUS[0]}
    [ "$rc" = 0 ] || fail 4 "node $n: drop-engram-packed.py exited $rc; 1017 is not started over files it may reuse"
  done

  log "starting production from $PROD_PROFILE"
  (cd "$CHECKOUT" && ./bin/spark --cluster-config "$PROD_PROFILE" cluster start --apply --replace </dev/null)
  rc=$?
  log "cluster start rc=$rc"
  [ "$rc" = 0 ] || fail 5 "cluster start exited $rc; its log above names the saved failed-start logs"

  REPACKED=0
  REUSED=0
  ZERO=0
  for n in $NODES; do
    LINES=$(ssh -n "$n" "docker logs spark-ds41f 2>&1 | grep 'Engram packed rows'" </dev/null 2>/dev/null)
    printf '%s\n' "$LINES" | sed "s/^/$n: /" | cut -c1-420
    REPACKED=$((REPACKED + $(printf '%s\n' "$LINES" | grep -c "reused=False")))
    REUSED=$((REUSED + $(printf '%s\n' "$LINES" | grep -c "reused=True")))
    ZERO=$((ZERO + $(printf '%s\n' "$LINES" | grep "reused=False" | grep -vc "written_bytes=[1-9]")))
  done
  log "Engram packed rows: reused=False lines=$REPACKED (8 expected), reused=True lines=$REUSED (0 expected), reused=False with written_bytes=0: $ZERO (0 expected)"
  if [ "$REPACKED" != 8 ] || [ "$REUSED" != 0 ] || [ "$ZERO" != 0 ]; then ENGRAM_BAD=1; fi
fi

verify
if [ "$PROBLEMS" != 0 ]; then fail 6 "production is up but $PROBLEMS verification(s) failed (the FAIL lines above)"; fi
if [ "$ENGRAM_BAD" = 1 ]; then fail 7 "production is up but Engram was not repacked on every rank: 1017 weights may be serving 1214's tables; report at once"; fi
log "production restored and verified: $PROD_PROFILE at $PROD_SHA on four nodes"
exit 0
