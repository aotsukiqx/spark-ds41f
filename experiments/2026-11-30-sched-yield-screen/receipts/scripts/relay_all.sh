#!/bin/bash
# relay_all.sh SHA : on the head, fetch /tmp/up.bundle (the branch aotsukiqx/sched-yield on
# base dcebc4d5b) into this checkout and detach at SHA; hand the bundle and relay.sh to the
# three workers and do the same there; then print every node's short SHA and dirty count.
# The head first, the workers after it succeeded.
sha=$1
bash "$HOME/rt1130b/scripts/relay.sh" "$sha" /tmp/up.bundle aotsukiqx/sched-yield || exit 1
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  scp -q -o BatchMode=yes /tmp/up.bundle "$h:/tmp/up.bundle" && scp -q -o BatchMode=yes "$HOME/rt1130b/scripts/relay.sh" "$h:/tmp/relay.sh" \
    || { echo "$h: copy failed"; exit 1; }
done
failed=0
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  ssh -n -o BatchMode=yes "$h" "bash /tmp/relay.sh $sha /tmp/up.bundle aotsukiqx/sched-yield </dev/null" || { echo "$h: relay failed"; failed=1; }
done
exit $failed
