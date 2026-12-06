#!/bin/bash
# test-migration-order.sh: fixture for check-migration-order.sh and its pre-merge call in automerge-l9.sh (XO 3 Dec landing rule).
set -u; D=/var/tmp/lane-nine; AM=${AM:-/var/tmp/example-lane/rr/automerge-l9.sh}; MC=${MC:-$D/check-migration-order.sh}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok(){ if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
R=$T/r; git init -q -b main $R; g(){ git -C $R "$@"; }; g config user.email t@t; g config user.name t
mkdir -p $R/backend/migrations; touch $R/backend/migrations/20261201000000_a.sql; g add -A; g commit -qm base; g branch tip
g checkout -q -b low; touch $R/backend/migrations/20261202010000_pr.sql; g add -A; g commit -qm low; LOW=$(g rev-parse HEAD)
g checkout -q tip; touch $R/backend/migrations/20261202090100_grant.sql; g add -A; g commit -qm grant
g checkout -q low; touch $R/backend/migrations/20261203000000_hi.sql; g add -A; g commit -qm hi; MIX=$(g rev-parse HEAD)
g checkout -q -b good tip; touch $R/backend/migrations/20261203000000_x.sql; g add -A; g commit -qm x; GOOD=$(g rev-parse HEAD)
g checkout -q -b none tip; echo x > $R/README; g add -A; g commit -qm none; NONE=$(g rev-parse HEAD)
mc(){ MO_GIT=$R bash $MC "$@" 2>&1; }
ok "A below the tip max -> BAD exit 1" 'o=$(mc $LOW tip); r=$?; [ $r = 1 ] && grep -q "MIGRATION-ORDER BAD.*20261202010000 not above tip max 20261202090100" <<< "$o"'
ok "B above the tip max -> OK exit 0" 'o=$(mc $GOOD tip); r=$?; [ $r = 0 ] && grep -q "MIGRATION-ORDER OK" <<< "$o"'
ok "C one low + one high -> BAD" 'o=$(mc $MIX tip); [ $? = 1 ]'
ok "D no migration -> NONE exit 0" 'o=$(mc $NONE tip); r=$?; [ $r = 0 ] && grep -q "MIGRATION-ORDER NONE" <<< "$o"'
ok "E unknown head -> COULD-NOT-LOOK exit 2" 'o=$(mc deadbeefdeadbeefdeadbeefdeadbeefdeadbeef tip); [ $? = 2 ]'
ok "F the base given counts (an earlier batch member raised the max): LOW is OK on its old base, BAD on tip" 'mc $LOW main | grep -q "MIGRATION-ORDER OK" && mc $LOW tip | grep -q BAD'
# the runner block, run with stubs
blk=$(awk '/^# XO 3 Dec migration landing rule/{f=1} f{print} f&&/^fi$/{exit}' "$AM")
ok "G automerge-l9.sh carries the block" '[ -n "$blk" ]'
cat > $T/qedit.py <<'PYS'
import sys
open(sys.argv[0] + '.log', 'a').write(' '.join(sys.argv[1:]) + '\n')
PYS
rb(){ ( say(){ echo "SAY $*"; }; TD=$T; RR=$TD; G=$R; P=$1; H=$2; BF=$3; AM_QEDIT=$TD/qedit.py AM_QUEUE=$TD/q AM_MIGCHECK=$MC; T=$4; MO_GIT=$R; eval "$blk"; echo "PASSED-BLOCK" ) 2>&1; }
ok "H runner: BAD on integration -> REFUSE, queue drop, never reaches the merge" 'o=$(rb 15001 $LOW $(g rev-parse tip) integration/ExampleOrg-agents); grep -q "SAY REFUSE #85001 MIGRATION-ORDER BAD" <<< "$o" && ! grep -q PASSED-BLOCK <<< "$o" && grep -q "drop 15001 $LOW" $T/qedit.py.log'
ok "I runner: OK on integration -> passes on to the merge" 'o=$(rb 15002 $GOOD $(g rev-parse tip) integration/ExampleOrg-agents); grep -q PASSED-BLOCK <<< "$o"'
ok "J runner: a main PR is not checked" 'o=$(rb 15003 $LOW $(g rev-parse tip) main); grep -q PASSED-BLOCK <<< "$o"'
ok "K runner: the check sits after the stack-carry/held check area and BEFORE the merge step" 'c=$(grep -n "check-migration-order.sh" $AM | head -1 | cut -d: -f1); m=$(grep -n "merge-int-l9.sh \$BF" $AM | head -1 | cut -d: -f1); [ -n "$c" ] && [ "$c" -lt "$m" ]'
# batch-migration-check.sh (review HIGH: later batch members, cumulatively, before anything lands)
BM=${BM:-$D/batch-migration-check.sh}
g checkout -q -b p1 tip; touch $R/backend/migrations/20261203090000_p1.sql; g add -A; g commit -qm p1; P1=$(g rev-parse HEAD)
g checkout -q -b q2 tip; touch $R/backend/migrations/20261203080000_q2.sql; g add -A; g commit -qm q2; Q2=$(g rev-parse HEAD)
g checkout -q -b q3 tip; touch $R/backend/migrations/20261203100000_q3.sql; g add -A; g commit -qm q3; Q3=$(g rev-parse HEAD)
g checkout -q -b c4 p1; touch $R/backend/migrations/20261203110000_c4.sql; g add -A; g commit -qm c4; C4=$(g rev-parse HEAD)
g update-ref refs/l9/base-201 $(g rev-parse tip); rm -f $T/qedit.py.log
bm(){ AM_GIT=$R AM_QEDIT=$T/qedit.py AM_QUEUE=$T/q bash $BM "$@" 2>&1; }
ok "L batch: a later member below an EARLIER member's new max -> BATCH-BROKEN, it is dropped" 'o=$(printf "202 $Q2\n" | bm 201 $P1); r=$?; [ $r = 1 ] && grep -q "BATCH-BROKEN #202 MIGRATION-ORDER BAD 20261203080000 not above max 20261203090000" <<< "$o" && grep -q "drop 202 $Q2" $T/qedit.py.log'
ok "M batch: increasing across members -> MIG-OK" '[ "$(printf "203 $Q3\n" | bm 201 $P1)" = MIG-OK ]'
ok "N batch: a stacked child carrying its parent's migration is not double-counted -> MIG-OK" '[ "$(printf "204 $C4\n" | bm 201 $P1)" = MIG-OK ]'
ok "O batch: the first member itself below the base max -> BATCH-BROKEN" 'o=$(printf "" | bm 201 $LOW); [ $? = 1 ] && grep -q "BATCH-BROKEN #201 MIGRATION-ORDER BAD" <<< "$o"'
ok "P batch: no base ref -> BATCH-BROKEN (fail closed)" 'o=$(printf "" | bm 299 $P1); [ $? = 1 ] && grep -q "no base ref" <<< "$o"'
ok "Q batch: an unreadable member head -> BATCH-BROKEN could not look" 'o=$(printf "205 deadbeefdeadbeefdeadbeefdeadbeefdeadbeef\n" | bm 201 $P1); [ $? = 1 ] && grep -q "could not look" <<< "$o"'
ok "R runner: the check runs BEFORE the batch section (batch-inflight)" 'c=$(grep -n "check-migration-order.sh" $AM | head -1 | cut -d: -f1); b=$(grep -n "batch-inflight-\$tt" $AM | head -1 | cut -d: -f1); [ -n "$c" ] && [ "$c" -lt "$b" ]'
# XO 3 Dec (review LOW): a git error in the single check never passes
mkdir -p $T/fg; printf '#!/bin/bash\ncase "$*" in *ls-tree*) [ -n "${FAIL_LS:-}" ] && exit 128;; *diff*) [ -n "${FAIL_DIFF:-}" ] && exit 128;; esac\nexec /usr/bin/git "$@"\n' > $T/fg/git; chmod +x $T/fg/git
ok "S git ls-tree fails -> COULD-NOT-LOOK exit 2, never OK" 'o=$(PATH=$T/fg:$PATH FAIL_LS=1 MO_GIT=$R bash $MC $GOOD tip 2>&1); [ $? = 2 ] && grep -q "COULD-NOT-LOOK cannot list" <<< "$o"'
ok "T git diff fails -> COULD-NOT-LOOK exit 2, never NONE" 'o=$(PATH=$T/fg:$PATH FAIL_DIFF=1 MO_GIT=$R bash $MC $LOW tip 2>&1); [ $? = 2 ] && grep -q "COULD-NOT-LOOK cannot diff" <<< "$o"'
echo "TEST-MIGRATION-ORDER pass=$pass fail=$fail"; [ $fail = 0 ]
