#!/bin/bash
# pc-base.sh <PR|-> <head40> <worktree> <lease40|new> <base-branch> [branch-if-new]: read-only push pre-check against the PR's
# own base branch (stacked or int PRs): lease match, base tip in head, ff from lease, merge-tree onto base, own-range AI lines,
# em dashes added above the merge-base, migrations, 6842ad3a, diffstat.
p=$1 H=$2 W=$3 L=$4 B=$5 NB=${6:-}; cd /home/reviewer/src/sample_project6 || exit 1
git cat-file -e $H^{commit} 2>/dev/null || git fetch -q "$W" $H:refs/l2sim/pc-${H:0:8} 2>/dev/null; git cat-file -e $H^{commit} || { echo "#$p NO-HEAD"; exit 1; }
if [ "$p" != - ]; then r=$(git ls-remote origin refs/pull/$p/head | cut -f1); else r=$(git ls-remote origin refs/heads/$NB | cut -f1); fi
b=$(git ls-remote origin refs/heads/$B | cut -f1); git cat-file -e $b^{commit} 2>/dev/null || git fetch -q origin $b
echo "== #$p ${H:0:8} remote ${r:0:8} lease ${L:0:8} $([ "$r" = "$L" ] || { [ "$L" = new ] && [ -z "$r" ]; } && echo MATCH || echo MISMATCH) base $B ${b:0:8} base-in-head=$(git merge-base --is-ancestor $b $H && echo yes || echo no)"
git merge-base --is-ancestor $b $H 2>/dev/null && [ "$(git rev-list --merges --count $b..$H 2>/dev/null)" -gt 0 ] && echo "COMPILE-UNPROVEN: merge head (a merge of the base is in the head); merge-tree rc=0 proves no text conflict only, L9 CLEAN's cargo check is the compile proof"
git merge-tree --write-tree $b $H >/dev/null; echo "merge-tree onto base rc=$?"; MB=$(git merge-base $b $H)
echo "own commits $(git rev-list --count $H ^$b) ai=$(git log --format=%B $H ^$b | grep -ciE '^co-authored-by|generated with \[?claude|claude code|anthropic\.com') migrations=$(git diff --name-only $MB $H | grep -c '^backend/migrations/') 4d78=$(git merge-base --is-ancestor 6842ad3a $H && echo y || echo n)"
[ "$L" != new ] && git cat-file -e $L^{commit} 2>/dev/null && echo "ff-from-lease=$(git merge-base --is-ancestor $L $H && echo yes || echo no)"
for f in $(git diff --name-only $MB $H); do x=$(git show $MB:$f 2>/dev/null | grep -o '—' | wc -l); y=$(git show $H:$f 2>/dev/null | grep -o '—' | wc -l); [ $y -gt $x ] && echo "EMDASH+ $f $x->$y"; done
# L6 12 Dec: migration order (L9 caught #86242 c3f1fb56: PR stamp below the base max after #86230 landed)
bm=$(git ls-tree --name-only $b backend/migrations/ 2>/dev/null | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | tail -n 1); pm=$(comm -13 <(git ls-tree --name-only $b backend/migrations/ 2>/dev/null | sort) <(git ls-tree --name-only $H backend/migrations/ 2>/dev/null | sort) | sed "s#.*/##" | grep -oE "^[0-9]{14}" | sort | head -n 1); [ -n "$pm" ] && [ -z "$bm" ] && echo "MIGRATION-ORDER-UNKNOWN base max unreadable (base ${b:0:8})"; [ -n "$pm" ] && [ -n "$bm" ] && { [ "$pm" \> "$bm" ] && echo "migration-order OK (PR min $pm > base max $bm)" || echo "MIGRATION-ORDER-BAD PR min $pm <= base max $bm"; }
# XO 12 Dec ~20:5xZ: WINDOW-ONLY migration-order exemption (rr/window-migexempt.sh); printed for a window PR only
# L6 15 Dec (observer YES 19:40 AEDT): the int tip comes from ls-remote, fetched only into refs/l2sim when absent; no hand fetch of origin/* in the shared clone
[ -n "$pm" ] && [ -n "$bm" ] && ! [ "$pm" \> "$bm" ] && case " ${WX_PRS:-16058 16761 16833 $(awk '$2 ~ /^[0-9]+$/ {print $2}' /var/tmp/example-lane/rr/window-priority-days.txt 2>/dev/null | sort -u | tr '\n' ' ')} " in *" $p "*) wi=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1); { git cat-file -e "$wi^{commit}" 2>/dev/null || git fetch -q --no-write-fetch-head origin "+$wi:refs/l2sim/pc-int-tip" 2>/dev/null; }; WX_INT=$wi bash /var/tmp/example-lane/rr/window-migexempt.sh /home/reviewer/src/sample_project6 "$p" "$H" "$b" 2>&1 </dev/null;; esac
git diff --stat $MB $H | tail -n 1
# L6 16 Dec (#87002): a feature PR that edits a generated catalogue doc is refused by the signer (GENPAGES); say so before the push
for f in .claude/skills/sample_projectApi/EndpointReference.md .claude/skills/DatabaseIntegration/SchemaDesign.md; do git diff --quiet $MB $H -- $f || { git diff --name-only $MB $H | grep -vE '^(Documentation|\.claude|docs|release)/|\.md$' | grep -q . && echo "GENPAGES-REFUSE $f: strip it before the push"; }; done
