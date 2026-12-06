#!/bin/bash
# verify-merge.sh <pr> <graded-head-40hex-or-prefix>: merged tree == merge-tree(first parent, graded head), and the PR head is the graded head.
set -u; pr=$1; g=$2; cd /home/reviewer/src/sample_project6
git fetch -q origin main; git fetch -q origin "+pull/$pr/head:refs/remotes/pr/$pr"
M=$(gh pr view $pr --json mergeCommit -q .mergeCommit.oid); [ -n "$M" ] || { echo "#$pr NOT MERGED"; exit 1; }
H=$(git rev-parse refs/remotes/pr/$pr); G=$(git rev-parse "$g")
P=$(git rev-parse $M^1); T=$(git rev-parse $M^{tree}); S=$(git merge-tree --write-tree $P $G | head -n1)
[ "$T" = "$S" ] && t=OK || t=MISMATCH; [ "$H" = "$G" ] && h=OK || h=MOVED
echo "#$pr merged ${M:0:8} parent ${P:0:8} tree ${T:0:8} sim ${S:0:8} tree==sim:$t head ${H:0:8} graded ${G:0:8} head:$h"
