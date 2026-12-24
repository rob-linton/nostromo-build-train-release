#!/bin/bash
# open-draft.sh <head40> <bundle> <base-branch> <new-branch> <title> <bodyfile> [yesfile]
set -u; H=$1; B=$2; BASE=$3; BR=$4; TI=$5; BF=$6; Y=${7:-}
cd /home/reviewer/src/sample_project6 || exit 2
[ -z "$(git ls-remote origin refs/heads/$BR)" ] || { echo "BRANCH-EXISTS $BR"; exit 3; }
out=$(timeout 200 bash /tmp/lane_six/pc1.sh - $H $B new $BASE $BR 2>&1); echo "$out" | grep -E 'merge-tree|ai=|CONFLICT|closing|COMPILE'
[ -n "${ALLOWCONFLICT:-}" ] || { echo "$out" | grep -q "merge-tree onto base rc=0" || { echo "PC1-FAIL $BR"; exit 4; }; }
echo "$out" | grep -q 'ai=0' || { echo "AI-TRAILER $BR"; exit 5; }
F=$(mktemp /var/tmp/l6rd/body.XXXX.md); cp $BF $F
[ -n "$Y" ] && ! grep -q '## Observer (23 Dec)' $F && printf '\n\n## Observer (23 Dec)\n\n%s\n' "$(cat $Y)" >> $F
grep -q '—' $F && { echo "EMDASH $BR"; exit 6; }
grep -nE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[*_: \t]*#[0-9]+' $F && { echo "CLOSING $BR"; exit 7; }
git push -q origin $H:refs/heads/$BR 2>&1 | tail -1
gh pr create $( [ -n "${READY:-}" ] || echo --draft ) --base $BASE --head $BR --title "$TI" --body-file $F 2>&1 | tail -1
