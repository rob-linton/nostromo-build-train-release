#!/bin/bash
# pj.sh <PR|-> <sha-prefix>: fetch the bundle that holds the id, say whether it is a pure join of the PR head with main
cd /home/reviewer/src/sample_project6; P=$1 S=$2; b=$(ls /var/tmp/xo-handoff/*${S:0:8}*.bundle /var/tmp/l6-share/*${S:0:8}*.bundle 2>/dev/null | grep -vE '(^|[-_/])(red|RED)-|NEVER' | head -1); [ -n "$b" ] || { echo "$P $S NO-BUNDLE"; exit; }
git bundle list-heads $b | while read h r; do git fetch -q --no-write-fetch-head $b "$r:refs/l6b/x/${h:0:10}" 2>&1 | tail -1; done; H=$(git rev-parse $S 2>/dev/null) || { echo "$P $S NO-OBJ $b"; exit; }
echo "== $P $H $(basename $b)"; [ $P = - ] || { O=$(gh pr view $P --json headRefOid -q .headRefOid); git merge-base --is-ancestor $O $H && echo "holds old ${O:0:8}" || echo "NOT-FF old ${O:0:8}"; git log --format='%h %an %p %s' $O..$H --not refs/l6o/mainnow | cut -c1-130 | head -6
set -- $(git log -1 --format=%P $H); if [ $# = 2 ]; then T=$(git merge-tree --write-tree $1 $2 2>/dev/null | head -1); [ "$T" = "$(git rev-parse $H^{tree})" ] && echo PURE-JOIN || echo "JOIN-BY-HAND $(git merge-tree --write-tree --name-only $1 $2 | grep CONFLICT | cut -c1-140)"; fi; }
git merge-tree --write-tree refs/l6o/mainnow $H >/dev/null 2>&1 && echo "main: clean" || echo "main: CLASH"; git diff --stat $(git merge-base refs/l6o/mainnow $H) $H | tail -1
