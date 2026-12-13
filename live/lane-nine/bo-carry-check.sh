#!/bin/bash
# bo-carry-check.sh <old_head> <new_head>  (XO MINUTE 13 Dec ~02:0xZ, BRANCH_ONLY carry; 6 PRs only: 15474 15518 15035 15036 +15427 15478 (XO ~02:1xZ))
# XO ~02:1xZ: tool_destructive.rs untooled count line also allowed (its comment lines too); TD-CHANGED => its test step re-runs fresh
# PASS only if (i) the PR's own diff (old int..old head vs new int..new head) differs ONLY in BRANCH_ONLY test lines
# and pool.rs re-embed marker lines (every other file byte-identical in both diffs), and (ii) the new merge commit equals git's auto merge except those two files.
set -u; export GIT_OPTIONAL_LOCKS=0; G=${BOCC_GIT:-/var/tmp/lane-nine/dryG.git}
T=backend/crates/sample_project-db/tests/pr_2026_12_08_notification_type_check_upgrade_order_tests.rs
P=backend/crates/sample_project-db/src/pool.rs
D=backend/crates/sample_project-api/src/middleware/tool_destructive.rs
O=$(git -C $G rev-parse "$1^{commit}") || exit 2; N=$(git -C $G rev-parse "$2^{commit}") || exit 2
NP=$(git -C $G log -1 --format=%P $N); set -- $NP; [ $# -eq 2 ] || { echo "FAIL: new head is not a 2-parent merge"; exit 1; }
NI=$2; git -C $G merge-base --is-ancestor $O $1 || { echo "FAIL: old head not an ancestor of the new head's first parent"; exit 1; }
OI=$(git -C $G merge-base $O $NI)
f(){ grep -E '^[-+]' | grep -vE '^(\+\+\+|---) '; }
rest=$(diff <(git -C $G diff -M $OI $O -- . ":!$T" ":!$P" ":!$D" | f) <(git -C $G diff -M $NI $N -- . ":!$T" ":!$P" ":!$D" | f) | grep -E '^[<>]' | cut -c3-)
[ -z "$rest" ] || { echo "FAIL (i): own diff differs outside the BRANCH_ONLY test, pool.rs and tool_destructive.rs:"; echo "$rest" | cut -c1-160 | head -6; exit 1; }
bad=$( { diff <(git -C $G diff -M $OI $O -- "$T" | f) <(git -C $G diff -M $NI $N -- "$T" | f) | grep -E '^[<>]' | cut -c3- \
  | grep -vE '^[-+]\s*(//! every final list holds every value from both sides, that the upgrade applied exactly the branch.s [0-9]+ migrations in.*|const BRANCH_ONLY: \[i64; [0-9]+\] = \[|// #[0-9]+ .*|[0-9_]{17,},)\s*$';
  diff <(git -C $G diff -M $OI $O -- "$P" | f) <(git -C $G diff -M $NI $N -- "$P" | f) | grep -E '^[<>]' | cut -c3- | grep -vE '^[-+]// Re-embed marker:';
  diff <(git -C $G diff -M $OI $O -- "$D" | f) <(git -C $G diff -M $NI $N -- "$D" | f) | grep -E '^[<>]' | cut -c3- \
  | grep -vE '^[-+]\s*(/// The list.s shape: .* the [0-9]+ untooled routes.*|assert_eq!\(LIST\.iter\(\)\.filter\(\|\(_, _, _, l\)\| \*l == 0\)\.count\(\), [0-9]+\);|//( .*)?)\s*$'; } )
td=$(diff <(git -C $G diff -M $OI $O -- "$D" | f) <(git -C $G diff -M $NI $N -- "$D" | f) >/dev/null || echo " TD-CHANGED(tool_destructive count: its test step re-runs fresh)")
[ -z "$bad" ] || { echo "FAIL (i): own diff differs beyond BRANCH_ONLY/markers:"; echo "$bad" | cut -c1-160 | head -6; exit 1; }
AT=$(git -C $G merge-tree --write-tree $1 $NI | head -1)
extra=$(git -C $G diff --name-only $AT $N | grep -vxF -e "$T" -e "$P" -e "$D")
[ -z "$extra" ] || { echo "FAIL (ii): differs from auto merge in: $extra"; exit 1; }
echo "PASS: old ${O:0:8} -> new ${N:0:8} (old int ${OI:0:8}, new int ${NI:0:8}); only BRANCH_ONLY/marker/untooled-count lines differ${td:-}"
