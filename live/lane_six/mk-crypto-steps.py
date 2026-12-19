#!/usr/bin/env python3
# usage: mk-crypto-steps.py <sha8> <stem> <out>
import sys
h8, stem, out = sys.argv[1:4]
def step(mode):
    rel = '--release ' if mode == 'rel' else ''
    lto = 'export CARGO_PROFILE_RELEASE_LTO=off; ' if mode == 'rel' else ''
    lab = 'T:sample_project-crypto-crate-%s' % ('release' if mode == 'rel' else 'debug')
    return (lab + "|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/%(s)s-%(m)s-%(h)s.out; K=../scripts/kmip-test-server/start.sh; "
        "if bash $K check > $D/%(s)s-kmipchk-%(m)s-%(h)s.txt 2>&1; then eval \"$(bash $K env)\"; export KMIP_TEST_RUN_ID=%(s)s%(m)s%(h)s; echo \"KMIP-ON addr=$KMIP_INTEROP_ADDR run_id=$KMIP_TEST_RUN_ID\"; else echo \"KMIP-OFF: $(tail -n 1 $D/%(s)s-kmipchk-%(m)s-%(h)s.txt)\"; fi; "
        "export SAMPLECI_TEST_REQUIRE_PREREQS=1; %(lto)s@TL@ cargo test --locked --no-fail-fast %(rel)s-p sample_project-crypto -- --test-threads=1 > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; "
        "echo '-- per target (Running / Doc-tests then its result):'; grep -aE '^ *(Running|Doc-tests) |^test result:' $R | sed -E 's/ \\(\\/[^)]*\\)$//' | cut -c1-200; "
        "echo '-- OPT-IN / SELF-SKIP (NOT RUN):'; grep -aE 'OPT-IN:|SELF-SKIP:' $R | cut -c1-300 | sort -u | head -n 40; "
        "echo '-- FAILED:'; grep -aE '^test .*FAILED$' $R | head -n 60; grep -aE -A6 'panicked at' $R | cut -c1-300 | head -n 80; grep -aE '^error' -A14 $R | head -n 40; "
        "n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ (passed|failed)' | awk '{s+=$1} END {print s+0}'); f=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ failed' | awk '{s+=$1} END {print s+0}'); "
        "echo \"RAN=$n FAILED=$f OPTIN=$(grep -ac 'OPT-IN:' $R) SELFSKIP=$(grep -ac 'SELF-SKIP:' $R) rc=$r\"; [ \"$n\" -ge 1 ] || exit 5; exit $r )") % dict(s=stem, m=mode, h=h8, rel=rel, lto=lto)
open(out, 'w').write(step('dbg') + '\n' + step('rel') + '\n')
print(out)
