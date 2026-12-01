#!/bin/sh
# relay_all.sh SHA BUNDLE REF : on the head (this node) fetch BUNDLE's REF into refs/heads/site/deploy and detach
# at SHA; then hand BUNDLE to the three workers and do the same there (scp in parallel, fetched in sequence).
# A node receives only committed files. The "+" is required: refs/heads/site/deploy may point at an older commit
# and a plain fetch is refused as non-fast-forward. Prints node, nine-character SHA and dirty count.
SHA=$1; B=$2; REF=$3
cd "$HOME/nvmodels/spark-ds41f" || exit 97
git fetch -q "$B" "+$REF:refs/heads/site/deploy" </dev/null && git checkout -q --detach "$SHA" </dev/null && echo "$(hostname) $(git rev-parse --short=9 HEAD </dev/null) dirty=$(git status --porcelain </dev/null | wc -l)"
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do scp -q -o BatchMode=yes "$B" "$h:/tmp/$(basename "$B")" </dev/null & done; wait
for h in 192.168.2.20 192.168.2.21 192.168.2.22; do
  ssh -n -o BatchMode=yes -o ConnectTimeout=10 "$h" "cd ~/nvmodels/spark-ds41f && git fetch -q /tmp/$(basename "$B") "+$REF:refs/heads/site/deploy" </dev/null && git checkout -q --detach $SHA </dev/null && echo \"\$(hostname) \$(git rev-parse --short=9 HEAD </dev/null) dirty=\$(git status --porcelain </dev/null | wc -l)\"; rm -f /tmp/$(basename "$B")" </dev/null
done
