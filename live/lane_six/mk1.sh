#!/bin/bash
# mk1.sh <head> <msgfile ABS> <name> [path to take from main ...]: the head joined with main as ONE commit on main's tip; refuses a clash. bundle in l6-share. L6 27 Dec
set -eu; cd /home/reviewer/src/sample_project6; O=$(git rev-parse $1) M=$2 B=$3; shift 3; P=$(git rev-parse refs/l6o/mainnow)
T=$(git merge-tree --write-tree ${MB:+--merge-base=$MB} $P $O) || { echo CLASH; git merge-tree --write-tree --name-only $P $O | sed -n 2,12p; exit 1; }
if [ $# -gt 0 ]; then export GIT_INDEX_FILE=$(mktemp -u /var/tmp/l6rd/idx.XXXX); git read-tree $T; for f in "$@"; do git update-index --cacheinfo "$(git ls-tree $P -- "$f" | awk '{print $1","$3}'),$f"; done; T=$(git write-tree); rm -f $GIT_INDEX_FILE; unset GIT_INDEX_FILE; fi
IFS=$'\t' read an ae ad < <(git log -1 --format='%an%x09%ae%x09%aI' $O)
N=$(GIT_AUTHOR_NAME="$an" GIT_AUTHOR_EMAIL="$ae" GIT_AUTHOR_DATE="$ad" GIT_COMMITTER_NAME="$an" GIT_COMMITTER_EMAIL="$ae" git commit-tree $T -p $P -F $M)
git update-ref refs/l6o/$B $N; F=/var/tmp/l6-share/$B-${N:0:8}.bundle; git bundle create -q $F refs/l6o/$B --not $P; echo "$N $F parent ${P:0:8} $(git diff --shortstat $P $N)"
D1=$(git diff ${MB:-$(git merge-base $P $O)} $O | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | sort | sha256sum | cut -c1-12); D2=$(git diff $P $N | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | sort | sha256sum | cut -c1-12); echo "lines $D1 $D2 $([ $D1 = $D2 ] && echo SAME || echo DIFFER)"
