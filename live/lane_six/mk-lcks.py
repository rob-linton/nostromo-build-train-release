import subprocess,re
S='99f1d2fcb1040ac943cdf8362ea8f110188bd48e'; s8=S[:8]
R='/home/reviewer/src/sample_project6'
names=subprocess.run(['git','-C',R,'ls-tree','-r','--name-only',S,'backend/crates/sample_project-crypto/tests/'],capture_output=True,text=True).stdout.split()
want='pr_2026_12_13_s17_ctm_kms_tests pr_2026_12_14_s17_4_ctm_round_trip_tests pr_2026_12_14_s18_1_pkcs11_hsm_tests pr_2026_12_14_s18_2_pkcs11_rewrap_tests pr_2026_12_14_s19_4a_openssl_sealer_tests pr_2026_12_15_s19_4b_openssl_kms_tests pr_2026_12_15_s19_4d_openssl_one_context_tests pr_2026_12_15_s19_5a_openssl_rewrap_tests pr_2026_12_15_s19_5e_libcrypto_only_when_chosen_tests pr_2026_12_15_s19_6d_kms_cross_manager_tests pr_2026_12_16_s18_2b_luna_kwp_default_tests'.split()
def cnt(p): return int(subprocess.run(['python3','/tmp/lane_six/count-tests.py',S,p],capture_output=True,text=True).stdout.strip() or 0)
tot=0
for w in want:
    p=f'backend/crates/sample_project-crypto/tests/{w}.rs'
    assert p in names,p
    c=cnt(p); tot+=c; print(w,c, re.findall(r'#!\[cfg\([^\n]*',subprocess.run(['git','-C',R,'show',f'{S}:{p}'],capture_output=True,text=True).stdout))
pre='eval "$(../scripts/softhsm2-fixture.sh --export)"; echo "SOFTHSM=${SAMPLECI_TEST_SOFTHSM2_MODULE:-none}"; export SAMPLECI_TEST_REQUIRE_PREREQS=1; '
def step(n,cmd,bar,raw):
    return (f'T:{n}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}-{s8}.out; {pre}{cmd} > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; '
     "grep -aE '^ *Running |^test result:|^error|SELF-SKIP|OPT-IN|^test .*(ok|FAILED|ignored)$' $R | cut -c1-200 | head -n 300; grep -aE -A8 'panicked at' $R | cut -c1-300 | head -n 60; "
     "n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ passed' | awk '{s+=$1} END {print s+0}'); s=$(grep -acE 'SELF-SKIP|OPT-IN:' $R); "
     f'echo "PASSED=$n bar={bar} NOTRUN=$s"; [ "$n" -ge {bar} ] && [ "$s" = 0 ] || r=1; exit $r )')
t=' '.join('--test '+w for w in want)
out=[step('crypto-key-managers',f'@TL@ cargo test --locked --no-fail-fast -p sample_project-crypto {t} -- --test-threads=1',tot,'lcks-crypto'),
 step('crypto-key-cache-short','@TL@ cargo test --locked --no-fail-fast -p sample_project-crypto --features test-short-key-cache --test pr_2026_12_16_kms_local_key_cache_tests -- --test-threads=1',cnt('backend/crates/sample_project-crypto/tests/pr_2026_12_16_kms_local_key_cache_tests.rs'),'lcks-cache'),
 step('audit-logging','@TL@ cargo test --locked --no-fail-fast -p sample_project-audit --test logging_verification -- --test-threads=1',20,'lcks-audit'),
 step('api-key-managers','@TL@ cargo test --locked --no-fail-fast -p sample_project-api --test api_03 --test api_13 --test api_23 -- pr_2026_12_14_s18_2_softhsm2_install_tests:: pr_2026_12_15_s18_hsm_reconnect_tests:: pr_2026_12_16_kms_remembered_key_audit_tests:: --test-threads=1',9,'lcks-api'),
 'T:frontend-key-screens|( D=$HOME/review_lane/raw/named; R=$D/lcks-front-'+s8+'.out; export PATH=$HOME/flutter/bin:$PATH; cd ../frontend && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test --reporter expanded test/features/admin/key_server/key_server_screen_test.dart test/features/storage/widgets/performance_durability_card_test.dart > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; tail -n 3 $R | cut -c1-200; grep -aE "\\[E\\]" $R | sort -u | head -n 20 | cut -c1-200; exit $r )']
open('/tmp/lane_six/s-lcks.txt','w').write('\n'.join(out)+'\n'); print('bar',tot,len(out))
