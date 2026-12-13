#!/bin/bash
# fixture for the fold translator up-front build (L6 13 Dec). usage: fixture.sh <fold_translate.py under test> <reference fold_translate.py>
NEW=$1; REF=$2; pass=0; fail=0; ok(){ echo "PASS $1"; pass=$((pass+1)); }; no(){ echo "FAIL $1 :: $2"; fail=$((fail+1)); }
source /var/tmp/example-lane/rr/fold-translate.sh
FS=a80a7473488c92c99d901e922824a862bcb53ec9; PS=32b624b90a83dac9b7eeac91ead88ca279aa3d4c
tx(){ L6_FOLD_PY=$1 l6_fold_tx "$2" "$3" 2>/dev/null; echo "$L6_FTX_STEP"; }
strip_build(){ sed -E 's/echo "=== fold build: [^"]*"; [^;]*--no-run[^;]*; l6fxr=\$\?; //; s/l6fxx=\$\?; \[ \$l6fxr -ne 0 \] \|\| l6fxr=\$l6fxx; (echo "=== fold stem [^"]*"; [^;]*; l6fxx)/\1/'; }
F=cluster-mode,datalake-engine,dev-mock-storage,iceberg,test-hooks,test-license-injection
S2="T:x|( @TL@ cargo test --locked --no-fail-fast -p sample_project-api --features $F --test pr_2026_12_02_s148a_agent_wake_api_tests --test pr_2026_12_02_s162h_control_by_cookie_tests -- --test-threads=1 )"
S1="T:x|( @TL@ cargo test --locked --no-fail-fast -p sample_project-api --features $F --test pr_2026_12_02_s148a_agent_wake_api_tests -- --test-threads=1 )"
SM=$(cat /tmp/lane_six/s-w1s9c-dece.txt)
# 1 two stems one program: exactly one build line naming api_07 once
n=$(tx $NEW $FS "$S2"); [ "$(grep -o '=== fold build: ' <<<"$n" | wc -l)" = 1 ] && grep -q '=== fold build: api_07 ===' <<<"$n" && grep -q -- "--features $F --no-run --test api_07;" <<<"$n" && ok "c1 one build api_07" || no c1 "$n"
# 2 stem blocks byte-identical to the reference once the build part is taken out (multi-program step)
r=$(tx $REF $FS "$SM"); n=$(tx $NEW $FS "$SM"); [ -n "$r" ] && [ "$(grep -oE 'echo "=== fold stem [^"]*"; [^;]*;' <<<"$r")" = "$(grep -oE 'echo "=== fold stem [^"]*"; [^;]*;' <<<"$n")" ] && ok "c2 stem blocks identical (34 stems)" || no c2 "stem blocks differ"
# 3 build names each program once, in first-use order
bp=$(grep -oE '=== fold build: [^=]*===' <<<"$n" | sed 's/=== fold build: //; s/ ===//'); ex=$(grep -oE '=== fold stem [a-z0-9_]+ [a-z0-9_]+ ===' <<<"$n" | awk '{print $5}' | awk '!s[$0]++' | tr '\n' ' ' | sed 's/ $//'); [ "$bp" = "$ex" ] && ok "c3 build programs = unique stem programs in order ($(wc -w <<<"$bp"))" || no c3 "$bp vs $ex"
# 4 single stem: identical to reference (no build line)
[ "$(tx $REF $FS "$S1")" = "$(tx $NEW $FS "$S1")" ] && ! grep -q 'fold build' <<<"$(tx $NEW $FS "$S1")" && ok "c4 single stem unchanged" || no c4 single
# 5 pre-fold sha: byte-identical
[ "$(tx $REF $PS "$S2")" = "$(tx $NEW $PS "$S2")" ] && [ "$(tx $NEW $PS "$S2")" = "$S2" ] && ok "c5 pre-fold unchanged" || no c5 prefold
# 6-8 runtime: fake cargo; build fails -> stems still run, rc = build rc; build ok + stem2 red -> rc of stem2; all ok -> 0
run(){ local c; c=$(tx $NEW $FS "$S2" | sed 's/^T:x|//; s/@TL@ //g'); FAKE_LOG=$(mktemp); export FAKE_LOG; ( cd /tmp && PATH=/tmp/lane_six/foldtx-stage/bin:$PATH bash -c "$c" >$FAKE_LOG.out 2>&1 ); echo "rc=$? brc=$(sed -n 's/^FOLD-BUILD-RC //p' $FAKE_LOG.out) runs=$(grep -c -v -- --no-run $FAKE_LOG) builds=$(grep -c -- --no-run $FAKE_LOG)"; rm -f $FAKE_LOG $FAKE_LOG.out; }
o=$(FAKE_RC_BUILD=101 run); [ "$o" = "rc=0 brc=101 runs=2 builds=1" ] && ok "c6 failed build only (L4 MED): stems still run, FOLD-BUILD-RC 101 printed, step rc 0" || no c6 "$o"
o=$(FAKE_RC_api_07=0 run); [ "$o" = "rc=0 brc=0 runs=2 builds=1" ] && ok "c7 all green rc 0, FOLD-BUILD-RC 0" || no c7 "$o"
o=$(FAKE_RC_BUILD=101 FAKE_RC_api_07=101 run); [ "$o" = "rc=101 brc=101 runs=2 builds=1" ] && ok "c10 real compile error: build and stems red, step rc 101" || no c10 "$o"
c=$(tx $NEW $FS "$SM" | sed 's/^T:x|//; s/^T:sample_project-api-named|//; s/@TL@ //g'); FAKE_LOG=$(mktemp); export FAKE_LOG; ( cd /tmp && FAKE_RC_api_25=7 PATH=/tmp/lane_six/foldtx-stage/bin:$PATH bash -c "$c" >/dev/null 2>&1 ); rc=$?; nr=$(grep -c -v -- --no-run $FAKE_LOG); nb=$(grep -c -- --no-run $FAKE_LOG); first=$(head -1 $FAKE_LOG | grep -c -- --no-run); rm -f $FAKE_LOG
[ "$rc" = 7 ] && [ "$nr" = 34 ] && [ "$nb" = 1 ] && [ "$first" = 1 ] && ok "c8 34 stems: build first, 34 runs, red stem rc 7" || no c8 "rc=$rc runs=$nr builds=$nb first=$first"
# 9 refuse when common args differ: simulate by checking the refusal text exists in the new core
grep -q 'cannot build them in one command' $NEW && ok "c9 refusal on differing common args present" || no c9 missing
echo "FIXTURE pass=$pass fail=$fail"
