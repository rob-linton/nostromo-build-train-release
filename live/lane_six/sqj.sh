#!/bin/bash
# sqj.sh <PR> <head40> <landed head40>...: machine join of a head with main, where changes it contains landed as squash commits (each landed head is told to git as that commit). L6 26 Dec
set -u; cd /home/reviewer/src/sample_project6; P=$1 H=$(git rev-parse $2); shift 2; git fetch -q --no-write-fetch-head origin +refs/heads/main:refs/l6o/mainnow; git update-ref refs/l2sim/main-now refs/l6o/mainnow; M=$(git rev-parse refs/l6o/mainnow)
export GIT_AUTHOR_NAME="$(git log -1 --format=%an $H)" GIT_AUTHOR_EMAIL="$(git log -1 --format=%ae $H)"; export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
C=$H; for L in "$@"; do n=${L%%:*} h=${L##*:}; S=$(git log --format=%H -1 --grep="(#$n)\$" $M); [ -n "$S" ] || { echo "NO-SQUASH #$n"; exit 1; }
 G=$(git commit-tree $S^{tree} -p $h -p $S -m "join: #$n as it is on main"); O=$(git merge-tree --write-tree $C $G); grep CONFLICT <<<"$O" && exit 1; C=$(git commit-tree $(head -1 <<<"$O") -p $C -p $G -m "Merge main ${S:0:8} (no hand line)"); done
O=$(git merge-tree --write-tree $C $M); grep CONFLICT <<<"$O" && exit 1; J=$(git commit-tree $(head -1 <<<"$O") -p $C -p $M -m "Merge main ${M:0:8} (no hand line)")
git update-ref refs/heads/l6tmp-$P $J; B=/var/tmp/l6-share/mj-$P-${J:0:8}.bundle; git bundle create -q $B refs/heads/l6tmp-$P ^$M; echo "JOIN #$P $J $B"; git diff --shortstat $M $J
