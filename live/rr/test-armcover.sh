#!/bin/bash
# test-armcover.sh: armcover-list.py picks every NOT-RUN and CB row from the arm (never a fixed list), leaves out rc 0, N/A,
# plain reds and the FSC gate (own rows); queue-X-armcover.sh refuses with no bound arm and never launches then. Exit 0 = PASS.
set -u; A=${A:-/var/tmp/example-lane/rr/armcover-list.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cp "$A" $T/al.py
python3 -I - $T/al.py <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('al', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
R = [dict(key='scripts/g0.sh', rc=0, cargo_blocked=0), dict(key='scripts/gna.sh', rc='N/A'),
     dict(key='scripts/check-tests-lane.sh', rc='NOT-RUN'), dict(key='scripts/g97.sh', rc='NOT-RUN', rc_raw=97, cargo_blocked=1),
     dict(key='scripts/governance-safety-battery.sh', rc=1, cargo_blocked=2), dict(key='scripts/check-share-cap-guard.sh', rc=2, cargo_blocked=1),
     dict(key='scripts/red.sh', rc=1, cargo_blocked=0), dict(key='scripts/check-full-surface-classification.sh', rc=1, cargo_blocked=3),
     dict(key='scripts/brand-new-cb-gate.sh', rc=2, cargo_blocked=1),
     dict(key='scripts/classification-redteam/canary-sweep.sh --schema-check', rc=1, cargo_blocked=0, tail='x\n[test-lane] ERROR: no free lane in range 10-15 after 600s')]
k = m.cover_keys(R)
ok('NOT-RUN rows are covered (train2 skipped, rc 97)', 'scripts/check-tests-lane.sh' in k and 'scripts/g97.sh' in k)
ok('CB rows with a nonzero rc are covered', 'scripts/governance-safety-battery.sh' in k and 'scripts/check-share-cap-guard.sh' in k)
ok('a CB gate on no fixed list is still covered (derived from the arm)', 'scripts/brand-new-cb-gate.sh' in k)
ok('rc 0, N/A and a plain red are not cover rows', not {'scripts/g0.sh', 'scripts/gna.sh', 'scripts/red.sh'} & set(k))
ok('FSC stays on its own rows', 'scripts/check-full-surface-classification.sh' not in k)
ok('a no-free-lane rc 1 row (never ran) is covered (L2/L9 #85059)', 'scripts/classification-redteam/canary-sweep.sh --schema-check' in k)
ok('arm order kept, no duplicates', k == m.cover_keys(R + R[2:4]) and len(k) == 6)
ok('a key with args becomes a gate-row token', m.token('scripts/classification-redteam/canary-sweep.sh --schema-check') == 'scripts/classification-redteam/canary-sweep.sh+--schema-check' and m.token('scripts/x.sh') == 'scripts/x.sh')
sys.exit(1 if bad else 0)
PY
r=$?; o=$(cd /var/tmp/example-lane/rr && L6_SLOT=zz bash queue-X-armcover.sh 99999999 $(printf 'a%.0s' $(seq 40)) 2>&1); rc=$?
if echo "$o" | grep -q ARMCOVER-REFUSED && [ $rc = 2 ] && ! echo "$o" | grep -q DETACHED; then echo "PASS wrapper: no bound arm -> refused, rc 2, no launch"; else echo "FAIL wrapper refuse ($rc): $o"; r=1; fi
[ $r = 0 ] && echo TEST-ARMCOVER: PASS || echo TEST-ARMCOVER: FAIL; exit $r
