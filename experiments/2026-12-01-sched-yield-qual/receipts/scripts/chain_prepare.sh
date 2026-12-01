#!/bin/sh
# chain_prepare.sh PID : refresh the hold while the plain build prepare (PID) runs, then build_prepare.sh (--lock).
pid=$1
while kill -0 "$pid" 2>/dev/null; do python3 ~/rt1201a/scripts/beat.py "window A: build prepare of the 0873 arm" >/dev/null 2>&1 </dev/null; sleep 60; done
echo "plain prepare pid $pid gone $(date -u +%T)" >> ~/rt1201a/build/rc/chain.txt
sh ~/rt1201a/scripts/build_prepare.sh
