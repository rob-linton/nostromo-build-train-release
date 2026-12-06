#!/bin/bash
echo "SKIP docs-sign.sh RETIRED (XO 2 Dec ruling (b): no hand docs path; a docs-only head signs only through autosign-l9.py, and every queue write goes through /var/tmp/lane-nine/qedit.py)"; exit 3
# L6 2 Dec: docs-sign.sh <PR> <head40> <owner> <arm-grade-line>: sign a DOCS PR whose arm already graded clean. Checks: PR open, not draft, base main,
# head == given, no hold/train-hold/train2 label, 0 code-layer files (backend chat frontend packages scripts deploy; frontend/assets/i18n allowed
# with ALLOW_I18N=1), merge-tree vs origin/main rc 0, CI GREEN (ci-grade.py). Then writes gated-ok/<head> and appends the loop line. Prints SIGNED or SKIP <why>.
set -u; P=$1 H=$2 O=$3 G=$4; R=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr
cd $R; git fetch -q origin main "+pull/$P/head:refs/remotes/pr/$P" || { echo "SKIP #$P fetch"; exit 1; }
j=$(gh pr view $P --json state,isDraft,baseRefName,headRefOid,labels,statusCheckRollup) || { echo "SKIP #$P gh"; exit 1; }
w=$(printf '%s' "$j" | python3 -c "
import json,sys; d=json.load(sys.stdin); h='$H'; b=[]
if d['state']!='OPEN': b.append('state '+d['state'])
if d['isDraft']: b.append('draft')
if d['baseRefName']!='main': b.append('base '+d['baseRefName'])
if d['headRefOid']!=h: b.append('head moved '+d['headRefOid'][:8])
L=[l['name'] for l in d['labels'] if l['name'] in ('hold','train-hold','train2')]
if L: b.append('labels '+','.join(L))
print('; '.join(b))")
[ -n "$w" ] && { echo "SKIP #$P $w"; exit 1; }
b=$(git merge-base origin/main $H); c=$(git diff --name-only $b $H -- backend chat frontend packages scripts deploy | { [ "${ALLOW_I18N:-0}" = 1 ] && grep -v '^frontend/assets/i18n/' || cat; } | wc -l)
[ "$c" = 0 ] || { echo "SKIP #$P $c code-layer files"; exit 1; }
git merge-tree --write-tree origin/main $H >/dev/null 2>&1 || { echo "SKIP #$P CONFLICT vs main: $(git merge-tree --write-tree --name-only origin/main $H 2>/dev/null | sed -n '2,4p' | tr '\n' ' ')"; exit 1; }
ci=$(printf '%s' "$j" | python3 $RR/ci-grade.py | tail -n 1); [ "$ci" = GREEN ] || { echo "SKIP #$P CI $ci"; exit 1; }
echo "#$P ${H:0:8} ($O, docs, main): arm $G; 0 code-layer files; merge-tree vs main rc 0; CI green. $(date -u +%H:%MZ)" > /var/tmp/example-lane/gated-ok/$H.new && mv /var/tmp/example-lane/gated-ok/$H.new /var/tmp/example-lane/gated-ok/$H
grep -q "^$P $H main$" $RR/automerge-queue.txt || echo "$P $H main" >> $RR/automerge-queue.txt; echo "SIGNED #$P ${H:0:8}"
