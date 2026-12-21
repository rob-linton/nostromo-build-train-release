import sys
pre = 'T:{lab}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}.out; export SAMPLECI_TEST_REQUIRE_PREREQS=1; eval "$(bash ../scripts/softhsm2-fixture.sh --export)"; echo "SOFTHSM=${{SAMPLECI_TEST_SOFTHSM2_MODULE:-UNSET}}"; t0=$(date +%s); '
grade = ('r=$?; t1=$(date +%s); echo "RAW=$R rc=$r wall=$((t1-t0))s"; grep -aE \'SELF-SKIP|OPT-IN\' $R | head -n 5; '
         'grep -aE "^test result:|process didn\'t exit successfully|signal:" $R | head -n 10; grep -aE \'^test .*FAILED$\' $R | head -n 20; '
         'grep -aE -A6 \'panicked at\' $R | cut -c1-400 | head -n 30; '
         'n=$(grep -aoE \'test result: (ok|FAILED)\\. [0-9]+ passed\' $R | grep -oE \'[0-9]+ passed\' | awk \'{{s+=$1}} END{{print s+0}}\'); '
         'echo "PASSED=$n bar={bar}"; [ "$n" -ge {bar} ] || {{ echo \'BAR-MISS want {bar}\'; r=1; }}; exit $r )')
def step(lab, raw, cmd, bar):
    return pre.format(lab=lab, raw=raw) + '@TL@ ' + cmd + ' > $R 2>&1; ' + grade.format(bar=bar)
T1='kms::remembered::tests::a_caller_that_found_the_version_cold_before_the_leader_stored_it_does_not_open_it_again'
T2='kms::remembered::tests::the_cold_re_check_never_serves_a_key_past_its_lifetime'
TB='openssl_a_cold_burst_of_2000_calls_opens_the_key_version_once'
KC='--test pr_2026_12_16_kms_local_key_cache_tests'
# RED: expected-fail step (exit 0 only when the run fails on the left 2 / right 1 assertion)
red = (pre.format(lab='crypto-remembered-cold-race-EXPECT-RED', raw='l4krr-9c666ab1-cold-race-red')
   + f'@TL@ cargo test --locked -p sample_project-crypto --lib {T1} -- --exact > $R 2>&1; r=$?; t1=$(date +%s); echo "RAW=$R cargo-rc=$r wall=$((t1-t0))s"; '
   'grep -aE "^test result:|process didn\'t exit successfully|signal:" $R | head -n 5; grep -aE -A8 \'panicked at\' $R | cut -c1-400 | head -n 14; '
   'if [ $r -ne 0 ] && grep -aqE \'test result: FAILED\\. 0 passed; 1 failed\' $R && grep -aqE \'left: 2\' $R && grep -aqE \'right: 1\' $R; then echo EXPECTED-RED-OK; exit 0; else echo EXPECTED-RED-NOT-SEEN; exit 1; fi )')
allow = step('crypto-remembered-cold-recheck-lifetime', 'l4krr-9c666ab1-lifetime', f'cargo test --locked -p sample_project-crypto --lib {T2} -- --exact', 1)
open('s-l4krr-1136.txt','w').write(red+'\n'+allow+'\n')
g1 = step('crypto-lib-kms-remembered', 'l4krg-bbb9df5c-remembered', 'cargo test --locked --no-fail-fast -p sample_project-crypto --lib kms::remembered -- --test-threads=1', 13)
g2 = step('crypto-kms-local-key-cache-short', 'l4krg-bbb9df5c-key-cache', f'cargo test --locked -p sample_project-crypto --features test-short-key-cache {KC} -- --test-threads=1', 35)
def loop(lab, raw, strict):
    tail = ('if [ $v -gt 0 ]; then echo VOID-ZERO-TESTS; exit 1; fi; ' + ('[ $f -eq 0 ] || exit 1; exit 0 )' if strict else 'exit 0 )'))
    return (pre.format(lab=lab, raw=raw)
      + f'@TL@ cargo test --locked -p sample_project-crypto --features test-short-key-cache {KC} --no-run > $R 2>&1 || {{ echo BUILD-FAIL; tail -n 20 $R; exit 1; }}; f=0; v=0; p=0; '
      + f'for i in $(seq 1 20); do @TL@ cargo test --locked -p sample_project-crypto --features test-short-key-cache {KC} -- --exact {TB} >> $R 2>&1; rr=$?; l=$(grep -aE \'^test result:\' $R | tail -n 1); '
      + 'case "$l" in *"ok. 1 passed; 0 failed"*) p=$((p+1));; *"0 passed; 1 failed"*) f=$((f+1));; *"0 passed; 0 failed"*) v=$((v+1));; *) f=$((f+1));; esac; echo "iter=$i rc=$rr $l"; done; t1=$(date +%s); '
      + 'echo "RAW=$R LOOP pass=$p fail=$f void=$v of 20 wall=$((t1-t0))s"; grep -aE -A6 \'panicked at\' $R | cut -c1-300 | head -n 14; ' + tail)
g3 = loop('crypto-cold-burst-loop20', 'l4krg-bbb9df5c-burst-loop', True)
g4 = step('crypto-lib-kms-softhsm', 'l4krg-bbb9df5c-kms', 'cargo test --locked --no-fail-fast -p sample_project-crypto --lib kms:: -- --test-threads=1', 209)
open('s-l4krg-33b3.txt','w').write('\n'.join([g1,g2,g3,g4])+'\n')
m = loop('crypto-cold-burst-loop20-main-census', 'l4krm-a441a9d7-burst-loop', False)
open('s-l4krm-7371.txt','w').write(m+'\n')
