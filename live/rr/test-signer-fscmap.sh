#!/bin/bash
# test-signer-fscmap.sh: GATE_SUCCESS_MAP credits check-full-surface-classification only on its own verdict line with
# debug:pass, failed_targets=[], executed_tests >= 1 and no vacuous-target (XO 2 Dec). SIGNER=<copy> to test a candidate.
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cp "$S" $T/signer.py
python3 - "$T" <<'PY'
import sys, importlib.util
sp = importlib.util.spec_from_file_location('signer', sys.argv[1] + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; bad += not c; print(('PASS ' if c else 'FAIL ') + n)
G = 'scripts/check-full-surface-classification.sh'
def ev(final, rc=0, b=0): return dict(script=G, rc=rc, src='repo', bad=b, final=final, last='SELF-TEST: PASS', checks=0)
LIVE = ('FULL-SURFACE VERDICT=PARTIAL arms=debug:pass,release:skipped scanned=207 targets=207 executed_binaries=207 executed_tests=3931 '
        'failed_targets=[] release_targets=0 release_executed_binaries=0 release_executed_tests=0 release_failed_targets=[] release_skipped=[none] '
        'release_debug_only=[none] features=b4fa4c0460bd groups=sample_project-api:141/141;sample_project-api-lib:2282 release_groups=none held=[x] licence=<d> reason=debug-only')
n, r = m.gate_evidence(ev(LIVE)); ok('live gatefsc15187d line (PARTIAL debug-only) -> credited 3931', n == 3931)
n, r = m.gate_evidence(ev(LIVE.replace('VERDICT=PARTIAL', 'VERDICT=PASS').replace('release:skipped', 'release:pass'))); ok('PASS both arms -> credited', n == 3931)
n, r = m.gate_evidence(ev(LIVE.replace('groups=', 'vacuous-target=sample_project-api-lib groups='))); ok('a vacuous-target on the verdict line -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE, b=1)); ok('a FLOOR FAIL vacuous-target line elsewhere in the step (bad=1) -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE.replace('executed_tests=3931', 'executed_tests=0'))); ok('executed_tests=0 -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE.replace('failed_targets=[] release_targets', 'failed_targets=[x_tests] release_targets'))); ok('a failed target -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE.replace('arms=debug:pass', 'arms=debug:fail'))); ok('debug:fail -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE.replace('VERDICT=PARTIAL', 'VERDICT=FAIL'))); ok('VERDICT=FAIL -> not credited', n == 0)
n, r = m.gate_evidence(ev(LIVE, rc=1)); ok('rc 1 -> not credited', n == 0)
n, r = m.gate_evidence(ev('SELF-TEST: PASS')); ok('a self-test-only final line -> not credited', n == 0)
print('TEST-SIGNER-FSCMAP: ' + ('PASS' if bad == 0 else 'FAIL')); sys.exit(1 if bad else 0)
PY
