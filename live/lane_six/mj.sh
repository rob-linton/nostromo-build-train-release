#!/bin/bash
# mj.sh <PR> <head40> : pure machine join of a head with today's main (no hand line), bundle + push; prints the new id. L6 26 Dec
set -u; cd /home/reviewer/src/sample_project6; P=$1 H=$(git rev-parse $2); git fetch -q --no-write-fetch-head origin +refs/heads/main:refs/l6o/mainnow; M=$(git rev-parse refs/l6o/mainnow)
O=$(git merge-tree --write-tree $H $M); grep -q CONFLICT <<<"$O" && { echo "CONFLICT #$P"; grep CONFLICT <<<"$O" | head; exit 1; }; T=$(head -1 <<<"$O")
export GIT_AUTHOR_NAME="$(git log -1 --format=%an $H)" GIT_AUTHOR_EMAIL="$(git log -1 --format=%ae $H)"; export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
J=$(git commit-tree $T -p $H -p $M -m "Merge main ${M:0:8} (no hand line)"); git update-ref refs/l6o/mj-$P $J; B=/var/tmp/l6-share/mj-$P-${J:0:8}.bundle; git bundle create -q $B refs/l6o/mj-$P ^$M; echo "JOIN #$P $J = ${H:0:8} + main ${M:0:8}"
bash /tmp/lane_six/push-existing.sh $P $J $H $B 2>&1 | tail -1
