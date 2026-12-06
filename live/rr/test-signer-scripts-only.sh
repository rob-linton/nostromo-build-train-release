#!/bin/bash
# test-signer-scripts-only.sh (XO 3 Dec ruling): a scripts/** + .claude/** PR meets T through a green gate row for each changed
# script's self-test (or the gate it serves); anything outside those trees keeps "T: zero tests". SIGNER= overrides. Exit 0 = PASS.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
python3 -I - "$SIGNER" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
f = getattr(m, 'scripts_only_t', None)
if f is None: print('FAIL signer has no scripts_only_t'); sys.exit(1)
TBT = 'scripts/test-build-train.sh'
good = {'gr-x': {'gateev': {TBT: dict(script=TBT, rc=0, src='repo', checks=150, bad=15, last='', final='TEST-BUILD-TRAIN VERDICT=PASS', sbad=0)}}}
NW = {'T:test-build-train': (0, 'gr-x', 1)}
has = lambda p: p in {TBT, 'scripts/test-build-lock.sh'}
ap, need, notes = f(['scripts/build_train.py', '.claude/skills/BuildTrain/OwnerRun.md'], has, NW, good, serves={})
ok('build_train.py + skill md, green test-build-train row -> applies, nothing missing', ap and need == [] and len(notes) == 1)
ap, need, _ = f(['scripts/build_train.py'], has, {}, {}, serves={})
ok('same PR, no gate row -> refused naming T:test-build-train', ap and len(need) == 1 and 'T:test-build-train' in need[0])
ap, need, _ = f(['scripts/build_train.py'], has, {'T:test-build-train': (1, 'gr-x', 1)}, good, serves={})
ok('self-test row red -> refused', ap and len(need) == 1)
ap, need, _ = f(['scripts/full-surface-classification-lane.sh'], lambda p: False, {}, {}, serves={})
ok('helper with no self-test and no serves entry -> refused (names rr/script-serves.txt)', ap and 'script-serves' in need[0])
FSC = 'scripts/check-full-surface-classification.sh'
fsc = {'g-f': {'gateev': {FSC: dict(script=FSC, rc=0, src='repo', checks=208, bad=0, last='FULL-SURFACE-CLASSIFICATION: PASS', final='FULL-SURFACE VERDICT=PARTIAL arms=debug:pass,release:skipped scanned=207 targets=207 executed_binaries=207 executed_tests=3931 failed_targets=[] release_targets=0 reason=debug-only')}}}
ap, need, notes = f(['scripts/full-surface-classification-lane.sh'], lambda p: False, {'T:check-full-surface-classification': (0, 'g-f', 1)}, fsc,
                   serves={'scripts/full-surface-classification-lane.sh': FSC})
ok('helper served by a mapped gate with a green row -> covered', ap and need == [] and notes)
ap, need, _ = f(['scripts/check-tests-lane.sh'], lambda p: False, {}, {}, serves={})
ok('a changed check-*.sh gate needs its OWN green row', ap and 'T:check-tests-lane' in need[0])
ap, need, _ = f(['scripts/build_train.py', 'backend/crates/x/src/lib.rs'], has, NW, good, serves={})
ok('any backend file -> rule does not apply (T: zero tests stays)', not ap)
ap, need, _ = f(['frontend/lib/x.dart'], has, NW, good, serves={})
ok('frontend file -> does not apply', not ap)
ap, need, _ = f(['.claude/skills/X/SKILL.md'], has, {}, {}, serves={})
ok('.claude only (no script) -> applies, nothing needed (arm still applies)', ap and need == [])
src = open(sys.argv[1]).read()
ok('hook (own-tests rule, XO 2 Dec 07:2xZ): drops only the exact T: zero-tests reason and adds t_own() reasons; scripts go through scripts_only_t per file', "why = [w for w in why if w != SCRIPTS_ONLY_ZERO]" in src and "tn, tnotes = t_own(" in src and "scripts_only_t([unit]" in src)
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-SIGNER-SCRIPTS-ONLY: PASS" || echo "TEST-SIGNER-SCRIPTS-ONLY: FAIL"; exit $r
