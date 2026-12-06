#!/bin/bash
# test-main-tip-guard.sh: fixture for rr/main-tip-guard.sh (XO 2 Dec, both ways). Real commits from the clone; the union scripts
# are stubs (UNION_STATUS prints whatever $T/status holds; UNION_CHECK records its args). No network, no ssh.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0; GS=${GUARD_SCRIPT:-/var/tmp/example-lane/rr/main-tip-guard.sh}
G=/home/reviewer/src/sample_project6
export GUARD_PRREF=${GUARD_PRREF:-echo PR/lane-branch}   # the PR branch lookup: a lane branch unless a case sets it (XO 3 Dec pre-accept)
OWN=$(git -C $G rev-parse d82f9a8f27987588a83d2521afa51c037bede98d)      # #85158, merged by the loop
FOREIGN=$(git -C $G rev-parse 89de0b2588beae9072d939f7fd2e5c7a2f8caf52)  # #85176, hand-merged 19:59:57Z
LASTV=$(git -C $G rev-parse de10beb875)                                   # a tip before it
M4C=$(git -C $G rev-parse 048b80ed67c87ac7b151cb2360dfbe7c42a3dc8b); MBB=$(git -C $G rev-parse c82fab0cd50396be542260aee659d25ee64758bc)  # #85160, #85175: ours
OWNLOG="20:09:55Z AUTOMERGED #85160 0ac0a8a6 -> main $M4C (tree = sim 2b095af9)
20:17:22Z AUTOMERGED #85175 cbf9a20a -> main $MBB (tree = sim 319e612a)
20:49:20Z AUTOMERGED #85158 508bb193 -> main $OWN (tree = sim c77dc49e)"
# first-parent: 498ade5c -> a1df12c9 (#85176, hand) -> 3a2a6e3f -> 94b8cab3 -> 1670c889. Own case starts after the hand merge.
mkdir -p $T/rr; echo "$OWNLOG" > $T/rr/automerge.log
echo "$M4C" > $T/rr/main-tips-verified.txt
printf '#!/bin/bash\ncat %s/status 2>/dev/null || echo NONE\n' "$T" > $T/us.sh
printf '#!/bin/bash\necho "$*" >> %s/uc.calls; echo "UNION-TREE x TAG stub"\n' "$T" > $T/uc.sh
run() { out=$(RR=$T/rr GUARD_G=$G UNION_STATUS=$T/us.sh UNION_CHECK=$T/uc.sh GUARD_TIP=$1 bash $GS 2>&1); rc=$?; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (rc=$rc out=$out hold=$(cat $T/rr/HOLD-MAIN 2>/dev/null))"; bad=1; fi; }
run $OWN;      ok "own merges pass through: rc 0, no HOLD-MAIN, 94b8cab3 and 1670c889 both recorded" '[ $rc = 0 ] && [ ! -e $T/rr/HOLD-MAIN ] && grep -qx $OWN $T/rr/main-tips-verified.txt && grep -qx $MBB $T/rr/main-tips-verified.txt && echo "$out" | grep -q "own merge"'
# XO 2 Dec (review MED): a hand merge with our own merges on top. Last verified 498ade5c; #85176 (a1df12c9) has no line;
# #85160/#85175/#85158 do. The tip 1670c889 is ours, but the walk must stop at a1df12c9: HOLD, not OK.
U=$(mktemp -d); mkdir -p $U/rr; echo "$OWNLOG" > $U/rr/automerge.log; echo "$LASTV" > $U/rr/main-tips-verified.txt
printf '#!/bin/bash\necho "$*" >> %s/uc2.calls; echo "UNION-TREE x TAG stub"\n' "$U" > $T/uc2.sh
out=$(RR=$U/rr GUARD_G=$G UNION_STATUS=$T/us.sh UNION_CHECK=$T/uc2.sh GUARD_TIP=$OWN bash $GS 2>&1); rc=$?
ok "foreign commit UNDER our own merge (a1df12c9 below 1670c889): rc 7, HOLD-MAIN names a1df12c9, tip NOT verified" '[ $rc = 7 ] && grep -q "first unrecorded first-parent commit $FOREIGN" $U/rr/HOLD-MAIN && ! grep -qx $OWN $U/rr/main-tips-verified.txt'
rm -rf $U
run $OWN;      ok "own merge again: verified, no union launched" '[ $rc = 0 ] && [ ! -e $T/uc.calls ] && echo "$out" | grep -q verified'
run $FOREIGN;  ok "foreign tip: rc 7, HOLD-MAIN FOREIGN-TIP written, union launched last-verified..tip" '[ $rc = 7 ] && grep -q "^FOREIGN-TIP $FOREIGN" $T/rr/HOLD-MAIN && grep -q "^$FOREIGN $OWN $FOREIGN foreign-" $T/uc.calls'
echo "PENDING stub" > $T/status
run $FOREIGN;  ok "same foreign tip, union pending: rc 0 (no second alert), hold stays" '[ $rc = 0 ] && [ -e $T/rr/HOLD-MAIN ] && echo "$out" | grep -q pending'
echo "FAIL stub step-x" > $T/status
run $FOREIGN;  ok "union FAIL: hold stays, FOREIGN-TIP-RED" '[ $rc = 0 ] && [ -e $T/rr/HOLD-MAIN ] && echo "$out" | grep -q FOREIGN-TIP-RED'
echo "HOLD stub red:check (control not green: held, never passed)" > $T/status; n0=$(wc -l < $T/uc.calls)
run $FOREIGN;  ok "union HOLD (red, no green control): hold stays, NO union relaunch" '[ $rc = 0 ] && [ -e $T/rr/HOLD-MAIN ] && [ $(wc -l < $T/uc.calls) = $n0 ] && echo "$out" | grep -q FOREIGN-TIP-RED'
echo "PASS stub" > $T/status
run $FOREIGN;  ok "union PASS: own HOLD-MAIN released, tip recorded verified" '[ $rc = 0 ] && [ ! -e $T/rr/HOLD-MAIN ] && grep -qx $FOREIGN $T/rr/main-tips-verified.txt && echo "$out" | grep -q RELEASED'
# a HOLD-MAIN someone else wrote (L9's automerge-l9.sh) is never overwritten or removed
sed -i "/^$FOREIGN$/d" $T/rr/main-tips-verified.txt; rm -f $T/rr/main-tip-guard.state $T/status; echo "L9 HOLD: main red at x" > $T/rr/HOLD-MAIN
run $FOREIGN;  ok "foreign tip with another lane's HOLD-MAIN: alert rc 7, their hold left as is" '[ $rc = 7 ] && grep -q "^L9 HOLD" $T/rr/HOLD-MAIN'
echo "PASS stub" > $T/status
run $FOREIGN;  ok "union PASS with another lane's hold: tip verified, their HOLD-MAIN NOT removed" '[ $rc = 0 ] && grep -q "^L9 HOLD" $T/rr/HOLD-MAIN && echo "$out" | grep -q "not ours"'
# XO 3 Dec standing rule: an XO merge from a PR/buildtrain-* branch is pre-accepted (logged, never held); anything else is held.
printf '#!/bin/bash\necho NONE\n' > $T/usnone.sh
W=$(mktemp -d); mkdir -p $W/rr; echo "$LASTV" > $W/rr/main-tips-verified.txt; : > $W/rr/automerge.log
out=$(RR=$W/rr GUARD_G=$G UNION_STATUS=$T/usnone.sh UNION_CHECK=$T/uc.sh GUARD_TIP=$FOREIGN GUARD_PRREF="echo PR/buildtrain-skill-fix" bash $GS 2>&1); rc=$?
ok "PR/buildtrain-* foreign merge: pre-accepted, rc 0, no HOLD-MAIN, tip verified, logged" '[ $rc = 0 ] && [ ! -e $W/rr/HOLD-MAIN ] && grep -qx $FOREIGN $W/rr/main-tips-verified.txt && grep -q "PRE-ACCEPTED ${FOREIGN:0:8}" $W/rr/CHANGES.md'
X=$(mktemp -d); mkdir -p $X/rr; echo "$LASTV" > $X/rr/main-tips-verified.txt; : > $X/rr/automerge.log
out=$(RR=$X/rr GUARD_G=$G UNION_STATUS=$T/usnone.sh UNION_CHECK=$T/uc.sh GUARD_TIP=$FOREIGN GUARD_PRREF="echo PR/buildtrainfoo" bash $GS 2>&1); rc=$?
ok "a near-miss branch (PR/buildtrainfoo) is NOT pre-accepted: held" '[ -e $X/rr/HOLD-MAIN ] && ! grep -qx $FOREIGN $X/rr/main-tips-verified.txt'
Y=$(mktemp -d); mkdir -p $Y/rr; echo "$LASTV" > $Y/rr/main-tips-verified.txt; : > $Y/rr/automerge.log
out=$(RR=$Y/rr GUARD_G=$G UNION_STATUS=$T/usnone.sh UNION_CHECK=$T/uc.sh GUARD_TIP=$FOREIGN GUARD_PRREF="false" bash $GS 2>&1); rc=$?
ok "PR lookup fails (could not look): NOT pre-accepted, held" '[ -e $Y/rr/HOLD-MAIN ]'
rm -rf $W $X $Y
run 0000000;   ok "unreadable tip: could not look (rc 3), never a pass" '[ $rc = 3 ]'
[ $bad = 0 ] && echo "TEST-MAIN-TIP-GUARD PASS" || echo "TEST-MAIN-TIP-GUARD FAIL"; exit $bad
