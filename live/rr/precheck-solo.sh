#!/bin/bash
# L6 30 Nov: XO rulings 02:1xZ for union 013759Z. Solo merge pre-check for ONE PR on CURRENT main.
# Usage: [GBASE=<graded union base> | REF=<graded-union-tree>] precheck-solo.sh <pr> <pinned-head-40> <graded-head-40> [<other-pr-for-disjointness>]
# Docs = any *.md, docs/**, Documentation/verification/site/**, Documentation/MINOR-LOG.md (XO standing rule 30 Nov).
# PASS needs: head == pin; head non-docs tree == graded head non-docs tree; files disjoint from the other PR (if given);
# merge-tree on main clean; result non-docs diff vs main == PR's own non-docs files with the PR's content; check-anchors FAILED 0 on result.
set -u; cd /home/reviewer/src/sample_project6
PR=${1:?pr}; PIN=${2:?pin}; GR=${3:?graded head}; OTHER=${4:-}
DOCS='\.md$|^docs/|^Documentation/verification/site/|^Documentation/MINOR-LOG\.md$'   # XO standing rule 30 Nov 02:2xZ
git fetch -q origin +refs/heads/main:refs/l6-probe/main +refs/pull/$PR/head:refs/l6-probe/pr$PR ${OTHER:++refs/pull/$OTHER/head:refs/l6-probe/pr$OTHER}
if [ -n "${SIMMAIN:-}" ]; then M=$SIMMAIN; echo "SIMULATION: main := $M (a dry test; never a merge basis)"; else
M=$(git ls-remote origin refs/heads/main | cut -f1); [ "$M" = "$(git rev-parse refs/l6-probe/main)" ] || { echo "SOLO STOP: fetch/ls-remote mismatch"; exit 3; }; fi
H=$(git rev-parse refs/l6-probe/pr$PR); echo "main $M"; echo "#$PR head $H pin $PIN graded $GR"
[ "$H" = "$PIN" ] || { echo "SOLO STOP: head != pin"; exit 7; }
if [ -n "${REF:-}${GBASE:-}" ]; then echo "head vs graded: REF/GBASE mode, compared through the merge result vs the graded side below"; ND=""; else
ND=$(git diff --name-only $GR $H | grep -vE "$DOCS"); fi; [ -n "${REF:-}${GBASE:-}" ] || echo "head vs graded: $(git diff --name-only $GR $H | grep -c .) paths, non-docs $(echo "$ND" | grep -c .)"; [ -z "$ND" ] || { echo "SOLO STOP non-docs differ from graded:"; echo "$ND"; exit 8; }
MB=$(git merge-base $M $H); OWN=$(git diff --name-only $MB...$H | sort)
echo "own files ($(echo "$OWN" | grep -c .)):"; echo "$OWN" | sed 's/^/  /' | head -n 30
if [ -n "$OTHER" ]; then OO=$(git diff --name-only $(git merge-base $M refs/l6-probe/pr$OTHER)...refs/l6-probe/pr$OTHER | sort); X=$(comm -12 <(echo "$OWN") <(echo "$OO")); echo "shared with #$OTHER: $(echo "$X" | grep -c .)"; [ -z "$X" ] || { echo "SOLO STOP not disjoint:"; echo "$X"; exit 9; }; fi
E=$(git hash-object -t tree /dev/null); o=$(git --attr-source=$E merge-tree --write-tree $M $H); rc=$?; [ $rc = 0 ] || { echo "SOLO STOP conflict"; echo "$o" | head; exit 5; }; T=$(echo "$o" | head -1); C=$(git commit-tree $T -p $M -p $H -m solo)
if [ -n "${GBASE:-}" ]; then
  # XO ruling 02:4xZ: result == current main + the PR's own diff; its non-docs diff must be byte-identical (stable patch-id, same path set) to the GRADED one = merge(GBASE, GR) vs GBASE.
  nd(){ git diff --name-only $1 $2 | grep -vE "$DOCS" | sort; }; pid(){ git diff $1 $2 -- $(nd $1 $2) | git patch-id --stable | cut -c1-40; }
  GT=$(git --attr-source=$E merge-tree --write-tree $GBASE $GR | head -1)
  A=$(nd $M $T); B=$(nd $GBASE $GT); PA=$(pid $M $T); PB=$(pid $GBASE $GT)
  echo "result-vs-main non-docs $(echo "$A" | grep -c .) files pid ${PA:0:8}; graded-vs-${GBASE:0:8} non-docs $(echo "$B" | grep -c .) files pid ${PB:0:8}"
  [ "$A" = "$B" ] && [ -n "$PA" ] && [ "$PA" = "$PB" ] || { echo "SOLO STOP non-docs diff != graded"; diff <(echo "$A") <(echo "$B"); exit 6; }
elif [ -n "${REF:-}" ]; then
  # XO ruling (c): the merge result's non-docs tree must equal the GRADED union tree REF (union members already on main or this PR).
  RN=$(git diff --name-only $REF $T | grep -vE "$DOCS"); echo "result vs graded tree ${REF:0:8}: $(git diff --name-only $REF $T | grep -c .) paths, non-docs $(echo "$RN" | grep -c .)"
  [ -z "$RN" ] || { echo "SOLO STOP result non-docs != graded tree:"; echo "$RN"; exit 6; }
else
RD=$(git diff --name-only $M $T | grep -vE "$DOCS" | sort); OND=$(echo "$OWN" | grep -vE "$DOCS" | grep . | sort)
[ "$RD" = "$OND" ] || { echo "SOLO STOP result non-docs paths != own non-docs files"; diff <(echo "$RD") <(echo "$OND"); exit 6; }
for f in $OND; do a=$(git rev-parse -q --verify $T:$f || echo GONE); b=$(git rev-parse -q --verify $H:$f || echo GONE); [ "$a" = "$b" ] || { echo "SOLO STOP content differs from PR at $f"; exit 6; }; done
echo "result tree $T: non-docs diff vs main = own $(echo "$OND" | grep -c .) file(s), content = PR head"
fi
W=/var/tmp/l6-solo-anchors-$PR; git worktree add -q --detach $W $C || { echo "SOLO STOP worktree"; exit 10; }
( cd $W && timeout 300 python3 Documentation/verification/check-anchors.py > /tmp/l6-solo-anch-$PR.txt 2>&1; echo "check-anchors rc=$?" ); git worktree remove --force $W
grep -E '^ *FAILED *:' /tmp/l6-solo-anch-$PR.txt; grep -qE '^ *FAILED *: *0$' /tmp/l6-solo-anch-$PR.txt || { echo "SOLO STOP check-anchors"; grep -A3 'Drifted anchors' /tmp/l6-solo-anch-$PR.txt | head; exit 11; }
[ -n "${SIMMAIN:-}" ] && { echo "SIM PASS (not a merge pass) #$PR head=$H tree=$T"; exit 0; }
echo "SOLO PASS #$PR main=$M head=$H tree=$T"
