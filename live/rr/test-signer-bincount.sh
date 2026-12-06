#!/bin/bash
# test-signer-bincount.sh: L6 2 Dec (#85241, L9). The collector's per-step executed-test count (@@V tot) credits
# check-bin-target-tests' own total "==> bin-target tests: N passed, 0 failed" (the gate prints no cargo "test result" lines),
# counts 0 for 0 passed, a failure, or another gate's "==>" line, and still counts cargo's "test result: ok. N passed".
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp "$S" $T/signer.py; mkdir -p $T/home/demo/detached; D=$T/home/demo/detached
w() { printf '%b' "$2" > "$D/$1-aaaaaaaa-a.log"; }
w bin     'LOAD-START 1\n  ok   backend   176 bin test(s)\n==> bin-target tests: 1466 passed, 0 failed, across 11\n    workspace(s)\nOK: every bin-target test passed.\n== rc=0 T:check-bin-target-tests\nDETACHED-END rc=0\n'
w binzero '==> bin-target tests: 0 passed, 0 failed, across 0\n== rc=0 T:check-bin-target-tests\nDETACHED-END rc=0\n'
w binfail '==> bin-target tests: 1465 passed, 1 failed, across 11\n== rc=1 T:check-bin-target-tests\nDETACHED-END rc=1\n'
w other   '==> other tests: 9 passed, 0 failed\n== rc=0 T:check-bin-target-tests\nDETACHED-END rc=0\n'
w cargo   'test result: ok. 7 passed; 0 failed; 0 ignored\n== rc=0 T:x\nDETACHED-END rc=0\n'
python3 - "$T" <<'PY'
import sys, os, subprocess, importlib.util
T = sys.argv[1]; sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
out = subprocess.run(['bash', '-c', m.COLLECT % 'aaaaaaaa'], capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home')).stdout
got = {}
for l in out.splitlines():
    if l.startswith('@@V '):
        p = l.split(); got[os.path.basename(p[1]).split('-')[0]] = int([x for x in p if x.startswith('tot=')][0][4:])
bad = 0
for k, v in dict(bin=1466, binzero=0, binfail=0, other=0, cargo=7).items():
    ok = got.get(k) == v; bad += not ok; print(('PASS' if ok else 'FAIL'), f'@@V tot {k}: got {got.get(k)} want {v}')
ev = dict(script='scripts/check-bin-target-tests.sh', rc=0, src='repo', checks=11, bad=0, last='', final='OK: every bin-target test passed.', tests=got.get('bin'))
ok = m.gate_evidence(ev)[0] > 0; bad += not ok; print(('PASS' if ok else 'FAIL'), 'gate_evidence: the #85241 shape (exact line + 1466 counted) credits', m.gate_evidence(ev))
ok = m.gate_evidence(dict(ev, tests=0))[0] == 0; bad += not ok; print(('PASS' if ok else 'FAIL'), 'gate_evidence: 0 counted still refuses')
print('TEST-SIGNER-BINCOUNT: ' + ('PASS' if bad == 0 else 'FAIL')); sys.exit(1 if bad else 0)
PY
