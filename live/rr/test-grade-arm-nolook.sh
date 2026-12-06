#!/bin/bash
# L6 3 Dec (XO, L4): SAME-TAIL may cover a real identical FAIL tail, never a could-not-look / NO DATA / NOT-RUN one.
G=${1:-/var/tmp/example-lane/rr/grade-arm.py}; T=$(mktemp -d); trap 'rm -rf $T' EXIT; pass=0; fail=0
ck() { if [ "$2" = "$3" ]; then pass=$((pass+1)); echo "  ok   $1"; else fail=$((fail+1)); echo "  FAIL $1: got [$2] want [$3]"; fi; }
cat > $T/base.json <<'J'
[{"key":"scripts/a.sh","rc":2,"tail":"a: could not count backend's member test targets ... could-not-look"},
 {"key":"scripts/b.sh","rc":1,"tail":"FAIL  b arm 3: wanted x got y"},
 {"key":"scripts/c.sh","rc":1,"tail":"c: NO DATA (0 tests ran)"}]
J
cat > $T/arm.json <<'J'
[{"key":"scripts/a.sh","rc":2,"tail":"a: could not count backend's member test targets ... could-not-look"},
 {"key":"scripts/b.sh","rc":1,"tail":"FAIL  b arm 3: wanted x got y"},
 {"key":"scripts/c.sh","rc":1,"tail":"c: NO DATA (0 tests ran)"},
 {"key":"scripts/d.sh","rc":0,"tail":"ok"}]
J
o=$(python3 "$G" $T/base.json $T/arm.json)
ck "a same could-not-look tail is bad (NOT-RUN), not hidden" "$(grep -c "('scripts/a.sh', 'NOT-RUN', 'NOT-RUN')" <<< "$o")" 1
ck "a same NO DATA tail is bad (NOT-RUN), not hidden" "$(grep -c "('scripts/c.sh', 'NOT-RUN', 'NOT-RUN')" <<< "$o")" 1
ck "a same real FAIL tail is still SAME-TAIL (not listed)" "$(grep -c "scripts/b.sh" <<< "$o")" 0
ck "bad count is 2" "$(grep -oE 'bad=[0-9]+' <<< "$o")" bad=2
echo "test-grade-arm-nolook: $pass passed, $fail failed"; [ $fail = 0 ]
