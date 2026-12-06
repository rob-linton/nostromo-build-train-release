#!/bin/bash
# test-signer-tlrestored.sh (L9 3 Dec, XO item 3: #85291): check-tests-lane.sh prints "check-tests-lane: restored <path> (a test
# rewrote this tracked file during the run)" AFTER its success line "check-tests-lane: overall exit=0", so the collector's
# final line (@@GF) was the restore line and every green tests-lane cover was rejected. GREEN: the real #85291 cover log
# (fixture) now yields final = the success line and passes gate_evidence. RED arms (must stay rejected): overall exit=1 before
# the same restore lines; a restore line of any other shape (not skipped).
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; FX=/var/tmp/lane-nine/fixtures/tl-restored-cover15291gf384-b2b2eba0-2b.log
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; D=$T/review_lane/detached; mkdir -p $D; cp "$S" $T/signer.py
[ -s "$FX" ] || { echo "TEST-SIGNER-TLRESTORED FAIL (no fixture $FX)"; exit 1; }
cp "$FX" $D/cover1gf384-aaaaaaa1-a.log
sed 's/^check-tests-lane: overall exit=0$/check-tests-lane: overall exit=1/' "$FX" > $D/cover2gf384-aaaaaaa2-a.log
sed 's/^\(check-tests-lane: restored [^ ]*\) (a test rewrote this tracked file during the run)$/\1 (something else)/' "$FX" > $D/cover3gf384-aaaaaaa3-a.log
python3 - "$T" <<'PY'
import sys, os, subprocess, importlib.util
T = sys.argv[1]; sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.HOST_STOPPED_DIR = T + '/none'
def sh(cmd, inp=None, t=200):
    if cmd[-1] == 'bash -s':
        if cmd[1] != 'worker_a': return 0, ''
        r = subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True, env=dict(os.environ, HOME=T)); return r.returncode, r.stdout
    return 1, ''
m.sh = sh
logs = m.collect(['aaaaaaa1', 'aaaaaaa2', 'aaaaaaa3'])
def ev(t):
    g = (logs.get(t, {}).get('gateev') or {}).get('scripts/check-tests-lane.sh')
    return m.gate_evidence(dict(g, backend_touched=True)) if g else (0, 'no GATEEV')
cases = [('GREEN real cover, restore lines after success', 'cover1gf384-aaaaaaa1-a.log', True),
         ('RED overall exit=1 then restore lines', 'cover2gf384-aaaaaaa2-a.log', False),
         ('RED restore line of another shape', 'cover3gf384-aaaaaaa3-a.log', False)]
bad = 0
for name, t, want in cases:
    c, r = ev(t); ok = (c > 0) == want; bad += not ok; print(('PASS ' if ok else 'FAIL ') + f'{name}: {c} {r[:90]}')
print('TEST-SIGNER-TLRESTORED ' + ('PASS' if bad == 0 else f'FAIL ({bad})')); sys.exit(1 if bad else 0)
PY
