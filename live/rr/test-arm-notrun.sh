#!/bin/bash
# test-arm-notrun.sh: the XO 2 Dec rule "train2 `skipped` is NOT-RUN unless the named row passed at the same head, and
# rc 97 is NOT-RUN". Three parts, each proven both ways:
#   1. executor (/var/tmp/l6-docsgate-exec-par.py): a skipped gate is never run and records rc NOT-RUN; a gate exiting 97
#      records rc NOT-RUN (rc_raw 97); rc 0 stays 0, rc 1 stays 1, not_applicable stays N/A.
#   2. grade-arm.py: a NOT-RUN row is bad (category NOT-RUN), never ignored like N/A.
#   3. signer (autosign-l9.py arm_notrun_covered): NOT-RUN counts only beside a green gate row T:<gate> at this head whose
#      GATEEV passes the gate-row evidence rule; no row, a red row, or a row without a valid anchored PASS refuses.
# EXEC= GRADE= SIGNER= override the files under test (mutant runs). Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
EXEC=${EXEC:-/var/tmp/l6-docsgate-exec-par.py}; GRADE=${GRADE:-/var/tmp/example-lane/rr/grade-arm.py}
SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
mkdir -p $T/wt/scripts
printf '#!/bin/bash\necho ok-ran; exit 0\n' > $T/wt/scripts/g0.sh
printf '#!/bin/bash\necho red; exit 1\n' > $T/wt/scripts/g1.sh
printf '#!/bin/bash\necho L6-CARGO-BLOCKED; exit 97\n' > $T/wt/scripts/g97.sh
printf '#!/bin/bash\necho L6-CARGO-BLOCKED; echo cargo failed; exit 1\n' > $T/wt/scripts/gcb.sh
printf '#!/bin/bash\necho "[test-lane] ERROR: no free lane in range 10-15 after 600s"; exit 1\n' > $T/wt/scripts/gnl.sh
printf '#!/bin/bash\ntouch %s/SKIPPED-GATE-RAN; exit 0\n' "$T" > $T/wt/scripts/gskip.sh
printf '#!/bin/bash\nout=$(cargo metadata 2>&1); echo "fixture swallowed cargo"; exit 1\n' > $T/wt/scripts/gswal.sh   # L9 #85209: stderr swallowed
printf '#!/bin/bash\necho "could not look"; exit 2\n' > $T/wt/scripts/g2.sh
printf '#!/bin/bash\ntouch %s/NA-GATE-RAN; exit 0\n' "$T" > $T/wt/scripts/gna.sh
cat > $T/sel.json <<'J'
{"gates": [
 {"key": "scripts/g0.sh", "script": "scripts/g0.sh", "args": []},
 {"key": "scripts/g1.sh", "script": "scripts/g1.sh", "args": []},
 {"key": "scripts/g97.sh", "script": "scripts/g97.sh", "args": []},
 {"key": "scripts/gcb.sh", "script": "scripts/gcb.sh", "args": []},
 {"key": "scripts/gnl.sh", "script": "scripts/gnl.sh", "args": []},
 {"key": "scripts/gskip.sh", "script": "scripts/gskip.sh", "args": [], "skipped": "cargo: the train builds this"},
 {"key": "scripts/gna.sh", "script": "scripts/gna.sh", "args": [], "not_applicable": "not this tree"},
 {"key": "scripts/gswal.sh", "script": "scripts/gswal.sh", "args": []},
 {"key": "scripts/g2.sh", "script": "scripts/g2.sh", "args": []}
]}
J
L6_ARM_PAR=2 python3 "$EXEC" $T/wt $T/sel.json $T/res.json > $T/exec.out 2>&1; erc=$?
rcof() { python3 -c "import json,sys; d={r['key']:r for r in json.load(open('$T/res.json'))}; print(d['$1']['rc'], d['$1'].get('rc_raw',''))" 2>/dev/null; }
ok "executor ran (rc $erc)" $([ -s $T/res.json ] && echo 1 || echo 0)
ok "rc 0 gate stays 0" $([ "$(rcof scripts/g0.sh)" = "0 " ] && echo 1 || echo 0)
ok "rc 1 gate stays 1" $([ "$(rcof scripts/g1.sh)" = "1 " ] && echo 1 || echo 0)
ok "rc 97 gate is NOT-RUN (rc_raw 97), never a pass or a red" $([ "$(rcof scripts/g97.sh)" = "NOT-RUN 97" ] && echo 1 || echo 0)
ok "no-free-lane gate (rc 1) is NOT-RUN, rc_raw 1 (L2/L9 3 Dec)" $([ "$(rcof scripts/gnl.sh)" = "NOT-RUN 1" ] && echo 1 || echo 0)
ok "train2-skipped gate is NOT-RUN" $([ "$(rcof scripts/gskip.sh)" = "NOT-RUN " ] && echo 1 || echo 0)
ok "train2-skipped gate was never executed" $([ ! -e $T/SKIPPED-GATE-RAN ] && echo 1 || echo 0)
ok "not_applicable gate stays N/A and never runs" $([ "$(rcof scripts/gna.sh)" = "N/A " ] && [ ! -e $T/NA-GATE-RAN ] && echo 1 || echo 0)
ok "SUMMARY counts NOT-RUN as nonzero (not rc0)" $(grep -q 'SUMMARY ran=9 rc0=2 nonzero=7' $T/exec.out && echo 1 || echo 0)
cbof() { python3 -c "import json; d={r['key']:r for r in json.load(open('$T/res.json'))}; print(d['$1']['rc'], d['$1'].get('cargo_blocked'))" 2>/dev/null; }
ok "gate that swallows the stub's stderr (rc 1) is still cargo_blocked (marker file, L9 #85209)" $(set -- $(cbof scripts/gswal.sh); [ "$1" = 1 ] && [ "${2:-0}" -ge 1 ] && echo 1 || echo 0)
ok "rc 2 gate (could not look) is NOT-RUN, rc_raw 2 (XO: an rc 2 step is NOT RUN)" $([ "$(rcof scripts/g2.sh)" = "NOT-RUN 2" ] && echo 1 || echo 0)
ok "rc 1 gate that never called cargo is NOT cargo_blocked" $(set -- $(cbof scripts/g1.sh); [ "$2" = 0 ] && echo 1 || echo 0)
ok "no l6cb- marker file left behind" $([ -z "$(find ${TMPDIR:-/tmp} -maxdepth 1 -name 'l6cb-*' -newer $T/sel.json 2>/dev/null)" ] && echo 1 || echo 0)
# 2. grader: base = all rc 0, so the only way a row is not bad is N/A or CB/SAME-TAIL
python3 -c "import json; json.dump([{'key':k,'rc':0,'tail':''} for k in ['scripts/g0.sh','scripts/g1.sh','scripts/g97.sh','scripts/gcb.sh','scripts/gnl.sh','scripts/gskip.sh','scripts/gna.sh','scripts/gswal.sh','scripts/g2.sh']], open('$T/base.json','w'))"
g=$(python3 "$GRADE" $T/base.json $T/res.json 2>&1)
ok "grade: skipped row is bad, category NOT-RUN" $(echo "$g" | grep -qF "('scripts/gskip.sh', 'NOT-RUN', 'NOT-RUN')" && echo 1 || echo 0)
ok "grade: rc-97 row is bad, category NOT-RUN (not CB, though it printed L6-CARGO-BLOCKED)" $(echo "$g" | grep -qF "('scripts/g97.sh', 'NOT-RUN', 'NOT-RUN')" && echo 1 || echo 0)
ok "grade: CB row (cargo blocked, rc 1) is bad, category CB, never ignored (XO MAJOR 2 Dec)" $(echo "$g" | grep -qF "('scripts/gcb.sh', 1, 'CB')" && echo 1 || echo 0)
python3 -c "import json; json.dump([{'key':'scripts/old.sh','rc':1,'cargo_blocked':0,'tail':'x\n[test-lane] ERROR: no free lane in range 10-15 after 600s\n'}], open('$T/oldnl.json','w')); json.dump([{'key':'scripts/old.sh','rc':0,'tail':''}], open('$T/oldbase.json','w'))"
ok "grade: an OLD arm row rc 1 with the no-free-lane tail is NOT-RUN (signer cover applies)" $(python3 "$GRADE" $T/oldbase.json $T/oldnl.json 2>&1 | grep -qF "('scripts/old.sh', 'NOT-RUN', 'NOT-RUN')" && echo 1 || echo 0)
ok "grade: CB with the same tail as base is still CB (never SAME-TAIL)" $(python3 -c "import json; b=json.load(open('$T/base.json')); [x.update(rc=1, tail='L6-CARGO-BLOCKED\ncargo failed\n') for x in b if x['key']=='scripts/gcb.sh']; json.dump(b, open('$T/base2.json','w'))"; python3 "$GRADE" $T/base2.json $T/res.json 2>&1 | grep -qF "('scripts/gcb.sh', 1, 'CB')" && echo 1 || echo 0)
ok "grade: bad=7 (g1 NEW + four NOT-RUN + two CB), N/A not counted" $(echo "$g" | grep -q ' bad=7$' && echo 1 || echo 0)
ok "grade: the swallowed-stderr gate is CB" $(echo "$g" | grep -qF "('scripts/gswal.sh', 1, 'CB')" && echo 1 || echo 0)
ok "grade: the rc 2 gate is NOT-RUN" $(echo "$g" | grep -qF "('scripts/g2.sh', 'NOT-RUN', 'NOT-RUN')" && echo 1 || echo 0)
export GRADE_OUT="$g"
# 3. signer cover rule
python3 -I - "$SIGNER" > $T/sig.out 2>&1 <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
f = getattr(m, 'arm_notrun_covered', None)
if f is None: print('FAIL signer has no arm_notrun_covered'); sys.exit(1)
K = 'scripts/check-full-surface-classification.sh'
good = dict(script=K, rc=0, src='repo', checks=208, bad=0, last='FULL-SURFACE-CLASSIFICATION: PASS', final='FULL-SURFACE VERDICT=PARTIAL arms=debug:pass,release:skipped scanned=207 targets=207 executed_binaries=207 executed_tests=3931 failed_targets=[] release_targets=0 reason=debug-only')
L = lambda ev: {'gatefsc-x-2c': {'gateev': {K: ev}}}
NW = {'T:check-full-surface-classification': (0, 'gatefsc-x-2c', 1)}
ok('green gate row at this head with a valid anchored PASS -> covered', f(K, NW, L(good)))
ok('no gate row at this head -> refused', not f(K, {}, L(good)))
ok('gate row red (rc 1) -> refused', not f(K, {'T:check-full-surface-classification': (1, 'gatefsc-x-2c', 1)}, L(good)))
ok('gate row rc 0 but no GATEEV line -> refused', not f(K, NW, {'gatefsc-x-2c': {}}))
ok('gate row rc 0 but a NO DATA line (bad=1) -> refused', not f(K, NW, L(dict(good, bad=1))))
ok('gate row rc 0 but PASS names another gate -> refused', not f(K, NW, L(dict(good, last='OTHER-GATE: PASS', final='OTHER-GATE: PASS'))))
ok('gate row rc 0 but script modified at the head (src!=repo) -> refused', not f(K, NW, L(dict(good, src='modified'))))
ok('a green row for a DIFFERENT gate does not cover -> refused', not f('scripts/check-cfn-template-tests.sh', NW, L(good)))
import os, re
src = open(sys.argv[1]).read(); mre = re.search(r"re\.findall\((r\"[^\n]*?\"), go\)", src)
news = re.findall(eval(mre.group(1)), os.environ['GRADE_OUT']) if mre else []
ok('signer regex parses the CB row with its category', ('scripts/gcb.sh', '1', 'CB') in news)
ok('signer news loop routes CB through the gate-row cover and refuses it otherwise', "cat == 'CB') and arm_notrun_covered" in src and "A: arm CB " in src)
ok('CB gate with a green gate row at the head -> covered', f('scripts/governance-safety-battery.sh', {'T:governance-safety-battery': (0, 'g-x', 1)}, {'g-x': {'gateev': {'scripts/governance-safety-battery.sh': dict(good, script='scripts/governance-safety-battery.sh', last='', final='\u2705 GOVERNANCE BATTERY GREEN \u2014 all 6 runnable gates prove BOTH HALVES.')}}}))
ok('.py gate keeps its extension in the label', m.gate_row_label('scripts/x.py --check') == 'x.py' and m.gate_row_label('scripts/y.sh') == 'y')
sys.exit(1 if bad else 0)
PY
src=$?; cat $T/sig.out; [ $src = 0 ] || bad=1
[ $bad = 0 ] && echo "TEST-ARM-NOTRUN: PASS" || { echo "--- exec.out"; tail -n 12 $T/exec.out; echo "--- grade"; echo "$g"; echo "TEST-ARM-NOTRUN: FAIL"; }; exit $bad
