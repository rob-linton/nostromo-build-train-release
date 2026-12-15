import sys
FEAT=sys.argv[1]
TL='env SAMPLECI_TEST_LANES=20-33 SAMPLECI_TEST_LANE_WAIT=1800 SAMPLECI_TEST_REDIS=localhost:6420 ../scripts/test-lane.sh'
rows=[
 ('crypto-s18-1-pkcs11-hsm','-p sample_project-crypto --test pr_2026_12_14_s18_1_pkcs11_hsm_tests','',14),
 ('crypto-s18-2-pkcs11-rewrap','-p sample_project-crypto --test pr_2026_12_14_s18_2_pkcs11_rewrap_tests','',3),
 ('crypto-s18-2b-luna-kwp','-p sample_project-crypto --test pr_2026_12_16_s18_2b_luna_kwp_default_tests','',3),
 ('crypto-pkcs11-token-unit','-p sample_project-crypto --lib','a_refused_restart_does_not_wait_for_calls_in_flight',1),
 ('crypto-s19-6d-cross-manager','-p sample_project-crypto --test pr_2026_12_15_s19_6d_kms_cross_manager_tests','',4),
 ('crypto-s19-5a-openssl-rewrap','-p sample_project-crypto --test pr_2026_12_15_s19_5a_openssl_rewrap_tests','',3),
 ('api28-s18-2-pkcs11-switch',f'-p sample_project-api {FEAT} --test api_28','pr_2026_12_14_s18_2_pkcs11_switch_routes_tests::',5),
 ('api03-s18-2-softhsm2-install',f'-p sample_project-api {FEAT},sample_project-crypto/test-short-key-cache --test api_03','pr_2026_12_14_s18_2_softhsm2_install_tests::',4),
 ('api09-s18-7-kms-diag-log',f'-p sample_project-api {FEAT} --test api_09','pr_2026_12_15_s18_7_kms_diagnostic_log_tests::',1),
 ('api23-s18-hsm-reconnect',f'-p sample_project-api {FEAT},sample_project-crypto/test-short-key-cache --test api_23','pr_2026_12_15_s18_hsm_reconnect_tests::',1),
]
for n,pre,filt,bar in rows:
    print(f'T:{n}|( eval "$(../scripts/softhsm2-fixture.sh --export)" || exit 7; echo "SOFTHSM2=$SAMPLECI_TEST_SOFTHSM2_MODULE"; D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/crhsm-{n}-0fbaadcd.out; {TL} cargo test --locked --no-fail-fast {pre} -- {filt+" " if filt else ""}--nocapture --test-threads=1 > $R 2>&1; r=$?; echo RAW=$R; grep -aE "^ *Running |^test .* (ok|FAILED|ignored)$|^test result:|SELF-SKIP|OPT-IN|^error" $R | head -n 60; grep -aE -A6 "panicked at" $R | head -n 40; n=$(grep -aE "^test result:" $R | grep -oE "[0-9]+ passed" | awk \'{{s+=$1}} END {{print s+0}}\'); sk=$(grep -ac "SELF-SKIP" $R); echo "COUNT {n} asked={bar} passed=$n selfskip=$sk"; [ "$n" -ge {bar} ] || {{ echo "BAR-MISS {n} want {bar} got $n"; r=1; }}; [ "$sk" = 0 ] || {{ echo "SELF-SKIP-SEEN {n} $sk"; r=1; }}; exit $r )')
