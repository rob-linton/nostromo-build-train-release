#!/bin/bash
# L6 28 Dec: one.sh <base ref> <mergebase> <commit> <msgfile ABS> <new ref> [strip path]... : the change mergebase..commit as ONE commit on base, same author; strip = keep base's version. Prints id, clash state, patch compare
set -u; cd /home/reviewer/src/sample_project6; B=$1 MB=$2 C=$3 M=$4 R=$5; shift 5
BC=$(git rev-parse $B); T=$(git merge-tree --write-tree --merge-base=$MB $BC $C); rc=$?; [ $rc = 0 ] || { echo CLASH; echo "$T" | tail -n +2 | head; exit 1; }
T=$(echo "$T" | head -1)
if [ $# -gt 0 ]; then export GIT_INDEX_FILE=/tmp/lane_six/idx.$$; git read-tree $T; for p in "$@"; do L=$(git ls-tree $BC -- $p); if [ -n "$L" ]; then set -- $L; git update-index --cacheinfo $1,$3,$p; else git update-index --force-remove $p; fi; echo stripped $p; done; T=$(git write-tree); rm -f $GIT_INDEX_FILE; unset GIT_INDEX_FILE; fi
export GIT_AUTHOR_NAME="$(git log -1 --format=%an $C)" GIT_AUTHOR_EMAIL="$(git log -1 --format=%ae $C)" GIT_AUTHOR_DATE="$(git log -1 --format=%aI $C)"
N=$(git commit-tree $T -p $BC -F $M) || exit 1; [ ${#N} = 40 ] || exit 1; git update-ref $R $N; echo "NEW $N on ${BC:0:10}"
a=$(git diff $MB $C | git patch-id --stable | cut -c1-12); b=$(git diff $BC $N | git patch-id --stable | cut -c1-12); echo "patch old $a new $b"
echo "added/removed old $(git diff $MB $C | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | sha256sum | cut -c1-10) new $(git diff $BC $N | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | sha256sum | cut -c1-10)"
git diff --stat $BC $N | tail -n 1; echo "nda $(git diff --name-only $BC $N -- docs/nda-pack | wc -l) gen $(git diff --name-only $BC $N | grep -cE 'SchemaDesign.md|EndpointReference.md$')"
