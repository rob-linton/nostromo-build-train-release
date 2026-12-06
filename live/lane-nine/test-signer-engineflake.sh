#!/bin/bash
# test-signer-engineflake.sh: XO 2 Dec. In a T:sampleci-inference* row a newer green re-run replaces a red ONLY when the red's sole
# failures are engine_unreachable from the stand-in engine (every '---- <test> stdout ----' block carries it and the block count
# equals the FAILED count); any other failure keeps the head refused. Uses the signer's own COLLECT + rows_verdict. Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; D=$T/review_lane/detached; mkdir -p $D $T/raw
L=T:sampleci-inference[inference-engine,test-license-injection]
blk() { printf -- "---- %s stdout ----\n\nthread '%s' panicked at ${3:-crates/sampleci-inference/tests/pr_cbr_pr4_level_routing.rs:430:5}:\n%s\n\n" "$1" "$1" "$2"; }
EU='assertion `left == right` failed: routed: {"error":{"message":"The model engine is unreachable.","type":"server_error","code":"engine_unreachable"}}'
{ echo "test a ... FAILED"; echo; echo failures:; echo; blk a "$EU"; echo failures:; echo "    a"; echo; echo "test result: FAILED. 19 passed; 1 failed; 0 ignored"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g1-aaaaaaaa-1.log
{ echo "failures:"; blk a "$EU"; blk b 'assertion failed: level 4 vs 0'; echo failures:; echo "test result: FAILED. 9 passed; 2 failed; 0 ignored"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g2-bbbbbbbb-1.log
{ echo "failures:"; blk a 'assertion failed: 500 vs 200'; echo failures:; echo "test result: FAILED. 9 passed; 1 failed; 0 ignored"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g3-cccccccc-1.log
{ echo "error[E0063]: missing field wake"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g4-dddddddd-1.log
{ echo failures:; blk a "$EU"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; } > $T/raw/eu.out
{ echo "RAW=$T/raw/eu.out"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g5-eeeeeeee-1.log
{ echo failures:; blk a "$EU"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 T:sample_project-api[cluster-mode]"; echo "DETACHED-END rc=101"; } > $D/g6-ffffffff-1.log
{ echo "test result: FAILED. 19 passed; 1 failed"; echo "test a ... FAILED"; echo failures:; blk a "$EU"; echo failures:; echo "test result: FAILED. 19 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g7-11111111-1.log
{ echo failures:; blk a "$EU"; echo failures:; echo "error: test failed, to rerun pass --test x"; echo "Caused by: process didn't exit successfully: target/debug/deps/y (signal: 11, SIGSEGV: invalid memory reference)"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g8-22222222-1.log
D17A='assertion `left == right` failed: a CL0 conversation: level ({"error":{"message":"The model engine is unreachable.","type":"server_error","code":"engine_unreachable"}})'
{ echo failures:; blk d17_x "$D17A"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g10-33333333-1.log
{ echo failures:; blk d17_x "$D17A
probe4: x-sampleci-inference-level-raised=classifier_unavailable (classifier budget exceeded: 300 ms)"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g11-44444444-1.log
{ echo failures:; blk d17_x "$D17A
probe4: x-sampleci-inference-level-raised=classifier_unavailable (mapping table unreadable)"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g12-55555555-1.log
{ echo failures:; blk d17_x "$D17A
probe4: x-sampleci-inference-level-raised=prompt (classifier budget exceeded: 300 ms)"; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g13-66666666-1.log
{ echo failures:; blk d17_x "$D17A
probe4: x-sampleci-inference-level-raised=classifier_unavailable (classifier budget exceeded: 300 ms)"; blk b 'assertion failed: 500 vs 200'; echo failures:; echo "test result: FAILED. 8 passed; 2 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g14-77777777-1.log
FO='Expected status code to be 200 OK, received 500 Internal Server Error, with body {"error":{"message":"The model engine is unreachable.","type":"server_error","code":"engine_unreachable"}}'
{ echo failures:; blk a_refused_primary_fails_over_to_the_owned_floor "$FO" crates/sampleci-inference/tests/pr_2026_09_failover_to_owned.rs:200:5; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g15-88888888-1.log
{ echo failures:; blk a 'assertion failed: x == y; body {"code":"engine_unreachable"}'; echo failures:; echo "test result: FAILED. 9 passed; 1 failed"; echo "== rc=101 $L"; echo "DETACHED-END rc=101"; } > $D/g16-99999999-1.log
printf '#!/bin/bash\n[ "$1" = worker_a ] && HOME=%s bash -s || cat >/dev/null\n' "$T" > $T/bh.sh; chmod +x $T/bh.sh
python3 -I - /var/tmp/lane-nine/autosign-l9.py "$T" "$L" <<'PY'
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T, L = sys.argv[2], sys.argv[3]; m.BH = T + '/bh.sh'; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
D = T + '/review_lane/detached/'
time.sleep(1.1)
for h in '8e20c9ba9749b6c': open(D + f'g9-{h*8}-2.log', 'w').write(f'== rc=0 {L}\n== rc=0 T:sample_project-api[cluster-mode]\nDETACHED-END rc=0\ntest result: ok. 20 passed; 0 failed\n')
def why(h): return m.rows_verdict({k: v for k, v in m.collect([h*8]).items()})[0]
ok('engine_unreachable-only red + newer green -> cleared (signs)', why('a') == [])
ok('engine_unreachable + another failing assertion -> stays refused', any('not engine_unreachable-only' in w for w in why('b')))
ok('a different assertion only (500 vs 200) -> stays refused', any('not engine_unreachable-only' in w for w in why('c')))
ok('a compile error (no test block) -> stays refused', any('not engine_unreachable-only' in w for w in why('d')))
ok('engine_unreachable-only read from the RAW file -> cleared', why('e') == [])
ok('other rows keep the old rule (a newer green clears them)', why('f') == [])
ok('the summary printed twice (head + tail excerpt) -> still engine-only, cleared', why('1') == [])
ok('engine-only blocks but a test binary killed by a signal -> stays refused', any('not engine_unreachable-only' in w for w in why('2')))
ok('d17 red with only engine_unreachable in it (its engines are unreachable by design) -> stays refused', any('not engine_unreachable-only' in w for w in why('3')))
ok('d17 red whose level-raised header = classifier_unavailable AND budget exceeded -> cleared', why('4') == [])
ok('d17 red with classifier_unavailable but another cause (mapping table) -> stays refused', any('not engine_unreachable-only' in w for w in why('5')))
ok('d17 red whose header reason is not classifier_unavailable -> stays refused', any('not engine_unreachable-only' in w for w in why('6')))
ok('a d17 budget red plus another failing assertion -> stays refused', any('not engine_unreachable-only' in w for w in why('7')))
ok('review HIGH: a failover test whose body prints engine_unreachable (engine unreachable BY DESIGN) -> stays refused', any('not engine_unreachable-only' in w for w in why('8')))
ok('engine_unreachable in the stand-in file but not on its routed: assert -> stays refused', any('not engine_unreachable-only' in w for w in why('9')))
L1 = m.collect(['aaaaaaaa'])
ok('the EF flag is set only on the engine-only red step', L in L1['g1-aaaaaaaa-1.log'].get('ef', set()) and not L1['g9-aaaaaaaa-2.log'].get('ef'))
sys.exit(1 if bad else 0)
PY
rc=$?; [ $rc = 0 ] && echo TEST-SIGNER-ENGINEFLAKE PASS || echo TEST-SIGNER-ENGINEFLAKE FAIL; exit $rc
