#!/bin/bash
# test-headcheck.sh: fixture for the L6_HEADCHECK re-read in slotdefault.sh (patched copy beside this file). No live file, no
# GitHub call and no launch: slotpick.sh is a stub that prints a slot, the PR read is a stub command. Prints PASS/FAIL, exits 1 on FAIL.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fails=0
cp "$HERE/slotdefault.sh" "$T/slotdefault.sh"; : > "$T/SLOT-EXCLUSIVE"
printf '#!/bin/bash\necho "${STUB_PICKS:-q}" | head -n 1\n' > "$T/slotpick.sh"
# a caller like every queue-X file: source slotdefault, then "launch" (print LAUNCHED <slot>)
printf '#!/bin/bash\n. "$(dirname "$0")/slotdefault.sh"\necho "LAUNCHED $L6_SLOT"\n' > "$T/queue-X-fixture.sh"
H1=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; H2=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
run() { ( cd "$T" && env -u L6_SLOT "$@" bash "$T/queue-X-fixture.sh" 2>"$T/err" ); echo "rc=$?"; }
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
o=$(run); ok "no L6_HEADCHECK: launches as before" "$([[ "$o" == *"LAUNCHED q"*"rc=0" ]] && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo OPEN $H1"); ok "same head, OPEN: launches" "$([[ "$o" == *"LAUNCHED q"*"rc=0" ]] && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo OPEN $H2"); ok "head moved: one fixed line, rc 6, no launch" "$([[ "$o" == "HEAD-MOVED-NOT-LAUNCHED #85000 aaaaaaaa -> bbbbbbbb"*"rc=6" ]] && [[ "$o" != *LAUNCHED\ q* ]] && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo MERGED $H1"); ok "PR merged: not launched, rc 6" "$([[ "$o" == "HEAD-MOVED-NOT-LAUNCHED #85000 aaaaaaaa -> MERGED"*"rc=6" ]] && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo CLOSED $H1"); ok "PR closed: not launched, rc 6" "$([[ "$o" == *"-> CLOSED"*"rc=6" ]] && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="false"); ok "PR unreadable (command fails): HEAD-UNREAD on stderr and it launches" "$([[ "$o" == *"LAUNCHED q"*"rc=0" ]] && grep -q '^HEAD-UNREAD #85000 aaaaaaaa' "$T/err" && echo 1)"
o=$(run L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo garbage"); ok "PR answer unparseable: HEAD-UNREAD and it launches" "$([[ "$o" == *"LAUNCHED q"*"rc=0" ]] && grep -q '^HEAD-UNREAD' "$T/err" && echo 1)"
o=$(run L6_HEADCHECK="15000 shortsha" L6_HEADCHECK_CMD="echo OPEN $H2"); ok "malformed L6_HEADCHECK: skipped with a line, launches" "$([[ "$o" == *"LAUNCHED q"*"rc=0" ]] && grep -q '^HEAD-CHECK-SKIPPED' "$T/err" && echo 1)"
o=$( (cd "$T" && L6_SLOT=w L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo OPEN $H2" bash "$T/queue-X-fixture.sh" 2>/dev/null); echo "rc=$?"); ok "L6_SLOT pinned (a mover relaunch): the check is not run, launches on w" "$([[ "$o" == *"LAUNCHED w"*"rc=0" ]] && echo 1)"
o=$(run STUB_PICKS=PAUSED L6_HEADCHECK="15000 $H1" L6_HEADCHECK_CMD="echo OPEN $H2"); ok "no slot (PAUSED): exits 3 as before, the head is not even read" "$([[ "$o" == "rc=3" ]] && echo 1)"
echo "FAILS $fails"; [ $fails = 0 ]
