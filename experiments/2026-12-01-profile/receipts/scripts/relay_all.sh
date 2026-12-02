#!/bin/bash
# relay_all.sh SHA BRANCH : on the head, fetch /tmp/up.bundle (made on the Mac with
# `git bundle create /tmp/up.bundle <base-every-node-has>..BRANCH` and copied to the head) into this
# checkout and detach at SHA; hand the bundle and relay.sh to the three workers and do the same
# there; then print every node's short SHA and dirty count. The head first, the workers after it
# succeeded. BRANCH is the branch name the bundle advertises (e.g. aotsukiqx/profile-prep).
sha=$1; branch=$2
here=$(cd "$(dirname "$0")" && pwd)
bash "$here/relay.sh" "$sha" /tmp/up.bundle "$branch" || exit 1
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  scp -q -o BatchMode=yes /tmp/up.bundle "$h:/tmp/up.bundle" && scp -q -o BatchMode=yes "$here/relay.sh" "$h:/tmp/relay.sh" \
    || { echo "$h: copy failed"; exit 1; }
done
failed=0
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  ssh -n -o BatchMode=yes "$h" "bash /tmp/relay.sh $sha /tmp/up.bundle $branch </dev/null" || { echo "$h: relay failed"; failed=1; }
done
exit $failed
