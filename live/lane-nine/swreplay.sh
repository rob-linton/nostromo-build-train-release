#!/bin/bash
# swreplay.sh <PR> <branch-without-PR/> <old-lower-head40>: replay a Swedish-stack member's OWN commits onto origin/main
# (L6 plan, linear history), push with a lease, retarget the PR to main. Prints old/new own-diff patch-ids and the new head.
set -euo pipefail
P=$1 B=$2 OL=$3; G=/home/reviewer/src/sample_project; W=/var/tmp/l9-swr-$P
cd $G; git fetch -q origin main "+refs/heads/PR/$B:refs/remotes/origin/PR/$B"
OLD=$(git rev-parse origin/PR/$B); git merge-base --is-ancestor $OL $OLD || { echo "REFUSE: $OL not below $OLD"; exit 2; }
own() { git diff "$1" "$2" | grep -E '^(diff --git|[+-])' | grep -vE '^(\+\+\+|---) ' | sha256sum | cut -c1-12; }   # file headers + added/removed lines only
pa=$(own $OL $OLD)
rm -rf $W; git worktree add -q --detach $W $OLD; cd $W
git rebase -q --onto origin/main $OL || { git rebase --abort; echo "REFUSE: replay conflicts"; cd $G; git worktree remove --force $W; exit 3; }
NEW=$(git rev-parse HEAD); pb=$(own origin/main $NEW)
echo "own-diff +/- lines old=$pa new=$pb $([ "$pa" = "$pb" ] && echo SAME || echo DIFF) commits=$(git rev-list --count origin/main..$NEW) tree=$(git rev-parse --short HEAD^{tree})"
[ "$pa" = "$pb" ] || { echo "REFUSE: own diff changed; not pushing"; cd $G; git worktree remove --force $W; exit 4; }
git push -q --force-with-lease=refs/heads/PR/$B:$OLD origin $NEW:refs/heads/PR/$B
gh pr edit $P -R ExampleOrg/sample_project --base main >/dev/null
echo "PUSHED #$P $NEW base=$(gh pr view $P -R ExampleOrg/sample_project --json baseRefName -q .baseRefName)"
cd $G; git worktree remove --force $W
