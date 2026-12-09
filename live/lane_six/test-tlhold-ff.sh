#!/bin/bash
# test-tlhold-ff.sh <tlhold-int copy>: replay #86119 (3 failed looks "a writer was needed") through wc_filter; the fix must leave the
# force file at the fallback; the NOT-DUE age fallback must too; DUE and HELD must not.
F=$1; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cd "$T" || exit 9
mkdir -p rr/launch; echo on > rr/WHOLECRATE-MODE
cat > due-lookfail.py <<'P'
import sys; print(f"{sys.argv[1]} {sys.argv[2]} NO-LOOK key=- class=- why=could not look: a writer was needed"); sys.exit(2)
P
cat > due-notdue.py <<'P'
import sys; print(f"{sys.argv[1]} {sys.argv[2]} NOT-DUE key={sys.argv[2]}:main class=- why=not due"); sys.exit(1)
P
cat > due-due.py <<'P'
import sys; print(f"{sys.argv[1]} {sys.argv[2]} DUE key={sys.argv[2]}:main class=- why=due"); sys.exit(0)
P
pass=0 fail=0; ok(){ if eval "$2"; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1"; fi; }
H=07c0d686f005c2b96754a745aeb09731858ce6a4; P=16119; K="scripts/check-tests-lane.sh"
run(){ ( export RR="$T/rr" LOG="$T/log" WC_DUE="$T/$1" WC_GATE=scripts/check-tests-lane.sh WC_MODE_FILE="$T/rr/WHOLECRATE-MODE"; . "$F"; wc_mode(){ echo on; }; wc_filter $P "$K" $H ); }
FF=rr/launch/.wholecrate-force-$P-${H:0:8}
o1=$(run due-lookfail.py); ok "look 1 drops the gate (held)" '[ -z "$o1" ] && [ ! -e $FF ]'
o2=$(run due-lookfail.py); ok "look 2 drops the gate (held)" '[ -z "$o2" ] && [ ! -e $FF ]'
o3=$(run due-lookfail.py); ok "look 3 = WC-FALLBACK keeps the gate" '[ "$o3" = "$K" ]'
ok "look 3 leaves the force file for the guard" '[ -e $FF ]'
ok "log says WC-FALLBACK" 'grep -q "WC-FALLBACK #$P" log'
rm -f $FF rr/launch/.wholecrate-held-*
o=$(run due-due.py); ok "DUE keeps the gate, no force file" '[ "$o" = "$K" ] && [ ! -e $FF ]'
rm -f rr/launch/.wholecrate-ready-*
o=$(run due-notdue.py); ok "NOT-DUE drops, no force file" '[ -z "$o" ] && [ ! -e $FF ]'
echo "$(( $(date +%s) - 90000 )) 0 -" > rr/launch/.wholecrate-held-$P-${H:0:8}
o=$(run due-notdue.py); ok "NOT-DUE past 24 h = WC-FALLBACK keeps the gate + force file" '[ "$o" = "$K" ] && [ -e $FF ]'
echo "RESULT pass=$pass fail=$fail"
