#!/bin/bash
# sqpick.sh <old-base-commit> <pr-head-commit> <title>: squash the PR's net change (old-base..head) into one commit on
# top of old-base, then cherry-pick it (3-way) onto the current HEAD. Leaves conflicts for resolution.
set -u; OB="$1"; H="$2"; T="$3"
S=$(git commit-tree "$H^{tree}" -p "$OB" -m "$T")
git cherry-pick --no-commit "$S" >/dev/null 2>&1; echo "cherry-pick rc=$? squash=$S"
git status --porcelain | awk '{print $1}' | sort | uniq -c | tr '\n' ' '; echo
git diff --name-only --diff-filter=U | head -40
