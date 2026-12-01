#!/bin/bash
# rounds.sh [rounds.py options] : the four profiled rounds on the head node (spark-eb1a), from the
# site's checkout, against the profiled arm experiments/2026-12-01-profile-prep/tp4-switched-dev-profile.json.
# Run it detached and watch the log:
#   nohup setsid bash experiments/2026-12-01-profile-prep/scripts/rounds.sh > ~/rt1201b/rounds.log 2>&1 < /dev/null &
#   tail -f ~/rt1201b/rounds.log
# Options (python3 scripts/rounds.py --help): --rounds c16-k1,c16-k16,c8-ctx0,c8-ctx32K (default all,
# in this order), --profiled-duration 20, --control-duration 180, --skip-warmup, --no-profile,
# --keep-going, --dry-run. Exit code: rounds.py's (0 done; 4 cooling; 5 memory; 6 profiler; 7 Sonar).
# Every record is appended to ~/rt1201b/rounds.json and ~/rt1201b/rc.txt; the hold's heartbeat is
# refreshed at every phase while ~/spark-hold.json exists.
set -euo pipefail
cd "$HOME/nvmodels/spark-ds41f" || { echo "no checkout at ~/nvmodels/spark-ds41f" >&2; exit 97; }
mkdir -p "$HOME/rt1201b"
exec python3 experiments/2026-12-01-profile-prep/scripts/rounds.py "$@"
