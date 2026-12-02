#!/bin/bash
# chain_lockstep.sh : wait for rounds.py (the four profiled rounds) to exit, then run the lockstep round
# (k1lockstep.py) on the same profiled arm. Launch detached on the head:
#   nohup setsid bash ~/rt1201b/scripts/chain_lockstep.sh > ~/rt1201b/k1lockstep.log 2>&1 < /dev/null &
while pgrep -f "profile-prep/scripts/rounds[.]py" > /dev/null; do sleep 5; done
cd "$HOME/nvmodels/spark-ds41f" || exit 97
echo "rounds.py exited $(date -u +%FT%TZ); starting the lockstep round"
exec python3 "$HOME/rt1201b/scripts/k1lockstep.py"
