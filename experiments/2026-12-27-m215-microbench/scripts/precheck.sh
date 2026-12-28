#!/bin/bash
# Window pre-check for the item-160 standalone-container A/B (r5, stopped-
# production window). The r2-r4 form probed the LIVE production API; this
# script's target is the opposite state: production stopped, every GPU empty,
# no spark-ds41f container, no stray probe containers -- the standalone probe
# must have the node's whole GPU to itself (1228c: probe + engine sharing
# GPU0 = container OOMKill; r4: a side container died to an external kill).
#
# Executed assertions (the kit checker runs this under docker/curl stubs):
#   - no spark-ds41f container is running (docker inspect -> running false);
#   - docker ps carries no m215-/pfp4- leftover and no spark-ds41f line;
#   - every GPU reports compute-apps 0 (nvidia-smi).
#   Any failure exits 3 (the window must not fire the probe on a dirty node).
# Receipts: stdout only -- the CALLER tees it into the Mac-side receipts dir.
set -u

RUNNING=$(docker inspect spark-ds41f --format '{{.State.Running}}' 2>/dev/null || echo "absent")
echo "prod container running=$RUNNING"
[ "$RUNNING" = "absent" ] || [ "$RUNNING" = "false" ] || { echo "ABORT: spark-ds41f still runs; not firing the probe"; exit 3; }

PS=$(docker ps --format '{{.Names}} {{.Image}}')
echo "$PS" | grep -E 'spark-ds41f|m215-|pfp4-' && { echo "ABORT: leftover container(s) above; not firing the probe"; exit 3; }
echo "docker ps clean"

APPS=$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null | grep -c . || true)
echo "gpu compute apps=$APPS"
[ "$APPS" = "0" ] || { echo "ABORT: $APPS GPU compute app(s) alive; not firing the probe"; exit 3; }

echo "precheck OK"
exit 0
