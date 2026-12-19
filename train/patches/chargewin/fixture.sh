#!/bin/bash
# fixture.sh <slotpick.sh>: runs ONLY the charge-window lines of the given file (from the PCHS default line to the PICK-CHARGE-WINDOW
# block's end) in a scratch folder, for each planted file. Exit 0 = every case passes. On the live file the 150 case fails (300).
set -u; F=$1; T=$(mktemp -d); trap 'rm -rf $T' EXIT; pass=0; fail=0
a=$(grep -n '^PGAP=\${SLOTPICK_HOST_GAP_S' "$F" | cut -d: -f1); b=$(grep -n 'PCHS=\$pcw; fi$' "$F" | cut -d: -f1); [ -n "$b" ] || b=$((a + 5))
sed -n "${a},${b}p" "$F" > $T/block.sh; mkdir -p $T/rr; cp $T/block.sh $T/rr/x.sh
c() { local name=$1 want=$2 content=$3; rm -f $T/rr/PICK-CHARGE-WINDOW; [ "$content" = ABSENT ] || printf '%s\n' "$content" > $T/rr/PICK-CHARGE-WINDOW
  got=$(cd $T/rr && env -u SLOTPICK_CHARGE_S bash -c 'set -- ; source ./x.sh; echo $PCHS' 2>/dev/null)
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "PASS $name"; else fail=$((fail+1)); echo "FAIL $name: got $got want $want"; fi; }
c "absent: 300" 300 ABSENT
c "window 150: 150" 150 "window 150"
c "window 20 (under 60): 300" 300 "window 20"
c "window 400 (over the default): 300" 300 "window 400"
c "garbage: 300" 300 "window x"
echo "$pass passed, $fail failed"; [ $fail = 0 ]
