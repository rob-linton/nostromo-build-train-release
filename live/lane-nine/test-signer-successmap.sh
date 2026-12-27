#!/bin/bash
# test-signer-successmap.sh: autosign-l9.py GATE_SUCCESS_MAP (XO 2 Dec ruling (b) + 23:5xZ). Every mapped gate's exact green
# line passes; refused: rc 0 with no final line, a wrong final line, a zero count (consumer N=0, passed=0), failed=1, rc 124,
# bad=1, src modified, cfn pass!=found, package-args n!=t. Unmapped gates keep the three generic forms. The collector's
# @@GF line carries the step's final output line (GATEEV-BAD lines skipped) end to end through collect(). SIGNER= overrides.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; cp "${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}" $T/sig.py
mkdir -p $T/home/demo/detached; L=$T/home/demo/detached/gr1-cc61c6f5-2.log
cat > $L <<'LOG'
REMOTE-RUN START host=x sha=cc61c6f5
-- tail
LOAD-START 1 1 1
SHARE-CAP-GUARD VERDICT=PASS passed=3 failed=0
GATEEV-VERDICT script=scripts/check-share-cap-guard.sh rc=0 src=repo checks=0 bad=0 last=
STEPSECS=19 LOAD-END 1 1 1
== rc=0 T:check-share-cap-guard
-- tail
OK: the api-only path (startup.sh --no-iceberg) still compiles.
GATEEV-BAD (none really)
GATEEV-VERDICT script=scripts/check-api-only-build.sh rc=0 src=repo checks=0 bad=0 last=
== rc=0 T:check-api-only-build
-- tail
SHARE-CAP-GUARD VERDICT=PASS passed=3 failed=0
trailing noise after the verdict
GATEEV-VERDICT script=scripts/test-sampleci-console.sh rc=0 src=repo checks=0 bad=0 last=
== rc=0 T:test-sampleci-console
-- tail
test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out
test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out
check-tests-lane: overall exit=0
GATEEV-VERDICT script=scripts/check-tests-lane.sh rc=0 src=repo checks=0 bad=0 last=
== rc=0 T:check-tests-lane
-- tail
check-tests-lane: scoped to changed backend crate(s): 
check-tests-lane: overall exit=0
GATEEV-VERDICT script=scripts/check-bin-target-tests.sh rc=0 src=repo checks=0 bad=0 last=
== rc=0 T:check-bin-target-tests
DETACHED-END rc=0 utc=x
LOG
HOME=$T/home python3 -I - $T/sig.py <<'PY'
import importlib.util, sys, os, subprocess
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
P = lambda g: g if g.startswith('keyservice/') else 'scripts/' + g   # .76: a gate outside scripts/ (keyservice/scripts/...) is written in full
G = lambda script, final, **kw: m.gate_evidence(dict(dict(script=P(script), rc=0, src='repo', checks=0, bad=0, last='', final=final), **kw))[0] > 0
GREEN = {
 'check-bin-target-tests.sh': 'OK: every bin-target test passed.',
 'check-integration-targets-compile.sh': 'OK: every integration target type-checks.',
 'check-consumer-workspaces-compile.sh': 'consumer workspaces OK — 4 backend-consuming workspace(s) compile',
 'check-consumer-workspaces-test.sh': 'consumer workspaces: 4 checked, all tests ran and passed',
 'check-tests-lane.sh': 'check-tests-lane: overall exit=0',
 'check-share-cap-guard.sh': 'SHARE-CAP-GUARD VERDICT=PASS passed=3 failed=0',
 'check-retrieval-eval.sh': 'RETRIEVAL-EVAL VERDICT=PASS cells=20',   # [live] cover14943g7699-5a92d2fb-h
 'build-api-catalogue.py': 'API-CATALOGUE VERDICT=PASS routes=908 skills=5 skill_ops=32 missing_ops=0 unparsed=0 stale=0',   # [live] arm #84954
 'check-frontend-api-route-parity.py': 'ROUTE-PARITY VERDICT=PASS calls=655 routes=828 matched=655 allowlisted=0 unmatched=0 unparsed=0 stale=0',   # [live] arm #84954
 'check-api-only-build.sh': 'OK: the api-only path (startup.sh --no-iceberg) still compiles.',
 'check-cfn-template-tests.sh': 'CFN-TESTS VERDICT=PASS found=29 pass=29 fail=0 skip=0 floor=12',
 'governance-safety-battery.sh': '\x1b[32m✅ GOVERNANCE BATTERY GREEN — all 6 runnable gates prove BOTH HALVES.\x1b[0m',
 'check-vector-wire-conformance.sh': 'VECTOR-WIRE-CONFORMANCE VERDICT=PASS',
 'test-build-sampleci-package-args.sh': '== 41/41 passed, 0 failed ==',
 'test-build-sampleci-package-target-dir.sh': 'PKG TARGET-DIR PASS',
 'test-vectordrop-memory-dropin.sh': 'test-vectordrop-memory-dropin: ALL PASS',
 'test-sampleci-memory-dropin.sh': 'test-sampleci-memory-dropin: ALL PASS',
 'check-no-system-openssl.sh': 'check-no-system-openssl: PASS: no openssl-sys in the normal graph of 3 workspace(s) (backend tools/a tools/b); aws-lc-rs present',
 'test-sampleci-console.sh': 'VERDICT=PASS tests=12',
 'buildtrain/rr/test-stack-carry.sh': 'TEST-STACK-CARRY PASS',
 'check-full-surface-classification.sh': 'FULL-SURFACE VERDICT=PARTIAL arms=debug:pass,release:skipped scanned=207 targets=207 executed_binaries=207 executed_tests=3931 failed_targets=[] release_targets=0 reason=debug-only',   # L6 2 Dec
 # 'test-build-vm-queue.sh' left this map on 13 Dec (VMQ, signer :292): its --mutants line is in _SMAP_V2 now
 'check-vector-security-suites.sh': 'every run row ran, passed, kept its ignored count and reported its named proofs',
 # L9 12 Dec (XO MINOR): the four map entries added 5 Dec had no green case here (signer :254-266).
 'check-tests-lane-readers.py': 'TL-READERS VERDICT=PASS readers=9 unresolved=0 paths=40 rows=12 problems=0',
 'check-gate-trigger-coverage.py': 'GATE-TRIGGER-COVERAGE rows=31 paths=12 not_triggered=0',
 'test-sampleci-appliance-arm.sh': 'VERDICT=PASS arms=14 floor=12',
 'test-sampleci-day1-leader.sh': 'test-sampleci-day1-leader: 22/22 passed',
 # L9 15 Dec .73: the two new entries
 'test-demo-procurement-seed.py': 'test-demo-procurement-seed: PASS tests=104 floor=30',
 'test-license-mint-verify.sh': 'TEST-MINT: PASS',
 'keyservice/scripts/test-deploy-ec2-send.sh': 'test-deploy-ec2-send: PASS binary web docs',   # .76 (#86668 92292a7b :36)
 'keyservice/scripts/test-deploy-ec2-send-binary.sh': 'test-deploy-ec2-send-binary: PASS 12 arms',   # .76 (#86668 92292a7b :102-103)
 'test-ci-shard-assign.py': 'CI-SHARD-ASSIGN-TEST VERDICT=PASS arms=A,B,C,D,E',   # .77 (#86765 1641cb93 :237; live l6sb16765-1641cb93-4)
}
RUNS = {'check-tests-lane.sh', 'check-bin-target-tests.sh', 'check-vector-wire-conformance.sh', 'check-vector-security-suites.sh'}
for g, line in GREEN.items(): ok(f'green line passes: {g}', G(g, line, tests=(7 if g in RUNS else None)))
ok('the test-running set matches the signer', set('scripts/' + g for g in RUNS) == m.GATE_RUNS_TESTS)
for g in sorted(RUNS):
    ok(f'XO: {g} green line but 0 executed tests refuses', not G(g, GREEN[g], tests=0))
    ok(f'XO: {g} green line and no test summary at all refuses', not G(g, GREEN[g]))
ok('L9 12 Dec: appliance arms below floor refuses', not G('test-sampleci-appliance-arm.sh', 'VERDICT=PASS arms=11 floor=12'))
ok('L9 12 Dec: day1-leader n != t refuses', not G('test-sampleci-day1-leader.sh', 'test-sampleci-day1-leader: 21/22 passed'))
ok('L9 12 Dec: gate-trigger not_triggered=1 refuses', not G('check-gate-trigger-coverage.py', 'GATE-TRIGGER-COVERAGE rows=31 paths=12 not_triggered=1'))
ok('L9 22 Dec tlunres: tl-readers unresolved=1 with problems=0 passes', G('check-tests-lane-readers.py', 'TL-READERS VERDICT=PASS readers=9 unresolved=1 paths=40 rows=12 problems=0'))
ok('.73: demo-seed PASS with 29 tests refuses', not G('test-demo-procurement-seed.py', 'test-demo-procurement-seed: PASS tests=29 floor=30'))
ok('.73: demo-seed old tests run line alone refuses', not G('test-demo-procurement-seed.py', 'tests run: 104 (floor 30)'))
ok('.73: demo-seed FAIL line refuses', not G('test-demo-procurement-seed.py', 'test-demo-procurement-seed: FAIL failures=1 errors=0'))
ok('.73: demo-seed rc 1 with a PASS line refuses', not G('test-demo-procurement-seed.py', GREEN['test-demo-procurement-seed.py'], rc=1))
ok('.73: demo-seed empty final line refuses', not G('test-demo-procurement-seed.py', ''))
ok('.73: demo-seed other floor refuses', not G('test-demo-procurement-seed.py', 'test-demo-procurement-seed: PASS tests=104 floor=3'))
ok('.73: mint FAIL line refuses', not G('test-license-mint-verify.sh', 'TEST-MINT: FAIL'))
ok('.73: mint count line alone refuses', not G('test-license-mint-verify.sh', 'TEST-MINT: 15 passed, 0 failed'))
ok('.73: mint COULD NOT LOOK refuses', not G('test-license-mint-verify.sh', 'TEST-MINT: COULD NOT LOOK (openssl keygen failed)'))
ok('.73: mint rc 1 with a PASS line refuses', not G('test-license-mint-verify.sh', 'TEST-MINT: PASS', rc=1))
ok('.73: mint PASS plus extra text refuses', not G('test-license-mint-verify.sh', 'TEST-MINT: PASS extra'))
ok('.73: mint empty final line refuses', not G('test-license-mint-verify.sh', ''))
ok('every mapped gate has a green case here', set(P(g) for g in GREEN) == set(m.GATE_SUCCESS_MAP))
ok('L6: vss table header as the final line (no all-clear) refuses', not G('check-vector-security-suites.sh', 'vector-security-suites: 31 run row(s), 2 excluded', tests=7))
ok('L6: vss all-clear with rc 1 refuses', not G('check-vector-security-suites.sh', GREEN['check-vector-security-suites.sh'], rc=1, tests=7))
ok('L6: vss all-clear plus extra text refuses (full match)', not G('check-vector-security-suites.sh', GREEN['check-vector-security-suites.sh'] + ' (2 skipped)', tests=7))
ok('L6: build-vm-queue with a failure refuses', not G('test-build-vm-queue.sh', 'test-build-vm-queue: 53 passed, 1 failed'))
ok('XO: share-cap passed=0 refuses (vacuous)', not G('check-share-cap-guard.sh', 'SHARE-CAP-GUARD VERDICT=PASS passed=0 failed=0'))
ok('XO: share-cap failed=1 refuses', not G('check-share-cap-guard.sh', 'SHARE-CAP-GUARD VERDICT=PASS passed=3 failed=1'))
RE = 'check-retrieval-eval.sh'
ok('retrieval-eval: the baseline-written PASS refuses (it compares nothing)', not G(RE, 'RETRIEVAL-EVAL VERDICT=PASS reason=baseline-written cells=20'))
ok('retrieval-eval: PENDING (exit 0, suite absent) refuses', not G(RE, 'RETRIEVAL-EVAL VERDICT=PENDING reason=tier-h-suite-absent suite=x note=armed-awaiting-PR-1'))
ok('retrieval-eval: UNKNOWN refuses', not G(RE, 'RETRIEVAL-EVAL VERDICT=UNKNOWN reason=no-baseline baseline=x', rc=2))
ok('retrieval-eval: cells=0 refuses (vacuous)', not G(RE, 'RETRIEVAL-EVAL VERDICT=PASS cells=0'))
ok('retrieval-eval: its SELF-TEST PASS is not the gate PASS', not G(RE, 'RETRIEVAL-EVAL SELF-TEST VERDICT=PASS arms=5'))
ok('retrieval-eval: the MODES / RERANK PASS lines are not the gate PASS', not G(RE, 'RETRIEVAL-EVAL-MODES VERDICT=PASS default_candidate=hybrid over=a runs=3 pairs=2 embed_model=m') and not G(RE, 'RETRIEVAL-EVAL-RERANK VERDICT=PASS s over=a with=b'))
ok('retrieval-eval: rc 1 with the PASS line refuses', not G(RE, 'RETRIEVAL-EVAL VERDICT=PASS cells=20', rc=1))
AC, RP = 'build-api-catalogue.py', 'check-frontend-api-route-parity.py'
ok('api-catalogue: its --self-test PASS passes', G(AC, 'API-CATALOGUE SELF-TEST VERDICT=PASS arms=10'))
ok('api-catalogue: self-test arms=0 refuses (vacuous)', not G(AC, 'API-CATALOGUE SELF-TEST VERDICT=PASS arms=0'))
ok('api-catalogue: missing_ops=1 refuses', not G(AC, 'API-CATALOGUE VERDICT=PASS routes=908 skills=5 skill_ops=32 missing_ops=1 unparsed=0 stale=0'))
ok('api-catalogue: stale=1 refuses', not G(AC, 'API-CATALOGUE VERDICT=PASS routes=908 skills=5 skill_ops=32 missing_ops=0 unparsed=0 stale=1'))
ok('api-catalogue: NO-DATA refuses', not G(AC, 'API-CATALOGUE VERDICT=NO-DATA routes=0 skills=0 skill_ops=0 missing_ops=0 unparsed=0 stale=0', rc=2))
ok('api-catalogue: routes=0 refuses (vacuous)', not G(AC, 'API-CATALOGUE VERDICT=PASS routes=0 skills=5 skill_ops=32 missing_ops=0 unparsed=0 stale=0'))
ok('route-parity: its --selftest PASS passes', G(RP, 'ROUTE-PARITY VERDICT=PASS selftest_arms=16 failed=0'))
ok('route-parity: selftest failed=1 refuses', not G(RP, 'ROUTE-PARITY VERDICT=PASS selftest_arms=16 failed=1'))
ok('route-parity: unmatched=1 refuses', not G(RP, 'ROUTE-PARITY VERDICT=PASS calls=655 routes=828 matched=654 allowlisted=0 unmatched=1 unparsed=0 stale=0'))
ok('route-parity: could-not-look refuses', not G(RP, 'ROUTE-PARITY VERDICT=PASS calls=655 routes=828 matched=655 allowlisted=0 unmatched=0 unparsed=0 stale=0 reason=could-not-look', rc=2))
ok('route-parity: calls=0 refuses (vacuous)', not G(RP, 'ROUTE-PARITY VERDICT=PASS calls=0 routes=828 matched=0 allowlisted=0 unmatched=0 unparsed=0 stale=0'))
ok('XO: rc 0 with no final line refuses', not G('check-tests-lane.sh', ''))
ok('XO: rc 0 with a wrong final line refuses', not G('check-tests-lane.sh', 'check-tests-lane: overall exit=1'))
ok('XO: consumer compile N=0 refuses', not G('check-consumer-workspaces-compile.sh', 'consumer workspaces OK — 0 backend-consuming workspace(s) compile'))
ok('XO: consumer test 0 checked refuses', not G('check-consumer-workspaces-test.sh', 'consumer workspaces: 0 checked, all tests ran and passed'))
ok('XO: rc 124 with the green line refuses', not G('check-tests-lane.sh', 'check-tests-lane: overall exit=0', rc=124, tests=7))
ok('bad=1 with the green line refuses', not G('check-share-cap-guard.sh', GREEN['check-share-cap-guard.sh'], bad=1))
ok('src=modified with the green line refuses', not G('check-share-cap-guard.sh', GREEN['check-share-cap-guard.sh'], src='modified'))
ok('cfn pass != found refuses', not G('check-cfn-template-tests.sh', 'CFN-TESTS VERDICT=PASS found=29 pass=28 fail=0 skip=0 floor=12'))
ok('package-args 40/41 refuses', not G('test-build-sampleci-package-args.sh', '== 40/41 passed, 0 failed =='))
ok('battery BLOCKED line refuses', not G('governance-safety-battery.sh', '⚠ GOVERNANCE BATTERY BLOCKED — 1 gate(s) could not be assessed.'))
ok('a mapped gate ignores a generic last= PASS (the map alone decides)', not G('check-share-cap-guard.sh', 'x', last='VERDICT=PASS', checks=5))
ok('green line with trailing text refuses (fullmatch)', not G('test-sampleci-memory-dropin.sh', 'test-sampleci-memory-dropin: ALL PASS (but)'))
ok('unmapped gate keeps the generic form', 'scripts/check-example-unmapped.sh' not in m.GATE_SUCCESS_MAP and m.gate_evidence(dict(script='scripts/check-example-unmapped.sh', rc=0, src='repo', checks=208, bad=0, last='check-example-unmapped: PASS'))[0] == 208)
ok('retrieval-eval is mapped now: the generic form alone no longer passes it', not m.gate_evidence(dict(script='scripts/check-retrieval-eval.sh', rc=0, src='repo', checks=208, bad=0, last='check-retrieval-eval: PASS'))[0])
# end to end: collector -> @@GF -> parser -> gate_evidence
m.sh = lambda cmd, inp=None, t=200: (lambda r: (r.returncode, r.stdout))(subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True))
logs = m.collect(['cc61c6f5'])
f = next((k for k in logs if k.endswith('gr1-cc61c6f5-2.log')), None)
ev = (logs.get(f) or {}).get('gateev', {})
ok('collector: share-cap final line read from the log', ev.get('scripts/check-share-cap-guard.sh', {}).get('final') == GREEN['check-share-cap-guard.sh'])
ok('collector: GATEEV-BAD lines are skipped for the final line', ev.get('scripts/check-api-only-build.sh', {}).get('final') == GREEN['check-api-only-build.sh'])
ok('end to end: the share-cap row now counts', m.gate_evidence(ev['scripts/check-share-cap-guard.sh'])[0] == 3)
ok('end to end: noise after the verdict refuses (final line is the noise)', m.gate_evidence(ev['scripts/test-sampleci-console.sh'])[0] == 0)
ok('end to end: tests-lane step counts its own test result lines (7)', ev.get('scripts/check-tests-lane.sh', {}).get('tests') == 7 and m.gate_evidence(ev['scripts/check-tests-lane.sh'])[0] == 7)
ok('end to end: a step with no test result line refuses (vacuous)', m.gate_evidence(dict(ev['scripts/check-bin-target-tests.sh'], final='OK: every bin-target test passed.'))[0] == 0)
# XO 3 Dec: #85194 '<stem>: PASS' final lines, and the check-tests-lane NOTHING-TO-RUN scope rule
for st in ['check-bin-target-tests', 'check-integration-targets-compile', 'check-consumer-workspaces-compile', 'check-consumer-workspaces-test', 'check-tests-lane']:
    ok(f'#85194 line passes: {st}: PASS', G(st + '.sh', st + ': PASS', tests=(7 if st + '.sh' in RUNS else None)))
ok('#85194 check-tests-lane: PASS with 0 executed tests refuses', not G('check-tests-lane.sh', 'check-tests-lane: PASS', tests=0))
ok('#85194 line FAIL refuses', not G('check-tests-lane.sh', 'check-tests-lane: FAIL', tests=7))
NT = 'check-tests-lane: NOTHING-TO-RUN scope=crates:none'
ok('XO: NOTHING-TO-RUN (rc 1) + no backend crate touched -> accepted', G('check-tests-lane.sh', NT, rc=1, backend_touched=False, readers_block=None))
ok('XO: NOTHING-TO-RUN + a backend crate touched -> refused (scope bug)', not G('check-tests-lane.sh', NT, rc=1, backend_touched=True))
ok('NOTHING-TO-RUN + PR file list unreadable (None) -> refused', not G('check-tests-lane.sh', NT, rc=1))
ok('NOTHING-TO-RUN + a FAIL line (bad=1) -> refused', not G('check-tests-lane.sh', NT, rc=1, bad=1, backend_touched=False))
ok('NOTHING-TO-RUN + src modified -> refused', not G('check-tests-lane.sh', NT, rc=1, src='modified', backend_touched=False))
ok('NOTHING-TO-RUN on ANOTHER gate is not accepted', not G('check-bin-target-tests.sh', NT, rc=1, backend_touched=False))
bt = m.backend_scope_touched
ok('scope: docs and tools only -> not touched', bt(['docs/a.md', 'tools/sampleci-ctl/src/main.rs', 'chat/lib/x.dart']) is False)
ok('scope: backend crate source -> touched', bt(['backend/crates/sample_project-api/src/lib.rs']) is True)
ok('scope: backend Cargo.lock / migrations / any .sql -> touched', bt(['backend/Cargo.lock']) and bt(['backend/migrations/1.sql']) and bt(['tools/x/schema.sql']))
ok('scope: backend Markdown only -> not touched', bt(['backend/README.md']) is False)
K = 'scripts/check-tests-lane.sh'; ev0 = dict(script=K, rc=1, src='repo', checks=0, bad=0, last='', final=NT)
LG = {'r1': {'gateev': {K: ev0}}}; NW = {'T:check-tests-lane': (1, 'r1', 1)}
ok('cover: rc 1 NOTHING-TO-RUN row covers the NOT-RUN arm step when untouched (readers guard: no row)', m.arm_notrun_covered(K, NW, LG, backend_touched=False, readers_block=None))
ok('cover: same row refuses when the PR touches backend scope', not m.arm_notrun_covered(K, NW, LG, backend_touched=True))
ok('cover: a red (rc 1) row with any other final line still refuses', not m.arm_notrun_covered(K, NW, {'r1': {'gateev': {K: dict(ev0, final='check-tests-lane: FAIL')}}}, backend_touched=False))
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo TEST-SIGNER-SUCCESSMAP PASS || echo TEST-SIGNER-SUCCESSMAP FAIL; exit $r
