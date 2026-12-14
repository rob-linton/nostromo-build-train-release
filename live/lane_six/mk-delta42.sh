#!/usr/bin/env bash
# mk-delta42.sh <claim40>: build the 42 claim delta row steps (XO ruling A, L8 02:2xZ) into /tmp/lane_six/s-l6d42-<c8>.txt
# Steps: rustfmt; cargo check api ci13; api named nx (#86460, #86525, #86515 if in tree) ci13; ZL train stems nx;
# W1 tripwire (ci13 + cluster-mode); cluster-config-installer (#86460); vd wire (#86505); chat named (#86517/#86499/#86524/#86519);
# frontend named (#86449).
set -u
C=$1; c8=${C:0:8}; G=/home/reviewer/src/sample_project6; O=/tmp/lane_six/s-l6d42-$c8.txt
git -C $G cat-file -e "$C^{commit}" || { echo "NO-SHA $C"; exit 1; }
CI13=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness
have() { git -C $G cat-file -e "$C:backend/crates/sample_project-api/tests/$1.rs" 2>/dev/null; }
# build "--test P ... -E '...'" from stems via the fold map at C
nxsel() { local stems=() s; for s in "$@"; do have $s && stems+=($s) || echo "ABSENT-STEM $s" >&2; done
  [ ${#stems[@]} -gt 0 ] || return 1
  bash /var/tmp/example-lane/rr/fold-translate.sh map $C "${stems[@]}" 2>/dev/null | python3 -c '
import sys,collections
m=collections.OrderedDict()
for l in sys.stdin:
    p=l.split()
    if len(p)==3 and p[0]=="FOLD-MAP": m.setdefault(p[2],[]).append(p[1])
if not m: sys.exit(1)
tests=" ".join("--test "+b for b in m)
ex=" | ".join("(binary(=%s) & (%s))"%(b," | ".join("test(/^%s::/)"%s for s in ss)) for b,ss in m.items())
print(tests+" -E \x27"+ex+"\x27")'; }
TAIL='; l6r=$?; echo RAW=$R; grep -aE "^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[" $R | sed -E "s/\\[[^]]*\\]//" | sort -u | head -n 60; grep -aE -A12 "panicked at" $R | grep -aE "panicked at|left:|right:|assertion" | head -n 40; grep -aE "^ *Starting [0-9]+ tests? |^ *Summary \\[|^nextest-lanes: |^error" $R | tail -n 8; echo TESTBIN-EXIT=$l6r; (exit $l6r) )'
nx() { local tag=$1 slots=$2 args=$3; echo "T:$tag|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$(mktemp -p \$D $c8-$tag-XXXXXX.out) || exit 2; ( ../scripts/nextest-lanes.sh --slots $slots --fresh test -- --locked --no-fail-fast $args ) > \$R 2>&1$TAIL"; }
FL='set -o pipefail; export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | grep 3.44.2 > /dev/null || { echo NO-FLUTTER-3.44.2; exit 7; }'
{
echo "T:rustfmt|( cargo fmt --all -- --check )"
echo "T:check-api-ci13|( cargo check --locked -p sample_project-api --features $CI13 )"
S1=$(nxsel pr_2026_12_14_s17_kms_test_switch_routes_tests pr_2026_12_14_held_content_refusal_audit_tests pr_2026_12_14_zl_deny_absent_equal_work_tests) && nx api-named-delta 4 "-p sample_project-api --features $CI13 $S1"
S2=$(nxsel pr_2026_09_23_share_create_denial_audit_oracle_tests pr_2026_11_21_admin_readouts_hidden_items_tests pr_2026_11_21_saved_transcript_relabel_tests pr_2026_11_22_saved_chat_list_title_recheck_tests pr_2026_11_24_audit_reader_clearance_redaction_tests pr_2026_12_11_quarantine_content_hold_tests pr_2026_12_14_zl_deny_absent_equal_work_tests) && nx zl-train-stems 4 "-p sample_project-api $S2"
echo "T:w1-tripwire-f14|( mkdir -p \$HOME/review_lane/raw/gate-logs; o=\$HOME/review_lane/raw/gate-logs/w1tripwire-d42-$c8-f14.log; unset W1_WRITE_GOLDEN; @TL@ cargo test --locked --no-fail-fast -p sample_project-api --features $CI13,cluster-mode --test pr_2026_12_08_w1_off_is_main_tripwire_tests -- --test-threads=1 > \$o 2>&1; r=\$?; grep -E '^test result|failure\\(s\\)|: main ' \$o | head -n 20; echo FULL-LOG \$o; exit \$r )"
echo "T:sampleci-cluster-config-installer-named|( @TL@ cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-cluster-config-installer/Cargo.toml -p sampleci-cluster-config-installer --test integration -- --test-threads=1 )"
nx vd-wire-16505 1 "-p vectordrop-api --test wire_ratelimit_exempt_governance_tests"
echo "T:chat-named-delta|($FL; cd ../chat/ && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/chat/s815_keys_after_turn_test.dart test/composer_test.dart test/chat/s815_level_pill_detail_test.dart test/chat/s815_composer_across_layout_test.dart test/chat/s815_keys_after_set_text_test.dart 2>&1 | tail -n 60)"
echo "T:frontend-named-16449|($FL; cd ../frontend/ && flutter pub get --enforce-lockfile > /dev/null || exit 9; flutter test test/config/admin_paths_test.dart test/core/i18n/catalogue_parity_test.dart test/features/admin/key_server/key_server_screen_test.dart test/features/skin/key_server_render_test.dart 2>&1 | tail -n 60)"
} > $O
for f in chat/test/chat/s815_keys_after_turn_test.dart chat/test/composer_test.dart chat/test/chat/s815_level_pill_detail_test.dart chat/test/chat/s815_composer_across_layout_test.dart chat/test/chat/s815_keys_after_set_text_test.dart frontend/test/config/admin_paths_test.dart frontend/test/core/i18n/catalogue_parity_test.dart frontend/test/features/admin/key_server/key_server_screen_test.dart frontend/test/features/skin/key_server_render_test.dart tools/sampleci-cluster-config-installer/tests/integration.rs backend/crates/sample_project-api/tests/pr_2026_12_08_w1_off_is_main_tripwire_tests.rs backend/crates/vectordrop-api/tests/wire_ratelimit_exempt_governance_tests.rs; do git -C $G cat-file -e "$C:$f" 2>/dev/null || echo "MISSING-FILE $f"; done
echo "STEPS $(grep -c '^T:' $O) BAD-FORM $(grep -cvE '^T:[^|]*\|(\(|bash )' $O) -> $O"; cut -c1-70 $O
