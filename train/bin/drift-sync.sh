#!/bin/bash
# drift-sync.sh: bring the installed checkout level with its upstream (origin/main) when the drift recorder has commits
# to push and the remote has moved on. Called by drift.sh before its catch-up push.
# 11 Dec 2026 14:40 AEDT: a tracker push to main landed seconds before a drift snapshot commit; drift.sh never pulled,
# so every later pass committed locally and had its push refused as "behind" until a person rebased the checkout.
# The observer's rule for an automatic catch-up: this checkout is the INSTALLED train, so it rebases ONLY when every
# incoming file is under docs/ or live/. Anything else reaching main is code for the live train, installed only on a
# person's minute, never by this timer. On a conflict it aborts and changes nothing. It never force-pushes (it never
# pushes at all: drift.sh does, with a plain push).
# Exit: 0 level, or rebased; 2 HELD (incoming files outside docs/ and live/); 3 CONFLICT (rebase aborted);
#       4 cannot try (no upstream, fetch failed, uncommitted files, or a rebase already in progress).
set -u
cd "${1:-.}" || { echo "DRIFT-SYNC cannot enter ${1:-.}"; exit 4; }
up=$(git rev-parse -q --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null) || { echo "DRIFT-SYNC no upstream branch"; exit 4; }
gitdir=$(git rev-parse --git-dir)
if [ -d "$gitdir/rebase-merge" ] || [ -d "$gitdir/rebase-apply" ]; then
  echo "DRIFT-SYNC a rebase is already in progress here: left for a person"; exit 4
fi
timeout 60 git fetch -q "${up%%/*}" || { echo "DRIFT-SYNC fetch of ${up%%/*} failed"; exit 4; }
behind=$(git rev-list --count 'HEAD..@{u}')
if [ "$behind" -eq 0 ]; then echo "DRIFT-SYNC level with $up"; exit 0; fi
outside=$(git diff --no-renames --name-only 'HEAD...@{u}' | grep -vE '^(docs|live)/' | tr '\n' ' ')
if [ -n "$outside" ]; then
  echo "DRIFT-SYNC HELD: $behind incoming commit(s) on $up change files outside docs/ and live/ (${outside:0:300}): installing them needs a person's minute"
  exit 2
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "DRIFT-SYNC uncommitted changes to tracked files: not rebasing"; exit 4
fi
if git rebase -q '@{u}' >/dev/null 2>&1; then
  echo "DRIFT-SYNC rebased onto $up: $behind incoming commit(s), docs/ and live/ only"; exit 0
fi
git rebase --abort >/dev/null 2>&1
echo "DRIFT-SYNC CONFLICT: the rebase onto $up stopped and was aborted; the checkout is as it was"
exit 3
