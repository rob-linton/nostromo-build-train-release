#!/bin/bash
# sync-main-int.sh (XO 3 Dec): cut "merge: main <sha8> into integration/ExampleOrg-agents" (lands --merge) the moment #85212 lands.
# Uses the dedicated worktree /var/tmp/l9-bt/wt-sync (created detached; never resets a shared tree). Stops on any conflict.
set -euo pipefail; W=/var/tmp/l9-bt/wt-sync; R=/var/tmp/l9-bt/wt; INT=integration/ExampleOrg-agents
git -C $R fetch -q origin main $INT
M=$(git -C $R rev-parse FETCH_HEAD 2>/dev/null); M=$(git -C $R rev-parse origin/main 2>/dev/null || true)
git -C $R fetch -q origin refs/heads/main:refs/remotes/origin/main refs/heads/$INT:refs/remotes/origin/$INT
M=$(git -C $R rev-parse origin/main); I=$(git -C $R rev-parse origin/$INT); M8=${M:0:8}
[ -d $W ] || git -C $R worktree add -q --detach $W $I
git -C $W checkout -q --detach $I
n=$(git -C $W rev-list --count $I..$M); echo "main $M8 has $n commit(s) integration lacks (integration ${I:0:8})"
git -C $W -c user.name="Project maintainer" -c user.email="$(git -C $R config user.email)" merge --no-ff --no-edit -m "merge: main $M8 into $INT" $M \
  || { echo "SYNC-CONFLICT: $(git -C $W diff --name-only --diff-filter=U | tr '\n' ' ')"; git -C $W merge --abort; exit 3; }
C=$(git -C $W rev-parse HEAD); B=PR/l9-merge-main-$M8
git -C $W push -q origin $C:refs/heads/$B
echo "SYNC-CUT $C branch $B ($n commits from main)"
git -C $W log --oneline $I..$M | head -40
