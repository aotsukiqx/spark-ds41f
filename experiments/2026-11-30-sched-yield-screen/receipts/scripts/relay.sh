#!/bin/bash
# relay.sh SHA BUNDLE REF : on this node, fetch the bundle's REF (a branch name) into
# refs/heads/site/deploy and detach at SHA; print the node, its short SHA and its dirty count.
# A node receives only committed files: the bundle carries them and nothing else changes here.
# The "+" is required: refs/heads/site/deploy may point at an older head-side commit, and a
# plain fetch is refused as non-fast-forward (skill spark-ds41f-site-candidate-window, section 1).
set -e
cd "$HOME/nvmodels/spark-ds41f"
git fetch -q "$2" "+refs/heads/$3:refs/heads/site/deploy"
git checkout -q --detach "$1"
echo "$(hostname) $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
