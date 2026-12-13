#!/bin/bash
# restack-chk.sh <head40> <old-pushed40> <int40>: L9 13 Dec. A pure int re-merge check, read-only, in dryG with peer alternates:
# tree == merge-tree(old, int), trailers, migration order vs int, catalogue --check at the head (git-archive extract, cleaned by trap).
set -u; H=$1; O=$2; I=$3
export GIT_OPTIONAL_LOCKS=0 GIT_DIR=/var/tmp/lane-nine/dryG.git
export GIT_ALTERNATE_OBJECT_DIRECTORIES=/home/reviewer/src/sample_project/.git/objects:/home/reviewer/src/sample_project2/.git/objects:/home/reviewer/src/sample_project3/.git/objects:/home/reviewer/src/sample_project4/.git/objects:/home/reviewer/src/sample_project5/.git/objects
git cat-file -e "$H" 2>/dev/null || { echo "MISSING $H"; exit 2; }
echo "== ${H:0:8} parents $(git log -1 --format=%P "$H")"
if [ "$(git merge-tree --write-tree "$O" "$I" 2>/dev/null)" = "$(git rev-parse "$H^{tree}")" ]; then echo "TREE == merge-tree(${O:0:8}, ${I:0:8})"; else echo "TREE DIFFERS from merge-tree auto"; fi
echo "trailers=$(git log -1 --format=%B "$H" | grep -ciE '^(co-authored-by|.*generated with \[claude)')"
MO_GIT=$GIT_DIR timeout 60 bash /var/tmp/lane-nine/check-migration-order.sh "$H" "$I" 2>&1 | tail -1 | cut -c1-110
D=$(mktemp -d /var/tmp/lane-nine/rchk-XXXXXX); trap 'rm -rf "$D"' EXIT
git archive "$H" | tar -x -C "$D"
(cd "$D" && env -u GIT_DIR -u GIT_ALTERNATE_OBJECT_DIRECTORIES python3 scripts/build-api-catalogue.py --check 2>&1 | grep VERDICT)
