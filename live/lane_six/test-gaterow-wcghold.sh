#!/bin/bash
# test-gaterow-wcghold.sh [gaterow] (L6 9 Dec, XO 16:2xZ, #85927): the WCG LOOKFAIL hold, both ways, in a temp copy.
# q() is a printer (no slotpick, no ssh, nothing launched); every /var/tmp/example-lane/rr path is rewritten to the temp dir and the
# copy is refused if any live path is left; wholecrate-due.py is a fake that answers from a per-case script of verdicts;
# tl-dup.sh and tl-base.sh are stubs. Control: the live gaterow drops the step on a single LOOKFAIL (the #85927 drop).
set -u; NEW=${1:-/tmp/lane_six/gaterow.sh-hold}; LIVE=${GATEROW_LIVE:-/var/tmp/example-lane/rr/queue-X-gaterow.sh}
T=$(mktemp -d /tmp/lane_six-wcgh.XXXXXX); cd "$T" || exit 99; [ "$(pwd)" = "$T" ] || { echo CWD-GUARD; exit 99; }
trap 'cd /; rm -rf "$T"' EXIT; pass=0; fail=0
chk() { if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "PASS $1"; else fail=$((fail+1)); echo "FAIL $1 (want '$2' got '$3')"; fi; }
mkdir -p launch
mk() { sed -e "s|/var/tmp/example-lane/rr|$T|g" -e 's|^\. '"$T"'/slotdefault.sh.*|: slotdefault removed|' "$1" > "$2"
  grep -q '/var/tmp/example-lane' "$2" && { echo "REFUSE: $2 still names a live path"; exit 3; }; grep -q 'slotpick' "$2" && grep -qE '^\. .*slotpick' "$2" && { echo REFUSE-slotpick; exit 3; }; }
mk "$NEW" new.sh; mk "$LIVE" live.sh
printf 'P=DETACHED; q() { shift 2; printf "%%s\\n" "$@" > "$OUT"; echo "DETACHED-LAUNCH rc=0 tag=dry"; }\n' > slotzz-q.sh
cp /var/tmp/example-lane/rr/tlhold-int.sh ./tlhold-int.sh; sed -i "s|/var/tmp/example-lane/rr|$T|g" tlhold-int.sh
grep -q '/var/tmp/example-lane' tlhold-int.sh && { echo REFUSE-tlhold; exit 3; }
echo 'l6_tl_dup() { return 1; }' > tl-dup.sh
echo 'l6_tl_base() { L6_TLB_PRE=; L6_TLB_POST=; L6_TLB_BASE=; echo TLB-STUB; }' > tl-base.sh
echo on > WHOLECRATE-GATEROW
cat > fakedue.py <<'EOF'
import sys,os
a=sys.argv[1:]
if any(x.startswith('--launched') for x in a): print('fake launched recorded'); sys.exit(0)
p,h=a[0],a[1]; f=os.environ['FAKE_SEQ']; L=open(f).read().split()
v=L[0] if L else 'LOOKFAIL'; open(f,'w').write(' '.join(L[1:]))
open(f+'.calls','a').write(v+'\n')
if v=='DUE': print(f'{p} {h} DUE key={h}:main class=5 why=due'); sys.exit(0)
if v=='NOT-DUE': print(f'{p} {h} NOT-DUE key={h}:main class=5 why=not due'); sys.exit(1)
print(f'{p} {h} NO-LOOK why=the signer ready list is 89 min old'); sys.exit(2)
EOF
H=$(git -C /home/reviewer/src/sample_project6 rev-parse origin/main)
G="scripts/check-local-gate-parity.py scripts/check-tests-lane.sh"
# run <name> <script> <path> <seq...>: prints "<tl-step-launched 0|1> <other-step 0|1>"; log lines kept in $T/<name>.log
run() { local n=$1 sc=$2 pa=$3; shift 3; echo "$*" > seq.$n; : > seq.$n.calls; rm -f launch/.wholecrate-held-*; : > gaterow-wcguard.log; rm -f o.$n
  OUT=$T/o.$n L6_SLOT=zz RR=$T L6_PR=15927 L6_WCG_PATH=$pa WC_DUE=$T/fakedue.py FAKE_SEQ=$T/seq.$n \
    WC_HOLD_WAIT_S=${HW:-1} WC_HOLD_ASK_S=${HA:-1} WC_HOLD_BUDGET_S=${HB:-150} bash "$sc" "$H" tdry "$G" > out.$n 2>&1
  cp gaterow-wcguard.log $n.log
  echo "$(cnt 'check-tests-lane' o.$n) $(cnt 'check-local-gate-parity' o.$n)"; }
cnt() { local c; c=$(grep -c "$1" "$2" 2>/dev/null); echo "${c:-0}"; }
calls() { wc -l < seq.$1.calls; }
# A: launcher path, stale list once, then DUE -> held, re-asked, step runs
r=$(run A new.sh launcher LOOKFAIL DUE); chk "A launcher LOOKFAIL->DUE: step runs" "1 1" "$r"
chk "A one HOLD line" 1 "$(grep -c ' WCG HOLD ' A.log)"; chk "A asked twice" 2 "$(calls A)"
# B: launcher path, genuine NOT-DUE -> dropped, no hold
r=$(run B new.sh launcher NOT-DUE); chk "B launcher NOT-DUE: step dropped, other gate runs" "0 1" "$r"
chk "B no HOLD" 0 "$(grep -c ' WCG HOLD ' B.log)"; chk "B TL-NOTDUE printed" 1 "$(grep -c 'TL-NOTDUE' out.B)"
# C: launcher path, stale through the budget -> WC-FALLBACK kind=hold, step runs
r=$(HB=6 run C new.sh launcher LOOKFAIL LOOKFAIL LOOKFAIL LOOKFAIL LOOKFAIL LOOKFAIL LOOKFAIL LOOKFAIL); chk "C launcher stale to budget: step runs" "1 1" "$r"
chk "C WC-FALLBACK kind=hold" 1 "$(grep -c 'WC-FALLBACK mode=on .*kind=hold' C.log)"; chk "C held >=1 re-ask" yes "$([ "$(grep -c ' WCG HOLD ' C.log)" -ge 1 ] && echo yes || echo no)"
# D: launcher path, stale then NOT-DUE -> dropped after the hold
r=$(run D new.sh launcher LOOKFAIL NOT-DUE); chk "D launcher LOOKFAIL->NOT-DUE: step dropped" "0 1" "$r"; chk "D one HOLD" 1 "$(grep -c ' WCG HOLD ' D.log)"
# E: cover path (autocover re-asks) -> no hold, dropped as before
r=$(run E new.sh cover LOOKFAIL DUE); chk "E cover LOOKFAIL: no hold, step dropped as before" "0 1" "$r"; chk "E no HOLD" 0 "$(grep -c ' WCG HOLD ' E.log)"; chk "E asked once" 1 "$(calls E)"
# F: launcher path, DUE first time -> no hold
r=$(run F new.sh launcher DUE); chk "F launcher DUE: step runs, no hold" "1 1 0" "$r $(grep -c ' WCG HOLD ' F.log)"
# G: budget too small for any re-ask -> immediate WC-FALLBACK kind=hold (never a drop)
r=$(HB=1 run G new.sh launcher LOOKFAIL DUE); chk "G no budget: launches as today, step runs" "1 1" "$r"; chk "G kind=hold n=0" 1 "$(grep -c 'kind=hold n=0' G.log)"
# Controls on the LIVE gaterow
r=$(run LA live.sh launcher LOOKFAIL DUE); chk "control live A: step DROPPED on one LOOKFAIL (the #85927 bug)" "0 1" "$r"
r=$(run LB live.sh launcher NOT-DUE); chk "control live B: NOT-DUE drop same as new" "0 1" "$r"
r=$(run LE live.sh cover LOOKFAIL DUE); chk "control live E: cover drop same as new" "0 1" "$r"
# Step text identical between live and new when DUE first time
run LF live.sh launcher DUE > /dev/null; chk "F step text byte-identical to live" same "$(cmp -s o.F o.LF && echo same || echo differ)"
echo "RESULT pass=$pass fail=$fail new=$(sha256sum < "$NEW" | cut -c1-8) live=$(sha256sum < "$LIVE" | cut -c1-8)"
