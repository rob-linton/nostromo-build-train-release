#!/bin/bash
# bo-carry-check.sh <old_head> <new_head> [new_int]
# XO MINUTE 13 Dec ~02:0xZ: BRANCH_ONLY carry (named PRs 15474 15518 15035 15036, +15427 15478 at ~02:1xZ).
# XO ~02:1xZ: tool_destructive.rs untooled count line also allowed (its comment lines too); TD-CHANGED => that test step fresh.
# XO ~02:2xZ: a PURE re-stamp also carries, for EVERY migration PR: (1) the migration renamed with byte-identical SQL;
#   (2) the only other changed lines are that stamp's references; (3) the new stamp above new int's newest, not future.
# The upgrade-order step always runs fresh. PASS only if (i) the PR's own diff (old int..old head vs new int..new head),
# after mapping each re-stamped stamp old->new, differs only in BRANCH_ONLY lines, pool.rs markers, the untooled count and
# lines naming a re-stamped stamp; and (ii) the new head's int merge equals git's auto merge except T, P, D.
set -u; export GIT_OPTIONAL_LOCKS=0; G=${BOCC_GIT:-/var/tmp/lane-nine/dryG.git}
T=backend/crates/sample_project-db/tests/pr_2026_12_08_notification_type_check_upgrade_order_tests.rs
P=backend/crates/sample_project-db/src/pool.rs
D=backend/crates/sample_project-api/src/middleware/tool_destructive.rs
g(){ git -C $G "$@"; }
O=$(g rev-parse "$1^{commit}") || exit 2; N=$(g rev-parse "$2^{commit}") || exit 2
M=$N; [ $(g log -1 --format=%P $N | wc -w) -eq 2 ] || M=$(g log --first-parent --merges -1 --format=%H $O..$N)
[ -n "$M" ] || { echo "FAIL: no int merge between the old and new head"; exit 1; }
NI=${3:-$(g rev-parse $M^2)}; NI=$(g rev-parse "$NI^{commit}") || exit 2
g merge-base --is-ancestor $O $M^1 || { echo "FAIL: old head not an ancestor of the int merge's first parent"; exit 1; }
OI=$(g merge-base $O $NI)
# Re-stamps: every migration the old head adds must be added by the new head with the same blob (SQL byte-identical).
SED=""; ALLOW="^$"; rs=""
newadds=$(g diff --name-only --diff-filter=A $NI $N -- backend/migrations/)
nimax=$(g ls-tree --name-only $NI backend/migrations/ | grep -oE '/[0-9]{14}' | tr -d / | sort | tail -1); now=$(date -u +%Y%m%d%H%M%S)
for f in $(g diff --name-only --diff-filter=A $OI $O -- backend/migrations/); do
  b=$(g rev-parse $O:$f); hit=""
  for nf in $newadds; do [ "$(g rev-parse $N:$nf)" = "$b" ] && hit=$nf; done
  [ -n "$hit" ] || { echo "FAIL (1): $f has no byte-identical migration at the new head"; exit 1; }
  os=$(basename $f | grep -oE '^[0-9]{14}'); ns=$(basename $hit | grep -oE '^[0-9]{14}')
  [ "$(basename $f | cut -c15-)" = "$(basename $hit | cut -c15-)" ] || { echo "FAIL (1): $f renamed beyond its stamp: $hit"; exit 1; }
  if [ "$os" != "$ns" ]; then
    [ "$ns" \> "$nimax" ] || { echo "FAIL (3): re-stamp $ns is not above new int's newest $nimax"; exit 1; }
    [ "$ns" \< "$now" ] || [ "$ns" = "$now" ] || { echo "FAIL (3): re-stamp $ns is in the future (date -u $now)"; exit 1; }
    u(){ echo $1 | sed -E 's/^(.{2})(.{3})(.{3})(.{3})(.{3})$/\1_\2_\3_\4_\5/'; }
    SED="$SED;s/$os/$ns/g;s/$(u $os)/$(u $ns)/g"; ALLOW="$ALLOW|$os|$ns|$(u $os)|$(u $ns)"; rs="$rs $os->$ns"
  fi
done
[ $(echo "$newadds" | grep -c .) -eq $(g diff --name-only --diff-filter=A $OI $O -- backend/migrations/ | grep -c .) ] || { echo "FAIL (1): the new head adds a different number of migrations"; exit 1; }
f(){ grep -E '^[-+]' | grep -vE '^(\+\+\+|---) ' | sed -e "s/^//$SED"; }
fn(){ grep -E '^[-+]' | grep -vE '^(\+\+\+|---) '; }
dd(){ diff <(g diff -M $OI $O -- "$@" | f) <(g diff -M $NI $N -- "$@" | fn) | grep -E '^[<>]' | cut -c3- | grep -vE "$ALLOW"; }
rest=$(dd . ":!$T" ":!$P" ":!$D")
[ -z "$rest" ] || { echo "FAIL (i)/(2): own diff differs outside the allowed lines:"; echo "$rest" | cut -c1-160 | head -6; exit 1; }
bad=$( { dd "$T" | grep -vE '^[-+]\s*(//! every final list holds every value from both sides, that the upgrade applied exactly the branch.s [0-9]+ migrations in.*|const BRANCH_ONLY: \[i64; [0-9]+\] = \[|//( .*)?|[0-9_]{17,},)\s*$';
  dd "$P" | grep -vE '^[-+]// Re-embed marker:';
  dd "$D" | grep -vE '^[-+]\s*(/// The list.s shape: .* the [0-9]+ untooled routes.*|assert_eq!\(LIST\.iter\(\)\.filter\(\|\(_, _, _, l\)\| \*l == 0\)\.count\(\), [0-9]+\);|//( .*)?)\s*$'; } )
[ -z "$bad" ] || { echo "FAIL (i): own diff differs beyond BRANCH_ONLY/markers/count:"; echo "$bad" | cut -c1-160 | head -6; exit 1; }
td=$(diff <(g diff -M $OI $O -- "$D" | f) <(g diff -M $NI $N -- "$D" | fn) >/dev/null || echo " TD-CHANGED(tool_destructive count: its test step re-runs fresh)")
AT=$(g merge-tree --write-tree $M^1 $NI | head -1)
# A re-stamp made INSIDE the merge commit (L4 #84943 2dc0e631): the migration's R100 rename between the re-stamped
# names, and lines that differ only by naming either stamp, are the re-stamp itself and allowed here too.
extra=""
while IFS=$'\t' read -r st a b; do
  case "$st" in
    R100) oa=$(basename "$a" | grep -oE '^[0-9]{14}'); ob=$(basename "$b" | grep -oE '^[0-9]{14}')
          case " $rs " in *" $oa->$ob "*) continue;; esac; extra="$extra $b";;
    M) [ "$a" = "$T" ] || [ "$a" = "$P" ] || [ "$a" = "$D" ] && continue
       [ -n "$rs" ] && [ -z "$(g diff $AT $M -- "$a" | grep -E '^[-+]' | grep -vE '^(\+\+\+|---) ' | grep -vE "$ALLOW")" ] && continue
       extra="$extra $a";;
    *) extra="$extra ${b:-$a}";;
  esac
done < <(g diff -M --name-status $AT $M)
[ -z "$extra" ] || { echo "FAIL (ii): the int merge differs from git's auto merge in:$extra"; exit 1; }
echo "PASS: old ${O:0:8} -> new ${N:0:8} (old int ${OI:0:8}, new int ${NI:0:8}); only allowed lines differ${td:-}${rs:+ RE-STAMP:$rs}"
