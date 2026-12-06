#!/bin/bash
# test-held-dropped.sh: fixture for held-dropped-check.sh and its call in automerge-l9.sh (XO 3 Dec, #85241). Red on the old runner.
set -u; D=/var/tmp/lane-nine; AM=${AM:-/var/tmp/example-lane/rr/automerge-l9.sh}; HC=${HC:-$D/held-dropped-check.sh}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok(){ if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
H1=1111111111111111111111111111111111111111; H2=2222222222222222222222222222222222222222
cat > $T/qedit.py <<'PYS'
import sys
q, op, p, h = sys.argv[1:5]
if op == 'drop':
    L = [l for l in open(q) if not l.startswith(f"{p} {h} ")]; open(q, 'w').writelines(L); print(f"QEDIT WROTE drop {p} {h}")
PYS
run(){ HDC_QUEUE=$T/q HDC_HOLD=$T/hold HDC_QEDIT=$T/qedit.py bash $HC "$@" 2>&1; }
printf "15001 $H1 integration/ExampleOrg-agents\n15002 $H2 integration/ExampleOrg-agents\n" > $T/q; printf '# hold\n15999 x\n' > $T/hold
ok "A queued, not held -> OK" '[ "$(run 15001 $H1)" = OK ]'
ok "B dropped from the queue while waiting -> HELD/DROPPED, exit 1" 'o=$(run 15003 $H1); r=$?; [ $r = 1 ] && grep -q "HELD/DROPPED while waiting: its queue line" <<< "$o"'
ok "C head moved (queue line has another head) -> HELD/DROPPED" 'o=$(run 15001 $H2); grep -q "no longer in q" <<< "$o"'
echo "15002 held by XO" >> $T/hold
ok "D listed in the hold file -> HELD/DROPPED and its queue line is dropped" 'o=$(run 15002 $H2); grep -q "listed in hold" <<< "$o" && ! grep -q "^15002 " $T/q && grep -q "^15001 " $T/q'
ok "E a main PR ignores the integration hold file (main has its own guard)" 'printf "15002 $H2 main\n" > $T/q; [ "$(run 15002 $H2 main)" = OK ]'
ok "F automerge-l9.sh runs the check, and refuses on it, BEFORE its merge step" 'c=$(grep -n "held-dropped-check.sh" $AM | head -1 | cut -d: -f1); m=$(grep -n "merge-int-l9.sh \$BF" $AM | head -1 | cut -d: -f1); [ -n "$c" ] && [ -n "$m" ] && [ "$c" -lt "$m" ] && grep -q "REFUSE #\$P \$hd" $AM'
echo "TEST-HELD-DROPPED pass=$pass fail=$fail"; [ $fail = 0 ]
