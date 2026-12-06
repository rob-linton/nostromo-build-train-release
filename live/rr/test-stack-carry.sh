#!/bin/bash
# test-stack-carry.sh: stack-carry.sh on a scratch repo. A parent is squash-merged; its child, at its UNMOVED head, is
# simulated onto the new tip with merge-tree. Exit 0 = PASS.
set -u; S=$(cd "$(dirname "$0")" && pwd)/stack-carry.sh; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
cd "$T"; git init -q -b int r; cd r; git config user.email t@t; git config user.name t
mkdir backend; seq 1 40 > backend/a.rs; seq 1 40 > backend/b.rs; git add -A; git commit -qm base; B0=$(git rev-parse HEAD)
git checkout -qb parent; sed -i 's/^5$/5-parent/' backend/a.rs; git commit -qam parent; PH=$(git rev-parse HEAD)
git checkout -qb child; sed -i 's/^30$/30-child/' backend/a.rs; git commit -qam child; CH=$(git rev-parse HEAD)
sim() { local tip=$1 t; t=$(git merge-tree --write-tree "$tip" "$CH") || { echo CONFLICT; return 1; }
  git commit-tree "$t" -p "$tip" -p "$CH" -m sim; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
# 1. parent squash-merged, nothing else on int: the child's own diff is unchanged -> carry
git checkout -q int; git merge -q --squash parent; git commit -qm "squash parent"; T1=$(git rev-parse HEAD)
R=$(sim $T1); out=$(bash "$S" "$PH" "$CH" "$T1" "$R"); rc=$?
ok "parent squash-merged: child carries (rc 0, '$out')" '[ $rc = 0 ]'
# 2. another PR on int changes an unrelated file: still carries
seq 1 40 | sed 's/^9$/9-other/' > backend/b.rs; git commit -qam other-file; T2=$(git rev-parse HEAD)
R=$(sim $T2); out=$(bash "$S" "$PH" "$CH" "$T2" "$R"); rc=$?
ok "unrelated change on the tip: carries" '[ $rc = 0 ]'
# 3. another PR changes a line inside the child's hunk context (clean merge, moved context): NO carry (XO #84987 ruling)
sed -i 's/^28$/28-other/' backend/a.rs; git commit -qam context; T3=$(git rev-parse HEAD)
R=$(sim $T3); mt=$?; out=$(bash "$S" "$PH" "$CH" "$T3" "$R"); rc=$?
ok "moved context: merge-tree clean but NO carry (rc 1, '$out')" '[ $mt = 0 ] && [ $rc = 1 ]'
# 4. a docs-only child has no code diff on either side: carries
git checkout -q parent; git checkout -qb dchild; mkdir -p docs; echo x > docs/x.md; git add -A; git commit -qm docs; DH=$(git rev-parse HEAD)
git checkout -q int; t=$(git merge-tree --write-tree "$T2" "$DH"); R=$(git commit-tree "$t" -p "$T2" -p "$DH" -m sim)
out=$(bash "$S" "$PH" "$DH" "$T2" "$R"); rc=$?
ok "docs-only child: carries ('$out')" '[ $rc = 0 ] && [ "$out" = "none none" ]'
[ $bad = 0 ] && echo "TEST-STACK-CARRY PASS" || echo "TEST-STACK-CARRY FAIL"; exit $bad
